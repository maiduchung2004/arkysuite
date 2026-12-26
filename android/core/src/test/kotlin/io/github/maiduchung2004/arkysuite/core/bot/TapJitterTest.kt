package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class TapJitterTest {
    private val n = 10_000

    @Test fun timingConstantsArePinned() {
        assertEquals(300L, TapPlan.SWIPE_MS)
        assertEquals(600L, TapPlan.SWIPE_RETRY_MS)
        assertEquals(50L, TapPlan.FIXED_HOLD_MS)
        assertEquals(80L..260L, TapPlan.TAP_DELAY_MS)
        assertEquals(50L..110L, TapPlan.TAP_HOLD_MS)
        assertEquals(150L..450L, TapPlan.TOOL_DELAY_MS)
        assertEquals(60L..130L, TapPlan.TOOL_HOLD_MS)
        assertEquals(50L, ShopBot.STABLE_POLL_MS)
        assertEquals(50L, ShopBot.SETTLE_POLL_MS)
        assertEquals(25L, ShopBot.POLL_MS)
        assertEquals(2_500L, ShopBot.ANSWER_WAIT)
        assertEquals(3, ShopBot.TAPS)
        assertEquals(15_000L, ShopBot.COVERED_WAIT)
        assertEquals(30_000L, ShopBot.STILL_WAIT)
        assertEquals(60_000L, ShopBot.UNKNOWN_WAIT)
        assertEquals(60_000L, ShopBot.CONNECTION_WAIT)
        assertEquals(5_000L, ShopBot.CONNECTION_TAP_EVERY)
        assertEquals(15_000L, ShopBot.SERVER_TIMEOUT)
        assertEquals(500L, ShopBot.BUTTON_GONE)
        assertEquals(300L, ShopBot.CONFIRM_AFTER_SEEN)
        assertEquals(4_000L, ShopBot.READ_WAIT)
        assertEquals(1_000L, ShopBot.READ_WAIT_AGAIN)
        assertEquals(2_000L, ShopBot.UNREAD_AFTER)
        assertEquals(1_500L, ShopBot.MISMATCH_AFTER)
        val plan = TapPlan(ShopLayout.PC, Random(0))
        assertEquals(false, plan.randomDelay); assertEquals(false, plan.randomOffset)
    }

    private fun check(layout: ShopLayout, seed: Int) {
        val plan = TapPlan(layout, Random(seed), randomDelay = true, randomOffset = true)
        val rowYs = FakeGame.TOP_BUY_Y + FakeGame.BOTTOM_BUY_Y + 60
        for (b in Button.entries) {
            for (rowY in if (b == Button.BUY_ROW) rowYs else listOf(0)) {
                val (px, py) = plan.point(b, rowY)
                val (hx, hy) = when (b) {
                    Button.CONNECTION_TAP -> Pair(40.0, 10.0)
                    Button.BUY_ROW -> Pair(layout.BUY_ROW_BOX.w * 0.4, layout.BUY_ROW_BOX.h * 0.4)
                    else -> layout.BUTTON_BOXES.getValue(Pair(px, py)).let { Pair(it.w * 0.4, it.h * 0.4) }
                }
                val (cx, cy) = when (b) {
                    Button.CONNECTION_TAP -> Pair(px.toDouble(), py.toDouble())
                    Button.BUY_ROW -> Pair(layout.BUY_ROW_BOX.cx.toDouble(), (rowY + 1).toDouble())
                    else -> layout.BUTTON_BOXES.getValue(Pair(px, py)).let { Pair(it.cx.toDouble(), it.cy.toDouble()) }
                }
                var minX = Double.MAX_VALUE; var maxX = -Double.MAX_VALUE
                repeat(n) {
                    val (x, y) = plan.tapPoint(b, rowY)
                    assertTrue("$b x=$x", x >= cx - hx - 1e-9 && x <= cx + hx + 1e-9)
                    assertTrue("$b y=$y", y >= 55.0)
                    assertTrue("$b y=$y", y <= maxOf(cy + hy, 55.0) + 1e-9 && (y >= cy - hy - 1e-9 || y == 55.0))
                    assertTrue(x >= 0 && x < layout.baseW && y < layout.baseH)
                    minX = minOf(minX, x); maxX = maxOf(maxX, x)
                }
                assertTrue("$b spread", maxX - minX > hx)
            }
        }
        repeat(n) {
            assertTrue(plan.delayMs() in TapPlan.TAP_DELAY_MS)
            assertTrue(plan.holdMs() in TapPlan.TAP_HOLD_MS)
            val x = plan.scrollJitter(plan.listPoint.first.toDouble())
            assertTrue(x >= plan.listPoint.first - 25.0 && x <= plan.listPoint.first + 25.0)
        }
        val fast = TapPlan(layout, Random(seed))
        assertEquals(0L, fast.delayMs())
        assertEquals(TapPlan.FIXED_HOLD_MS, fast.holdMs())
        assertEquals(fast.listPoint.first.toDouble(), fast.scrollJitter(fast.listPoint.first.toDouble()), 1e-9)
        val p1 = fast.tapPoint(Button.REFRESH_CONFIRM)
        val p2 = fast.tapPoint(Button.REFRESH_CONFIRM)
        assertEquals(p1, p2)
    }

    @Test fun triangularDistributionAndShiftDragY() {
        val rng = Random(20261227)
        val shopDelays = List(n) { TapPlan.shopDelayMs(rng, true) }
        val toolDelays = List(n) { TapPlan.toolDelayMs(rng, true, 200L) }
        val toolHolds = List(n) { TapPlan.toolHoldMs(rng, true) }
        assertTrue(shopDelays.all { it in TapPlan.TAP_DELAY_MS })
        assertTrue(toolDelays.all { it in 350L..650L })
        assertTrue(toolHolds.all { it in TapPlan.TOOL_HOLD_MS })
        assertTrue(shopDelays.average() in 152.0..168.0)
        assertTrue(toolDelays.average() in 475.0..492.0)
        assertEquals(200L, TapPlan.toolDelayMs(rng, false, 200L))
        assertEquals(TapPlan.FIXED_HOLD_MS, TapPlan.toolHoldMs(rng, false))

        var corners = 0
        repeat(n) {
            val x = TapPlan.offset(rng, 40.0, true)
            val y = TapPlan.offset(rng, 10.0, true)
            assertTrue(x in -40.0..40.0 && y in -10.0..10.0)
            if (kotlin.math.abs(x) > 20.0 && kotlin.math.abs(y) > 5.0) corners++
        }
        assertTrue("corner share ${corners.toDouble() / n}", corners.toDouble() / n < 0.08)

        assertEquals(Pair(180.0, 480.0), TapPlan.shiftDragY(160.0, 460.0, 20.0, 539.0))
        assertEquals(Pair(0.0, 450.0), TapPlan.shiftDragY(10.0, 460.0, -25.0, 539.0))
        assertEquals(Pair(169.0, 539.0), TapPlan.shiftDragY(160.0, 530.0, 25.0, 539.0))
    }

    @Test fun pcLayout() = check(ShopLayout.PC, 20261209)

    @Test fun wideLayoutShiftsCentreAnchors() {
        val wide = ShopLayout.forWidth(1200, emptyMap())
        check(wide, 42)
        val e = (1200 - ShopLayout.PC_W) / 2
        val plan = TapPlan(wide, Random(1))
        assertEquals(Pair(560 + e, 345), plan.point(Button.REFRESH_CONFIRM))
        assertEquals(Pair(894 + e, 300), plan.point(Button.BUY_ROW, 300))
    }

    @Test fun jitterAreasMissThePanelZone() {
        val z = ShopLayout.PANEL_SAFE_ZONE
        val plan = TapPlan(ShopLayout.PC, Random(3))
        for (b in Button.entries) {
            for (rowY in if (b == Button.BUY_ROW) listOf(60) + FakeGame.TOP_BUY_Y + FakeGame.BOTTOM_BUY_Y else listOf(0)) {
                val a = plan.jitterArea(b, rowY)
                val hit = a[0] < z.x1 && z.x0 < a[2] && maxOf(a[1], 55.0) < z.y1 && z.y0 < a[3]
                assertTrue("$b intersects the panel zone", !hit)
            }
        }
    }
}
