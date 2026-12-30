package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class ToolRulesTest {
    private class Declared(val key: String, private val entry: String) {
        fun says(text: String) = text in entry
    }

    private val app = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")

    private fun source(name: String) = File(app, name).readText()

    private val declared: List<Declared> = Regex("""\n    [A-Z_]+\("(\w+)",.*?\)[,;](?=\n)""", RegexOption.DOT_MATCHES_ALL)
        .findAll(source("Tool.kt")).map { Declared(it.groupValues[1], it.value) }.toList()

    @Test fun releaseAndDebugBuildsListTheSameTools() {
        assertEquals(listOf("secret_shop", "idle_forge", "repeat_battle", "labyrinth", "draft_helper"), declared.map { it.key })
        assertTrue("val shown: List<Tool> by lazy { entries.filter { it.hasData() } }" in source("Tool.kt"))
        assertFalse("BuildConfig" in source("Tool.kt"))
        assertFalse("resources.excludes.addAll" in File("../app/build.gradle.kts").readText())
    }

    @Test fun aHiddenSavedChoiceOpensTheFirstTool() {
        val shown = listOf("secret_shop", "idle_forge", "repeat_battle")
        for (hidden in listOf("labyrinth", "draft_helper")) assertEquals("secret_shop", ToolRules.openTool(hidden, shown, "secret_shop"))
        assertEquals("repeat_battle", ToolRules.openTool("repeat_battle", shown, "secret_shop"))
        assertEquals("labyrinth", ToolRules.openTool("labyrinth", declared.map { it.key }, "secret_shop"))
    }

    @Test fun historyRowsOfAHiddenToolStayItsOwn() {
        val row = HistoryCsv.formatLabyrinthRow("20261223_120000", LabyrinthStats(battles = 4), "stop_laby_done", "labyrinth")
        val keyOf = { raw: String? -> declared.firstOrNull { it.key == raw }?.key ?: "secret_shop" }
        val rows = HistoryCsv.parseRows(listOf(HistoryCsv.HEADER, row))
        assertEquals(0, HistoryCsv.filterForTool(rows, "secret_shop", keyOf, 20).size)
        assertEquals(1, HistoryCsv.filterForTool(rows, "labyrinth", keyOf, 20).size)
        assertTrue("fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP" in source("Tool.kt"))
    }

    @Test fun listsAndTheSavedChoiceAreFiltered() {
        val files = app.listFiles { file -> file.extension == "kt" }!!
        assertEquals(emptyList(), files.filter { it.name != "Tool.kt" && Regex("""\bTool\.entries\b""").containsMatchIn(it.readText()) }.map { it.name })
        assertTrue("ToolRules.openTool(Tool.of(sp(ctx).getString(TOOL, null)), Tool.shown, Tool.SECRET_SHOP)" in source("Prefs.kt"))
        val readers = files.filter { Regex("""getString\((Prefs\.)?TOOL,""").containsMatchIn(it.readText()) }.map { it.name }
        assertEquals(listOf("Prefs.kt"), readers)
    }

    @Test fun onlyAToolThatNeverTapsRunsWithoutAccessibility() {
        assertTrue(ToolRules.mayRun(needsAccessibility = true, connected = true))
        assertFalse(ToolRules.mayRun(needsAccessibility = true, connected = false))
        assertTrue(ToolRules.mayRun(needsAccessibility = false, connected = false))
    }

    @Test fun onlyDraftHelperAsksForNoAccessibilityAndHidesWithoutItsData() {
        for (rule in listOf("needsAccessibility = false", "hasData = { DraftData.available }")) {
            assertEquals(listOf("draft_helper"), declared.filter { it.says(rule) }.map { it.key }, rule)
        }
    }

    @Test fun plannedToolsAppearInDrawerWithoutChangingRunnableTools() {
        val toolKt = source("Tool.kt")
        assertTrue("GEAR(R.string.group_gear)" in toolKt)
        assertTrue("PlannedTool(R.string.tool_arena, ToolGroup.BATTLE, R.drawable.ic_tool_arena)" in toolKt)
        assertTrue("PlannedTool(R.string.tool_gear_check, ToolGroup.GEAR, R.drawable.ic_tool_gear)" in toolKt)
        val res = File("../app/src/main/res")
        for (path in listOf("drawable/ic_tool_arena.xml", "drawable/ic_tool_gear.xml",
                "drawable-xhdpi/ic_tool_arena_art.png", "drawable-xhdpi/ic_tool_gear_art.png")) {
            assertTrue(File(res, path).isFile, path)
        }
        val en = File(res, "values/strings.xml").readText()
        val vi = File(res, "values-vi/strings.xml").readText()
        for (key in listOf("group_gear", "tool_arena", "tool_gear_check", "msg_tool_wip")) {
            assertTrue("""name="$key"""" in en, "en $key")
        }
        assertTrue("""name="group_gear">Trang bị<""" in vi)
        assertTrue("""name="msg_tool_wip">Bản này chưa có tool này.<""" in vi)
        val main = source("MainActivity.kt")
        assertTrue("val planned = PLANNED_TOOLS.filter { it.group == group }" in main)
        assertTrue(".sortedBy { getString(it.first) }" in main)
        assertTrue("drawerRow(tool.iconRes, tool.nameRes, R.string.laby_wip, inDevelopment = true, selected = false, running = false)" in main)
        assertTrue(".setMessage(R.string.msg_tool_wip)" in main)
    }
}
