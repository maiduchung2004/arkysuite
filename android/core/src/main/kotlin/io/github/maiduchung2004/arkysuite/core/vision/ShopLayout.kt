package io.github.maiduchung2004.arkysuite.core.vision

@Suppress("PropertyName")
class ShopLayout(val baseW: Int = PC_W, val baseH: Int = PC_H, val anchors: Map<String, Anchor> = emptyMap()) {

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
    val BALANCE_REGION = Rect(TOPBAR_REGION.x0, RES_Y.first, baseW, RES_Y.second)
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
    val LIST_TOP_PROBE_DY = 55
    val LIST_BOTTOM_PROBE_DY = 54
    val CONN_RETRY_REGION = r("CONN_RETRY_REGION", 397, 303, 567, 383)
    val COIN_TO_BUY = 51
    val ICON_X = 421 + shift("ICON_X")
    val ICON_SIZE = 57
    val BUY_ROW_BOX = TapBox(865 + shift("BUY_ROW_BOX"), 1, 136, 38)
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
    val CONN_X = Pair(20, baseW - 20)
    val GOLD_BOX_DX = 22
    val GOLD_BOX_END_DX = -5
    val STONE_BOX_DX = 19
    val STONE_BOX_W = 119
    val DRAG_Y = Pair(149, 477)

    companion object {
        const val PC_W = 960
        const val PC_H = 540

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
        const val BLACK_MAX = 10

        const val TAP_BOX = 0.8
        val TAP_OFFSET_WIDE = Pair(40, 10)
        val SCROLL_OFFSET = Pair(25, 25)

        val PC = ShopLayout()

        fun forWidth(baseW: Int, anchors: Map<String, Anchor> = emptyMap()): ShopLayout =
            if (baseW == PC_W && anchors.isEmpty()) PC else ShopLayout(baseW, PC_H, anchors)

        val PANEL_SAFE_ZONE = Rect(8, 58, 298, 147)
    }
}
