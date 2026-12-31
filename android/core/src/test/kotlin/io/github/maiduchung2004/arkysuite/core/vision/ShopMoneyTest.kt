package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.ShopBot
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShopMoneyTest {
    private class Size(val name: String, val vision: RealShopVision, val shops: List<Img>, val popups: Map<String, Img>) {
        fun saysPaid(a: Img, b: Img): Boolean = vision.balanceDiff(a, b) > ShopBot.BALANCE_DIFF
    }

    private fun sizes(): List<Size> {
        val files = VisionFixtures.fixturesOrSkip()["images"].arr().map { it.obj() }
            .filter { it["source"] == "ss" && (it["name"] as String).startsWith("$GAME/") }
            .groupBy { (it["name"] as String).substringAfterLast('_').removeSuffix(".png") }
        val out = files.mapNotNull { (size, entries) ->
            val raw = entries.associate {
                (it["name"] as String).substringAfter("$GAME/").substringBeforeLast('_') to it["raw"] as String
            }
            if (!raw.keys.containsAll(POPUPS)) return@mapNotNull null
            val shops = raw.filterKeys { it.startsWith("shop_top") || it.startsWith("shop_bottom") }.values.take(SHOPS)
                .map(VisionFixtures::pngNoCache)
            val geometry = checkNotNull(GeometryDetector.detect(shops.first(), 1.0)) { size }
            fun seen(full: Img) = FrameNormalizer().normalize(full, geometry)
            Size(size, RealShopVision.forGeometry(ShopAssets.shared, geometry), shops.map(::seen),
                POPUPS.associateWith { seen(VisionFixtures.pngNoCache(raw.getValue(it))) })
        }
        assertEquals(SIZES, out.size)
        return out
    }

    @Test
    fun moneyUnderThePopupIsComparedOnEverySize() {
        var compared = 0
        for (size in sizes()) {
            for ((a, one) in size.popups) for ((b, other) in size.popups) {
                val sameNumbers = a == b || setOf(a, b) == SAME_NUMBERS
                assertEquals("${size.name} $a $b ${size.vision.balanceDiff(one, other)}", !sameNumbers, size.saysPaid(one, other))
            }
            val area = size.vision.layout.BALANCE_REGION
            for (shop in size.shops) {
                val boxes = checkNotNull(size.vision.resourceBoxes(shop)) { size.name }
                for (box in listOf(boxes.first, boxes.second)) {
                    assertTrue("${size.name} $box", box.x0 >= area.x0 && box.x1 <= area.x1 && box.y0 >= area.y0 && box.y1 <= area.y1)
                }
            }
            val read = size.shops.map { size.vision.readResources(it) to VisionFixtures.dimmed(it, POPUP_SHADE) }
            for ((one, a) in read) for ((other, b) in read) {
                if (null in listOf(one.gold, one.skystone, other.gold, other.skystone) || one == other) continue
                compared++
                assertTrue("${size.name} $one $other ${size.vision.balanceDiff(a, b)}", size.saysPaid(a, b))
            }
        }
        assertTrue("$compared", compared > 0)
    }

    @Test
    fun loadingOverlayOnAPopupIsSeenOnEverySize() {
        val lowest = HashMap<String, Pair<Double, String>>()
        for (size in sizes()) for ((kind, img) in size.popups) {
            val v = size.vision
            val isRefresh = kind == "popup_refresh"
            val (match, header) = if (isRefresh) v.refreshPopupMatch(img) to v.assets.refreshPopup else v.buyPopupMatch(img) to v.assets.buyPopup
            val bright = ImgOps.meanInRect(img, match.x, match.y, match.x + header.width, match.y + header.height) / header.mean()
            println("popup brightness ${size.name} $kind ${"%.3f".format(bright)}")
            lowest.merge(if (isRefresh) "refresh" else "buy", bright to "${size.name} $kind") { a, b -> if (a.first <= b.first) a else b }
            val popup = if (isRefresh) v::isRefreshPopup else v::isBuyPopup
            val clear = if (isRefresh) v::isRefreshPopupClear else v::isBuyPopupClear
            assertTrue("${size.name} $kind $bright", clear(img))
            val dimmed = VisionFixtures.dimmed(img, 0.6)
            assertTrue("${size.name} $kind dimmed", popup(dimmed))
            assertFalse("${size.name} $kind dimmed is clear", clear(dimmed))
        }
        println("lowest popup brightness $lowest")
    }

    private companion object {
        const val GAME = "epic_seven_1.0.1057"
        const val SIZES = 15
        const val SHOPS = 12
        const val POPUP_SHADE = 0.149
        val SAME_NUMBERS = setOf("popup_buy_friendship", "popup_refresh")
        val POPUPS = setOf("popup_buy_covenant", "popup_buy_mystic") + SAME_NUMBERS
    }
}
