package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize

/**
 * Content rect of a full capture -> base frame (baseW x baseH, BGR) with INTER_AREA (Resize.areaU8).
 * The content is always at least the base size (smaller = TOO_SMALL, checked by the caller through
 * [Geometry.tooSmall]); this throws IllegalArgumentException if it is not.
 */
class FrameNormalizer {
    fun normalize(full: Img, g: Geometry): Img {
        val c = g.content
        require(c.x >= 0 && c.y >= 0 && c.right <= full.width && c.bottom <= full.height) {
            "content rect $c outside the ${full.width}x${full.height} frame"
        }
        require(c.w >= g.baseW && c.h >= g.baseH) { "content ${c.w}x${c.h} smaller than ${g.baseW}x${g.baseH}" }
        return Resize.areaU8(full, c.x, c.y, c.w, c.h, g.baseW, g.baseH)
    }
}
