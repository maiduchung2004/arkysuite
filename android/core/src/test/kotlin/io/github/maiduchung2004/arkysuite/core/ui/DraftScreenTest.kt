package io.github.maiduchung2004.arkysuite.core.ui

import io.github.maiduchung2004.arkysuite.core.errors.ErrorReportsCore
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class DraftScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val main = source("MainActivity.kt")
    private val service = source("OverlayService.kt")
    private val session = source("DraftSession.kt")
    private val start = body(service, "onStartCommand")

    private fun source(name: String) = File(src, name).readText()

    private fun strings(folder: String) = Regex("""<string name="(\w+)"[^>]*>(.*?)</string>""")
        .findAll(File(res, "$folder/strings.xml").readText()).associate { it.groupValues[1] to it.groupValues[2] }

    private fun body(code: String, name: String) = code.substringAfter("fun $name(", "").substringBefore("\n    }\n").also { assertTrue(it.isNotEmpty(), name) }

    private fun assertInOrder(code: String, vararg parts: String) {
        var from = 0
        for (part in parts) {
            val at = code.indexOf(part, from)
            assertTrue(at >= 0, "missing or too early: $part")
            from = at + part.length
        }
    }

    @Test fun exactWordsOfThePage() {
        val spec = mapOf(
            "tool_draft_helper" to ("Draft Helper" to null),
            "desc_draft_helper" to ("Suggests picks and bans in World Arena" to "Gợi ý pick và ban ở World Arena"),
            "draft_tab_draft" to ("Draft" to null),
            "draft_tab_heroes" to ("My heroes" to "Tướng của tôi"),
        )
        val english = strings("values")
        val vietnamese = strings("values-vi")
        for ((key, words) in spec) {
            assertEquals(words, english[key] to vietnamese[key], key)
            assertTrue("R.string.$key" in main + source("Tool.kt"), "R.string.$key is not used")
        }
    }

    @Test fun theDownloadQuestionNamesTheSourceTheSizeAndWhatIsSent() {
        for ((folder, promises) in mapOf(
            "values" to listOf("Nothing about you or the game is sent", "GitHub sees your IP address", "you can delete them at any time"),
            "values-vi" to listOf("không gửi gì về bạn hay game", "GitHub thấy địa chỉ IP của bạn", "bạn xoá lúc nào cũng được"),
        )) {
            val question = strings(folder).getValue("draft_pics_body")
            for (part in promises + listOf("GitHub (CeciliaBot/E7Assets-Temp)", "%1\$d", "%2\$s")) assertTrue(part in question, "$folder: $part")
        }
    }

    @Test fun theTabsShowTheDraftPagesAndNoHistory() {
        assertTrue("Tool.DRAFT_HELPER -> R.string.draft_tab_draft" in body(main, "refreshTopBar"))
        assertTrue("if (tool == Tool.DRAFT_HELPER) R.string.draft_tab_heroes else R.string.tab_history" in body(main, "refreshTopBar"))
        assertInOrder(body(main, "renderShopTab"), "renderPermissions()", "draftPages.addDraftTab()\n            return", "onStartTapped()")
        assertInOrder(body(main, "renderHistoryTab"), "draftPages.addHeroesTab()\n            return", "RunFiles.readHistory(")
    }

    @Test fun theStartButtonAsksTheDraftChecksFirst() {
        assertInOrder(source("DraftPages.kt"), "a.getString(R.string.btn_start_overlay)) { start() }", "DraftStart.check(a, otherToolRuns())", "DraftStartAnswer.READY -> openPanel()")
        assertTrue("OverlayService.runningTool.let { it != null && it != Tool.DRAFT_HELPER }" in main)
        assertEquals(1, Regex("""openPanel\(\)""").findAll(source("DraftPages.kt")).count())
    }

    @Test fun anotherToolKeepsItsPanel() {
        assertTrue("OverlayService.running && tool == Tool.DRAFT_HELPER -> R.string.msg_close_panel_first" in body(main, "pickTool"))
    }

    @Test fun theSessionStartsWithoutAPanelViewATapperOrAccessibility() {
        assertInOrder(start, "if (Prefs.tool(this) == Tool.DRAFT_HELPER) {", "startDraft(cap)", "return START_NOT_STICKY",
            "TapService.lostListeners.add(a11yLost)", "addPanel {")
        for (unwanted in listOf("PanelView", "Tapper", "TapService", "setKeepScreenOn", "enableDndIfWanted")) {
            assertFalse(unwanted in body(service, "startDraft"), unwanted)
        }
    }

    @Test fun losingAccessibilityStopsEveryOpenPanelAndDraftHelperNeverListensForIt() {
        val lost = service.substringAfter("private val a11yLost = Runnable {").substringBefore("\n    }\n")
        assertInOrder(lost, "if (!shuttingDown) {", "StopReason.A11Y_DISCONNECTED", "shutdown(null, reason)")
        assertFalse("mayRun" in lost)
        assertEquals(1, Regex("""lostListeners\.add\(""").findAll(service).count())
        assertInOrder(start, "startDraft(cap)", "return START_NOT_STICKY", "TapService.lostListeners.add(a11yLost)")
        assertTrue("fun mayRun() = ToolRules.mayRun(Prefs.tool(this).needsAccessibility, TapService.connected(connectionId))" in service)
    }

    @Test fun everyWayToStopReachesTheSession() {
        assertTrue(body(service, "requestStop").lines()[1].trim() == "draft?.let { it.stop(); return }", "one press ends it")
        assertTrue(body(service, "stopSessionNow").lines()[1].trim() == "draft?.stop(externalReason ?: StopReason.USER)")
        assertInOrder(body(service, "shutdown"), "externalReason = reason", "stopSessionNow()", "val t = sessionThread")
        assertInOrder(body(service, "startDraft"), "session.start()", "draft = session", "sessionThread = session.thread")
        assertInOrder(body(service, "onDraftEnd"), "draft = null", "sessionThread = null", "shutdown(null, null)")
    }

    @Test fun onlyAnErrorIsAnnounced() {
        val end = body(service, "onDraftEnd")
        val error = end.substringAfter("if (end.isError) {").substringBefore("\n        }")
        val announcements = listOf("postResult(true", "SoundAlert.play(this, true)")
        for (announcement in announcements) assertTrue(announcement in error && announcement !in end.replace(error, ""), announcement)
        assertTrue("if (end.isError && FeedbackCore.isReportableStop(end.reason))" in session)
    }

    @Test fun thePanelFollowsTheScreenAndHidesOverTheApp() {
        assertTrue(body(service, "checkResize").trimEnd().endsWith("draft?.screenChanged()"))
        assertTrue("draft?.settingsShown(visible)" in body(service, "onCreate"))
    }

    @Test fun nothingIsCountedReportedOrAddedToTheHistory() {
        val code = body(service, "startDraft") + body(service, "onDraftEnd") +
            src.listFiles { file -> file.name.startsWith("Draft") }!!.joinToString("\n") { it.readText() }
        for (unwanted in listOf("UsageStats", "ErrorReports", "appendRow", "History(", "setLastRun(")) assertFalse(unwanted in code, unwanted)
        val tool = FeedbackCore.toolName("draft_helper")
        assertFalse(tool in UsageStatsCore.ANDROID_TOOLS)
        assertNull(ErrorReportsCore.recordOf(tool, "1.9.0", IllegalStateException(), 0))
        assertNotNull(ErrorReportsCore.recordOf("secret-shop", "1.9.0", IllegalStateException(), 0))
    }

    @Test fun aReportOffersNoGamePictures() {
        val dialog = source("ReportDialog.kt")
        assertTrue("private val hasPictures = Prefs.tool(a) != Tool.DRAFT_HELPER" in dialog)
        assertTrue("isChecked = hasPictures && initialState?.pictures != false" in dialog)
        assertTrue("if (hasPictures) emptyList() else DraftData.reportDetails(a).lines()" in dialog)
        assertTrue("visibility = if (hasPictures) View.VISIBLE else View.GONE" in dialog)
        assertTrue("if (Prefs.tool(a) == Tool.DRAFT_HELPER) append('\\n').append(DraftData.reportDetails(a))" in source("BugReport.kt"))
    }

    @Test fun thePicturesComeFromOneHostOnly() {
        val core = File("src/main/kotlin/io/github/maiduchung2004/arkysuite/core/draft").listFiles()!!.toList()
        val app = src.listFiles { file -> file.name.startsWith("Draft") }!!.toList()
        val hosts = (core + app).flatMap { file -> Regex("""https?://[^"/]+""").findAll(file.readText()).map { it.value } }.toSet()
        assertEquals(setOf("https://raw.githubusercontent.com"), hosts)
    }
}
