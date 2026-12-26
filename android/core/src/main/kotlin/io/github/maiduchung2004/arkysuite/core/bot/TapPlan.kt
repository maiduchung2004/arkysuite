package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.TapBox
import kotlin.math.sqrt
import kotlin.random.Random

enum class Button {
    REFRESH_BTN,
    REFRESH_CONFIRM,
    REFRESH_CANCEL,
    BUY_CONFIRM,
    BUY_CANCEL,
    CONNECTION_TAP,
    BUY_ROW,
}

class TapPlan(
    val layout: ShopLayout,
    private val random: Random,
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
) {

    fun point(b: Button, rowY: Int = 0): Pair<Int, Int> = when (b) {
        Button.REFRESH_BTN -> layout.REFRESH_BTN
        Button.REFRESH_CONFIRM -> layout.REFRESH_CONFIRM
        Button.REFRESH_CANCEL -> layout.REFRESH_CANCEL
        Button.BUY_CONFIRM -> layout.BUY_CONFIRM
        Button.BUY_CANCEL -> layout.BUY_CANCEL
        Button.CONNECTION_TAP -> layout.CONNECTION_TAP
        Button.BUY_ROW -> Pair(layout.BUY_BTN_X, rowY)
    }

    fun jitterArea(b: Button, rowY: Int = 0): DoubleArray = when (b) {
        Button.CONNECTION_TAP -> {
            val (x, y) = layout.CONNECTION_TAP
            val (dx, dy) = ShopLayout.TAP_OFFSET_WIDE
            doubleArrayOf((x - dx).toDouble(), (y - dy).toDouble(), (x + dx).toDouble(), (y + dy).toDouble())
        }
        Button.BUY_ROW -> layout.BUY_ROW_BOX.let { box(it.cx.toDouble(), (rowY + it.cy).toDouble(), it) }
        else -> layout.BUTTON_BOXES.getValue(point(b)).let { box(it.cx.toDouble(), it.cy.toDouble(), it) }
    }

    private fun box(cx: Double, cy: Double, t: TapBox): DoubleArray {
        val hw = t.w * ShopLayout.TAP_BOX / 2
        val hh = t.h * ShopLayout.TAP_BOX / 2
        return doubleArrayOf(cx - hw, cy - hh, cx + hw, cy + hh)
    }

    fun tapPoint(b: Button, rowY: Int = 0): Pair<Double, Double> {
        val cx: Double
        val cy: Double
        val hw: Double
        val hh: Double
        when (b) {
            Button.CONNECTION_TAP -> {
                val (x, y) = layout.CONNECTION_TAP
                cx = x.toDouble()
                cy = y.toDouble()
                hw = ShopLayout.TAP_OFFSET_WIDE.first.toDouble()
                hh = ShopLayout.TAP_OFFSET_WIDE.second.toDouble()
            }
            Button.BUY_ROW -> {
                val t = layout.BUY_ROW_BOX
                cx = t.cx.toDouble()
                cy = (rowY + t.cy).toDouble()
                hw = t.w * ShopLayout.TAP_BOX / 2.0
                hh = t.h * ShopLayout.TAP_BOX / 2.0
            }
            else -> {
                val t = layout.BUTTON_BOXES.getValue(point(b))
                cx = t.cx.toDouble()
                cy = t.cy.toDouble()
                hw = t.w * ShopLayout.TAP_BOX / 2.0
                hh = t.h * ShopLayout.TAP_BOX / 2.0
            }
        }
        val x = cx + offset(random, hw, randomOffset)
        val y = cy + offset(random, hh, randomOffset)
        return Pair(x, maxOf(y, layout.LIST_TOP_Y.toDouble()))
    }

    fun delayMs(): Long = shopDelayMs(random, randomDelay)

    fun holdMs(): Long = shopHoldMs(random, randomDelay)

    val listPoint: Pair<Int, Int> get() = layout.LIST_POINT

    fun scrollJitter(v: Double): Double = v + offset(random, SCROLL_OFFSET, randomOffset)

    fun scrollShift(): Double = offset(random, SCROLL_OFFSET, randomOffset)

    companion object {
        const val FIXED_HOLD_MS = 50L
        val TAP_DELAY_MS = 80L..260L
        const val SHOP_DELAY_MODE_MS = 140.0
        val TAP_HOLD_MS = 50L..110L
        const val SHOP_HOLD_MODE_MS = 80.0
        val TOOL_DELAY_MS = 150L..450L
        const val TOOL_DELAY_MODE_MS = 250.0
        val TOOL_HOLD_MS = 60L..130L
        const val TOOL_HOLD_MODE_MS = 95.0
        val SCROLL_OFFSET = ShopLayout.SCROLL_OFFSET.first.toDouble()
        const val SWIPE_MS = 300L
        const val SWIPE_RETRY_MS = 600L

        /** One-draw inverse-CDF triangular sample in [lo, hi] (symmetric when mode is midpoint). */
        fun tri(random: Random, lo: Double, hi: Double, mode: Double = (lo + hi) / 2.0): Double {
            if (hi <= lo) return lo
            val m = mode.coerceIn(lo, hi)
            val u = random.nextDouble()
            if (u <= 0.0) return lo
            if (u >= 1.0) return hi
            val span = hi - lo
            val fc = (m - lo) / span
            return if (u < fc) lo + sqrt(u * span * (m - lo))
            else hi - sqrt((1.0 - u) * span * (hi - m))
        }

        fun shopDelayMs(random: Random, enabled: Boolean): Long =
            if (!enabled) 0L
            else tri(random, TAP_DELAY_MS.first.toDouble(), TAP_DELAY_MS.last.toDouble(), SHOP_DELAY_MODE_MS)
                .toLong().coerceIn(TAP_DELAY_MS)

        fun shopHoldMs(random: Random, enabled: Boolean): Long =
            if (!enabled) FIXED_HOLD_MS
            else tri(random, TAP_HOLD_MS.first.toDouble(), TAP_HOLD_MS.last.toDouble(), SHOP_HOLD_MODE_MS)
                .toLong().coerceIn(TAP_HOLD_MS)

        fun toolDelayMs(random: Random, enabled: Boolean, baseMs: Long = 0L): Long =
            if (!enabled) baseMs
            else baseMs + tri(random, TOOL_DELAY_MS.first.toDouble(), TOOL_DELAY_MS.last.toDouble(), TOOL_DELAY_MODE_MS)
                .toLong().coerceIn(TOOL_DELAY_MS)

        fun toolHoldMs(random: Random, enabled: Boolean): Long =
            if (!enabled) FIXED_HOLD_MS
            else tri(random, TOOL_HOLD_MS.first.toDouble(), TOOL_HOLD_MS.last.toDouble(), TOOL_HOLD_MODE_MS)
                .toLong().coerceIn(TOOL_HOLD_MS)

        fun offset(random: Random, halfSpan: Double, enabled: Boolean): Double =
            if (!enabled || halfSpan <= 0.0) 0.0 else tri(random, -halfSpan, halfSpan, 0.0)

        fun shiftDragY(y0: Double, y1: Double, dy: Double, maxY: Double): Pair<Double, Double> {
            val lo = minOf(y0, y1)
            val hi = maxOf(y0, y1)
            val clamped = dy.coerceIn(-lo, maxY - hi)
            return Pair(y0 + clamped, y1 + clamped)
        }
    }
}
