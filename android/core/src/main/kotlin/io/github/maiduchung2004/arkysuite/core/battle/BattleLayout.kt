package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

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

        val START_REGION = Rect(775, 462, 920, 528)
        val START_BTN = Pair(845, 495)

        val INV_BUTTONS_REGION = Rect(220, 330, 740, 418)

        val OK_POPUP_REGION = Rect(380, 345, 580, 430)
        val OK_POPUP_BTN = Pair(480, 388)

        val CUTSCENE_HINT_REGION = Rect(300, 478, 660, 516)
        val CUTSCENE_RING_REGION = Rect(380, 0, 700, 260)
        const val CUTSCENE_THRESHOLD = 0.85

        /** Holds no button on any screen of a run: a tap there is the only one on an unknown picture. */
        val CUTSCENE_TAP = Pair(400, 90)
        val CUTSCENE_TAP_SPREAD = Pair(30, 4)
        val CUTSCENE_PRESS = Pair(480, 270)

        val STORY_TEAM_REGION = Rect(105, 52, 300, 96)
        val STORY_TEAM_SLOTS_REGION = Rect(130, 180, 500, 410)
        const val STORY_TEAM_YELLOW_PX = 500

        val BATTLE_AUTO_REGION = Rect(805, 0, 885, 60)
        const val BATTLE_AUTO_THRESHOLD = 0.88
        const val BATTLE_AUTO_WHITE = 0.85
        const val BATTLE_AUTO_EVERY_MS = 10_000L
        const val BATTLE_AUTO_AGAIN_MS = 1_200L
        const val BATTLE_AUTO_STILL_MS = 600L
        const val BATTLE_AUTO_STILL_LOOKS = 5
        val BATTLE_AUTO_STILL_GAP_MS = 50L..150L
        val BATTLE_AUTO_SPREAD = Pair(6, 6)

        val PE_SUBTITLE_REGION = Rect(258, 154, 706, 214)
        val PE_BUTTONS_REGION = Rect(298, 377, 666, 448)
        val PE_LEIF_REGION = Rect(278, 223, 378, 314)
        val PE_STONE_REGION = Rect(491, 223, 592, 314)
        val PE_LEIF_BOX = Rect(286, 231, 458, 327)
        const val PE_STONE_DX = 215
        val PE_LEIF_OPTION = Pair(373, 273)
        val PE_LEIF_OWNED = Rect(295, 309, 450, 325)
        const val OWNED_CHANGED_LEVEL = 48
        const val OWNED_CHANGED_PX = 3
        val PE_CANCEL = Pair(400, 413)
        val PE_BUY = Pair(560, 413)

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

        val SELECT_TEAM_REGION = Rect(730, 462, 895, PC_H)
        val SELECT_TEAM = Pair(810, 498)
        val SUPPORTER_READY_HEART_REGION = Rect(565, 137, 665, 230)

        val STAGE_READY_REGION = Rect(765, 457, PC_W, PC_H)
        val STAGE_ICONS_REGION = Rect(586, 452, 766, PC_H)
        val STAGE_READY = Pair(843, 497)
        val STAGE_TITLE_REGION = Rect(70, 162, 243, 185) // 1-line stage title band (number + name)
        val STAGE_CLEARED_REGION = Rect(44, 176, 74, 206) // Green checkmark badge on bottom-right of selected circle
        const val STAGE_BELOW_THRESHOLD = 22.0
        val STAGE_BELOW_CENTERS_X = intArrayOf(40, 44, 48, 51)
        val STAGE_BELOW_CENTERS_Y = intArrayOf(248, 250, 252, 254)
        // 36 (dxi, dyi, dxo, dyo) integer offsets for ring r_in=17, r_out=21
        val STAGE_BELOW_RING_PTS = intArrayOf(
            17, 0, 21, 0, 17, 3, 21, 4, 16, 6, 20, 7, 15, 8, 18, 10, 13, 11, 16, 13, 11, 13, 13, 16,
            9, 15, 11, 18, 6, 16, 7, 20, 3, 17, 4, 21, 0, 17, 0, 21, -3, 17, -4, 21, -6, 16, -7, 20,
            -8, 15, -10, 18, -11, 13, -13, 16, -13, 11, -16, 13, -15, 8, -18, 10, -16, 6, -20, 7, -17, 3, -21, 4,
            -17, 0, -21, 0, -17, -3, -21, -4, -16, -6, -20, -7, -15, -8, -18, -10, -13, -11, -16, -13, -11, -13, -13, -16,
            -9, -15, -11, -18, -6, -16, -7, -20, -3, -17, -4, -21, 0, -17, 0, -21, 3, -17, 4, -21, 6, -16, 7, -20,
            9, -15, 11, -18, 11, -13, 13, -16, 13, -11, 16, -13, 15, -9, 18, -11, 16, -6, 20, -7, 17, -3, 21, -4,
        )
        const val STAGE_CHANGED_DIFF = 8.0
        const val STAGE_CHANGED_LEVEL = 48
        const val STAGE_CHANGED_PX = 15

        val QUICK_REGION = Rect(775, 452, PC_W, PC_H)
        val QUICK_TOGGLE = Pair(926, 497)
        val QUICK_SPREAD = Pair(8, 8)

        val FRIEND_BUTTONS_REGION = Rect(288, 353, 676, 443)
        val FRIEND_CANCEL = Pair(400, 396)

        val WANTED_BUTTONS_REGION = Rect(421, 388, 763, 473)
        /** Go and the trash button stand beside it and are never tapped. */
        val WANTED_CONFIRM = Pair(521, 430)

        val TAP_CLOSE_REGION = Rect(248, 119, 716, 528)
        val RANK_UP_REGION = Rect(415, 130, 545, 200)
        val RANK_UP_TAP = Pair(478, 520)
        val RANK_UP_SPREAD = Pair(6, 4)

        val SKIP_CORNER_REGION = Rect(636, 0, PC_W, 90)
        val SKIP_TUTORIAL_REGION = Rect(800, 0, PC_W, 55)
        val QUICK_MENU_CLOSE_REGION = Rect(895, 0, PC_W, 55)
        val QUICK_MENU_MARK_REGION = Rect(810, 410, 955, 475)
        val QUICK_MENU_SPREAD = Pair(6, 6)
        val STORY_SPREAD = Pair(8, 6)
        val SKIP_TEXT_REGION = Rect(308, 208, 656, 279)
        val SKIP_BUTTONS_REGION = Rect(298, 303, 666, 388)
        val SKIP_CONFIRM = Pair(560, 345)

        val CLEAR_PORTAL_REGION = Rect(400, 140, 560, 270)
        val CLEAR_PORTAL_TAP = Pair(478, 255)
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

        val NPC_BUBBLE_REGION = Rect(400, 180, 560, 230)

        /** The "..." bubble turns half transparent once the NPC was talked to (at most 0.74; before: at least 0.90). */
        const val NPC_LIT = 0.82
        val NPC_SPREAD = Pair(6, 3)

        val TALK_ARROW_REGION = Rect(468, 510, 492, 540)
        const val TALK_ARROW_THRESHOLD = 0.85
        val TALK_TAP = Pair(480, 522)
        val TALK_SPREAD = Pair(30, 4)
        val TALK_LINE_REGION = Rect(150, 432, 810, 508)
        const val TALK_LINE_WHITE = 200
        const val TALK_LINE_CHANGED_PX = 60

        val NEW_ALLY_REGION = Rect(762, 468, 940, 526)
        val NEW_ALLY_CONFIRM = Pair(850, 496)

        val BATTLE_HUD_REGION = Rect(866, 2, 952, 50)
        const val BATTLE_HUD_WHITE = 170

        /** Other screens: at most 0.62. */
        const val BATTLE_HUD_THRESHOLD = 0.75

        val CONNECTION_TAP = Pair(199, 269)

        const val SCREEN_THRESHOLD = 0.75

        /** A popup known by its buttons alone: the words on them must match (Cancel / Buy reads 0.90 as Cancel / Send). */
        const val BUTTON_THRESHOLD = 0.93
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
    OK_POPUP("ok_popup"),
    STORY_SKIP("story_skip"),
    SKIP("skip"),
    SKIP_TUTORIAL("skip_tutorial"),
    FRIEND("friend"),
    WANTED_POSTER("wanted_poster"),
    CLEAR_PORTAL_POPUP("clear_portal_popup"),
    TAP_CLOSE("tap_close"),
    RANK_UP("rank_up"),
    QUICK_MENU("quick_menu"),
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
    FRIENDLY_DIR("friendly_dir"),
    NEW_ALLY("new_ally");

    companion object {
        val START_SCREENS: Set<BattleScreen> = setOf(
            READY, STORY_TEAM, TRY_AGAIN, SUPPORTER, STAGE, QUICK, ENERGY_POPUP,
            TAP_CLOSE, FRIEND, WANTED_POSTER, OK_POPUP, RESULT, CLEAR_PORTAL_POPUP,
            CLEAR_PORTAL, FRIENDLY_DIR, NEW_ALLY,
        )

        val SURE_SCREENS: Set<BattleScreen> = START_SCREENS + setOf(
            INVENTORY_FULL, STORY_SKIP, SKIP, SKIP_TUTORIAL, CLEAR, RANK_UP, QUICK_MENU,
        )
    }
}
