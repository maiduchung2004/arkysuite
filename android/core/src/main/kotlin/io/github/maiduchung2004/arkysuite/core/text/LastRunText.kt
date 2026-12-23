package io.github.maiduchung2004.arkysuite.core.text

object LastRunText {
    private const val SEPARATOR = " \u00B7 "
    private val NUMBER = Regex("""((?<![\p{L}\d])-)?\d([\d,.]*\d)?""")

    fun numbers(text: String, until: Int = text.length): List<IntRange> =
        NUMBER.findAll(text).map { it.range }.filter { it.last < until }.toList()

    fun reasonStart(text: String): Int {
        val lastLine = text.lastIndexOf('\n') + 1
        return text.lastIndexOf(SEPARATOR).takeIf { it >= lastLine } ?: lastLine
    }

    fun shortReason(message: String): String = message.substringBefore(" (").substringBefore(":")
}
