package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout

data class LabyrinthZone(val rect: Rect, val anchor: Anchor)

data class LabyrinthTap(
    val x: Int,
    val y: Int,
    val anchor: Anchor,
    val spread: Pair<Int, Int> = LabyrinthLayout.TAP_OFFSET,
)

enum class LabyrinthDir { N, E, W, S }

enum class LabyrinthPopup(val id: String) {
    CAMPING("camping"),
    WAYPOINT("waypoint"),
    PORTAL("portal"),
    OTHER("other"),
}

class LabyrinthLayout private constructor(val baseW: Int) {
    val baseH: Int = PC_H
    val bar: Int = maxOf(0, (baseW - MAX_CONTENT_W) / 2)
    val dxL: Int = bar
    val dxC: Int = (baseW - PC_W) / 2
    val dxR: Int = (baseW - bar) - PC_W

    fun dx(anchor: Anchor): Int = when (anchor) {
        Anchor.LEFT -> dxL
        Anchor.CENTER -> dxC
        Anchor.RIGHT -> dxR
    }

    fun region(zone: LabyrinthZone): Rect {
        val dx = dx(zone.anchor)
        val r = zone.rect
        return Rect(maxOf(0, r.x0 + dx), r.y0, minOf(baseW, r.x1 + dx), r.y1)
    }

    fun point(tap: LabyrinthTap): Pair<Int, Int> = Pair(tap.x + dx(tap.anchor), tap.y)

