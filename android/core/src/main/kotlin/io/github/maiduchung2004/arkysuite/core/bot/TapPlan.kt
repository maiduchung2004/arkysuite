package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.TapBox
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
        val a = jitterArea(b, rowY)
        val x = if (randomOffset) uniform(a[0], a[2]) else (a[0] + a[2]) / 2.0
        val y = if (randomOffset) uniform(a[1], a[3]) else (a[1] + a[3]) / 2.0
        return Pair(x, maxOf(y, layout.LIST_TOP_Y.toDouble()))
    }

    fun delayMs(): Long =
        if (randomDelay) uniform(TAP_DELAY_MS.first.toDouble(), TAP_DELAY_MS.last.toDouble()).toLong() else 0L

    fun holdMs(): Long =
        if (randomDelay) uniform(TAP_HOLD_MS.first.toDouble(), TAP_HOLD_MS.last.toDouble()).toLong() else FIXED_HOLD_MS

    val listPoint: Pair<Int, Int> get() = layout.LIST_POINT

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
