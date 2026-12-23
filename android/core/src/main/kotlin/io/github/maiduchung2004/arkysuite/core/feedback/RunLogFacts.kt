package io.github.maiduchung2004.arkysuite.core.feedback

data class RunLogFacts(
    val version: String? = null,
    val utcOffset: String? = null,
    val screen: String? = null,
    val settings: String? = null,
    val systemError: String? = null,
) {
    companion object {
        private const val TRACE = "[TRACE] (trace) "
        private const val STACK = "stack:"
        private val VERSION = Regex("""^app=([^( ]+)""")
        private val UTC_OFFSET = Regex(""" utc=([+-]\d\d:\d\d)""")
        private val SETTINGS = Regex("""^(?:app=.* )?settings (.+)$""")
        private val SCREEN_FACTS = listOf(
            "capture %s" to Regex("""\bcapture (\d+x\d+)"""),
            "display %s" to Regex("""\bdisplay (\d+x\d+)"""),
            "rotation %s" to Regex("""\brot (\d)"""),
            "panel %s" to Regex("""\bmode (\d+x\d+)"""),
            "%s dpi" to Regex("""\b(?:dpi|density) (\d+)"""),
        )

        fun of(log: Sequence<String>): RunLogFacts {
            var facts = RunLogFacts()
            val screen = arrayOfNulls<String>(SCREEN_FACTS.size)
            var stackStarts = false
            for (line in log) {
                if (stackStarts) facts = facts.copy(systemError = line)
                val trace = line.substringAfter(TRACE, "")
                stackStarts = trace == STACK
                if (trace.startsWith("app=")) {
                    facts = facts.copy(
                        version = VERSION.find(trace)?.groupValues?.get(1),
                        utcOffset = UTC_OFFSET.find(trace)?.groupValues?.get(1),
                    )
                }
                if (trace.startsWith("app=") || trace.startsWith("capture ")) {
                    val shown = trace.substringBefore(" settings ")
                    SCREEN_FACTS.forEachIndexed { i, (_, pattern) ->
                        pattern.find(shown)?.let { screen[i] = it.groupValues[1] }
                    }
                }
                if (facts.settings == null) SETTINGS.find(trace)?.let { found ->
                    facts = facts.copy(settings = found.groupValues[1].trim().split(Regex("""\s+""")).joinToString(", "))
                }
            }
            val found = SCREEN_FACTS.mapIndexedNotNull { i, (words, _) -> screen[i]?.let { words.replace("%s", it) } }
            return facts.copy(screen = found.joinToString(", ").ifEmpty { null })
        }
    }
}
