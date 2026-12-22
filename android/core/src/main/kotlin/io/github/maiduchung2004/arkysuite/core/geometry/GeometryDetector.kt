package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs
import kotlin.math.roundToInt

object GeometryDetector {
    const val BLACK = 12
    const val STEP = 4
    val R = ShopLayout.PC_W.toDouble() / ShopLayout.PC_H
    const val TOL = 0.01
    const val SNAP = 0.03
    private const val SIXTEEN_NINE = 16.0 / 9.0

    fun detect(
        frame: Img,
        captureScale: Double,
        wideAnchors: Map<String, Anchor> = emptyMap(),
        ignore: IntRect? = null,
    ): Geometry? {
        val w = frame.width
        val h = frame.height
        if (w <= 0 || h <= 0) return null
        if (!frame.anyAtLeast(ShopLayout.BLACK_MAX)) return null
        val cn = frame.channels
        val d = frame.data

        fun colBlack(x: Int): Boolean {
            var seen = false
            var y = 0
            while (y < h) {
                if (ignore == null || x < ignore.x || x >= ignore.right || y < ignore.y || y >= ignore.bottom) {
                    seen = true
                    val i = (y * w + x) * cn
                    for (c in 0 until cn) if ((d[i + c].toInt() and 0xFF) > BLACK) return false
                }
                y += STEP
            }
            return seen
        }

        fun rowBlack(y: Int): Boolean {
            var seen = false
            var x = 0
            while (x < w) {
                if (ignore == null || y < ignore.y || y >= ignore.bottom || x < ignore.x || x >= ignore.right) {
                    seen = true
                    val i = (y * w + x) * cn
                    for (c in 0 until cn) if ((d[i + c].toInt() and 0xFF) > BLACK) return false
                }
                x += STEP
            }
            return seen
        }

        var left = 0
        while (left < w && colBlack(left)) left++
        if (left == w) return null
        var right = 0
        while (right < w - left && colBlack(w - 1 - right)) right++
        var top = 0
        while (top < h && rowBlack(top)) top++
        if (top == h) return null
        var bottom = 0
        while (bottom < h - top && rowBlack(h - 1 - bottom)) bottom++

        val iw = w - left - right
        val ih = h - top - bottom
        if (iw <= 0 || ih <= 0) return null
        val a = iw.toDouble() / ih
        val side = left > 0 || right > 0
        val topBottom = top > 0 || bottom > 0
        val inner = IntRect(left, top, iw, ih)

        fun barMode() = if (side) FrameMode.PILLARBOX else FrameMode.LETTERBOX

        if (abs(a - R) <= TOL) {
            val mode = if (!side && !topBottom) FrameMode.FULL_16_9 else barMode()
            return Geometry(w, h, captureScale, inner, mode)
        }
        if ((side || topBottom) && abs(a / R - 1.0) <= SNAP) {
            val snapped = if (a > R) {
                val cw = (ih * SIXTEEN_NINE).roundToInt().coerceAtMost(iw)
                IntRect(left + (iw - cw) / 2, top, cw, ih)
            } else {
                val ch = (iw / SIXTEEN_NINE).roundToInt().coerceAtMost(ih)
                IntRect(left, top + (ih - ch) / 2, iw, ch)
            }
            return Geometry(w, h, captureScale, snapped, barMode())
        }
        if (a > R + TOL) {
            val allCenter = wideAnchors.values.all { it == Anchor.CENTER }
            if (allCenter) {
                val cw = (ih * SIXTEEN_NINE).roundToInt().coerceAtMost(iw)
                return Geometry(w, h, captureScale, IntRect(left + (iw - cw) / 2, top, cw, ih), FrameMode.WIDE)
            }
            val baseW = (iw * ShopLayout.PC_H.toDouble() / ih).roundToInt()
            return Geometry(w, h, captureScale, inner, FrameMode.WIDE, baseW = baseW)
        }
        if (!side && !topBottom && a < R - TOL) {
            val ch = (iw / SIXTEEN_NINE).roundToInt().coerceAtMost(ih)
            return Geometry(w, h, captureScale, IntRect(0, (ih - ch) / 2, iw, ch), FrameMode.LETTERBOX)
        }
        return null
    }
}
