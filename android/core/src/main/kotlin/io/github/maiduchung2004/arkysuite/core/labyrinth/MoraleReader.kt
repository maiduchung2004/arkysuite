package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

class MoraleReader(sheet: Img) {
    class Glyph(val x: Int, val digit: FImg?) {
        val isMinus: Boolean get() = digit == null
    }

    private class Blob(val label: Int, val x: Int, val y: Int, val w: Int, val h: Int, val area: Int)

    private val samples: List<FloatArray> = List(DIGIT_COUNT) { d ->
        require(sheet.channels == 1 && sheet.width == DIGIT_COUNT * GLYPH_W && sheet.height == GLYPH_H) {
            "bad digit sheet ${sheet.width}x${sheet.height}x${sheet.channels}"
        }
        FloatArray(GLYPH_W * GLYPH_H) { i -> sheet.get(d * GLYPH_W + i % GLYPH_W, i / GLYPH_W) / 255f }
    }

    fun read(img: Img): Int? {
        val area = LabyrinthLayout.forWidth(img.width).region(LabyrinthLayout.MORALE_REGION)
        return value(glyphs(img, area))
    }

    fun value(glyphs: List<Glyph>): Int? {
        val digits = glyphs.mapNotNull { it.digit }
        if (digits.size !in 1..MAX_DIGITS) return null
        val size = digits.fold(0) { acc, g -> acc * 10 + nearestDigit(g) }
        val value = if (glyphs.first().isMinus) -size else size
        return if (abs(value) <= MAX_MORALE) value else null
    }

    fun glyphs(img: Img, area: Rect): List<Glyph> {
        val w = area.width
        val h = area.height
        val mask = whiteMask(img, area)
        val labels = IntArray(w * h)
        val blobs = label(mask, labels, w, h)
        val digits = blobs
            .filter { it.area >= MIN_AREA && it.h in DIGIT_H && it.w <= DIGIT_MAX_W && it.y >= DIGIT_MIN_Y }
            .sortedBy { it.x }
            .map { Glyph(it.x, shrink(labels, w, it)) }
        if (digits.isEmpty()) return digits
        val first = digits.first().x
        val minus = blobs.firstOrNull {
            it.h <= MINUS_MAX_H && it.w in MINUS_W && it.y + it.h / 2.0 in MINUS_MIDDLE &&
                it.x + it.w <= first && first - (it.x + it.w) <= MINUS_MAX_GAP
        }
        return if (minus == null) digits else listOf(Glyph(minus.x, null)) + digits
    }

    private fun nearestDigit(glyph: FImg): Int {
        var best = 0
        var bestSum = Double.POSITIVE_INFINITY
        for ((digit, sample) in samples.withIndex()) {
            var sum = 0.0
            for (i in sample.indices) {
                val d = sample[i] - glyph.data[i]
                sum += d * d
            }
            if (sum < bestSum) {
                bestSum = sum
                best = digit
            }
        }
        return best
    }

    private fun whiteMask(img: Img, area: Rect): BooleanArray {
        require(img.channels == 3 && area.x0 >= 0 && area.y0 >= 0 && area.x1 <= img.width && area.y1 <= img.height) {
            "Morale area $area outside ${img.width}x${img.height}x${img.channels}"
        }
        val w = area.width
        val mask = BooleanArray(w * area.height)
        for (y in 0 until area.height) for (x in LabyrinthLayout.MORALE_DIGIT_X0 until w) {
            val b = img.get(area.x0 + x, area.y0 + y, 0)
            val g = img.get(area.x0 + x, area.y0 + y, 1)
            val r = img.get(area.x0 + x, area.y0 + y, 2)
            val dark = min(b, min(g, r))
            mask[y * w + x] = dark > WHITE_MIN && max(b, max(g, r)) - dark < WHITE_RANGE
        }
        return mask
    }

    private fun label(mask: BooleanArray, labels: IntArray, w: Int, h: Int): List<Blob> {
        val out = ArrayList<Blob>()
        val stack = IntArray(w * h)
        for (start in mask.indices) {
            if (!mask[start] || labels[start] != 0) continue
            val id = out.size + 1
            var top = 0
            stack[top++] = start
            labels[start] = id
            var x0 = w
            var y0 = h
            var x1 = -1
            var y1 = -1
            var area = 0
            while (top > 0) {
                val p = stack[--top]
                val x = p % w
                val y = p / w
                area++
                x0 = min(x0, x)
                x1 = max(x1, x)
                y0 = min(y0, y)
                y1 = max(y1, y)
                for (ny in max(0, y - 1)..min(h - 1, y + 1)) for (nx in max(0, x - 1)..min(w - 1, x + 1)) {
                    val q = ny * w + nx
                    if (mask[q] && labels[q] == 0) {
                        labels[q] = id
                        stack[top++] = q
                    }
                }
            }
            out.add(Blob(id, x0, y0, x1 - x0 + 1, y1 - y0 + 1, area))
        }
        return out
    }

    private fun shrink(labels: IntArray, w: Int, blob: Blob): FImg {
        val ink = FloatArray(blob.w * blob.h) { i ->
            if (labels[(blob.y + i / blob.w) * w + blob.x + i % blob.w] == blob.label) 1f else 0f
        }
        return Resize.areaF32(FImg(blob.w, blob.h, ink), GLYPH_W, GLYPH_H)
    }

    companion object {
        const val GLYPH_W = 8
        const val GLYPH_H = 14
        const val DIGIT_COUNT = 10
        const val MAX_DIGITS = 2
        const val MAX_MORALE = 50
        private const val WHITE_MIN = 160
        private const val WHITE_RANGE = 70
        private const val MIN_AREA = 3
        private val DIGIT_H = 9..16
        private const val DIGIT_MAX_W = 14
        private const val DIGIT_MIN_Y = 4
        private const val MINUS_MAX_H = 3
        private val MINUS_W = 3..9
        private val MINUS_MIDDLE = 15.0..22.0
        private const val MINUS_MAX_GAP = 6
    }
}
