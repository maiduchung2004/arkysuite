package io.github.maiduchung2004.arkysuite.core.image

import kotlin.math.abs

/** Shared low-level [Img] and signature arithmetic used across vision implementations. */
object ImgOps {
    fun meanInRect(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Double {
        val ax0 = x0.coerceIn(0, img.width)
        val ax1 = x1.coerceIn(ax0, img.width)
        val ay0 = y0.coerceIn(0, img.height)
        val ay1 = y1.coerceIn(ay0, img.height)
        val cn = img.channels
        val count = (ax1 - ax0) * (ay1 - ay0) * cn
        if (count == 0) return 0.0
        var sum = 0L
        val d = img.data
        val rowLen = (ax1 - ax0) * cn
        for (y in ay0 until ay1) {
            val start = (y * img.width + ax0) * cn
            for (i in start until start + rowLen) sum += d[i].toInt() and 0xFF
        }
        return sum.toDouble() / count
    }

    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double {
        if (a.isEmpty() || a.size != b.size) return 0.0
        var s = 0L
        for (i in a.indices) s += abs(a[i] - b[i])
        return s.toDouble() / a.size
    }

    fun meanAbsDiff(a: Img, b: Img): Double {
        require(a.data.size == b.data.size) { "images differ in size" }
        if (a.data.isEmpty()) return 0.0
        var s = 0L
        for (i in a.data.indices) s += abs((a.data[i].toInt() and 0xFF) - (b.data[i].toInt() and 0xFF))
        return s.toDouble() / a.data.size
    }
}
