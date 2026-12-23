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
    private val watching = DraftView(PanelState.WATCHING, PanelZone.BUBBLE, StatusDot.WATCHING, canDrag = true)
    private val corner = IntRect(0, 1080 - bubble, bubble, bubble)

    private fun view(state: PanelState, zone: PanelZone?) = DraftView(state, zone, StatusDot.WATCHING)

    private fun picture(screen: ScreenSize, bar: Int = 0): Geometry {
        val width = screen.longSide - bar
        val base = (width * 540.0 / screen.shortSide).roundToInt()
        return Geometry(screen.longSide, screen.shortSide, 1.0, IntRect(bar, 0, width, screen.shortSide), FrameMode.WIDE, base)
    }

    private fun IntRect.isInside(screen: ScreenSize) = x >= 0 && y >= 0 && right <= screen.width && bottom <= screen.height

    @Test fun everyFormStandsInItsZoneOfThePicture() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide, bar = 90)
        assertEquals(corner.copy(x = 90), placer.place(geometry, wide))
        for (zone in PanelZone.entries) {
            placer.show(view(PanelState.MY_TURN, zone))
            assertEquals(DraftLayout.zonePixels(zone, geometry, bubble), placer.place(geometry, wide), "$zone")
        }
        placer.show(view(PanelState.READY, null))
        assertNull(placer.place(geometry, wide))
    }

    @Test fun withoutAPictureTheBubbleIsInTheCornerAndACardUsesTheWholeScreen() {
        val placer = PanelPlacer(bubble)
        placer.show(DraftView.LOADING)
        assertEquals(corner, placer.place(null, wide))
        assertEquals(IntRect(0, 2400 - bubble, bubble, bubble), placer.place(null, turned))
        for (zone in PanelZone.entries - PanelZone.BUBBLE) {
            placer.show(view(PanelState.WATCHING, zone))
            assertEquals(DraftLayout.zonePixels(zone, picture(wide), bubble), placer.place(null, wide), "$zone")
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
            assertTrue(card.x >= before.x && card.right <= before.right && card.y == before.y && card.h == before.h, "$zone, ${likely.content}: $card")
            assertEquals(emptyList(), covered(card, between(0, 0), zone), "$zone, ${likely.content}")
        }
    }

    @Test fun theBubbleKeepsOffWhatIsReadInALikelyPicture() {
        val likely = between(90, 0)
        val label = DraftLayout.forWidth(likely.baseW).readBoxes.first { it.group == ReadGroup.TURN_LABEL }.rect
        val wholeLabel = DraftLayout.forWidth(1200).readBoxes.first { it.group == ReadGroup.TURN_LABEL }.rect
        val besideTheLabelOfTheWholeScreen = wholeLabel.x1 * 2 + 4
        assertTrue(besideTheLabelOfTheWholeScreen < 90 + label.x1 * 2)
        for ((known, expected) in listOf(null to IntRect(besideTheLabelOfTheWholeScreen, 0, bubble, bubble), likely to corner)) {
            val placer = PanelPlacer(bubble)
            placer.show(watching)
            placer.drag(besideTheLabelOfTheWholeScreen, -corner.y, null, wide, known)
            assertEquals(expected, placer.letGo(null, wide, known))
            assertEquals(corner, placer.place(null, wide, likely))
        }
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
        assertEquals(corner, placer.place(picture(ScreenSize(1600, 720), bar = 60), wide))
    }

    @Test fun theBubbleStaysWhereItIsLetGoOfWhileNothingOfADraftIsRead() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide)
        placer.show(watching)
        val free = placer.drag(600, -260, geometry, wide)!!
        assertEquals(corner.copy(x = 600, y = corner.y - 260), free)
        assertEquals(free.copy(x = 700), placer.drag(100, 0, geometry, wide))
        placer.drag(-100, 0, geometry, wide)
        assertEquals(free, placer.letGo(geometry, wide))
        assertEquals(free, placer.place(geometry, wide))
        placer.show(view(PanelState.WATCHING, PanelZone.PRE_DRAFT_CARD))
        assertEquals(DraftLayout.zonePixels(PanelZone.PRE_DRAFT_CARD, geometry, bubble), placer.place(geometry, wide))
        placer.show(watching)
        assertEquals(free, placer.place(geometry, wide))
        placer.show(view(PanelState.VS, PanelZone.BUBBLE))
        assertEquals(corner, placer.place(geometry, wide))
        placer.show(watching)
        assertEquals(corner, placer.place(geometry, wide))
    }

    @Test fun letGoOnAnythingThatIsReadTheBubbleGoesBack() {
        for (geometry in listOf(picture(wide), null)) {
            val boxes = DraftLayout.forWidth(1200).readBoxes
            for (box in boxes) {
                val placer = PanelPlacer(bubble)
                placer.show(watching)
                val over = placer.drag(box.rect.x0 * 2, box.rect.y0 * 2 - corner.y, geometry, wide)!!
                assertNotEquals(corner, over)
                assertEquals(over, placer.place(geometry, wide), "held over ${box.name}")
                assertEquals(corner, placer.letGo(geometry, wide), "let go on ${box.name}")
            }
        }
    }

    @Test fun aStageThatIsReadEndsTheDrag() {
        val placer = PanelPlacer(bubble)
        val geometry = picture(wide)
        placer.show(watching)
        placer.drag(600, -260, geometry, wide)
        placer.show(view(PanelState.OPP_TURN, PanelZone.LINE))
        assertNull(placer.drag(10, 10, geometry, wide))
        assertEquals(DraftLayout.zonePixels(PanelZone.LINE, geometry, bubble), placer.letGo(geometry, wide))
    }

    @Test fun aBubbleMovedOnATurnedScreenIsCheckedWhenTheScreenTurnsBack() {
        val placer = PanelPlacer(bubble)
        placer.show(watching)
        val free = placer.drag(400, -2000, null, turned)!!
        assertEquals(free, placer.letGo(null, turned))
        val back = placer.place(null, wide)!!
        assertTrue(back.isInside(wide))
        assertTrue(back == corner || !DraftLayout.coversReadBox(back, PanelPlacer.wholeScreen(wide)))
    }
}
