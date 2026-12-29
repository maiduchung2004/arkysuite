package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.WhiteIcon
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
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
    fun battleAutoOffPoint(img: Img): Pair<Int, Int>?

    /** What the last [battleAutoOffPoint] saw, for the log. */
    val battleAutoSeen: String get() = ""
    fun storyTeamHasEmpty(img: Img): Boolean
    fun energyPopupState(img: Img): BattleScreen?
    fun energyPopup(img: Img): EnergyPopup
    fun ownedLeif(img: Img): ShortArray
    fun isConnectionError(img: Img): Boolean
    fun skipPoint(img: Img): Pair<Int, Int>?
    fun skipTutorialPoint(img: Img): Pair<Int, Int>?
    fun quickMenuClosePoint(img: Img): Pair<Int, Int>?
    fun tapClosePoint(img: Img): Pair<Int, Int>?
    fun friendlyDir(img: Img): FriendlyDirHit?
    fun smallGray(img: Img): ShortArray
    fun stageTitleGray(img: Img): ShortArray
    fun stageClearedScore(img: Img): Double
    fun stageBelowScore(img: Img): Double
    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double
}

class RealBattleVision(val assets: BattleAssets) : BattleVision {
    private inner class Mark(img: Img, name: String, region: Rect) {
        private val template = assets[name]
        private val match =
            Ncc.best(img, template, region, floor = BattleLayout.SCREEN_THRESHOLD, greyFirst = name == "tap_close")
        val score: Double get() = match.score
        val bright: Double by lazy {
            if (name == "start_quest_btn") {
                val x0 = max(0, match.x)
                val y0 = max(0, match.y)
                val x1 = min(img.width, match.x + template.width)
                val y1 = min(img.height, match.y + template.height)
                var sumG = 0L
                var sumR = 0L
                var n = 0
                for (y in y0 until y1) {
                    for (x in x0 until x1) {
                        val i = (y * img.width + x) * img.channels
                        sumG += img.data[i + 1].toInt() and 0xFF
                        sumR += img.data[i + 2].toInt() and 0xFF
                        n++
                    }
                }
                if (n > 0 && sumG > sumR) {
                    return@lazy (sumG.toDouble() / n) / max(1.0, startQuestGreenMean)
                }
            }
            ImgOps.meanInRect(img, match.x, match.y, match.x + template.width, match.y + template.height) / max(1.0, tmean(name))
        }

        fun point(downPart: Int): Pair<Int, Int> = Pair(match.x + template.width / 2, match.y + template.height / downPart)
    }

    private inner class Looked(val img: Img, val exact: Boolean) {
        val marks = ConcurrentHashMap<Pair<String, Rect>, Mark>()
        val screen: BattleScreen? by lazy { judge(img) }
        val friendlyDir: FriendlyDirHit? by lazy { findFriendlyDir(img) }
    }

    @Volatile
    private var last: Looked? = null

    private val tmplMean = HashMap<String, Double>()
    private val startQuestGreenMean: Double by lazy {
        val tpl = assets["start_quest_btn"]
        val n = tpl.width * tpl.height
        var sumG = 0L
        for (i in 0 until n) sumG += tpl.data[i * tpl.channels + 1].toInt() and 0xFF
        if (n > 0) sumG.toDouble() / n else 1.0
    }
    private val battleAutoIcon by lazy { WhiteIcon(assets["battle_auto_off"]) }

    private fun tmean(name: String): Double = synchronized(tmplMean) {
        tmplMean.getOrPut(name) { assets[name].mean() }
    }

    private fun looked(img: Img): Looked {
        val exact = Ncc.exact
        last?.let { if (it.img === img && it.exact == exact) return it }
        return Looked(img, exact).also { last = it }
    }

    private fun best(img: Img, name: String, region: Rect): Mark =
        looked(img).marks.getOrPut(Pair(name, region)) { Mark(img, name, region) }

    private fun brightMatch(img: Img, name: String, region: Rect): Boolean {
        val m = best(img, name, region)
        return m.score >= BattleLayout.SCREEN_THRESHOLD && m.bright > BattleLayout.COVERED_BRIGHT
    }

