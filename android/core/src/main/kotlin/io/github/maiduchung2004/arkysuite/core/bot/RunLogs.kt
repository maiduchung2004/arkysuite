package io.github.maiduchung2004.arkysuite.core.bot

/**
 * Pure rules for the per-run log files `logs/run_<runId>.log` (SPEC 9). A run id is the start time
 * `yyyyMMdd_HHmmss`, so ids (and file names) sort by time; history.csv's "started" column holds the same id.
 */
object RunLogs {
    private val RUN_ID = Regex("""\d{8}_\d{6}""")

    /** True for a well-formed run id (a malformed history cell never becomes a file path). */
    fun isRunId(s: String?): Boolean = s != null && RUN_ID.matches(s)

    /** The files among [names] (`run_*`) to delete so that the newest [keep] stay. Other names are never chosen. */
    fun toDelete(names: Collection<String>, keep: Int): List<String> =
        names.filter { it.startsWith("run_") }.sorted().dropLast(keep.coerceAtLeast(0))

    /** The newest run of one tool: the newest well-formed id among [historyIds] (that tool's history.csv "started"
     *  cells) and [startedId] (that tool's last started session, which may have no history row: stopped before the
     *  bot ran, still running, or the app was killed). Null when the tool has no run. */
    fun latestFor(historyIds: Collection<String?>, startedId: String?): String? =
        (historyIds + startedId).filter { isRunId(it) }.maxOfOrNull { it!! }

    /** The run the Log tab shows: [selected] when it is set and is not the [latest] run, else null (= the latest run,
     *  live while a session runs). */
    fun shownRun(selected: String?, latest: String?): String? = selected?.takeIf { it != latest }

    /** "20261212_143005" -> "12/12 14:30" (dd/MM HH:mm, as on the History cards); any other text is returned as it is. */
    fun shortTime(runId: String): String =
        if (runId.length >= 13 && runId[8] == '_') {
            "${runId.substring(6, 8)}/${runId.substring(4, 6)} ${runId.substring(9, 11)}:${runId.substring(11, 13)}"
        } else runId
}
