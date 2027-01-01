package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.ints
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test

class LabyrinthSyntheticTest {
    private val doc = LabyrinthCalib.synthetic
    private val digits = LabyrinthAssets.shared.digits
    private val anchors = mapOf("L" to Anchor.LEFT, "C" to Anchor.CENTER, "R" to Anchor.RIGHT)

    private fun paint(recipe: Map<String, Any?>): Img {
        val w = recipe["w"].int()
        val h = recipe["h"].int()
        val data = ByteArray(w * h * 3)
        fun fill(x0: Int, y0: Int, x1: Int, y1: Int, colour: List<Int>) {
            for (y in y0 until y1) for (x in x0 until x1) for (c in 0 until 3) data[(y * w + x) * 3 + c] = colour[c].toByte()
        }
        fill(0, 0, w, h, recipe["bg"].ints().toList())
        for (rect in recipe["rects"].arr()) {
            val r = rect.ints()
            fill(r[0], r[1], r[2], r[3], r.drop(4))
        }
        return Img(w, h, 3, data)
    }

    private fun picture(case: Map<String, Any?>): Img {
        val img = paint(case["picture"].obj())
        assertEquals("${case["name"]}: painted otherwise", case["md5"], img.md5())
        return img
    }

    private fun bothSearches(work: () -> Unit) {
        val saved = Ncc.exact
        try {
            for (exact in listOf(true, false)) {
                Ncc.exact = exact
                work()
            }
        } finally {
            Ncc.exact = saved
        }
    }

    @Test
    fun whiteMaskMatchOfTheTopBar() {
        val bars = doc["topbar"].obj()
        val vision = RealLabyrinthVision(LabyrinthAssets(mapOf("topbar" to paint(bars["template"].obj())), digits))
        bothSearches {
            for (case in bars["cases"].arr().map { it.obj() }) {
                val img = picture(case)
                assertEquals("${case["name"]}", case["ok"], vision.topbarOk(img))
                assertEquals("${case["name"]}", case["auto_icon"].int(), vision.autoIcon(img).sum())
            }
        }
    }

    @Test
    fun campBubblesClearAWholeTemplateAroundEachHit() {
        val bubbles = doc["bubbles"].obj()
        val vision = RealLabyrinthVision(LabyrinthAssets(mapOf("camp_bubble" to paint(bubbles["template"].obj())), digits))
        bothSearches {
            for (case in bubbles["cases"].arr().map { it.obj() }) {
                assertEquals("${case["name"]}", case["points"].arr().map { it.ints().toList() },
                    vision.campBubbles(picture(case)).map { it.toList() })
            }
        }
    }

    @Test
    fun findAllKeepsHalfATemplateByDefault() {
        val bubbles = doc["bubbles"].obj()
        val template = paint(bubbles["template"].obj())
        val img = picture(bubbles["cases"].arr().map { it.obj() }.first { it["name"] == "under_a_width_apart" })
        val all = Rect(0, 0, img.width, img.height)
        assertEquals(2, Ncc.findAll(img, template, all, 0.75).size)
        assertEquals(1, Ncc.findAll(img, template, all, 0.75, reach = Ncc.Reach.WHOLE_TEMPLATE).size)
    }

    @Test
    fun topicArrows() {
        val vision = RealLabyrinthVision(LabyrinthAssets(emptyMap(), digits))
        for (case in doc["arrows"].arr().map { it.obj() }) {
            val img = picture(case)
            val layout = LabyrinthLayout.forWidth(img.width)
            assertEquals("${case["name"]}", case["up_arrows"].ints().toList(),
                LabyrinthLayout.CAMP_TOPICS.map { vision.upArrows(img, layout.point(it)) })
            assertEquals("${case["name"]}", case["camp_topic"]?.ints()?.toList(), vision.campTopic(img)?.toList())
        }
    }

    @Test
    fun moraleGlyphsAndValues() {
        val reader = MoraleReader(digits)
        for (case in doc["morale"].arr().map { it.obj() }) {
            val name = "${case["name"]}"
            val img = picture(case)
            val glyphs = reader.glyphs(img, LabyrinthLayout.forWidth(img.width).region(LabyrinthLayout.MORALE_REGION))
            val want = case["glyphs"].arr().map { it.obj() }
            assertEquals(name, want.map { it["x"].int() to (it["kind"] == "-") }, glyphs.map { it.x to it.isMinus })
            for ((glyph, expected) in glyphs.zip(want)) {
                val cells = expected["cells"]?.arr()?.map { it.num().toFloat() }?.toFloatArray() ?: continue
                assertArrayEquals(name, cells, glyph.digit!!.data, 2e-6f)
            }
            assertEquals(name, case["value"]?.int(), reader.read(img))
        }
    }

