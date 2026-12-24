package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs
import kotlin.math.max

class NumberReader(val knn: KnnSamples, val glyphs: GlyphReader) {
    data class KnnRead(val value: Long?, val sure: Boolean, val extent: Pair<Int, Int>?, val margins: List<Double> = emptyList())

    private val distBuf = ThreadLocal<DoubleArray>()

    fun classify(v: FloatArray): Pair<Int, Double> {
        val n = knn.n
        val dim = knn.dim
        val t = knn.xt
        var dist = distBuf.get()
        if (dist == null || dist.size != n) {
            dist = DoubleArray(n)
            distBuf.set(dist)
        } else {
            java.util.Arrays.fill(dist, 0.0)
        }
        for (k in 0 until dim) {
            val vk = v[k].toDouble()
            val o = k * n
            for (i in 0 until n) dist[i] += abs(t[o + i] - vk)
        }
        var bi = 0
        for (i in 1 until n) if (dist[i] < dist[bi]) bi = i
        val best = knn.labels[bi].toInt()
        var other = Double.MAX_VALUE
        for (i in 0 until n) if (knn.labels[i].toInt() != best && dist[i] < other) other = dist[i]
        return Pair(best, (other - dist[bi]) / dim)
    }

    fun readKnnEx(img: Img, box: Rect, joined: Boolean = false): KnnRead {
        val seg = Segmenter.segment(img, box, joined) ?: return KnnRead(null, false, null)
        val sb = StringBuilder()
        val margins = ArrayList<Double>()
        for (t in seg.tokens) {
            when (t) {
                is Token.Comma -> sb.append(',')
                is Token.Digit -> {
                    val (d, m) = classify(t.vec)
                    margins.add(m)
                    sb.append(d)
                }
            }
        }
        val text = sb.toString()
        if (!OcrConst.NUMBER_RE.matches(text)) return KnnRead(null, false, null)
        val sure = margins.none { it < OcrConst.MIN_MARGIN }
        return KnnRead(text.replace(",", "").toLong(), sure, seg.extent, margins)
    }

    fun read(img: Img, box: Rect, accept: Long? = null): Long? {
        val glyph by lazy(LazyThreadSafetyMode.NONE) { glyphs.readEx(img, box) }
        for (joined in listOf(false, true)) {
            agreed(readKnnEx(img, box, joined), accept) { glyph }?.let { return it }
        }
        return sameInViews(HALF_PIXEL_VIEWS.map { (dx, dy) ->
            val (view, viewBox) = halfPixelView(img, box, dx, dy)
            readOnce(view, viewBox, accept)
        })
    }

    fun readOnce(img: Img, box: Rect, accept: Long? = null, joined: Boolean = false): Long? =
        agreed(readKnnEx(img, box, joined), accept) { glyphs.readEx(img, box) }

    private inline fun agreed(k: KnnRead, accept: Long?, readGlyphs: () -> Pair<Long?, List<Double>?>): Long? {
        val value = k.value ?: return null
        val (other, gaps) = readGlyphs()
        if (other == value) return if (k.sure || agrees(k.margins, gaps)) value else null
        return if (k.sure && other == null && accept != null && value == accept) value else null
    }

    companion object {
        val HALF_PIXEL_VIEWS = listOf(1 to 0, 0 to 1, 1 to 1)

        internal fun sameInViews(values: List<Long?>): Long? {
            val seen = values.filterNotNull()
            return seen.firstOrNull()?.takeIf { first -> seen.size >= OcrConst.VIEWS_THAT_AGREE && seen.all { it == first } }
        }

        internal fun halfPixelView(img: Img, box: Rect, dx: Int, dy: Int): Pair<Img, Rect> {
            val top = max(0, box.y0 - 3)
            var part = img.crop(box.x0, top, box.x1 + dx, box.y1 + 3 + dy)
            if (dx == 1) part = averaged(part, 1, 0)
            if (dy == 1) part = averaged(part, 0, 1)
            return part to Rect(0, box.y0 - top, part.width, box.y1 - top)
        }

        private fun averaged(img: Img, dx: Int, dy: Int): Img {
            val w = max(0, img.width - dx)
            val h = max(0, img.height - dy)
            val cn = img.channels
            return Img(w, h, cn, ByteArray(w * h * cn) { i ->
                val x = i / cn % w
                val y = i / cn / w
                ((img.get(x, y, i % cn) + img.get(x + dx, y + dy, i % cn) + 1) shr 1).toByte()
            })
        }

        fun agrees(margins: List<Double>, gaps: List<Double>?): Boolean {
            if (gaps.isNullOrEmpty()) return margins.all { it >= OcrConst.AGREE_MARGIN }
            if (gaps.size != margins.size) return false
            return margins.indices.all { margins[it] >= (if (gaps[it] >= OcrConst.GLYPH_SURE) 0.0 else OcrConst.AGREE_MARGIN) }
        }
    }
}
