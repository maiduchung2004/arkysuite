package io.github.maiduchung2004.arkysuite.core.bot

object RunLogs {
    const val STOPPED_TAG = "stopped"
    const val LOST_BATTLE_TAG = "retry_not_free"
    private val RUN_ID = Regex("""\d{8}_\d{6}""")
    private val ROUTINE_PICTURE = Regex("""\d+_\d{6}_(?:${STOPPED_TAG}_.*|$LOST_BATTLE_TAG)\.jpg""")

    enum class PictureGroup { ROUTINE, FAILED, OTHER }

    fun isRunId(s: String?): Boolean = s != null && RUN_ID.matches(s)

    /** Each group keeps its own newest runs, so that good runs never push out the log or the pictures of a failure. */
    fun toDelete(names: Collection<String>, keep: Int, groupOf: (String) -> Any = {}): List<String> =
        names.filter { it.startsWith("run_") }.sorted()
            .groupBy { groupOf(it.removePrefix("run_").removeSuffix(".log")) }.values
            .flatMap { it.dropLast(keep.coerceAtLeast(0)) }

    /** ROUTINE comes from normal play and is frequent. OTHER holds the number errors the user is asked to report. */
    fun pictureGroup(pictures: Collection<String>, isFailed: Boolean): PictureGroup = when {
        pictures.all(ROUTINE_PICTURE::matches) -> PictureGroup.ROUTINE
        isFailed -> PictureGroup.FAILED
        else -> PictureGroup.OTHER
    }

    fun latestFor(historyIds: Collection<String?>, startedId: String?): String? =
        (historyIds + startedId).filter { isRunId(it) }.maxOfOrNull { it!! }

    fun shownRun(selected: String?, latest: String?): String? = selected?.takeIf { it != latest }

    fun shortTime(runId: String): String =
        if (runId.length >= 13 && runId[8] == '_') {
            "${runId.substring(6, 8)}/${runId.substring(4, 6)} ${runId.substring(9, 11)}:${runId.substring(11, 13)}"
        } else runId
}
