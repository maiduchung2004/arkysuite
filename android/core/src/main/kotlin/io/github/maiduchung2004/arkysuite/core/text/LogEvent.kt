package io.github.maiduchung2004.arkysuite.core.text

enum class Level { INFO, BUY, WARN, ERROR, DONE, TRACE }

data class LogEvent(val key: String, val args: List<String>, val level: Level, val wallMs: Long)
