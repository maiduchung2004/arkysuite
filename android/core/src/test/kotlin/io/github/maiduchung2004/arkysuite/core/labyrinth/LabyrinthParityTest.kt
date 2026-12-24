package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs

class LabyrinthParityTest {
    private class Report(val file: String) {
        val differences = ArrayList<String>()
        val noise = ArrayList<String>()
        var checks = 0

        fun check(name: String, got: Any?, want: Any?) {
            checks++
            if (got != want) differences.add("$file $name: kotlin=$got python=$want")
        }

        fun near(name: String, got: Double, want: Double) {
            checks++
            if (abs(got - want) > SCORE_TOLERANCE) differences.add("$file $name: kotlin=$got python=$want")
        }
    }

    @Test
    fun parityExact() = compare("exact", exact = true)

    @Test
    fun parityPyramid() = compare("pyramid", exact = false)

    @Test
    fun panelInItsZoneChangesNoAnswer() = compare("panel zone black", exact = false, panel = true)

    @Test
    fun battleAutoIsSeenOffOnBrightSceneryAndNeverWhenDimmed() {
        LabyrinthCalib.orSkip()
        val files = LabyrinthCalib.pictures(LabyrinthCalib.common).filter { LabyrinthCalib.state(it).startsWith("battle_auto_off") }
        assertEquals(30, files.size)
        val vision = RealLabyrinthVision(LabyrinthAssets.shared)
        for (file in files) {
            val clean = LabyrinthCalib.frame(file)
            val corner = LabyrinthLayout.forWidth(clean.width).region(LabyrinthLayout.BATTLE_AUTO_REGION)
            val lit = VisionFixtures.withBrightCorner(clean, corner)
            val (x, y) = checkNotNull(vision.battleAutoOffPoint(clean)) { file.name }
            val (litX, litY) = checkNotNull(vision.battleAutoOffPoint(lit)) { "${file.name} on bright scenery" }
            assertTrue(file.name, abs(litX - x) <= 1 && abs(litY - y) <= 1)
            for (share in listOf(0.6, 0.8)) for (img in listOf(clean, lit)) {
                assertNull("${file.name} dimmed to $share", vision.battleAutoOffPoint(VisionFixtures.dimmed(img, share)))
            }
        }
    }

    @Test
    fun geometryIsTheOneOfTheExport() {
        val sizes = LabyrinthCalib.expectedOrSkip()["sizes"].obj()
        assertEquals(15, sizes.size)
        for ((size, value) in sizes) {
            val geometry = LabyrinthCalib.geometry(size)
            val c = geometry.content
            assertEquals(size, value.obj()["content"].arr().map { it.int() }, listOf(c.x, c.y, c.w, c.h))
            assertEquals(size, value.obj()["base_w"].int(), geometry.baseW)
        }
    }

    private fun compare(title: String, exact: Boolean, panel: Boolean = false) {
        val rows = LabyrinthCalib.expectedOrSkip()["frames"].arr().map { it.obj() }.associateBy { it["file"] as String }
        val files = LabyrinthCalib.pictures(LabyrinthCalib.native, LabyrinthCalib.common)
        assertEquals("other pictures than in the export: run ${LabyrinthCalib.EXPORT} expected",
            rows.keys, files.map { LabyrinthCalib.relative(it) }.toSet())
        val saved = Ncc.exact
        Ncc.exact = exact
        val started = System.nanoTime()
        val reports = try {
            LabyrinthCalib.each(files) { compare(it, rows.getValue(LabyrinthCalib.relative(it)), exact, panel) }
        } finally {
            Ncc.exact = saved
        }
        val differences = reports.flatMap { it.differences }
        println("labyrinth parity ($title): ${reports.size} pictures, ${reports.sumOf { it.checks }} checks, " +
            "${differences.size} differences, ${(System.nanoTime() - started) / 1_000_000_000} s")
        val noise = reports.flatMap { it.noise }
        if (noise.isNotEmpty()) println("  ${noise.size} below-floor best matches differ from the full search, e.g. ${noise.first()}")
        assertTrue(differences.take(60).joinToString("\n"), differences.isEmpty())
    }

    private fun compare(file: File, want: Map<String, Any?>, exact: Boolean, panel: Boolean): Report {
        val report = Report(file.name)
        val clean = LabyrinthCalib.frame(file)
        if (clean.md5() != want["md5"]) {
            val source = if (VisionFixtures.decode(file).md5() == want["md5_full"]) "normalised otherwise" else "another picture"
            report.differences.add("${file.name}: MD5 of the frame differs ($source): run ${LabyrinthCalib.EXPORT} expected again")
            return report
        }
        val img = if (panel) paintPanelZone(clean) else clean
        val vision = RealLabyrinthVision(LabyrinthAssets.shared)
        answers(report, vision, img, want)
        if (!panel) {
            report.check("auto_icon", vision.autoIcon(img).sum(), want["auto_icon"].int())
            val small = vision.smallGray(img)
            report.check("small_gray", Img(240, 135, 1, ByteArray(small.size) { small[it].toByte() }).md5(), want["small_gray_md5"])
            marks(report, vision, img, want["marks"].obj(), exact)
        }
        return report
    }

