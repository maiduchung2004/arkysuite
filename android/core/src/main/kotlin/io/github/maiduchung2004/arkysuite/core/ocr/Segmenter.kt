package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.Rect

/** OCR constants (SPEC.md 2.3, ocr.py GLYPH .. MAX_START). */
object OcrConst {
    const val GLYPH_W = 12
    const val GLYPH_H = 16
    const val WHITE_THRESHOLD = 170
    const val GLYPH_MIN_SCORE = 0.70
    const val GLYPH_MARGIN = 0.04
    const val MAX_GAP = 8
    const val EDGE = 2
    const val MAX_START = 9
    const val MIN_MARGIN = 0.02
    /** NumberReader.agrees: kNN margin enough when the glyph reader reads the same number (ocr.py AGREE_MARGIN; 13/12,
     *  BlueStacks 1920 x 1080: a "5" of the Gold 0.012 to 0.018 from "6", the glyph reader right). */
    const val AGREE_MARGIN = 0.01
    /** NumberReader.agrees: a digit the glyph reader (same number) reads this far (1.5 x GLYPH_MARGIN) above every
     *  other digit needs no kNN margin (ocr.py GLYPH_SURE; 13/12, BlueStacks 1512 x 1080: the Gold's "5"s 0.003 to
     *  0.009 from "6" in kNN, 0.076 to 0.102 in the glyph reader). */
    const val GLYPH_SURE = 0.06
    /** [Segmenter.cutAfterNumber]: a run of this many columns with no ink pixel ends the number (> 2 * MAX_GAP,
     *  so a digit the segmenter calls ambiguous stays inside the box), and the box keeps END_PAD columns after it. */
    const val END_GAP = 2 * MAX_GAP + 1
    const val END_PAD = EDGE + 1
    /** Ink for [Segmenter.cutAfterNumber]: min channel above this, below WHITE_THRESHOLD so a dimmed digit the kNN
     *  reader cannot see stays inside the box, where the glyph reader still finds it and vetoes the read. */
    const val CUT_THRESHOLD = 120
    val NUMBER_RE = Regex("^\\d{1,3}(,\\d{3})*$")
}

sealed class Token(val x0: Int, val x1: Int) {
    class Digit(x0: Int, x1: Int, val vec: FloatArray) : Token(x0, x1)
    class Comma(x0: Int, x1: Int) : Token(x0, x1)
}

/** tokens of the first number in the box; extent = (left, right) in image x. */
data class Segment(val tokens: List<Token>, val extent: Pair<Int, Int>)

object Segmenter {
    /** A blob of a digit's size (ocr.py is_digit). */
    fun isDigit(w: Int, h: Int, a: Int) = h in 9..20 && w <= 13 && a >= 8

