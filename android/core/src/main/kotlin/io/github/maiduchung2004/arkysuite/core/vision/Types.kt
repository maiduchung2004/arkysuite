package io.github.maiduchung2004.arkysuite.core.vision

data class Rect(val x0: Int, val y0: Int, val x1: Int, val y1: Int) {
    val width: Int get() = x1 - x0
    val height: Int get() = y1 - y0
    fun intersects(o: Rect): Boolean = x0 < o.x1 && o.x0 < x1 && y0 < o.y1 && o.y0 < y1
    fun contains(x: Double, y: Double): Boolean = x >= x0 && x < x1 && y >= y0 && y < y1
}

data class Match(val score: Double, val x: Int, val y: Int)

enum class Anchor { LEFT, CENTER, RIGHT }

enum class ListPos { TOP, MIDDLE, BOTTOM }

data class ItemHit(val score: Double, val buyY: Int, val available: Boolean)

data class Resources(val gold: Long?, val skystone: Long?)

data class TapBox(val cx: Int, val cy: Int, val w: Int, val h: Int)

class FloatMap(val width: Int, val height: Int, val data: FloatArray) {
    fun get(x: Int, y: Int): Float = data[y * width + x]
}