    private fun answers(r: Report, v: RealLabyrinthVision, img: Img, want: Map<String, Any?>) {
        fun point(value: Any?) = value?.arr()?.map { it.int() }
        fun point(value: Pair<Int, Int>?) = value?.toList()
        val screen = v.screen(img)
        r.check("screen", screen?.id, want["screen"])
        r.check("gameVisible", v.gameVisible(img), screen in LabyrinthScreen.SURE_SCREENS)
        r.check("connection", v.isConnectionError(img), want["connection"])
        r.check("popup", v.popup(img)?.id, want["popup"])
        r.check("compass", v.compass(img).map { (d, p) -> d.name to p.toList() }.toMap(),
            want["compass"].obj().mapValues { point(it.value) })
        r.check("npc_bubble", point(v.npcBubble(img)), point(want["npc_bubble"]))
        r.check("portal_label", point(v.portalLabel(img)), point(want["portal_label"]))
        r.check("morale", v.morale(img), want["morale"]?.int())
        r.check("topbar_ok", v.topbarOk(img), want["topbar_ok"])
        r.check("battle_auto_off", point(v.battleAutoOffPoint(img)), point(want["battle_auto_off"]))
        val (score, white, x, y) = want["battle_auto"].arr().map { it.num() }
        val auto = v.battleAuto(img)
        r.near("score of the battle Auto strokes", auto.score, score)
        if (score >= CLEAR_SCORE) {
            r.near("white of the battle Auto strokes", auto.white, white)
            r.check("place of the battle Auto strokes", auto.center.toList(), listOf(x.toInt(), y.toInt()))
        }
        val pin = v.whitePinNearStart(img)
        r.check("pin_reached", point(pin), point(want["pin_reached"]))
        r.check("pin_covered", pin?.let { v.pinCovered(img, it) }, want["pin_covered"])
        r.check("start_pin", point(v.startPin(img)), point(want["start_pin"]))
        v.startPinArea(img)?.let { clearOfCut(r, v, img, "map_pin", it, LabyrinthLayout.START_PIN_MATCH) }
        r.check("waypoint_confirm", v.waypointConfirm(img), want["waypoint_confirm"])
        r.check("camp_bubbles", v.campBubbles(img).map { it.toList() }, want["camp_bubbles"].arr().map { point(it) })
        val layout = LabyrinthLayout.forWidth(img.width)
        r.check("up_arrows", LabyrinthLayout.CAMP_TOPICS.map { v.upArrows(img, layout.point(it)) }, point(want["up_arrows"]))
        r.check("camp_topic", point(v.campTopic(img)), point(want["camp_topic"]))
        r.check("skip", point(v.skipPoint(img)), point(want["skip"]))
        r.check("skip_tutorial", point(v.skipTutorialPoint(img)), point(want["skip_tutorial"]))
        r.check("tap_close", point(v.tapClosePoint(img)), point(want["tap_close"]))
        r.check("retry_free", v.retryFree(img), want["retry_free"])
        r.check("retry_pop_free", v.retryPopFree(img), want["retry_pop_free"])
        r.check("leave_ok", v.leaveOk(img), want["leave_ok"])
        for (s in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            r.check("names ${s.id}", v.namesConfirmed(img, s), want["names"].obj()[s.id].obj()["confirmed"])
        }
    }

    private fun clearOfCut(r: Report, v: RealLabyrinthVision, img: Img, name: String, area: Rect, floor: Double) {
        if (Ncc.exact) return
        fun search(floor: Double) = Ncc.best(img, v.assets[name], area, floor, greyFirst = name == "tap_close")
        val found = search(floor)
        if (found.score >= floor) r.check("$name with the cut $CLEAR_OF_CUT higher", search(floor + CLEAR_OF_CUT), found)
    }

    private fun marks(r: Report, v: RealLabyrinthVision, img: Img, want: Map<String, Any?>, exact: Boolean) {
        r.check("mark names", LabyrinthLayout.MARKS.keys, want.keys)
        for ((name, value) in want) {
            val (score, bright, x, y) = value.arr().map { it.num() }
            val got = v.mark(img, name)
            val floor = RealLabyrinthVision.floorOf(name)
            clearOfCut(r, v, img, name, LabyrinthLayout.forWidth(img.width).region(LabyrinthLayout.MARKS.getValue(name)), floor)
            if (name.startsWith("cmp_") && got.score >= floor) for (dx in 0..1) for (dy in 0..1) {
                clearOfCut(r, v, img, name, v.compassAreaAround(Pair(got.x + dx, got.y + dy)), floor)
            }
            if (!exact && score < floor - NOISE_MARGIN) {
                r.check("score of $name above the full search", got.score > score + SCORE_TOLERANCE, false)
                if (abs(got.score - score) > SCORE_TOLERANCE) {
                    r.noise.add("${r.file} $name ${"%.4f".format(got.score)} instead of ${"%.4f".format(score)}")
                }
                continue
            }
            r.near("score of $name", got.score, score)
            if (exact && score < CLEAR_SCORE) continue
            r.near("brightness of $name", got.bright, bright)
            r.check("place of $name", listOf(got.x, got.y), listOf(x.toInt(), y.toInt()))
        }
    }

    private fun paintPanelZone(img: Img): Img {
        val zone = LabyrinthLayout.panelSafeZone(img.width)
        val data = img.data.copyOf()
        for (y in zone.y0 until zone.y1) {
            data.fill(0, (y * img.width + zone.x0) * img.channels, (y * img.width + zone.x1) * img.channels)
        }
        return Img(img.width, img.height, img.channels, data)
    }

    private companion object {
        const val SCORE_TOLERANCE = 1e-4
        const val CLEAR_SCORE = 0.6
        const val NOISE_MARGIN = 0.10
        const val CLEAR_OF_CUT = 0.10
    }
}
