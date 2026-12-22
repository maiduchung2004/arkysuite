package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs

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

    fun readKnnEx(img: Img, box: Rect): KnnRead {
        val seg = Segmenter.segment(img, box) ?: return KnnRead(null, false, null)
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
        val k = readKnnEx(img, box)
        val value = k.value ?: return null
        val (other, gaps) = glyphs.readEx(img, box)
        if (other == value) return if (k.sure || agrees(k.margins, gaps)) value else null
        return if (k.sure && other == null && accept != null && value == accept) value else null
    }

    companion object {
        fun agrees(margins: List<Double>, gaps: List<Double>?): Boolean {
            if (gaps.isNullOrEmpty()) return margins.all { it >= OcrConst.AGREE_MARGIN }
            if (gaps.size != margins.size) return false
            return margins.indices.all { margins[it] >= (if (gaps[it] >= OcrConst.GLYPH_SURE) 0.0 else OcrConst.AGREE_MARGIN) }
        }
    }
}
