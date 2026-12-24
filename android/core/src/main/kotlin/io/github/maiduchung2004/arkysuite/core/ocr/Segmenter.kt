package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.Rect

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
    const val AGREE_MARGIN = 0.01
    const val GLYPH_SURE = 0.06
    const val END_GAP = 2 * MAX_GAP + 1
    const val END_PAD = EDGE + 1
    const val CUT_THRESHOLD = 120
    const val DIGIT_MIN_HEIGHT = 9
    const val DIGIT_MAX_HEIGHT = 20
    const val DIGIT_MAX_WIDTH = 13
    const val DIGIT_MIN_WIDTH = 4
    const val JOINED_MIN_WIDTH = 10
    const val VIEWS_THAT_AGREE = 2
    val NUMBER_RE = Regex("^\\d{1,3}(,\\d{3})*$")
}

sealed class Token(val x0: Int, val x1: Int) {
    class Digit(x0: Int, x1: Int, val vec: FloatArray) : Token(x0, x1)
    class Comma(x0: Int, x1: Int) : Token(x0, x1)
}

data class Segment(val tokens: List<Token>, val extent: Pair<Int, Int>)

object Segmenter {
    fun isDigit(w: Int, h: Int, a: Int) = isDigitHeight(h) && w <= OcrConst.DIGIT_MAX_WIDTH && a >= 8

    private fun isDigitHeight(h: Int) = h in OcrConst.DIGIT_MIN_HEIGHT..OcrConst.DIGIT_MAX_HEIGHT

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

    internal fun splitJoined(gray: Img, x: Int, y: Int, w: Int, h: Int): List<Rect> {
        if (w < OcrConst.JOINED_MIN_WIDTH) return listOf(Rect(x, y, x + w, y + h))
        fun ink(col: Int) = (y until y + h).sumOf { gray.get(col, it) }
        val cut = (x + OcrConst.DIGIT_MIN_WIDTH until x + w - OcrConst.DIGIT_MIN_WIDTH).minBy(::ink)
        return listOf(x until cut, cut until x + w).flatMap { cols ->
            fun isBright(col: Int, row: Int) = gray.get(col, row) > OcrConst.WHITE_THRESHOLD
            val rows = (y until y + h).filter { row -> cols.any { isBright(it, row) } }
            if (rows.isEmpty()) return@flatMap emptyList()
            val bright = cols.filter { col -> (y until y + h).any { isBright(col, it) } }
            splitJoined(gray, bright.first(), rows.first(), bright.last() - bright.first() + 1, rows.last() - rows.first() + 1)
        }
    }

    fun segment(img: Img, box: Rect, joined: Boolean = false): Segment? {
        val gray = minGray(img, box.x0, box.y0, box.x1, box.y1)
        val w = gray.width
        val h = gray.height
        if (w == 0 || h == 0) return null
        val mask = BooleanArray(w * h) { (gray.data[it].toInt() and 0xFF) > OcrConst.WHITE_THRESHOLD }
        val comps = Components.label8(mask, w, h)

        val digits = ArrayList<Rect>()
        val vecs = ArrayList<FloatArray>()
        val small = ArrayList<Component>()
        for (c in comps) {
            if (isDigit(c.w, c.h, c.area) || (joined && c.w > OcrConst.DIGIT_MAX_WIDTH && isDigitHeight(c.h))) {
                val parts = if (joined) splitJoined(gray, c.x, c.y, c.w, c.h) else listOf(Rect(c.x, c.y, c.x + c.w, c.y + c.h))
                digits.addAll(parts)
                parts.mapTo(vecs) { glyphVector(gray, it) }
            } else if (c.h <= 8 && c.w <= 6 && c.area >= 2) {
                small.add(c)
            }
        }
        if (digits.isEmpty()) return null
        val top = median(digits.map { it.y0.toDouble() })
        val bottom = median(digits.map { it.y1.toDouble() })
        val mid = (top + bottom) / 2
        val toks = ArrayList<Token>()
        for ((i, c) in digits.withIndex()) toks.add(Token.Digit(c.x0, c.x1, vecs[i]))
        for (c in small) {
            if (c.y >= mid && c.y + c.h >= bottom - 2) toks.add(Token.Comma(c.x, c.x + c.w))
        }
        val sorted = toks.sortedBy { it.x0 }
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

    private fun glyphVector(gray: Img, digit: Rect): FloatArray {
        val w = digit.x1 - digit.x0
        val h = digit.y1 - digit.y0
        val p = FloatArray(w * h)
        var mn = Float.MAX_VALUE
        var mx = -Float.MAX_VALUE
        for (y in 0 until h) for (x in 0 until w) {
            val v = gray.get(digit.x0 + x, digit.y0 + y).toFloat()
            p[y * w + x] = v
            if (v < mn) mn = v
            if (v > mx) mx = v
        }
        val den = maxOf(1.0f, mx - mn)
        for (i in p.indices) p[i] = (p[i] - mn) / den
        return Resize.areaF32(FImg(w, h, p), OcrConst.GLYPH_W, OcrConst.GLYPH_H).data
    }

    internal fun median(v: List<Double>): Double {
        val s = v.sorted()
        val n = s.size
        return if (n % 2 == 1) s[n / 2] else (s[n / 2 - 1] + s[n / 2]) / 2
    }
}
