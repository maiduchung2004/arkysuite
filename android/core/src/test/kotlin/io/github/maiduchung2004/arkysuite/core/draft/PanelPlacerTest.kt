package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import kotlin.math.roundToInt
import kotlin.test.assertEquals
import kotlin.test.assertNotEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class PanelPlacerTest {
    private val wide = ScreenSize(2400, 1080)
    private val turned = ScreenSize(1080, 2400)
    private val bubble = 144
    private val watching = DraftView(PanelState.WATCHING, PanelZone.BUBBLE, StatusDot.WATCHING)
    private val home = IntRect(80, 892, bubble, bubble)
    private val safe = PanelPlacer.safeArea(wide)

    private fun view(state: PanelState, zone: PanelZone?) = DraftView(state, zone, StatusDot.WATCHING)

    private fun picture(screen: ScreenSize, bar: Int = 0): Geometry {
        val width = screen.longSide - bar
        val base = (width * 540.0 / screen.shortSide).roundToInt()
        return Geometry(screen.longSide, screen.shortSide, 1.0, IntRect(bar, 0, width, screen.shortSide), FrameMode.WIDE, base)
    }

    private fun startOf(place: IntRect, zone: PanelZone) = place.copy(w = minOf(place.w, if (zone == PanelZone.LINE) 672 else 600))

    private fun IntRect.isInside(screen: ScreenSize) = x >= 0 && y >= 0 && right <= screen.width && bottom <= screen.height

    @Test fun everyFormStandsInItsZoneOfThePicture() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide, bar = 90)
        assertEquals(home.copy(x = 170), placer.place(geometry, wide))
        for (zone in PanelZone.entries) {
            placer.show(view(PanelState.MY_TURN, zone))
            assertEquals(startOf(DraftLayout.zonePixels(zone, geometry, bubble), zone), placer.place(geometry, wide), "$zone")
        }
        placer.show(view(PanelState.READY, null))
        assertNull(placer.place(geometry, wide))
    }

    @Test fun withoutAPictureEveryFormUsesTheWholeScreen() {
        val placer = PanelPlacer(bubble)
        placer.show(DraftView.LOADING)
        assertEquals(home, placer.place(null, wide))
        assertEquals(home.copy(y = 2400 - 188), placer.place(null, turned))
        for (zone in PanelZone.entries - PanelZone.BUBBLE) {
            placer.show(view(PanelState.WATCHING, zone))
            assertEquals(startOf(DraftLayout.zonePixels(zone, picture(wide), bubble), zone), placer.place(null, wide), "$zone")
        }
    }

    private fun covered(card: IntRect, geometry: Geometry, zone: PanelZone): List<String> {
        val unit = geometry.content.h / 540.0
        val box = BaseBox((card.x - geometry.content.x) / unit, card.y / unit, (card.right - geometry.content.x) / unit, card.bottom / unit)
        return DraftLayout.forWidth(geometry.baseW).readBoxes(zone).filter { box.touches(it.rect) }.map { it.name }.distinct()
    }

    private fun between(left: Int, right: Int): Geometry = GeometrySearch.fullHeight(2400, 1080, 1.0, left, 2400 - left - right)

    private fun placed(zone: PanelZone, likely: Geometry?): IntRect {
        val placer = PanelPlacer(bubble)
        placer.show(view(PanelState.WATCHING, zone))
        return placer.place(null, wide, likely)!!
    }

    @Test fun aCardOpenedInTheLobbyLeavesTheVsScreenOfALikelyPictureFree() {
        assertTrue("dark strip" in covered(placed(PanelZone.PRE_DRAFT_CARD, null), between(90, 0), PanelZone.PRE_DRAFT_CARD))
        for ((left, right) in listOf(0 to 0, 6 to 0, 60 to 0, 90 to 0, 120 to 0, 0 to 60, 0 to 120, 90 to 90, 240 to 240)) {
            for (zone in PanelZone.entries - PanelZone.BUBBLE) {
                val likely = between(left, right)
                val card = placed(zone, likely)
                val where = "$zone, bars $left and $right: $card"
                assertEquals(emptyList(), covered(card, likely, zone), where)
                assertEquals(emptyList(), covered(card, between(0, 0), zone), where)
                val smallest = DraftLayout.zonePixels(zone, between(240, 240), bubble)
                assertTrue(card.w >= smallest.w - 2 && card.h == smallest.h, where)
            }
        }
    }

    @Test fun aSmallerCaptureOfALargeScreenGivesTheSameCard() {
        val large = ScreenSize(3200, 1440)
        val whole = GeometrySearch.fullHeight(2400, 1080, 0.75)
        val likely = GeometrySearch.fullHeight(2400, 1080, 0.75, left = 90, wide = 2310)
        for (zone in PanelZone.entries - PanelZone.BUBBLE) {
            val placer = PanelPlacer(bubble)
            placer.show(view(PanelState.WATCHING, zone))
            val card = placer.place(null, large, likely)!!
            val inCapture = IntRect(card.x * 3 / 4, card.y * 3 / 4, card.w * 3 / 4, card.h * 3 / 4)
            assertTrue(card.x > placer.place(null, large)!!.x, "$zone: $card")
            for (picture in listOf(whole, likely)) assertEquals(emptyList(), covered(inCapture, picture, zone), "$zone: $card")
        }
    }

    @Test fun aPictureMeasuredTooNarrowNeverMovesACardOntoMoreThanBefore() {
        val measuredOnADarkScreen = listOf(between(300, 100), between(100, 300), between(480, 0), between(0, 480), between(600, 600))
        for (likely in measuredOnADarkScreen) for (zone in PanelZone.entries - PanelZone.BUBBLE) {
            val before = placed(zone, null)
            val card = placed(zone, likely)
            assertTrue(card.x >= before.x && card.right <= DraftLayout.zonePixels(zone, picture(wide), bubble).right && card.y == before.y && card.h == before.h, "$zone, ${likely.content}: $card")
            assertEquals(emptyList(), covered(card, between(0, 0), zone), "$zone, ${likely.content}")
        }
    }

    private fun touchesWhatIsRead(panel: IntRect, zone: PanelZone, vararg pictures: Geometry): List<String> =
        pictures.flatMap { picture -> DraftLayout.readPixels(zone.staysOffWhenMoved, picture).filter { it.x <= panel.right && it.right >= panel.x && it.y <= panel.bottom && it.bottom >= panel.y } }
            .map { "$it" }

    @Test fun theLineKeepsOffWhatIsReadInALikelyPicture() {
        val likely = between(0, 90)
        val placer = PanelPlacer(bubble)
        placer.show(view(PanelState.MY_TURN, PanelZone.LINE))
        val home = placer.place(null, wide)!!
        val onlyInTheLikelyPicture = (safe.x..safe.right - home.w).map { home.copy(x = it, y = 500) }
            .first { touchesWhatIsRead(it, PanelZone.LINE, between(0, 0)).isEmpty() && touchesWhatIsRead(it, PanelZone.LINE, likely).isNotEmpty() }
        placer.drag(onlyInTheLikelyPicture.x - home.x, onlyInTheLikelyPicture.y - home.y, null, wide)
        assertEquals(onlyInTheLikelyPicture, placer.letGo(null, wide))
        val moved = placer.place(null, wide, likely)!!
        assertNotEquals(onlyInTheLikelyPicture, moved)
        assertEquals(emptyList(), touchesWhatIsRead(moved, PanelZone.LINE, between(0, 0), likely))
    }

    @Test fun nothingLeavesTheScreenAndEveryFormKeepsASize() {
        val sizes = listOf(1280 to 720, 1920 to 1080, 2400 to 1080, 3200 to 1440, 2560 to 1600, 2048 to 1536, 2640 to 1080)
        for ((w, h) in sizes) for (screen in listOf(ScreenSize(w, h), ScreenSize(h, w))) for (zone in PanelZone.entries) {
            for (geometry in listOf(null, picture(ScreenSize(w, h)).takeIf { w * 9 >= h * 16 })) {
                val bubble = minOf(h, w * 9 / 16) * 48 / 411
                val placer = PanelPlacer(bubble)
                placer.show(view(PanelState.MY_TURN, zone))
                val placed = placer.place(geometry, screen)!!
                assertTrue(placed.isInside(screen) && placed.w >= bubble && placed.h >= bubble, "$zone on $screen: $placed")
            }
        }
    }

    @Test fun aPictureOfAnotherScreenIsNotUsed() {
        val placer = PanelPlacer(bubble)
        assertEquals(home, placer.place(picture(ScreenSize(1600, 720), bar = 60), wide))
    }

    @Test fun everyFormStaysWhereItIsLetGoOf() {
        val geometry = picture(wide)
        val free = mapOf(PanelZone.BUBBLE to (600 to -260), PanelZone.LINE to (300 to -300), PanelZone.DRAFT_CARD to (120 to 60), PanelZone.PRE_DRAFT_CARD to (300 to 60))
        assertEquals(PanelZone.entries.toSet(), free.keys)
        val placer = PanelPlacer(bubble)
        val chosen = free.mapValues { (zone, by) ->
            placer.show(view(PanelState.MY_TURN, zone))
            val home = placer.place(geometry, wide)!!
            val dropped = placer.drag(by.first, by.second, geometry, wide)!!
            assertEquals(home.copy(x = home.x + by.first, y = home.y + by.second), dropped, "$zone")
            assertEquals(dropped, placer.letGo(geometry, wide), "$zone")
            dropped
        }
        for ((zone, place) in chosen) {
            placer.show(view(PanelState.OPP_TURN, zone))
            assertEquals(place, placer.place(geometry, wide), "$zone")
        }
    }

    @Test fun letGoOutsideTheSafeAreaEveryFormGoesHome() {
        for (zone in PanelZone.entries) for (geometry in listOf(picture(wide), null)) {
            val placer = PanelPlacer(bubble)
            placer.show(view(PanelState.WATCHING, zone))
            val home = placer.place(geometry, wide)!!
            val middle = home.w / 2 to home.h / 2
            for ((x, y) in listOf(safe.x - 1 to 500, safe.right + 1 to 500, 1000 to safe.y - 1, 1000 to safe.bottom + 1)) {
                val held = placer.drag(x - middle.first - home.x, y - middle.second - home.y, geometry, wide)!!
                assertTrue(held.isInside(wide), "$zone held at $x, $y: $held")
                assertEquals(home, placer.letGo(geometry, wide), "$zone let go at $x, $y")
                assertEquals(home, placer.place(geometry, wide), "$zone let go at $x, $y")
            }
        }
    }

    @Test fun aFormPushedPastTheEdgeComesBackWithTheFinger() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide)
        placer.show(view(PanelState.WATCHING, PanelZone.PRE_DRAFT_CARD))
        val home = placer.place(geometry, wide)!!
        assertEquals(2400 - home.w, placer.drag(3000, 0, geometry, wide)!!.x)
        assertEquals(home.x + 200, placer.drag(-2800, 0, geometry, wide)!!.x)
        assertEquals(home.x + 200, placer.letGo(geometry, wide)!!.x)
    }

    @Test fun aSmallStraightDragFromHomeStays() {
        val geometry = picture(wide)
        for ((zone, by) in listOf(PanelZone.BUBBLE to (0 to -300), PanelZone.PRE_DRAFT_CARD to (0 to 150), PanelZone.DRAFT_CARD to (0 to 60), PanelZone.LINE to (60 to 0))) {
            val placer = PanelPlacer(bubble)
            placer.show(view(PanelState.MY_TURN, zone))
            val home = placer.place(geometry, wide)!!
            placer.drag(by.first, by.second, geometry, wide)
            assertEquals(home.copy(x = home.x + by.first, y = home.y + by.second), placer.letGo(geometry, wide), "$zone")
        }
    }

    @Test fun noFormIsWiderThanItsTextNeeds() {
        val placer = PanelPlacer(bubble)
        val widths = (PanelZone.entries - PanelZone.BUBBLE).associateWith { zone ->
            placer.show(view(PanelState.MY_TURN, zone))
            placer.place(picture(wide), wide)!!.w
        }
        assertEquals(mapOf(PanelZone.LINE to 672, PanelZone.DRAFT_CARD to 600, PanelZone.PRE_DRAFT_CARD to 600), widths)
    }

    @Test fun aLineLetGoOnTheOpponentsCardsMovesJustBesideThem() {
        val geometry = picture(wide)
        val placer = PanelPlacer(bubble)
        placer.show(view(PanelState.MY_TURN, PanelZone.LINE))
        assertEquals(IntRect(0, 892, 672, 162), placer.place(geometry, wide))
        placer.drag(1300, -392, geometry, wide)
        assertEquals(IntRect(1089, 567, 672, 162), placer.letGo(geometry, wide))
        assertEquals(IntRect(1089, 567, 672, 162), placer.place(geometry, wide))
    }

    @Test fun aBubbleLetGoOnThePrebanClockLeavesItReadable() {
        val geometry = picture(wide)
        val placer = PanelPlacer(bubble)
        placer.show(watching)
        placer.drag(1650 - home.x, 820 - home.y, geometry, wide)
        val free = placer.letGo(geometry, wide)!!
        assertNotEquals(home, free)
        assertTrue(free.isIn(safe))
        assertEquals(emptyList(), touchesWhatIsRead(free, PanelZone.BUBBLE, geometry))
    }

    @Test fun afterALetGoOutsideTheHomeStillFollowsThePicture() {
        val screen = ScreenSize(2520, 1080)
        val measured = GeometrySearch.fullHeight(2520, 1080, 1.0, 0, 2430)
        val placer = PanelPlacer(bubble)
        placer.show(view(PanelState.WATCHING, PanelZone.PRE_DRAFT_CARD))
        val before = placer.place(null, screen)!!
        placer.drag(3000, 0, null, screen)
        assertEquals(before, placer.letGo(null, screen))
        val untouched = PanelPlacer(bubble).apply { show(view(PanelState.WATCHING, PanelZone.PRE_DRAFT_CARD)) }.place(measured, screen)!!
        assertNotEquals(before, untouched)
        assertEquals(untouched, placer.place(measured, screen))
    }

    @Test fun aShortCardIsPlacedByTheHeightThatIsSeen() {
        val geometry = picture(wide)
        val placer = PanelPlacer(bubble)
        placer.show(view(PanelState.MY_TURN, PanelZone.DRAFT_CARD))
        val home = placer.place(geometry, wide)!!
        placer.shownHeight(320)
        placer.drag(0, 600 - home.y, geometry, wide)
        assertEquals(home.copy(y = 600), placer.letGo(geometry, wide))
        placer.shownHeight(500)
        val grown = placer.place(geometry, wide)!!
        assertTrue(grown.y < 600 && grown.y + 500 <= wide.height, "$grown")
        assertEquals(emptyList(), touchesWhatIsRead(grown.copy(h = 500), PanelZone.DRAFT_CARD, geometry))
        placer.shownHeight(320)
        assertEquals(home.copy(y = 600), placer.place(geometry, wide))
    }

    @Test fun letGoOnAnythingThatIsReadTheFormMovesToTheNearestFreePlaceInTheSafeArea() {
        for (zone in PanelZone.entries) for (geometry in listOf(picture(wide), null)) for (box in readWhenMoved(zone)) {
            val placer = PanelPlacer(bubble)
            placer.show(view(PanelState.WATCHING, zone))
            val home = placer.place(geometry, wide)!!
            val over = placer.drag(box.rect.x0 * 2 - home.x, box.rect.y0 * 2 - home.y, geometry, wide)!!
            assertEquals(over, placer.place(geometry, wide), "$zone held over ${box.name}")
            val free = placer.letGo(geometry, wide)!!
            val where = "$zone let go on ${box.name}: $free"
            assertTrue(free.w == home.w && free.h == home.h, where)
            if (over.isIn(safe)) assertTrue(free.isIn(safe), where) else assertEquals(home, free, where)
            assertEquals(emptyList(), touchesWhatIsRead(free, zone, picture(wide)), where)
            assertEquals(free, placer.place(geometry, wide), where)
        }
    }

    @Test fun inTheSafeAreaOnlyWhatIsReadMovesAForm() {
        val picture = picture(wide)
        for (zone in PanelZone.entries) {
            val placer = PanelPlacer(bubble)
            placer.show(view(PanelState.MY_TURN, zone))
            for (x in safe.x..safe.right step 40) for (y in safe.y..safe.bottom step 40) {
                val from = placer.place(picture, wide)!!
                val held = placer.drag(x - from.x, y - from.y, picture, wide)!!
                val at = placer.letGo(picture, wide)
                if (held.x == x && held.y == y && held.isIn(safe) && touchesWhatIsRead(held, zone, picture).isEmpty()) assertEquals(held, at, "$zone")
            }
        }
    }

    private fun IntRect.isIn(area: IntRect) = x + w / 2 in area.x..area.right && y + h / 2 in area.y..area.bottom

    private fun readWhenMoved(zone: PanelZone) = DraftLayout.forWidth(1200).readBoxes.filter { it.group in zone.staysOffWhenMoved }

    @Test fun aHiddenPanelEndsTheDrag() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide)
        placer.show(watching)
        placer.drag(600, -260, geometry, wide)
        placer.show(view(PanelState.READY, null))
        assertNull(placer.drag(10, 10, geometry, wide))
        assertNull(placer.letGo(geometry, wide))
        placer.show(watching)
        assertEquals(home.copy(x = home.x + 600, y = home.y - 260), placer.place(geometry, wide))
    }

    @Test fun aBubbleMovedOnATurnedScreenIsCheckedWhenTheScreenTurnsBack() {
        val placer = PanelPlacer(bubble)
        placer.show(watching)
        val free = placer.drag(400, -1900, null, turned)!!
        assertEquals(free, placer.letGo(null, turned))
        val back = placer.place(null, wide)!!
        assertTrue(back.isInside(wide))
        assertEquals(emptyList(), touchesWhatIsRead(back, PanelZone.BUBBLE, picture(wide)))
    }
}
