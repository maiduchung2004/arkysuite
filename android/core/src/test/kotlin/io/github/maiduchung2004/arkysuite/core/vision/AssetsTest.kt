package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** SPEC.md 6.1.1: every resource loads, md5s equal manifest.json (checked inside load()), shapes are right. */
class AssetsTest {
    @Test
    fun loadsAndMatchesManifest() {
        val a = ShopAssets.load()
        assertEquals(3, a.items.size)
        for (item in Item.entries) {
            val icon = a.items.getValue(item)
            assertEquals(57, icon.width); assertEquals(57, icon.height); assertEquals(3, icon.channels)
            val pops = a.popupItems.getValue(item)
            assertEquals(listOf(55, 57, 59), pops.map { it.width })
            assertEquals(listOf(55, 57, 59), pops.map { it.height })
        }
        assertEquals(24, a.coin.width); assertEquals(24, a.coin.height)
        assertEquals(86, a.connRetry.width); assertEquals(42, a.connRetry.height)
        assertEquals(272, a.buyPopup.width); assertEquals(26, a.buyPopup.height)
        assertEquals(170, a.refreshPopup.width); assertEquals(26, a.refreshPopup.height)
        assertEquals(18, a.resGold.width); assertEquals(18, a.resGold.height)
        assertEquals(17, a.resStone.width); assertEquals(19, a.resStone.height)
        assertEquals(126, a.shopMark.width); assertEquals(32, a.shopMark.height)
    }

    @Test
    fun knnAndGlyphs() {
        val a = ShopAssets.load()
        assertTrue("digits.n=${a.digits.n}", a.digits.n >= 2000)
        assertEquals(192, a.digits.dim)
        assertTrue(a.digits.labels.all { it in 0..9 })
        assertEquals((0..9).toSet(), a.digits.labels.map { it.toInt() }.toSet())
        assertTrue("glyphs.size=${a.glyphs.list.size}", a.glyphs.list.size >= 20)
        assertEquals((0..9).toSet(), a.glyphs.list.map { it.first }.toSet())
        assertTrue(a.glyphs.list.sumOf { it.second.data.size } > 1000)
    }
}
