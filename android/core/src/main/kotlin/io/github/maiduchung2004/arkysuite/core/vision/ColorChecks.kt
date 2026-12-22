package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.max
import kotlin.math.min

object ColorChecks {
    fun connectionBand(img: Img, layout: ShopLayout, xOffset: Int = 0): Boolean {
        require(img.channels == 3)
        val x0 = (layout.CONN_X.first + xOffset).coerceIn(0, img.width)
        val x1 = min(layout.CONN_X.second + xOffset, img.width)
        if (x1 <= x0) return false
        for (ey in intArrayOf(layout.CONN_EDGES.first, layout.CONN_EDGES.second)) {
            var minCol = Int.MAX_VALUE
            val r0 = max(0, ey - 3)
            val r1 = min(img.height, ey + 3)
            if (r1 <= r0) return false
            for (x in x0 until x1) {
                var colMax = -1
                for (y in r0 until r1) {
                    val i = (y * img.width + x) * 3
                    val s = (img.data[i].toInt() and 0xFF) + (img.data[i + 1].toInt() and 0xFF) + (img.data[i + 2].toInt() and 0xFF)
                    if (s > colMax) colMax = s
                }
                if (colMax < minCol) minCol = colMax
            }
            if (minCol <= 105) return false
        }
        val row = layout.CONN_BAND_ROW
        if (row >= img.height) return false
        var minBR = Int.MAX_VALUE
        for (x in x0 until x1) {
            val i = (row * img.width + x) * 3
            val d = (img.data[i].toInt() and 0xFF) - (img.data[i + 2].toInt() and 0xFF)
            if (d < minBR) minBR = d
        }
        return minBR > 25
    }

    fun connectionPlain(img: Img, layout: ShopLayout, xOffset: Int = 0): Boolean {
        val cn = img.channels
        val x0 = (layout.CONN_X.first + xOffset).coerceIn(0, img.width)
        val x1 = (layout.CONN_X.second + xOffset).coerceIn(x0, img.width)
        val y0 = layout.CONN_PLAIN_Y.first.coerceIn(0, img.height)
        val y1 = layout.CONN_PLAIN_Y.second.coerceIn(y0, img.height)
        if (x1 == x0 || y1 == y0) return false
        val d = img.data
        for (y in y0 until y1) {
            val end = (y * img.width + x1) * cn
            for (i in (y * img.width + x0) * cn until end) if ((d[i].toInt() and 0xFF) >= 115) return false
        }
        return true
    }

    fun redMinusBlue(img: Img, rows: Int): FImg {
        val h = min(rows, img.height)
        val w = img.width
        val out = FloatArray(w * h)
        for (p in 0 until w * h) {
            val i = p * img.channels
            out[p] = ((img.data[i + 2].toInt() and 0xFF) - (img.data[i].toInt() and 0xFF)).toFloat()
        }
        return FImg(w, h, out)
    }
}
