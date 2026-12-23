package io.github.maiduchung2004.arkysuite.core.labyrinth

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

class TapTable(private val width: Int, private val settings: LabyrinthSettings) {
    class Row(val name: String, val x: Int, val y: Int, val dx: Int, val dy: Int)

    private val bar = max(0, (width - 1184) / 2)
    private val left = bar
    private val center = (width - 960) / 2
    private val right = width - bar - 960

    private val steps = listOf("NW" to 'N', "NEWS" to 'N', "S" to 'S', "NEWS" to 'W', "NEW" to 'W', "E" to 'E', "NEW" to 'N')
    private val buttons = mapOf('N' to Pair(97, 190), 'E' to Pair(865, 190), 'W' to Pair(97, 380), 'S' to Pair(865, 380))

    fun rows(p: Scene, leaving: Boolean): List<Row> {
        val out = ArrayList<Row>()
        fun row(name: String, x: Int, y: Int, dx: Int = 40, dy: Int = 10) = out.add(Row(name, x, y, dx, dy))
        val (sx, sy) = p.shift
        when (p.screen) {
            LabyrinthScreen.AREA_SELECT -> if (p.names) row(SELECT_TEAM, 820 + right, 496)
            LabyrinthScreen.TEAM -> if (p.names) row(START, 818 + right, 496)
            LabyrinthScreen.EXPLORE -> {
                if (p.topbar) row(AUTO, 845 + right, 25, 3, 3)
                if (settings.camp && !leaving) row(CAMP, 115 + left, 505, 8, 8)
                if (leaving) row(MINIMAP, 83 + left, 47, 6, 6)
                val shown = p.compass.map { it.name.single() }.toSet()
                for ((ways, go) in steps.distinct()) {
                    val (x, y) = buttons.getValue(go)
                    if (!leaving && ways.toSet() == shown) row("$go", x + center + sx, y + sy, 8, 8)
                }
                if (!leaving) p.bubble?.let { (x, y) -> row(NPC, x + 40, min(510, y + 60), 6, 6) }
                p.portal?.let { (x, y) -> row(PORTAL, x, min(510, y + 90), 10, 10) }
            }
            LabyrinthScreen.POPUP -> {
                val wanted = when (p.kind) {
                    LabyrinthPopup.CAMPING -> settings.camp && !leaving
                    LabyrinthPopup.WAYPOINT -> leaving && p.confirm
                    LabyrinthPopup.PORTAL -> true
                    else -> false
                }
                if (wanted) row(POPUP_CONFIRM, 561 + center, 371)
                if (p.kind != null && p.kind != LabyrinthPopup.OTHER) row(POPUP_CANCEL, 400 + center, 371)
            }
            LabyrinthScreen.CAMP_SCENE -> {
                for ((x, y) in p.heroes) row(HERO, x, y + 45, 6, 6)
                row(CAMP_BACK, 55 + center, 25, 6, 4)
            }
            LabyrinthScreen.CAMP_TOPIC -> {
                if (p.goodTopic) row(TOPIC, 710 + right, 298, 20, 6)
                row(TOPIC_BACK, 55 + left, 25, 6, 4)
            }
            LabyrinthScreen.CAMP_DIALOG -> row(DIALOGUE, 480 + center, 470, 30, 10)
            LabyrinthScreen.TAP_CLOSE -> row(TAP_CLOSE, 479 + center + sx, 430 + sy)
            LabyrinthScreen.SKIP -> row(SKIP, 915 + right + sx, 29 + sy, 8, 6)
            LabyrinthScreen.STORY_SKIP -> row(SKIP_CONFIRM, 560 + center, 345)
            LabyrinthScreen.TUTORIAL -> row(SKIP_TUTORIAL, 871 + right + sx, 25 + sy, 8, 6)
            LabyrinthScreen.BATTLE -> if (!p.battleAuto) row(BATTLE_AUTO, 845 + right + sx, 25 + sy, 6, 6)
            LabyrinthScreen.DEFEAT -> {
                if (p.free && !leaving) row(RETRY, 880 + right, 496, 15, 8)
                if (p.leave && (leaving || !p.free)) row(LEAVE, 85 + left, 496, 12, 6)
            }
            LabyrinthScreen.RETRY_POPUP -> {
                if (p.free && !leaving) row(RETRY_CONFIRM, 592 + center, 393, 20, 6)
                row(RETRY_CANCEL, 377 + center, 392, 10, 6)
            }
            LabyrinthScreen.MAP -> {
                if (leaving) row(PIN, 321 + center + sx, 260 + sy, 4, 4)
                row(MAP_CLOSE, 817 + right, 497)
            }
            LabyrinthScreen.CLEAR -> row(CLEAR, 700 + center, 250)
            LabyrinthScreen.MVP -> row(RESULT_CONFIRM, 876 + right, 495)
            LabyrinthScreen.CONNECTION -> row(RECONNECT, 199 + center, 269)
            LabyrinthScreen.AUTO_ASSIGN, null -> {}
        }
        return out
    }

    fun nameOf(tap: SentTap, leaving: Boolean): String? = rows(tap.picture, leaving).firstOrNull {
        abs(tap.x - it.x) <= (if (settings.tapOffset) it.dx.toDouble() else 0.0) + ROUNDING &&
            abs(tap.y - it.y) <= (if (settings.tapOffset) it.dy.toDouble() else 0.0) + ROUNDING
    }?.name

    companion object {
        const val ROUNDING = 0.01
        const val SELECT_TEAM = "Select Team"
        const val START = "Start"
        const val AUTO = "Auto"
        const val CAMP = "Camp"
        const val MINIMAP = "Minimap"
        const val NPC = "NPC"
        const val PORTAL = "Clear Portal"
        const val POPUP_CONFIRM = "Popup Confirm"
        const val POPUP_CANCEL = "Popup Cancel"
        const val HERO = "Hero"
        const val CAMP_BACK = "Leave the camp"
        const val TOPIC = "Topic"
        const val TOPIC_BACK = "Back from topics"
        const val DIALOGUE = "Dialogue"
        const val TAP_CLOSE = "Tap to close"
        const val SKIP = "Skip"
        const val SKIP_CONFIRM = "Skip question, Confirm"
        const val SKIP_TUTORIAL = "Skip Tutorial"
        const val BATTLE_AUTO = "Battle Auto"
        const val RETRY = "Retry"
        const val RETRY_CONFIRM = "Retry question, Confirm"
        const val RETRY_CANCEL = "Retry question, Cancel"
        const val LEAVE = "Leave"
        const val PIN = "Starting pin"
        const val MAP_CLOSE = "Map, Close"
        const val CLEAR = "CLEAR"
        const val RESULT_CONFIRM = "Result, Confirm"
        const val RECONNECT = "Lost connection"
        val DIRECTIONS = setOf("N", "E", "W", "S")
        val ALL = DIRECTIONS + setOf(
            SELECT_TEAM, START, AUTO, CAMP, MINIMAP, NPC, PORTAL, POPUP_CONFIRM, POPUP_CANCEL, HERO, CAMP_BACK, TOPIC, TOPIC_BACK,
            DIALOGUE, TAP_CLOSE, SKIP, SKIP_CONFIRM, SKIP_TUTORIAL, BATTLE_AUTO, RETRY, RETRY_CONFIRM, RETRY_CANCEL, LEAVE, PIN,
            MAP_CLOSE, CLEAR, RESULT_CONFIRM, RECONNECT,
        )
    }
}
