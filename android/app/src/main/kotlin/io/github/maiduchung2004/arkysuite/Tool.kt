package io.github.maiduchung2004.arkysuite

enum class ToolGroup(val titleRes: Int) {
    SHOP(R.string.group_shop),
    EVENT(R.string.group_event),
    BATTLE(R.string.group_battle),
    GEAR(R.string.group_gear),
}

enum class Tool(
    val key: String,
    val nameRes: Int,
    val group: ToolGroup,
    val descRes: Int,
    val iconRes: Int,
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
        R.drawable.ic_tool_labyrinth),
    DRAFT_HELPER("draft_helper", R.string.tool_draft_helper, ToolGroup.BATTLE, R.string.desc_draft_helper,
        R.drawable.ic_tool_draft, needsAccessibility = false, hasData = { DraftData.available });

    val isInDevelopment: Boolean get() = descRes == R.string.laby_wip

    companion object {
        val shown: List<Tool> by lazy { entries.filter { it.hasData() } }

        fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP
    }
}

data class PlannedTool(val nameRes: Int, val group: ToolGroup, val iconRes: Int)

val PLANNED_TOOLS = listOf(
    PlannedTool(R.string.tool_arena, ToolGroup.BATTLE, R.drawable.ic_tool_arena),
    PlannedTool(R.string.tool_gear_check, ToolGroup.GEAR, R.drawable.ic_tool_gear),
)
