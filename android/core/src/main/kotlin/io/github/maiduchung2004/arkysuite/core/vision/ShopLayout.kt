package io.github.maiduchung2004.arkysuite.core.vision

/**
 * Every base-frame constant of SPEC.md 2.1 (e7bot.py TOPBAR_REGION .. SCROLL_OFFSET, steam_window.py CONN_EDGES .. CONNECTION_TAP).
 *
 * The default instance [PC] has the PC values ([PC_W] x [PC_H], the PC BASE_W x BASE_H of shared/base_frame.py).
 * For a WIDE frame ([forWidth]) with baseW' > PC_W every anchored entry moves: LEFT keeps x, CENTER adds
 * (baseW' - PC_W) / 2, RIGHT adds baseW' - PC_W. Right edges written
 * as BASE_W in Python become baseW'. Default anchors: all CENTER (= a centre 16:9 crop).
 * Anchor keys are the property names below, e.g. "TOPBAR_REGION".
 */
@Suppress("PropertyName")
class ShopLayout(val baseW: Int = PC_W, val baseH: Int = PC_H, val anchors: Map<String, Anchor> = emptyMap()) {

    /** x shift of an anchored entry. */
    fun shift(name: String): Int = when (anchors[name] ?: Anchor.CENTER) {
        Anchor.LEFT -> 0
        Anchor.CENTER -> (baseW - PC_W) / 2
        Anchor.RIGHT -> baseW - PC_W
    }

    private fun r(name: String, x0: Int, y0: Int, x1: Int, y1: Int, rightIsBaseW: Boolean = false): Rect {
        val e = shift(name)
        return Rect(x0 + e, y0, if (rightIsBaseW) baseW else x1 + e, y1)
    }

    private fun p(name: String, x: Int, y: Int): Pair<Int, Int> = Pair(x + shift(name), y)

    val TOPBAR_REGION = r("TOPBAR_REGION", 377, 0, PC_W, 50, rightIsBaseW = true)
    val RES_Y = Pair(14, 37)
    val ICON_REGION = r("ICON_REGION", 402, 0, 497, baseH)
    val BUY_BTN_X = 894 + shift("BUY_BTN_X")
    val BUY_BTN_DY = 46
    val BUY_COLOR_X = Pair(815 + shift("BUY_COLOR_X"), 924 + shift("BUY_COLOR_X"))
    val REFRESH_BTN = p("REFRESH_BTN", 164, 495)
    val REFRESH_CONFIRM = p("REFRESH_CONFIRM", 560, 345)
    val REFRESH_CANCEL = p("REFRESH_CANCEL", 400, 345)
    val BUY_CONFIRM = p("BUY_CONFIRM", 612, 382)
    val BUY_CANCEL = p("BUY_CANCEL", 361, 382)
    val LIST_POINT = p("LIST_POINT", 636, 298)
    val POPUP_ICON_REGION = r("POPUP_ICON_REGION", 337, 198, 487, 329)
    val SHOP_MARK_REGION = r("SHOP_MARK_REGION", 99, 452, 319, 533)
    val BUY_POPUP_REGION = r("BUY_POPUP_REGION", 298, 139, 676, 219)
    val REFRESH_POPUP_REGION = r("REFRESH_POPUP_REGION", 337, 198, 627, 289)
    val MOTION_COLUMNS: List<Pair<Int, Int>> = shift("MOTION_COLUMNS").let { e ->
        listOf(Pair(417 + e, 489 + e), Pair(795 + e, 939 + e))
    }
    val MOTION_Y = Pair(75, 517)
    val COIN_REGION = r("COIN_REGION", 790, 0, 845, baseH)
    val LIST_TOP_COIN_Y = 71
    val LIST_BOTTOM_COIN_Y = 452
    /** "not at the top" probe: a coin at LIST_TOP_COIN_Y + 55 (e7bot.py list_position). */
    val LIST_TOP_PROBE_DY = 55
    /** "not at the bottom" probe: a coin at LIST_BOTTOM_COIN_Y + 54 (e7bot.py list_position). */
    val LIST_BOTTOM_PROBE_DY = 54
    val CONN_RETRY_REGION = r("CONN_RETRY_REGION", 397, 303, 567, 383)
    /** Coin y -> its row's Buy button y (e7bot.py COIN_TO_BUY). */
    val COIN_TO_BUY = 51
    val ICON_X = 421 + shift("ICON_X")
    val ICON_SIZE = 57
    /** Row Buy button: centre x, centre y - by, width, height. */
    val BUY_ROW_BOX = TapBox(865 + shift("BUY_ROW_BOX"), 1, 136, 38)
    /** Fixed tap point -> its button box (centre x, centre y, w, h). Keys equal the shifted points above. */
    val BUTTON_BOXES: Map<Pair<Int, Int>, TapBox> = shift("BUTTON_BOXES").let { e ->
        mapOf(
            REFRESH_BTN to TapBox(163 + e, 496, 224, 46),
            REFRESH_CONFIRM to TapBox(560 + e, 345, 148, 45),
            REFRESH_CANCEL to TapBox(400 + e, 345, 148, 45),
            BUY_CONFIRM to TapBox(561 + e, 382, 226, 44),
            BUY_CANCEL to TapBox(361 + e, 382, 147, 44),
        )
    }
    val LIST_TOP_Y = 55
    val CONN_EDGES = Pair(154, 384)
    val CONN_BAND_ROW = 368
    val CONN_PLAIN_Y = Pair(298, 376)
    val CONNECTION_TAP = p("CONNECTION_TAP", 199, 269)
    /** Connection band columns: 20 until baseW - 20 (full width, steam_window.py connection_band / connection_plain). */
    val CONN_X = Pair(20, baseW - 20)
    /** Read boxes from the icon positions: gold (gx + 22, sx - 5), stone (sx + 19, min(baseW, sx + 138)); on a WIDE
     *  geometry the numbers are read in these boxes cut just after the number (Segmenter.cutAfterNumber, SPEC.md 2.3). */
    val GOLD_BOX_DX = 22
    val GOLD_BOX_END_DX = -5
    val STONE_BOX_DX = 19
    val STONE_BOX_W = 119
    /** Fallback drag of the list (e7bot.py scroll_list, attempt 4): from y DRAG_Y.first to .second (to the top). */
    val DRAG_Y = Pair(149, 477)

