package io.github.maiduchung2004.arkysuite

enum class ToolGroup(val titleRes: Int) {
    SHOP(R.string.group_shop),
    EVENT(R.string.group_event),
    BATTLE(R.string.group_battle),
}

enum class Tool(val key: String, val nameRes: Int, val group: ToolGroup, val descRes: Int, val iconRes: Int) {
    SECRET_SHOP("secret_shop", R.string.tool_secret_shop, ToolGroup.SHOP, R.string.desc_buys_covenant_mystic_friendship,
        R.drawable.ic_tool_shop),
    IDLE_FORGE("idle_forge", R.string.tool_idle_forge, ToolGroup.EVENT, R.string.desc_plays_idle_forge,
        R.drawable.ic_tool_forge),
    REPEAT_BATTLE("repeat_battle", R.string.tool_repeat_battle, ToolGroup.BATTLE, R.string.desc_repeat_battle,
        R.drawable.ic_tool_battle);

    companion object {
        fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP
    }
}
