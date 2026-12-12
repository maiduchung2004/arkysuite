package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect

/**
 * Every forge.py constant (idle-forge/forge.py 48-125, base frame 966 x 543) for one base width.
 *
 * The phone UI is the PC UI spread over a wider frame: each element moves right by the offset of its group
 * (android-idle-forge spec section 2):
 *  - [tl] top-left: title, back arrow, "?" (and the event timer);
 *  - [col] left column: Upgrade button and its orange badge, Request and its orange dot, Exchange, the run-screen Retry
 *    button;
 *  - [c] centre = (baseW - 966) / 2: popups (also the Request cards and their dots), Challenge label and dots, stamina
 *    ring, storage, FEVER, Crafting Info;
 *  - [r] right: Mission card, skill circles, Strike / Auto Forging.
 * WIDE regions (the Upgrade header search band, the price row, the card panel) span the whole width when baseW > 966.
 * On a 966-wide frame every offset is 0 and every value is exactly forge.py's ([PC]).
 *
 * Build it with [of] (offsets from [ForgeVision.lock]); [PC] is the 16:9 layout. Before the lock, [provisional] gives a
 * layout that knows only c (popups, the Challenge result popups and the Upgrade panel can be read and closed, their
 * taps are all centre-group points), whose title and Retry search regions span every plausible lock (the screen can
 * be told) and whose no-tap areas cover every plausible lock.
 */
