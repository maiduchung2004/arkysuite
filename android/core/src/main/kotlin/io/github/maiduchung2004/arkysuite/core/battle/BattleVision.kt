package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import io.github.maiduchung2004.arkysuite.core.vision.Match
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

data class EnergyPopup(
    val leifIcon: Double,
    val stoneIcon: Double,
    val leifBorder: Double,
    val stoneBorder: Double,
) {
    val layoutOk: Boolean
        get() = leifIcon >= BattleLayout.ICON_THRESHOLD && stoneIcon >= BattleLayout.ICON_THRESHOLD

    val leifSelected: Boolean
        get() = layoutOk && leifBorder >= BattleLayout.BORDER_ON && stoneBorder < BattleLayout.BORDER_ON
}

data class FriendlyDirHit(
    val dir: String,
    val point: Pair<Int, Int>,
    val isRed: Boolean,
)

interface BattleVision {
    fun screen(img: Img): BattleScreen?
    fun isScreen(img: Img, state: BattleScreen): Boolean
    fun gameVisible(img: Img): Boolean
    fun readyState(img: Img): String?
    fun autoCheck(img: Img): String
    fun readyAutoPoint(img: Img): Pair<Int, Int>?
    fun battleAutoOffPoint(img: Img): Pair<Int, Int>?
    fun storyTeamHasEmpty(img: Img): Boolean
    fun isEnergyPopup(img: Img): Boolean
    fun energyPopup(img: Img): EnergyPopup
    fun isConnectionError(img: Img): Boolean
    fun skipPoint(img: Img): Pair<Int, Int>?
    fun tapClosePoint(img: Img): Pair<Int, Int>?
    fun friendlyDir(img: Img): FriendlyDirHit?
    fun smallGray(img: Img): ShortArray
    fun stageTitleGray(img: Img): ShortArray
    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double
}

/**
 * Port of `arb.py` `Vision` + `small_gray` + `stage_title_gray`, using pure-JVM [Ncc], [Gray], [Resize], and
 * [ColorChecks] with [BattleLayout] anchored geometry.
 */
class RealBattleVision(val assets: BattleAssets) : BattleVision {
    private val tmplMean = HashMap<String, Double>()

    private fun tmean(name: String): Double = synchronized(tmplMean) {
        tmplMean.getOrPut(name) { assets[name].mean() }
    }

    private fun best(img: Img, name: String, region: Rect): Match = Ncc.best(img, assets[name], region)

    private fun locate(img: Img, name: String, region: Rect): Triple<Double, Double, Match> {
        val m = best(img, name, region)
        val t = assets[name]
        val bright = img.crop(m.x, m.y, m.x + t.width, m.y + t.height).mean() / max(1.0, tmean(name))
        return Triple(m.score, bright, m)
    }

    private fun brightMatch(img: Img, name: String, region: Rect): Boolean {
        val (score, bright) = locate(img, name, region)
        return score >= BattleLayout.SCREEN_THRESHOLD && bright > BattleLayout.COVERED_BRIGHT
    }

    override fun isConnectionError(img: Img): Boolean {
        val dxC = if (img.width > BattleLayout.PC_W) BattleLayout.forWidth(img.width).dxC else 0
        return ColorChecks.connectionBand(img, ShopLayout.PC, dxC) &&
            ColorChecks.connectionPlain(img, ShopLayout.PC, dxC)
    }

    override fun readyState(img: Img): String? {
        val l = BattleLayout.forWidth(img.width)
        val (s1, b1) = locate(img, "ready_title", l.shiftL(BattleLayout.READY_TITLE_REGION))
        if (s1 < BattleLayout.SCREEN_THRESHOLD) return null
        val startReg = l.shiftR(BattleLayout.START_REGION)
        var (s2, b2) = locate(img, "start_btn", startReg)
        if (s2 < BattleLayout.SCREEN_THRESHOLD) {
            val r2 = locate(img, "start_quest_btn", startReg)
            s2 = r2.first
            b2 = r2.second
        }
        if (s2 < BattleLayout.SCREEN_THRESHOLD) return null
        return if (min(b1, b2) > BattleLayout.COVERED_BRIGHT) "ready" else "covered"
    }

