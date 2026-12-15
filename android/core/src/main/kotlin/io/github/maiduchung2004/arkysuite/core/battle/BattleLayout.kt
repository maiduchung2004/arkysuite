package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

/**
 * Anchored base-frame layout for Auto Repeat Battle (`arb.py` `layout()`, `shift_reg`, `shift_pt` and all
 * regions/points/thresholds/timings). Base frame height is [PC_H] (540), standard 16:9 width is [PC_W] (960).
 */
class BattleLayout private constructor(val baseW: Int) {
    val baseH: Int = PC_H
    val bar: Int = maxOf(0, (baseW - MAX_CONTENT_W) / 2)
    val dxL: Int = bar
    val dxC: Int = (baseW - PC_W) / 2
    val dxR: Int = (baseW - bar) - PC_W

    fun shiftReg(region: Rect, dx: Int): Rect =
        Rect(maxOf(0, region.x0 + dx), region.y0, minOf(baseW, region.x1 + dx), region.y1)

    fun shiftL(region: Rect): Rect = shiftReg(region, dxL)
    fun shiftC(region: Rect): Rect = shiftReg(region, dxC)
    fun shiftR(region: Rect): Rect = shiftReg(region, dxR)

    fun shiftPt(point: Pair<Int, Int>, dx: Int): Pair<Int, Int> = Pair(point.first + dx, point.second)
    fun ptL(point: Pair<Int, Int>): Pair<Int, Int> = shiftPt(point, dxL)
    fun ptC(point: Pair<Int, Int>): Pair<Int, Int> = shiftPt(point, dxC)
    fun ptR(point: Pair<Int, Int>): Pair<Int, Int> = shiftPt(point, dxR)

    fun peLeifBox(): Rect = shiftC(PE_LEIF_BOX)
    fun peStoneBox(): Rect = Rect(PE_LEIF_BOX.x0 + dxC + PE_STONE_DX, PE_LEIF_BOX.y0, PE_LEIF_BOX.x1 + dxC + PE_STONE_DX, PE_LEIF_BOX.y1)

