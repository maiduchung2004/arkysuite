package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs
import kotlin.math.sqrt

data class ScreenSize(val width: Int, val height: Int) {
    val longSide: Int get() = maxOf(width, height)
    val shortSide: Int get() = minOf(width, height)
    val isPortrait: Boolean get() = height > width
}

class PanelPlacer(private val bubblePixels: Int) {
    private var zone: PanelZone? = PanelZone.BUBBLE
    private var held = false
    private val moved = HashMap<PanelZone, IntRect>()
    private val heights = HashMap<PanelZone, Int>()

    fun show(view: DraftView) {
        zone = view.zone
        if (zone == null) held = false
    }

    fun shownHeight(height: Int) {
        zone?.let { heights[it] = height }
    }

    fun place(measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        val zone = zone ?: return null
        val home = home(zone, measured, screen, likely)
        val chosen = moved[zone]?.let { shown(home, zone).copy(x = it.x, y = it.y) } ?: return home
        val place = if (held) chosen.inside(screen) else settled(chosen, zone, measured, screen, likely) ?: return home
        return home.copy(x = place.x, y = place.y)
    }

    fun drag(dx: Int, dy: Int, measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        val zone = zone ?: return null
        val from = moved[zone]?.takeIf { held } ?: place(measured, screen, likely)?.let { shown(it, zone) } ?: return null
        held = true
        moved[zone] = from.copy(x = from.x + dx, y = from.y + dy)
        return place(measured, screen, likely)
    }

    fun letGo(measured: Geometry?, screen: ScreenSize, likely: Geometry? = null): IntRect? {
        held = false
        val zone = zone ?: return null
        val place = moved[zone]?.takeIf { it.hasItsMiddleIn(safeArea(screen)) }?.let { settled(it, zone, measured, screen, likely) }
        if (place == null) moved.remove(zone) else moved[zone] = place
        return place(measured, screen, likely)
    }

    private fun home(zone: PanelZone, measured: Geometry?, screen: ScreenSize, likely: Geometry?): IntRect =
        if (zone == PanelZone.BUBBLE) bubbleHome(measured?.takeIf { it.isOf(screen) }, screen)
        else clearIn(pictures(measured, screen, likely), zone).let { it.copy(w = minOf(it.w, widest(zone))) }.inside(screen)

    private fun widest(zone: PanelZone): Int = bubblePixels * (if (zone == PanelZone.LINE) LINE_DP else CARD_DP) / BUBBLE_DP

    private fun shown(place: IntRect, zone: PanelZone): IntRect = place.copy(h = minOf(place.h, heights[zone] ?: place.h))

    private fun settled(chosen: IntRect, zone: PanelZone, measured: Geometry?, screen: ScreenSize, likely: Geometry?): IntRect? {
        val within = chosen.copy(x = chosen.x.coerceIn(lefts(chosen, screen)), y = chosen.y.coerceIn(tops(chosen, screen)))
        return nearestClear(within, zone, pictures(measured, screen, likely), screen)
    }

    private fun lefts(form: IntRect, screen: ScreenSize): IntRange =
        safeArea(screen).let { maxOf(0, it.x - form.w / 2)..minOf(screen.width - form.w, it.right - form.w / 2) }

    private fun tops(form: IntRect, screen: ScreenSize): IntRange =
        safeArea(screen).let { maxOf(0, it.y - form.h / 2)..minOf(screen.height - form.h, it.bottom - form.h / 2) }

    private fun pictures(measured: Geometry?, screen: ScreenSize, likely: Geometry?): List<Geometry> =
        measured?.takeIf { it.isOf(screen) }?.let(::listOf) ?: possiblePictures(likely, screen)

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

    private fun bubbleHome(geometry: Geometry?, screen: ScreenSize): IntRect {
        val place = DraftLayout.zonePixels(PanelZone.BUBBLE, geometry ?: wholeScreen(screen), bubblePixels)
        return (if (screen.isPortrait) place.copy(y = screen.height - (screen.shortSide - place.y)) else place).inside(screen)
    }

    private fun nearestClear(chosen: IntRect, zone: PanelZone, pictures: List<Geometry>, screen: ScreenSize): IntRect? {
        if (screen.isPortrait) return chosen
        val read = pictures.flatMap { DraftLayout.readPixels(zone.staysOffWhenMoved, it) }
        fun isClear(at: IntRect) = read.none { it.touches(at) }
        if (isClear(chosen)) return chosen
        val lefts = (read.flatMap { listOf(it.x - chosen.w - 1, it.right + 1) } + chosen.x).filter { it in lefts(chosen, screen) }.distinct()
        val tops = (read.flatMap { listOf(it.y - chosen.h - 1, it.bottom + 1) } + chosen.y).filter { it in tops(chosen, screen) }.distinct()
        return lefts.flatMap { x -> tops.map { y -> chosen.copy(x = x, y = y) } }.sortedBy { it.distanceTo(chosen) }.firstOrNull(::isClear)
    }

    private fun IntRect.hasItsMiddleIn(area: IntRect) = x + w / 2 in area.x..area.right && y + h / 2 in area.y..area.bottom

    private fun IntRect.touches(other: IntRect) = x <= other.right && right >= other.x && y <= other.bottom && bottom >= other.y

    private fun IntRect.distanceTo(other: IntRect): Long {
        val across = (x - other.x).toLong()
        val down = (y - other.y).toLong()
        return across * across + down * down
    }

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
        private const val SAFE_SHARE = 0.8
        private const val BUBBLE_DP = 48
        private const val LINE_DP = 224
        private const val CARD_DP = 200

        fun safeArea(screen: ScreenSize): IntRect {
            val width = (screen.width * sqrt(SAFE_SHARE)).toInt()
            val height = (screen.height * sqrt(SAFE_SHARE)).toInt()
            return IntRect((screen.width - width) / 2, (screen.height - height) / 2, width, height)
        }

        fun wholeScreen(screen: ScreenSize): Geometry = GeometrySearch.fullHeight(screen.longSide, screen.shortSide, 1.0)
    }
}
