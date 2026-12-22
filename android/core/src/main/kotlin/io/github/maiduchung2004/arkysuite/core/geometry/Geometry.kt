package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

enum class FrameMode { FULL_16_9, PILLARBOX, LETTERBOX, WIDE }

data class IntRect(val x: Int, val y: Int, val w: Int, val h: Int) {
    val right: Int get() = x + w
    val bottom: Int get() = y + h
}

data class Geometry(
    val captureW: Int, val captureH: Int, val captureScale: Double, val content: IntRect,
    val mode: FrameMode, val baseW: Int = ShopLayout.PC_W, val baseH: Int = ShopLayout.PC_H,
) {
    init {
        require(captureScale > 0) { "captureScale must be > 0" }
        require(content.w > 0 && content.h > 0) { "empty content rect" }
    }

    fun toDevice(bx: Double, by: Double): Pair<Float, Float> {
        val x = (content.x + bx * content.w / baseW) / captureScale
        val y = (content.y + by * content.h / baseH) / captureScale
        return Pair(x.toFloat(), y.toFloat())
    }

    fun toBase(dx: Float, dy: Float): Pair<Double, Double>? {
        val cx = dx * captureScale
        val cy = dy * captureScale
        val bx = (cx - content.x) * baseW / content.w
        val by = (cy - content.y) * baseH / content.h
        if (bx < -1e-3 || by < -1e-3 || bx >= baseW + 1e-3 || by >= baseH + 1e-3) return null
        return Pair(bx.coerceIn(0.0, baseW.toDouble()), by.coerceIn(0.0, baseH.toDouble()))
    }

    val tooSmall: Boolean get() = content.w < baseW || content.h < baseH

    fun layout(anchors: Map<String, Anchor> = emptyMap()): ShopLayout = ShopLayout.forWidth(baseW, anchors)

    val key: String get() = "${captureW}x${captureH}:${mode}:${content.x},${content.y},${content.w},${content.h}"

    fun sameCapture(w: Int, h: Int, scale: Double): Boolean =
        captureW == w && captureH == h && kotlin.math.abs(captureScale - scale) <= SCALE_EPS

    companion object {
        const val SCALE_EPS = 1e-9
    }
}
