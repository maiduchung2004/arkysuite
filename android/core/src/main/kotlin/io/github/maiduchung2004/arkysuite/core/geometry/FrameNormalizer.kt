package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

class WideFrame(width: Int, height: Int, channels: Int, data: ByteArray, val hudAlt: Img) : Img(width, height, channels, data)

class FrameNormalizer {
    fun normalize(full: Img, g: Geometry, needHudAlt: Boolean = true): Img {
        val c = g.content
        require(c.x >= 0 && c.y >= 0 && c.right <= full.width && c.bottom <= full.height) {
            "content rect $c outside the ${full.width}x${full.height} frame"
        }
        require(c.w >= g.baseW && c.h >= g.baseH) { "content ${c.w}x${c.h} smaller than ${g.baseW}x${g.baseH}" }
        val base = Resize.areaU8(full, c.x, c.y, c.w, c.h, g.baseW, g.baseH)
        if (!needHudAlt) return base
        if (g.mode == FrameMode.WIDE) {
            if (c.w != 2 * g.baseW || c.h != 2 * g.baseH || c.right + 1 > full.width) return base
            val alt = Resize.areaU8(full, c.x + 1, c.y, c.w, 2 * HUD_ROWS, g.baseW, HUD_ROWS)
            return WideFrame(base.width, base.height, base.channels, base.data, alt)
        }
        if (c.h == g.baseH || c.bottom + 1 > full.height) return base
        val alt = Resize.areaU8(full, c.x, c.y + 1, c.w, c.h, g.baseW, g.baseH, rows = HUD_ROWS)
        return WideFrame(base.width, base.height, base.channels, base.data, alt)
    }

    fun normalizeRgba(
        buf: java.nio.ByteBuffer,
        bufW: Int,
        bufH: Int,
        rowStride: Int,
        pixelStride: Int,
        g: Geometry,
        needHudAlt: Boolean = true,
    ): Img {
        val c = g.content
        require(c.x >= 0 && c.y >= 0 && c.right <= bufW && c.bottom <= bufH) {
            "content rect $c outside the ${bufW}x${bufH} frame"
        }
        require(c.w >= g.baseW && c.h >= g.baseH) { "content ${c.w}x${c.h} smaller than ${g.baseW}x${g.baseH}" }
        val base = Resize.areaRgbaToBgrU8(buf, rowStride, pixelStride, c.x, c.y, c.w, c.h, g.baseW, g.baseH)
        if (!needHudAlt) return base
        if (g.mode == FrameMode.WIDE) {
            if (c.w != 2 * g.baseW || c.h != 2 * g.baseH || c.right + 1 > bufW) return base
            val alt = Resize.areaRgbaToBgrU8(buf, rowStride, pixelStride, c.x + 1, c.y, c.w, 2 * HUD_ROWS, g.baseW, HUD_ROWS)
            return WideFrame(base.width, base.height, base.channels, base.data, alt)
        }
        if (c.h == g.baseH || c.bottom + 1 > bufH) return base
        val alt = Resize.areaRgbaToBgrU8(buf, rowStride, pixelStride, c.x, c.y + 1, c.w, c.h, g.baseW, g.baseH, rows = HUD_ROWS)
        return WideFrame(base.width, base.height, base.channels, base.data, alt)
    }

    companion object {
        val HUD_ROWS = ShopLayout.PC.TOPBAR_REGION.y1
    }
}
