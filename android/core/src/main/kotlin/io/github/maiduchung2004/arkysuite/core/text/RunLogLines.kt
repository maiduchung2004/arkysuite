package io.github.maiduchung2004.arkysuite.core.text

import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore

/** The form of a run log, the same on PC, Android and iPhone: specs/LOGS.md. */
object RunLogLines {
    private const val APP = "Arkysuite "
    private const val END = "end: "
    private const val MESSAGE_MAX = 300
    private const val FRAMES_MAX = 15
    private const val CAUSES_MAX = 3
    private const val DAY_S = 24 * 60 * 60
    private val LINE = Regex("""^(\d\d:\d\d:\d\d)(?:\.\d{3})? \[([A-Z]+)] (.*)$""")
    private val LINE_BREAKS = Regex("""\s*[\r\n]+\s*""")
    private val NUMBER = Regex("""\d+(?:[.,]\d+)*""")
    private val SOURCE_FILE = Regex(""".+\.(?:kt|java)""")

    data class Shown(val time: String, val level: Level, val text: String, val times: Int) {
        val label: String get() = if (times > 1) "$text \u00D7$times" else text
    }

    fun line(time: String, level: Level, text: String): String = "$time [${level.name}] ${oneLine(text)}"

    fun oneLine(text: String): String = text.trim().replace(LINE_BREAKS, " < ")

    fun first(
        version: String, build: String, tool: String, device: String, utcOffset: String, language: String, settings: String,
    ): String = listOf(
        "$APP$version ($build)", "Tool: $tool", "Device: $device", "Time zone: UTC$utcOffset", "Language: $language", "Settings: $settings",
    ).joinToString(" | ")

    fun last(result: RunResult, code: String, seconds: Long, warnings: Int, errors: Int, totals: String = ""): String =
        "${END}result=${result.name.lowercase()} code=$code after=${seconds}s warnings=$warnings errors=$errors $totals".trimEnd()

    fun stack(error: Throwable): String = "stack " + generateSequence(error) { it.cause }.take(CAUSES_MAX).joinToString(" | caused by ") { e ->
        val message = FeedbackCore.cut(oneLine(FeedbackCore.withoutFolders(e.message.orEmpty())), MESSAGE_MAX)
        "${e.javaClass.name.substringAfterLast('.')}: $message | " + e.stackTrace.take(FRAMES_MAX).joinToString(" < ", transform = ::place)
    }

    /** A release build has no source names: only the full class name can be looked up in its mapping file. */
    private fun place(frame: StackTraceElement): String {
        val file = frame.fileName?.takeIf(SOURCE_FILE::matches) ?: frame.className
        return "$file:${frame.lineNumber} ${frame.methodName}"
    }

    fun isShown(level: Level): Boolean = level != Level.TRACE && level != Level.STEP

    fun isShown(line: String): Boolean = parse(line) != null

    /** The lines of the Log tab. Lines without a level are the rest of a stack in logs written before stacks took one line. */
    fun shown(lines: List<String>): List<Shown> {
        val out = ArrayList<Shown>(lines.size)
        for (line in lines) {
            val now = parse(line) ?: continue
            val before = out.lastOrNull()
            if (before != null && now.level == Level.INFO && before.level == Level.INFO && pattern(now) == pattern(before)) {
                out[out.lastIndex] = now.copy(times = before.times + 1)
            } else {
                out += now
            }
        }
        return out
    }

    private fun pattern(line: Shown): String = line.text.replace(NUMBER, "#")

    private fun parse(line: String): Shown? {
        val (time, name, text) = LINE.find(line)?.destructured ?: return null
        val level = Level.entries.firstOrNull { it.name == name }?.takeIf(::isShown) ?: return null
        return Shown(time, level, text, 1)
    }

    fun isLast(line: String?): Boolean = line != null && "[${Level.TRACE}] $END" in line

    fun endsFailed(lastLine: String?): Boolean =
        lastLine != null && "[${Level.TRACE}] ${END}result=${RunResult.FAILED.name.lowercase()} " in lastLine

    /**
     * The last line for a run whose process died, or null when it has one or was written before runs had one.
     * `after` counts to the last line of the run: when the process died is not always known.
     */
    fun lastOfDead(lines: Sequence<String>, exit: String): String? {
        var isFirst = true
        var begin = ""
        var end = ""
        var warnings = 0
        var errors = 0
        var hasLast = false
        for (line in lines) {
            val (time, level, text) = LINE.find(line)?.destructured ?: if (isFirst) return null else continue
            if (isFirst && !(level == Level.INFO.name && text.startsWith(APP))) return null
            if (isFirst) begin = time
            isFirst = false
            end = time
            if (level == Level.WARN.name) warnings++
            if (level == Level.ERROR.name) errors++
            hasLast = level == Level.TRACE.name && text.startsWith(END)
        }
        if (isFirst || hasLast) return null
        val seconds = Math.floorMod(secondsOf(end) - secondsOf(begin), DAY_S).toLong()
        return line("$end.000", Level.TRACE, last(RunResult.FAILED, "process_died", seconds, warnings, errors, exit))
    }

    private fun secondsOf(time: String): Int = time.split(':').fold(0) { sum, part -> sum * 60 + part.toInt() }
}
