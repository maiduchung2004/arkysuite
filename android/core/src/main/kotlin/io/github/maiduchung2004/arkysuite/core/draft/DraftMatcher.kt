package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Warp
import kotlin.math.max
import kotlin.math.sqrt

data class KnownMatch(val score: Double, val gain: Double)

data class HeroMatch(val code: String, val score: Double, val gap: Double, val gain: Double, val known: KnownMatch?)

class DraftMatcher(private val templates: TemplateSet, firstStep: Boolean) {
    private val width = templates.width
    private val height = templates.height
    private val pixels = width * height
    private val codes = templates.codes
    private val samples = DoubleArray(codes.size)
    private val mean = DoubleArray(codes.size)
    private val spread = DoubleArray(codes.size)
    private val halfSize = if (firstStep) HalfSizeTemplates(templates) else null

    init {
        for (template in codes.indices) {
            var count = 0
            var sum = 0L
            var squares = 0L
            for (pixel in 0 until pixels) if (templates.inside(template, pixel)) {
                count += 3
                for (c in 0 until 3) {
                    val colour = templates.colour(template, pixel, c)
                    sum += colour
                    squares += colour * colour
                }
            }
            samples[template] = count.toDouble()
            mean[template] = sum.toDouble() / count
            spread[template] = squares - sum.toDouble() * sum / count
        }
    }

    fun window(canon: Img, centre: Spot): Img =
        Warp.subPixelRect(canon, centre.x, centre.y, width + 2 * DraftLayout.REACH, height + 2 * DraftLayout.REACH)

    fun match(around: Img, known: String?): HeroMatch {
        val chosen = halfSize?.closest(around, EXACT_TEMPLATES)
        if (chosen != null) for (template in codes.indices) if (codes[template] == known) chosen[template] = true
        val search = ExactSearch(around)
        val scores = DoubleArray(codes.size) { Double.NEGATIVE_INFINITY }
        val gains = DoubleArray(codes.size)
        for (template in codes.indices) if (chosen == null || chosen[template]) {
            search.run(template)
            scores[template] = search.score
            gains[template] = search.gain
        }
        val best = highest(scores) { true }
        val runnerUp = highest(scores) { codes[it] != codes[best] }
        val knownBest = highest(scores) { codes[it] == known }
        return HeroMatch(
            codes[best], scores[best], scores[best] - (if (runnerUp < 0) 0.0 else scores[runnerUp]), gains[best],
            if (knownBest < 0) null else KnownMatch(scores[knownBest], gains[knownBest]),
        )
    }

    private inline fun highest(scores: DoubleArray, allowed: (Int) -> Boolean): Int {
        var best = -1
        for (i in scores.indices) {
            if (scores[i] == Double.NEGATIVE_INFINITY || !allowed(i)) continue
            if (best < 0 || scores[i] > scores[best]) best = i
        }
        return best
    }

    private inner class ExactSearch(around: Img) {
        private val aroundWidth = around.width
        private val colours = IntArray(around.data.size) { around.data[it].toInt() and 0xFF }
        private val sums = IntArray(around.width * around.height)
        private val squares = IntArray(sums.size)
        private val boxSums = IntArray(SHIFTS * SHIFTS)
        private val boxSquares = IntArray(boxSums.size)
        private val patch = IntArray(pixels * 3)
        private val outside = IntArray(pixels)
        private var outsideCount = 0
        var score = 0.0
            private set
        var gain = 0.0
            private set

        init {
            for (at in sums.indices) for (c in 0 until 3) {
                val colour = colours[at * 3 + c]
                sums[at] += colour
                squares[at] += colour * colour
            }
            for (position in boxSums.indices) for (y in 0 until height) {
                val row = corner(position) + y * aroundWidth
                for (at in row until row + width) {
                    boxSums[position] += sums[at]
                    boxSquares[position] += squares[at]
                }
            }
        }

        private fun corner(position: Int): Int = position / SHIFTS * aroundWidth + position % SHIFTS

        fun run(template: Int) {
            outsideCount = 0
            for (pixel in 0 until pixels) {
                val inside = templates.inside(template, pixel)
                if (!inside) outside[outsideCount++] = pixel / width * aroundWidth + pixel % width
                for (c in 0 until 3) patch[pixel * 3 + c] = if (inside) templates.colour(template, pixel, c) else 0
            }
            score = Double.NEGATIVE_INFINITY
            for (position in boxSums.indices) tryPosition(template, position)
        }

        private fun tryPosition(template: Int, position: Int) {
            val corner = corner(position)
            var products = 0
            for (y in 0 until height) products += dot(patch, y * width * 3, colours, (corner + y * aroundWidth) * 3, width * 3)
            var sum = boxSums[position]
            var square = boxSquares[position]
            for (i in 0 until outsideCount) {
                sum -= sums[corner + outside[i]]
                square -= squares[corner + outside[i]]
            }
            val count = samples[template]
            val common = products - mean[template] * sum
            val variance = max(square - sum.toDouble() * sum / count, count)
            val found = common / sqrt(spread[template] * variance)
            if (found > score) {
                score = found
                gain = common / spread[template]
            }
        }

        private fun dot(a: IntArray, aStart: Int, b: IntArray, bStart: Int, count: Int): Int {
            var sum = 0
            for (i in 0 until count) sum += a[aStart + i] * b[bStart + i]
            return sum
        }
    }

