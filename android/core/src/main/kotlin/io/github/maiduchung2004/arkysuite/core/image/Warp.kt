package io.github.maiduchung2004.arkysuite.core.image

import kotlin.math.floor

object Warp {
    private const val WEIGHT_BITS = 16
    private const val FUSED_BLOCK = 16

    fun scaledAndShifted(src: FloatPixels, scale: Double, shiftX: Double, shiftY: Double, width: Int, height: Int): FloatPixels {
        val forward = scale.toFloat().toDouble()
        val inverse = forward * (1.0 / (forward * forward))
        val step = inverse.toFloat()
        val startX = (-inverse * shiftX.toFloat()).toFloat()
        val startY = (-inverse * shiftY.toFloat()).toFloat()
        val channels = src.channels
        val fusedColumns = width - width % FUSED_BLOCK
        val out = FloatArray(width * height * channels)
        for (y in 0 until height) {
            val sourceY = y.toFloat() * step + startY
            val top = floor(sourceY)
            val downShare = sourceY - top
            for (x in 0 until width) {
                val sourceX = if (x < fusedColumns) (x.toDouble() * step + startX).toFloat() else x.toFloat() * step + startX
                val left = floor(sourceX)
                val rightShare = sourceX - left
                for (c in 0 until channels) {
                    val a = src.orZero(left.toInt(), top.toInt(), c)
                    val b = src.orZero(left.toInt() + 1, top.toInt(), c)
                    val upper = a + rightShare * (b - a)
                    val d = src.orZero(left.toInt(), top.toInt() + 1, c)
                    val e = src.orZero(left.toInt() + 1, top.toInt() + 1, c)
                    val lower = d + rightShare * (e - d)
                    out[(y * width + x) * channels + c] = upper + downShare * (lower - upper)
                }
            }
        }
        return FloatPixels(width, height, channels, out)
    }

    fun subPixelRect(src: Img, centreX: Double, centreY: Double, width: Int, height: Int): Img {
        val left = centreX.toFloat() - (width - 1) * 0.5f
        val top = centreY.toFloat() - (height - 1) * 0.5f
        val x0 = floor(left).toInt()
        val y0 = floor(top).toInt()
        val rightShare = left - x0
        val downShare = top - y0
        val upperLeft = fixedWeight((1f - rightShare) * (1f - downShare))
        val upperRight = fixedWeight(rightShare * (1f - downShare))
        val lowerLeft = fixedWeight((1f - rightShare) * downShare)
        val lowerRight = fixedWeight(rightShare * downShare)
        val channels = src.channels
        val columns = IntArray(width + 1) { (x0 + it).coerceIn(0, src.width - 1) * channels }
        val pixels = src.data
        val out = ByteArray(width * height * channels)
        var at = 0
        for (y in 0 until height) {
            val upper = (y0 + y).coerceIn(0, src.height - 1) * src.width * channels
            val lower = (y0 + y + 1).coerceIn(0, src.height - 1) * src.width * channels
            for (x in 0 until width) for (c in 0 until channels) {
                val here = columns[x] + c
                val next = columns[x + 1] + c
                val sum = (pixels[upper + here].toInt() and 0xFF) * upperLeft + (pixels[upper + next].toInt() and 0xFF) * upperRight +
                    (pixels[lower + here].toInt() and 0xFF) * lowerLeft + (pixels[lower + next].toInt() and 0xFF) * lowerRight
                out[at++] = ((sum + (1 shl (WEIGHT_BITS - 1))) shr WEIGHT_BITS).toByte()
            }
        }
        return Img(width, height, channels, out)
    }

    private fun fixedWeight(share: Float): Int = Math.rint((share * (1 shl WEIGHT_BITS)).toDouble()).toInt()

    private fun FloatPixels.orZero(x: Int, y: Int, channel: Int): Float =
        if (x < 0 || y < 0 || x >= width || y >= height) 0f else data[(y * width + x) * channels + channel]
}
