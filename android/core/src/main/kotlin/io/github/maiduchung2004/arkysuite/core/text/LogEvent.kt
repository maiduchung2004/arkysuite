package io.github.maiduchung2004.arkysuite.core.text

/** Log line level (PC log levels 'info' / 'buy' / 'warn' / 'error' / 'done' + trace lines that only go to the file). */
enum class Level { INFO, BUY, WARN, ERROR, DONE, TRACE }

/** One log line: [key] = string resource name (SPEC 5.8), [args] = pre-formatted positional arguments
 *  (numbers through NumFmt). TRACE lines use key "trace" with one English argument and are never translated. */
data class LogEvent(val key: String, val args: List<String>, val level: Level, val wallMs: Long)
