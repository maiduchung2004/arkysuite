package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

/**
 * A base frame with its HUD band sampled a second time (SPEC.md 2.3): [hudAlt] is rows 0 until [HUD_ROWS] of the base
 * frame taken one capture px further on, on another sampling phase. WIDE at scale 2: one column right; every base pixel
 * is the mean of two screen columns, so a number the game draws on an odd screen column is blurred across two base
 * pixels in the base frame and sharp in [hudAlt]; RealShopVision reads the Skystone in whichever of the two shows its
 * icon best. Any other geometry with a capture row under the content and a scale above 1 (LETTERBOX tablets): one row
 * down, at the same scale; a digit unsure on one phase (an "8" near a "6" at 1512 x 1080) reads sure on the other, and
 * RealShopVision reads the Gold and the Skystone there when the base frame gives null.
 */
class WideFrame(width: Int, height: Int, channels: Int, data: ByteArray, val hudAlt: Img) : Img(width, height, channels, data)

/**
 * Content rect of a full capture -> base frame (baseW x baseH, BGR) with INTER_AREA (Resize.areaU8).
 * The content is always at least the base size (smaller = TOO_SMALL, checked by the caller through
 * [Geometry.tooSmall]); this throws IllegalArgumentException if it is not.
 */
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
            // WIDE at scale 2 with one more capture column to the right of the content: the HUD band again, one column on
            if (c.w != 2 * g.baseW || c.h != 2 * g.baseH || c.right + 1 > full.width) return base
            val alt = Resize.areaU8(full, c.x + 1, c.y, c.w, 2 * HUD_ROWS, g.baseW, HUD_ROWS)
            return WideFrame(base.width, base.height, base.channels, base.data, alt)
        }
        // one more capture row under the content (a LETTERBOX bar): the HUD band of the content one row lower, same scale
        if (c.h == g.baseH || c.bottom + 1 > full.height) return base
        val alt = Resize.areaU8(full, c.x, c.y + 1, c.w, c.h, g.baseW, g.baseH, rows = HUD_ROWS)
        return WideFrame(base.width, base.height, base.channels, base.data, alt)
    }

    /** Same as [normalize], reading directly from an RGBA [ByteBuffer] without an intermediate full-size BGR copy. */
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
        /** Rows of [WideFrame.hudAlt]: the top bar, where the gold and Skystone are read. */
        val HUD_ROWS = ShopLayout.PC.TOPBAR_REGION.y1
    }
}
