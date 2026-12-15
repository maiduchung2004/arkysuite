package io.github.maiduchung2004.arkysuite.core.image

object Gray {
    // OpenCV 5.0 (the version the fixtures come from) uses 15-bit coefficients for uint8 BGR2GRAY. SPEC.md 1.3 says
    // (B*1868 + G*9617 + R*4899 + 8192) shr 14 (the OpenCV 4 formula), which differs from cv2 5.0 on 43,864 of the
    // 16.7 M colours; this one was checked equal to cv2 5.0.0 on all 16,777,216 BGR colours (09/12/2026).
    private const val B2Y = 3735
    private const val G2Y = 19235
    private const val R2Y = 9798
    private const val SHIFT = 15
    private const val ROUND = 1 shl (SHIFT - 1)

    /** OpenCV 5 COLOR_BGR2GRAY on uint8, exact: (B*3735 + G*19235 + R*9798 + 16384) shr 15. */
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

    /** Grayscale conversion of a sub-rectangle [x0, x1) x [y0, y1) without an intermediate BGR crop. */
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

    /** Gray value of one BGR pixel (same formula). */
    fun of(b: Int, g: Int, r: Int): Int = (b * B2Y + g * G2Y + r * R2Y + ROUND) shr SHIFT
}
