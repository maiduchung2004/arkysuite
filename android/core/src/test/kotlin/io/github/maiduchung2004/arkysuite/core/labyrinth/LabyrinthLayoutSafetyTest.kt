package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.max
import kotlin.math.min

class LabyrinthLayoutSafetyTest {
    private val widths = LabyrinthLayout.PC_W..1400
    private val assets = LabyrinthAssets.shared

    private fun around(x: Int, y: Int, spread: Pair<Int, Int>) =
        Rect(x - spread.first, y - spread.second, x + spread.first + 1, y + spread.second + 1)

    private fun box(l: LabyrinthLayout, tap: LabyrinthTap): Rect {
        val (x, y) = l.point(tap)
        return around(x, y, tap.spread)
    }

    private fun centers(l: LabyrinthLayout, mark: String, zone: LabyrinthZone): Rect {
        val r = l.region(zone)
        val t = assets[mark]
        return Rect(r.x0 + t.width / 2, r.y0 + t.height / 2, r.x1 - t.width + t.width / 2, r.y1 - t.height + t.height / 2)
    }

    private fun reach(centers: Rect, dx: Int, dy: Int, spread: Pair<Int, Int>, maxY: Int = LabyrinthLayout.PC_H): Rect = Rect(
        centers.x0 + dx - spread.first, min(maxY, centers.y0 + dy) - spread.second,
        centers.x1 + dx + spread.first + 1, min(maxY, centers.y1 + dy) + spread.second + 1,
    )

    private fun foundTaps(l: LabyrinthLayout): Map<String, Rect> {
        val out = linkedMapOf(
            "npc" to reach(centers(l, "npc_bubble", LabyrinthLayout.NPC_BUBBLE_REGION), LabyrinthLayout.NPC_TAP_DX,
                LabyrinthLayout.NPC_TAP_DY, LabyrinthLayout.NPC_SPREAD, LabyrinthLayout.FOUND_TAP_MAX_Y),
            "portal" to reach(centers(l, "lbl_portal", LabyrinthLayout.LBL_PORTAL_REGION), 0, LabyrinthLayout.LABEL_TAP_DY,
                LabyrinthLayout.PORTAL_SPREAD, LabyrinthLayout.FOUND_TAP_MAX_Y),
            "camp hero" to reach(centers(l, "camp_bubble", LabyrinthLayout.CAMP_BUBBLE_REGION), 0,
                LabyrinthLayout.CAMP_BUBBLE_DY, LabyrinthLayout.CAMP_HERO_SPREAD),
            "tap to close" to reach(centers(l, "tap_close", LabyrinthLayout.TAP_CLOSE_REGION), 0,
                assets["tap_close"].height.let { it / 3 - it / 2 }, LabyrinthLayout.TAP_OFFSET),
            "skip" to reach(centers(l, "skip_btn", LabyrinthLayout.SKIP_CORNER_REGION), 0, 0, LabyrinthLayout.STORY_SPREAD),
            "skip tutorial" to reach(centers(l, "skip_tutorial", LabyrinthLayout.SKIP_TUTORIAL_REGION), 0, 0, LabyrinthLayout.STORY_SPREAD),
            "battle auto" to reach(centers(l, "battle_auto_off", LabyrinthLayout.BATTLE_AUTO_REGION), 0, 0, LabyrinthLayout.BATTLE_AUTO_SPREAD),
            "map pin" to startPins(l).let { p ->
                Rect(p.x0 - LabyrinthLayout.PIN_SPREAD.first, p.y0 - LabyrinthLayout.PIN_SPREAD.second,
                    p.x1 + LabyrinthLayout.PIN_SPREAD.first + 1, p.y1 + LabyrinthLayout.PIN_SPREAD.second + 1)
            },
        )
        for (dir in LabyrinthDir.entries) {
            val name = "cmp_${dir.name.lowercase()}"
            out[name] = reach(centers(l, name, LabyrinthLayout.compassZone(dir)), 0, 0, LabyrinthLayout.COMPASS_SPREAD)
        }
        return out
    }

    private fun startPins(l: LabyrinthLayout): Rect {
        val labels = centers(l, "map_area2_label", LabyrinthLayout.MAP_LABEL_REGION)
        val dx = LabyrinthLayout.AREA2_PIN_DX + LabyrinthLayout.START_PIN_DX
        val dy = LabyrinthLayout.AREA2_PIN_DY + LabyrinthLayout.START_PIN_DY
        val near = LabyrinthLayout.PIN_SEARCH
        return Rect(labels.x0 + dx - near, labels.y0 + dy - near, labels.x1 + dx + near, labels.y1 + dy + near)
    }

    private fun searched(l: LabyrinthLayout): Map<String, Rect> {
        val out = LinkedHashMap<String, Rect>()
        for ((name, zone) in LabyrinthLayout.ZONES) out[name] = l.region(zone)
        for ((name, zone) in LabyrinthLayout.MARKS) if (name.startsWith("cmp_")) out[name] = l.region(zone)
        for ((i, topic) in LabyrinthLayout.CAMP_TOPICS.withIndex()) {
            val y = topic.y + LabyrinthLayout.TOPIC_ARROW_DY
            for (x in LabyrinthLayout.TOPIC_ARROW_X) {
                out["arrow $i $x"] = Rect(x + l.dxR - LabyrinthLayout.TOPIC_ARROW_HALF_W, y - LabyrinthLayout.TOPIC_ARROW_HALF_H,
                    x + l.dxR + LabyrinthLayout.TOPIC_ARROW_HALF_W, y + LabyrinthLayout.TOPIC_ARROW_HALF_H)
            }
        }
        val pins = startPins(l)
        val pin = assets["map_pin"]
        val cover = LabyrinthLayout.PIN_COVER + LabyrinthLayout.COMPASS_HALF
        val halfW = max(pin.width, cover)
        val halfH = max(pin.height, cover)
        out["pin and buttons over it"] = Rect(pins.x0 - halfW, pins.y0 - halfH, pins.x1 + halfW, pins.y1 + halfH)
        val pc = ShopLayout.PC
        for (edge in listOf(pc.CONN_EDGES.first, pc.CONN_EDGES.second)) {
            out["connection edge $edge"] = Rect(pc.CONN_X.first + l.dxC, edge - 3, pc.CONN_X.second + l.dxC, edge + 3)
        }
        out["connection row"] = Rect(pc.CONN_X.first + l.dxC, pc.CONN_BAND_ROW, pc.CONN_X.second + l.dxC, pc.CONN_BAND_ROW + 1)
        out["connection plain"] = Rect(pc.CONN_X.first + l.dxC, pc.CONN_PLAIN_Y.first, pc.CONN_X.second + l.dxC, pc.CONN_PLAIN_Y.second)
        return out
    }