class ForgeLayout private constructor(
    val baseW: Int, val tl: Int, val col: Int, val c: Int, val r: Int,
    /** Made by [provisional]: tl, col and r are not known (0 here), so only the centre-group regions and taps mean
     *  something; [TITLE_REGION], [RETRY_REGION] and each tl / col / r no-tap area span every offset [plausibleLock]
     *  accepts. */
    val provisional: Boolean = false,
) {
    val baseH: Int = PC_H
    private val wide = baseW != PC_W

    private fun sh(x0: Int, y0: Int, x1: Int, y1: Int, dx: Int) = Rect(x0 + dx, y0, x1 + dx, y1)
    private fun p(x: Int, y: Int, dx: Int) = Pair(x + dx, y)
    private fun wideRect(x0: Int, y0: Int, x1: Int, y1: Int) = if (wide) Rect(0, y0, baseW, y1) else Rect(x0, y0, x1, y1)

    // ------------------------------------------------------------------ regions vision reads
    /** On a [provisional] layout widened over every tl [plausibleLock] accepts (like the tl no-tap areas), so the
     *  screen can be told before the lock. */
    val TITLE_REGION = if (provisional) Rect(maxOf(0, 25 - LOCK_MARGIN), 0, 235 + c + LOCK_MARGIN, 50) else sh(25, 0, 235, 50, tl)
    val CRAFTING_LABEL_REGION = sh(215, 455, 335, 500, c)
    val UPGRADE_HEADER_REGION = wideRect(400, 195, 560, 240)
    val TAP_CLOSE_REGION = sh(380, 495, 590, 543, c)
    val STORAGE_TITLE_REGION = sh(420, 55, 545, 100, c)
    val SELL_ALL_REGION = sh(420, 445, 550, 495, c)
    val LEVELUP_TITLE_REGION = sh(380, 90, 590, 145, c)
    val CRAFTING_TITLE_REGION = sh(415, 105, 555, 145, c)
    val REQUEST_TAB_REGION = sh(300, 68, 470, 110, c)
    val CHALLENGE_TITLE_REGION = sh(390, 105, 580, 145, c)
    val CHALLENGE_BTN_BAND = sh(400, 452, 566, 468, c)
    val CHALLENGE_BTN_TEXT = sh(440, 466, 526, 490, c)
    val FULL_BADGE_REGION = sh(640, 420, 770, 465, c)
    /** The storage line "N/cap" under the storage box ([StorageCount]), right-aligned at 725. Left edge 638 (the storage
     *  icon ends at 635): the longest line, "1080/1370", starts at 642 and its first window needs 4 px more on the left. */
    val STORAGE_COUNT_REGION = sh(638, 458, 733, 486, c)
    val FEVER_TEXT_REGION = sh(735, 478, 825, 520, c)
    /** FEVER_GLOW_X x FEVER_GLOW_ROWS: the orange fire along the bottom while Fever runs. */
    val FEVER_GLOW = Rect(300 + c, 533, 620 + c, 543)
    val UPGRADE_BADGE_BOX = sh(50, 285, 82, 328, col)
    /** The orange dot on the Request button while a finished Request can be claimed. */
    val REQUEST_DOT_BOX = sh(16, 392, 42, 416, col)
    /** The band of the Request popup (Daily Delivery) where a finished card shows an orange dot at the top-left of its
     *  reward icon (the list may be scrolled sideways, so the dots are searched along the whole band). */
    val REQUEST_DOT_BAND = sh(100, 327, 868, 348, c)
    /** Background patches right of the tab labels of the Request popup: the selected tab is neutral white, the other one
     *  beige (red above blue). Measured 12/12 with Daily Delivery selected: R-B 0-2 on Daily, 14 on Special. */
    val REQUEST_DAILY_PATCH = sh(440, 85, 470, 95, c)
    val REQUEST_SPECIAL_PATCH = sh(645, 85, 670, 95, c)
    val CHALLENGE_DOTS: List<Pair<Int, Int>> = listOf(455, 473, 492, 510).map { Pair(it + c, 115) }
    /** On a [provisional] layout widened over every col [plausibleLock] accepts, so a Challenge in progress is seen
     *  before the lock. */
    val RETRY_REGION = if (provisional) Rect(maxOf(0, 40 - LOCK_MARGIN), 445, 145 + 2 * c + LOCK_MARGIN, 543) else sh(40, 445, 145, 543, col)
    val RESULT_TITLE_REGION = sh(540, 115, 770, 200, c)
    val MISSION_CARD = sh(745, 55, 945, 130, r)
    val MISSION_RING_OUTER = sh(730, 42, 957, 142, r)
    val MISSION_RING_INNER = sh(737, 49, 950, 135, r)
    val PRICE_ROW_REGION = wideRect(0, 440, 966, 495)
    val PANEL_REGION = wideRect(0, 240, 966, 510)
    val STAMINA_REGION = sh(220, 325, 310, 415, c)
    /** forge.py sell(): settle region of the Storage popup (items appear after the popup opens). */
    val STORAGE_SETTLE = sh(190, 60, 780, 500, c)
    /** forge.py challenge(): settle region around the popup's Challenge button. */
    val CHALLENGE_SETTLE = sh(390, 440, 580, 505, c)

    // ------------------------------------------------------------------ tap points
    val STORAGE_TAP = p(672, 471, c)
    val SELL_ALL = p(483, 469, c)
    val UPGRADE_BTN = p(47, 340, col)
    val UPGRADE_CLOSE = p(650, 160, c)
    val CHALLENGE_LABEL = p(483, 99, c)
    val CHALLENGE_BTN = p(483, 477, c)
    val BACK_BTN = p(440, 392, c)
    val CONFIRM_BTN = p(483, 390, c)
    val MISSION_TAP = p(843, 92, r)
    /** The Request button: inside the 'request' no-tap area, allowed only for this one tap. */
    val REQUEST_BTN = p(54, 420, col)
    val FEVER_TAP = p(778, 486, c)
    val SCROLL_FROM = 800 + c
    val SCROLL_TO = 120 + c

    /** A no-tap area of the tl group ([edgeZone]: col and r): shifted by the locked offset, or on a [provisional]
     *  layout widened over every offset [plausibleLock] accepts (tl in [-LOCK_MARGIN, c + LOCK_MARGIN], col and r in
     *  [-LOCK_MARGIN, 2c + LOCK_MARGIN]). */
    private fun tlZone(x0: Int, y0: Int, x1: Int, y1: Int) =
        if (provisional) Rect(x0 - LOCK_MARGIN, y0, x1 + c + LOCK_MARGIN, y1) else sh(x0, y0, x1, y1, tl)
    private fun edgeZone(x0: Int, y0: Int, x1: Int, y1: Int, dx: Int) =
        if (provisional) Rect(x0 - LOCK_MARGIN, y0, x1 + 2 * c + LOCK_MARGIN, y1) else sh(x0, y0, x1, y1, dx)

    /** No-tap areas (forge.py FORBIDDEN_ZONES), by name. Every tap is checked against them after its jitter. */
    val FORBIDDEN_ZONES: Map<String, Rect> = linkedMapOf(
        "back" to tlZone(0, 0, 45, 50),
        "help" to tlZone(212, 3, 258, 47),
        "mission" to edgeZone(735, 45, 960, 145, r),
        "exchange" to edgeZone(35, 455, 135, 543, col),
        "request" to edgeZone(10, 385, 90, 462, col),
        "skills" to edgeZone(866, 225, 936, 392, r),
        "strike" to edgeZone(832, 400, 966, 543, r),
        "popup_prev" to sh(85, 240, 145, 320, c),
        "popup_next" to sh(820, 240, 885, 320, c),
        "retry_popup" to sh(500, 360, 565, 430, c),
    )

    /** x span [first, second) of the Upgrade panel. On a wide frame the panel does not cover the whole width (phone:
     *  x 70..1180 at c = 120), so the strips left and right of it (where the skill circles and the Strike / Auto
     *  Forging button may show) are not part of it; on a 966-wide frame it is the whole width (forge.py). */
    val UPGRADE_PANEL_X: Pair<Int, Int> =
        if (wide) Pair(maxOf(0, c + UPGRADE_PANEL_DX0), minOf(baseW, c + UPGRADE_PANEL_DX1)) else Pair(0, baseW)

    /** forge.forbidden_zone: the name of the no-tap area holding (x, y) on [screen] (only back / help / mission
     *  while the Upgrade panel is open, plus everything outside the panel's x span on a wide frame), or null when
     *  the tap is allowed. [allow] = areas this tap may hit. */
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

    /** The tap at [p] with any random offset up to [spread] stays inside the frame and outside every no-tap area of
     *  [screen] (on a [provisional] layout: whatever the lock turns out to be). */
    fun tapBoxSafe(p: Pair<Int, Int>, spread: Pair<Int, Int>, screen: ForgeScreen): Boolean {
        val b = Rect(p.first - spread.first, p.second - spread.second, p.first + spread.first + 1, p.second + spread.second + 1)
        if (b.x0 < 0 || b.y0 < 0 || b.x1 > baseW || b.y1 > baseH) return false
        val names = if (screen == ForgeScreen.UPGRADE) UPGRADE_ZONES else FORBIDDEN_ZONES.keys
        if (names.any { FORBIDDEN_ZONES.getValue(it).intersects(b) }) return false
        return screen != ForgeScreen.UPGRADE || (b.x0 >= UPGRADE_PANEL_X.first && b.x1 <= UPGRADE_PANEL_X.second)
    }

    /** The price tap of the card whose arrow is at [ax], with its largest random offset, stays inside the Upgrade
     *  panel's x span (and so inside the frame): a card cut by the panel edge, or an orange shape outside the panel,
     *  is never tapped. */
    fun priceTapInPanel(ax: Int): Boolean {
        val sx = SPREAD.getValue("price").first
        val x = ax + PRICE_TAP_DX
        return x - sx >= UPGRADE_PANEL_X.first && x + sx < UPGRADE_PANEL_X.second
    }

    /** The claim tap on the Request card whose reward dot is at x [dotX]: the item picture of that card, its x clamped
     *  so that the tap box with its largest random offset stays left of the skill circles and the "<" / ">" areas. */
    fun requestCardTap(dotX: Int): Pair<Int, Int> =
        Pair(minOf(dotX + REQUEST_CARD_DX, REQUEST_CARD_MAX_X + c), REQUEST_CARD_Y)

    /** forge.card_region: the card whose price button is at x (clamped to the frame width). */
    fun cardRegion(x: Int): Rect = Rect(maxOf(0, x - CARD_HALF_W - 20), CARD_ROWS.first, minOf(baseW, x + CARD_HALF_W - 20), CARD_ROWS.second)

    /** forge.card_changed strips (price, stats, "+N" badge) of the card whose arrow is at [ax], clamped. */
    fun cardStrips(ax: Int): List<Rect> = CARD_STRIPS.map { (x0, y0, x1, y1) -> Rect(maxOf(0, ax + x0), y0, minOf(baseW, ax + x1), y1) }

    /** Where the floating panel may sit during a Forge run: see [panelSafeZone]. */
    val PANEL_SAFE_ZONE: Rect = panelSafeZone(baseW)

    override fun toString(): String =
        if (provisional) "ForgeLayout(baseW=$baseW, c=$c, provisional)" else "ForgeLayout(baseW=$baseW, tl=$tl, col=$col, c=$c, r=$r)"
    override fun equals(other: Any?): Boolean =
        other is ForgeLayout && other.baseW == baseW && other.tl == tl && other.col == col && other.c == c && other.r == r &&
            other.provisional == provisional
    override fun hashCode(): Int = (((((baseW * 31) + tl) * 31 + col) * 31 + c) * 31 + r) * 31 + provisional.hashCode()

    companion object {
        const val PC_W = 966
        const val PC_H = 543

        /** The 16:9 layout: forge.py's values unchanged. */
        val PC = ForgeLayout(PC_W, 0, 0, 0, 0)

        /** A layout for base width [baseW] with the locked offsets. On a 966-wide frame the offsets are ignored and
         *  [PC] comes back (spec section 2: on 16:9 frames all offsets are 0). [c] is always (baseW - 966) / 2. */
        fun of(baseW: Int, tl: Int, col: Int, r: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, tl, col, (baseW - PC_W) / 2, r)

        /** Before the lock on a frame [baseW] wide: only c = (baseW - 966) / 2 is known, which is all a "Tap to
         *  close." popup, a Challenge result popup (Back / Confirm) and the Upgrade panel (UPGRADE_CLOSE) need; the
         *  title / Retry search regions and the tl / col / r no-tap areas cover every plausible lock (see
         *  [provisional]). [PC] on a 966-wide frame (it always locks at once). */
        fun provisional(baseW: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, 0, 0, (baseW - PC_W) / 2, 0, provisional = true)

        /** Pass these to GeometryDetector.detect for Idle Forge: any non-CENTER anchor makes a frame wider than 16:9
         *  come back full width with baseW' = round(w * 543 / h) (Secret Shop passes nothing and keeps the centre
         *  16:9 crop). */
        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("IDLE_FORGE" to Anchor.LEFT)

        /**
         * The panel's place during a Forge run, in base px, for a frame [baseW] wide: the left art between the event
         * timer and the Upgrade button, above the connection-band rows (y 152) and the Upgrade panel (y 195), left of
         * every popup: x 8 .. 180 + (baseW - 966) / 2, y 80 .. 152 (half-open). It depends on baseW only, so :app can
         * place the panel before the offsets are locked; ForgeLayoutSafetyTest proves that no region read, compared
         * or tapped on any screen meets it.
         */
        fun panelSafeZone(baseW: Int): Rect = Rect(8, 80, 180 + (baseW - PC_W) / 2, 152)

        /** While the Upgrade panel is open only these areas are still visible above it (forge.py UPGRADE_ZONES). */
        val UPGRADE_ZONES = listOf("back", "help", "mission")
        /** Zone name of a tap outside the Upgrade panel's x span on a wide frame (see [UPGRADE_PANEL_X]). */
        const val OUTSIDE_PANEL = "outside_panel"
        /** Upgrade panel x span relative to c on wide frames (measured on the phone: x 70..1180 at c = 120). */
        const val UPGRADE_PANEL_DX0 = -50
        const val UPGRADE_PANEL_DX1 = 1060

        // ---------------------------------------------------------- lock (spec section 2)
        /** Template x of each lock template on the PC basis frame calib/user/u17.png. */
        const val TITLE_X = 52
        const val UPGRADE_BUTTON_X = 18
        const val MISSION_WORD_X = 796
        const val CRAFTING_LABEL_X = 235
        const val LOCK_THRESHOLD = 0.75
        /** crafting_label must be within this many px of 235 + C, else the screen shape is not supported. */
        const val CRAFTING_TOL = 4
        /** Template y of each lock template on u17 (the same on the phone frames); a match more than [LOCK_Y_TOL] px
         *  away is another shape, not the template. */
        const val TITLE_Y = 12
        const val UPGRADE_BUTTON_Y = 342
        const val MISSION_WORD_Y = 57
        const val LOCK_Y_TOL = 6
        /** Plausible offsets: tl in [-LOCK_MARGIN, c + LOCK_MARGIN], col and r in [-LOCK_MARGIN, 2c + LOCK_MARGIN]
         *  (on the phone: tl 7, col 53, r 234 at c = 120). Outside that the screen is not supported. */
        const val LOCK_MARGIN = 16

        /** The lock matches on a frame [w] wide give plausible offsets ([LOCK_MARGIN]) on the right rows
         *  ([LOCK_Y_TOL]); [titleY], [buttonY], [missionY] are the y of the title, upgrade_button, mission_word matches. */
        fun plausibleLock(w: Int, tl: Int, col: Int, r: Int, titleY: Int, buttonY: Int, missionY: Int): Boolean {
            val c = (w - PC_W) / 2
            val m = LOCK_MARGIN
            return kotlin.math.abs(titleY - TITLE_Y) <= LOCK_Y_TOL &&
                kotlin.math.abs(buttonY - UPGRADE_BUTTON_Y) <= LOCK_Y_TOL &&
                kotlin.math.abs(missionY - MISSION_WORD_Y) <= LOCK_Y_TOL &&
                tl in -m..c + m && col in -m..2 * c + m && r in -m..2 * c + m
        }

        // ---------------------------------------------------------- Challenge result popups
        /** Template x of the result popup's title and "Tap to close." on the PC frames (calib/challenge1280); the
         *  popups sit at +c on a wide frame (phone: "Tap to close." at 557 = 437 + 120). Back / Confirm are tapped
         *  only when both are within [POPUP_TOL] px of that place, so a popup that sits elsewhere never gets a Back
         *  tap that could land on Retry. */
        const val FAILED_TITLE_X = 588
        const val SUCCESS_TITLE_X = 580
        const val TAP_CLOSE_X = 437
        const val POPUP_TOL = 6
        /** Lock search regions on a frame [w] wide (spec section 2). */
        fun titleSearch(w: Int) = Rect(0, 0, (w * 0.4).toInt(), 60)
        fun upgradeButtonSearch(w: Int) = Rect(0, 250, (w * 0.3).toInt(), 420)
        fun missionWordSearch(w: Int) = Rect((w * 0.6).toInt(), 30, w, 100)
        fun craftingSearch(w: Int) = Rect(0, 455, w, 500)

        // ---------------------------------------------------------- forge.py thresholds
        const val SCREEN_THRESHOLD = 0.75
        const val TITLE_THRESHOLD = 0.65
        const val COVERED_BRIGHT = 0.7
        const val ARROW_THRESHOLD = 0.70
        const val ARROW_ORANGE = 0.06
        const val FEVER_THRESHOLD = 0.88
        const val RETRY_THRESHOLD = 0.85
        const val FULL_THRESHOLD = 0.80
        const val BADGE_MIN_PIXELS = 25
        /** Orange pixels the Request button dot needs (about 46-50 at base scale on the phone, 74 on the PC). */
        const val REQUEST_DOT_MIN = 15
        /** ... and fewer white pixels (min(B, G, R) > 200) than this: an orange "N" badge has a white letter. */
        const val REQUEST_DOT_WHITE = 5
        /** Orange pixels one card dot of the Request popup needs (about 42-46 on the phone, 54-59 on the PC). */
        const val REQUEST_CARD_DOT_MIN = 20
        /** The Special Delivery patch must be at least this much warmer (mean R-B) than the Daily Delivery patch: only
         *  then is Daily Delivery the selected tab and the card dots are read (the tool never taps a tab). */
        const val REQUEST_TAB_WARM_GAP = 6
        /** Request card tap: x = dot x + 22 (the card centre), y 228 (the item picture), x at most 845 + c. */
        const val REQUEST_CARD_DX = 22
        const val REQUEST_CARD_Y = 228
        const val REQUEST_CARD_MAX_X = 845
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
        val CARD_ROWS = Pair(275, 500)
        /** (x0, y0, x1, y1) relative to the arrow x: price, stats, "+N" badge. */
        val CARD_STRIPS: List<List<Int>> = listOf(listOf(-110, 458, -12, 490), listOf(-110, 420, -14, 450), listOf(-42, 308, -8, 332))
        const val PRICE_TAP_DX = -8
        const val PRICE_TAP_Y = 473
        const val SCROLL_Y = 400

        /** Largest random offset (x, y) of each tap when random tap offset is on (forge.py SPREAD). */
        val SPREAD: Map<String, Pair<Int, Int>> = mapOf(
            "storage" to Pair(25, 5), "sell_all" to Pair(40, 8), "upgrade_btn" to Pair(8, 8),
            "close_upgrade" to Pair(10, 8), "challenge_label" to Pair(25, 5), "challenge_btn" to Pair(35, 6),
            "fever" to Pair(8, 8), "price" to Pair(6, 4), "tap_close" to Pair(20, 3), "back_btn" to Pair(10, 8),
            "confirm_btn" to Pair(12, 6), "mission" to Pair(30, 10), "request_btn" to Pair(8, 8),
            // y 10, not 15: y 228 + 15 would reach the "<" / ">" no-tap areas (y 240) of a scrolled list's edge cards
            "request_card" to Pair(20, 10),
        )
    }
}

