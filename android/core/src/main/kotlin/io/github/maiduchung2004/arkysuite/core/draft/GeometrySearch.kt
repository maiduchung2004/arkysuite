package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import kotlin.math.roundToInt

class GeometrySearch {
    private var lastRead: Geometry? = null
    private var latest: Geometry? = null
    private var widest: Geometry? = null
    private var turn = 0

    val likely: Geometry? get() = widest?.let(::besideBars)

    fun nextGuess(width: Int, height: Int, scale: Double): Geometry? {
        val whole = fullHeight(width, height, scale)
        val lit = widest?.takeIf { it.sameCapture(width, height, scale) }?.let(::besideBars)
        val read = lastRead?.takeIf { it.sameCapture(width, height, scale) && (lit == null || it.content.spans(lit.content)) }
        val guesses = listOfNotNull(read, lit, latest?.takeIf { it.sameCapture(width, height, scale) }?.let(::besideBars), whole)
            .filterNot { it.tooSmall }.distinctBy { it.content }
        val cycle = listOf(null) + guesses.take(1) + guesses.drop(1).flatMap { listOf(it, guesses.first()) }
        return cycle[turn++ % cycle.size]
    }

    fun measured(geometry: Geometry?) {
        latest = geometry
        if (geometry == null) return
        val before = widest?.takeIf { it.sameCapture(geometry.captureW, geometry.captureH, geometry.captureScale) }?.content ?: geometry.content
        val left = minOf(before.x, geometry.content.x)
        widest = fullHeight(geometry.captureW, geometry.captureH, geometry.captureScale, left, maxOf(before.right, geometry.content.right) - left)
    }

    fun read(geometry: Geometry) {
        lastRead = geometry
    }

    fun startOver() {
        latest = null
        widest = null
        turn = 0
    }

    private fun besideBars(measured: Geometry): Geometry {
        val content = measured.content
        val sixteenNine = minOf(measured.captureW, (measured.captureH * 16 / 9.0).roundToInt())
        val isNearlySixteenNine = content.w <= sixteenNine && content.w >= sixteenNine * (1 - GeometryDetector.SNAP)
        val wide = if (isNearlySixteenNine) sixteenNine else content.w
        val left = (content.x + (content.w - wide) / 2).coerceIn(0, measured.captureW - wide)
        return fullHeight(measured.captureW, measured.captureH, measured.captureScale, left, wide)
    }

    private fun IntRect.spans(other: IntRect) = x <= other.x && right >= other.right

    companion object {
        fun fullHeight(width: Int, height: Int, scale: Double, left: Int = 0, wide: Int = width): Geometry {
            val high = minOf(height, (wide * 9 / 16.0).roundToInt())
            val picture = IntRect(left, (height - high) / 2, wide, high)
            return Geometry(width, height, scale, picture, FrameMode.WIDE, (wide.toDouble() * DraftLayout.HEIGHT / high).roundToInt())
        }
    }
}
