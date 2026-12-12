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

    @Test fun latestFor() {
        assertNull(RunLogs.latestFor(emptyList(), null))
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261211_090000", "20261212_143005"), null))
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261212_143005", "20261211_090000"), null))
        // the last started run has no history row yet (stopped before the bot ran, running, app killed)
        assertEquals("20261212_150000", RunLogs.latestFor(listOf("20261212_143005"), "20261212_150000"))
        assertEquals("20261212_150000", RunLogs.latestFor(emptyList(), "20261212_150000"))
        // an older started id (pref from before) does not hide a newer history row
        assertEquals("20261212_143005", RunLogs.latestFor(listOf("20261212_143005"), "20261211_090000"))
        // malformed cells are ignored
        assertEquals("20261211_090000", RunLogs.latestFor(listOf("", null, "99999999_999999x", "20261211_090000"), "bad"))
        assertNull(RunLogs.latestFor(listOf("", null), ""))
    }

    @Test fun shownRun() {
        assertNull(RunLogs.shownRun(null, "20261212_143005"))
        assertNull(RunLogs.shownRun("20261212_143005", "20261212_143005"))     // the latest run: shown as today
        assertEquals("20261211_090000", RunLogs.shownRun("20261211_090000", "20261212_143005"))
        assertEquals("20261211_090000", RunLogs.shownRun("20261211_090000", null))
    }

    @Test fun shortTime() {
        assertEquals("12/12 14:30", RunLogs.shortTime("20261212_143005"))
        assertEquals("abc", RunLogs.shortTime("abc"))
    }
}
