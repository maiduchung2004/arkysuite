package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RunLogsTest {
    @Test fun runIdShape() {
        assertTrue(RunLogs.isRunId("20261212_143005"))
        assertFalse(RunLogs.isRunId(null))
        assertFalse(RunLogs.isRunId(""))
        assertFalse(RunLogs.isRunId("20261212_1430"))
        assertFalse(RunLogs.isRunId("../20261212_143005"))
        assertFalse(RunLogs.isRunId("20261212-143005"))
    }

    @Test fun keepsTheNewestLogs() {
        val names = (1..25).map { String.format("run_20261201_%06d.log", it) }.shuffled() + "history.csv"
        val gone = RunLogs.toDelete(names, 20)
        assertEquals((1..5).map { String.format("run_20261201_%06d.log", it) }, gone)
        assertFalse("history.csv" in gone)
    }

    @Test fun keepsAllWhenFewerThanKeep() {
        assertEquals(emptyList<String>(), RunLogs.toDelete(listOf("run_20261201_000001.log"), 20))
        assertEquals(emptyList<String>(), RunLogs.toDelete(emptyList(), 20))
    }

    @Test fun goodRunsNeverPushOutAFailedOne() {
        val names = (1..30).map { String.format("run_20261201_%06d.log", it) }
        val failed = setOf("20261201_000002", "20261201_000003", "20261201_000004")
        val gone = RunLogs.toDelete(names, 2) { it in failed }
        assertEquals(listOf("run_20261201_000003.log", "run_20261201_000004.log", "run_20261201_000029.log", "run_20261201_000030.log"), names - gone.toSet())
        assertEquals(listOf("run_20261201_000002"), RunLogs.toDelete(listOf("run_20261201_000002", "run_20261201_000003", "run_20261201_000004", "run_20261201_000009"), 2) { it in failed })
    }

    private fun afterPruning(runs: Map<String, List<String>>, failed: Set<String> = emptySet()): Set<String> =
        runs.keys - RunLogs.toDelete(runs.keys, 5) { RunLogs.pictureGroup(runs.getValue("run_$it"), "run_$it" in failed) }.toSet()

    private fun runs(from: Int, count: Int, vararg pictures: String) =
        (from until from + count).associate { String.format("run_20261201_%06d", it) to pictures.toList() }

    @Test fun routinePicturesNeverPushOutNumberErrorsOrFailures() {
        val evidence = runs(1, 1, "0007_101500_number_unread.jpg") + runs(2, 1, "0007_101500_number_differs.jpg")
        val failed = runs(3, 1, "0007_101500_retry_not_free.jpg", "0008_101501_error_-0.50s.jpg")
        val stopped = runs(10, 6, "0007_101500_stopped_-1.01s.jpg", "0008_101501_stopped_-0.50s.jpg", "0009_101501_stopped_-0.00s.jpg")
        val lost = runs(20, 6, "0007_101500_retry_not_free.jpg")
        assertEquals(evidence.keys + failed.keys + lost.keys.drop(1),
            afterPruning(evidence + failed + stopped + lost, failed.keys + lost.keys))
        assertEquals(evidence.keys + stopped.keys.drop(1), afterPruning(evidence + stopped))
    }

    @Test fun latestFor() {
        assertNull(RunLogs.latestFor(emptyList(), null))
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261211_090000", "20261212_143005"), null))
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261212_143005", "20261211_090000"), null))
        assertEquals("20261212_150000", RunLogs.latestFor(listOf("20261212_143005"), "20261212_150000"))
        assertEquals("20261212_150000", RunLogs.latestFor(emptyList(), "20261212_150000"))
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261212_143005"), "20261211_090000"))
        assertEquals("20261211_090000", RunLogs.latestFor(listOf("", null, "99999999_999999x", "20261211_090000"), "bad"))
        assertNull(RunLogs.latestFor(listOf("", null), ""))
    }

    @Test fun shownRun() {
        assertNull(RunLogs.shownRun(null, "20261212_143005"))
        assertNull(RunLogs.shownRun("20261212_143005", "20261212_143005"))
        assertEquals("20261211_090000", RunLogs.shownRun("20261211_090000", "20261212_143005"))
        assertEquals("20261211_090000", RunLogs.shownRun("20261211_090000", null))
    }

    @Test fun shortTime() {
        assertEquals("12/12 14:30", RunLogs.shortTime("20261212_143005"))
        assertEquals("abc", RunLogs.shortTime("abc"))
    }
}