    companion object {
        const val PC_W = ShopLayout.PC_W
        const val PC_H = ShopLayout.PC_H
        const val MAX_CONTENT_W = 1184

        val PC = BattleLayout(PC_W)

        fun forWidth(baseW: Int): BattleLayout = if (baseW == PC_W) PC else BattleLayout(baseW)

        fun panelSafeZone(baseW: Int): Rect = Rect(180, 6, (baseW * 0.6).toInt(), 62)

        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("BATTLE" to Anchor.LEFT)

        // Ready screen (L / R)
        val READY_TITLE_REGION = Rect(0, 0, 140, 60)
        val START_REGION = Rect(775, 462, 920, 528)
        val START_BTN = Pair(845, 495)
        val AUTO_REGION = Rect(516, 382, 686, 463)
        val NO_SUPPORTER_REGION = Rect(516, 298, 686, 468)
        val NO_SUPPORTER_ALLOWED_REGION = Rect(520, 346, 680, 411)

        // Inventory full popup (C)
        val INV_TITLE_REGION = Rect(335, 130, 625, 205)
        val INV_BUTTONS_REGION = Rect(220, 330, 740, 418)

        // Connection Unlocked popup (C)
        val CONN_UNLOCK_TITLE_REGION = Rect(335, 110, 625, 185)
        val CONN_UNLOCK_OK_REGION = Rect(380, 345, 580, 430)
        val CONN_UNLOCK_OK = Pair(480, 388)

        // Story Team screen (L / C)
        val STORY_TEAM_REGION = Rect(105, 52, 300, 96)
        val STORY_TEAM_SLOTS_REGION = Rect(130, 180, 500, 410)
        const val STORY_TEAM_YELLOW_PX = 500

        // Auto always on (R)
        const val READY_AUTO_DX = 99
        val READY_AUTO_SPREAD = Pair(8, 4)
        val BATTLE_AUTO_REGION = Rect(805, 0, 885, 60)
        const val BATTLE_AUTO_THRESHOLD = 0.90
        const val BATTLE_AUTO_EVERY_MS = 1_200L
        val BATTLE_AUTO_SPREAD = Pair(6, 6)

        // Purchase / Insufficient Energy popup (C)
        val PE_SUBTITLE_REGION = Rect(258, 154, 706, 214)
        val PE_BUTTONS_REGION = Rect(298, 377, 666, 448)
        val PE_LEIF_REGION = Rect(278, 223, 378, 314)
        val PE_STONE_REGION = Rect(491, 223, 592, 314)
        val PE_LEIF_BOX = Rect(286, 231, 458, 327)
        const val PE_STONE_DX = 215
        val PE_LEIF_OPTION = Pair(373, 273)
        val PE_CANCEL = Pair(400, 413)
        val PE_BUY = Pair(560, 413)

        // Post-battle screens (C / R / L)
        val CLEAR_REGION = Rect(362, 293, 607, 378)
        val CLEAR_TOP_REGION = Rect(362, 169, 607, 264)
        val CLEAR_TAP = Pair(696, 249)

        val RESULT_CONFIRM_REGION = Rect(785, 452, PC_W, PC_H)
        val RESULT_DETAILS_REGION = Rect(670, 452, 835, PC_H)
        val RESULT_CONFIRM = Pair(875, 494)

        val TRY_AGAIN_REGION = Rect(824, 462, PC_W, 533)
        val LEAVE_LOBBY_REGION = Rect(0, 452, 289, PC_H)
        val LEAVE_BTN = Pair(81, 495)
        val TRY_AGAIN = Pair(884, 495)

        val SUPPORTER_TITLE_REGION = Rect(139, 39, 416, 115)
        val SELECT_TEAM_REGION = Rect(730, 462, 895, PC_H)
        val SELECT_TEAM = Pair(810, 498)
        val SUPPORTER_READY_HEART_REGION = Rect(565, 137, 665, 230)

        // Stage info (Episode) (R / L)
        val STAGE_READY_REGION = Rect(765, 457, PC_W, PC_H)
        val STAGE_ICONS_REGION = Rect(586, 452, 766, PC_H)
        val STAGE_READY = Pair(843, 497)
        val NEXT_STAGE_BTN = Pair(41, 249)
        val NEXT_STAGE_SPREAD = Pair(12, 12)
        val STAGE_TITLE_REGION = Rect(66, 154, 243, 197)
        const val STAGE_CHANGED_DIFF = 8.0

        // Quick Battling (R)
        val QUICK_REGION = Rect(775, 452, PC_W, PC_H)
        val QUICK_TOGGLE = Pair(926, 497)
        val QUICK_SPREAD = Pair(8, 8)

        // Friend request popup (C)
        val FRIEND_TITLE_REGION = Rect(397, 94, 567, 170)
        val FRIEND_TEXT_REGION = Rect(298, 159, 666, 234)
        val FRIEND_BUTTONS_REGION = Rect(288, 353, 676, 443)
        val FRIEND_CANCEL = Pair(400, 396)

        // Tap to close popup (C)
        val TAP_CLOSE_REGION = Rect(248, 119, 716, 528)

        // Story dialog Skip (R / C)
        val SKIP_CORNER_REGION = Rect(636, 0, PC_W, 90)
        val STORY_SPREAD = Pair(8, 6)
        val SKIP_TEXT_REGION = Rect(308, 208, 656, 279)
        val SKIP_BUTTONS_REGION = Rect(298, 303, 666, 388)
        val SKIP_CONFIRM = Pair(560, 345)

        // Friendly Stage (C)
        val CLEAR_PORTAL_REGION = Rect(400, 140, 560, 270)
        val CLEAR_PORTAL_TAP = Pair(478, 255)
        val CLEAR_PORTAL_TITLE_REGION = Rect(380, 130, 580, 195)
        val CLEAR_PORTAL_BUTTONS_REGION = Rect(295, 325, 665, 415)
        val STOP_EXPLORING_BTN = Pair(560, 370)
        val FRIENDLY_DIR_REGIONS: Map<String, Rect> = linkedMapOf(
            "N" to Rect(60, 154, 130, 224),
            "W" to Rect(60, 348, 130, 418),
            "E" to Rect(829, 154, 899, 224),
            "S" to Rect(829, 348, 899, 418),
        )
        const val FRIENDLY_DIR_THRESHOLD = 0.72
        const val FRIENDLY_DIR_RED_PX = 20
        val FRIENDLY_DIR_SPREAD = Pair(12, 12)

        // Connection error band tap (C)
        val CONNECTION_TAP = Pair(199, 269)

        // Thresholds
        const val SCREEN_THRESHOLD = 0.75
        const val ICON_THRESHOLD = 0.80
        const val COVERED_BRIGHT = 0.7
        const val BORDER_ON = 140.0
        const val STILL_DIFF = 2.0
        val TAP_OFFSET = Pair(40, 10)
    }
}

enum class BattleScreen(val id: String) {
    CONNECTION("connection"),
    ENERGY_POPUP("energy_popup"),
    INVENTORY_FULL("inventory_full"),
    CONNECTION_UNLOCKED("connection_unlocked"),
    STORY_SKIP("story_skip"),
    SKIP("skip"),
    FRIEND("friend"),
    CLEAR_PORTAL_POPUP("clear_portal_popup"),
    TAP_CLOSE("tap_close"),
    QUICK("quick"),
    STORY_TEAM("story_team"),
    READY("ready"),
    COVERED("covered"),
    SUPPORTER("supporter"),
    STAGE("stage"),
    RESULT("result"),
    TRY_AGAIN("try_again"),
    CLEAR("clear"),
    CLEAR_PORTAL("clear_portal"),
    FRIENDLY_DIR("friendly_dir");

    companion object {
        val START_SCREENS: Set<BattleScreen> = setOf(
            READY, STORY_TEAM, TRY_AGAIN, SUPPORTER, STAGE, QUICK, ENERGY_POPUP,
            TAP_CLOSE, FRIEND, CONNECTION_UNLOCKED, RESULT, CLEAR_PORTAL_POPUP,
            CLEAR_PORTAL, FRIENDLY_DIR,
        )

        val SURE_SCREENS: Set<BattleScreen> = START_SCREENS + setOf(
            INVENTORY_FULL, STORY_SKIP, SKIP, CLEAR,
        )
    }
}
