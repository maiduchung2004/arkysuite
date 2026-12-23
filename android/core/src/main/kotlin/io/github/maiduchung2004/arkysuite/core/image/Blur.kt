package io.github.maiduchung2004.arkysuite.core.image

import kotlin.math.exp

class FloatPixels(val width: Int, val height: Int, val channels: Int, val data: FloatArray) {
    init {
        require(data.size == width * height * channels) { "data size ${data.size} != ${width}x${height}x$channels" }
    }

    fun mirrored(): FloatPixels {
        val out = FloatArray(data.size)
        for (y in 0 until height) for (x in 0 until width) {
            System.arraycopy(data, (y * width + width - 1 - x) * channels, out, (y * width + x) * channels, channels)
        }
        return FloatPixels(width, height, channels, out)
    }
}

object Blur {
    fun gaussian(src: FloatPixels, sigma: Double): FloatPixels {
        val kernel = gaussianKernel(sigma)
        val radius = kernel.size / 2
        val rowLength = src.width * src.channels
        val padded = FloatArray((src.width + 2 * radius) * src.channels)
        val acrossRows = FloatArray(src.data.size)
        for (y in 0 until src.height) {
            val rowStart = y * rowLength
            for (x in 0 until src.width + 2 * radius) {
                val from = rowStart + mirroredIndex(x - radius, src.width) * src.channels
                System.arraycopy(src.data, from, padded, x * src.channels, src.channels)
            }
            for (k in kernel.indices) addScaled(padded, k * src.channels, kernel[k], acrossRows, rowStart, rowLength)
        }
        val out = FloatArray(src.data.size)
        for (y in 0 until src.height) for (k in kernel.indices) {
            addScaled(acrossRows, mirroredIndex(y + k - radius, src.height) * rowLength, kernel[k], out, y * rowLength, rowLength)
        }
        return FloatPixels(src.width, src.height, src.channels, out)
    }

    fun gaussianKernel(sigma: Double): FloatArray {
        val size = Math.rint(sigma * 8 + 1).toInt() or 1
        val middle = (size - 1) / 2.0
        val weights = DoubleArray(size) { exp(-0.5 / (sigma * sigma) * (it - middle) * (it - middle)) }
        val total = weights.sum()
        return FloatArray(size) { (weights[it] / total).toFloat() }
    }

    private fun addScaled(src: FloatArray, srcStart: Int, factor: Float, dst: FloatArray, dstStart: Int, count: Int) {
        for (i in 0 until count) dst[dstStart + i] += factor * src[srcStart + i]
    }

    private fun mirroredIndex(index: Int, size: Int): Int {
        if (size == 1) return 0
        val period = 2 * (size - 1)
        val wrapped = Math.floorMod(index, period)
        return if (wrapped < size) wrapped else period - wrapped
    }
}