    /** Per-pixel min over the channels of img[y0:y1, x0:x1] (numpy-clamped). */
    internal fun minGray(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Img {
        val c = img.crop(x0, y0, x1, y1)
        if (c.channels == 1) return c
        val n = c.width * c.height
        val out = ByteArray(n)
        val d = c.data
        val cn = c.channels
        for (p in 0 until n) {
            var m = 255
            for (k in 0 until cn) {
                val v = d[p * cn + k].toInt() and 0xFF
                if (v < m) m = v
            }
            out[p] = m.toByte()
        }
        return Img(c.width, c.height, 1, out)
    }

    /** ocr.segment_ex 39-81: the first number (from the left) in [box], or null when not sure. */
    fun segment(img: Img, box: Rect): Segment? {
        val gray = minGray(img, box.x0, box.y0, box.x1, box.y1)
        val w = gray.width
        val h = gray.height
        if (w == 0 || h == 0) return null
        val mask = BooleanArray(w * h) { (gray.data[it].toInt() and 0xFF) > OcrConst.WHITE_THRESHOLD }
        val comps = Components.label8(mask, w, h)

        val digits = ArrayList<Component>()
        val vecs = ArrayList<FloatArray>()
        val small = ArrayList<Component>()
        for (c in comps) {
            if (isDigit(c.w, c.h, c.area)) {
                digits.add(c)
                vecs.add(glyphVector(gray, c))
            } else if (c.h <= 8 && c.w <= 6 && c.area >= 2) {
                small.add(c)
            }
        }
        if (digits.isEmpty()) return null
        val top = median(digits.map { it.y.toDouble() })
        val bottom = median(digits.map { (it.y + it.h).toDouble() })
        val mid = (top + bottom) / 2
        val toks = ArrayList<Token>()
        for ((i, c) in digits.withIndex()) toks.add(Token.Digit(c.x, c.x + c.w, vecs[i]))
        for (c in small) {
            if (c.y >= mid && c.y + c.h >= bottom - 2) toks.add(Token.Comma(c.x, c.x + c.w))
        }
        val sorted = toks.sortedBy { it.x0 }      // stable, like list.sort(key=x)
        val chain = arrayListOf(sorted[0])
        for (t in sorted.drop(1)) {
            val gap = t.x0 - chain.last().x1
            if (gap > OcrConst.MAX_GAP) {
                if (t is Token.Digit && gap <= 2 * OcrConst.MAX_GAP) return null
                break
            }
            chain.add(t)
        }
        if (chain.first() !is Token.Digit || chain.last() !is Token.Digit) return null
        if (chain.first().x0 < OcrConst.EDGE || chain.last().x1 > (box.x1 - box.x0) - OcrConst.EDGE) return null
        if (chain.first().x0 > OcrConst.MAX_START) return null
        return Segment(chain, Pair(box.x0 + chain.first().x0, box.x0 + chain.last().x1))
    }

    /**
     * [box] ending just after the number it starts with (SPEC.md 2.3, Android only): the right edge moves to
     * [OcrConst.END_PAD] columns after the last ink column (min channel > CUT_THRESHOLD) before the first run of
     * [OcrConst.END_GAP] columns without one. Ink columns, not the kNN tokens, so a digit the kNN segmenter drops
     * (too thin, merged, dimmed) still keeps the rest of the number inside the box. [box] unchanged when it has no
     * ink column; never wider than [box].
     */
    fun cutAfterNumber(img: Img, box: Rect): Rect {
        val gray = minGray(img, box.x0, box.y0, box.x1, box.y1)
        val w = gray.width
        val h = gray.height
        var last = -1
        for (x in 0 until w) {
            var ink = false
            for (y in 0 until h) if ((gray.data[y * w + x].toInt() and 0xFF) > OcrConst.CUT_THRESHOLD) { ink = true; break }
            if (ink) last = x
            else if (last >= 0 && x - last >= OcrConst.END_GAP) break
        }
        if (last < 0) return box
        return Rect(box.x0, box.y0, minOf(box.x1, box.x0 + last + 1 + OcrConst.END_PAD), box.y1)
    }

    /** gray patch of the component, normalised to 0..1, INTER_AREA to 12x16, row-major (192 floats). */
    private fun glyphVector(gray: Img, c: Component): FloatArray {
        val p = FloatArray(c.w * c.h)
        var mn = Float.MAX_VALUE
        var mx = -Float.MAX_VALUE
        for (y in 0 until c.h) for (x in 0 until c.w) {
            val v = gray.get(c.x + x, c.y + y).toFloat()
            p[y * c.w + x] = v
            if (v < mn) mn = v
            if (v > mx) mx = v
        }
        val den = maxOf(1.0f, mx - mn)
        for (i in p.indices) p[i] = (p[i] - mn) / den
        return Resize.areaF32(FImg(c.w, c.h, p), OcrConst.GLYPH_W, OcrConst.GLYPH_H).data
    }

    /** numpy median: average of the two middle values. */
    internal fun median(v: List<Double>): Double {
        val s = v.sorted()
        val n = s.size
        return if (n % 2 == 1) s[n / 2] else (s[n / 2 - 1] + s[n / 2]) / 2
    }
}
