package io.github.maiduchung2004.arkysuite.core.ui

import kotlin.math.pow
import kotlin.math.roundToInt

object Palette {
    data class Base(
        val bg: Int, val card: Int, val fg: Int, val muted: Int,
        val primary: Int, val warn: Int, val ok: Int, val err: Int, val border: Int, val field: Int,
    )

    data class Tones(
        val navActive: Int,
        val select: Int,
        val warnFill: Int,
        val warnLine: Int,
        val okFill: Int,
        val okLine: Int,
        val errFill: Int,
        val cardLine: Int,
        val hint: Int,
    )

    const val NAV_LIGHT = 0.14f
    const val NAV_DARK = 0.18f
    const val SELECT = 0.22f
    const val WARN_FILL = 0.10f
    const val WARN_LINE = 0.55f
    const val OK_LINE = 0.45f
    const val STATUS_LIGHT = 0.20f
    const val STATUS_DARK = 0.24f
    const val CARD_LINE_DARK = 0.55f
    const val HINT_LIGHT = 0.10f
    const val HINT_DARK = 0.28f
    const val DISABLED_ALPHA = 0.65f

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
            cardLine = if (dark) mix(b.card, b.border, CARD_LINE_DARK) else b.border,
            hint = mix(b.muted, b.bg, if (dark) HINT_DARK else HINT_LIGHT),
        )
    }

    fun mix(a: Int, b: Int, t: Float): Int {
        fun ch(c: Int, shift: Int) = (c shr shift) and 0xFF
        fun m(shift: Int) = (ch(a, shift) * (1 - t) + ch(b, shift) * t).roundToInt()
        return (0xFF shl 24) or (m(16) shl 16) or (m(8) shl 8) or m(0)
    }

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
