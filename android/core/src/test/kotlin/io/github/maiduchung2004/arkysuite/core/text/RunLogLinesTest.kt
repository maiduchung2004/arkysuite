package io.github.maiduchung2004.arkysuite.core.text

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.trace
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class RunLogLinesTest {
    private val first = "10:00:00.000 [INFO] " +
        RunLogLines.first("1.9.0", "5, release", "Secret Shop", "Phone, Android 14 (SDK 34)", "+07:00", "vi", "a=1, b=2")

    @Test fun theFirstLineHasEveryFieldInOrder() {
        assertEquals("10:00:00.000 [INFO] Arkysuite 1.9.0 (5, release) | Tool: Secret Shop | Device: Phone, Android 14 (SDK 34) | " +
            "Time zone: UTC+07:00 | Language: vi | Settings: a=1, b=2", first)
    }

    @Test fun aTextWithLineBreaksTakesOneLine() {
        assertEquals("10:00:00.000 [WARN] a < b < c", RunLogLines.line("10:00:00.000", Level.WARN, "a\n\tb\r\nc\n"))
    }

    @Test fun theStackTakesOneLineWithoutFolders() {
        val error = IllegalStateException("/data/user/0/app/files/x.bin\nis gone", RuntimeException("inner"))
        val line = RunLogLines.stack(error)
        assertTrue(line.startsWith("stack IllegalStateException: x.bin < is gone | RunLogLinesTest.kt:"), line)
        assertTrue(" theStackTakesOneLineWithoutFolders < " in line, line)
        assertTrue(" | caused by RuntimeException: inner | RunLogLinesTest.kt:" in line, line)
        assertFalse('\n' in line)
    }

    @Test fun aReleaseBuildKeepsTheFullClassName() {
        val error = RuntimeException("x").apply { stackTrace = arrayOf(StackTraceElement("N1.e", "k", "r8-map-id-0a", 12)) }
        assertEquals("stack RuntimeException: x | N1.e:12 k", RunLogLines.stack(error))
    }

    @Test fun theTabHidesRoutineAndTraceLinesAndOldStacks() {
        val lines = listOf(
            first, "10:00:01.000 [STEP] Skipped dialogue.", "10:00:02.000 [TRACE] (trace) stack:", "java.io.IOException: x", "\tat a.b.c(d.kt:1)",
            "10:00:03 [BUY] Bought 1.", "10:00:04.000 [ERROR] No.",
        )
        assertEquals(listOf(Level.INFO, Level.BUY, Level.ERROR), RunLogLines.shown(lines).map { it.level })
        assertEquals(listOf("10:00:00", "10:00:03", "10:00:04"), RunLogLines.shown(lines).map { it.time })
        assertEquals(listOf(true, false, false, false, false, true, true), lines.map { RunLogLines.isShown(it) })
    }

    @Test fun onlyInfoLinesThatDifferInTheirNumbersFold() {
        fun line(at: Int, level: String, text: String) = "10:00:0$at.000 [$level] $text"
        val shown = RunLogLines.shown(listOf(
            line(1, "INFO", "Round 9, 1,234 gold"), line(2, "STEP", "Closed."), line(3, "INFO", "Round 10, 25 gold"), line(4, "INFO", "Round 11, 1 gold"),
            line(5, "BUY", "Bought 1"), line(6, "BUY", "Bought 2"), line(7, "INFO", "Round 12, 1 gold"), line(8, "WARN", "x 1"), line(9, "WARN", "x 2"),
        ))
        assertEquals(listOf("Round 11, 1 gold \u00D73", "Bought 1", "Bought 2", "Round 12, 1 gold", "x 1", "x 2"), shown.map { it.label })
        assertEquals("10:00:04", shown[0].time)
    }

    @Test fun theLastLineSaysHowTheRunEnded() {
        val last = RunLogLines.last(RunResult.FAILED, "err_not_shop", 83, 2, 1, "refreshes=12")
        assertEquals("end: result=failed code=err_not_shop after=83s warnings=2 errors=1 refreshes=12", last)
        assertTrue(RunLogLines.endsFailed("10:00:00.000 [TRACE] $last"))
        assertFalse(RunLogLines.endsFailed("10:00:00.000 [TRACE] " + RunLogLines.last(RunResult.STOPPED, "stop_user", 1, 0, 0)))
        assertFalse(RunLogLines.endsFailed("10:00:00.000 [ERROR] end: result=failed "))
        assertFalse(RunLogLines.endsFailed(null))
    }

    @Test fun aDeadRunGetsItsLastLineOnce() {
        val lines = listOf(first.replace("10:00:00", "23:59:00"), "23:59:30.000 [WARN] x", "00:01:10.500 [TRACE] tap Buy")
        val last = RunLogLines.lastOfDead(lines.asSequence(), "exit=LOW_MEMORY")
        assertEquals("00:01:10.000 [TRACE] end: result=failed code=process_died after=130s warnings=1 errors=0 exit=LOW_MEMORY", last)
        assertNull(RunLogLines.lastOfDead((lines + last!!).asSequence(), "exit=LOW_MEMORY"))
        assertNull(RunLogLines.lastOfDead(sequenceOf("10:00:00.000 [TRACE] (trace) app=1.8.0(18,release)", "10:00:01.000 [INFO] x"), ""))
        assertNull(RunLogLines.lastOfDead(emptySequence(), ""))
    }

    @Test fun aTraceNeverChangesTheRunButAStopPasses() {
        val lines = ArrayList<LogEvent>()
        val log = object : BotLog { override fun log(e: LogEvent) { lines += e } }
        log.trace(MonotonicClock) { "value=1" }
        log.trace(MonotonicClock) { error("no such template") }
        assertEquals(listOf("value=1", "trace failed: IllegalStateException"), lines.map { it.args.single() })
        assertFailsWith<StopRequested> { log.trace(MonotonicClock) { throw StopRequested() } }
        assertFailsWith<BotError> { log.trace(MonotonicClock) { throw BotError(StopReason.USER) } }
        assertEquals(2, lines.size)
    }
}
