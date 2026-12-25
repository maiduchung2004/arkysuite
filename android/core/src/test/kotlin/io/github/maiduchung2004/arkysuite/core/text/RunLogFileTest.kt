package io.github.maiduchung2004.arkysuite.core.text

import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.errors.CrashLog
import java.io.File
import java.util.Locale
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class RunLogFileTest {
    @get:Rule val folder = TemporaryFolder()

    private val first = RunLogLines.line("10:00:00.000", Level.INFO, RunLogLines.first("1.9.0", "5, debug", "T", "D", "+07:00", "vi", "a=1"))

    @Test fun everyLineIsInTheFileAtOnceAndNothingFollowsTheLast() {
        val file = File(folder.root, "logs/run_1.log")
        val log = RunLogFile(file)
        assertTrue(log.write("Đã mua 1"))
        assertEquals("Đã mua 1\n", file.readText())
        log.close("last")
        assertFalse(log.write("late"))
        assertEquals("Đã mua 1\nlast\n", file.readText())
        assertEquals("last", RunLogFile.lastLine(file))
    }

    @Test fun theLastLineOfALongFile() {
        val file = folder.newFile()
        file.writeText((1..5_000).joinToString("\n") { "line é $it" } + "\n")
        assertEquals("line é 5000", RunLogFile.lastLine(file))
        assertEquals(null, RunLogFile.lastLine(folder.newFile()))
        assertEquals(null, RunLogFile.lastLine(File(folder.root, "none")))
    }

    @Test fun aDeadRunIsMarkedOnceEvenWhenItsLastLineIsCut() {
        val file = folder.newFile()
        file.writeText("$first\n10:00:05.000 [TRACE] tap Bu")
        repeat(2) { RunLogFile.endDead(file, "exit=CRASH") }
        val lines = file.readLines()
        assertEquals(3, lines.size)
        assertEquals("10:00:05.000 [TRACE] end: result=failed code=process_died after=5s warnings=0 errors=0 exit=CRASH", lines[2])
        assertTrue(RunLogLines.endsFailed(RunLogFile.lastLine(file)))
        val done = folder.newFile()
        done.writeText("$first\n" + RunLogLines.line("10:00:01.000", Level.TRACE, RunLogLines.last(RunResult.DONE, "stop_x", 1, 0, 0)) + "\n")
        RunLogFile.endDead(done, "exit=CRASH")
        assertEquals(2, done.readLines().size)
    }

    @Test fun theCrashLogKeepsTheNewestWholeLines() {
        val file = File(folder.root, "logs/crash.log")
        val log = CrashLog(file)
        repeat(60) { log.add("2026-12-25 10:00:0${it % 10}", "1.9.0", "5, debug", "none", "main", IllegalStateException("crash $it")) }
        assertEquals(60, file.readLines().size)
        val whole = file.readLines()
        log.trim(5_000)
        assertTrue(file.length() in 1..5_000)
        assertEquals(whole.takeLast(file.readLines().size), file.readLines())
        assertTrue("Tool: none | Thread: main | stack IllegalStateException: crash 59 | " in whole.last(), whole.last())
        val size = file.length()
        log.trim(5_000)
        assertEquals(size, file.length())
    }

    @Test fun aLineCostsFarLessThanOnePicture() {
        val log = RunLogFile(File(folder.root, "bench.log"))
        val line = RunLogLines.line("10:00:00.000", Level.TRACE, "tap Confirm (1000, 700) try 1/3 picture=35 ms: sent ".repeat(2))
        repeat(2_000) { log.write(line) }
        val times = LongArray(5_000) { val from = System.nanoTime(); log.write(line); System.nanoTime() - from }.also { it.sort() }
        println(String.format(Locale.US, "flushed line: median %.1f us, p99 %.1f us", times[2_500] / 1e3, times[4_950] / 1e3))
        assertTrue(times[2_500] < 1_000_000, "median ${times[2_500]} ns")
        log.close("end")
    }
}
