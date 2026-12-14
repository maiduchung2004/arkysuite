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

/** SPEC.md 6.1.7: the tests/test_numbers.py cases and the NumberReader accept rules. */
class OcrUnitTest {
    private val assets get() = ShopAssets.shared

    private fun frame(name: String): Img {
        VisionFixtures.fixturesOrSkip()
        return VisionFixtures.png("images/ss/$name")
    }

    /** A glyph reader that reads [answer] with the digit margins [gaps] (null: none) wherever it looks. */
    private class StubGlyphs(t: GlyphTemplates, val answer: Long?, val gaps: List<Double>? = null) : GlyphReader(t) {
        override fun readEx(img: Img, box: Rect): Pair<Long?, List<Double>?> = Pair(answer, if (answer == null) null else gaps)
    }

    @Test
    fun knnSplitIsVetoedByGlyphReader() {
        // 15/11, 960 px window: kNN splits "171,184,100" into "17" and is sure; the glyph reader reads it all
        val img = frame("regressions/gold_171184100_knn17.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(img)!!.first
        val k = v.numbers.readKnnEx(img, box)
        assertEquals(17L, k.value)
        assertEquals(true, k.sure)
        assertEquals(171_184_100L, v.numbers.glyphs.read(img, box))
        assertNull(v.numbers.read(img, box))
        // the read box is cut on bright columns, not on the kNN tokens: the whole number stays in it, still vetoed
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
        // bright columns (255) on black, rows 0..9: a "number" at 3..5 and 12..13 (gap 6), art from 13 + END_GAP on
        val w = 60
        fun img(vararg cols: Int): Img {
            val d = ByteArray(w * 10 * 3)
            for (x in cols) for (y in 0 until 10) for (c in 0 until 3) d[(y * w + x) * 3 + c] = 255.toByte()
            return Img(w, 10, 3, d)
        }
        val box = Rect(0, 0, w, 10)
        val art = 13 + OcrConst.END_GAP + 1
        assertEquals(Rect(0, 0, 14 + OcrConst.END_PAD, 10), Segmenter.cutAfterNumber(img(3, 4, 5, 12, 13, art), box))
        // a run one column shorter than END_GAP stays inside the number
        assertEquals(Rect(0, 0, art + OcrConst.END_PAD, 10), Segmenter.cutAfterNumber(img(3, 4, 5, 12, 13, art - 1), box))
        // blank columns before the number do not end it; never wider than the box; no bright column: the box as it is
        assertEquals(box, Segmenter.cutAfterNumber(img(50, 55, 59), box))
        assertEquals(box, Segmenter.cutAfterNumber(img(), box))
    }

    @Test
    fun dimmedLastGroupIsNotReadAsAPrefix() {
        // a fade that takes the last group of "138,191,818" below WHITE_THRESHOLD but not the rest: kNN no longer sees
        // it and reads "138,191"; the cut keeps the dimmed digits in the box (CUT_THRESHOLD), the glyph reader finds
        // them there and vetoes the read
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
        // 17/11, 1024 px window: the white "+" on the Skystone icon once read as "119,844"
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
        // both readers agree -> value
        assertEquals(210_685_606L, reader(210_685_606L).read(img, box))
        // glyph reader disagrees -> null, even when kNN equals the expected value
        assertNull(reader(210_685_605L).read(img, box, accept = 210_685_606L))
        // glyph reader reads nothing: accepted only when kNN equals the expected value
        assertNull(reader(null).read(img, box))
        assertNull(reader(null).read(img, box, accept = 1L))
        assertEquals(210_685_606L, reader(null).read(img, box, accept = 210_685_606L))
    }

    /**
     * kNN samples of [img]'s own Gold digits (each digit's exact vector with its label, so its distance is 0) plus one
     * sample of another label at mean L1 [margin] from the digit at [index]: that digit's kNN margin is [margin].
     */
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
        // 13/12, BlueStacks 1920 x 1080: a "5" of the Gold 0.012 from "6" (under MIN_MARGIN 0.02), the glyph reader
        // right and sure: read with AGREE_MARGIN 0.01 (ocr.py); null in the old rule. Here the "3" of 138,191,818 at 0.015
        val img = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val box = v0().resourceBoxes(img)!!.first
        fun reader(margin: Float, glyph: Long?) = NumberReader(knnWithMargin(img, box, 1, margin), StubGlyphs(assets.glyphs, glyph))
        val k = reader(0.015f, null).readKnnEx(img, box)
        assertEquals(210_685_606L, k.value)
        assertEquals(false, k.sure)
        assertEquals(0.015, k.margins[1], 1e-4)
        assertEquals(210_685_606L, reader(0.015f, 210_685_606L).read(img, box))
        // under AGREE_MARGIN: null even when both agree
        assertNull(reader(0.005f, 210_685_606L).read(img, box))
        // the glyph reader reads another number or nothing: an unsure kNN is never accepted, even the expected value
        assertNull(reader(0.015f, 210_685_605L).read(img, box, accept = 210_685_606L))
        assertNull(reader(0.015f, null).read(img, box, accept = 210_685_606L))
        // sure kNN: the accept rule as before
        assertEquals(210_685_606L, reader(0.05f, null).read(img, box, accept = 210_685_606L))
    }

    @Test
    fun glyphSureDigitNeedsNoKnnMargin() {
        // 13/12, BlueStacks 1512 x 1080, Gold 205,452,924 after 3 refreshes: the "5"s at kNN margin 0.009 / 0.023 from
        // "6", glyph margin 0.076 / 0.092 (GLYPH_SURE 0.06): read (ocr.py GLYPH_SURE); null in the old rule. Here the
        // "3" of 138,191,818 at kNN 0.005, under AGREE_MARGIN
        val img = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val box = v0().resourceBoxes(img)!!.first
        fun gaps(at1: Double) = List(9) { if (it == 1) at1 else 0.2 }
        fun reader(glyph: Long?, g: List<Double>?) =
            NumberReader(knnWithMargin(img, box, 1, 0.005f), StubGlyphs(assets.glyphs, glyph, g))
        assertEquals(210_685_606L, reader(210_685_606L, gaps(0.07)).read(img, box))
        // the glyph reader less sure of that digit, no glyph margins, another digit count or another number: null
        assertNull(reader(210_685_606L, gaps(0.05)).read(img, box))
        assertNull(reader(210_685_606L, null).read(img, box))
        assertNull(reader(210_685_606L, gaps(0.07).dropLast(1)).read(img, box))
        assertNull(reader(210_685_605L, gaps(0.07)).read(img, box, accept = 210_685_606L))
        assertNull(reader(null, null).read(img, box, accept = 210_685_606L))
        // the rule itself
        assertTrue(NumberReader.agrees(listOf(0.009, 0.003), listOf(0.076, 0.092)))
        assertTrue(NumberReader.agrees(listOf(0.012, 0.03), listOf(0.05, 0.05)))
        assertTrue(!NumberReader.agrees(listOf(0.007, 0.03), listOf(0.043, 0.2)))
        assertTrue(!NumberReader.agrees(listOf(0.03, 0.03), listOf(0.2)))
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

    @Test
    fun darkBackgroundTrailingGradientIgnoredByGlyphReader() {
        val src = frame("epic_seven_1.0.1053/shop_top_fp_960x540.png")
        val v = RealShopVision(assets)
        val box = v.resourceBoxes(src)!!.first
        val data = src.data.copyOf()
        // Paint a faint dark vertical stripe (below WHITE_THRESHOLD) just after the last digit of Gold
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
