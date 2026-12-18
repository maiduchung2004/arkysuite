package io.github.maiduchung2004.arkysuite.core.text

import java.util.Locale

/** Numbers for the UI, like shared/numfmt.py (35,382, independent of the phone's locale; SPEC 5.8). */
object NumFmt {
    private val GROUPED = Regex("""\d{1,3}([,. ]\d{3})+""")
    private val PLAIN = Regex("""\d+""")
    private val UNITS = listOf(1_000_000L to "M", 1_000_000_000L to "B")     // smallest first

    /** 35382 -> "35,382" (Locale.US so Android ICU always uses comma grouping). */
    fun number(n: Long): String = String.format(Locale.US, "%,d", n)

    /** Short display and whether it differs from the exact non-negative count (numfmt.compact_number).
     *  Rounds to tenths first; a value that rounds to 1000 of a unit uses the next unit (999,950,000 -> "1B"). */
    fun compactNumber(n: Long): Pair<String, Boolean> {
        if (n < 1_000_000) return number(n) to false
        var i = UNITS.indexOfLast { n >= it.first }
        var tenths = tenthsOf(n, UNITS[i].first)
        if (tenths >= 10_000 && i + 1 < UNITS.size) tenths = tenthsOf(n, UNITS[++i].first)
        val (unit, suffix) = UNITS[i]
        val decimal = if (tenths % 10 == 0L) "" else "." + (tenths % 10)
        return "${tenths / 10}$decimal$suffix" to (n % (unit / 10) != 0L)
    }

    /** [n] / [unit] in tenths, rounded half up, without overflowing n * 10. */
    private fun tenthsOf(n: Long, unit: Long): Long = n / unit * 10 + (n % unit * 10 + unit / 2) / unit

    /** "" -> 0 (no limit); "1000" / "1,000" / "1.000" / "1 000" -> 1000; anything else -> null (numfmt.parse_number
     *  with units = False). */
    fun parseNumber(text: String): Long? {
        val s = text.trim()
        if (s.isEmpty()) return 0
        if (PLAIN.matches(s) || GROUPED.matches(s)) return s.replace(Regex("[,. ]"), "").toLongOrNull()
        return null
    }
}