/** forge.py screen names (Vision.screen); null = unknown screen. [key] = the string resource with its name. */
enum class ForgeScreen(val id: String) {
    CONNECTION("connection"), STORAGE("storage"), LEVELUP("levelup"), CRAFTING("crafting"), REQUEST("request"),
    CHALLENGE("challenge"), CHALLENGE_FAILED("challenge_failed"), CHALLENGE_SUCCESS("challenge_success"),
    UPGRADE("upgrade"), MAIN("main"), CHALLENGE_RUN("challenge_run"), COVERED("covered");

    val key: String get() = "log_forge_scr_$id"

    companion object {
        /** Known popups closed with "Tap to close." */
        val POPUPS = setOf(STORAGE, LEVELUP, CRAFTING, REQUEST, CHALLENGE)
        /** Challenge result popups: Back / Confirm. */
        val RESULTS = setOf(CHALLENGE_FAILED, CHALLENGE_SUCCESS)
        /** Screens told by two marks or more (not COVERED: the title alone; not CONNECTION: any app's error band):
         *  the frame really shows the forge ([ForgeVision.gameVisible]). */
        val SURE = POPUPS + RESULTS + setOf(UPGRADE, MAIN, CHALLENGE_RUN)
        /** Name key of a screen, null = unknown. */
        fun keyOf(s: ForgeScreen?): String = s?.key ?: "log_forge_scr_unknown"
    }
}
