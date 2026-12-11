package io.github.maiduchung2004.arkysuite.core.vision

/** Half-open rectangle in base-frame coordinates, (x0, y0, x1, y1) like the Python tuples. */
data class Rect(val x0: Int, val y0: Int, val x1: Int, val y1: Int) {
    val width: Int get() = x1 - x0
    val height: Int get() = y1 - y0
    fun intersects(o: Rect): Boolean = x0 < o.x1 && o.x0 < x1 && y0 < o.y1 && o.y0 < y1
    fun contains(x: Double, y: Double): Boolean = x >= x0 && x < x1 && y >= y0 && y < y1
}

/** Best template position: x, y = template top-left in frame coordinates. score = the float32 NCC value. */
data class Match(val score: Double, val x: Int, val y: Int)

enum class Anchor { LEFT, CENTER, RIGHT }

enum class ListPos { TOP, MIDDLE, BOTTOM }

/** One row that shows an item: match score, y of its Buy button and whether the button is green (in stock). */
data class ItemHit(val score: Double, val buyY: Int, val available: Boolean)

data class Resources(val gold: Long?, val skystone: Long?)

/** Button tap box: centre (cx, cy), width, height (base px). For BUY_ROW_BOX cy is relative to the row's buy y. */
data class TapBox(val cx: Int, val cy: Int, val w: Int, val h: Int)

/** NCC result map (float32 like cv2.matchTemplate), row-major. */
class FloatMap(val width: Int, val height: Int, val data: FloatArray) {
    fun get(x: Int, y: Int): Float = data[y * width + x]
}
