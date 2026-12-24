package io.github.maiduchung2004.arkysuite

import io.github.maiduchung2004.arkysuite.core.bot.ToolRules

enum class ToolGroup(val titleRes: Int) {
    SHOP(R.string.group_shop),
    EVENT(R.string.group_event),
    BATTLE(R.string.group_battle),
}

enum class Tool(
    val key: String,
    val nameRes: Int,
    val group: ToolGroup,
    val descRes: Int,
    val iconRes: Int,
    private val released: Boolean = true,
    val needsAccessibility: Boolean = true,
    private val hasData: () -> Boolean = { true },
) {
    SECRET_SHOP("secret_shop", R.string.tool_secret_shop, ToolGroup.SHOP, R.string.desc_buys_covenant_mystic_friendship,
        R.drawable.ic_tool_shop),
    IDLE_FORGE("idle_forge", R.string.tool_idle_forge, ToolGroup.EVENT, R.string.desc_plays_the_event,
        R.drawable.ic_tool_forge),
    REPEAT_BATTLE("repeat_battle", R.string.tool_repeat_battle, ToolGroup.BATTLE, R.string.desc_repeat_battle,
        R.drawable.ic_tool_battle),
    LABYRINTH("labyrinth", R.string.tool_labyrinth, ToolGroup.BATTLE, R.string.laby_wip,
        R.drawable.ic_tool_labyrinth, released = false),
    DRAFT_HELPER("draft_helper", R.string.tool_draft_helper, ToolGroup.BATTLE, R.string.desc_draft_helper,
        R.drawable.ic_tool_draft, released = false, needsAccessibility = false, hasData = { DraftData.available });

    val isInDevelopment: Boolean get() = descRes == R.string.laby_wip

    companion object {
        val shown: List<Tool> by lazy { entries.filter { ToolRules.isShown(it.released, BuildConfig.DEBUG, it.hasData) } }

        fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP
    }
}
