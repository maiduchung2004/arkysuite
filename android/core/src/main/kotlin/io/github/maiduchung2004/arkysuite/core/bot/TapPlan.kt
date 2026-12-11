package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.TapBox
import kotlin.random.Random

/** The tap targets of the bot (SPEC table 1.7.2). REFRESH_CONFIRM and BUY_CONFIRM are one-shot: never tapped twice. */
enum class Button {
    REFRESH_BTN,
    REFRESH_CONFIRM,
    REFRESH_CANCEL,
    BUY_CONFIRM,
    BUY_CANCEL,
    /** Jitter ±(40, 10) around the point (TAP_OFFSET_WIDE), not a box. */
    CONNECTION_TAP,
    /** One row's Buy button (BUY_BTN_X, by); box = BUY_ROW_BOX around (871, by + 1). */
    BUY_ROW,
}

/** Tap timing and position planning. [randomDelay] and [randomOffset] default to false (fastest safe mode):
 *  - randomDelay = false -> delay 0 ms, hold 45 ms; true -> delay 50-150 ms, hold 50-100 ms.
 *  - randomOffset = false -> exact button centre (clamped y >= LIST_TOP_Y); true -> uniform inside 80% of the box. */
class TapPlan(
    val layout: ShopLayout,
    private val random: Random,
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
) {

    /** The un-jittered point of a button (used for the settle region). */
    fun point(b: Button, rowY: Int = 0): Pair<Int, Int> = when (b) {
        Button.REFRESH_BTN -> layout.REFRESH_BTN
        Button.REFRESH_CONFIRM -> layout.REFRESH_CONFIRM
        Button.REFRESH_CANCEL -> layout.REFRESH_CANCEL
        Button.BUY_CONFIRM -> layout.BUY_CONFIRM
        Button.BUY_CANCEL -> layout.BUY_CANCEL
        Button.CONNECTION_TAP -> layout.CONNECTION_TAP
        Button.BUY_ROW -> Pair(layout.BUY_BTN_X, rowY)
    }

    /** The area a tap of [b] may land in, (x0, y0, x1, y1), before the y >= LIST_TOP_Y clamp. */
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

    /** Exact centre when [randomOffset] is false, else uniform inside 80% of the box around its centre, y >= 55. */
    fun tapPoint(b: Button, rowY: Int = 0): Pair<Double, Double> {
        val a = jitterArea(b, rowY)
        val x = if (randomOffset) uniform(a[0], a[2]) else (a[0] + a[2]) / 2.0
        val y = if (randomOffset) uniform(a[1], a[3]) else (a[1] + a[3]) / 2.0
        return Pair(x, maxOf(y, layout.LIST_TOP_Y.toDouble()))
    }

    /** 0 ms when [randomDelay] is false, else uniform 50-150 ms before each tap. */
    fun delayMs(): Long =
        if (randomDelay) uniform(TAP_DELAY_MS.first.toDouble(), TAP_DELAY_MS.last.toDouble()).toLong() else 0L

    /** 45 ms when [randomDelay] is false, else uniform 50-100 ms gesture duration. */
    fun holdMs(): Long =
        if (randomDelay) uniform(TAP_HOLD_MS.first.toDouble(), TAP_HOLD_MS.last.toDouble()).toLong() else FIXED_HOLD_MS

    /** The swipe anchor (LIST_POINT). */
    val listPoint: Pair<Int, Int> get() = layout.LIST_POINT

    /** Swipe start ±25 on an axis when [randomOffset] is true, else exact [v]. */
    fun scrollJitter(v: Double): Double = if (randomOffset) v + uniform(-SCROLL_OFFSET, SCROLL_OFFSET) else v

    private fun uniform(a: Double, b: Double): Double = if (b <= a) a else a + random.nextDouble() * (b - a)

    companion object {
        const val FIXED_HOLD_MS = 45L
        val TAP_DELAY_MS = 50L..150L
        val TAP_HOLD_MS = 50L..100L
        val SCROLL_OFFSET = ShopLayout.SCROLL_OFFSET.first.toDouble()
        const val SWIPE_MS = 300L
        const val SWIPE_RETRY_MS = 600L
    }
}
