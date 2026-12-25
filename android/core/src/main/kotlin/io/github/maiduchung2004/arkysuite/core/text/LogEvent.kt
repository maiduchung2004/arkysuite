package io.github.maiduchung2004.arkysuite.core.text

/** STEP is a routine step that repeats all run long: on the floating panel, not in the Log tab. */
enum class Level { INFO, BUY, WARN, ERROR, DONE, STEP, TRACE }

data class LogEvent(val key: String, val args: List<String>, val level: Level, val wallMs: Long)
