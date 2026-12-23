package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import java.io.IOException
import java.io.InputStream

class LabyrinthAssets(val t: Map<String, Img>, val digits: Img) {
    operator fun get(name: String): Img = t[name] ?: throw IllegalArgumentException("no labyrinth template $name")

    companion object {
        const val ROOT = "/labyrinth/"
        const val DIGITS = "digits"

        val NAMES = listOf(
            "area_select_team", "team_start", "team_title", "auto_assign_title", "skip_tutorial",
            "cmp_n", "cmp_e", "cmp_w", "cmp_s", "hud_potion", "topbar", "npc_bubble", "lbl_portal",
            "pop_camping", "pop_cancel", "pop_portal", "pop_waypoint", "pop_confirm", "map_close", "map_pin",
            "map_area2_label", "camp_back", "camp_left", "camp_bubble", "camp_topic_title", "dialog_mark",
            "tap_close", "clear_text", "mvp_results", "defeat_failed", "retry_btn", "retry_free", "leave_btn",
            "retry_title", "retry_pop_free", "retry_pop_cancel", "battle_glass", "battle_auto_off",
            "skip_btn", "skip_text", "skip_buttons",
        )

        val NAME_PICTURES = listOf(
            "area_title_a", "area_title_b", "area_name_a", "area_name_b",
            "team_title_a", "team_title_b", "team_name_a", "team_name_b",
        )

        val shared: LabyrinthAssets by lazy { load() }

        fun load(): LabyrinthAssets {
            val out = LinkedHashMap<String, Img>()
            for (name in NAMES + NAME_PICTURES) out[name] = read(name)
            return LabyrinthAssets(out, read(DIGITS))
        }

        private fun read(name: String): Img = stream("$name.img").use { E7Im.read(it) }

        private fun stream(name: String): InputStream =
            LabyrinthAssets::class.java.getResourceAsStream(ROOT + name) ?: throw IOException("missing resource $ROOT$name")
    }
}
