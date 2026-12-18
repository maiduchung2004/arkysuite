package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Idle Forge layout safety (build spec section 2), for the PC layout (baseW PC_W, offsets 0), the phone offsets
 * (2400 x 1080, baseW 1200: TL 7, COL 53, C 120, R 232), the BlueStacks wide sizes and a sweep of nearby offsets:
 *  - every tap point with its full random offset stays inside the frame and outside the no-tap areas of its screen
 *    (the Mission tap may only hit its own 'mission' area and the Request button tap its own 'request' area, through
 *    allow; the Request card tap is checked for a dot anywhere along the popup's dot band);
 *  - no region read, compared over time or tapped, on any screen, meets the panel safe zone;
 *  - before the lock ([ForgeLayout.provisional]) the "Tap to close." tap is safe for every plausible lock up to 21:9
 *    and refused exactly where it is not (brute force over the lock offsets); so are the other taps sent before the
 *    lock (UPGRADE_CLOSE, Back, Confirm: centre-group points, the same as after the lock), and the regions that tell
 *    the screen before the lock hold what the locked layout reads for every plausible lock.
 */
class ForgeLayoutSafetyTest {

    private fun layouts(): List<ForgeLayout> {
        val out = mutableListOf(ForgeLayout.PC, ForgeLayout.of(1200, 7, 53, 232), ForgeLayout.of(1200, 8, 53, 232))
        for (tl in listOf(-8, 0, 7, 15)) for (col in listOf(45, 53, 61)) for (r in listOf(224, 232, 240)) {
            out.add(ForgeLayout.of(1200, tl, col, r))
        }
        out.add(ForgeLayout.of(1061, 3, 25, 100))       // a 2:1 phone (1061 = 540 * 2400 / 1221)
        // BlueStacks 13/12 (measured locks): 2160, 2340, 2400 and 2520 x 1080 (the 21:9 frame keeps its dark side bars)
        out.add(ForgeLayout.of(1080, 0, 0, 120))
        out.add(ForgeLayout.of(1170, 0, 0, 210))
        out.add(ForgeLayout.of(1200, 7, 8, 232))
        out.add(ForgeLayout.of(1260, 37, 38, 262))
        return out
    }

    private data class TapSpec(val name: String, val x: Int, val y: Int, val spread: Pair<Int, Int>, val screen: ForgeScreen,
                               val allow: Set<String> = emptySet())

    /** Every tap the bot can send, with the jitter it may get (forge.py SPREAD). */
    private fun taps(l: ForgeLayout): List<TapSpec> {
        val s = ForgeLayout.SPREAD
        val m = mutableListOf(
            TapSpec("storage", l.STORAGE_TAP.first, l.STORAGE_TAP.second, s.getValue("storage"), ForgeScreen.MAIN),
            TapSpec("fever", l.FEVER_TAP.first, l.FEVER_TAP.second, s.getValue("fever"), ForgeScreen.MAIN),
            TapSpec("challenge_label", l.CHALLENGE_LABEL.first, l.CHALLENGE_LABEL.second, s.getValue("challenge_label"), ForgeScreen.MAIN),
            TapSpec("upgrade_btn", l.UPGRADE_BTN.first, l.UPGRADE_BTN.second, s.getValue("upgrade_btn"), ForgeScreen.MAIN),
            TapSpec("mission", l.MISSION_TAP.first, l.MISSION_TAP.second, s.getValue("mission"), ForgeScreen.MAIN, setOf("mission")),
            TapSpec("request_btn", l.REQUEST_BTN.first, l.REQUEST_BTN.second, s.getValue("request_btn"), ForgeScreen.MAIN, setOf("request")),
            TapSpec("sell_all", l.SELL_ALL.first, l.SELL_ALL.second, s.getValue("sell_all"), ForgeScreen.STORAGE),
            TapSpec("challenge_btn", l.CHALLENGE_BTN.first, l.CHALLENGE_BTN.second, s.getValue("challenge_btn"), ForgeScreen.CHALLENGE),
            TapSpec("back", l.BACK_BTN.first, l.BACK_BTN.second, s.getValue("back_btn"), ForgeScreen.CHALLENGE_FAILED),
            TapSpec("confirm", l.CONFIRM_BTN.first, l.CONFIRM_BTN.second, s.getValue("confirm_btn"), ForgeScreen.CHALLENGE_SUCCESS),
            // after a loss once every upgrade is bought: Retry (only through its own 'retry_popup' area) and the Confirm
            // of the "Promotion Challenge again?" dialog (the bot sees that dialog as COVERED)
            TapSpec("retry", l.RETRY_BTN.first, l.RETRY_BTN.second, s.getValue("retry_btn"), ForgeScreen.CHALLENGE_FAILED, setOf("retry_popup")),
            TapSpec("retry_confirm", l.RETRY_CONFIRM_BTN.first, l.RETRY_CONFIRM_BTN.second, s.getValue("retry_confirm"), ForgeScreen.COVERED),
            TapSpec("close_upgrade", l.UPGRADE_CLOSE.first, l.UPGRADE_CLOSE.second, s.getValue("close_upgrade"), ForgeScreen.UPGRADE),
            TapSpec("scroll_from", l.SCROLL_FROM, ForgeLayout.SCROLL_Y, Pair(0, 0), ForgeScreen.UPGRADE),
            TapSpec("scroll_to", l.SCROLL_TO, ForgeLayout.SCROLL_Y, Pair(0, 0), ForgeScreen.UPGRADE),
        )
        // "Tap to close.": the centre of the matched line anywhere in TAP_CLOSE_REGION, on every popup that has it
        val tc = l.TAP_CLOSE_REGION
        val t = ForgeAssets.shared["tap_close"]
        val xs = intArrayOf(tc.x0 + t.width / 2, tc.x1 - t.width + t.width / 2)
        val ys = intArrayOf(tc.y0 + t.height / 2, tc.y1 - t.height + t.height / 2)
        for (scr in ForgeScreen.POPUPS) {
            for (x in xs) for (y in ys) {
                m.add(TapSpec("tap_close_${scr.id}", x, y, s.getValue("tap_close"), scr))
            }
        }
        // Request card: the leftmost dot may be anywhere along the dot band (the list scrolls sideways)
        val band = l.REQUEST_DOT_BAND
        for (dx in band.x0 until band.x1 step 3) {
            val p = l.requestCardTap(dx)
            m.add(TapSpec("request_card_$dx", p.first, p.second, s.getValue("request_card"), ForgeScreen.REQUEST))
        }
        // price buttons: ax - 8 for every arrow centre the bot taps (IdleForgeBot skips arrows whose tap box would
        // leave the Upgrade panel: a card cut by its edge, or an orange shape beside the panel of a wide frame)
        val pr = l.PRICE_ROW_REGION
        for (ax in pr.x0 + 11 until pr.x1 - 11 step 5) {
            if (!l.priceTapInPanel(ax)) continue
            m.add(TapSpec("price_$ax", ax + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y, s.getValue("price"), ForgeScreen.UPGRADE))
        }
        return m
    }

    /** The area a jittered tap may land in (closed box -> half-open Rect). */
    private fun box(t: TapSpec) = Rect(t.x - t.spread.first, t.y - t.spread.second, t.x + t.spread.first + 1, t.y + t.spread.second + 1)

    @Test
    fun tapsStayOutOfNoTapAreas() {
        for (l in layouts()) {
            for (t in taps(l)) {
                val b = box(t)
                assertTrue("$l ${t.name} $b outside the frame", b.x0 >= 0 && b.y0 >= 0 && b.x1 <= l.baseW && b.y1 <= l.baseH)
                val names = if (t.screen == ForgeScreen.UPGRADE) ForgeLayout.UPGRADE_ZONES else l.FORBIDDEN_ZONES.keys
                for (z in names) {
                    if (z in t.allow) continue
                    val zone = l.FORBIDDEN_ZONES.getValue(z)
                    assertTrue("$l ${t.name} box $b meets no-tap area $z $zone", !b.intersects(zone))
                }
                // and the bot's own check agrees at the corners and the centre
                for ((x, y) in listOf(b.x0 to b.y0, b.x1 - 1 to b.y1 - 1, b.x0 to b.y1 - 1, b.x1 - 1 to b.y0, t.x to t.y)) {
                    assertNull("$l ${t.name} ($x, $y)", l.forbiddenZone(x.toDouble(), y.toDouble(), t.screen, t.allow))
                }
            }
            // the Mission tap is only allowed through its own area: without allow it is refused
            assertEquals("mission", l.forbiddenZone(l.MISSION_TAP.first.toDouble(), l.MISSION_TAP.second.toDouble(), ForgeScreen.MAIN))
            // the same for the Request button: only through its own area
            assertEquals("request", l.forbiddenZone(l.REQUEST_BTN.first.toDouble(), l.REQUEST_BTN.second.toDouble(), ForgeScreen.MAIN))
            // the run-screen Retry button (inside 'exchange') and the lost-popup Retry are no-tap areas
            assertEquals("exchange", l.forbiddenZone(91.0 + l.col, 491.0, ForgeScreen.CHALLENGE_RUN))
            assertEquals("retry_popup", l.forbiddenZone(529.0 + l.c, 393.0, ForgeScreen.CHALLENGE_FAILED))
            // the Retry tap is refused without its allow, its whole box lies inside 'retry_popup' (52 px right of Back)
            // and the allow opens no other area
            val rb = l.RETRY_BTN
            val rs = ForgeLayout.SPREAD.getValue("retry_btn")
            assertEquals("retry_popup", l.forbiddenZone(rb.first.toDouble(), rb.second.toDouble(), ForgeScreen.CHALLENGE_FAILED))
            val rbox = Rect(rb.first - rs.first, rb.second - rs.second, rb.first + rs.first + 1, rb.second + rs.second + 1)
            assertEquals(52, rbox.x0 - (464 + l.c))         // 464: right edge of the Back circle (measured)
            val rz = l.FORBIDDEN_ZONES.getValue("retry_popup")
            assertTrue("$l retry box $rbox not inside $rz", rbox.x0 >= rz.x0 && rbox.y0 >= rz.y0 && rbox.x1 <= rz.x1 && rbox.y1 <= rz.y1)
            for ((z, zone) in l.FORBIDDEN_ZONES) if (z != "retry_popup") assertTrue("$l retry box meets $z", !rbox.intersects(zone))
            // the dialog's Confirm box stays above the lost popup's Retry area (y <= 357)
            val cb = l.RETRY_CONFIRM_BTN
            val cs = ForgeLayout.SPREAD.getValue("retry_confirm")
            assertTrue("$l retry_confirm reaches y ${cb.second + cs.second}", cb.second + cs.second <= 357)
        }
    }

    /** Everything read, compared over time or tapped, by name. */
    private fun regions(l: ForgeLayout): Map<String, Rect> {
        val w = l.baseW
        val pc = ShopLayout.PC          // forge.py checks the connection band with base_w BASE_W on any width
        val m = linkedMapOf(
            "TITLE_REGION" to l.TITLE_REGION, "CRAFTING_LABEL_REGION" to l.CRAFTING_LABEL_REGION,
            "UPGRADE_HEADER_REGION" to l.UPGRADE_HEADER_REGION, "TAP_CLOSE_REGION" to l.TAP_CLOSE_REGION,
            "STORAGE_TITLE_REGION" to l.STORAGE_TITLE_REGION, "SELL_ALL_REGION" to l.SELL_ALL_REGION,
            "LEVELUP_TITLE_REGION" to l.LEVELUP_TITLE_REGION, "CRAFTING_TITLE_REGION" to l.CRAFTING_TITLE_REGION,
            "REQUEST_TAB_REGION" to l.REQUEST_TAB_REGION, "REQUEST_FOOTER_REGION" to l.REQUEST_FOOTER_REGION,
            "CHALLENGE_TITLE_REGION" to l.CHALLENGE_TITLE_REGION, "RETRY_ASK_REGION" to l.RETRY_ASK_REGION,
            "CHALLENGE_BTN_BAND" to l.CHALLENGE_BTN_BAND, "CHALLENGE_BTN_TEXT" to l.CHALLENGE_BTN_TEXT,
            "FULL_BADGE_REGION" to l.FULL_BADGE_REGION, "STORAGE_COUNT_REGION" to l.STORAGE_COUNT_REGION,
            "FEVER_TEXT_REGION" to l.FEVER_TEXT_REGION,
            "FEVER_GLOW" to l.FEVER_GLOW, "UPGRADE_BADGE_BOX" to l.UPGRADE_BADGE_BOX,
            "REQUEST_DOT_BOX" to l.REQUEST_DOT_BOX, "REQUEST_DOT_BAND" to l.REQUEST_DOT_BAND,
            "RETRY_REGION" to l.RETRY_REGION,
            "RESULT_TITLE_REGION" to l.RESULT_TITLE_REGION, "MISSION_CARD" to l.MISSION_CARD,
            "MISSION_RING_OUTER" to l.MISSION_RING_OUTER, "PRICE_ROW_REGION" to l.PRICE_ROW_REGION,
            "PANEL_REGION" to l.PANEL_REGION, "STAMINA_REGION" to l.STAMINA_REGION,
            "STORAGE_SETTLE" to l.STORAGE_SETTLE, "CHALLENGE_SETTLE" to l.CHALLENGE_SETTLE,
            // lock searches (Android) and the connection band rows (steam_window.connection_error)
            "LOCK_TITLE" to ForgeLayout.titleSearch(w), "LOCK_UPGRADE_BUTTON" to ForgeLayout.upgradeButtonSearch(w),
            "LOCK_MISSION_WORD" to ForgeLayout.missionWordSearch(w), "LOCK_CRAFTING" to ForgeLayout.craftingSearch(w),
            "CONN_EDGE_TOP" to Rect(pc.CONN_X.first, pc.CONN_EDGES.first - 3, pc.CONN_X.second, pc.CONN_EDGES.first + 3),
            "CONN_EDGE_BOTTOM" to Rect(pc.CONN_X.first, pc.CONN_EDGES.second - 3, pc.CONN_X.second, pc.CONN_EDGES.second + 3),
            "CONN_BAND_ROW" to Rect(pc.CONN_X.first, pc.CONN_BAND_ROW, pc.CONN_X.second, pc.CONN_BAND_ROW + 1),
            "CONN_PLAIN" to Rect(pc.CONN_X.first, pc.CONN_PLAIN_Y.first, pc.CONN_X.second, pc.CONN_PLAIN_Y.second),
            // the sideways card drag
            "SCROLL_PATH" to Rect(l.SCROLL_TO, ForgeLayout.SCROLL_Y, l.SCROLL_FROM + 1, ForgeLayout.SCROLL_Y + 1),
        )
        for ((i, d) in l.CHALLENGE_DOTS.withIndex()) {
            m["DOT_$i"] = Rect(d.first - ForgeLayout.DOT_R, d.second - ForgeLayout.DOT_R, d.first + ForgeLayout.DOT_R + 1, d.second + ForgeLayout.DOT_R + 1)
        }
        // card comparisons for an arrow anywhere in the price row
        for (ax in l.PRICE_ROW_REGION.x0 + 11 until l.PRICE_ROW_REGION.x1 - 11 step 5) {
            m["CARD_$ax"] = l.cardRegion(ax)
            for ((i, s) in l.cardStrips(ax).withIndex()) m["STRIP_${ax}_$i"] = s
        }
        for (t in taps(l)) m["TAP_${t.name}"] = box(t)
        return m
    }

    @Test
    fun panelSafeZoneTouchesNothing() {
        for (l in layouts()) {
            val zone = l.PANEL_SAFE_ZONE
            assertEquals(ForgeLayout.panelSafeZone(l.baseW), zone)
            assertTrue("$l zone $zone outside the frame", zone.x0 >= 0 && zone.y0 >= 0 && zone.x1 <= l.baseW && zone.y1 <= l.baseH)
            assertTrue("$l zone too small: $zone", zone.width >= 150 && zone.height >= 60)
            for ((name, r) in regions(l)) assertTrue("$l PANEL_SAFE_ZONE $zone meets $name $r", !zone.intersects(r))
        }
    }

    /** Centres of the "Tap to close." line at the far corners of TAP_CLOSE_REGION (as in [taps]). */
    private fun tapCloseCentres(l: ForgeLayout): List<Pair<Int, Int>> {
        val tc = l.TAP_CLOSE_REGION
        val t = ForgeAssets.shared["tap_close"]
        val xs = intArrayOf(tc.x0 + t.width / 2, tc.x1 - t.width + t.width / 2)
        val ys = intArrayOf(tc.y0 + t.height / 2, tc.y1 - t.height + t.height / 2)
        return xs.flatMap { x -> ys.map { y -> Pair(x, y) } }
    }

    /** Brute force, independent of [ForgeLayout.provisional]: every no-tap area of every lock [ForgeLayout.plausibleLock]
     *  accepts on a frame [w] wide (each area moves with one offset only, so the offsets are swept one at a time). */
    private fun zonesForEveryLock(w: Int): List<Rect> {
        val ok = { tl: Int, col: Int, r: Int ->
            ForgeLayout.plausibleLock(w, tl, col, r, ForgeLayout.TITLE_Y, ForgeLayout.UPGRADE_BUTTON_Y, ForgeLayout.MISSION_WORD_Y)
        }
        val out = HashSet<Rect>()
        for (o in -64..(w - ForgeLayout.PC_W) + 64) {
            for ((tl, col, r) in listOf(Triple(o, 0, 0), Triple(0, o, 0), Triple(0, 0, o))) {
                if (ok(tl, col, r)) out.addAll(ForgeLayout.of(w, tl, col, r).FORBIDDEN_ZONES.values)
            }
        }
        return out.toList()
    }

    /** The jittered box at [p] (random offset up to [sp], "Tap to close." by default) stays inside a frame [w] wide
     *  and outside every area of [zones]. */
    private fun safeForEveryLock(w: Int, zones: List<Rect>, p: Pair<Int, Int>,
                                 sp: Pair<Int, Int> = ForgeLayout.SPREAD.getValue("tap_close")): Boolean {
        val b = Rect(p.first - sp.first, p.second - sp.second, p.first + sp.first + 1, p.second + sp.second + 1)
        if (b.x0 < 0 || b.y0 < 0 || b.x1 > w || b.y1 > ForgeLayout.PC_H) return false
        return zones.none { it.intersects(b) }
    }

    @Test
    fun provisionalTapClose_safeForEveryPlausibleLock() {
        // before the lock (a popup over the forge main screen at the start) only c is known: the "Tap to close." tap
        // must be safe whatever tl / col / r the lock finds, on 16:9 up to 21:9 phones (1260 = 540 * 21 / 9)
        val sp = ForgeLayout.SPREAD.getValue("tap_close")
        val phones = (ForgeLayout.PC_W + 1..1270).toList()
        for (w in phones) {
            val l = ForgeLayout.provisional(w)
            val zones = zonesForEveryLock(w)
            assertTrue(l.provisional)
            assertEquals((w - ForgeLayout.PC_W) / 2, l.c)
            for (p in tapCloseCentres(l)) {
                for (scr in ForgeScreen.POPUPS) assertTrue("$l tap_close $p on ${scr.id}", l.tapBoxSafe(p, sp, scr))
                assertTrue("$l tap_close $p brute force", safeForEveryLock(w, zones, p))
                // the bot's own per-tap check agrees at the corners and the centre
                for ((x, y) in listOf(p.first - sp.first to p.second - sp.second, p.first + sp.first to p.second + sp.second,
                        p.first - sp.first to p.second + sp.second, p.first + sp.first to p.second - sp.second, p)) {
                    assertNull("$l ($x, $y)", l.forbiddenZone(x.toDouble(), y.toDouble(), ForgeScreen.LEVELUP))
                }
            }
            // what is read and tapped before the lock stays out of the panel safe zone
            val zone = ForgeLayout.panelSafeZone(w)
            assertEquals(zone, l.PANEL_SAFE_ZONE)
            val read = listOf(l.TAP_CLOSE_REGION, l.STORAGE_TITLE_REGION, l.LEVELUP_TITLE_REGION, l.CRAFTING_TITLE_REGION,
                l.REQUEST_TAB_REGION, l.REQUEST_FOOTER_REGION, l.CHALLENGE_TITLE_REGION, l.RESULT_TITLE_REGION) +
                tapCloseCentres(l).map { Rect(it.first - sp.first, it.second - sp.second, it.first + sp.first + 1, it.second + sp.second + 1) }
            for (r in read) assertTrue("$l PANEL_SAFE_ZONE $zone meets $r", !zone.intersects(r))
        }
        // wider frames: the provisional check says "safe" exactly when the brute force does, and on very wide frames
        // it refuses (the bot then does not tap and stops with err_forge_not_forge after the wait)
        var refused = false
        for (w in 1271..2000 step 7) {
            val l = ForgeLayout.provisional(w)
            val zones = zonesForEveryLock(w)
            for (p in tapCloseCentres(l)) {
                val safe = l.tapBoxSafe(p, sp, ForgeScreen.LEVELUP)
                assertEquals("$l tap_close $p", safeForEveryLock(w, zones, p), safe)
                if (!safe) refused = true
            }
        }
        assertTrue("no width refused", refused)
        assertTrue(!ForgeLayout.provisional(2000).tapBoxSafe(tapCloseCentres(ForgeLayout.provisional(2000))[0], sp, ForgeScreen.LEVELUP))
        // 16:9 always locks at once: no provisional layout there
        assertEquals(ForgeLayout.PC, ForgeLayout.provisional(ForgeLayout.PC_W))
        assertTrue(ForgeLayout.provisional(1200) != ForgeLayout.of(1200, 0, 0, 0))
    }

    /** The taps sent before the lock besides "Tap to close." (IdleForgeBot.closeBeforeLock): name, point, spread
     *  key, screen. */
    private fun preLockTaps(l: ForgeLayout) = listOf(
        Triple("close_upgrade", l.UPGRADE_CLOSE, ForgeScreen.UPGRADE),
        Triple("back_btn", l.BACK_BTN, ForgeScreen.CHALLENGE_FAILED),
        Triple("confirm_btn", l.CONFIRM_BTN, ForgeScreen.CHALLENGE_SUCCESS),
    )   // RETRY_BTN is not here: it is sent only after the lock (retry mode needs !layout.provisional)

    /** The locks [ForgeLayout.plausibleLock] accepts at the far ends of each offset range on a frame [w] wide (each
     *  region and point moves with one offset only). */
    private fun extremeLocks(w: Int): List<ForgeLayout> {
        val c = (w - ForgeLayout.PC_W) / 2
        val m = ForgeLayout.LOCK_MARGIN
        return listOf(Triple(-m, -m, -m), Triple(c + m, 2 * c + m, 2 * c + m), Triple(0, 0, 0), Triple(c, c, c))
            .map { (tl, col, r) -> ForgeLayout.of(w, tl, col, r) }
    }

    @Test
    fun provisionalUpgradeCloseBackConfirm_safeForEveryPlausibleLock() {
        // before the lock the Upgrade panel is closed (UPGRADE_CLOSE) and a Challenge result popup gets Back / Confirm:
        // all three are centre-group points, so the point is the same whatever the lock finds, and its jittered box
        // must be outside every no-tap area of every plausible lock (brute force) on 16:9 up to 21:9 phones
        for (w in ForgeLayout.PC_W + 1..1270) {
            val l = ForgeLayout.provisional(w)
            val zones = zonesForEveryLock(w)
            assertTrue("$l Retry is never a pre-lock tap", preLockTaps(l).none { it.second == l.RETRY_BTN })
            for ((name, p, scr) in preLockTaps(l)) {
                val sp = ForgeLayout.SPREAD.getValue(name)
                for (locked in extremeLocks(w)) {
                    assertEquals("$l $name vs $locked", preLockTaps(locked).first { it.first == name }.second, p)
                }
                assertTrue("$l $name $p", l.tapBoxSafe(p, sp, scr))
                assertTrue("$l $name $p brute force", safeForEveryLock(w, zones, p, sp))
                for ((x, y) in listOf(p.first - sp.first to p.second - sp.second, p.first + sp.first to p.second + sp.second,
                        p.first - sp.first to p.second + sp.second, p.first + sp.first to p.second - sp.second, p)) {
                    assertNull("$l $name ($x, $y)", l.forbiddenZone(x.toDouble(), y.toDouble(), scr))
                }
                // and it stays out of the panel safe zone
                val b = Rect(p.first - sp.first, p.second - sp.second, p.first + sp.first + 1, p.second + sp.second + 1)
                assertTrue("$l $name $b meets the panel safe zone", !b.intersects(ForgeLayout.panelSafeZone(w)))
            }
        }
        // wider frames: Back / Confirm are sent exactly when the brute force says safe (very wide: refused, the bot
        // then taps nothing and stops with err_forge_not_forge after the wait). The UPGRADE_CLOSE box (rows 151..167)
        // meets no no-tap area on any row, so it is safe on every width.
        var refused = false
        for (w in 1271..2400 step 7) {
            val l = ForgeLayout.provisional(w)
            val zones = zonesForEveryLock(w)
            for ((name, p, scr) in preLockTaps(l)) {
                val sp = ForgeLayout.SPREAD.getValue(name)
                val safe = l.tapBoxSafe(p, sp, scr)
                assertEquals("$l $name $p", safeForEveryLock(w, zones, p, sp), safe)
                if (name == "close_upgrade") assertTrue("$l close_upgrade", safe)
                if (!safe) refused = true
            }
        }
        assertTrue("no width refused Back / Confirm", refused)
    }

    @Test
    fun provisionalScreenRegions_holdEveryPlausibleLock() {
        // RealForgeVision.screen() before the lock: the title (TL group) and Retry (COL group) search regions of the
        // provisional layout hold the locked ones for every plausible offset; the other regions it reads (popups,
        // Upgrade header, Crafting Info, "Tap to close.", the result titles) are centre-group or full width: equal
        for (w in listOf(1000, 1061, 1080, 1170, 1199, 1200, 1260, 1270, 1600)) {
            val p = ForgeLayout.provisional(w)
            val c = p.c
            val m = ForgeLayout.LOCK_MARGIN
            fun holds(outer: Rect, inner: Rect) =
                outer.x0 <= maxOf(0, inner.x0) && outer.y0 <= inner.y0 && outer.x1 >= inner.x1 && outer.y1 >= inner.y1
            for (tl in -m..c + m) {
                val l = ForgeLayout.of(w, tl, 0, 0)
                assertTrue("$w tl $tl ${p.TITLE_REGION} ${l.TITLE_REGION}", holds(p.TITLE_REGION, l.TITLE_REGION))
            }
            for (col in -m..2 * c + m) {
                val l = ForgeLayout.of(w, 0, col, 0)
                assertTrue("$w col $col ${p.RETRY_REGION} ${l.RETRY_REGION}", holds(p.RETRY_REGION, l.RETRY_REGION))
            }
            for (l in extremeLocks(w)) {
                for ((a, b) in listOf(p.CRAFTING_LABEL_REGION to l.CRAFTING_LABEL_REGION, p.UPGRADE_HEADER_REGION to l.UPGRADE_HEADER_REGION,
                        p.TAP_CLOSE_REGION to l.TAP_CLOSE_REGION, p.STORAGE_TITLE_REGION to l.STORAGE_TITLE_REGION,
                        p.LEVELUP_TITLE_REGION to l.LEVELUP_TITLE_REGION, p.CRAFTING_TITLE_REGION to l.CRAFTING_TITLE_REGION,
                        p.REQUEST_TAB_REGION to l.REQUEST_TAB_REGION, p.REQUEST_FOOTER_REGION to l.REQUEST_FOOTER_REGION,
                        p.CHALLENGE_TITLE_REGION to l.CHALLENGE_TITLE_REGION,
                        p.RESULT_TITLE_REGION to l.RESULT_TITLE_REGION, p.PANEL_REGION to l.PANEL_REGION)) {
                    assertEquals("$w $l", b, a)
                }
            }
            // the Upgrade panel span: before the lock the 16:9 span moved by c, inside the locked span whenever the left
            // column sits at or left of c and the right group at or right of it (every frame measured, see ForgeLayout)
            for (col in listOf(-m, 0, c / 2, c)) for (r in listOf(c, c + c / 2, 2 * c, 2 * c + m)) {
                val l = ForgeLayout.of(w, 0, col, r)
                val (a, b) = p.UPGRADE_PANEL_X
                assertTrue("$w col $col r $r ${p.UPGRADE_PANEL_X} ${l.UPGRADE_PANEL_X}",
                    a >= l.UPGRADE_PANEL_X.first && b <= l.UPGRADE_PANEL_X.second)
            }
            // inside the frame and away from the panel safe zone
            val zone = ForgeLayout.panelSafeZone(w)
            for (r in listOf(p.TITLE_REGION, p.RETRY_REGION)) {
                assertTrue("$w $r", r.x0 >= 0 && r.x1 <= w && r.y1 <= ForgeLayout.PC_H)
                assertTrue("$w $r meets the panel safe zone", !zone.intersects(r))
            }
        }
        // after the lock and on 16:9 nothing changes (forge.py regions)
        assertEquals(Rect(24, 0, 234, 50), ForgeLayout.PC.TITLE_REGION)
        assertEquals(Rect(39, 442, 145, ForgeLayout.PC_H), ForgeLayout.PC.RETRY_REGION)
        assertEquals(Rect(39 + 53, 442, 145 + 53, ForgeLayout.PC_H), ForgeLayout.of(1200, 7, 53, 232).RETRY_REGION)
    }

    @Test
    fun upgradePanelSpan_wideOnly() {
        // PC: the panel covers the whole width (forge.py: only back / help / mission are refused)
        assertEquals(Pair(0, ForgeLayout.PC_W), ForgeLayout.PC.UPGRADE_PANEL_X)
        assertNull(ForgeLayout.PC.forbiddenZone(950.0, 470.0, ForgeScreen.UPGRADE))
        assertTrue(ForgeLayout.PC.priceTapInPanel(950))
        // phone (2400 x 1080, col 53, r 232): panel measured at x 70..1174; a tap beside it is refused, an arrow there
        // is not a card
        val p = ForgeLayout.of(1200, 7, 53, 232)
        assertEquals(Pair(71, 1173), p.UPGRADE_PANEL_X)
        assertEquals(ForgeLayout.OUTSIDE_PANEL, p.forbiddenZone(1180.0, 470.0, ForgeScreen.UPGRADE))
        assertEquals(ForgeLayout.OUTSIDE_PANEL, p.forbiddenZone(60.0, 470.0, ForgeScreen.UPGRADE))
        assertNull(p.forbiddenZone(1180.0, 300.0, ForgeScreen.MAIN))         // main screen: the usual zones only
        assertTrue(p.priceTapInPanel(1173 - 6 + 8 - 1))
        assertTrue(!p.priceTapInPanel(1188))
        assertTrue(!p.priceTapInPanel(71 + 8))
        // BlueStacks 13/12: the panel follows the screen edges (2160 x 1080: x 18..1061, 2520 x 1080: x 55..1204)
        assertEquals(Pair(18, 1061), ForgeLayout.of(1080, 0, 0, 120).UPGRADE_PANEL_X)
        assertEquals(Pair(56, 1203), ForgeLayout.of(1260, 37, 38, 262).UPGRADE_PANEL_X)
        // before the lock: the 16:9 span moved by c
        assertEquals(Pair(120 + 18, 120 + 941), ForgeLayout.provisional(1200).UPGRADE_PANEL_X)
    }

    @Test
    fun lockOffsetsMustBePlausible() {
        // the phone lock (TL 7, COL 53, R 232 at c = 120) and the PC basis rows
        assertTrue(ForgeLayout.plausibleLock(1200, 7, 53, 232, 12, 340, 57))
        assertTrue(ForgeLayout.plausibleLock(1200, -16, -16, 256, 18, 334, 63))
        // an offset beyond the far edge, a negative one or a match on another row is not the forge layout
        assertTrue(!ForgeLayout.plausibleLock(1200, 137, 53, 232, 12, 340, 57))
        assertTrue(!ForgeLayout.plausibleLock(1200, 7, 257, 232, 12, 340, 57))
        assertTrue(!ForgeLayout.plausibleLock(1200, 7, 53, -17, 12, 340, 57))
        assertTrue(!ForgeLayout.plausibleLock(1200, 7, 53, 232, 12, 270, 57))     // the Request button's top
        assertTrue(!ForgeLayout.plausibleLock(1200, 7, 53, 232, 12, 340, 70))
    }

    @Test
    fun pcLayoutIsForgePy() {
        val l = ForgeLayout.PC
        // forge.py at the 960 x 540 base frame
        assertEquals(Rect(24, 0, 234, 50), l.TITLE_REGION)
        assertEquals(Rect(397, 193, 557, 239), l.UPGRADE_HEADER_REGION)
        assertEquals(Rect(0, 437, ForgeLayout.PC_W, 493), l.PRICE_ROW_REGION)
        assertEquals(Pair(47, 338), l.UPGRADE_BTN)
        assertEquals(Pair(838, 91), l.MISSION_TAP)
        assertEquals(Pair(480, 466), l.SELL_ALL)
        assertEquals(Rect(496, 358, 562, 428), l.FORBIDDEN_ZONES["retry_popup"])
        assertEquals(Rect(826, 397, ForgeLayout.PC_W, ForgeLayout.PC_H), l.FORBIDDEN_ZONES["strike"])
        assertEquals(ForgeLayout.PC, ForgeLayout.of(ForgeLayout.PC_W, 5, -3, 8))      // 16:9: offsets are always 0
        val p = ForgeLayout.of(1200, 7, 53, 232)
        assertEquals(120, p.c)
        assertEquals(Rect(0, 193, 1200, 239), p.UPGRADE_HEADER_REGION)
        assertEquals(Pair(47 + 53, 338), p.UPGRADE_BTN)
        assertEquals(Pair(838 + 232, 91), p.MISSION_TAP)
        assertEquals(Pair(480 + 120, 466), p.SELL_ALL)
        assertEquals(Rect(24 + 7, 0, 234 + 7, 50), p.TITLE_REGION)
        assertEquals(Rect(1200 - 140, 273, 1200, 497), p.cardRegion(1200 - 40))
    }
}
