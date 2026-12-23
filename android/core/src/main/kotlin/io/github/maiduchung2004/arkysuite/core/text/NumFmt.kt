package io.github.maiduchung2004.arkysuite.core.text

import java.util.Locale

object NumFmt {
    private val GROUPED = Regex("""\d{1,3}([,. ]\d{3})+""")
    private val PLAIN = Regex("""\d+""")
    private val UNITS = listOf(1_000_000L to "M", 1_000_000_000L to "B")

    fun number(n: Long): String = String.format(Locale.US, "%,d", n)

    fun megabytes(bytes: Long): String = String.format(Locale.US, "%.2f MB", bytes / 1e6)

    fun compactNumber(n: Long): Pair<String, Boolean> {
        if (n < 1_000_000) return number(n) to false
        var i = UNITS.indexOfLast { n >= it.first }
        var tenths = tenthsOf(n, UNITS[i].first)
        if (tenths >= 10_000 && i + 1 < UNITS.size) tenths = tenthsOf(n, UNITS[++i].first)
        val (unit, suffix) = UNITS[i]
        val decimal = if (tenths % 10 == 0L) "" else "." + (tenths % 10)
        return "${tenths / 10}$decimal$suffix" to (n % (unit / 10) != 0L)
    }

    private fun tenthsOf(n: Long, unit: Long): Long = n / unit * 10 + (n % unit * 10 + unit / 2) / unit

    fun parseNumber(text: String): Long? {
        val s = text.trim()
        if (s.isEmpty()) return 0
        if (PLAIN.matches(s) || GROUPED.matches(s)) return s.replace(Regex("[,. ]"), "").toLongOrNull()
        return null
    }

    fun parseWhole(text: String, range: IntRange): Int? = text.trim().toIntOrNull()?.takeIf { it in range }
}
