package io.github.maiduchung2004.arkysuite.core.ui

import io.github.maiduchung2004.arkysuite.core.errors.ErrorReportsCore
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class LabyrinthScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val main = File(src, "MainActivity.kt").readText()
    private val service = File(src, "OverlayService.kt").readText()
    private val panel = File(src, "PanelView.kt").readText()

    private fun strings(folder: String) = Regex("""<string name="(\w+)"[^>]*>(.*?)</string>""")
        .findAll(File(res, "$folder/strings.xml").readText()).associate { it.groupValues[1] to it.groupValues[2] }

    private fun body(code: String, name: String) = code.substringAfter("fun $name(").substringBefore("\n    }\n")

    @Test fun everyTextTheToolLooksUpByNameIsThereAndKept() {
        val core = File("src/main/kotlin/io/github/maiduchung2004/arkysuite/core/labyrinth")
        val code = core.listFiles { file -> file.extension == "kt" }!!.joinToString("\n") { it.readText() }
        val names = Regex("\"@?((?:log|wait|err|stop|what)_\\w+)\"").findAll(code).map { it.groupValues[1] }.toSet()
        assertTrue(names.size > 25 && "what_laby_minimap" in names, "$names")
        val kept = Regex("""@string/(\w+)\*""").findAll(File(res, "raw/keep.xml").readText()).map { it.groupValues[1] }.toList()
        for (folder in listOf("values", "values-vi")) assertEquals(emptySet(), names - strings(folder).keys, folder)
        assertEquals(emptyList(), names.filter { name -> kept.none { name.startsWith(it) } })
    }

    @Test fun exactWordsOfThePage() {
        val spec = mapOf(
            "tab_laby" to ("Exploration" to "Khám phá"),
            "laby_wip" to ("Work in progress" to "Đang phát triển"),
            "laby_route_scope" to ("Tirel Castle in Chaos · Area 1 (Hall of Silence)" to "Tirel Castle in Chaos · Area 1 (Hall of Silence)"),
            "opt_laby_camp" to ("Camp once when Morale ≤" to "Cắm trại một lần khi Morale ≤"),
            "err_laby_camp_morale" to ("Whole number from -50 to 50." to "Số nguyên từ -50 đến 50."),
            "desc_labyrinth" to ("Clears Tirel Castle in Chaos, Area 1" to "Đi hết Tirel Castle in Chaos, Khu 1"),
        )
        val en = strings("values")
        val vi = strings("values-vi")
        for ((key, words) in spec) {
            assertEquals(words, en[key] to vi[key], key)
            assertTrue("R.string.$key" in main + File(src, "Tool.kt").readText(), "R.string.$key is not used")
        }
    }

    @Test fun moraleTakesAMinusShowsZeroAndIsIgnoredWhileCampingIsOff() {
        val field = body(main, "signedField")
        assertTrue("TYPE_NUMBER_FLAG_SIGNED" in field && "setText(NumFmt.number(value.toLong()))" in field && "hint = null" in field)
        val cards = body(main, "addLabyrinthCards")
        assertTrue("signedField(ls.campMorale)" in cards && "moraleField.isEnabled = on" in cards && "markField(moraleField, null)" in cards)
        assertTrue("NumFmt.parseWhole(moraleField.text.toString(), LabyrinthSettings.CAMP_MORALE_RANGE)" in cards)
        assertTrue("if (!f.edit.isEnabled) return true" in body(main, "commitField"))
    }

    @Test fun anUnreadMoraleIsADashEverywhere() {
        assertTrue("ifBlank { LabyrinthStats.NO_DATA }" in main.substringAfter("fun lastMorale(").substringBefore("\n"))
        assertEquals(3, Regex("""lastMorale\(r\)""").findAll(main).count(), "reason, last run and history row")
        assertTrue("setLabyrinthCounters(\"0\", LabyrinthStats.NO_DATA)" in service)
        assertTrue("setLabyrinthCounters(NumFmt.number(s.battles.toLong()), s.moraleText)" in service)
    }

    @Test fun stopReachesTheRunningTool() {
        for (field in Regex("""@Volatile private var (\w*[bB]ot): \w+\? = null""").findAll(service).map { it.groupValues[1] }) {
            assertEquals(1, Regex("""\b$field\?\.stop\(\)""").findAll(service).count(), "$field first press")
            assertEquals(2, Regex("""\b$field\?\.stopNow\(\)""").findAll(service).count(), "$field second press and closing")
            assertTrue("        $field = null\n" in body(service, "onSessionEnd"), "$field is kept after the run")
        }
        assertTrue("labyrinthBot = b" in body(service, "runLabyrinthSession"))
    }

    @Test fun theEndIsNamedByItsResult() {
        assertTrue("when (RunResult.of(reason))" in body(service, "showEndTexts"))
    }

    @Test fun nothingIsCountedOrReportedForThisTool() {
        val session = body(service, "runLabyrinthSession")
        assertFalse("UsageStats" in session || "ErrorReports" in session)
        val tool = FeedbackCore.toolName("labyrinth")
        assertFalse(tool in UsageStatsCore.ANDROID_TOOLS)
        assertNull(ErrorReportsCore.recordOf(tool, "1.9.0", IllegalStateException(), 0))
    }

    @Test fun thePanelStaysInItsOwnZoneWithTheWidestNumbers() {
        assertTrue("sessionTool == Tool.LABYRINTH -> placeInZone(v, p, g, LabyrinthLayout.panelSafeZone(g.baseW)" in service)
        assertTrue("currentTool == Tool.LABYRINTH) { fitLabyrinthCompact(" in panel)
        val fit = body(panel, "fitLabyrinthCompact")
        assertTrue(fit.indexOf("WIDE_MORALE") in 0 until fit.indexOf("setPairWidth(compactPair.measuredWidth)"), "the line keeps the widest width")
    }
}
