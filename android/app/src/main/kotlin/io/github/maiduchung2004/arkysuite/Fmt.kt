package io.github.maiduchung2004.arkysuite

import java.util.Locale

/**
 * Numbers for the UI, like shared/numfmt.py (35,382, independent of the phone's locale).
 * SPEC 5.8 puts this in :core as core.text.NumFmt; :core had no NumFmt when the app was built (09/12), so the app
 * keeps this small port. When core.text.NumFmt exists, replace `Fmt.` with `NumFmt.` and delete this file.
 */
object Fmt {
    private val GROUPED = Regex("""\d{1,3}([,. ]\d{3})+""")
    private val PLAIN = Regex("""\d+""")

    /** 35382 -> "35,382" (Locale.US so Android ICU always uses comma grouping). */
    fun number(n: Long): String = String.format(Locale.US, "%,d", n)

    /** Short display and whether it differs from the exact non-negative count. */
    fun compactNumber(n: Long): Pair<String, Boolean> {
        if (n < 1_000_000) return number(n) to false
        val (unit, suffix) = when {
            n >= 1_000_000_000 -> 1_000_000_000L to "B"
            else -> 1_000_000L to "M"
        }
        val remainder = n % unit
        val tenths = (remainder * 10 + unit / 2) / unit
        val whole = n / unit + tenths / 10
        val decimal = if (tenths % 10 == 0L) "" else "." + (tenths % 10)
        return "$whole$decimal$suffix" to (tenths * unit != remainder * 10)
    }

    /** "" -> 0 (no limit); "1000" / "1,000" / "1.000" / "1 000" -> 1000; anything else -> null (numfmt.parse_number
     *  with units = False). */
    fun parseNumber(text: String): Long? {
        val s = text.trim()
        if (s.isEmpty()) return 0
        if (PLAIN.matches(s) || GROUPED.matches(s)) return s.replace(Regex("[,. ]"), "").toLongOrNull()
        return null
    }
}