    companion object {
        /** The base frame: PC BASE_W x BASE_H (shared/base_frame.py). The only Android literal of it. */
        const val PC_W = 960
        const val PC_H = 540

        // Vision thresholds (SPEC.md 2.2; e7bot.py ITEM_THRESHOLD .. CONN_RETRY_THRESHOLD, Vision.is_shop,
        // find_resource_boxes and the coin find_all calls)
        const val ITEM_THRESHOLD = 0.70
        const val SCREEN_THRESHOLD = 0.75
        const val POPUP_ITEM_THRESHOLD = 0.80
        const val CONN_RETRY_THRESHOLD = 0.80
        const val COIN_THRESHOLD = 0.7
        const val COIN_LIMIT = 8
        const val SHOP_BRIGHT = 0.7
        const val GOLD_ICON_MIN = 0.85
        const val STONE_ICON_MIN = 0.75
        const val STILL_DIFF = 3.0
        const val NEW_LIST_ICON_DIFF = 15.0
        const val SETTLE_CALM = 1.0
        /** Black frame: max below this -> no frame (adb_game.py AdbGame.capture). */
        const val BLACK_MAX = 10

        // Taps (SPEC.md 2.6)
        const val TAP_BOX = 0.8
        val TAP_OFFSET_WIDE = Pair(40, 10)
        val SCROLL_OFFSET = Pair(25, 25)

        val PC = ShopLayout()

        fun forWidth(baseW: Int, anchors: Map<String, Anchor> = emptyMap()): ShopLayout =
            if (baseW == PC_W && anchors.isEmpty()) PC else ShopLayout(baseW, PC_H, anchors)

        /** Where the compact panel may sit (base px, LEFT anchored): on the shop keeper art, away from every region. */
        val PANEL_SAFE_ZONE = Rect(8, 58, 298, 147)
    }
}
