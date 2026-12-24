package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import kotlin.math.roundToInt
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class DraftLayoutTest {
    private val screenHeights = listOf(360, 393, 411)

    private fun bubbleSize(screenHeight: Int): Double = 48.0 * DraftLayout.HEIGHT / screenHeight

    private fun geometry(baseWidth: Int, height: Int, sideBar: Int = 0, scale: Double = 1.0): Geometry {
        val content = IntRect((sideBar * scale).roundToInt(), 0, (baseWidth * height * scale / DraftLayout.HEIGHT).roundToInt(), (height * scale).roundToInt())
        return Geometry(content.x + content.w, content.h, scale, content, FrameMode.WIDE, baseWidth)
    }

    @Test fun thePanelCoversNothingThatIsRead() {
        for (width in 960..1320) {
            val layout = DraftLayout.forWidth(width)
            for (zone in PanelZone.entries) for (screenHeight in screenHeights) {
                val box = layout.zone(zone, bubbleSize(screenHeight))
                val covered = layout.readBoxes(zone).filter { box.touches(it.rect) }
                assertEquals(emptyList(), covered, "$zone at $width on $screenHeight dp")
            }
        }
    }

    @Test fun everyPlaceIsInThePictureAndEveryReaderHasOne() {
        for (width in listOf(960, 1040, 1120, 1169, 1184, 1200, 1260, 1320)) {
            val layout = DraftLayout.forWidth(width)
            assertEquals(ReadGroup.entries.toSet(), layout.readBoxes.map { it.group }.toSet())
            for (box in layout.readBoxes) {
                val rect = box.rect
                assertTrue(rect.x0 >= 0 && rect.y0 >= 0 && rect.x1 <= width && rect.y1 <= DraftLayout.HEIGHT && rect.width > 0 && rect.height > 0, "$box at $width")
            }
            for (zone in PanelZone.entries) {
                val box = layout.zone(zone, bubbleSize(360))
                assertTrue(box.x0 >= 0 && box.y0 >= 0 && box.x1 <= width && box.y1 <= DraftLayout.HEIGHT, "$zone at $width")
            }
        }
    }

    @Test fun zonesHaveTheSizesOfTheSpec() {
        fun size(width: Int, zone: PanelZone) = DraftLayout.forWidth(width).zone(zone, bubbleSize(360)).let { it.x1 - it.x0 to it.y1 - it.y0 }
        assertEquals(278.0 to 81.0, size(960, PanelZone.LINE))
        assertEquals(398.0 to 81.0, size(1200, PanelZone.LINE))
        assertEquals(222.0 to 265.0, size(960, PanelZone.DRAFT_CARD))
        assertEquals(446.0 to 265.0, size(1200, PanelZone.DRAFT_CARD))
        assertEquals(242.0 to 265.0, size(960, PanelZone.PRE_DRAFT_CARD))
        assertEquals(354.0 to 265.0, size(1200, PanelZone.PRE_DRAFT_CARD))
        assertEquals(72.0 to 72.0, size(960, PanelZone.BUBBLE))
        for (zone in listOf(PanelZone.DRAFT_CARD, PanelZone.PRE_DRAFT_CARD)) for (width in listOf(1200, 1260)) {
            assertEquals(size(1184, zone), size(width, zone), "$zone at $width: the game draws no wider than 1184")
        }
    }

    @Test fun whatIsAtAnEdgeStartsAtTheSideBarOfTheGame() {
        fun places(width: Int) = DraftLayout.forWidth(width).let { layout ->
            Anchor.entries.map { layout.x(500.0, it) } + listOf(PanelZone.DRAFT_CARD, PanelZone.PRE_DRAFT_CARD).map { layout.zone(it, 72.0).x0 }
        }
        val withoutBars = places(1184)
        for ((width, bar) in listOf(1184 to 0.0, 1200 to 8.0, 1201 to 8.5, 1260 to 38.0)) {
            for ((place, plain) in places(width).zip(withoutBars)) assertEquals(plain + bar, place, 1e-9, "at $width")
        }
    }

    @Test fun theDraftCardWouldHideTheVsScreen() {
        for ((width, strips) in listOf(960 to 1, 1200 to 2)) {
            val layout = DraftLayout.forWidth(width)
            val card = layout.zone(PanelZone.DRAFT_CARD, bubbleSize(360))
            val hidden = layout.readBoxes.filter { card.touches(it.rect) }
            assertEquals(setOf(ReadGroup.VS_SCREEN), hidden.map { it.group }.toSet())
            assertEquals(mapOf("dark strip" to strips, "vs_logo" to 1), hidden.groupingBy { it.name }.eachCount(), "at $width")
        }
    }

    @Test fun zonesAreRoundedInward() {
        for (screenHeight in screenHeights) for (pixels in listOf(720, 1080, 1440)) for (width in listOf(960, 1040, 1169, 1200)) {
            for (sideBar in listOf(0, 83)) for (scale in listOf(1.0, 0.5)) {
                val geometry = geometry(width, pixels, sideBar, scale)
                val bubble = (48.0 * pixels / screenHeight).roundToInt()
                val unit = pixels.toDouble() / DraftLayout.HEIGHT
                val layout = DraftLayout.forWidth(width)
                for (zone in PanelZone.entries) {
                    val where = "$zone, $width x $pixels, bar $sideBar, scale $scale"
                    val placed = DraftLayout.zonePixels(zone, geometry, bubble)
                    val box = layout.zone(zone, bubble / unit)
                    val slack = 1e-6 + if (scale == 1.0) 0.0 else 1.0
                    assertTrue(placed.x >= sideBar + box.x0 * unit - slack && placed.right <= sideBar + box.x1 * unit + 1 + slack, where)
                    assertTrue(placed.y >= box.y0 * unit - 1 - slack && placed.bottom <= box.y1 * unit + slack, where)
                    if (zone != PanelZone.BUBBLE) {
                        assertTrue(placed.w > (box.x1 - box.x0) * unit - 2 - 2 * slack && placed.h > (box.y1 - box.y0) * unit - 2 - 2 * slack, where)
                    } else {
                        assertEquals(bubble to bubble, placed.w to placed.h, where)
                    }
                    val drawn = BaseBox((placed.x - sideBar) / unit, placed.y / unit, (placed.right - sideBar) / unit, placed.bottom / unit)
                    assertEquals(emptyList(), layout.readBoxes(zone).filter { drawn.touches(it.rect) }, where)
                }
            }
        }
    }

    @Test fun whatIsReadInPixelsHoldsEveryReadBox() {
        val geometry = geometry(1200, 1080, sideBar = 83)
        for (zone in PanelZone.entries) {
            assertTrue(zone.keepsClearOf.containsAll(zone.staysOffWhenMoved), "$zone")
            val boxes = DraftLayout.forWidth(1200).readBoxes.filter { it.group in zone.staysOffWhenMoved }
            val pixels = DraftLayout.readPixels(zone.staysOffWhenMoved, geometry)
            assertEquals(boxes.map { IntRect(83 + it.rect.x0 * 2, it.rect.y0 * 2, (it.rect.x1 - it.rect.x0) * 2, (it.rect.y1 - it.rect.y0) * 2) }, pixels, "$zone")
        }
    }
}
