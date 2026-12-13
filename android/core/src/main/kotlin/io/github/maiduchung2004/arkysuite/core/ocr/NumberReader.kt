package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs

/**
 * ocr.NumberReader: kNN per digit AND the glyph reader must agree (SPEC.md 3, number reading).
 * Values are Long (gold already passes 138 M).
 */
class NumberReader(val knn: KnnSamples, val glyphs: GlyphReader) {
    /** [sure]: every digit at margin MIN_MARGIN or more; [margins]: each digit's margin, left to right. */
    data class KnnRead(val value: Long?, val sure: Boolean, val extent: Pair<Int, Int>?, val margins: List<Double> = emptyList())

    /** Samples transposed (dim-major) so the distance loop runs over samples with unit stride (vectorizes). */
    private val xt: DoubleArray by lazy {
        val n = knn.n
        val dim = knn.dim
        DoubleArray(n * dim).also { t -> for (i in 0 until n) for (k in 0 until dim) t[k * n + i] = knn.x[i * dim + k].toDouble() }
    }

    /** Nearest sample by mean L1 distance (first one on ties); returns (label, margin to the nearest other label). */
    fun classify(v: FloatArray): Pair<Int, Double> {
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

    /**
     * Accept only when the glyph reader reads the same number as kNN and kNN is sure, or not sure but [agrees] (ocr.py
     * AGREE_MARGIN / GLYPH_SURE). If the glyph reader reads nothing, accept the kNN value only when kNN is sure and the
     * value equals [accept] (the expected value after a buy / refresh).
     */
    fun read(img: Img, box: Rect, accept: Long? = null): Long? {
        val k = readKnnEx(img, box)
        val value = k.value ?: return null
        val (other, gaps) = glyphs.readEx(img, box)
        if (other == value) return if (k.sure || agrees(k.margins, gaps)) value else null
        return if (k.sure && other == null && accept != null && value == accept) value else null
    }

    companion object {
        /**
         * An unsure kNN read the glyph reader read the same: each kNN digit at margin AGREE_MARGIN or more, or any
         * margin when the glyph reader's same digit (k-th with k-th) beats every other digit by GLYPH_SURE or more.
         * No glyph margins: AGREE_MARGIN for all; another digit count: no.
         */
        fun agrees(margins: List<Double>, gaps: List<Double>?): Boolean {
            if (gaps.isNullOrEmpty()) return margins.all { it >= OcrConst.AGREE_MARGIN }
            if (gaps.size != margins.size) return false
            return margins.indices.all { margins[it] >= (if (gaps[it] >= OcrConst.GLYPH_SURE) 0.0 else OcrConst.AGREE_MARGIN) }
        }
    }
}