    override fun isConnectionError(img: Img): Boolean {
        val dxC = if (img.width > BattleLayout.PC_W) BattleLayout.forWidth(img.width).dxC else 0
        return ColorChecks.connectionBand(img, ShopLayout.PC, dxC) &&
            ColorChecks.connectionPlain(img, ShopLayout.PC, dxC)
    }

    override fun readyState(img: Img): String? {
        val l = BattleLayout.forWidth(img.width)
        val title = best(img, "ready_title", l.shiftL(BattleLayout.READY_TITLE_REGION))
        if (title.score < BattleLayout.SCREEN_THRESHOLD) return null
        val startReg = l.shiftR(BattleLayout.START_REGION)
        val start = best(img, "start_btn", startReg).takeIf { it.score >= BattleLayout.SCREEN_THRESHOLD }
            ?: best(img, "start_quest_btn", startReg)
        if (start.score < BattleLayout.SCREEN_THRESHOLD) return null
        return if (min(title.bright, start.bright) > BattleLayout.COVERED_BRIGHT) "ready" else "covered"
    }

    override fun screen(img: Img): BattleScreen? = looked(img).screen

    private fun judge(img: Img): BattleScreen? {
        val l = BattleLayout.forWidth(img.width)
        if (isConnectionError(img)) return BattleScreen.CONNECTION
        energyPopupState(img)?.let { return it }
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
        if (skipTutorialPoint(img) != null) return BattleScreen.SKIP_TUTORIAL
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
        if (best(img, "rank_up", l.shiftC(BattleLayout.RANK_UP_REGION)).score >= BattleLayout.SCREEN_THRESHOLD) {
            return BattleScreen.RANK_UP
        }
        if (quickMenuClosePoint(img) != null &&
            brightMatch(img, "quick_menu_mark", l.shiftR(BattleLayout.QUICK_MENU_MARK_REGION))) {
            return BattleScreen.QUICK_MENU
        }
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
        BattleScreen.ENERGY_POPUP -> energyPopupState(img) != null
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
        BattleScreen.SKIP_TUTORIAL -> skipTutorialPoint(img) != null
        BattleScreen.FRIEND ->
            best(img, "friend_title", l.shiftC(BattleLayout.FRIEND_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "friend_text", l.shiftC(BattleLayout.FRIEND_TEXT_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "friend_buttons", l.shiftC(BattleLayout.FRIEND_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.CLEAR_PORTAL_POPUP ->
            best(img, "clear_portal_title", l.shiftC(BattleLayout.CLEAR_PORTAL_TITLE_REGION)).score >= BattleLayout.SCREEN_THRESHOLD &&
                best(img, "clear_portal_buttons", l.shiftC(BattleLayout.CLEAR_PORTAL_BUTTONS_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.TAP_CLOSE -> tapClosePoint(img) != null
        BattleScreen.RANK_UP ->
            best(img, "rank_up", l.shiftC(BattleLayout.RANK_UP_REGION)).score >= BattleLayout.SCREEN_THRESHOLD
        BattleScreen.QUICK_MENU -> quickMenuClosePoint(img) != null &&
            brightMatch(img, "quick_menu_mark", l.shiftR(BattleLayout.QUICK_MENU_MARK_REGION))
        BattleScreen.QUICK -> {
            val quickReg = l.shiftR(BattleLayout.QUICK_REGION)
            brightMatch(img, "quick_btn", quickReg) && brightMatch(img, "quick_toggle_on", quickReg)
        }
        BattleScreen.READY -> readyState(img) == "ready" &&
            !brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))
        BattleScreen.STORY_TEAM -> readyState(img) != null &&
            brightMatch(img, "story_team_badge", l.shiftL(BattleLayout.STORY_TEAM_REGION))
        BattleScreen.COVERED -> screen(img) == state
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
        if (state == BattleScreen.COVERED) return matchOnly(img, l, state)
        if (state == BattleScreen.ENERGY_POPUP) return energyPopupState(img) == state && !isConnectionError(img)
        if (!matchOnly(img, l, state)) return false
        val rank = when (state) {
            BattleScreen.STORY_TEAM -> SCREEN_ORDER.indexOf(BattleScreen.READY)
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

    override fun friendlyDir(img: Img): FriendlyDirHit? = looked(img).friendlyDir

    private fun findFriendlyDir(img: Img): FriendlyDirHit? {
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
        return hits.firstOrNull { it.isRed } ?: hits.firstOrNull()
    }

    override fun skipPoint(img: Img): Pair<Int, Int>? {
        val region = BattleLayout.forWidth(img.width).shiftR(BattleLayout.SKIP_CORNER_REGION)
        return if (brightMatch(img, "skip_btn", region)) best(img, "skip_btn", region).point(downPart = 2) else null
    }

    override fun skipTutorialPoint(img: Img): Pair<Int, Int>? {
        val region = BattleLayout.forWidth(img.width).shiftR(BattleLayout.SKIP_TUTORIAL_REGION)
        return if (brightMatch(img, "skip_tutorial", region)) best(img, "skip_tutorial", region).point(downPart = 2) else null
    }

    override fun quickMenuClosePoint(img: Img): Pair<Int, Int>? {
        val region = BattleLayout.forWidth(img.width).shiftR(BattleLayout.QUICK_MENU_CLOSE_REGION)
        return if (brightMatch(img, "quick_menu_close", region)) best(img, "quick_menu_close", region).point(downPart = 2) else null
    }

    override fun tapClosePoint(img: Img): Pair<Int, Int>? {
        val l = BattleLayout.forWidth(img.width)
        val m = best(img, "tap_close", l.shiftC(BattleLayout.TAP_CLOSE_REGION))
        return if (m.score >= BattleLayout.SCREEN_THRESHOLD) m.point(downPart = 2) else null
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

    @Volatile
    private var battleAutoIconSeen: WhiteIcon.Look? = null

    override val battleAutoSeen: String get() = battleAutoIconSeen?.let {
        String.format(
            Locale.ROOT, "score=%.2f limit=%.2f white=%.2f limit=%.2f",
            it.score, BattleLayout.BATTLE_AUTO_THRESHOLD, it.white, BattleLayout.BATTLE_AUTO_WHITE,
        )
    }.orEmpty()

    /** The best scores of the marks [screen] looks for. Slow: only when a run has already failed. */
    fun bestScores(img: Img, count: Int = 5): String {
        screen(img)
        return looked(img).marks.entries.sortedByDescending { it.value.score }.take(count)
            .joinToString(" ") { String.format(Locale.ROOT, "%s=%.2f/b%.2f", it.key.first, it.value.score, it.value.bright) }
    }

    override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? {
        val l = BattleLayout.forWidth(img.width)
        val icon = battleAutoIcon.find(img, l.shiftR(BattleLayout.BATTLE_AUTO_REGION)).also { battleAutoIconSeen = it }
        return icon.center.takeIf { icon.score >= BattleLayout.BATTLE_AUTO_THRESHOLD && icon.white > BattleLayout.BATTLE_AUTO_WHITE }
    }

    override fun energyPopupState(img: Img): BattleScreen? {
        val l = BattleLayout.forWidth(img.width)
        val subtitle = best(img, "pe_subtitle", l.shiftC(BattleLayout.PE_SUBTITLE_REGION))
        if (subtitle.score < BattleLayout.SCREEN_THRESHOLD) return null
        val buttons = best(img, "pe_buttons", l.shiftC(BattleLayout.PE_BUTTONS_REGION))
        if (buttons.score < BattleLayout.SCREEN_THRESHOLD) return null
        val isBright = min(subtitle.bright, buttons.bright) > BattleLayout.COVERED_BRIGHT
        return if (isBright) BattleScreen.ENERGY_POPUP else BattleScreen.COVERED
    }

    override fun ownedLeif(img: Img): ShortArray =
        grayCrop(img, BattleLayout.forWidth(img.width).shiftC(BattleLayout.PE_LEIF_OWNED))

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
        return grayCrop(img, BattleLayout.forWidth(img.width).shiftL(BattleLayout.STAGE_TITLE_REGION))
    }

    override fun stageClearedScore(img: Img): Double {
        return best(img, "stage_cleared", BattleLayout.forWidth(img.width).shiftL(BattleLayout.STAGE_CLEARED_REGION)).score
    }

    override fun stageBelowScore(img: Img): Double {
        val w = img.width
        val h = img.height
        val cn = img.channels
        val d = img.data
        val dxL = BattleLayout.forWidth(w).dxL
        val pts = BattleLayout.STAGE_BELOW_RING_PTS
        var best = 0.0
        for (cx in BattleLayout.STAGE_BELOW_CENTERS_X) {
            val x = dxL + cx
            if (x - 21 < 0 || x + 21 >= w) continue
            for (cy in BattleLayout.STAGE_BELOW_CENTERS_Y) {
                if (cy - 21 < 0 || cy + 21 >= h) continue
                var total = 0
                var k = 0
                while (k < pts.size) {
                    val i1 = ((cy + pts[k + 1]) * w + (x + pts[k])) * cn
                    val i2 = ((cy + pts[k + 3]) * w + (x + pts[k + 2])) * cn
                    total += abs((d[i2].toInt() and 0xFF) - (d[i1].toInt() and 0xFF)) +
                        abs((d[i2 + 1].toInt() and 0xFF) - (d[i1 + 1].toInt() and 0xFF)) +
                        abs((d[i2 + 2].toInt() and 0xFF) - (d[i1 + 2].toInt() and 0xFF))
                    k += 4
                }
                val score = total / 108.0
                if (score > best) best = score
            }
        }
        return best
    }

    private fun grayCrop(img: Img, r: Rect): ShortArray {
        val crop = img.crop(r.x0, r.y0, r.x1, r.y1)
        if (crop.width == 0 || crop.height == 0) return ShortArray(0)
        val g = Gray.bgr2gray(crop)
        return ShortArray(g.data.size) { (g.data[it].toInt() and 0xFF).toShort() }
    }

    override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double = ImgOps.meanAbsDiff(a, b)

    companion object {
        private val SCREEN_ORDER = listOf(
            BattleScreen.CONNECTION, BattleScreen.ENERGY_POPUP, BattleScreen.INVENTORY_FULL,
            BattleScreen.CONNECTION_UNLOCKED, BattleScreen.STORY_SKIP, BattleScreen.SKIP, BattleScreen.SKIP_TUTORIAL,
            BattleScreen.FRIEND, BattleScreen.CLEAR_PORTAL_POPUP, BattleScreen.TAP_CLOSE, BattleScreen.RANK_UP,
            BattleScreen.QUICK_MENU, BattleScreen.QUICK, BattleScreen.READY, BattleScreen.SUPPORTER,
            BattleScreen.STAGE, BattleScreen.RESULT, BattleScreen.TRY_AGAIN,
            BattleScreen.CLEAR, BattleScreen.CLEAR_PORTAL, BattleScreen.FRIENDLY_DIR,
        )
        fun isSameNumber(a: ShortArray, b: ShortArray): Boolean =
            a.size == b.size && a.indices.count { abs(a[it] - b[it]) > BattleLayout.OWNED_CHANGED_LEVEL } < BattleLayout.OWNED_CHANGED_PX

        fun stageChangedPx(a: ShortArray, b: ShortArray): Int =
            if (a.size == b.size) a.indices.count { abs(a[it] - b[it]) > BattleLayout.STAGE_CHANGED_LEVEL } else 0

        fun isStageChanged(a: ShortArray, b: ShortArray, diff: Double): Boolean =
            diff > BattleLayout.STAGE_CHANGED_DIFF || stageChangedPx(a, b) >= BattleLayout.STAGE_CHANGED_PX

        fun isStageCleared(score: Double): Boolean = score >= BattleLayout.SCREEN_THRESHOLD

        fun hasStageBelow(score: Double): Boolean = score >= BattleLayout.STAGE_BELOW_THRESHOLD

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
