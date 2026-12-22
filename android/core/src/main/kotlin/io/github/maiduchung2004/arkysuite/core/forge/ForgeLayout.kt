package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

class ForgeLayout private constructor(
    val baseW: Int, val tl: Int, val col: Int, val c: Int, val r: Int,
    val provisional: Boolean = false,
) {
    val baseH: Int = PC_H
    private val wide = baseW != PC_W

    private fun sh(x0: Int, y0: Int, x1: Int, y1: Int, dx: Int) = Rect(x0 + dx, y0, x1 + dx, y1)
    private fun p(x: Int, y: Int, dx: Int) = Pair(x + dx, y)
    private fun wideRect(x0: Int, y0: Int, x1: Int, y1: Int) = if (wide) Rect(0, y0, baseW, y1) else Rect(x0, y0, x1, y1)

    val TITLE_REGION = if (provisional) Rect(maxOf(0, 24 - LOCK_MARGIN), 0, 234 + c + LOCK_MARGIN, 50) else sh(24, 0, 234, 50, tl)
    val CRAFTING_LABEL_REGION = sh(213, 452, 333, 498, c)
    val UPGRADE_HEADER_REGION = wideRect(397, 193, 557, 239)
    val TAP_CLOSE_REGION = sh(377, 492, 587, PC_H, c)
    val STORAGE_TITLE_REGION = sh(417, 54, 542, 100, c)
    val SELL_ALL_REGION = sh(417, 442, 547, 493, c)
    val LEVELUP_TITLE_REGION = sh(377, 89, 587, 145, c)
    val CRAFTING_TITLE_REGION = sh(412, 104, 552, 145, c)
    val REQUEST_TAB_REGION = sh(298, 67, 468, 110, c)
    val REQUEST_FOOTER_REGION = sh(277, 408, 545, 467, c)
    val CHALLENGE_TITLE_REGION = sh(387, 104, 577, 145, c)
    val CHALLENGE_BTN_BAND = sh(398, 450, 562, 465, c)
    val CHALLENGE_BTN_TEXT = sh(437, 463, 523, 487, c)
    val FULL_BADGE_REGION = sh(636, 417, 766, 463, c)
    val STORAGE_COUNT_REGION = sh(633, 459, 729, 486, c)
    val FEVER_TEXT_REGION = sh(730, 475, 820, 518, c)
    val FEVER_GLOW = Rect(298 + c, 530, 616 + c, PC_H)
    val UPGRADE_BADGE_BOX = sh(50, 283, 81, 326, col)
    val UPGRADE_NEW_BOX = sh(12, 310, 38, 336, col)
    val REQUEST_DOT_BOX = sh(16, 390, 42, 414, col)
    val REQUEST_DOT_BAND = sh(99, 325, 863, 346, c)
    val REQUEST_DAILY_PATCH = sh(437, 85, 467, 94, c)
    val REQUEST_SPECIAL_PATCH = sh(641, 85, 666, 94, c)
    val REQUEST_COMPLETE_REGIONS: List<Rect> = listOf(0, 159, 317, 475).map { sh(135 + it, 253, 231 + it, 284, c) }
    val REQUEST_CARDS_REGION = sh(99, 160, 863, 415, c)
    val CHALLENGE_DOTS: List<Pair<Int, Int>> = listOf(452, 470, 489, 507).map { Pair(it + c, 114) }
    val RETRY_REGION = if (provisional) Rect(maxOf(0, 39 - LOCK_MARGIN), 442, 145 + 2 * c + LOCK_MARGIN, PC_H) else sh(39, 442, 145, PC_H, col)
    val RESULT_TITLE_REGION = sh(536, 114, 766, 199, c)
    val RETRY_ASK_REGION = sh(436, 214, 684, 274, c)
    val CHALLENGE_INTRO_REGION = sh(425, 245, 530, 330, c)
    val MISSION_CARD = sh(740, 55, 939, 129, r)
    val MISSION_RING_OUTER = sh(725, 42, 951, 141, r)
    val MISSION_RING_INNER = sh(732, 49, 944, 135, r)
    val PRICE_ROW_REGION = wideRect(0, 437, PC_W, 493)
    val PANEL_REGION = wideRect(0, 239, PC_W, 507)
    val STAMINA_REGION = sh(219, 323, 308, 413, c)
    val STORAGE_SETTLE = sh(189, 60, 775, 497, c)
    val STORAGE_COUNT_STRIP = sh(420, 94, 540, 122, c)
    val CHALLENGE_SETTLE = sh(388, 438, 576, 502, c)

    val STORAGE_TAP = p(668, 468, c)
    val SELL_ALL = p(PC_W / 2, 466, c)
    val UPGRADE_BTN = p(47, 338, col)
    val UPGRADE_CLOSE = p(646, 159, c)
    val CHALLENGE_LABEL = p(PC_W / 2, 98, c)
    val CHALLENGE_BTN = p(PC_W / 2, 474, c)
    val BACK_BTN = p(437, 390, c)
    val RETRY_BTN = p(526, 390, c)
    val RETRY_CONFIRM_BTN = p(560, 345, c)
    val CONFIRM_BTN = p(PC_W / 2, 388, c)
    val MISSION_TAP = p(838, 91, r)
    val REQUEST_BTN = p(54, 418, col)
    val FEVER_TAP = p(773, 483, c)
    val SCROLL_FROM = 795 + c
    val SCROLL_TO = 119 + c

    private fun tlZone(x0: Int, y0: Int, x1: Int, y1: Int) =
        if (provisional) Rect(x0 - LOCK_MARGIN, y0, x1 + c + LOCK_MARGIN, y1) else sh(x0, y0, x1, y1, tl)
    private fun edgeZone(x0: Int, y0: Int, x1: Int, y1: Int, dx: Int) =
        if (provisional) Rect(x0 - LOCK_MARGIN, y0, x1 + 2 * c + LOCK_MARGIN, y1) else sh(x0, y0, x1, y1, dx)

    val FORBIDDEN_ZONES: Map<String, Rect> = linkedMapOf(
        "back" to tlZone(0, 0, 45, 50),
        "help" to tlZone(210, 2, 257, 47),
        "mission" to edgeZone(730, 44, 955, 145, r),
        "exchange" to edgeZone(34, 452, 135, PC_H, col),
        "request" to edgeZone(9, 382, 90, 460, col),
        "skills" to edgeZone(860, 223, 931, 390, r),
        "strike" to edgeZone(826, 397, PC_W, PC_H, r),
        "popup_prev" to sh(84, 238, 145, 319, c),
        "popup_next" to sh(814, 238, 880, 319, c),
        "retry_popup" to sh(496, 358, 562, 428, c),
    )

    val UPGRADE_PANEL_X: Pair<Int, Int> = when {
        !wide -> Pair(0, baseW)
        provisional -> Pair(c + UPGRADE_PANEL_PC.first, c + UPGRADE_PANEL_PC.second)
        else -> Pair(maxOf(0, col + UPGRADE_PANEL_PC.first), minOf(baseW, r + UPGRADE_PANEL_PC.second))
    }

    val UPGRADE_PANEL_INNER_X: Pair<Int, Int> get() = if (wide) UPGRADE_PANEL_X else UPGRADE_PANEL_PC

    fun forbiddenZone(x: Double, y: Double, screen: ForgeScreen?, allow: Set<String> = emptySet()): String? {
        val names = if (screen == ForgeScreen.UPGRADE) UPGRADE_ZONES else FORBIDDEN_ZONES.keys
        for (name in names) {
            if (name in allow) continue
            if (FORBIDDEN_ZONES.getValue(name).contains(x, y)) return name
        }
        if (screen == ForgeScreen.UPGRADE && OUTSIDE_PANEL !in allow &&
            (x < UPGRADE_PANEL_X.first || x >= UPGRADE_PANEL_X.second)) return OUTSIDE_PANEL
        return null
    }

    fun tapBoxSafe(p: Pair<Int, Int>, spread: Pair<Int, Int>, screen: ForgeScreen): Boolean {
        val b = Rect(p.first - spread.first, p.second - spread.second, p.first + spread.first + 1, p.second + spread.second + 1)
        if (b.x0 < 0 || b.y0 < 0 || b.x1 > baseW || b.y1 > baseH) return false
        val names = if (screen == ForgeScreen.UPGRADE) UPGRADE_ZONES else FORBIDDEN_ZONES.keys
        if (names.any { FORBIDDEN_ZONES.getValue(it).intersects(b) }) return false
        return screen != ForgeScreen.UPGRADE || (b.x0 >= UPGRADE_PANEL_X.first && b.x1 <= UPGRADE_PANEL_X.second)
    }

    fun priceTapInPanel(ax: Int): Boolean {
        val sx = SPREAD.getValue("price").first
        val x = ax + PRICE_TAP_DX
        return x - sx >= UPGRADE_PANEL_X.first && x + sx < UPGRADE_PANEL_X.second
    }

    fun requestCardTap(dotX: Int): Pair<Int, Int> =
        Pair(minOf(dotX + REQUEST_CARD_DX, REQUEST_CARD_MAX_X + c), REQUEST_CARD_Y)

    fun cardRegion(x: Int): Rect = Rect(maxOf(0, x - CARD_HALF_W - 20), CARD_ROWS.first, minOf(baseW, x + CARD_HALF_W - 20), CARD_ROWS.second)

    fun cardStrips(ax: Int): List<Rect> = CARD_STRIPS.map { (x0, y0, x1, y1) -> Rect(maxOf(0, ax + x0), y0, minOf(baseW, ax + x1), y1) }

    val PANEL_SAFE_ZONE: Rect = panelSafeZone(baseW)

    override fun toString(): String =
        if (provisional) "ForgeLayout(baseW=$baseW, c=$c, provisional)" else "ForgeLayout(baseW=$baseW, tl=$tl, col=$col, c=$c, r=$r)"
    override fun equals(other: Any?): Boolean =
        other is ForgeLayout && other.baseW == baseW && other.tl == tl && other.col == col && other.c == c && other.r == r &&
            other.provisional == provisional
    override fun hashCode(): Int = (((((baseW * 31) + tl) * 31 + col) * 31 + c) * 31 + r) * 31 + provisional.hashCode()

    companion object {
        const val PC_W = ShopLayout.PC_W
        const val PC_H = ShopLayout.PC_H

        val PC = ForgeLayout(PC_W, 0, 0, 0, 0)

        fun of(baseW: Int, tl: Int, col: Int, r: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, tl, col, (baseW - PC_W) / 2, r)

        fun provisional(baseW: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, 0, 0, (baseW - PC_W) / 2, 0, provisional = true)

        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("IDLE_FORGE" to Anchor.LEFT)

        fun panelSafeZone(baseW: Int): Rect = Rect(8, 80, 179 + (baseW - PC_W) / 2, 151)

        val UPGRADE_ZONES = listOf("back", "help", "mission")
        const val OUTSIDE_PANEL = "outside_panel"
        val UPGRADE_PANEL_PC = Pair(18, 941)

        const val TITLE_X = 51
        const val UPGRADE_BUTTON_X = 18
        const val MISSION_WORD_X = 791
        const val CRAFTING_LABEL_X = 233
        const val LOCK_THRESHOLD = 0.75
        const val CRAFTING_TOL = 4
        const val TITLE_Y = 12
        const val UPGRADE_BUTTON_Y = 340
        const val MISSION_WORD_Y = 57
        const val LOCK_Y_TOL = 6
        const val LOCK_MARGIN = 16

        fun plausibleLock(w: Int, tl: Int, col: Int, r: Int, titleY: Int, buttonY: Int, missionY: Int): Boolean {
            val c = (w - PC_W) / 2
            val m = LOCK_MARGIN
            return kotlin.math.abs(titleY - TITLE_Y) <= LOCK_Y_TOL &&
                kotlin.math.abs(buttonY - UPGRADE_BUTTON_Y) <= LOCK_Y_TOL &&
                kotlin.math.abs(missionY - MISSION_WORD_Y) <= LOCK_Y_TOL &&
                tl in -m..c + m && col in -m..2 * c + m && r in -m..2 * c + m
        }

        const val FAILED_TITLE_X = 584
        const val SUCCESS_TITLE_X = 576
        const val TAP_CLOSE_X = 434
        const val POPUP_TOL = 6
        fun titleSearch(w: Int) = Rect(0, 0, (w * 0.4).toInt(), 60)
        fun upgradeButtonSearch(w: Int) = Rect(0, 248, (w * 0.3).toInt(), 418)
        fun missionWordSearch(w: Int) = Rect((w * 0.6).toInt(), 29, w, 100)
        fun craftingSearch(w: Int) = Rect(0, 452, w, 498)

        const val SCREEN_THRESHOLD = 0.75
        const val TITLE_THRESHOLD = 0.65
        const val COVERED_BRIGHT = 0.7
        const val ARROW_THRESHOLD = 0.65
        const val ARROW_ORANGE = 0.06
        const val ARROW_GREEN = 120
        const val PRICE_PEAK_GAP = 60
        const val PRICE_COIN_THRESHOLD = 0.80
        const val UPGRADE_LOCK_THRESHOLD = 0.80
        const val UPGRADE_COMPLETE_THRESHOLD = 0.70
        const val CARD_PITCH = 168.75
        val CARD_ANCHOR_DX: Map<String, Int> = mapOf("coin" to 0, "lock" to 2, "complete" to 75, "arrow" to 91)
        const val CARD_SLOT_TOL = 6
        val CARD_PILL = Pair(-16, 107)
        const val MIN_FULL_SLOTS = 3
        const val RETRY_ASK_THRESHOLD = 0.80
        const val FEVER_THRESHOLD = 0.88
        const val RETRY_THRESHOLD = 0.85
        const val INTRO_THRESHOLD = 0.75
        const val FULL_THRESHOLD = 0.80
        const val BADGE_MIN_PIXELS = 25
        const val REQUEST_DOT_MIN = 15
        const val REQUEST_DOT_WHITE = 5
        const val REQUEST_CARD_DOT_MIN = 20
        const val REQUEST_TAB_WARM_GAP = 6
        const val REQUEST_COMPLETE_THRESHOLD = 0.5
        const val REQUEST_CARD_DX = 22
        const val REQUEST_CARD_Y = 227
        const val REQUEST_CARD_MAX_X = 839
        const val GLOW_ORANGE = 0.20
        const val MISSION_GLOW = 0.17
        const val MISSION_CHANGED = 18.0
        const val BTN_LIT_MEAN = 140.0
        const val BTN_LIT_SAT = 45.0
        const val BTN_LIT_WHITE = 60
        const val BTN_OFF_MEAN = 175.0
        const val BTN_OFF_SAT = 30.0
        const val STAMINA_MIN = 150
        const val STAMINA_MAX = 850
        const val PANEL_STILL = 3.0
        const val CARD_CHANGED = 6.0
        const val STRIP_CHANGED = 1.5
        const val DOT_R = 3
        const val CARD_HALF_W = 80
        val CARD_ROWS = Pair(273, 497)
        val CARD_STRIPS: List<List<Int>> = listOf(listOf(-109, 455, -12, 487), listOf(-109, 418, -14, 448), listOf(-42, 306, -8, 330))
        const val PRICE_TAP_DX = -8
        const val PRICE_TAP_Y = 470
        const val SCROLL_Y = 398

        val SPREAD: Map<String, Pair<Int, Int>> = mapOf(
            "storage" to Pair(25, 5), "sell_all" to Pair(40, 8), "upgrade_btn" to Pair(8, 8),
            "close_upgrade" to Pair(10, 8), "challenge_label" to Pair(25, 5), "challenge_btn" to Pair(35, 6),
            "fever" to Pair(8, 8), "price" to Pair(6, 4), "tap_close" to Pair(20, 3), "back_btn" to Pair(10, 8),
            "confirm_btn" to Pair(12, 6), "mission" to Pair(30, 10), "request_btn" to Pair(8, 8),
            "retry_btn" to Pair(10, 8), "retry_confirm" to Pair(20, 6),
            "request_card" to Pair(20, 10),
        )
    }
}

enum class ForgeScreen(val id: String) {
    CONNECTION("connection"), STORAGE("storage"), LEVELUP("levelup"), CRAFTING("crafting"), REQUEST("request"),
    CHALLENGE("challenge"), CHALLENGE_FAILED("challenge_failed"), CHALLENGE_SUCCESS("challenge_success"),
    UPGRADE("upgrade"), MAIN("main"), CHALLENGE_RUN("challenge_run"), COVERED("covered"),
    CHALLENGE_INTRO("challenge_intro");

    val key: String get() = if (this == CHALLENGE_INTRO) CHALLENGE_RUN.key else "log_forge_scr_$id"

    companion object {
        val POPUPS = setOf(STORAGE, LEVELUP, CRAFTING, REQUEST, CHALLENGE)
        val RESULTS = setOf(CHALLENGE_FAILED, CHALLENGE_SUCCESS)
        val RUNNING = setOf(CHALLENGE_INTRO, CHALLENGE_RUN)
        val SURE = POPUPS + RESULTS + setOf(UPGRADE, MAIN, CHALLENGE_RUN)
        fun keyOf(s: ForgeScreen?): String = s?.key ?: "log_forge_scr_unknown"
    }
}
