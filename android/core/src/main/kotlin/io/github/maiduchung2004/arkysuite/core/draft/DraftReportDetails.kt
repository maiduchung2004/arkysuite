package io.github.maiduchung2004.arkysuite.core.draft

object DraftReportDetails {
    private const val TRACE = """\[TRACE] (?:\(trace\) )?"""
    private val STAGE = Regex(TRACE + """stage (\w+)$""")
    private val CAPTURED = Regex(TRACE + """(?:app=.* )?capture (\d+x\d+) """)
    private val READ = Regex(TRACE + """read .*, (\d+x\d+)$""")

    fun of(log: Sequence<String>, data: DraftInfo?, pictures: Int?): String {
        val stages = HashMap<Stage, Int>()
        var captured: String? = null
        var read: String? = null
        for (line in log) {
            STAGE.find(line)?.let { found -> Stage.of(found.groupValues[1])?.let { stages.merge(it, 1, Int::plus) } }
            if (captured == null) captured = CAPTURED.find(line)?.groupValues?.get(1)
            READ.find(line)?.let { read = it.groupValues[1] }
        }
        return listOf(
            "Stages: " + Stage.entries.joinToString(", ") { "${it.key} ${stages[it] ?: 0}" },
            "Picture: ${captured ?: UNKNOWN}, read as ${read ?: UNKNOWN}",
            "Match data: " + (data?.let { "${it.firstDay} to ${it.lastDay}" } ?: UNKNOWN),
            "Hero pictures: ${pictures ?: UNKNOWN}",
        ).joinToString("\n")
    }

    private const val UNKNOWN = "unknown"
}
