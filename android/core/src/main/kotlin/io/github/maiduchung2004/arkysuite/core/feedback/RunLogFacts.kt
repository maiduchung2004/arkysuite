package io.github.maiduchung2004.arkysuite.core.feedback

data class RunLogFacts(
    val version: String? = null,
    val utcOffset: String? = null,
    val screen: String? = null,
    val settings: String? = null,
    val systemError: String? = null,
) {
    companion object {
        private const val OLD_TRACE = "[TRACE] (trace) "
        private const val OLD_STACK = "stack:"
        private val TRACE = Regex("""\[TRACE] (?:\(trace\) )?(.*)$""")
        private val FIRST_LINE = Regex("""\[INFO] Arkysuite ([^( ]+) \(.*$""")
        private val STACK = Regex("""^stack (.+?) \| """)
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
                stackStarts = line.endsWith(OLD_TRACE + OLD_STACK)
                FIRST_LINE.find(line)?.let { first ->
                    val fields = line.split(" | ").associate { it.substringBefore(": ") to it.substringAfter(": ", "") }
                    facts = facts.copy(
                        version = first.groupValues[1],
                        utcOffset = fields["Time zone"]?.removePrefix("UTC"),
                        settings = fields["Settings"]?.ifEmpty { null },
                    )
                    readScreen(fields["Device"].orEmpty(), screen)
                }
                val trace = TRACE.find(line)?.groupValues?.get(1).orEmpty()
                STACK.find(trace)?.let { facts = facts.copy(systemError = it.groupValues[1]) }
                if (trace.startsWith("app=")) {
                    facts = facts.copy(
                        version = VERSION.find(trace)?.groupValues?.get(1),
                        utcOffset = UTC_OFFSET.find(trace)?.groupValues?.get(1),
                    )
                }
                if (trace.startsWith("app=") || trace.startsWith("capture ")) {
                    readScreen(trace.substringBefore(" settings "), screen)
                }
                if (facts.settings == null) SETTINGS.find(trace)?.let { found ->
                    facts = facts.copy(settings = found.groupValues[1].trim().split(Regex("""\s+""")).joinToString(", "))
                }
            }
            val found = SCREEN_FACTS.mapIndexedNotNull { i, (words, _) -> screen[i]?.let { words.replace("%s", it) } }
            return facts.copy(screen = found.joinToString(", ").ifEmpty { null })
        }

        private fun readScreen(text: String, into: Array<String?>) = SCREEN_FACTS.forEachIndexed { i, (_, pattern) ->
            pattern.find(text)?.let { into[i] = it.groupValues[1] }
        }
    }
}
