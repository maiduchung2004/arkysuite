package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.text.RunLogLines

/** A start, or a panel opened again after a change such as the language, that failed: the log of a run may not hold it. */
data class StartFailure(val atMs: Long, val step: String, val error: String) {
    fun toText(): String = "$atMs|$step|$error"

    companion object {
        private const val ERROR_MAX = 300

        fun of(atMs: Long, step: String, error: Throwable): StartFailure {
            val message = error.message?.let { RunLogLines.oneLine(FeedbackCore.withoutFolders(it)) }
            val text = listOfNotNull(error.javaClass.name.substringAfterLast('.'), message).joinToString(": ")
            return StartFailure(atMs, step, FeedbackCore.cut(text, ERROR_MAX))
        }

        fun fromText(text: String?): StartFailure? {
            val parts = text?.split("|", limit = 3)?.takeIf { it.size == 3 } ?: return null
            return StartFailure(parts[0].toLongOrNull() ?: return null, parts[1], parts[2])
        }
    }
}
