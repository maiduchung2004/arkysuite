package io.github.maiduchung2004.arkysuite

/** A heading of the tool list in the drawer (SPEC 8.5), in this order. */
enum class ToolGroup(val titleRes: Int) {
    SHOP(R.string.group_shop),
    EVENT(R.string.group_event),
    BATTLE(R.string.group_battle),
}

/** The tools the app runs (pref "tool", SPEC 8.8). [key] is stored in the prefs and in history.csv's "tool" column.
 *  [group], [descRes] and [iconRes] place the tool in the drawer's list: a new tool needs only a new entry here. */
enum class Tool(val key: String, val nameRes: Int, val group: ToolGroup, val descRes: Int, val iconRes: Int) {
    SECRET_SHOP("secret_shop", R.string.tool_secret_shop, ToolGroup.SHOP, R.string.desc_buys_covenant_mystic_friendship,
        R.drawable.ic_tool_shop),
    IDLE_FORGE("idle_forge", R.string.tool_idle_forge, ToolGroup.EVENT, R.string.desc_plays_idle_forge,
        R.drawable.ic_tool_forge),
    REPEAT_BATTLE("repeat_battle", R.string.tool_repeat_battle, ToolGroup.BATTLE, R.string.desc_repeat_battle,
        R.drawable.ic_tool_battle);

    companion object {
        /** Unknown or missing keys (older prefs, history rows written before the tool column) are Secret Shop. */
        fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP
    }
}
