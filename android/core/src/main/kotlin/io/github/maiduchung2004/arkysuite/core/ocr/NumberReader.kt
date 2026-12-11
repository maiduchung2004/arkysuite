package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs

/**
 * ocr.NumberReader 174-217: kNN per digit (must be sure) AND the glyph reader must agree.
 * Values are Long (gold already passes 138 M).
 */
class NumberReader(val knn: KnnSamples, val glyphs: GlyphReader) {
    data class KnnRead(val value: Long?, val sure: Boolean, val extent: Pair<Int, Int>?)

    /** Samples transposed (dim-major) so the distance loop runs over samples with unit stride (vectorizes). */
    private val xt: DoubleArray by lazy {
        val n = knn.n
        val dim = knn.dim
        DoubleArray(n * dim).also { t -> for (i in 0 until n) for (k in 0 until dim) t[k * n + i] = knn.x[i * dim + k].toDouble() }
    }

    /** Nearest sample by mean L1 distance (first one on ties); returns (label, sure). */
    fun classify(v: FloatArray): Pair<Int, Boolean> {
        val n = knn.n
        val dim = knn.dim
        val t = xt
        val dist = DoubleArray(n)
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
        return Pair(best, !((other - dist[bi]) / dim < OcrConst.MIN_MARGIN))
    }

    fun readKnnEx(img: Img, box: Rect): KnnRead {
        val seg = Segmenter.segment(img, box) ?: return KnnRead(null, false, null)
        val sb = StringBuilder()
        var sure = true
        for (t in seg.tokens) {
            when (t) {
                is Token.Comma -> sb.append(',')
                is Token.Digit -> {
                    val (d, ok) = classify(t.vec)
                    if (!ok) sure = false
                    sb.append(d)
                }
            }
        }
        val text = sb.toString()
        if (!OcrConst.NUMBER_RE.matches(text)) return KnnRead(null, false, null)
        return KnnRead(text.replace(",", "").toLong(), sure, seg.extent)
    }

    /**
     * Accept only when kNN is sure and the glyph reader reads the same number. If the glyph reader reads nothing,
     * accept the kNN value only when it equals [accept] (the expected value after a buy / refresh).
     */
    fun read(img: Img, box: Rect, accept: Long? = null): Long? {
        val k = readKnnEx(img, box)
        val value = k.value ?: return null
        if (!k.sure) return null
        val other = glyphs.read(img, box)
        if (other == value) return value
        return if (other == null && accept != null && value == accept) value else null
    }
}
