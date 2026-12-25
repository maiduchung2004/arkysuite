package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import java.time.ZoneId
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class ReportDetailsTest {
    private val zone = ZoneId.of("Asia/Ho_Chi_Minh")
    private val words = ReportDetails(zone)

    private fun ms(id: String) = requireNotNull(ReportRuns.startMs(id, zone))

    private fun runs(vararg ends: Pair<String, String>, lastError: RunEnd? = null, startedId: String? = null) = ReportRuns.choose(
        ends.map { (id, reason) -> mapOf("started" to id, "minutes" to "1.5", "stop_reason" to reason) },
        lastError, null, startedId, ms("20261223_200000"), zone,
    )

    private fun trace(text: String) = "19:00:00.000 [TRACE] (trace) $text"

    private val header = "app=1.8.0(18,release) utc=+07:00 tool=secret_shop display 2400x1080 rot 1 mode 1080x2400 dpi 420 " +
        "device Xiaomi 23117RK66C Android 16 (SDK 36) settings targets=COVENANT+MYSTIC limits=ref:50/cov:0 delay=false"

    private fun facts(runs: ReportRuns, log: RunLogFacts?) = ReportDetails.Facts(
        runs = runs, log = log, isRunning = false, logsDeletedMs = 0, version = "1.9.0",
        device = "Xiaomi 23117RK66C · Android 16 (API 36)", screenNow = "1080x2400, 420 dpi",
        platform = listOf("Battery optimisation exempt: no"), app = "language vi, theme dark",
    )

    @Test fun everyLineInOrder() {
        val log = RunLogFacts.of(sequenceOf(
            trace(header), trace("capture 2400x1080 display 2400x1080 rot 1"),
            trace("stack:"), "java.lang.IllegalStateException: first", "\tat a.b.c(d.kt:1)",
            trace("stack:"), "java.io.IOException: /data/user/0/app/files/x.bin: ENOSPC", "\tat a.b.c(d.kt:1)", trace("foreground top=x"),
        ))
        assertEquals(
            """
            Stop: err_not_shop · run 2026-12-23 18:00:00 (UTC+07:00) · after 90 s
            Newest run: 2026-12-23 19:00:00 · stop_user
            System error: java.io.IOException: x.bin: ENOSPC
            Version in that run: 1.8.0
            Device: Xiaomi 23117RK66C · Android 16 (API 36)
            Screen: capture 2400x1080, display 2400x1080, rotation 1, panel 1080x2400, 420 dpi
            Battery optimisation exempt: no
            Settings in that run: targets=COVENANT+MYSTIC, limits=ref:50/cov:0, delay=false
            App: language vi, theme dark
            """.trimIndent(),
            words.of(facts(runs("20261223_190000" to "stop_user", "20261223_180000" to "err_not_shop"), log)),
        )
    }

    @Test fun theFirstLineAndTheOneLineStackAreRead() {
        val first = RunLogLines.first("1.8.0", "18, release", "Secret Shop",
            "Xiaomi 23117RK66C, Android 16 (SDK 36), display 2400x1080 rot 1 mode 1080x2400 dpi 420", "+07:00", "vi", "targets=COVENANT+MYSTIC, delay=false")
        val log = RunLogFacts.of(sequenceOf(
            RunLogLines.line("19:00:00.000", Level.INFO, first),
            RunLogLines.line("19:00:00.100", Level.TRACE, "capture 2400x1080 display 2400x1080 rot 1"),
            RunLogLines.line("19:00:09.000", Level.TRACE, RunLogLines.stack(java.io.IOException("/data/user/0/app/files/x.bin: ENOSPC"))),
            RunLogLines.line("19:00:09.100", Level.TRACE, "end: result=failed code=err_unexpected"),
        ))
        assertEquals(RunLogFacts(
            version = "1.8.0", utcOffset = "+07:00",
            screen = "capture 2400x1080, display 2400x1080, rotation 1, panel 1080x2400, 420 dpi",
            settings = "targets=COVENANT+MYSTIC, delay=false", systemError = "IOException: x.bin: ENOSPC",
        ), log)
    }

    @Test fun logsOfOlderVersionsAreRead() {
        val log = RunLogFacts.of(sequenceOf(
            trace("app=1.9.0(19,release) tool=idle_forge capture 2340x1080 display 2340x1080 rot 3 mode 1080x2340 dpi 440 device A B Android 14 (SDK 34)"),
            trace("settings sell=true sellAt=30"),
        ))
        assertEquals("capture 2340x1080, display 2340x1080, rotation 3, panel 1080x2340, 440 dpi", log.screen)
        assertEquals("sell=true, sellAt=30", log.settings)
        val text = words.of(facts(runs("20261223_190000" to "err_not_shop"), log))
        assertFalse("Version in that run" in text)
        assertFalse("Newest run" in text)
        assertTrue("(UTC+07:00)" in text)
    }

    @Test fun anEmptyLogLeavesItsLinesOut() {
        val text = words.of(facts(runs("20261223_190000" to "err_not_shop"), RunLogFacts.of(emptySequence())))
        assertEquals(
            "Stop: err_not_shop · run 2026-12-23 19:00:00 (UTC+07:00) · after 90 s\nDevice: Xiaomi 23117RK66C · Android 16 (API 36)\n" +
                "Screen: 1080x2400, 420 dpi (now)\nBattery optimisation exempt: no\nApp: language vi, theme dark",
            text,
        )
    }

    @Test fun aMissingLogSaysWhy() {
        val run = runs("20261223_190000" to "err_not_shop")
        fun last(facts: ReportDetails.Facts) = words.of(facts).lines().last()
        assertEquals("Log: missing", last(facts(run, null)))
        assertEquals("Log: none (deleted by the user)", last(facts(run, null).copy(logsDeletedMs = ms("20261223_190500"))))
        assertEquals("Log: missing", last(facts(run, null).copy(logsDeletedMs = ms("20261223_185900"))))
        val none = words.of(facts(runs(), null))
        assertTrue(none.startsWith("Device: ") && none.endsWith("\nLog: none (no run yet)"), none)
    }

    @Test fun aRunWithoutASavedEndSaysSo() {
        val open = facts(runs(startedId = "20261223_190000"), RunLogFacts())
        assertTrue(words.of(open).startsWith("Stop: no result saved · run 2026-12-23 19:00:00 (UTC+07:00)\n"))
        assertTrue(words.of(open.copy(isRunning = true)).startsWith("Stop: still running · run "))
        val afterError = facts(runs("20261223_180000" to "err_not_shop", startedId = "20261223_190000"), RunLogFacts()).copy(isRunning = true)
        assertTrue("\nNewest run: 2026-12-23 19:00:00 · still running\n" in words.of(afterError))
        assertTrue(words.of(afterError).startsWith("Stop: err_not_shop"))
    }

    @Test fun longDetailsStayWithinTheLimitAndKeepEveryLine() {
        val long = facts(runs("20261223_190000" to "err_not_shop"), null).copy(platform = listOf("Long: " + "é".repeat(9_000), "Next: " + "x".repeat(3_000)))
        val text = words.of(long)
        assertTrue(text.length + FeedbackCore.NO_FILE_LINE.length <= 4000, "${text.length}")
        assertTrue(text.length > 3_900, "${text.length}")
        assertTrue(text.endsWith("\nLog: missing") && "\nNext: x" in text && "\nApp: language vi, theme dark\n" in text)
        val many = facts(runs(), null).copy(platform = List(300) { "Line $it: " + "y".repeat(40) })
        assertTrue(words.of(many).length <= ReportDetails.MAX)
    }

    @Test fun theSystemErrorIsOneShortLine() {
        val log = RunLogFacts(systemError = "java.lang.RuntimeException:\t" + "z".repeat(500))
        val line = words.of(facts(runs("20261223_190000" to "err_unexpected"), log)).lines().single { it.startsWith("System error: ") }
        assertEquals("System error: java.lang.RuntimeException: zz", line.take(44))
        assertEquals(300, line.removePrefix("System error: ").length)
    }

    @Test fun exitReasonsHaveNames() {
        val at = ms("20261223_180110")
        assertEquals("App exit: 2026-12-23 18:01:10 · LOW_MEMORY", words.appExit(at, 3, null))
        val names = (0..16).map { words.appExit(at, it, "").substringAfter(" · ") }
        assertEquals(listOf("UNKNOWN", "EXIT_SELF", "SIGNALED", "LOW_MEMORY", "CRASH", "CRASH_NATIVE", "ANR", "INITIALIZATION_FAILURE",
            "PERMISSION_CHANGE", "EXCESSIVE_RESOURCE_USAGE", "USER_REQUESTED", "USER_STOPPED", "DEPENDENCY_DIED", "OTHER", "FREEZER",
            "PACKAGE_STATE_CHANGE", "PACKAGE_UPDATED"), names)
        assertEquals("App exit: 2026-12-23 18:01:10 · reason 23 · a b", words.appExit(at, 23, "a\nb"))
        assertEquals("App exit: 2026-12-23 18:01:10 · reason -1", words.appExit(at, -1, null))
        assertEquals(120, words.appExit(at, 4, "d".repeat(400)).substringAfterLast(" · ").length)
    }

    @Test fun accessibilityAndBatteryLines() {
        assertEquals("Accessibility: on in settings yes, service connected no, last disconnected 2026-12-23 18:01:10 (onUnbind)",
            words.accessibility(true, false, ms("20261223_180110"), "onUnbind"))
        assertEquals("Accessibility: on in settings unknown, service connected yes", words.accessibility(null, true, 0, null))
        assertEquals("Battery optimisation exempt: yes", words.battery(true))
        assertEquals("Battery optimisation exempt: unknown", words.battery(null))
    }

    @Test fun aFailedStartIsOneDatedLineThatSurvivesSaving() {
        val error = SecurityException("/data/user/0/app/x.bin\nneeds | a token " + "z".repeat(500))
        val saved = StartFailure.fromText(StartFailure.of(ms("20261223_180110"), "capture start", error).toText())
        val line = words.startFailure(requireNotNull(saved))
        val start = "Last start failure: 2026-12-23 18:01:10 · capture start · "
        assertTrue(line.startsWith(start + "SecurityException: x.bin < needs | a token zz"), line)
        assertEquals(300, line.removePrefix(start).length)
        assertEquals("SecurityException", StartFailure.of(0, "add panel", SecurityException()).error)
        for (damaged in listOf(null, "", "x|add panel|A", "1|add panel")) assertNull(StartFailure.fromText(damaged))
    }

    @Test fun theGameLineHasPackageAndVersion() {
        assertEquals("Game: com.stove.epic7.google 1.0.900", words.game("com.stove.epic7.google", "1.0.900"))
    }

    @Test fun utcOffsetAlwaysHasHoursAndMinutes() {
        assertEquals("+07:00", ReportDetails.utcOffset(zone, ms("20261223_190000")))
        assertEquals("+00:00", ReportDetails.utcOffset(ZoneId.of("UTC"), 0))
        assertEquals("-03:30", ReportDetails.utcOffset(ZoneId.of("-03:30"), 0))
    }
}
