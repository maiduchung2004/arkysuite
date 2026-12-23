package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.max
import kotlin.math.min

class WhiteIcon(template: Img) {
    data class Look(val score: Double, val white: Double, val center: Pair<Int, Int>)

    private val width = template.width
    private val height = template.height
    private val halfSteps: List<HalfStep>

    init {
        val levels = darkestChannel(template, Rect(0, 0, width, height))
        halfSteps = listOf(0 to 0, 1 to 0, 0 to 1, 1 to 1).map { (right, down) -> HalfStep(moved(levels, right, down)) }
    }

    fun find(img: Img, region: Rect): Look {
        val x0 = region.x0.coerceIn(0, img.width)
        val x1 = region.x1.coerceIn(x0, img.width)
        val y0 = region.y0.coerceIn(0, img.height)
        val y1 = region.y1.coerceIn(y0, img.height)
        if (x1 - x0 < width || y1 - y0 < height) return Look(0.0, 0.0, Pair(x0 + width / 2, y0 + height / 2))
        val levels = darkestChannel(img, Rect(x0, y0, x1, y1))
        val strokes = strokesOf(levels)
        val whole = Rect(0, 0, levels.width, levels.height)
        val (step, best) = halfSteps.map { it to Ncc.argmax(Ncc.matchMap(strokes, it.strokes, whole)) }.maxBy { it.second.first }
        val (score, x, y) = best
        return Look(score.toDouble(), step.whiteAt(levels, x, y), Pair(x0 + x + width / 2, y0 + y + height / 2))
    }

    private class HalfStep(icon: Img) {
        val strokes = strokesOf(icon)
        private val width = icon.width
        private val strokePixels = icon.data.indices.filter { (icon.data[it].toInt() and 0xFF) > STROKE_WHITE }.toIntArray()
        private val level: Double

        init {
            require(strokePixels.isNotEmpty()) { "no white stroke in the template" }
            level = strokeMedian(icon, 0, 0)
        }

        fun whiteAt(levels: Img, x: Int, y: Int): Double = strokeMedian(levels, x, y) / level

        private fun strokeMedian(levels: Img, x: Int, y: Int): Double {
            val sorted = IntArray(strokePixels.size) { levels.get(x + strokePixels[it] % width, y + strokePixels[it] / width) }
            sorted.sort()
            return (sorted[(sorted.size - 1) / 2] + sorted[sorted.size / 2]) / 2.0
        }
    }

    private companion object {
        const val STROKE_WHITE = 200
        const val MIN_HEADROOM = 40
        const val GREY = 150
        const val GREY_TO_WHITE = 80
        val DISC_REACH = intArrayOf(0, 3, 4, 5, 6, 6, 6, 6, 6, 5, 4, 3, 0)

        fun darkestChannel(img: Img, area: Rect): Img {
            val w = area.x1 - area.x0
            val h = area.y1 - area.y0
            val out = ByteArray(w * h)
            var i = 0
            for (y in area.y0 until area.y1) {
                var p = (y * img.width + area.x0) * 3
                for (x in 0 until w) {
                    val b = img.data[p].toInt() and 0xFF
                    val g = img.data[p + 1].toInt() and 0xFF
                    val r = img.data[p + 2].toInt() and 0xFF
                    out[i++] = min(b, min(g, r)).toByte()
                    p += 3
                }
            }
            return Img(w, h, 1, out)
        }

        fun moved(levels: Img, right: Int, down: Int): Img {
            val w = levels.width
            val h = levels.height
            val count = (right + 1) * (down + 1)
            return Img(w, h, 1, ByteArray(w * h) {
                var sum = count / 2
                for (y in it / w..it / w + down) for (x in it % w..it % w + right) sum += levels.get(min(w - 1, x), min(h - 1, y))
                (sum / count).toByte()
            })
        }

        fun strokesOf(levels: Img): Img {
            val opened = overDisc(overDisc(levels, 255, ::min), 0, ::max)
            return Img(levels.width, levels.height, 1, ByteArray(levels.data.size) {
                val level = levels.data[it].toInt() and 0xFF
                val behind = opened.data[it].toInt() and 0xFF
                val overBehind = (level - behind) * 255 / max(255 - behind, MIN_HEADROOM)
                val nearWhite = (level - GREY).coerceIn(0, GREY_TO_WHITE) * 255 / GREY_TO_WHITE
                min(overBehind, nearWhite).toByte()
            })
        }

        inline fun overDisc(levels: Img, start: Int, pick: (Int, Int) -> Int): Img {
            val w = levels.width
            val h = levels.height
            val out = ByteArray(w * h)
            val radius = DISC_REACH.size / 2
            for (y in 0 until h) for (x in 0 until w) {
                var value = start
                for (row in max(0, y - radius)..min(h - 1, y + radius)) {
                    val reach = DISC_REACH[row - y + radius]
                    for (i in row * w + max(0, x - reach)..row * w + min(w - 1, x + reach)) {
                        value = pick(value, levels.data[i].toInt() and 0xFF)
                    }
                }
                out[y * w + x] = value.toByte()
            }
            return Img(w, h, 1, out)
        }
    }
}
