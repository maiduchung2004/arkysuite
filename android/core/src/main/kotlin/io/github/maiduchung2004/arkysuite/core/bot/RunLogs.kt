package io.github.maiduchung2004.arkysuite.core.bot

object RunLogs {
    private val RUN_ID = Regex("""\d{8}_\d{6}""")

    fun isRunId(s: String?): Boolean = s != null && RUN_ID.matches(s)

    fun toDelete(names: Collection<String>, keep: Int): List<String> =
        names.filter { it.startsWith("run_") }.sorted().dropLast(keep.coerceAtLeast(0))

    fun latestFor(historyIds: Collection<String?>, startedId: String?): String? =
        (historyIds + startedId).filter { isRunId(it) }.maxOfOrNull { it!! }

    fun shownRun(selected: String?, latest: String?): String? = selected?.takeIf { it != latest }

    fun shortTime(runId: String): String =
        if (runId.length >= 13 && runId[8] == '_') {
            "${runId.substring(6, 8)}/${runId.substring(4, 6)} ${runId.substring(9, 11)}:${runId.substring(11, 13)}"
        } else runId
}
