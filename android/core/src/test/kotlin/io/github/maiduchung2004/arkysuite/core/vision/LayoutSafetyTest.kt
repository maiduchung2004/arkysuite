package io.github.maiduchung2004.arkysuite.core.vision

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LayoutSafetyTest {
    private val L = ShopLayout.PC
    private val zone = ShopLayout.PANEL_SAFE_ZONE

    private fun box(b: TapBox, dy: Int = 0) = Rect(b.cx - (b.w + 1) / 2, b.cy + dy - (b.h + 1) / 2, b.cx + (b.w + 1) / 2 + 1, b.cy + dy + (b.h + 1) / 2 + 1)

    private fun regions(): Map<String, Rect> {
        val m = linkedMapOf(
            "TOPBAR_REGION" to L.TOPBAR_REGION, "ICON_REGION" to L.ICON_REGION, "POPUP_ICON_REGION" to L.POPUP_ICON_REGION,
            "SHOP_MARK_REGION" to L.SHOP_MARK_REGION, "BUY_POPUP_REGION" to L.BUY_POPUP_REGION,
            "REFRESH_POPUP_REGION" to L.REFRESH_POPUP_REGION, "COIN_REGION" to L.COIN_REGION,
            "CONN_RETRY_REGION" to L.CONN_RETRY_REGION,
            "BUY_COLOR" to Rect(L.BUY_COLOR_X.first, 0, L.BUY_COLOR_X.second, L.baseH),
            "ROW_ICONS" to Rect(L.ICON_X, 0, L.ICON_X + L.ICON_SIZE, L.baseH),
            "CONN_EDGE_TOP" to Rect(L.CONN_X.first, L.CONN_EDGES.first - 3, L.CONN_X.second, L.CONN_EDGES.first + 3),
            "CONN_EDGE_BOTTOM" to Rect(L.CONN_X.first, L.CONN_EDGES.second - 3, L.CONN_X.second, L.CONN_EDGES.second + 3),
            "CONN_PLAIN" to Rect(L.CONN_X.first, L.CONN_PLAIN_Y.first, L.CONN_X.second, L.CONN_PLAIN_Y.second),
            "CONN_BAND_ROW" to Rect(L.CONN_X.first, L.CONN_BAND_ROW, L.CONN_X.second, L.CONN_BAND_ROW + 1),
            "CONNECTION_TAP" to Rect(L.CONNECTION_TAP.first - 40, L.CONNECTION_TAP.second - 10, L.CONNECTION_TAP.first + 41, L.CONNECTION_TAP.second + 11),
            "LIST_SWIPE" to Rect(L.LIST_POINT.first - 25, 0, L.LIST_POINT.first + 26, L.baseH),
            "BUY_ROWS" to Rect(L.BUY_ROW_BOX.cx - (L.BUY_ROW_BOX.w + 1) / 2, 0, L.BUY_ROW_BOX.cx + (L.BUY_ROW_BOX.w + 1) / 2 + 1, L.baseH),
        )
        for ((y0, y1) in L.MOTION_COLUMNS) m["MOTION_$y0"] = Rect(y0, L.MOTION_Y.first, y1, L.MOTION_Y.second)
        for ((p, b) in L.BUTTON_BOXES) {
            m["BUTTON_${p.first}_${p.second}"] = box(b)
            m["SETTLE_${p.first}_${p.second}"] = Rect(p.first - 75, p.second - 22, p.first + 75, p.second + 22)
        }
        return m
    }

    @Test
    fun panelZoneTouchesNothing() {
        for ((name, r) in regions()) assertFalse("PANEL_SAFE_ZONE intersects $name $r", zone.intersects(r))
        assertTrue(zone.x0 >= 0 && zone.y0 >= L.LIST_TOP_Y && zone.x1 <= L.baseW && zone.y1 <= L.baseH)
    }

    @Test
    fun tapBoxesInsideFrame() {
        for ((p, b) in L.BUTTON_BOXES) {
            val jx = ShopLayout.TAP_BOX * b.w / 2
            val jy = ShopLayout.TAP_BOX * b.h / 2
            assertTrue("$p x", b.cx - jx >= 0 && b.cx + jx < L.baseW)
            assertTrue("$p y", b.cy - jy >= L.LIST_TOP_Y && b.cy + jy < L.baseH)
            assertTrue("$p outside its box", box(b).contains(p.first.toDouble(), p.second.toDouble()))
        }
        val rb = L.BUY_ROW_BOX
        for (by in (L.LIST_TOP_COIN_Y + L.COIN_TO_BUY - 6)..(L.LIST_BOTTOM_COIN_Y + L.COIN_TO_BUY + 6)) {
            val cy = by + rb.cy
            assertTrue("row $by", cy - ShopLayout.TAP_BOX * rb.h / 2 >= L.LIST_TOP_Y && cy + ShopLayout.TAP_BOX * rb.h / 2 < L.baseH)
            assertTrue(rb.cx - ShopLayout.TAP_BOX * rb.w / 2 >= 0 && rb.cx + ShopLayout.TAP_BOX * rb.w / 2 < L.baseW)
        }
        val (cx, cy) = L.CONNECTION_TAP
        assertTrue(cx - 40 >= 0 && cy - 10 >= L.LIST_TOP_Y && cx + 40 < L.baseW && cy + 10 < L.baseH)
    }

    @Test
    fun pcValuesAndWideShift() {
        assertEquals(Rect(377, 0, ShopLayout.PC_W, 50), L.TOPBAR_REGION)
        assertEquals(Pair(164, 495), L.REFRESH_BTN)
        assertEquals(TapBox(560, 345, 148, 45), L.BUTTON_BOXES[L.REFRESH_CONFIRM])
        val w = ShopLayout.forWidth(1200, emptyMap())
        assertEquals(Rect(377 + 120, 0, 1200, 50), w.TOPBAR_REGION)
        assertEquals(Pair(612 + 120, 382), w.BUY_CONFIRM)
        assertEquals(TapBox(561 + 120, 382, 226, 44), w.BUTTON_BOXES[w.BUY_CONFIRM])
        assertEquals(Pair(20, 1180), w.CONN_X)
        val left = ShopLayout.forWidth(1200, mapOf("REFRESH_BTN" to Anchor.LEFT, "COIN_REGION" to Anchor.RIGHT))
        assertEquals(Pair(164, 495), left.REFRESH_BTN)
        assertEquals(Rect(790 + 240, 0, 845 + 240, ShopLayout.PC_H), left.COIN_REGION)
        assertTrue(ShopLayout.forWidth(ShopLayout.PC_W, emptyMap()) === ShopLayout.PC)
    }

    @Test
    fun sharedConstants() {
        assertEquals(0.80, ShopLayout.POPUP_ITEM_THRESHOLD, 0.0)
        assertEquals(3.0, ShopLayout.STILL_DIFF, 0.0)
        assertEquals(1.0, ShopLayout.SETTLE_CALM, 0.0)
        assertEquals(51, L.COIN_TO_BUY)
        assertEquals(10, ShopLayout.BLACK_MAX)
        assertEquals(Pair(154, 384), L.CONN_EDGES)
        assertEquals(368, L.CONN_BAND_ROW)
        assertEquals(Pair(298, 376), L.CONN_PLAIN_Y)
        assertEquals(Pair(20, 940), L.CONN_X)
    }
}
