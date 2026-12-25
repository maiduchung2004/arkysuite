package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class ToolRulesTest {
    private class Declared(val key: String, private val entry: String) {
        val released = "released = false" !in entry

        fun says(text: String) = text in entry
    }

    private val app = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")

    private fun source(name: String) = File(app, name).readText()

    private val declared: List<Declared> = Regex("""\n    [A-Z_]+\("(\w+)",.*?\)[,;](?=\n)""", RegexOption.DOT_MATCHES_ALL)
        .findAll(source("Tool.kt")).map { Declared(it.groupValues[1], it.value) }.toList()

    private fun shownKeys(debugBuild: Boolean) =
        declared.filter { ToolRules.isShown(it.released, debugBuild) { true } }.map { it.key }

    @Test fun releaseBuildsListOnlyReleasedTools() {
        assertEquals(listOf("secret_shop", "idle_forge", "repeat_battle", "labyrinth", "draft_helper"), shownKeys(debugBuild = false))
    }

    @Test fun debugBuildsListEveryTool() {
        assertEquals(declared.map { it.key }, shownKeys(debugBuild = true))
        assertEquals(listOf("repeat_battle", "labyrinth", "draft_helper"), shownKeys(debugBuild = true).drop(2))
    }

    @Test fun aToolWithoutItsDataIsHidden() {
        for (released in listOf(true, false)) assertFalse(ToolRules.isShown(released, debugBuild = true) { false })
    }

    @Test fun aReleaseBuildDoesNotLookForTheDataOfAnUnreleasedTool() {
        assertFalse(ToolRules.isShown(released = false, debugBuild = false) { error("looked for the data") })
    }

    @Test fun aHiddenSavedChoiceOpensTheFirstTool() {
        val shown = listOf("secret_shop", "idle_forge", "repeat_battle")
        for (hidden in listOf("labyrinth", "draft_helper")) assertEquals("secret_shop", ToolRules.openTool(hidden, shown, "secret_shop"))
        assertEquals("repeat_battle", ToolRules.openTool("repeat_battle", shown, "secret_shop"))
        assertEquals("labyrinth", ToolRules.openTool("labyrinth", shownKeys(debugBuild = true), "secret_shop"))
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

    @Test fun releaseBuildsLeaveOutTheDataOfUnreleasedTools() {
        val gradle = File("../app/build.gradle.kts").readText()
        val folders = Regex("""val unreleasedToolData: List<String> = listOf\(([^)]*)\)""").find(gradle)!!.groupValues[1]
        val named = Regex("\"/(\\w+)/\\*\\*\"").findAll(folders).map { it.groupValues[1] }.toSet()
        val resources = File("build/resources/main").list()!!.toSet()
        val released = setOf("battle", "idleforge", "secretshop", "labyrinth", "draft")
        assertEquals(resources - released, named intersect resources)
        assertTrue("onVariants(selector().withBuildType(\"release\"))" in gradle)
    }
}
