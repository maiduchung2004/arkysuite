package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img

object HeroPixels {
    fun bgraFromRgba(rgba: ByteArray, width: Int, height: Int, rowBytes: Int): Img {
        require(rowBytes >= width * 4 && rgba.size >= rowBytes * (height - 1) + width * 4) { "${rgba.size} bytes for ${width}x$height, $rowBytes a row" }
        val out = ByteArray(width * height * 4)
        for (y in 0 until height) for (x in 0 until width) {
            val from = y * rowBytes + x * 4
            val to = (y * width + x) * 4
            out[to] = rgba[from + 2]
            out[to + 1] = rgba[from + 1]
            out[to + 2] = rgba[from]
            out[to + 3] = rgba[from + 3]
        }
        return Img(width, height, 4, out)
    }
}
