package io.github.maiduchung2004.arkysuite.core.ui

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class SendErrorsScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val main = File(src, "MainActivity.kt").readText()
    private val dialogs = File(src, "MainDialogs.kt").readText()
    private val reports = File(src, "ErrorReports.kt").readText()
    private val version = Regex("""versionName = "([0-9.]+)"""").find(File("../app/build.gradle.kts").readText())!!.groupValues[1]

    private fun strings(folder: String) = Regex("""<string name="(\w+)">(.*?)</string>""")
        .findAll(File(res, "$folder/strings.xml").readText()).associate { it.groupValues[1] to it.groupValues[2] }

    @Test
    fun wordsMatchTheSpec() {
        val spec = mapOf(
            "menu_send_errors" to ("Send errors automatically" to "Gửi lỗi tự động"),
            "send_errors_desc" to ("Helps the developer fix the most common errors first." to
                "Giúp tác giả biết lỗi nào nhiều người gặp để sửa trước."),
            "btn_turn_on" to ("Turn on" to "Bật"),
        )
        val en = strings("values")
        val vi = strings("values-vi")
        for ((key, words) in spec) {
            assertEquals(words.first, en[key], "values/strings.xml $key")
            assertEquals(words.second, vi[key], "values-vi/strings.xml $key")
        }
        assertEquals(
            listOf(
                "• Sent only when a tool hits a program error: error type, place in the code, tool name, platform, and app version.",
                "• Never sent: the error message, an install ID, your account, device name, screenshots, logs, or game actions.",
                "• Example: IllegalStateException · fx:b:2 · Secret Shop · Android · $version",
                "• You can turn this off at any time.",
            ),
            en.getValue("send_errors_details").split("\\n"),
        )
        assertEquals(
            listOf(
                "• Chỉ gửi khi tool gặp lỗi chương trình: loại lỗi, vị trí trong mã, tên tool, nền tảng và phiên bản.",
                "• Không gửi: nội dung lỗi, mã cài đặt, tài khoản, tên thiết bị, ảnh chụp, log hay thao tác game.",
                "• Ví dụ: IllegalStateException · fx:b:2 · Secret Shop · Android · $version",
                "• Bạn có thể tắt bất cứ lúc nào.",
            ),
            vi.getValue("send_errors_details").split("\\n"),
        )
    }

    @Test
    fun rowSitsUnderUsageStatisticsAndOnlyTheDialogTurnsItOn() {
        val menu = main.substringAfter("private fun showOverflowMenu(").substringBefore("\n    }\n")
        val groups = menu.split("listOf(").drop(2)
            .map { group -> Regex("""R\.string\.(\w+)""").findAll(group).map { it.groupValues[1] }.toList() }
        assertEquals(
            listOf(
                listOf("menu_language", "menu_notify_updates"),
                listOf("menu_check_updates", "menu_download_page"),
                listOf("menu_check_report"),
                listOf("menu_usage_stats", "menu_send_errors"),
                listOf("menu_support"),
            ),
            groups,
        )
        assertTrue("if (errors) ErrorReports.setEnabled(this, false) else showSendErrorsDialog()" in menu)
        val on = Regex("""ErrorReports\.setEnabled\(\w+, true\)""")
        assertEquals(0, on.findAll(main).count())
        assertEquals(1, on.findAll(dialogs).count())
        assertTrue("setPositiveButton(R.string.btn_turn_on) { _, _ -> turnOn() }" in dialogs)
        assertEquals(1, Regex("""turnOn\(\)""").findAll(dialogs).count())
    }

    @Test
    fun theSwitchAndTheQueueAreSavedByTheTestedStoreAtOnce() {
        assertTrue("store = SavedErrorStore(PrefsValues(ctx.applicationContext))" in reports)
        val write = reports.substringAfter("override fun write(").substringBefore("\n        }\n")
        assertTrue("edit(commit = true)" in write && "null -> remove(key)" in write)
        assertTrue("Prefs.sp(ctx).all[key]" in reports)
    }

    @Test
    fun debugBuildsNeverSend() {
        assertTrue("endpointProvider = { if (BuildConfig.DEBUG) \"\" else ENDPOINT }" in reports)
        assertEquals(2, Regex("""\bENDPOINT\b""").findAll(reports).count())
    }

    @Test
    fun crashHandlerIsInstalledFirstAndDoesNoNetwork() {
        val app = File(src, "ArkyApp.kt").readText()
        assertEquals("ErrorReports.installCrashHandler(this)",
            app.substringAfter("super.onCreate()\n").lineSequence().first().trim())
        val install = reports.substringAfter("fun installCrashHandler(").substringBefore("\n    }\n")
        assertTrue("record(app, " in install && "sendQueued" !in install && "report(" !in install)
        assertTrue("\n        ErrorReports.sendQueued(this)\n" in main.substringAfter("fun onCreate(").substringBefore("    }\n\n"),
            "a screen restored after a crash must send too")
    }

    @Test
    fun sessionReportsAfterItsOwnLog() {
        val service = File(src, "OverlayService.kt").readText()
        val caught = service.substringAfter("} catch (e: Throwable) {\n                reason = StopReason.UNEXPECTED")
            .substringBefore("} finally {")
        assertTrue(caught.indexOf("log.trace { RunLogLines.stack(e) }") in 0 until caught.indexOf("ErrorReports.report(this, tool, e)"))
        for (tool in listOf("SECRET_SHOP", "IDLE_FORGE", "REPEAT_BATTLE")) {
            assertTrue("onError = { onBotError(Tool.$tool, io.log, it) }" in service, tool)
        }
        val fromBot = service.substringAfter("private fun onBotError(").substringBefore("\n    }\n")
        assertTrue(fromBot.indexOf("RunLogLines.stack(error)") in
            0 until fromBot.indexOf("if (tool != Tool.LABYRINTH) ErrorReports.report(this, tool, error)"))
    }
}
