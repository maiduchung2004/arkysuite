package io.github.maiduchung2004.arkysuite.core.ui

import kotlin.math.pow
import kotlin.math.roundToInt

/**
 * The app's colour rules in one place. colors.xml (light) and values-night/colors.xml (dark) hold only the base
 * colours; every soft fill, border and selection below is mixed from them here, so changing a base colour changes
 * everything built on it. PaletteTest checks the contrast of every pair the app draws, in both themes.
 *
 * To change the look: edit the base colours in colors.xml (and the night file), or a mix amount below, then run
 * the Android tests (`python scripts\gradle.py :core:test --tests '*PaletteTest*'`).
 */
object Palette {
    /** The base colours of one theme (ARGB ints, as `ContextCompat.getColor` returns them). */
    data class Base(
        val bg: Int, val card: Int, val fg: Int, val muted: Int,
        val primary: Int, val warn: Int, val ok: Int, val err: Int,
    )

    /** Colours mixed from [Base]. */
    data class Tones(
        val navActive: Int,   // drawer: the selected tool's pill
        val select: Int,      // the picked segment of a segmented choice (Modes)
        val warnFill: Int,    // permissions-missing card
        val warnLine: Int,    // its border
        val okFill: Int,      // "all permissions ready" bar and done pills in History
        val okLine: Int,      // the ready bar's border
        val errFill: Int,     // error pills in History
    )

    /** How much of the second colour goes into each mix (0 = none, 1 = all), light / dark theme. */
    const val NAV_LIGHT = 0.14f
    const val NAV_DARK = 0.18f
    const val SELECT = 0.22f
    const val WARN_FILL = 0.10f
    const val WARN_LINE = 0.55f
    const val OK_LINE = 0.45f
    /** Status fills: on white the card is the base; on dark violet the page background is, a darker base that
     *  keeps the fill green / red instead of grey. */
    const val STATUS_LIGHT = 0.20f
    const val STATUS_DARK = 0.24f

    fun tones(b: Base, dark: Boolean): Tones {
        val statusBase = if (dark) b.bg else b.card
        val status = if (dark) STATUS_DARK else STATUS_LIGHT
        return Tones(
            navActive = mix(b.card, b.primary, if (dark) NAV_DARK else NAV_LIGHT),
            select = mix(b.card, b.primary, SELECT),
            warnFill = mix(b.card, b.warn, WARN_FILL),
            warnLine = mix(b.card, b.warn, WARN_LINE),
            okFill = mix(statusBase, b.ok, status),
            okLine = mix(b.card, b.ok, OK_LINE),
            errFill = mix(statusBase, b.err, status),
        )
    }

    /** [a] with [t] of [b] mixed in, per channel and rounded, opaque (like ColorUtils.blendARGB on opaque colours). */
    fun mix(a: Int, b: Int, t: Float): Int {
        fun ch(c: Int, shift: Int) = (c shr shift) and 0xFF
        fun m(shift: Int) = (ch(a, shift) * (1 - t) + ch(b, shift) * t).roundToInt()
        return (0xFF shl 24) or (m(16) shl 16) or (m(8) shl 8) or m(0)
    }

    /** WCAG 2 contrast ratio of two opaque colours (1..21). */
    fun contrast(a: Int, b: Int): Double {
        val la = luminance(a)
        val lb = luminance(b)
        return (maxOf(la, lb) + 0.05) / (minOf(la, lb) + 0.05)
    }

    private fun luminance(c: Int): Double {
        fun lin(v: Int): Double {
            val s = v / 255.0
            return if (s <= 0.04045) s / 12.92 else ((s + 0.055) / 1.055).pow(2.4)
        }
        return 0.2126 * lin((c shr 16) and 0xFF) + 0.7152 * lin((c shr 8) and 0xFF) + 0.0722 * lin(c and 0xFF)
    }
}
