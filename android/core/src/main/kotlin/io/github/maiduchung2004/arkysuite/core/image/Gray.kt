package io.github.maiduchung2004.arkysuite.core.image

object Gray {
    private const val B2Y = 3735
    private const val G2Y = 19235
    private const val R2Y = 9798
    private const val SHIFT = 15
    private const val ROUND = 1 shl (SHIFT - 1)

    fun bgr2gray(img: Img): Img {
        if (img.channels == 1) return img
        require(img.channels >= 3) { "bgr2gray needs 3 channels" }
        val n = img.width * img.height
        val src = img.data
        val cn = img.channels
        val out = ByteArray(n)
        var i = 0
        for (p in 0 until n) {
            val b = src[i].toInt() and 0xFF
            val g = src[i + 1].toInt() and 0xFF
            val r = src[i + 2].toInt() and 0xFF
            out[p] = ((b * B2Y + g * G2Y + r * R2Y + ROUND) shr SHIFT).toByte()
            i += cn
        }
        return Img(img.width, img.height, 1, out)
    }

    fun bgr2grayRect(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Img {
        val cx0 = x0.coerceIn(0, img.width)
        val cx1 = x1.coerceIn(cx0, img.width)
        val cy0 = y0.coerceIn(0, img.height)
        val cy1 = y1.coerceIn(cy0, img.height)
        val w = cx1 - cx0
        val h = cy1 - cy0
        if (w <= 0 || h <= 0) return Img(0, 0, 1, ByteArray(0))
        if (img.channels == 1) return img.crop(cx0, cy0, cx1, cy1)
        require(img.channels >= 3) { "bgr2grayRect needs 3 channels" }
        val src = img.data
        val cn = img.channels
        val out = ByteArray(w * h)
        var p = 0
        for (y in cy0 until cy1) {
            var i = (y * img.width + cx0) * cn
            for (x in 0 until w) {
                val b = src[i].toInt() and 0xFF
                val g = src[i + 1].toInt() and 0xFF
                val r = src[i + 2].toInt() and 0xFF
                out[p++] = ((b * B2Y + g * G2Y + r * R2Y + ROUND) shr SHIFT).toByte()
                i += cn
            }
        }
        return Img(w, h, 1, out)
    }

    fun of(b: Int, g: Int, r: Int): Int = (b * B2Y + g * G2Y + r * R2Y + ROUND) shr SHIFT
}