    override fun screen(img: Img): BattleScreen? {
        val l = BattleLayout.forWidth(img.width)
        if (isConnectionError(img)) return BattleScreen.CONNECTION
        if (isEnergyPopup(img)) return BattleScreen.ENERGY_POPUP
        if (best(img, "inv_title", l.shiftC(BattleLayout.INV_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "inv_buttons", l.shiftC(BattleLayout.INV_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.INVENTORY_FULL
        }
        if (best(img, "conn_unlock_title", l.shiftC(BattleLayout.CONN_UNLOCK_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "conn_unlock_ok", l.shiftC(BattleLayout.CONN_UNLOCK_OK_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.CONNECTION_UNLOCKED
        }
        if (best(img, "skip_text", l.shiftC(BattleLayout.SKIP_TEXT_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "skip_buttons", l.shiftC(BattleLayout.SKIP_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.STORY_SKIP
        }
        if (skipPoint(img) != null) return BattleScreen.SKIP
        if (best(img, "friend_title", l.shiftC(BattleLayout.FRIEND_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "friend_text", l.shiftC(BattleLayout.FRIEND_TEXT_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "friend_buttons", l.shiftC(BattleLayout.FRIEND_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.FRIEND
        }
        if (best(img, "clear_portal_title", l.shiftC(BattleLayout.CLEAR_PORTAL_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "clear_portal_buttons", l.shiftC(BattleLayout.CLEAR_PORTAL_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.CLEAR_PORTAL_POPUP
        }
        if (tapClosePoint(img) != null) return BattleScreen.TAP_CLOSE
        val quickReg = l.shiftR(BattleLayout.QUICK_REGION)
        if (brightMatch(img, "quick_btn", quickReg) && brightMatch(img, "quick_toggle_on", quickReg)) {
            return BattleScreen.QUICK
        }
        val state = readyState(img)
        if (state != null) {
            if (brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))) {
                return BattleScreen.STORY_TEAM
            }
            return if (state == "ready") BattleScreen.READY else BattleScreen.COVERED
        }
        if (brightMatch(img, "select_team", l.shiftR(BattleLayout.SELECT_TEAM_REGION)) &&
            brightMatch(img, "supporter_title", l.shiftL(BattleLayout.SUPPORTER_TITLE_REGION))) {
            if (!brightMatch(img, "supporter_ready_heart", l.shiftR(BattleLayout.SUPPORTER_READY_HEART_REGION))) {
                return null
            }
            return BattleScreen.SUPPORTER
        }
        val stageReg = l.shiftR(BattleLayout.STAGE_READY_REGION)
        if ((brightMatch(img, "stage_ready", stageReg) || brightMatch(img, "stage_view_story", stageReg)) &&
            best(img, "stage_icons", l.shiftR(BattleLayout.STAGE_ICONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.STAGE
        }
        if (brightMatch(img, "result_confirm", l.shiftR(BattleLayout.RESULT_CONFIRM_REGION)) &&
            brightMatch(img, "result_details", l.shiftR(BattleLayout.RESULT_DETAILS_REGION))) {
            return BattleScreen.RESULT
        }
        if (brightMatch(img, "try_again", l.shiftR(BattleLayout.TRY_AGAIN_REGION)) &&
            brightMatch(img, "leave_lobby", l.shiftL(BattleLayout.LEAVE_LOBBY_REGION))) {
            return BattleScreen.TRY_AGAIN
        }
        if (best(img, "clear_text", l.shiftC(BattleLayout.CLEAR_REGION)).score >= BattleLayout.SCREEN_THRESHOLD ||
            best(img, "clear_text_top", l.shiftC(BattleLayout.CLEAR_TOP_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.CLEAR
        }
        if (brightMatch(img, "clear_portal", l.shiftC(BattleLayout.CLEAR_PORTAL_REGION))) {
            return BattleScreen.CLEAR_PORTAL
        }
        if (friendlyDir(img) != null) return BattleScreen.FRIENDLY_DIR
        return null
    }

    private fun matchOnly(img: Img, l: BattleLayout, state: BattleScreen): Boolean = when (state) {
        BattleScreen.CONNECTION -> isConnectionError(img)
        BattleScreen.ENERGY_POPUP -> isEnergyPopup(img)
        BattleScreen.INVENTORY_FULL ->
            best(img, "inv_title", l.shiftC(BattleLayout.INV_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "inv_buttons", l.shiftC(BattleLayout.INV_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.CONNECTION_UNLOCKED ->
            best(img, "conn_unlock_title", l.shiftC(BattleLayout.CONN_UNLOCK_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "conn_unlock_ok", l.shiftC(BattleLayout.CONN_UNLOCK_OK_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.STORY_SKIP ->
            best(img, "skip_text", l.shiftC(BattleLayout.SKIP_TEXT_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "skip_buttons", l.shiftC(BattleLayout.SKIP_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.SKIP -> skipPoint(img) != null
        BattleScreen.FRIEND ->
            best(img, "friend_title", l.shiftC(BattleLayout.FRIEND_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "friend_text", l.shiftC(BattleLayout.FRIEND_TEXT_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "friend_buttons", l.shiftC(BattleLayout.FRIEND_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.CLEAR_PORTAL_POPUP ->
            best(img, "clear_portal_title", l.shiftC(BattleLayout.CLEAR_PORTAL_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "clear_portal_buttons", l.shiftC(BattleLayout.CLEAR_PORTAL_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.TAP_CLOSE -> tapClosePoint(img) != null
        BattleScreen.QUICK -> {
            val quickReg = l.shiftR(BattleLayout.QUICK_REGION)
            brightMatch(img, "quick_btn", quickReg) && brightMatch(img, "quick_toggle_on", quickReg)
        }
        BattleScreen.READY -> readyState(img) == "ready" &&
            !brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))
        BattleScreen.STORY_TEAM -> readyState(img) != null &&
            brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))
        BattleScreen.COVERED -> readyState(img) == "covered" &&
            !brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))
        BattleScreen.SUPPORTER -> brightMatch(img, "select_team", l.shiftR(BattleLayout.SELECT_TEAM_REGION)) &&
            brightMatch(img, "supporter_title", l.shiftL(BattleLayout.SUPPORTER_TITLE_REGION)) &&
            brightMatch(img, "supporter_ready_heart", l.shiftR(BattleLayout.SUPPORTER_READY_HEART_REGION))
        BattleScreen.STAGE -> {
            val stageReg = l.shiftR(BattleLayout.STAGE_READY_REGION)
            (brightMatch(img, "stage_ready", stageReg) || brightMatch(img, "stage_view_story", stageReg)) &&
                best(img, "stage_icons", l.shiftR(BattleLayout.STAGE_ICONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        }
        BattleScreen.RESULT -> brightMatch(img, "result_confirm", l.shiftR(BattleLayout.RESULT_CONFIRM_REGION)) &&
            brightMatch(img, "result_details", l.shiftR(BattleLayout.RESULT_DETAILS_REGION))
        BattleScreen.TRY_AGAIN -> brightMatch(img, "try_again", l.shiftR(BattleLayout.TRY_AGAIN_REGION)) &&
            brightMatch(img, "leave_lobby", l.shiftL(BattleLayout.LEAVE_LOBBY_REGION))
        BattleScreen.CLEAR ->
            best(img, "clear_text", l.shiftC(BattleLayout.CLEAR_REGION)).score >= BattleLayout.SCREEN_THRESHOLD ||
                best(img, "clear_text_top", l.shiftC(BattleLayout.CLEAR_TOP_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.CLEAR_PORTAL -> brightMatch(img, "clear_portal", l.shiftC(BattleLayout.CLEAR_PORTAL_REGION))
        BattleScreen.FRIENDLY_DIR -> friendlyDir(img) != null
    }

    override fun isScreen(img: Img, state: BattleScreen): Boolean {
        val l = BattleLayout.forWidth(img.width)
        if (!matchOnly(img, l, state)) return false
        val rank = when (state) {
            BattleScreen.STORY_TEAM, BattleScreen.COVERED -> SCREEN_ORDER.indexOf(BattleScreen.READY)
            else -> SCREEN_ORDER.indexOf(state)
        }
        for (i in 0 until rank) {
            val higher = SCREEN_ORDER[i]
            if (higher == BattleScreen.READY) {
                if (readyState(img) != null) return false
            } else if (matchOnly(img, l, higher)) {
                return false
            }
        }
        return true
    }

    override fun gameVisible(img: Img): Boolean {
        if (img.width < BattleLayout.PC_W || img.height < BattleLayout.PC_H) return false
        return screen(img) in BattleScreen.SURE_SCREENS
    }

    private var dirCacheImg: Img? = null
    private var dirCacheExact = false
    private var dirCacheVal: FriendlyDirHit? = null

    private var skipCacheImg: Img? = null
    private var skipCacheExact = false
    private var skipCacheVal: Pair<Int, Int>? = null

    override fun friendlyDir(img: Img): FriendlyDirHit? {
        val ex = Ncc.exact
        if (img === dirCacheImg && ex == dirCacheExact) return dirCacheVal
        val l = BattleLayout.forWidth(img.width)
        val hits = ArrayList<FriendlyDirHit>(4)
        for (k in listOf("N", "E", "S", "W")) {
            val tpl = assets.grayDir[k] ?: continue
            val reg = l.shiftC(BattleLayout.FRIENDLY_DIR_REGIONS.getValue(k))
            val roi = Gray.bgr2grayRect(img, reg.x0, reg.y0, reg.x1, reg.y1)
            val m = Ncc.best(roi, tpl, Rect(0, 0, roi.width, roi.height))
            if (m.score < BattleLayout.FRIENDLY_DIR_THRESHOLD) continue
            val cx = reg.x0.coerceIn(0, img.width) + m.x + tpl.width / 2
            val cy = reg.y0.coerceIn(0, img.height) + m.y + tpl.height / 2
            val x0 = max(0, cx - 12)
            val y0 = max(0, cy - 12)
            val x1 = min(img.width, cx + 12)
            val y1 = min(img.height, cy + 12)
            var redPx = 0
            for (y in y0 until y1) {
                for (x in x0 until x1) {
                    val i = (y * img.width + x) * img.channels
                    val b = img.data[i].toInt() and 0xFF
                    val gg = img.data[i + 1].toInt() and 0xFF
                    val r = img.data[i + 2].toInt() and 0xFF
                    if (r > 160 && r - b > 100 && r - gg > 50) redPx++
                }
            }
            hits.add(FriendlyDirHit(k, Pair(cx, cy), redPx >= BattleLayout.FRIENDLY_DIR_RED_PX))
        }
        val res = if (hits.isEmpty()) null else hits.firstOrNull { it.isRed } ?: hits.first()
        dirCacheImg = img; dirCacheExact = ex; dirCacheVal = res
        return res
    }

    override fun skipPoint(img: Img): Pair<Int, Int>? {
        val ex = Ncc.exact
        if (img === skipCacheImg && ex == skipCacheExact) return skipCacheVal
        val l = BattleLayout.forWidth(img.width)
        val (score, bright, m) = locate(img, "skip_btn", l.shiftR(BattleLayout.SKIP_CORNER_REGION))
        val res = if (score < BattleLayout.SCREEN_THRESHOLD || bright <= BattleLayout.COVERED_BRIGHT) {
            null
        } else {
            val t = assets["skip_btn"]
            Pair(m.x + t.width / 2, m.y + t.height / 2)
        }
        skipCacheImg = img; skipCacheExact = ex; skipCacheVal = res
        return res
    }

    override fun tapClosePoint(img: Img): Pair<Int, Int>? {
        val l = BattleLayout.forWidth(img.width)
        val m = best(img, "tap_close", l.shiftC(BattleLayout.TAP_CLOSE_REGION))
        if (m.score < BattleLayout.SCREEN_THRESHOLD) return null
        val t = assets["tap_close"]
        return Pair(m.x + t.width / 2, m.y + t.height / 3)
    }

    fun autoOn(img: Img): Boolean {
        val l = BattleLayout.forWidth(img.width)
        return brightMatch(img, "auto_on", l.shiftR(BattleLayout.AUTO_REGION))
    }

    override fun storyTeamHasEmpty(img: Img): Boolean {
        val l = BattleLayout.forWidth(img.width)
        val r = l.shiftC(BattleLayout.STORY_TEAM_SLOTS_REGION)
        val x0 = max(0, r.x0)
        val y0 = max(0, r.y0)
        val x1 = min(img.width, r.x1)
        val y1 = min(img.height, r.y1)
        var yellow = 0
        for (y in y0 until y1) {
            for (x in x0 until x1) {
                val i = (y * img.width + x) * img.channels
                val b = img.data[i].toInt() and 0xFF
                val g = img.data[i + 1].toInt() and 0xFF
                val rCh = img.data[i + 2].toInt() and 0xFF
                if (rCh > 200 && g > 180 && rCh - b > 80 && g - b > 60) yellow++
            }
        }
        return yellow >= BattleLayout.STORY_TEAM_YELLOW_PX
    }

    fun noSupporter(img: Img): Boolean {
        val l = BattleLayout.forWidth(img.width)
        return brightMatch(img, "no_supporter", l.shiftR(BattleLayout.NO_SUPPORTER_REGION)) ||
            brightMatch(img, "no_supporter_allowed", l.shiftR(BattleLayout.NO_SUPPORTER_ALLOWED_REGION))
    }

    override fun autoCheck(img: Img): String {
        if (autoOn(img)) return "on"
        if (readyAutoPoint(img) != null) return "off"
        return if (noSupporter(img)) "no_supporter" else "off"
    }

    override fun readyAutoPoint(img: Img): Pair<Int, Int>? {
        val l = BattleLayout.forWidth(img.width)
        val (score, bright, m) = locate(img, "ready_auto_label", l.shiftR(BattleLayout.AUTO_REGION))
        if (score < BattleLayout.SCREEN_THRESHOLD || bright <= BattleLayout.COVERED_BRIGHT) return null
        val t = assets["ready_auto_label"]
        return Pair(m.x + BattleLayout.READY_AUTO_DX, m.y + t.height / 2)
    }

    override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? {
        val l = BattleLayout.forWidth(img.width)
        val (score, bright, m) = locate(img, "battle_auto_off", l.shiftR(BattleLayout.BATTLE_AUTO_REGION))
        if (score < BattleLayout.BATTLE_AUTO_THRESHOLD || bright <= BattleLayout.COVERED_BRIGHT) return null
        val t = assets["battle_auto_off"]
        return Pair(m.x + t.width / 2, m.y + t.height / 2)
    }

    override fun isEnergyPopup(img: Img): Boolean {
        val l = BattleLayout.forWidth(img.width)
        return best(img, "pe_subtitle", l.shiftC(BattleLayout.PE_SUBTITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
            best(img, "pe_buttons", l.shiftC(BattleLayout.PE_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
    }

    override fun energyPopup(img: Img): EnergyPopup {
        val l = BattleLayout.forWidth(img.width)
        return EnergyPopup(
            leifIcon = best(img, "pe_leif", l.shiftC(BattleLayout.PE_LEIF_REGION)).score,
            stoneIcon = best(img, "pe_stone", l.shiftC(BattleLayout.PE_STONE_REGION)).score,
            leifBorder = border(img, l.peLeifBox()),
            stoneBorder = border(img, l.peStoneBox()),
        )
    }

    override fun smallGray(img: Img): ShortArray {
        if (img.width < 240 || img.height < 135) return ShortArray(0)
        val small = Resize.areaU8(Gray.bgr2gray(img), 240, 135)
        return ShortArray(small.data.size) { (small.data[it].toInt() and 0xFF).toShort() }
    }

    override fun stageTitleGray(img: Img): ShortArray {
        val l = BattleLayout.forWidth(img.width)
        val r = l.shiftL(BattleLayout.STAGE_TITLE_REGION)
        val crop = img.crop(r.x0, r.y0, r.x1, r.y1)
        if (crop.width == 0 || crop.height == 0) return ShortArray(0)
        val g = Gray.bgr2gray(crop)
        return ShortArray(g.data.size) { (g.data[it].toInt() and 0xFF).toShort() }
    }

    override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double = ImgOps.meanAbsDiff(a, b)

    companion object {
        private val SCREEN_ORDER = listOf(
            BattleScreen.CONNECTION, BattleScreen.ENERGY_POPUP, BattleScreen.INVENTORY_FULL,
            BattleScreen.CONNECTION_UNLOCKED, BattleScreen.STORY_SKIP, BattleScreen.SKIP,
            BattleScreen.FRIEND, BattleScreen.CLEAR_PORTAL_POPUP, BattleScreen.TAP_CLOSE,
            BattleScreen.QUICK, BattleScreen.READY, BattleScreen.SUPPORTER,
            BattleScreen.STAGE, BattleScreen.RESULT, BattleScreen.TRY_AGAIN,
            BattleScreen.CLEAR, BattleScreen.CLEAR_PORTAL, BattleScreen.FRIENDLY_DIR,
        )
        /** `arb.py` `Vision.border`: min over 4 edges of the 10th percentile of max(min(G, R)) within ±6px. */
        fun border(img: Img, box: Rect): Double {
            val pad = 6
            val inset = 15
            val x0 = box.x0
            val y0 = box.y0
            val x1 = box.x1
            val y1 = box.y1
            val cn = img.channels
            fun minGR(x: Int, y: Int): Int {
                if (x < 0 || x >= img.width || y < 0 || y >= img.height) return 0
                val i = (y * img.width + x) * cn
                val g = img.data[i + 1].toInt() and 0xFF
                val r = img.data[i + 2].toInt() and 0xFF
                return min(g, r)
            }

            val top = DoubleArray(max(0, (x1 - inset) - (x0 + inset))) { dx ->
                val x = x0 + inset + dx
                var mx = 0
                for (y in max(0, y0 - pad) until min(img.height, y0 + pad)) mx = max(mx, minGR(x, y))
                mx.toDouble()
            }
            val bottom = DoubleArray(max(0, (x1 - inset) - (x0 + inset))) { dx ->
                val x = x0 + inset + dx
                var mx = 0
                for (y in max(0, y1 - pad) until min(img.height, y1 + pad)) mx = max(mx, minGR(x, y))
                mx.toDouble()
            }
            val left = DoubleArray(max(0, (y1 - inset) - (y0 + inset))) { dy ->
                val y = y0 + inset + dy
                var mx = 0
                for (x in max(0, x0 - pad) until min(img.width, x0 + pad)) mx = max(mx, minGR(x, y))
                mx.toDouble()
            }
            val right = DoubleArray(max(0, (y1 - inset) - (y0 + inset))) { dy ->
                val y = y0 + inset + dy
                var mx = 0
                for (x in max(0, x1 - pad) until min(img.width, x1 + pad)) mx = max(mx, minGR(x, y))
                mx.toDouble()
            }
            return minOf(percentile10(top), percentile10(bottom), percentile10(left), percentile10(right))
        }

        private fun percentile10(values: DoubleArray): Double {
            if (values.isEmpty()) return 0.0
            val sorted = values.sortedArray()
            val pos = 0.10 * (sorted.size - 1)
            val lo = floor(pos).toInt()
            val hi = min(sorted.size - 1, lo + 1)
            val frac = pos - lo
            return sorted[lo] + frac * (sorted[hi] - sorted[lo])
        }
    }
}
