package io.github.maiduchung2004.arkysuite.core.vision

/**
 * Every base-frame constant of SPEC.md 2.1 (e7bot.py 51-126, steam_window.py 27-41).
 *
 * The default instance [PC] has the PC values (966 x 543). For a WIDE frame ([forWidth]) with baseW' > 966 every
 * anchored entry moves: LEFT keeps x, CENTER adds (baseW' - 966) / 2, RIGHT adds baseW' - 966. Right edges written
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

    val TOPBAR_REGION = r("TOPBAR_REGION", 380, 0, PC_W, 50, rightIsBaseW = true)
    val RES_Y = Pair(14, 37)
    val ICON_REGION = r("ICON_REGION", 405, 0, 500, baseH)
    val BUY_BTN_X = 900 + shift("BUY_BTN_X")
    val BUY_BTN_DY = 46
    val BUY_COLOR_X = Pair(820 + shift("BUY_COLOR_X"), 930 + shift("BUY_COLOR_X"))
    val REFRESH_BTN = p("REFRESH_BTN", 165, 498)
    val REFRESH_CONFIRM = p("REFRESH_CONFIRM", 564, 347)
    val REFRESH_CANCEL = p("REFRESH_CANCEL", 402, 347)
    val BUY_CONFIRM = p("BUY_CONFIRM", 616, 384)
    val BUY_CANCEL = p("BUY_CANCEL", 363, 384)
    val LIST_POINT = p("LIST_POINT", 640, 300)
    val POPUP_ICON_REGION = r("POPUP_ICON_REGION", 340, 200, 490, 330)
    val SHOP_MARK_REGION = r("SHOP_MARK_REGION", 100, 455, 320, 535)
    val BUY_POPUP_REGION = r("BUY_POPUP_REGION", 300, 140, 680, 220)
    val REFRESH_POPUP_REGION = r("REFRESH_POPUP_REGION", 340, 200, 630, 290)
    val MOTION_COLUMNS: List<Pair<Int, Int>> = shift("MOTION_COLUMNS").let { e ->
        listOf(Pair(420 + e, 492 + e), Pair(800 + e, 945 + e))
    }
    val MOTION_Y = Pair(75, 520)
    val COIN_REGION = r("COIN_REGION", 795, 0, 850, baseH)
    val LIST_TOP_COIN_Y = 72
    val LIST_BOTTOM_COIN_Y = 455
    /** "not at the top" probe: a coin at LIST_TOP_COIN_Y + 55 (e7bot.py 360). */
    val LIST_TOP_PROBE_DY = 55
    /** "not at the bottom" probe: a coin at LIST_BOTTOM_COIN_Y + 54 (e7bot.py 362). */
    val LIST_BOTTOM_PROBE_DY = 54
    val CONN_RETRY_REGION = r("CONN_RETRY_REGION", 400, 305, 570, 385)
    /** Coin y -> its row's Buy button y (e7bot.py COIN_TO_BUY). */
    val COIN_TO_BUY = 51
    val ICON_X = 424 + shift("ICON_X")
    val ICON_SIZE = 57
    /** Row Buy button: centre x, centre y - by, width, height. */
    val BUY_ROW_BOX = TapBox(871 + shift("BUY_ROW_BOX"), 1, 137, 39)
    /** Fixed tap point -> its button box (centre x, centre y, w, h). Keys equal the shifted points above. */
    val BUTTON_BOXES: Map<Pair<Int, Int>, TapBox> = shift("BUTTON_BOXES").let { e ->
        mapOf(
            REFRESH_BTN to TapBox(164 + e, 499, 226, 47),
            REFRESH_CONFIRM to TapBox(564 + e, 347, 149, 46),
            REFRESH_CANCEL to TapBox(402 + e, 347, 149, 46),
            BUY_CONFIRM to TapBox(565 + e, 384, 228, 45),
            BUY_CANCEL to TapBox(363 + e, 384, 148, 45),
        )
    }
    val LIST_TOP_Y = 55
    val CONN_EDGES = Pair(155, 386)
    val CONN_BAND_ROW = 370
    val CONN_PLAIN_Y = Pair(300, 378)
    val CONNECTION_TAP = p("CONNECTION_TAP", 200, 270)
    /** Connection band columns: 20 until baseW - 20 (full width, steam_window.py 131, 141). */
    val CONN_X = Pair(20, baseW - 20)
    /** Read boxes from the icon positions: gold (gx + 22, sx - 5), stone (sx + 19, min(baseW, sx + 139)). */
    val GOLD_BOX_DX = 22
    val GOLD_BOX_END_DX = -5
    val STONE_BOX_DX = 19
    val STONE_BOX_W = 120

    companion object {
        const val PC_W = 966
        const val PC_H = 543

        // Vision thresholds (SPEC.md 2.2, e7bot.py 135-138, 71, 85)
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
        /** Black frame: max below this -> no frame (adb_game.py 994). */
        const val BLACK_MAX = 10

        // Taps (SPEC.md 2.6)
        const val TAP_BOX = 0.8
        val TAP_OFFSET_WIDE = Pair(40, 10)
        val SCROLL_OFFSET = Pair(25, 25)

        val PC = ShopLayout()

        fun forWidth(baseW: Int, anchors: Map<String, Anchor> = emptyMap()): ShopLayout =
            if (baseW == PC_W && anchors.isEmpty()) PC else ShopLayout(baseW, PC_H, anchors)

        /** Where the compact panel may sit (base px, LEFT anchored): on the shop keeper art, away from every region. */
        val PANEL_SAFE_ZONE = Rect(8, 58, 300, 148)
    }
}
