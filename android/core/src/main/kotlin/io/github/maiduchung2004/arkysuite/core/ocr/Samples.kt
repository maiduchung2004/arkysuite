package io.github.maiduchung2004.arkysuite.core.ocr

import io.github.maiduchung2004.arkysuite.core.image.FImg
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** kNN digit samples (digits.bin, format E7KN in SPEC.md 3): labels 0-9 and n x dim float vectors. */
class KnnSamples(val n: Int, val dim: Int, val labels: ByteArray, val x: FloatArray, val xMd5: String? = null) {
    init {
        require(labels.size == n && x.size == n * dim) { "KnnSamples shape" }
    }

    /** Samples transposed (dim-major), cached once per KnnSamples instance across sessions. */
    val xt: DoubleArray by lazy {
        DoubleArray(n * dim).also { t ->
            for (i in 0 until n) for (k in 0 until dim) t[k * n + i] = x[i * dim + k].toDouble()
        }
    }

    companion object {
        fun read(stream: InputStream): KnnSamples {
            val all = stream.readBytes()
            val bb = ByteBuffer.wrap(all).order(ByteOrder.LITTLE_ENDIAN)
            if (all.size < 16 || String(all, 0, 4, Charsets.US_ASCII) != "E7KN") throw IOException("not an E7KN file")
            if (all[4].toInt() != 1) throw IOException("E7KN version ${all[4]} not supported")
            val n = bb.getInt(8)
            val dim = bb.getInt(12)
            if (n < 0 || dim <= 0 || all.size != 16 + n + n * dim * 4) throw IOException("E7KN: bad size")
            val labels = all.copyOfRange(16, 16 + n)
            val md = java.security.MessageDigest.getInstance("MD5")
            md.update(all, 16 + n, n * dim * 4)
            val md5 = md.digest().joinToString("") { "%02x".format(it) }
            val x = FloatArray(n * dim)
            bb.position(16 + n)
            bb.asFloatBuffer().get(x)
            return KnnSamples(n, dim, labels, x, md5)
        }
    }
}

/** Whole-digit glyph templates (glyphs.bin, format E7GL): (digit, template), file order kept (it breaks ties). */
class GlyphTemplates(val list: List<Pair<Int, FImg>>) {
    companion object {
        fun read(stream: InputStream): GlyphTemplates {
            val all = stream.readBytes()
            if (all.size < 12 || String(all, 0, 4, Charsets.US_ASCII) != "E7GL") throw IOException("not an E7GL file")
            if (all[4].toInt() != 1) throw IOException("E7GL version ${all[4]} not supported")
            val bb = ByteBuffer.wrap(all).order(ByteOrder.LITTLE_ENDIAN)
            val count = bb.getInt(8)
            var off = 12
            val out = ArrayList<Pair<Int, FImg>>(count)
            repeat(count) {
                val d = bb.getInt(off)
                val h = bb.getInt(off + 4)
                val w = bb.getInt(off + 8)
                off += 12
                if (d !in 0..9 || h <= 0 || w <= 0 || off + h * w * 4 > all.size) throw IOException("E7GL: bad entry")
                val px = FloatArray(h * w)
                for (i in px.indices) px[i] = bb.getFloat(off + 4 * i)
                off += h * w * 4
                out.add(Pair(d, FImg(w, h, px)))
            }
            if (off != all.size) throw IOException("E7GL: trailing data")
            return GlyphTemplates(out)
        }
    }

    /** All pixels concatenated as little-endian float32 (for the manifest md5). */
    internal fun pixelBytes(): ByteArray {
        val total = list.sumOf { it.second.data.size }
        val bb = ByteBuffer.allocate(total * 4).order(ByteOrder.LITTLE_ENDIAN)
        for ((_, t) in list) for (v in t.data) bb.putFloat(v)
        return bb.array()
    }
}
