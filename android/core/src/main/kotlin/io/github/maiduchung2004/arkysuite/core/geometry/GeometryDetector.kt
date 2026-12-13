package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Full capture frame -> Geometry (SPEC.md 1.4 detection rules).
 *  1. Bars: a column is black when its max over all channels, sampled on every 4th row, is <= 12. Leading /
 *     trailing black columns are the left / right bars; rows likewise (every 4th column) for top / bottom.
 *  2. Inner rect I, a = I.w / I.h, R = PC_W / PC_H (16:9):
 *     |a - R| <= 0.01 -> FULL_16_9 (no bars), PILLARBOX (side bars) or LETTERBOX (top / bottom bars), content = I;
 *     bars found but I off by <= 3 % -> snap to the 16:9 size centred in I;
 *     a > R + 0.01 (beyond the snap range when bars exist) -> WIDE, the wide area being I (a one-sided cutout bar
 *     or two thin bars around a still-wide picture also count; SPEC says "no side bars", widened for A1);
 *     no bars and a < R - 0.01 (tablets) -> LETTERBOX-like centre crop of the full width;
 *     anything else -> null.
 *  WIDE: with no anchors (or all CENTER, the default) the content is the centre 16:9 crop and baseW stays PC_W, which
 *  is the same as baseW' with every entry CENTER-anchored. With other anchors the content is the full width and
 *  baseW' = round(w * PC_H / h) (2400 x 1080 -> 1200).
 */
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
        if (left == w) return null                     // all dark (loading)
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
        // WIDE with or without side bars: a 20:9 phone can leave a one-sided cutout bar (or two thin bars when the
        // game caps its aspect below the screen's) around a picture that is still wider than 16:9. The wide area is
        // then the inner rect I. The bot runs and buys on it directly; isShop, the 0.80 popup item check and the
        // balance proof after each buy / refresh guard it.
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