    @Test
    fun panelZoneMeetsNoTapPlace() {
        for (w in widths) {
            val l = LabyrinthLayout.forWidth(w)
            val zone = LabyrinthLayout.panelSafeZone(w)
            val taps = (LabyrinthLayout.TAPS + ("CONNECTION_TAP" to LabyrinthLayout.CONNECTION_TAP)).mapValues { box(l, it.value) } +
                LabyrinthLayout.CAMP_TOPICS.withIndex().associate { "camp topic ${it.index}" to box(l, it.value) } + foundTaps(l)
            for ((name, tap) in taps) assertTrue("$w: panel zone $zone meets the tap $name $tap", !zone.intersects(tap))
        }
    }

    @Test
    fun panelZoneMeetsOnlyTheMapLabelArea() {
        for (w in widths) {
            val l = LabyrinthLayout.forWidth(w)
            val zone = LabyrinthLayout.panelSafeZone(w)
            assertTrue("$w: $zone", zone.x0 >= 0 && zone.x1 <= w && zone.width >= 150 && zone.height == 56)
            assertEquals("$w", setOf("MAP_LABEL_REGION"), searched(l).filterValues { it.intersects(zone) }.keys)
        }
    }

    @Test
    fun fixedTapsStayOnThePicture() {
        for (w in widths) {
            val l = LabyrinthLayout.forWidth(w)
            for ((name, tap) in LabyrinthLayout.TAPS + ("CONNECTION_TAP" to LabyrinthLayout.CONNECTION_TAP)) {
                val b = box(l, tap)
                assertTrue("$w: $name $b", b.x0 >= 0 && b.y0 >= 0 && b.x1 <= w && b.y1 <= l.baseH)
            }
        }
    }

    @Test
    fun retryAndLeaveNeverMeet() {
        for (w in widths) {
            val l = LabyrinthLayout.forWidth(w)
            val leave = box(l, LabyrinthLayout.LEAVE)
            val retry = box(l, LabyrinthLayout.RETRY)
            val retryBox = l.region(LabyrinthLayout.RETRY_BOX)
            val leaveArea = l.region(LabyrinthLayout.LEAVE_REGION)
            assertTrue("$w: Leave $leave meets Retry $retryBox", !leave.intersects(retryBox))
            assertTrue("$w: Retry $retry meets Leave $leaveArea", !retry.intersects(leaveArea))
            assertTrue("$w: Retry $retry outside its button $retryBox", inside(retry, retryBox))
            assertTrue("$w: Leave $leave outside its button $leaveArea", inside(leave, leaveArea))
        }
    }

    @Test
    fun cancelAndConfirmOfTheRetryQuestionNeverMeet() {
        for (w in widths) {
            val l = LabyrinthLayout.forWidth(w)
            val cancelArea = l.region(LabyrinthLayout.RETRY_POP_CANCEL_REGION)
            val freeArea = l.region(LabyrinthLayout.RETRY_POP_FREE_REGION)
            val cancel = box(l, LabyrinthLayout.RETRY_POP_CANCEL)
            val confirm = box(l, LabyrinthLayout.RETRY_POP_CONFIRM)
            assertTrue("$w: Cancel $cancel outside $cancelArea", inside(cancel, cancelArea))
            assertTrue("$w: Cancel $cancel meets Confirm", !cancel.intersects(freeArea) && !cancel.intersects(confirm))
            assertTrue("$w: Confirm $confirm meets Cancel $cancelArea", !confirm.intersects(cancelArea))
        }
    }

    @Test
    fun edgeButtonsAreAtTheirPlacesOnEveryStoredSize() {
        LabyrinthCalib.orSkip()
        val shown = mapOf(
            "hud_potion" to "junction_nesw_npc_tirel", "topbar" to "junction_nesw_npc_tirel",
            "area_select_team" to "area_select_tirel", "team_start" to "team_setup_tirel",
        )
        val vision = RealLabyrinthVision(assets)
        for ((mark, state) in shown) {
            val files = LabyrinthCalib.pictures(LabyrinthCalib.native).filter { LabyrinthCalib.state(it) == state }
            assertEquals(state, 15, files.size)
            for (file in files) {
                val place = vision.places(LabyrinthCalib.frame(file)).first { it.name == mark }
                assertTrue("${file.name}: $place", place.score >= LabyrinthLayout.SCREEN_THRESHOLD && place.dx in -1..1 && place.dy in -1..1)
            }
        }
    }

    private fun inside(inner: Rect, outer: Rect) =
        inner.x0 >= outer.x0 && inner.y0 >= outer.y0 && inner.x1 <= outer.x1 && inner.y1 <= outer.y1
}
