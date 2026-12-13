package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.max
import kotlin.math.min

/**
 * Second reader (ocr.py GlyphReader 110-172): slide whole-digit templates along the strip and keep the best
 * non-overlapping places. It vetoes kNN mis-splits such as "171,184,100" read as "17".
 */
open class GlyphReader(val t: GlyphTemplates) {

    private class Taken(val a: Int, val b: Int, val d: Int, val score: Double, val margin: Double)

    /** The number in [box], or null. */
    fun read(img: Img, box: Rect): Long? = readEx(img, box).first

    /**
     * (number, margin of each digit left to right) or (null, null) (ocr.py read_ex). A digit's margin is its score
     * minus the best other digit's score at the same place (GLYPH_MARGIN or more when read).
     */
    open fun readEx(img: Img, box: Rect): Pair<Long?, List<Double>?> {
        val none = Pair<Long?, List<Double>?>(null, null)
        val raw = Segmenter.minGray(img, box.x0, max(0, box.y0 - 3), box.x1, box.y1 + 3)
        val H = raw.height
        val W = raw.width
        if (H == 0 || W == 0) return none
        val strip = FImg.of(raw)
        val best = Array(10) { FloatArray(W) { -1f } }
        val width = Array(10) { IntArray(W) }
        val prep = Ncc.FloatPrep(strip)
        for ((d, tm) in t.list) {
            val th = tm.height
            val tw = tm.width
            if (th > H || tw > W) continue
            val m = Ncc.matchMap(prep, tm)
            val bd = best[d]
            val wd = width[d]
            for (x in 0 until m.width) {
                var r = Float.NEGATIVE_INFINITY
                for (y in 0 until m.height) {
                    val v = m.data[y * m.width + x]
                    if (v > r) r = v
                }
                if (r > bd[x]) {
                    bd[x] = r
                    wd[x] = tw
                }
            }
        }
        fun hasInk(c0: Int, c1: Int): Boolean {
            val lo = max(0, c0)
            val hi = min(W, c1)
            for (y in 0 until H) {
                for (x in lo until hi) if ((raw.data[y * W + x].toInt() and 0xFF) > OcrConst.CUT_THRESHOLD) return true
            }
            return false
        }
        val top = FloatArray(W) { x -> var m = best[0][x]; for (d in 1 until 10) if (best[d][x] > m) m = best[d][x]; m }
        val order = (0 until W).sortedWith(compareByDescending<Int> { top[it] }.thenBy { it })
        val taken = ArrayList<Taken>()
        for (x in order) {
            val score = top[x].toDouble()
            if (score < OcrConst.GLYPH_MIN_SCORE) break
            var d = 0
            for (k in 1 until 10) if (best[k][x] > best[d][x]) d = k
            val w = width[d][x]
            if (!hasInk(x + 1, max(x + 2, x + w - 1))) continue
            if (taken.any { !(x + w - 2 <= it.a || x >= it.b - 2) }) continue
            var others = Float.NEGATIVE_INFINITY
            for (k in 0 until 10) {
                if (k == d) continue
                for (c in max(0, x - 1) until min(W, x + 2)) if (best[k][c] > others) others = best[k][c]
            }
            taken.add(Taken(x, x + w, d, score, score - others.toDouble()))
        }
        if (taken.isEmpty()) return none
        taken.sortBy { it.a }
        var chain = arrayListOf(taken[0])
        for (c in taken.drop(1)) {
            if (c.a - chain.last().b > OcrConst.MAX_GAP + 2) break
            chain.add(c)
        }
        val bright = BooleanArray(W * H) { (raw.data[it].toInt() and 0xFF) > OcrConst.WHITE_THRESHOLD }
        fun rowsWithBright(c0: Int, c1: Int): List<Int> {
            val out = ArrayList<Int>()
            val lo = max(0, c0)
            val hi = min(W, c1)
            for (y in 0 until H) {
                for (x in lo until hi) if (bright[y * W + x]) { out.add(y); break }
            }
            return out
        }
        val ext = chain.map { c ->
            val ys = rowsWithBright(c.a + 1, max(c.a + 2, c.b - 1))
            if (ys.isEmpty()) Pair(H, -1) else Pair(ys.first(), ys.last())
        }
        val medTop = Segmenter.median(ext.map { it.first.toDouble() })
        val medBottom = Segmenter.median(ext.map { it.second.toDouble() })
        var tall = ext.map { it.first <= medTop + 2 && it.second >= medBottom - 2 }
        while (chain.isNotEmpty() && !tall[0]) {
            chain = ArrayList(chain.drop(1))
            tall = tall.drop(1)
        }
        if (chain.isEmpty() || !tall.all { it } || chain[0].a > OcrConst.MAX_START + 2 ||
            chain.any { it.margin < OcrConst.GLYPH_MARGIN }) return none
        // rows with bright pixels inside the characters (columns a+1 until b-1 of each)
        var minRow = Int.MAX_VALUE
        var maxRow = -1
        for (y in 0 until H) {
            var any = false
            for (c in chain) {
                for (x in max(0, c.a + 1) until min(W, c.b - 1)) if (bright[y * W + x]) { any = true; break }
                if (any) break
            }
            if (any) {
                if (y < minRow) minRow = y
                if (y > maxRow) maxRow = y
            }
        }
        if (maxRow < 0) return none
        val mid = (minRow + maxRow) / 2
        val sb = StringBuilder().append(chain[0].d)
        for (i in 1 until chain.size) {
            val ga = chain[i - 1].b
            val gb = max(ga, chain[i].a)
            var below = 0
            var above = 0
            for (y in 0 until H) for (x in max(0, ga) until min(W, gb)) {
                if (!bright[y * W + x]) continue
                if (y >= mid + 2) below++
                if (y < mid) above++
            }
            if (below >= 2 && above == 0) sb.append(',')
            sb.append(chain[i].d)
        }
        val text = sb.toString()
        if (!OcrConst.NUMBER_RE.matches(text)) return none
        return Pair(text.replace(",", "").toLongOrNull(), chain.map { it.margin })
    }
}
