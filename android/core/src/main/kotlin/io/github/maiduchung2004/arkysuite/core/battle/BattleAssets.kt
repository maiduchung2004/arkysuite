package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import java.io.IOException
import java.io.InputStream

class BattleAssets(val t: Map<String, Img>) {
    operator fun get(name: String): Img = t[name] ?: throw IllegalArgumentException("no battle template $name")

    val grayDir: Map<String, Img> by lazy {
        val out = LinkedHashMap<String, Img>(4)
        for (dir in listOf("N", "W", "E", "S")) {
            val key = "dir_${dir.lowercase()}"
            t[key]?.let { out[dir] = Gray.bgr2gray(it) }
        }
        out
    }

    companion object {
        const val ROOT = "/battle/"

        val NAMES = listOf(
            "ready_title", "start_btn", "start_quest_btn",
            "inv_title", "inv_buttons", "conn_unlock_title", "conn_unlock_ok", "story_team_badge",
            "battle_auto_off",
            "pe_subtitle", "pe_leif", "pe_stone", "pe_buttons",
            "clear_text", "clear_text_top", "result_confirm", "result_details", "try_again", "leave_lobby",
            "supporter_title", "select_team", "tap_close", "rank_up", "stage_ready", "stage_view_story", "stage_icons", "stage_cleared",
            "supporter_ready_heart", "quick_btn", "quick_toggle_on", "friend_title", "friend_text", "friend_buttons",
            "skip_btn", "skip_tutorial", "skip_text", "skip_buttons",
            "quick_menu_close", "quick_menu_mark",
            "clear_portal", "clear_portal_title", "clear_portal_buttons", "dir_n", "dir_w", "dir_e", "dir_s",
        )

        val shared: BattleAssets by lazy { load() }

        fun load(): BattleAssets {
            val out = LinkedHashMap<String, Img>(NAMES.size)
            for (name in NAMES) {
                val file = "$name.img"
                out[name] = stream(file).use { E7Im.read(it) }
            }
            return BattleAssets(out)
        }

        private fun stream(name: String): InputStream =
            BattleAssets::class.java.getResourceAsStream(ROOT + name) ?: throw IOException("missing resource $ROOT$name")
    }
}
