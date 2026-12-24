package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class OcrUnitTest {
    private val assets get() = ShopAssets.shared

    private fun frame(name: String): Img {
        VisionFixtures.fixturesOrSkip()
        return VisionFixtures.png("images/ss/$name")
    }

    private class StubGlyphs(t: GlyphTemplates, val answer: Long?, val gaps: List<Double>? = null) : GlyphReader(t) {
        override fun readEx(img: Img, box: Rect): Pair<Long?, List<Double>?> = Pair(answer, if (answer == null) null else gaps)
    }

    @Test
    fun knnSplitIsVetoedByGlyphReader() {
        val img = frame("regressions/gold_171184100_knn17.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.first
        val k = v.numbers.readKnnEx(img, box)
        assertEquals(17L, k.value)
        assertEquals(true, k.sure)
        assertEquals(171_184_100L, v.numbers.glyphs.read(img, box))
        assertNull(v.numbers.read(img, box))
        val cut = Segmenter.cutAfterNumber(img, box)
        assertEquals(171_184_100L, v.numbers.glyphs.read(img, cut))
        val wide = RealShopVision(assets, wide = true)
        assertNull(wide.readResources(img).gold)
        assertEquals(24_174L, wide.readResources(img).skystone)
        assertNull(v.readResources(img).gold)
        assertEquals(24_174L, v.readResources(img).skystone)
    }

    @Test
    fun cutAfterNumber() {
        val w = 60
        fun img(vararg cols: Int): Img {
            val d = ByteArray(w * 10 * 3)
            for (x in cols) for (y in 0 until 10) for (c in 0 until 3) d[(y * w + x) * 3 + c] = 255.toByte()
            return Img(w, 10, 3, d)
        }
        val box = Rect(0, 0, w, 10)
        val art = 13 + OcrConst.END_GAP + 1
        assertEquals(Rect(0, 0, 14 + OcrConst.END_PAD, 10), Segmenter.cutAfterNumber(img(3, 4, 5, 12, 13, art), box))
        assertEquals(Rect(0, 0, art + OcrConst.END_PAD, 10), Segmenter.cutAfterNumber(img(3, 4, 5, 12, 13, art - 1), box))
        assertEquals(box, Segmenter.cutAfterNumber(img(50, 55, 59), box))
        assertEquals(box, Segmenter.cutAfterNumber(img(), box))
    }

    @Test
    fun dimmedLastGroupIsNotReadAsAPrefix() {
        val src = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val box = RealShopVision(assets).resourceBoxes(src)!!.first
        val lastComma = Segmenter.segment(src, box)!!.tokens.last { it is Token.Comma }
        val data = src.data.copyOf()
        for (y in box.y0 until box.y1) for (x in box.x0 + lastComma.x0 until box.x1) for (c in 0 until 3) {
            val i = (y * src.width + x) * 3 + c
            data[i] = ((data[i].toInt() and 0xFF) * 150 / 255).toByte()
        }
        val img = Img(src.width, src.height, 3, data)
        val v = RealShopVision(assets, wide = true)
        val cut = Segmenter.cutAfterNumber(img, box)
        val k = v.numbers.readKnnEx(img, cut)
        assertEquals(210_685L, k.value)
        assertEquals(true, k.sure)
        assertTrue(v.numbers.glyphs.read(img, cut) != 210_685L)
        assertNull(v.readResources(img).gold)
    }

    @Test
    fun plusSignIsNotAOne() {
        val img = frame("regressions/sky_19844_plus_sign.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.second
        assertEquals(19_844L, v.numbers.glyphs.read(img, box))
        assertEquals(19_844L, v.numbers.read(img, box))
    }

    @Test
    fun acceptRules() {
        val img = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.first
        assertEquals(210_685_606L, v.numbers.readKnnEx(img, box).value)
        fun reader(glyph: Long?) = NumberReader(assets.digits, StubGlyphs(assets.glyphs, glyph))
        assertEquals(210_685_606L, reader(210_685_606L).read(img, box))
        assertNull(reader(210_685_605L).read(img, box, accept = 210_685_606L))
        assertNull(reader(null).read(img, box))
        assertNull(reader(null).read(img, box, accept = 1L))
        assertEquals(210_685_606L, reader(null).read(img, box, accept = 210_685_606L))
    }

    private fun knnWithMargin(img: Img, box: Rect, index: Int, margin: Float): KnnSamples {
        val digits = Segmenter.segment(img, box)!!.tokens.filterIsInstance<Token.Digit>()
        val text = v0().numbers.readKnnEx(img, box).value.toString()
        val dim = OcrConst.GLYPH_W * OcrConst.GLYPH_H
        val vecs = digits.map { it.vec } + listOf(FloatArray(dim) { digits[index].vec[it] + margin })
        val wrong = (text[index].digitToInt() + 1) % 10
        val labels = text.map { it.digitToInt().toByte() } + listOf(wrong.toByte())
        val x = FloatArray(vecs.size * dim)
        for ((i, vec) in vecs.withIndex()) vec.copyInto(x, i * dim)
        return KnnSamples(vecs.size, dim, labels.toByteArray(), x)
    }

    private fun v0() = RealShopVision(assets)

    @Test
    fun unsureKnnDigitAcceptedOnlyWhenGlyphReaderAgrees() {
        val img = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val box = v0().resourceBoxes(img)!!.first
        fun reader(margin: Float, glyph: Long?) = NumberReader(knnWithMargin(img, box, 1, margin), StubGlyphs(assets.glyphs, glyph))
        val k = reader(0.015f, null).readKnnEx(img, box)
        assertEquals(210_685_606L, k.value)
        assertEquals(false, k.sure)
        assertEquals(0.015, k.margins[1], 1e-4)
        assertEquals(210_685_606L, reader(0.015f, 210_685_606L).read(img, box))
        assertNull(reader(0.005f, 210_685_606L).read(img, box))
        assertNull(reader(0.015f, 210_685_605L).read(img, box, accept = 210_685_606L))
        assertNull(reader(0.015f, null).read(img, box, accept = 210_685_606L))
        assertEquals(210_685_606L, reader(0.05f, null).read(img, box, accept = 210_685_606L))
    }

    @Test
    fun glyphSureDigitNeedsNoKnnMargin() {
        val img = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val box = v0().resourceBoxes(img)!!.first
        fun gaps(at1: Double) = List(9) { if (it == 1) at1 else 0.2 }
        fun reader(glyph: Long?, g: List<Double>?) =
            NumberReader(knnWithMargin(img, box, 1, 0.005f), StubGlyphs(assets.glyphs, glyph, g))
        assertEquals(210_685_606L, reader(210_685_606L, gaps(0.07)).read(img, box))
        assertNull(reader(210_685_606L, gaps(0.05)).read(img, box))
        assertNull(reader(210_685_606L, null).read(img, box))
        assertNull(reader(210_685_606L, gaps(0.07).dropLast(1)).read(img, box))
        assertNull(reader(210_685_605L, gaps(0.07)).read(img, box, accept = 210_685_606L))
        assertNull(reader(null, null).read(img, box, accept = 210_685_606L))
        assertTrue(NumberReader.agrees(listOf(0.009, 0.003), listOf(0.076, 0.092)))
        assertTrue(NumberReader.agrees(listOf(0.012, 0.03), listOf(0.05, 0.05)))
        assertTrue(!NumberReader.agrees(listOf(0.007, 0.03), listOf(0.043, 0.2)))
        assertTrue(!NumberReader.agrees(listOf(0.03, 0.03), listOf(0.2)))
    }

    @Test
    fun touchingDigitsAreCutAtTheirDarkestColumn() {
        val w = 40
        val gray = ByteArray(w * 20)
        fun paint(cols: IntRange, rows: IntRange, level: Int) {
            for (y in rows) for (x in cols) gray[y * w + x] = level.toByte()
        }
        paint(5..11, 3..14, 240)
        paint(12..12, 8..9, 190)
        paint(13..19, 4..14, 240)
        val img = Img(w, 20, 1, gray)
        val box = Rect(0, 0, w, 20)
        assertNull(Segmenter.segment(img, box))
        assertEquals(listOf(Rect(5, 3, 12, 15), Rect(12, 4, 20, 15)), Segmenter.splitJoined(img, 5, 3, 15, 12))
        assertEquals(listOf(5 to 12, 12 to 20), Segmenter.segment(img, box, joined = true)!!.tokens.map { it.x0 to it.x1 })
        assertEquals(listOf(Rect(5, 3, 14, 15)), Segmenter.splitJoined(img, 5, 3, 9, 12))
    }

    @Test
    fun halfPixelViewsRoundUpAndKeepTheBox() {
        val img = Img(4, 8, 1, ByteArray(32) { (it * it % 251).toByte() })
        fun at(x: Int, y: Int) = img.get(x, y)
        fun mid(a: Int, b: Int) = (a + b + 1) shr 1
        val box = Rect(1, 4, 4, 5)
        val (right, rightBox) = NumberReader.halfPixelView(img, box, 1, 0)
        assertEquals(Rect(0, 3, 2, 4), rightBox)
        assertEquals(listOf(2, 7), listOf(right.width, right.height))
        assertEquals(mid(at(2, 3), at(3, 3)), right.get(1, 2))
        val (both, bothBox) = NumberReader.halfPixelView(img, Rect(0, 1, 2, 3), 1, 1)
        assertEquals(Rect(0, 1, 2, 3), bothBox)
        assertEquals(listOf(2, 6), listOf(both.width, both.height))
        assertEquals(mid(mid(at(1, 2), at(2, 2)), mid(at(1, 3), at(2, 3))), both.get(1, 2))
    }

    @Test
    fun viewsAreAcceptedWhenTwoAgreeAndNoneDiffers() {
        assertEquals(7L, NumberReader.sameInViews(listOf(7L, null, 7L)))
        assertEquals(7L, NumberReader.sameInViews(listOf(7L, 7L, 7L)))
        for (values in listOf(listOf(7L, null, null), listOf(7L, 7L, 8L), listOf(null, null, null))) assertNull(NumberReader.sameInViews(values))
    }

    @Test
    fun componentsAndMedian() {
        val w = 6
        val m = BooleanArray(w * 3)
        m[0] = true; m[w + 1] = true
        m[4] = true; m[2 * w + 4] = false
        val comps = Components.label8(m, w, 3)
        assertEquals(listOf(Component(0, 0, 2, 2, 2), Component(4, 0, 1, 1, 1)), comps)
        assertEquals(2.5, Segmenter.median(listOf(1.0, 4.0, 2.0, 3.0)), 0.0)
        assertEquals(2.0, Segmenter.median(listOf(3.0, 1.0, 2.0)), 0.0)
    }

    @Test
    fun darkBackgroundTrailingGradientIgnoredByGlyphReader() {
        val src = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(src)!!.first
        val data = src.data.copyOf()
        for (y in box.y0 + 2 until box.y1 - 2) {
            for (x in box.x1 - 5 until box.x1 - 2) {
                for (c in 0 until 3) data[(y * src.width + x) * 3 + c] = 45
            }
        }
        val modified = Img(src.width, src.height, 3, data)
        assertEquals(210_685_606L, v.numbers.glyphs.read(modified, box))
        assertEquals(210_685_606L, v.numbers.read(modified, box))
    }
}