    private companion object {
        const val EXACT_TEMPLATES = 16
        const val SHIFTS = 2 * DraftLayout.REACH + 1
    }
}

private class HalfSizeTemplates(templates: TemplateSet) {
    private val count = templates.codes.size
    private val width = templates.width / 2
    private val height = templates.height / 2
    private val masks = Array(width * height) { FloatArray(count) }
    private val patches = Array(width * height) { FloatArray(count) }
    private val samples = FloatArray(count)
    private val spread = FloatArray(count)

    init {
        for (template in 0 until count) {
            val pixelsOfBlock = intArrayOf(0, 1, templates.width, templates.width + 1)
            val firstPixels = IntArray(width * height) { (it / width * templates.width + it % width) * 2 }
            val grey = FloatArray(firstPixels.size) { cell ->
                blockGrey(firstPixels[cell], templates.width) { pixel, channel -> templates.colour(template, pixel, channel) }
            }
            var sum = 0f
            for (cell in grey.indices) {
                if (pixelsOfBlock.any { !templates.inside(template, firstPixels[cell] + it) }) continue
                masks[cell][template] = 1f
                samples[template] += 1f
                sum += grey[cell]
            }
            val mean = sum / samples[template]
            for (cell in grey.indices) if (masks[cell][template] == 1f) {
                val centred = grey[cell] - mean
                patches[cell][template] = centred
                spread[template] += centred * centred
            }
        }
    }

    fun closest(around: Img, wanted: Int): BooleanArray {
        val columns = around.width - 1
        val grey = FloatArray(columns * (around.height - 1)) { block ->
            blockGrey(block / columns * around.width + block % columns, around.width) { pixel, channel ->
                around.data[pixel * 3 + channel].toInt() and 0xFF
            }
        }
        val scores = FloatArray(count) { Float.NEGATIVE_INFINITY }
        val products = FloatArray(count)
        val sums = FloatArray(count)
        val squares = FloatArray(count)
        for (dy in 0..2 * DraftLayout.REACH) for (dx in 0..2 * DraftLayout.REACH) {
            products.fill(0f)
            sums.fill(0f)
            squares.fill(0f)
            for (y in 0 until height) for (x in 0 until width) {
                val seen = grey[(2 * y + dy) * columns + 2 * x + dx]
                addScaled(patches[y * width + x], seen, products)
                addScaled(masks[y * width + x], seen, sums)
                addScaled(masks[y * width + x], seen * seen, squares)
            }
            for (template in 0 until count) {
                val variance = max(squares[template] - sums[template] * sums[template] / samples[template], samples[template])
                val score = products[template] / sqrt(spread[template] * variance)
                if (score > scores[template]) scores[template] = score
            }
        }
        return highest(scores, wanted)
    }

    private fun highest(scores: FloatArray, wanted: Int): BooleanArray {
        val chosen = BooleanArray(count)
        repeat(minOf(wanted, count)) {
            var best = -1
            for (i in 0 until count) if (!chosen[i] && (best < 0 || scores[i] > scores[best])) best = i
            chosen[best] = true
        }
        return chosen
    }

    private fun addScaled(values: FloatArray, factor: Float, totals: FloatArray) {
        for (i in totals.indices) totals[i] += values[i] * factor
    }

    private inline fun blockGrey(firstPixel: Int, rowLength: Int, colour: (Int, Int) -> Int): Float {
        var sum = 0f
        for (row in 0..1) for (column in 0..1) {
            val pixel = firstPixel + row * rowLength + column
            sum += colour(pixel, 0) * BLUE + colour(pixel, 1) * GREEN + colour(pixel, 2) * RED
        }
        return sum / 4
    }

    private companion object {
        const val BLUE = 0.114f
        const val GREEN = 0.587f
        const val RED = 0.299f
    }
}
