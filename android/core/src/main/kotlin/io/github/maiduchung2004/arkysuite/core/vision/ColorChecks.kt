package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.max
import kotlin.math.min

object ColorChecks {
    private val LOADING_TIPS_Y = intArrayOf(233, 291)
    private val LOADING_FLANKS_Y = intArrayOf(232, 298)
    private const val LOADING_TIP = 13
    private const val LOADING_FLANK = 26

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

    /** The spinner of a game that waits for its server: a white diamond turning on its upright axis, so its two tips stay in
     *  place, and beside the tips the dimmed screen is dark (a bright scene lights both places). */
    fun connectionLoading(img: Img): Boolean {
        val mid = img.width / 2
        if (img.channels != 3 || mid < LOADING_FLANK || img.height < LOADING_TIPS_Y.last() + LOADING_TIP) return false
        fun count(x0: Int, y0: Int, rows: Int, test: (Int) -> Boolean): Int {
            var n = 0
            for (y in y0 until y0 + rows) for (x in x0 until x0 + LOADING_TIP) if (test((y * img.width + x) * 3)) n++
            return n
        }
        fun value(i: Int) = img.data[i].toInt() and 0xFF
        return LOADING_TIPS_Y.all { y -> count(mid - 6, y, LOADING_TIP) { i -> (0..2).all { value(i + it) >= 200 } } >= 8 } &&
            LOADING_FLANKS_Y.all { y ->
                listOf(mid - LOADING_FLANK, mid + 14).all { x -> count(x, y, 8) { i -> (0..2).any { value(i + it) >= 130 } } <= 3 }
            }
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
