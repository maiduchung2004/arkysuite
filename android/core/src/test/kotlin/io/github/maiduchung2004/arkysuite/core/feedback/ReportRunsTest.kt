package io.github.maiduchung2004.arkysuite.core.feedback

import java.time.ZoneId
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class ReportRunsTest {
    private val zone = ZoneId.of("Asia/Ho_Chi_Minh")
    private val now = ms("20261223_200000")

    private fun ms(id: String) = requireNotNull(ReportRuns.startMs(id, zone))

    private fun row(id: String, reason: String, minutes: String = "2.0") =
        mapOf("started" to id, "minutes" to minutes, "stop_reason" to reason)

    private fun choose(history: List<Map<String, String>>, lastError: RunEnd? = null, startedId: String? = null,
                       lastNumberErrors: RunEnd? = null) =
        ReportRuns.choose(history, lastError, lastNumberErrors, startedId, now, zone)

    @Test fun noRunYet() {
        val runs = choose(emptyList())
        assertNull(runs.reported)
        assertNull(runs.newest)
        assertEquals(emptyList(), runs.sent)
    }

    @Test fun theNewestErrorRunIsReportedAndSentBesideTheThreeNewest() {
        val runs = choose(listOf(
            row("20261223_190000", "stop_user"), row("20261223_180000", "stop_max_refreshes"),
            row("20261223_170000", "stop_user"), row("20261222_100000", "err_not_shop"), row("20261221_100000", "err_connection"),
        ))
        assertEquals("20261222_100000", runs.reported)
        assertEquals("20261223_190000", runs.newest)
        assertEquals(listOf("20261223_190000", "20261223_180000", "20261223_170000", "20261222_100000"), runs.sent)
    }

    @Test fun anErrorAmongTheThreeNewestIsNotSentTwice() {
        val runs = choose(listOf(row("20261223_190000", "stop_user"), row("20261223_180000", "err_not_shop")))
        assertEquals("20261223_180000", runs.reported)
        assertEquals(listOf("20261223_190000", "20261223_180000"), runs.sent)
    }

    @Test fun withoutAnErrorTheNewestRunIsReported() {
        val runs = choose(listOf(row("20261223_180000", "stop_user")), startedId = "20261223_190000")
        assertEquals("20261223_190000", runs.reported)
        assertEquals(listOf("20261223_190000", "20261223_180000"), runs.sent)
        assertNull(runs.endOf("20261223_190000"))
    }

    @Test fun aRunThatStoppedBeforeTheBotStartedCounts() {
        val stopped = RunEnd("20261223_190000", "err_a11y_disconnected", ms("20261223_190000") + 1_500)
        val runs = choose(listOf(row("20261223_180000", "err_not_shop")), stopped, "20261223_190000")
        assertEquals("20261223_190000", runs.reported)
        assertEquals(stopped, runs.endOf("20261223_190000"))
    }

    @Test fun anErrorCountsOnlyForSevenDaysAfterItEnded() {
        val newest = row("20261223_190000", "stop_user")
        val id = "20261216_195000"
        assertEquals(id, choose(listOf(newest, row(id, "err_not_shop", "10.0"))).reported)
        assertEquals("20261223_190000", choose(listOf(newest, row(id, "err_not_shop", "9.9"))).reported)
        val old = choose(listOf(row(id, "err_not_shop", "1.0")))
        assertEquals(id, old.reported, "the only run is still the newest run")
    }

    @Test fun aRunWithNumberErrorsIsReportedLikeAFailedRun() {
        val wrong = "20261223_180000"
        val end = RunEnd(wrong, "stop_max_refreshes", ms(wrong) + 60_000)
        val history = listOf(row("20261223_190000", "stop_user"), row(wrong, "stop_max_refreshes"), row("20261223_170000", "err_not_shop"))
        val runs = choose(history, lastNumberErrors = end)
        assertEquals(wrong, runs.reported)
        assertTrue(!requireNotNull(runs.endOf(wrong)).isError)
        val failedLater = RunEnd("20261223_190000", "err_not_shop", ms("20261223_190000") + 60_000)
        assertEquals("20261223_190000", choose(history, failedLater, lastNumberErrors = end).reported)
        val old = "20261210_180000"
        assertEquals("20261223_190000",
            choose(history.take(1), lastNumberErrors = RunEnd(old, "stop_user", ms(old) + 60_000)).reported)
    }

    @Test fun badRowsAreLeftOut() {
        val runs = choose(listOf(row("99999999_999999", "err_not_shop"), row("", "err_not_shop"), emptyMap()), startedId = "bad")
        assertNull(runs.reported)
    }

    @Test fun unknownReasonsFollowTheirPrefix() {
        assertTrue(RunEnd("20261223_190000", "err_from_another_version", 0).isError)
        assertTrue(!RunEnd("20261223_190000", "stop_from_another_version", 0).isError)
        assertTrue(!RunEnd("20261223_190000", "buy_gold_short", 0).isError)
    }

    @Test fun theSavedErrorStopIsReadBack() {
        val end = RunEnd("20261223_190000", "err_not_shop", 1_797_000_000_000)
        assertEquals(end, RunEnd.fromText(end.toText()))
        for (bad in listOf(null, "", "x|err|1", "20261223_190000|err", "20261223_190000|err|soon")) assertNull(RunEnd.fromText(bad), bad)
    }

    @Test fun selectingANonErrorRunOverridesReportedAndJoinsThreeNewest() {
        val history = listOf(
            row("20261223_190000", "stop_user"),
            row("20261223_180000", "err_not_shop"),
            row("20261223_170000", "stop_user"),
            row("20261222_160000", "stop_max_refreshes"),
        )
        val chosen = ReportRuns.choose(history, null, null, null, now, zone, selectedId = "20261222_160000")
        assertEquals("20261222_160000", chosen.reported)
        assertTrue(chosen.explicit)
        assertEquals(listOf("20261223_190000", "20261223_180000", "20261223_170000", "20261222_160000"), chosen.sent)

        val fallback = ReportRuns.choose(history, null, null, null, now, zone, selectedId = "20200101_000000")
        assertEquals("20261223_180000", fallback.reported)
        assertTrue(!fallback.explicit)
    }
}
