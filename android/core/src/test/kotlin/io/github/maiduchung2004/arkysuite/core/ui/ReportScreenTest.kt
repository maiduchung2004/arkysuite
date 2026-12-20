package io.github.maiduchung2004.arkysuite.core.ui

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** Report a problem / Send feedback sent in the app (specs/SPEC_FEEDBACK.md, 20/12): the dialog's words match the
 *  spec in both languages, the email way is gone (strings, code, manifest <queries>), and a debug build never sends. */
class ReportScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")

    private fun strings(folder: String): Map<String, String> {
        val text = File(res, "$folder/strings.xml").readText().replace(Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL), "")
        val entry = Regex("""<string\b[^>]*\bname="(\w+)"[^>]*>(.*?)</string>""", RegexOption.DOT_MATCHES_ALL)
        return entry.findAll(text).associate { it.groupValues[1] to it.groupValues[2] }
    }

    /** key -> (EN, VI), as in the spec's tables ({placeholders} as Android format arguments). */
    private val spec = mapOf(
        "tab_report_problem" to ("Report a problem" to "Báo lỗi"),
        "tab_send_feedback" to ("Send feedback" to "Góp ý"),
        "label_summary" to ("Summary" to "Tóm tắt"),
        "label_what_happened" to ("What happened? (optional)" to "Chuyện gì đã xảy ra? (không bắt buộc)"),
        "hint_what_you_were_doing" to ("What you were doing, and what the tool did differently than expected" to
            "Bạn đang làm gì, tool làm gì khác với mong đợi"),
        "label_your_feedback" to ("Your feedback" to "Góp ý của bạn"),
        "opt_attach_report_file" to ("Attach the report file" to "Gửi kèm file báo lỗi"),
        "opt_add_game_screenshots" to ("Add game screenshots (they show player names)" to
            "Kèm ảnh chụp game (có tên người chơi)"),
        "opt_dont_ask_today" to ("Don\\'t ask again today" to "Không hỏi lại trong hôm nay"),
        "btn_report_problem" to ("Report" to "Báo lỗi"),
        "label_email_for_reply" to ("Email for a reply (optional)" to "Email để tác giả trả lời (không bắt buộc)"),
        "note_only_developer_reads_details" to ("Only the developer reads it; it is not public. The version and device " +
            "info are sent with it, no need to write them." to
            "Chỉ tác giả đọc được, không công khai. Phiên bản và thông tin máy được gửi kèm, không cần ghi."),
        "note_only_developer_reads" to ("Only the developer reads it; it is not public." to
            "Chỉ tác giả đọc được, không công khai."),
        "btn_send" to ("Send" to "Gửi"),
        "btn_send_again" to ("Send again" to "Gửi lại"),
        "status_sending" to ("Sending…" to "Đang gửi…"),
        "status_uploading" to ("Uploading the file… %1\$d%%" to "Đang tải file lên… %1\$d%%"),
        "err_write_summary" to ("Please write a short summary." to "Hãy viết tóm tắt lỗi."),
        "err_write_feedback" to ("Please write your feedback." to "Hãy viết góp ý của bạn."),
        "err_no_connection" to ("Could not send: no internet connection. Check your connection, then press Send again." to
            "Không gửi được: không có kết nối mạng. Kiểm tra mạng rồi bấm Gửi lại."),
        "err_too_many_reports" to ("Too many reports from this network. Wait a few minutes, then send again." to
            "Đang có quá nhiều báo lỗi từ mạng này. Đợi vài phút rồi gửi lại."),
        "err_reports_paused" to ("Reports are paused for now. Try again later, or report on GitHub." to
            "Chỗ nhận báo lỗi đang tạm nghỉ. Thử lại sau, hoặc báo trên GitHub."),
        "err_could_not_send_code" to ("Could not send (code %1\$d). Send again, or report on GitHub." to
            "Không gửi được (mã %1\$d). Gửi lại, hoặc báo trên GitHub."),
        "err_test_builds_do_not_send" to ("Test builds do not send reports. Please report on GitHub." to
            "Bản thử nghiệm không gửi báo lỗi. Hãy báo trên GitHub."),
        "title_sent_reference" to ("Sent. Reference: %1\$s" to "Đã gửi. Mã: %1\$s"),
        "note_thanks_every_report" to ("Thank you! Every report and idea is read. If you left an email, the developer " +
            "may reply by email." to
            "Cảm ơn bạn! Tác giả đọc mọi báo lỗi và góp ý. Nếu bạn để email, tác giả có thể trả lời qua email."),
        "btn_copy_reference" to ("Copy reference" to "Chép mã"),
        "msg_copied" to ("Copied" to "Đã chép"),
        "link_report_github" to ("Report publicly on GitHub" to "Báo công khai trên GitHub"),
        "link_feedback_github" to ("Post publicly on GitHub" to "Góp ý công khai trên GitHub"),
    )

    @Test
    fun dialogWordsMatchTheSpec() {
        val en = strings("values")
        val vi = strings("values-vi")
        for ((key, words) in spec) {
            assertEquals(words.first, en[key], "values/strings.xml $key")
            assertEquals(words.second, vi[key], "values-vi/strings.xml $key")
        }
        for (s in listOf(en, vi)) {
            val big = requireNotNull(s["err_report_file_too_big"])
            assertTrue("%1\$s MB" in big && "9 MB" in big, big)
        }
    }

    @Test
    fun everyNewStringIsUsed() {
        val code = src.listFiles { f -> f.extension == "kt" }!!.joinToString("\n") { it.readText() }
        for (key in spec.keys + listOf("err_report_file_too_big", "intro_ideas_welcome", "note_diag_contents")) {
            assertTrue("R.string.$key" in code, "R.string.$key is not used")
        }
    }

    @Test
    fun emailWayIsGone() {
        for (folder in listOf("values", "values-vi")) {
            val s = strings(folder)
            for (key in listOf("btn_send_email", "note_email_private", "msg_no_email_app", "msg_zip_too_big",
                               "report_subject", "report_what_happened", "report_steps", "note_github_public",
                               "report_title")) {
                assertFalse(key in s, "$folder/strings.xml still has $key")
            }
        }
        val manifest = File("../app/src/main/AndroidManifest.xml").readText()
        assertFalse("mailto" in manifest, "the manifest still queries email apps")
        val report = File(src, "BugReport.kt").readText() + File(src, "ReportDialog.kt").readText()
        for (gone in listOf("const val EMAIL", "arkysuite@gmail.com", "ACTION_SEND", "emailApps", "sendEmail")) {
            assertFalse(gone in report, "BugReport still has $gone")
        }
    }

    @Test
    fun debugBuildsNeverSend() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("FeedbackCore.base(BuildConfig.DEBUG)" in dialog, "the dialog must ask FeedbackCore.base for the address")
        assertFalse("LIVE_BASE" in dialog, "the dialog must not use the live address directly")
    }

    @Test
    fun releaseVersionIsWhatTheWorkerTakes() {
        // the Worker answers 400 to any version not like 1.9.0 (SPEC_FEEDBACK.md §2), so every report would fail
        val gradle = File("../app/build.gradle.kts").readText()
        val name = requireNotNull(Regex("""versionName\s*=\s*"([^"]+)"""").find(gradle)) { "no versionName" }.groupValues[1]
        assertTrue(Regex("""^\d{1,5}\.\d{1,5}\.\d{1,5}$""").matches(name), "versionName $name")
        assertFalse("versionNameSuffix" in gradle, "a versionName suffix would break the report version")
    }
}