    companion object {
        const val PC_W = ShopLayout.PC_W
        const val PC_H = ShopLayout.PC_H
        const val MAX_CONTENT_W = 1184

        val PC = LabyrinthLayout(PC_W)

        fun forWidth(baseW: Int): LabyrinthLayout = if (baseW == PC_W) PC else LabyrinthLayout(baseW)

        fun panelSafeZone(baseW: Int): Rect = Rect(180 + (baseW - PC_W) / 2, 6, (baseW * 0.6).toInt(), 62)

        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("LABYRINTH" to Anchor.LEFT)

        private fun left(x0: Int, y0: Int, x1: Int, y1: Int) = LabyrinthZone(Rect(x0, y0, x1, y1), Anchor.LEFT)
        private fun center(x0: Int, y0: Int, x1: Int, y1: Int) = LabyrinthZone(Rect(x0, y0, x1, y1), Anchor.CENTER)
        private fun right(x0: Int, y0: Int, x1: Int, y1: Int) = LabyrinthZone(Rect(x0, y0, x1, y1), Anchor.RIGHT)

        val TAP_OFFSET = Pair(40, 10)

        val AREA_SELECT_TITLE_REGION = right(740, 62, 900, 86)
        val AREA_SELECT_NAME_REGION = right(744, 84, 896, 110)
        val TEAM_LABYRINTH_REGION = right(690, 58, 850, 82)
        val TEAM_AREA_REGION = right(690, 88, 800, 111)
        const val NAME_MATCH = 0.85

        val SELECT_TEAM_REGION = right(755, 472, 885, 518)
        val SELECT_TEAM = LabyrinthTap(820, 496, Anchor.RIGHT)
        val TEAM_START_REGION = right(785, 472, 855, 518)
        val TEAM_START = LabyrinthTap(818, 496, Anchor.RIGHT)
        val TEAM_TITLE_REGION = left(0, 45, 120, 107)
        val TEAM_POWER_REGION = left(184, 492, 300, 522)
        const val TEAM_POWER_DIFF = 2.0
        val AUTO_ASSIGN_REGION = center(395, 140, 565, 190)
        val SKIP_TUTORIAL_REGION = right(800, 0, PC_W, 55)
        val HUD_POTION_REGION = left(0, 455, 100, PC_H)
        val BATTLE_GLASS_REGION = left(0, 30, 55, 85)

        val COMPASS: Map<LabyrinthDir, Pair<Int, Int>> = linkedMapOf(
            LabyrinthDir.N to Pair(97, 190),
            LabyrinthDir.E to Pair(865, 190),
            LabyrinthDir.W to Pair(97, 380),
            LabyrinthDir.S to Pair(865, 380),
        )
        const val COMPASS_HALF = 22
        const val COMPASS_PAD = 20
        const val COMPASS_THRESHOLD = 0.6
        val COMPASS_SPREAD = Pair(8, 8)

        fun compassZone(dir: LabyrinthDir): LabyrinthZone {
            val (x, y) = COMPASS.getValue(dir)
            val reach = COMPASS_HALF + COMPASS_PAD
            return center(x - reach, y - reach, x + reach, y + reach)
        }

        val MINIMAP_TAP = LabyrinthTap(83, 47, Anchor.LEFT, Pair(6, 6))
        val MORALE_REGION = left(84, 98, 170, 126)
        const val MORALE_DIGIT_X0 = 40
        val TENT = LabyrinthTap(115, 505, Anchor.LEFT, Pair(8, 8))

        val NPC_BUBBLE_REGION = center(150, 150, 820, 440)
        const val NPC_BUBBLE_MATCH = 0.75
        const val NPC_TAP_DX = 40
        const val NPC_TAP_DY = 60
        val NPC_SPREAD = Pair(6, 6)
        val LBL_PORTAL_REGION = center(150, 110, 820, 330)
        const val LABEL_TAP_DY = 90
        val PORTAL_SPREAD = Pair(10, 10)
        const val FOUND_TAP_MAX_Y = PC_H - 30

        val POPUP_TITLE_REGION = center(380, 140, 580, 195)
        val POPUP_CANCEL_REGION = center(300, 340, 500, 405)
        val POPUP_CANCEL = LabyrinthTap(400, 371, Anchor.CENTER)
        val POPUP_CONFIRM = LabyrinthTap(561, 371, Anchor.CENTER)
        val POP_CONFIRM_REGION = center(505, 348, 620, 394)

        val MAP_CLOSE_REGION = right(690, 465, PC_W, 530)
        val MAP_CLOSE = LabyrinthTap(817, 497, Anchor.RIGHT)
        val MAP_LABEL_REGION = center(-200, 0, 680, PC_H)
        const val MAP_LABEL_MATCH = 0.70
        const val AREA2_PIN_DX = -70
        const val AREA2_PIN_DY = -34
        const val START_PIN_DX = 190
        const val START_PIN_DY = 149
        const val START_PIN_MATCH = 0.70
        const val PIN_SEARCH = 6
        const val PIN_BRIGHT = 0.75
        val MAP_N_BUTTON = LabyrinthTap(97, 144, Anchor.LEFT)
        const val PIN_COVER = COMPASS_HALF + 8
        val PIN_SPREAD = Pair(4, 4)

        val TOPBAR_REGION = right(728, 0, 840, 55)
        val TOPBAR_AT = LabyrinthTap(738, 8, Anchor.RIGHT)
        const val TOPBAR_NEAR = 3
        const val TOPBAR_MATCH = 0.8
        const val TOPBAR_WHITE = 185
        val AUTO_BTN = LabyrinthTap(845, 25, Anchor.RIGHT, Pair(3, 3))
        val AUTO_ICON = right(825, 5, 865, 45)
        const val AUTO_SPIN = 0.03
        val BATTLE_AUTO_REGION = right(815, 0, 875, 55)
        const val BATTLE_AUTO_THRESHOLD = 0.88
        const val BATTLE_AUTO_WHITE = 0.85
        val BATTLE_AUTO_SPREAD = Pair(6, 6)

        val CAMP_BACK_REGION = center(0, 0, 130, 60)
        val CAMP_BACK = LabyrinthTap(55, 25, Anchor.CENTER, Pair(6, 4))
        val CAMP_TOPIC_BACK = LabyrinthTap(55, 25, Anchor.LEFT, Pair(6, 4))
        val CAMP_LEFT_REGION = center(380, 475, 580, 520)
        val CAMP_BUBBLE_REGION = center(150, 150, 820, 440)
        const val CAMP_BUBBLE_LIMIT = 6
        const val CAMP_BUBBLE_DY = 45
        val CAMP_HERO_SPREAD = Pair(6, 6)
        val CAMP_TOPIC_REGION = right(610, 100, 810, 150)
        val CAMP_TOPICS: List<LabyrinthTap> = listOf(
            LabyrinthTap(710, 192, Anchor.RIGHT, Pair(20, 6)),
            LabyrinthTap(710, 298, Anchor.RIGHT, Pair(20, 6)),
        )
        const val TOPIC_ARROW_DY = 49
        val TOPIC_ARROW_X: List<Int> = listOf(706, 774, 841)
        const val TOPIC_ARROW_HALF_W = 10
        const val TOPIC_ARROW_HALF_H = 8
        const val TOPIC_ARROW_MIN = 15
        val DIALOG_MARK_REGION = center(440, 500, 520, PC_H)
        val DIALOG_TAP = LabyrinthTap(480, 470, Anchor.CENTER, Pair(30, 10))

        val CLEAR_REGION = center(380, 190, 585, 245)
        val CLEAR_TAP = LabyrinthTap(700, 250, Anchor.CENTER)
        val MVP_RESULTS_REGION = right(690, 465, 820, 525)
        val MVP_CONFIRM = LabyrinthTap(876, 495, Anchor.RIGHT)

        val FAILED_REGION = center(540, 95, 700, 140)
        val LEAVE_REGION = left(10, 465, 155, 525)
        val LEAVE = LabyrinthTap(85, 496, Anchor.LEFT, Pair(12, 6))
        val RETRY_REGION = right(840, 475, 925, 518)
        val RETRY_BOX = right(737, 472, 940, 520)
        val RETRY_FREE_REGION = right(755, 478, 830, 514)
        val RETRY = LabyrinthTap(880, 496, Anchor.RIGHT, Pair(15, 8))
        val RETRY_TITLE_REGION = center(420, 100, 540, 155)
        val RETRY_POP_CANCEL_REGION = center(305, 362, 450, 422)
        val RETRY_POP_FREE_REGION = center(470, 375, 545, 412)
        val RETRY_POP_CONFIRM = LabyrinthTap(592, 393, Anchor.CENTER, Pair(20, 6))
        val RETRY_POP_CANCEL = LabyrinthTap(377, 392, Anchor.CENTER, Pair(10, 6))

        val TAP_CLOSE_REGION = center(250, 120, 720, 530)
        val SKIP_CORNER_REGION = right(636, 0, PC_W, 90)
        val STORY_SPREAD = Pair(8, 6)
        val SKIP_TEXT_REGION = center(310, 215, 650, 270)
        val SKIP_BUTTONS_REGION = center(300, 310, 660, 380)
        val SKIP_CONFIRM = LabyrinthTap(560, 345, Anchor.CENTER)
        val CONNECTION_TAP = LabyrinthTap(199, 269, Anchor.CENTER)

        const val SCREEN_THRESHOLD = 0.75
        const val COVERED_BRIGHT = 0.7

        val ZONES: Map<String, LabyrinthZone> = linkedMapOf(
            "LABYRINTH_TITLE_REGIONS.area_select" to AREA_SELECT_TITLE_REGION,
            "LABYRINTH_TITLE_REGIONS.team" to TEAM_LABYRINTH_REGION,
            "AREA_NAME_REGIONS.area_select" to AREA_SELECT_NAME_REGION,
            "AREA_NAME_REGIONS.team" to TEAM_AREA_REGION,
            "SELECT_TEAM_REGION" to SELECT_TEAM_REGION,
            "TEAM_START_REGION" to TEAM_START_REGION,
            "TEAM_TITLE_REGION" to TEAM_TITLE_REGION,
            "TEAM_POWER_REGION" to TEAM_POWER_REGION,
            "AUTO_ASSIGN_REGION" to AUTO_ASSIGN_REGION,
            "SKIP_TUTORIAL_REGION" to SKIP_TUTORIAL_REGION,
            "HUD_POTION_REGION" to HUD_POTION_REGION,
            "BATTLE_GLASS_REGION" to BATTLE_GLASS_REGION,
            "MORALE_REGION" to MORALE_REGION,
            "NPC_BUBBLE_REGION" to NPC_BUBBLE_REGION,
            "LBL_PORTAL_REGION" to LBL_PORTAL_REGION,
            "POPUP_TITLE_REGION" to POPUP_TITLE_REGION,
            "POPUP_CANCEL_REGION" to POPUP_CANCEL_REGION,
            "POP_CONFIRM_REGION" to POP_CONFIRM_REGION,
            "MAP_CLOSE_REGION" to MAP_CLOSE_REGION,
            "MAP_LABEL_REGION" to MAP_LABEL_REGION,
            "TOPBAR_REGION" to TOPBAR_REGION,
            "AUTO_ICON" to AUTO_ICON,
            "BATTLE_AUTO_REGION" to BATTLE_AUTO_REGION,
            "CAMP_BACK_REGION" to CAMP_BACK_REGION,
            "CAMP_LEFT_REGION" to CAMP_LEFT_REGION,
            "CAMP_BUBBLE_REGION" to CAMP_BUBBLE_REGION,
            "CAMP_TOPIC_REGION" to CAMP_TOPIC_REGION,
            "DIALOG_MARK_REGION" to DIALOG_MARK_REGION,
            "CLEAR_REGION" to CLEAR_REGION,
            "MVP_RESULTS_REGION" to MVP_RESULTS_REGION,
            "FAILED_REGION" to FAILED_REGION,
            "LEAVE_REGION" to LEAVE_REGION,
            "RETRY_REGION" to RETRY_REGION,
            "RETRY_BOX" to RETRY_BOX,
            "RETRY_FREE_REGION" to RETRY_FREE_REGION,
            "RETRY_TITLE_REGION" to RETRY_TITLE_REGION,
            "RETRY_POP_CANCEL_REGION" to RETRY_POP_CANCEL_REGION,
            "RETRY_POP_FREE_REGION" to RETRY_POP_FREE_REGION,
            "TAP_CLOSE_REGION" to TAP_CLOSE_REGION,
            "SKIP_CORNER_REGION" to SKIP_CORNER_REGION,
            "SKIP_TEXT_REGION" to SKIP_TEXT_REGION,
            "SKIP_BUTTONS_REGION" to SKIP_BUTTONS_REGION,
        )

        val TAPS: Map<String, LabyrinthTap> = linkedMapOf(
            "SELECT_TEAM" to SELECT_TEAM,
            "TEAM_START" to TEAM_START,
            "MINIMAP_TAP" to MINIMAP_TAP,
            "TENT" to TENT,
            "POPUP_CANCEL" to POPUP_CANCEL,
            "POPUP_CONFIRM" to POPUP_CONFIRM,
            "MAP_CLOSE" to MAP_CLOSE,
            "AUTO_BTN" to AUTO_BTN,
            "CAMP_BACK" to CAMP_BACK,
            "CAMP_TOPIC_BACK" to CAMP_TOPIC_BACK,
            "DIALOG_TAP" to DIALOG_TAP,
            "CLEAR_TAP" to CLEAR_TAP,
            "MVP_CONFIRM" to MVP_CONFIRM,
            "LEAVE" to LEAVE,
            "RETRY" to RETRY,
            "RETRY_POP_CONFIRM" to RETRY_POP_CONFIRM,
            "RETRY_POP_CANCEL" to RETRY_POP_CANCEL,
            "SKIP_CONFIRM" to SKIP_CONFIRM,
        )

        val MARK_CENTERS: Map<String, LabyrinthTap> = linkedMapOf(
            "hud_potion" to LabyrinthTap(53, 508, Anchor.LEFT),
            "area_select_team" to LabyrinthTap(819, 495, Anchor.RIGHT),
            "team_start" to LabyrinthTap(820, 495, Anchor.RIGHT),
        )

        val MARKS: Map<String, LabyrinthZone> = linkedMapOf(
            "skip_text" to SKIP_TEXT_REGION,
            "skip_buttons" to SKIP_BUTTONS_REGION,
            "skip_btn" to SKIP_CORNER_REGION,
            "retry_title" to RETRY_TITLE_REGION,
            "retry_pop_cancel" to RETRY_POP_CANCEL_REGION,
            "auto_assign_title" to AUTO_ASSIGN_REGION,
            "pop_cancel" to POPUP_CANCEL_REGION,
            "pop_camping" to POPUP_TITLE_REGION,
            "pop_waypoint" to POPUP_TITLE_REGION,
            "pop_portal" to POPUP_TITLE_REGION,
            "skip_tutorial" to SKIP_TUTORIAL_REGION,
            "tap_close" to TAP_CLOSE_REGION,
            "map_close" to MAP_CLOSE_REGION,
            "camp_topic_title" to CAMP_TOPIC_REGION,
            "camp_back" to CAMP_BACK_REGION,
            "camp_left" to CAMP_LEFT_REGION,
            "dialog_mark" to DIALOG_MARK_REGION,
            "hud_potion" to HUD_POTION_REGION,
            "defeat_failed" to FAILED_REGION,
            "retry_btn" to RETRY_REGION,
            "leave_btn" to LEAVE_REGION,
            "battle_glass" to BATTLE_GLASS_REGION,
            "mvp_results" to MVP_RESULTS_REGION,
            "team_start" to TEAM_START_REGION,
            "team_title" to TEAM_TITLE_REGION,
            "area_select_team" to SELECT_TEAM_REGION,
            "clear_text" to CLEAR_REGION,
            "cmp_n" to compassZone(LabyrinthDir.N),
            "cmp_e" to compassZone(LabyrinthDir.E),
            "cmp_w" to compassZone(LabyrinthDir.W),
            "cmp_s" to compassZone(LabyrinthDir.S),
            "lbl_portal" to LBL_PORTAL_REGION,
            "npc_bubble" to NPC_BUBBLE_REGION,
            "map_area2_label" to MAP_LABEL_REGION,
            "pop_confirm" to POP_CONFIRM_REGION,
            "retry_free" to RETRY_FREE_REGION,
            "retry_pop_free" to RETRY_POP_FREE_REGION,
        )
    }
}

enum class LabyrinthScreen(val id: String) {
    CONNECTION("connection"),
    STORY_SKIP("story_skip"),
    SKIP("skip"),
    RETRY_POPUP("retry_popup"),
    AUTO_ASSIGN("auto_assign"),
    POPUP("popup"),
    TUTORIAL("tutorial"),
    TAP_CLOSE("tap_close"),
    MAP("map"),
    CAMP_TOPIC("camp_topic"),
    CAMP_SCENE("camp_scene"),
    CAMP_DIALOG("camp_dialog"),
    EXPLORE("explore"),
    DEFEAT("defeat"),
    BATTLE("battle"),
    MVP("mvp"),
    TEAM("team"),
    AREA_SELECT("area_select"),
    CLEAR("clear");

    companion object {
        val SURE_SCREENS: Set<LabyrinthScreen> = setOf(
            AREA_SELECT, TEAM, AUTO_ASSIGN, POPUP, RETRY_POPUP, STORY_SKIP, SKIP, TAP_CLOSE, MAP,
            CAMP_TOPIC, CAMP_SCENE, EXPLORE, DEFEAT, MVP, CLEAR,
        )
    }
}
