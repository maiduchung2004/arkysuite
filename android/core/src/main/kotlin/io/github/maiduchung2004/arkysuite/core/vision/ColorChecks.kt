package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.max
import kotlin.math.min

/** Colour rules that need no template (steam_window.py connection_band / connection_plain, e7bot.py find_resource_boxes red_minus_blue). Base-frame BGR images. */
object ColorChecks {
    /**
     * The game's "connection error" band: bright grey top / bottom edges across the whole width and a blue row.
     * edge(y) = min over columns of (max over rows y-3 until y+3 of the channel mean); both edges > 35, and
     * min over x of (B - R) at row 370 > 25. Rows and columns: [ShopLayout.CONN_EDGES], [ShopLayout.CONN_BAND_ROW],
     * [ShopLayout.CONN_X].
     */
    fun connectionBand(img: Img, layout: ShopLayout, xOffset: Int = 0): Boolean {
        require(img.channels == 3)
        val x0 = (layout.CONN_X.first + xOffset).coerceIn(0, img.width)
        val x1 = min(layout.CONN_X.second + xOffset, img.width)
        if (x1 <= x0) return false
        for (ey in intArrayOf(layout.CONN_EDGES.first, layout.CONN_EDGES.second)) {
            // channel mean > 35  <=>  channel sum > 105 (exact for integer sums)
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

    /**
     * The lower half of the band is empty: img[300:378, 20:baseW-20].max() < 115 ([ShopLayout.CONN_PLAIN_Y],
     * [ShopLayout.CONN_X]). Scans the region in place (numpy slice clamping) and stops at the first bright value.
     */
    fun connectionPlain(img: Img, layout: ShopLayout, xOffset: Int = 0): Boolean {
        val cn = img.channels
        val x0 = (layout.CONN_X.first + xOffset).coerceIn(0, img.width)
        val x1 = (layout.CONN_X.second + xOffset).coerceIn(x0, img.width)
        val y0 = layout.CONN_PLAIN_Y.first.coerceIn(0, img.height)
        val y1 = layout.CONN_PLAIN_Y.second.coerceIn(y0, img.height)
        if (x1 == x0 || y1 == y0) return false  // numpy max of an empty array raises; never happens on a base frame
        val d = img.data
        for (y in y0 until y1) {
            val end = (y * img.width + x1) * cn
            for (i in (y * img.width + x0) * cn until end) if ((d[i].toInt() and 0xFF) >= 115) return false
        }
        return true
    }

    /** float32 R - B of img[:rows] (red-minus-blue makes the gold icon immune to the white light streak). */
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
