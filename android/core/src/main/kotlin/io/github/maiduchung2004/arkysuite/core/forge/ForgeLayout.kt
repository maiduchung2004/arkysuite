package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

/**
 * Every forge.py constant (the idle-forge/forge.py module constants, base frame [PC_W] x [PC_H] = forge.BASE_W x BASE_H) for one base
 * width.
 *
 * The phone UI is the PC UI spread over a wider frame: each element moves right by the offset of its group
 * (android-idle-forge spec section 2):
 *  - [tl] top-left: title, back arrow, "?" (and the event timer);
 *  - [col] left column: Upgrade button and its orange badge, Request and its orange dot, Exchange, the run-screen Retry
 *    button;
 *  - [c] centre = (baseW - PC_W) / 2: popups (also the Request cards and their dots), Challenge label and dots, stamina
 *    ring, storage, FEVER, Crafting Info;
 *  - [r] right: Mission card, skill circles, Strike / Auto Forging.
 * WIDE regions (the Upgrade header search band, the price row, the card panel) span the whole width when baseW > PC_W.
 * On a PC_W-wide frame every offset is 0 and every value is exactly forge.py's ([PC]).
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
    val TITLE_REGION = if (provisional) Rect(maxOf(0, 24 - LOCK_MARGIN), 0, 234 + c + LOCK_MARGIN, 50) else sh(24, 0, 234, 50, tl)
    val CRAFTING_LABEL_REGION = sh(213, 452, 333, 498, c)
    val UPGRADE_HEADER_REGION = wideRect(397, 193, 557, 239)
    val TAP_CLOSE_REGION = sh(377, 492, 587, PC_H, c)
    val STORAGE_TITLE_REGION = sh(417, 54, 542, 100, c)
    val SELL_ALL_REGION = sh(417, 442, 547, 493, c)
    val LEVELUP_TITLE_REGION = sh(377, 89, 587, 145, c)
    val CRAFTING_TITLE_REGION = sh(412, 104, 552, 145, c)
    val REQUEST_TAB_REGION = sh(298, 67, 468, 110, c)
    /** The left half of the Request popup footer "The Daily Delivery list resets daily..." (template request_footer,
     *  218 x 19 at base (302, 428)): the game's reward banner lies over the tabs for a few seconds after a claim (real
     *  run 13/12: request_tab 0.15) but never over this line. forge.py 13/12 on every calib frame: every Request popup
     *  (11 sizes, locked / claimed / all complete / banner) >= 0.94, every other bright frame <= 0.30; the popup dimmed
     *  by the date-change dialog scores 0.99 but its brightness is 0.15 (not counted). */
    val REQUEST_FOOTER_REGION = sh(277, 408, 545, 467, c)
    val CHALLENGE_TITLE_REGION = sh(387, 104, 577, 145, c)
    val CHALLENGE_BTN_BAND = sh(398, 450, 562, 465, c)
    val CHALLENGE_BTN_TEXT = sh(437, 463, 523, 487, c)
    val FULL_BADGE_REGION = sh(636, 417, 766, 463, c)
    /** The storage line "N/cap" under the storage box ([StorageCount]). Left edge 633 (the storage icon ends at 631):
     *  the longest line, "1079/1415", starts at 637-638 and its first window needs 4 px more on the left; top 459 (the
     *  point of the "Full" badge reaches row 458). Measured by forge.py on the native 13/12 frames. */
    val STORAGE_COUNT_REGION = sh(633, 459, 729, 486, c)
    val FEVER_TEXT_REGION = sh(730, 475, 820, 518, c)
    /** FEVER_GLOW_X x FEVER_GLOW_ROWS: the orange fire along the bottom while Fever runs. */
    val FEVER_GLOW = Rect(298 + c, 530, 616 + c, PC_H)
    val UPGRADE_BADGE_BOX = sh(50, 283, 81, 326, col)
    val UPGRADE_NEW_BOX = sh(12, 310, 38, 336, col)
    /** The orange dot on the Request button while a finished Request can be claimed. */
    val REQUEST_DOT_BOX = sh(16, 390, 42, 414, col)
    /** The band of the Request popup (Daily Delivery) where a finished card shows an orange dot at the top-left of its
     *  reward icon (the list may be scrolled sideways, so the dots are searched along the whole band). */
    val REQUEST_DOT_BAND = sh(99, 325, 863, 346, c)
    /** Background patches right of the tab labels of the Request popup: the selected tab is neutral white, the other one
     *  beige (red above blue). Measured 12/12 with Daily Delivery selected: R-B 0-2 on Daily, 14 on Special. */
    val REQUEST_DAILY_PATCH = sh(437, 85, 467, 94, c)
    val REQUEST_SPECIAL_PATCH = sh(641, 85, 666, 94, c)
    /** Where the template request_complete ("Complete" on the green label of card 1, base (141, 259)) is searched on
     *  cards 1, 2, 3 and 4 (card centres 182 / 341 / 499 / 657; card 5 is cut by the popup edge at 2400 / 2520): only
     *  +-6 px around each card of a list that is not scrolled sideways. A claimed card moves to the right end, so the
     *  leftmost one "Complete" means every daily card is done; cards 2-4 must be "Complete" too, so a claimed card that
     *  shows its stamp in place before it moves, next to an unfinished card, never locks the day. Not verified: the game
     *  shows the list from its start each time the popup opens (the tool never scrolls it). */
    val REQUEST_COMPLETE_REGIONS: List<Rect> = listOf(0, 159, 317, 475).map { sh(135 + it, 253, 231 + it, 284, c) }
    /** The cards of the Request popup: compared between frames to know the list stands still. */
    val REQUEST_CARDS_REGION = sh(99, 160, 863, 415, c)
    val CHALLENGE_DOTS: List<Pair<Int, Int>> = listOf(452, 470, 489, 507).map { Pair(it + c, 114) }
    /** On a [provisional] layout widened over every col [plausibleLock] accepts, so a Challenge in progress is seen
     *  before the lock. */
    val RETRY_REGION = if (provisional) Rect(maxOf(0, 39 - LOCK_MARGIN), 442, 145 + 2 * c + LOCK_MARGIN, PC_H) else sh(39, 442, 145, PC_H, col)
    val RESULT_TITLE_REGION = sh(536, 114, 766, 199, c)
    /** forge.py RETRY_ASK_REGION: where the question of the "Promotion Challenge again?" dialog (Cancel / Confirm, the
     *  blue band in the middle) is searched (template retry_ask). Centre group, no widening before the lock: c is known
     *  then, and the dialog is read only in the window after a Retry tap, which needs the lock. Not used by screen(). */
    val RETRY_ASK_REGION = sh(436, 214, 684, 274, c)
    /** forge.py CHALLENGE_INTRO_REGION: the pink anvil of the Challenge intro, in the middle of the forge. */
    val CHALLENGE_INTRO_REGION = sh(425, 245, 530, 330, c)
    val MISSION_CARD = sh(740, 55, 939, 129, r)
    val MISSION_RING_OUTER = sh(725, 42, 951, 141, r)
    val MISSION_RING_INNER = sh(732, 49, 944, 135, r)
    val PRICE_ROW_REGION = wideRect(0, 437, PC_W, 493)
    val PANEL_REGION = wideRect(0, 239, PC_W, 507)
    val STAMINA_REGION = sh(219, 323, 308, 413, c)
    /** forge.py sell(): settle region of the Storage popup (items appear after the popup opens). */
    val STORAGE_SETTLE = sh(189, 60, 775, 497, c)
    /** forge.py STORAGE_COUNT_STRIP: the "N/cap" line at the top of the Storage popup (Sell All retry proof). */
    val STORAGE_COUNT_STRIP = sh(420, 94, 540, 122, c)
    /** forge.py challenge(): settle region around the popup's Challenge button. */
    val CHALLENGE_SETTLE = sh(388, 438, 576, 502, c)

    // ------------------------------------------------------------------ tap points
    val STORAGE_TAP = p(668, 468, c)
    val SELL_ALL = p(PC_W / 2, 466, c)
    val UPGRADE_BTN = p(47, 338, col)
    val UPGRADE_CLOSE = p(646, 159, c)
    val CHALLENGE_LABEL = p(PC_W / 2, 98, c)
    val CHALLENGE_BTN = p(PC_W / 2, 474, c)
    /** "Back" of the "Promotion Challenge Failed" popup (Retry is right of it). */
    val BACK_BTN = p(437, 390, c)
    /** "Retry" of the "Promotion Challenge Failed" popup (icon centre 526, 383 at every size, 89 px right of Back):
     *  tapped only after a loss once every upgrade card is bought, with allow = "retry_popup". Its box with the full
     *  random offset (516..536 x 382..398) lies inside the 'retry_popup' area, 52 px right of the Back circle (464). */
    val RETRY_BTN = p(526, 390, c)
    /** "Confirm" of the "Promotion Challenge again?" dialog (Confirm 487..634 x 324..366, Cancel 325..473; measured on
     *  the centre crop of the 2340 x 1080 frame): in no no-tap area, tapped only in the window after a Retry tap. */
    val RETRY_CONFIRM_BTN = p(560, 345, c)
    val CONFIRM_BTN = p(PC_W / 2, 388, c)
    val MISSION_TAP = p(838, 91, r)
    /** The Request button: inside the 'request' no-tap area, allowed only for this one tap. */
    val REQUEST_BTN = p(54, 418, col)
    val FEVER_TAP = p(773, 483, c)
    val SCROLL_FROM = 795 + c
    val SCROLL_TO = 119 + c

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
        "help" to tlZone(210, 2, 257, 47),
        "mission" to edgeZone(730, 44, 955, 145, r),
        "exchange" to edgeZone(34, 452, 135, PC_H, col),
        "request" to edgeZone(9, 382, 90, 460, col),
        "skills" to edgeZone(860, 223, 931, 390, r),
        "strike" to edgeZone(826, 397, PC_W, PC_H, r),
        "popup_prev" to sh(84, 238, 145, 319, c),
        "popup_next" to sh(814, 238, 880, 319, c),
        // Retry of the lost-Challenge popup: only [RETRY_BTN] passes, through allow (every upgrade bought)
        "retry_popup" to sh(496, 358, 562, 428, c),
    )

    /** x span [first, second) of the Upgrade panel. On a wide frame the panel does not cover the whole width, so the
     *  strips left and right of it (where the skill circles and the Strike / Auto Forging button may show) are not part
     *  of it; on a PC_W-wide frame it is the whole width (forge.py). The panel is x [UPGRADE_PANEL_PC] on a 16:9 frame;
     *  on a wide one its left edge moves with the left column (col) and its right edge with the right group (r), measured
     *  13/12 on BlueStacks 2160 / 2340 / 2400 / 2520 x 1080 and the phone (2400 x 1080: x 70..1174 at col 53, r 232).
     *  On a [provisional] layout (col and r not known) the 16:9 span moved by c, which the panel covers whenever the
     *  left column sits left of the centre crop and the right group right of it (every frame measured). */
    val UPGRADE_PANEL_X: Pair<Int, Int> = when {
        !wide -> Pair(0, baseW)
        provisional -> Pair(c + UPGRADE_PANEL_PC.first, c + UPGRADE_PANEL_PC.second)
        else -> Pair(maxOf(0, col + UPGRADE_PANEL_PC.first), minOf(baseW, r + UPGRADE_PANEL_PC.second))
    }

    /** forge.py UPGRADE_PANEL_INNER_X: the inside of the Upgrade panel, x [first, second); a card counts as wholly on
     *  screen ([ForgeVision.upgradesLeft]) when its price button lies inside it. [UPGRADE_PANEL_PC] on a 16:9 frame (where
     *  [UPGRADE_PANEL_X] is the whole width), the same as [UPGRADE_PANEL_X] on a wide frame (c + the 16:9 span before the
     *  lock, the locked span after it). A getter: [PC] is built before [UPGRADE_PANEL_PC] in the companion. */
    val UPGRADE_PANEL_INNER_X: Pair<Int, Int> get() = if (wide) UPGRADE_PANEL_X else UPGRADE_PANEL_PC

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
        /** The base frame: ShopLayout's (the PC BASE_W x BASE_H of shared/base_frame.py). */
        const val PC_W = ShopLayout.PC_W
        const val PC_H = ShopLayout.PC_H

        /** The 16:9 layout: forge.py's values unchanged. */
        val PC = ForgeLayout(PC_W, 0, 0, 0, 0)

        /** A layout for base width [baseW] with the locked offsets. On a PC_W-wide frame the offsets are ignored and
         *  [PC] comes back (spec section 2: on 16:9 frames all offsets are 0). [c] is always (baseW - PC_W) / 2. */
        fun of(baseW: Int, tl: Int, col: Int, r: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, tl, col, (baseW - PC_W) / 2, r)

        /** Before the lock on a frame [baseW] wide: only c = (baseW - PC_W) / 2 is known, which is all a "Tap to
         *  close." popup, a Challenge result popup (Back / Confirm) and the Upgrade panel (UPGRADE_CLOSE) need; the
         *  title / Retry search regions and the tl / col / r no-tap areas cover every plausible lock (see
         *  [provisional]). [PC] on a PC_W-wide frame (it always locks at once). */
        fun provisional(baseW: Int): ForgeLayout =
            if (baseW == PC_W) PC else ForgeLayout(baseW, 0, 0, (baseW - PC_W) / 2, 0, provisional = true)

        /** Pass these to GeometryDetector.detect for Idle Forge: any non-CENTER anchor makes a frame wider than 16:9
         *  come back full width with baseW' = round(w * PC_H / h) (Secret Shop passes nothing and keeps the centre
         *  16:9 crop). */
        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("IDLE_FORGE" to Anchor.LEFT)

        /**
         * The panel's place during a Forge run, in base px, for a frame [baseW] wide: the left art between the event
         * timer and the Upgrade button, above the connection-band rows (y 154) and the Upgrade panel (y 193), left of
         * every popup: x 8 .. 179 + (baseW - PC_W) / 2, y 80 .. 151 (half-open). It depends on baseW only, so :app can
         * place the panel before the offsets are locked; ForgeLayoutSafetyTest proves that no region read, compared
         * or tapped on any screen meets it.
         */
        fun panelSafeZone(baseW: Int): Rect = Rect(8, 80, 179 + (baseW - PC_W) / 2, 151)

        /** While the Upgrade panel is open only these areas are still visible above it (forge.py UPGRADE_ZONES). */
        val UPGRADE_ZONES = listOf("back", "help", "mission")
        /** Zone name of a tap outside the Upgrade panel's x span on a wide frame (see [UPGRADE_PANEL_X]). */
        const val OUTSIDE_PANEL = "outside_panel"
        /** Upgrade panel x span [first, second) on a 16:9 frame (measured 13/12: light from x 18 to 941 on every size; the
         *  right end 1 px inward); see
         *  [UPGRADE_PANEL_X]. */
        val UPGRADE_PANEL_PC = Pair(18, 941)

        // ---------------------------------------------------------- lock (spec section 2)
        /** Template x of each lock template on the PC frames (Steam calib/epic_seven_1.0.1053/main_*, the same at every size). */
        const val TITLE_X = 51
        const val UPGRADE_BUTTON_X = 18
        const val MISSION_WORD_X = 791
        const val CRAFTING_LABEL_X = 233
        const val LOCK_THRESHOLD = 0.75
        /** crafting_label must be within this many px of CRAFTING_LABEL_X + c, else the screen shape is not supported. */
        const val CRAFTING_TOL = 4
        /** Template y of each lock template on the PC frames (the same on the phone and BlueStacks frames); a match more
         *  than [LOCK_Y_TOL] px away is another shape, not the template. */
        const val TITLE_Y = 12
        const val UPGRADE_BUTTON_Y = 340
        const val MISSION_WORD_Y = 57
        const val LOCK_Y_TOL = 6
        /** Plausible offsets: tl in [-LOCK_MARGIN, c + LOCK_MARGIN], col and r in [-LOCK_MARGIN, 2c + LOCK_MARGIN]
         *  (on the phone: tl 7, col 53, r 232 at c = 120). Outside that the screen is not supported. */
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
        /** Template x of the result popup's title and "Tap to close." on the PC frames (calib/regressions 1280 x 720 and
         *  the Steam storage frames); the popups sit at +c on a wide frame (2400 x 1080: "Tap to close." at 554 = 434 + 120). Back / Confirm are tapped
         *  only when both are within [POPUP_TOL] px of that place, so a popup that sits elsewhere never gets a Back
         *  tap that could land on Retry. */
        const val FAILED_TITLE_X = 584
        const val SUCCESS_TITLE_X = 576
        const val TAP_CLOSE_X = 434
        const val POPUP_TOL = 6
        /** Lock search regions on a frame [w] wide (spec section 2). */
        fun titleSearch(w: Int) = Rect(0, 0, (w * 0.4).toInt(), 60)
        fun upgradeButtonSearch(w: Int) = Rect(0, 248, (w * 0.3).toInt(), 418)
        fun missionWordSearch(w: Int) = Rect((w * 0.6).toInt(), 29, w, 100)
        fun craftingSearch(w: Int) = Rect(0, 452, w, 498)

        // ---------------------------------------------------------- forge.py thresholds
        const val SCREEN_THRESHOLD = 0.75
        const val TITLE_THRESHOLD = 0.65
        const val COVERED_BRIGHT = 0.7
        /** forge.py ARROW_THRESHOLD: the blinking price arrow at its dimmest phase scores 0.69-0.73 on BlueStacks
         *  960 x 540 / 1512 x 1080 (13/12); locked cards and cards without arrow reach 0.61-0.73 but have no orange
         *  ([ARROW_ORANGE] filters them). */
        const val ARROW_THRESHOLD = 0.65
        const val ARROW_ORANGE = 0.06
        /** forge.py ARROW_GREEN: ... and the orange pixels of the match have a mean green of at least this (integer
         *  compare: sum of G >= ARROW_GREEN * count). The orange arrow has a yellow core; the red price text of a card
         *  without enough gold has none, yet matches 0.69-0.72 with 6-9 % orange pixels (4-5 false arrows per frame
         *  without this rule). Measured 17/12 on every calib upgrade_* frame (15 sizes, the faintest blink phase too),
         *  the Upgrade frames of regressions and the recordings rec_a / rec_b / rec_c (phones): real arrows 150.3-182.7
         *  (phones 156-164; 490 arrows), red price text 84.4-86.6 (83 matches). */
        const val ARROW_GREEN = 120
        /** forge.py PRICE_PEAK_GAP: two matches along the price row are at least this far apart in x (the map is
         *  cleared around each match found, price arrows and [ForgeVision.upgradesLeft] alike). */
        const val PRICE_PEAK_GAP = 60
        /**
         * Is any upgrade card left to buy ([ForgeVision.upgradesLeft], forge.py upgrades_left): on the price row a card
         * with a price (yellow or red) shows a silver coin at the left end of its price button (template price_coin,
         * centre = the card's anchor a), a card waiting for a level a white padlock at a + 2 ("Unlocks at Lv. N",
         * upgrade_lock), a finished card "Complete" at a + 75 (upgrade_complete), the orange arrow at a + 91. Cards are
         * [CARD_PITCH] apart at every size. Measured 17/12 (every Upgrade frame of calib, 15 sizes, rec_a / rec_b /
         * rec_c): coin peaks >= 0.921 or <= 0.693; padlock >= 0.855 or <= 0.728 (a card flashing as it is bought,
         * rec_b); "Complete" >= 0.835 (2400 / 2520 softer, 16:9 >= 0.96) or <= 0.62.
         */
        const val PRICE_COIN_THRESHOLD = 0.80
        const val UPGRADE_LOCK_THRESHOLD = 0.80
        const val UPGRADE_COMPLETE_THRESHOLD = 0.70
        const val CARD_PITCH = 168.75
        /** Template centre minus the card's anchor a, by template ("arrow" and "coin" document the place only). */
        val CARD_ANCHOR_DX: Map<String, Int> = mapOf("coin" to 0, "lock" to 2, "complete" to 75, "arrow" to 91)
        /** An anchor this many px off a card slot still belongs to that card. */
        const val CARD_SLOT_TOL = 6
        /** The price button of a card: a + first .. a + second. */
        val CARD_PILL = Pair(-16, 107)
        /** "Every card bought" needs at least this many cards wholly on screen. */
        const val MIN_FULL_SLOTS = 3
        /** forge.py RETRY_ASK_THRESHOLD: the retry_ask template on the "Promotion Challenge again?" dialog. Measured
         *  17/12 on the centre crop of the only two frames with the dialog: 2340 x 1080 1.000 (brightness 1.00 of the
         *  template: lit), 2400 x 1080 0.995 (brightness 0.64: fading); every other calib frame (~8,500, connection
         *  errors included) <= 0.553. Brightness > [COVERED_BRIGHT] = lit (Confirm may be tapped). */
        const val RETRY_ASK_THRESHOLD = 0.80
        const val FEVER_THRESHOLD = 0.88
        const val RETRY_THRESHOLD = 0.85
        /** forge.py INTRO_THRESHOLD: the challenge_intro template (13/12: the intro 0.70-1.00, every other calib frame
         *  <= 0.56; brightness 0.85-1.20 of the template on the intro, <= 0.61 elsewhere). */
        const val INTRO_THRESHOLD = 0.75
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
        /** request_complete on each of cards 1-4: 0.78-1.00 on a "Complete" card (BlueStacks 11 sizes, Steam 4 sizes,
         *  u08 / u10; the score depends on the card and its place, the best match stays centred), at most 0.06 on the
         *  Request popup when the card is unfinished, locked, has a dot or the list is scrolled. */
        const val REQUEST_COMPLETE_THRESHOLD = 0.5
        /** Request card tap: x = dot x + 22 (the card centre), y 227 (the item picture), x at most 839 + c. */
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
        /** (x0, y0, x1, y1) relative to the arrow x: price, stats, "+N" badge. */
        val CARD_STRIPS: List<List<Int>> = listOf(listOf(-109, 455, -12, 487), listOf(-109, 418, -14, 448), listOf(-42, 306, -8, 330))
        const val PRICE_TAP_DX = -8
        const val PRICE_TAP_Y = 470
        const val SCROLL_Y = 398

        /** Largest random offset (x, y) of each tap when random tap offset is on (forge.py SPREAD). */
        val SPREAD: Map<String, Pair<Int, Int>> = mapOf(
            "storage" to Pair(25, 5), "sell_all" to Pair(40, 8), "upgrade_btn" to Pair(8, 8),
            "close_upgrade" to Pair(10, 8), "challenge_label" to Pair(25, 5), "challenge_btn" to Pair(35, 6),
            "fever" to Pair(8, 8), "price" to Pair(6, 4), "tap_close" to Pair(20, 3), "back_btn" to Pair(10, 8),
            "confirm_btn" to Pair(12, 6), "mission" to Pair(30, 10), "request_btn" to Pair(8, 8),
            "retry_btn" to Pair(10, 8), "retry_confirm" to Pair(20, 6),
            // y 10, not 15: y 227 + 15 would reach the "<" / ">" no-tap areas (y 238) of a scrolled list's edge cards
            "request_card" to Pair(20, 10),
        )
    }
}

