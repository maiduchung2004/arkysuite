package io.github.maiduchung2004.arkysuite.core.image

import java.security.MessageDigest

/**
 * 8-bit image, row-major, no padding. channels == 3 -> B,G,R interleaved (same order as OpenCV, so every Python
 * index [:, :, 0] = B, 1 = G, 2 = R carries over 1:1). channels == 1 -> gray. (SPEC.md 1.3)
 *
 * The data array is shared, not copied: treat an Img as immutable once it is built.
 */
open class Img(val width: Int, val height: Int, val channels: Int, val data: ByteArray) {
    init {
        require(width >= 0 && height >= 0 && channels in 1..4) { "bad image shape ${width}x${height}x$channels" }
        require(data.size == width * height * channels) { "data size ${data.size} != ${width}x${height}x$channels" }
    }

    fun get(x: Int, y: Int, c: Int = 0): Int = data[(y * width + x) * channels + c].toInt() and 0xFF

    /** img[y0:y1, x0:x1] with numpy slicing rules for non-negative bounds: clamps, never throws (empty -> 0x0). */
    fun crop(x0: Int, y0: Int, x1: Int, y1: Int): Img {
        val ax0 = x0.coerceIn(0, width)
        val ax1 = x1.coerceIn(ax0, width)
        val ay0 = y0.coerceIn(0, height)
        val ay1 = y1.coerceIn(ay0, height)
        val w = ax1 - ax0
        val h = ay1 - ay0
        if (w == width && h == height) return this
        val out = ByteArray(w * h * channels)
        val rowLen = w * channels
        for (y in 0 until h) {
            System.arraycopy(data, ((ay0 + y) * width + ax0) * channels, out, y * rowLen, rowLen)
        }
        return Img(w, h, channels, out)
    }

    /** Mean over all elements (all channels), like ndarray.mean(). 0.0 for an empty image (numpy gives nan). */
    fun mean(): Double {
        if (data.isEmpty()) return 0.0
        var s = 0L
        for (b in data) s += (b.toInt() and 0xFF)
        return s.toDouble() / data.size
    }

    /** Max over all elements (0 for an empty image). */
    fun max(): Int {
        var m = 0
        for (b in data) {
            val v = b.toInt() and 0xFF
            if (v > m) m = v
        }
        return m
    }

    /** True when any element is >= [v] (stops at the first one; cheap "is this frame black?" test). */
    fun anyAtLeast(v: Int): Boolean {
        for (b in data) if ((b.toInt() and 0xFF) >= v) return true
        return false
    }

    /** md5 of the raw data, lowercase hex (same as hashlib.md5(arr.tobytes()) of the numpy array). */
    fun md5(): String = md5Hex(data)

    companion object {
        internal fun md5Hex(bytes: ByteArray): String {
            val d = MessageDigest.getInstance("MD5").digest(bytes)
            val sb = StringBuilder(32)
            for (b in d) {
                val v = b.toInt() and 0xFF
                sb.append(HEX[v ushr 4]).append(HEX[v and 15])
            }
            return sb.toString()
        }

        private val HEX = "0123456789abcdef".toCharArray()
    }
}

/** 1-channel float image (red-minus-blue images, OCR strips, glyph templates), row-major. */
class FImg(val width: Int, val height: Int, val data: FloatArray) {
    init {
        require(data.size == width * height) { "data size ${data.size} != ${width}x$height" }
    }

    fun get(x: Int, y: Int): Float = data[y * width + x]

    /** numpy-style clamped slice [y0:y1, x0:x1]. */
    fun crop(x0: Int, y0: Int, x1: Int, y1: Int): FImg {
        val ax0 = x0.coerceIn(0, width)
        val ax1 = x1.coerceIn(ax0, width)
        val ay0 = y0.coerceIn(0, height)
        val ay1 = y1.coerceIn(ay0, height)
        val w = ax1 - ax0
        val h = ay1 - ay0
        if (w == width && h == height) return this
        val out = FloatArray(w * h)
        for (y in 0 until h) System.arraycopy(data, (ay0 + y) * width + ax0, out, y * w, w)
        return FImg(w, h, out)
    }

    companion object {
        /** A 1-channel Img as float (values 0..255). */
        fun of(img: Img): FImg {
            require(img.channels == 1) { "FImg.of needs a 1-channel image" }
            val out = FloatArray(img.data.size)
            for (i in out.indices) out[i] = (img.data[i].toInt() and 0xFF).toFloat()
            return FImg(img.width, img.height, out)
        }
    }
}
