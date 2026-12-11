package io.github.maiduchung2004.arkysuite.core.ocr

/** Bounding box (x, y, w, h) and pixel count of one connected component, like cv2 CC_STAT_*. */
data class Component(val x: Int, val y: Int, val w: Int, val h: Int, val area: Int)

object Components {
    /**
     * 8-connectivity labelling of [mask] (row-major, w x h). Components come in raster order of their first pixel
     * (the order cv2.connectedComponentsWithStats numbers them in practice); callers must not rely on more.
     */
    fun label8(mask: BooleanArray, w: Int, h: Int): List<Component> {
        require(mask.size == w * h) { "mask size" }
        val seen = BooleanArray(w * h)
        val out = ArrayList<Component>()
        val stack = IntArray(w * h)
        for (start in 0 until w * h) {
            if (!mask[start] || seen[start]) continue
            var sp = 0
            stack[sp++] = start
            seen[start] = true
            var minX = Int.MAX_VALUE
            var minY = Int.MAX_VALUE
            var maxX = -1
            var maxY = -1
            var area = 0
            while (sp > 0) {
                val p = stack[--sp]
                val x = p % w
                val y = p / w
                area++
                if (x < minX) minX = x
                if (x > maxX) maxX = x
                if (y < minY) minY = y
                if (y > maxY) maxY = y
                for (dy in -1..1) {
                    val yy = y + dy
                    if (yy < 0 || yy >= h) continue
                    for (dx in -1..1) {
                        val xx = x + dx
                        if (xx < 0 || xx >= w) continue
                        val q = yy * w + xx
                        if (mask[q] && !seen[q]) {
                            seen[q] = true
                            stack[sp++] = q
                        }
                    }
                }
            }
            out.add(Component(minX, minY, maxX - minX + 1, maxY - minY + 1, area))
        }
        return out
    }
}