/** forge.py screen names (Vision.screen); null = unknown screen. [key] = the string resource with its name. */
enum class ForgeScreen(val id: String) {
    CONNECTION("connection"), STORAGE("storage"), LEVELUP("levelup"), CRAFTING("crafting"), REQUEST("request"),
    CHALLENGE("challenge"), CHALLENGE_FAILED("challenge_failed"), CHALLENGE_SUCCESS("challenge_success"),
    UPGRADE("upgrade"), MAIN("main"), CHALLENGE_RUN("challenge_run"), COVERED("covered"),
    /** The Challenge intro (pink anvil and hammer in the middle of the dimmed forge): named like the battle. */
    CHALLENGE_INTRO("challenge_intro");

    val key: String get() = if (this == CHALLENGE_INTRO) CHALLENGE_RUN.key else "log_forge_scr_$id"

    companion object {
        /** Known popups closed with "Tap to close." */
        val POPUPS = setOf(STORAGE, LEVELUP, CRAFTING, REQUEST, CHALLENGE)
        /** Challenge result popups: Back / Confirm. */
        val RESULTS = setOf(CHALLENGE_FAILED, CHALLENGE_SUCCESS)
        /** The Challenge has started (its intro or its battle): the bot taps nothing (forge.py RUNNING). */
        val RUNNING = setOf(CHALLENGE_INTRO, CHALLENGE_RUN)
        /** Screens told by two marks or more (not COVERED: the title alone; not CONNECTION: any app's error band):
         *  the frame really shows the forge ([ForgeVision.gameVisible]). */
        val SURE = POPUPS + RESULTS + setOf(UPGRADE, MAIN, CHALLENGE_RUN)
        /** Name key of a screen, null = unknown. */
        fun keyOf(s: ForgeScreen?): String = s?.key ?: "log_forge_scr_unknown"
    }
}
