package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs

data class ScreenSize(val width: Int, val height: Int) {
    val longSide: Int get() = maxOf(width, height)
    val shortSide: Int get() = minOf(width, height)
    val isPortrait: Boolean get() = height > width
}

class PanelPlacer(private val bubblePixels: Int) {
    private var zone: PanelZone? = PanelZone.BUBBLE
    private var draggable = false
    private var held = false
    private var moved: IntRect? = null

    fun show(view: DraftView) {
        zone = view.zone
        draggable = view.canDrag
        if (view.state != PanelState.WATCHING) moved = null
        if (!draggable) held = false
    }

    fun place(measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        val zone = zone ?: return null
        val geometry = measured?.takeIf { it.isOf(screen) }
        val pictures = geometry?.let(::listOf) ?: possiblePictures(likely, screen)
        if (zone != PanelZone.BUBBLE) return clearIn(pictures, zone).inside(screen)
        val chosen = moved?.inside(screen)
        moved = chosen?.takeIf { held || !coversWhatIsRead(it, pictures, screen) }
        return moved ?: home(geometry, screen)
    }

    fun drag(dx: Int, dy: Int, measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        if (!draggable) return null
        val from = place(measured, screen, likely) ?: return null
        held = true
        moved = from.copy(x = from.x + dx, y = from.y + dy).inside(screen)
        return moved
    }

    fun letGo(measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        held = false
        return place(measured, screen, likely)
    }

    private fun possiblePictures(likely: Geometry?, screen: ScreenSize): List<Geometry> {
        val whole = wholeScreen(screen)
        return listOfNotNull(whole, likely?.takeIf { it.isOf(screen) && it.isAsHighAs(whole) })
    }

    private fun clearIn(pictures: List<Geometry>, zone: PanelZone): IntRect {
        val places = pictures.map { DraftLayout.zonePixels(zone, it, bubblePixels) }
        val first = places.first()
        val left = places.maxOf { it.x }
        val shared = first.copy(x = left, w = places.minOf { it.right } - left)
        return if (shared.w >= narrowest(zone, pictures.first())) shared else first
    }

    private fun narrowest(zone: PanelZone, picture: Geometry): Double {
        val box = DraftLayout.forWidth(ShopLayout.PC_W).zone(zone, 0.0)
        return (box.x1 - box.x0) * picture.content.h / picture.captureScale / picture.baseH - ROUNDING
    }

    private fun home(geometry: Geometry?, screen: ScreenSize): IntRect {
        val corner = IntRect(0, screen.height - bubblePixels, bubblePixels, bubblePixels)
        return (geometry?.let { DraftLayout.zonePixels(PanelZone.BUBBLE, it, bubblePixels) } ?: corner).inside(screen)
    }

    private fun coversWhatIsRead(bubble: IntRect, pictures: List<Geometry>, screen: ScreenSize): Boolean =
        !screen.isPortrait && pictures.any { DraftLayout.coversReadBox(bubble, it) }

    private fun Geometry.isOf(screen: ScreenSize): Boolean =
        abs(captureW / captureScale - screen.longSide) <= ROUNDING && abs(captureH / captureScale - screen.shortSide) <= ROUNDING

    private fun Geometry.isAsHighAs(other: Geometry): Boolean =
        abs(content.h / captureScale - other.content.h / other.captureScale) <= ROUNDING

    private fun IntRect.inside(screen: ScreenSize): IntRect {
        val width = minOf(w, screen.width)
        val height = minOf(h, screen.height)
        return IntRect(x.coerceIn(0, screen.width - width), y.coerceIn(0, screen.height - height), width, height)
    }

    companion object {
        private const val ROUNDING = 2.0

        fun wholeScreen(screen: ScreenSize): Geometry = GeometrySearch.fullHeight(screen.longSide, screen.shortSide, 1.0)
    }
}