    @Test
    fun layoutHasTheNumbersOfThePcTool() {
        val constants = doc["constants"].obj()
        val regions = constants["regions"].obj().mapValues { (_, v) ->
            val a = v.arr()
            LabyrinthZone(Rect(a[0].int(), a[1].int(), a[2].int(), a[3].int()), anchors.getValue(a[4] as String))
        }
        assertEquals(regions - setOf("NPC_NAME_REGION", "EXPLORE_RATE_REGION"), LabyrinthLayout.ZONES)
        val points = constants["points"].obj().mapValues { (_, v) ->
            val a = v.arr()
            Triple(a[0].int(), a[1].int(), anchors.getValue(a[2] as String))
        }
        val taps = LabyrinthLayout.TAPS + mapOf("TOPBAR_AT" to LabyrinthLayout.TOPBAR_AT, "MAP_N_BUTTON" to LabyrinthLayout.MAP_N_BUTTON)
        assertEquals(points, taps.mapValues { Triple(it.value.x, it.value.y, it.value.anchor) })
        assertEquals(constants["compass"].obj().mapValues { it.value.ints().toList() },
            LabyrinthLayout.COMPASS.map { (d, p) -> d.name to p.toList() }.toMap())
        assertEquals(constants["camp_topics"].arr().map { it.arr() }.map { a -> Triple(a[0].int(), a[1].int(), anchors.getValue(a[2] as String)) },
            LabyrinthLayout.CAMP_TOPICS.map { Triple(it.x, it.y, it.anchor) })
        assertEquals(constants["topic_arrow_x"].ints().toList(), LabyrinthLayout.TOPIC_ARROW_X)
        assertEquals(constants["connection_tap"].ints().toList(), LabyrinthLayout.CONNECTION_TAP.let { listOf(it.x, it.y) })
    }

    @Test
    fun layoutHasTheSpreadsAndLimitsOfThePcTool() {
        val constants = doc["constants"].obj()
        val l = LabyrinthLayout
        val spreads = mapOf(
            "COMPASS_SPREAD" to l.COMPASS_SPREAD, "BATTLE_AUTO_SPREAD" to l.BATTLE_AUTO_SPREAD, "LEAVE_SPREAD" to l.LEAVE.spread,
            "RETRY_SPREAD" to l.RETRY.spread, "RETRY_POP_CONFIRM_SPREAD" to l.RETRY_POP_CONFIRM.spread,
            "RETRY_POP_CANCEL_SPREAD" to l.RETRY_POP_CANCEL.spread, "STORY_SPREAD" to l.STORY_SPREAD, "TAP_OFFSET" to l.TAP_OFFSET,
        )
        assertEquals(constants["spreads"].obj().mapValues { it.value.ints().toList() }, spreads.mapValues { it.value.toList() })
        val scalars: Map<String, Number> = mapOf(
            "COMPASS_HALF" to l.COMPASS_HALF, "COMPASS_PAD" to l.COMPASS_PAD, "COMPASS_THRESHOLD" to l.COMPASS_THRESHOLD,
            "MORALE_DIGIT_X0" to l.MORALE_DIGIT_X0, "NPC_BUBBLE_MATCH" to l.NPC_BUBBLE_MATCH, "NPC_TAP_DX" to l.NPC_TAP_DX,
            "NPC_TAP_DY" to l.NPC_TAP_DY, "LABEL_TAP_DY" to l.LABEL_TAP_DY, "MAP_LABEL_MATCH" to l.MAP_LABEL_MATCH,
            "AREA2_PIN_DX" to l.AREA2_PIN_DX, "AREA2_PIN_DY" to l.AREA2_PIN_DY, "START_PIN_DX" to l.START_PIN_DX,
            "START_PIN_DY" to l.START_PIN_DY, "START_PIN_MATCH" to l.START_PIN_MATCH, "PIN_SEARCH" to l.PIN_SEARCH,
            "PIN_BRIGHT" to l.PIN_BRIGHT, "PIN_COVER" to l.PIN_COVER, "TOPBAR_MATCH" to l.TOPBAR_MATCH,
            "TOPBAR_WHITE" to l.TOPBAR_WHITE, "BATTLE_AUTO_THRESHOLD" to l.BATTLE_AUTO_THRESHOLD,
            "BATTLE_AUTO_WHITE" to l.BATTLE_AUTO_WHITE,
            "CAMP_BUBBLE_DY" to l.CAMP_BUBBLE_DY, "TOPIC_ARROW_DY" to l.TOPIC_ARROW_DY, "TOPIC_ARROW_MIN" to l.TOPIC_ARROW_MIN,
            "SCREEN_THRESHOLD" to l.SCREEN_THRESHOLD, "COVERED_BRIGHT" to l.COVERED_BRIGHT, "TEAM_POWER_DIFF" to l.TEAM_POWER_DIFF,
        )
        assertEquals(constants["scalars"].obj().mapValues { it.value.num() }, scalars.mapValues { it.value.toDouble() })
    }

    @Test
    fun offsetsAreTheOnesOfThePcToolAtEveryWidth() {
        val offsets = doc["constants"].obj()["layout"].obj()
        assertEquals(441, offsets.size)
        for ((width, want) in offsets) {
            val l = LabyrinthLayout.forWidth(width.toInt())
            assertEquals(width, want.ints().toList(), listOf(l.dxL, l.dxC, l.dxR))
        }
    }
}
