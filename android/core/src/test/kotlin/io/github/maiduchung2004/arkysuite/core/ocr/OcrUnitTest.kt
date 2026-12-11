package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** SPEC.md 6.1.7: the tests/test_numbers.py cases and the NumberReader accept rules. */
class OcrUnitTest {
    private val assets get() = ShopAssets.shared

    private fun frame(name: String): Img {
        VisionFixtures.fixturesOrSkip()
        return VisionFixtures.png("images/ss/$name")
    }

    private class StubGlyphs(t: GlyphTemplates, val answer: Long?) : GlyphReader(t) {
        override fun read(img: Img, box: Rect): Long? = answer
    }

    @Test
    fun knnSplitIsVetoedByGlyphReader() {
        // 15/11, 960 px window: kNN splits "171,184,100" into "17" and is sure; the glyph reader reads it all
        val img = frame("live_20261115_960/gold_171184100_knn17.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.first
        val k = v.numbers.readKnnEx(img, box)
        assertEquals(17L, k.value)
        assertEquals(true, k.sure)
        assertEquals(171_184_100L, v.numbers.glyphs.read(img, box))
        assertNull(v.numbers.read(img, box))
        assertEquals(24_174L, v.readResources(img).skystone)
    }

    @Test
    fun plusSignIsNotAOne() {
        // 17/11, 1024 px window: the white "+" on the Skystone icon once read as "119,844"
        val img = frame("live_20261117_1024/sky_19844_plus_sign.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.second
        assertEquals(19_844L, v.numbers.glyphs.read(img, box))
        assertEquals(19_844L, v.numbers.read(img, box))
    }

    @Test
    fun acceptRules() {
        val img = frame("shop_covenant.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.first
        assertEquals(138_191_818L, v.numbers.readKnnEx(img, box).value)
        fun reader(glyph: Long?) = NumberReader(assets.digits, StubGlyphs(assets.glyphs, glyph))
        // both readers agree -> value
        assertEquals(138_191_818L, reader(138_191_818L).read(img, box))
        // glyph reader disagrees -> null, even when kNN equals the expected value
        assertNull(reader(138_191_817L).read(img, box, accept = 138_191_818L))
        // glyph reader reads nothing: accepted only when kNN equals the expected value
        assertNull(reader(null).read(img, box))
        assertNull(reader(null).read(img, box, accept = 1L))
        assertEquals(138_191_818L, reader(null).read(img, box, accept = 138_191_818L))
    }

    @Test
    fun componentsAndMedian() {
        // two blobs, 8-connected diagonal pixels join
        val w = 6
        val m = BooleanArray(w * 3)
        m[0] = true; m[w + 1] = true          // diagonal pair
        m[4] = true; m[2 * w + 4] = false
        val comps = Components.label8(m, w, 3)
        assertEquals(listOf(Component(0, 0, 2, 2, 2), Component(4, 0, 1, 1, 1)), comps)
        assertEquals(2.5, Segmenter.median(listOf(1.0, 4.0, 2.0, 3.0)), 0.0)
        assertEquals(2.0, Segmenter.median(listOf(3.0, 1.0, 2.0)), 0.0)
    }
}
