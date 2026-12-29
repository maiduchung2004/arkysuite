package io.github.maiduchung2004.arkysuite.core.ui

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ReportScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")

    private fun strings(folder: String): Map<String, String> {
        val text = File(res, "$folder/strings.xml").readText().replace(Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL), "")
        val entry = Regex("""<string\b[^>]*\bname="(\w+)"[^>]*>(.*?)</string>""", RegexOption.DOT_MATCHES_ALL)
        return entry.findAll(text).associate { it.groupValues[1] to it.groupValues[2] }
    }

    private val spec = mapOf(
        "tab_report_problem" to ("Report a problem" to "Báo lỗi"),
        "tab_send_feedback" to ("Send feedback" to "Góp ý"),
        "label_summary" to ("Summary (required)" to "Tóm tắt (bắt buộc)"),
        "label_what_happened" to ("What happened? (optional)" to "Chuyện gì đã xảy ra? (không bắt buộc)"),
        "label_report_run" to ("Run" to "Lần chạy"),
        "btn_share_report" to ("Share / Report" to "Chia sẻ/Báo lỗi"),
        "label_your_feedback" to ("Your feedback (required)" to "Góp ý của bạn (bắt buộc)"),
        "opt_attach_report_file" to ("Attach the report file" to "Gửi kèm file báo lỗi"),
        "opt_add_game_screenshots" to ("Add game screenshots" to "Kèm ảnh chụp game"),
        "note_screen_when_stopped" to ("The screen when the tool stopped. Pictures sent: %1\$d." to
            "Màn hình lúc tool dừng. Số ảnh sẽ gửi: %1\$d."),
        "cd_screen_when_stopped" to ("The screen when the tool stopped" to "Màn hình lúc tool dừng"),
        "cd_screen_when_stopped_enlarge" to ("The screen when the tool stopped. Tap to enlarge" to
            "Màn hình lúc tool dừng. Chạm để xem lớn"),
        "opt_dont_ask_today" to ("Don\\'t ask again today" to "Không hỏi lại trong hôm nay"),
        "btn_report_problem" to ("Report" to "Báo lỗi"),
        "label_email_for_reply" to ("Email for a reply (optional)" to "Email nhận trả lời (không bắt buộc)"),
        "label_nickname" to ("Leaderboard nickname (optional)" to "Biệt danh trên BXH (không bắt buộc)"),
        "note_only_developer_reads_details" to ("Only the developer reads it; it is not public. The version and device " +
            "info are sent with it, no need to write them." to
            "Chỉ tác giả đọc được, không công khai. Phiên bản và thông tin máy được gửi kèm, không cần ghi."),
        "note_only_developer_reads" to ("Only the developer reads it; it is not public." to
            "Chỉ tác giả đọc được, không công khai."),
        "note_text_received_file_fixed" to ("The text has been received. Send again sends this same file." to
            "Phần chữ đã được nhận. Gửi lại sẽ gửi đúng file này."),
        "note_sent_without_file" to ("No report file was attached: there is no run yet." to
            "Không có file báo lỗi kèm theo: chưa có lần chạy nào."),
        "err_report_file_not_made" to ("Nothing was sent: the report file could not be created (%1\$s). Send again, or untick " +
            "the report file to send only the text." to
            "Chưa gửi gì: không tạo được file báo lỗi (%1\$s). Hãy gửi lại, hoặc bỏ tích file báo lỗi để chỉ gửi phần chữ."),
        "err_file_could_not_be_created" to ("The file could not be created: %1\$s" to "Không tạo được file: %1\$s"),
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
        "note_thanks_every_report" to ("Thank you! Every report and idea is read. Keep this reference to check its status " +
            "and any reply. If you left an email, the developer may reply by email." to
            "Cảm ơn bạn! Tác giả đọc mọi báo lỗi và góp ý. Giữ mã này để xem trạng thái và câu trả lời. " +
            "Nếu bạn để email, tác giả có thể trả lời qua email."),
        "btn_check_status" to ("Check status" to "Xem trạng thái"),
        "menu_check_report" to ("Check a report…" to "Tra cứu báo cáo…"),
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
    fun fileErrorsAreNotSwallowed() {
        val report = File(src, "BugReport.kt").readText()
        assertTrue("R.string.err_file_could_not_be_created, FeedbackCore.fileErrorText(error)" in report)
        assertFalse("zipRunAsync" in report, "zipRunAsync hides why the file could not be created")
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("if (withPictures) loaded.pictures else emptyList()).getOrThrow()" in dialog)
        assertFalse("File error" in dialog)
    }

    @Test
    fun boxesAreLockedWhileSendingAndOnceTheFileIsFixed() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("val free = !sending && !fixed" in dialog)
        assertTrue("attach.isEnabled = free" in dialog)
        assertTrue("pictures.isEnabled = attach.isEnabled && attach.isChecked" in dialog)
        assertEquals(1, Regex("""attach\.isEnabled = """).findAll(dialog).count())
        assertEquals(1, Regex("""pictures\.isEnabled = """).findAll(dialog).count())
    }

    @Test
    fun picturesAreTickedAtFirstAndARestoredChoiceIsKept() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("val pictures: Boolean = true," in dialog)
        assertTrue("pictures = b.getBoolean(KEY_PICTURES, true)" in dialog && "putBoolean(KEY_PICTURES, pictures)" in dialog)
        assertTrue("isChecked = hasPictures && initialState?.pictures != false" in dialog)
        val switch = dialog.substringAfter("private fun setKind(").substringBefore("\n    }\n")
        assertFalse("pictures" in switch, "switching the kind must keep the box as it is")
    }

    @Test
    fun theShownPictureAndNumberAreTheOnesInTheFile() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("getString(R.string.note_screen_when_stopped, loaded.pictures.size)" in dialog)
        assertTrue("val picture = loaded.preview?.takeIf { hasPictures }" in dialog)
        assertTrue("val isPictureSent = attach.isChecked && pictures.isChecked && initialState?.accepted == null" in dialog)
        val data = File(src, "ReportData.kt").readText()
        assertTrue("ReportPictures.choose(" in data)
        assertTrue("if (preview == null) emptyList() else pictures" in data, "a picture nobody can see must not be sent")
    }

    @Test
    fun thePublicFileNeverHasPictures() {
        val github = File(src, "BugReport.kt").readText().substringAfter("internal fun github(").substringBefore("fun saveTo(")
        assertTrue("Screens.zipReportBlocking(app, ReportData.runs(app, tool, selectedRunId).sent, emptyList())" in github)
    }

    @Test
    fun everyRunSaysItsVersionAndSettingsFirst() {
        val session = File(src, "OverlayService.kt").readText().substringAfter("private fun runToolSession(")
        assertTrue(session.indexOf("log.begin(tool, screenText(), settings)") in 0 until session.indexOf("throw StopEarly()"))
        val header = File(src, "RunFiles.kt").readText().substringAfter("fun begin(").substringBefore("\n    ))\n")
        for (part in listOf("BuildConfig.VERSION_NAME", "RunFiles.BUILD", "Build.MODEL", "\$screen", "utcOffset = ", "settings = settings")) {
            assertTrue(part in header, part)
        }
        val screen = session.substringAfter("private fun screenText()").substringBefore("\n    }\n")
        for (part in listOf("display ", "dpi ")) assertTrue(part in screen, part)
        assertTrue("Prefs.setLastErrorStop(this, tool, RunEnd(runId, reason.key" in session)
    }

    @Test
    fun thePicturesOfAStopAreReadBeforeTheCaptureDropsThem() {
        val session = File(src, "OverlayService.kt").readText().substringAfter("private fun runToolSession(").substringBefore("\n    }\n")
        val unlock = session.indexOf("cap.unlockGeometry()")
        for (read in listOf("cap.lastNormFrame()", "cap.rawSnapshot()")) {
            assertTrue(session.indexOf(read) in 0 until unlock, read)
            assertEquals(session.indexOf(read), session.lastIndexOf(read), read)
        }
        assertTrue("lastFrame?.let { im ->" in session && "diag.saveNow(lastRaw, " in session)
    }

    @Test
    fun theRawPictureOfAStopNeverShowsAnotherApp() {
        val session = File(src, "OverlayService.kt").readText().substringAfter("private fun runToolSession(").substringBefore("\n    }\n")
        val whileGameIsOnTop = session.substringAfter("if (A11yForegroundGate.gameOnTop()) {", "").substringBefore("}\n                cap.unlockGeometry()", "")
        assertTrue("lastRaw = " in whileGameIsOnTop && "it.width > it.height" in whileGameIsOnTop)
        assertEquals(1, Regex("lastRaw = ").findAll(session).count())
        assertTrue("if (reason.keepsPictures) diag.saveNow(lastRaw, " in session)
        val snapshot = File(src, "CaptureFrameSource.kt").readText().substringAfter("fun rawSnapshot()").substringBefore("\n    }\n")
        assertTrue(snapshot.indexOf("portraitFrame(b, ") in 0 until snapshot.indexOf("toBgr("))
        assertEquals(
            setOf(StopReason.A11Y_DISCONNECTED, StopReason.GAME_NOT_ON_TOP, StopReason.GAME_NO_SIGNAL, StopReason.LABY_LOST_TWICE, StopReason.LABY_LOST_NO_RETRY),
            StopReason.entries.filterNot { it.keepsPictures }.toSet(),
        )
    }

    @Test
    fun aFailedStartIsReportedAndKeptForTheReport() {
        val service = File(src, "OverlayService.kt").readText()
        val failed = service.substringAfter("private fun startFailed(").substringBefore("\n    }\n")
        assertTrue("Prefs.setLastStartFailure(this, StartFailure.of(" in failed && "ErrorReports.report(this, Prefs.tool(this), error)" in failed)
        for ((call, step) in listOf("mpm.getMediaProjection(" to "getMediaProjection", "cap.start(p, " to "capture start")) {
            val caught = service.substringAfter(call).substringAfter("catch (e: Exception) {").trimStart()
            assertTrue(caught.startsWith("startFailed(\"$step\", e)"), step)
        }
        assertTrue("::startFailed, ::onDraftEnd)" in service)
        val draft = File(src, "DraftSession.kt").readText()
        assertTrue("onPanelError(step, e)" in draft.substringAfter("windows.addView(view, place)").substringBefore("return false"))
        fun body(text: String, name: String) = text.substringAfter("fun $name(").substringBefore("\n    }\n")
        assertTrue("addPanel(\"add panel\") {" in service)
        assertTrue("addPanel(\"reopen panel\")" in body(service, "applyLanguageIfChanged"), "the start itself worked")
        assertTrue("openWindow(\"add Draft Helper panel\")" in body(draft, "start"))
        assertTrue("openWindow(\"reopen Draft Helper panel\")" in body(draft, "screenChanged"), "the start itself worked")
        val lines = File(src, "ReportData.kt").readText().substringAfter("private fun platformLines(").substringBefore("return lines")
        assertTrue("gameLine(ctx, words)" in lines && "Prefs.lastStartFailure(ctx)?.let(words::startFailure)" in lines)
        assertTrue("remove(LAST_START_FAILURE)" in File(src, "Prefs.kt").readText().substringAfter("fun setDiagnosticsDeletedAt(").substringBefore("\n    }\n"))
    }

    @Test
    fun theGameVersionIsOnlyInTheReportTheUserSends() {
        val readers = src.listFiles { f -> f.extension == "kt" }!!.filter { "words.game(" in it.readText() || "getPackageInfo(" in it.readText() }
        assertEquals(listOf("ReportData.kt"), readers.map { it.name })
        val manifest = File("../app/src/main/AndroidManifest.xml").readText()
        assertTrue("android.intent.category.LAUNCHER" in manifest.substringAfter("<queries>").substringBefore("</queries>"), "the game is not visible to the app")
        assertFalse("QUERY_ALL_PACKAGES" in manifest)
    }

    @Test
    fun aStopByThePlayerKeepsTheLastPicturesWithoutWaiting() {
        val session = File(src, "OverlayService.kt").readText().substringAfter("private fun runToolSession(").substringBefore("\n    }\n")
        val kept = session.indexOf("} else if (tool == Tool.REPEAT_BATTLE && reason == StopReason.USER && lastRaw != null) {")
        assertTrue(kept > session.indexOf("SessionStopController.resolveFinalStop("), "screen off or a lost service also ends the bot as a user stop")
        assertTrue(session.indexOf("diag.keepLast(PLAYER_STOP_PICTURES, ") in kept until session.indexOf("diag.close()"))
        val files = File(src, "RunFiles.kt").readText()
        assertTrue("fun keepLast(count: Int, tag: String) = inBackground {" in files)
        assertTrue("inBackground {" in files.substringAfter("override fun keep(").substringBefore("\n    }\n"), "a picture must not hold up the next tap")
        assertTrue("diag.keepLast(PLAYER_STOP_PICTURES, RunLogs.STOPPED_TAG)" in session)
        assertTrue("\"%04d_%s_%s.jpg\"" in files, "RunLogs.pictureGroup reads this name")
        assertTrue("RunLogs.toDelete(runs, DIAG_KEEP_RUNS, ::pictureGroup)" in files)
    }

    @Test
    fun everyControlOfTheFormIs48DpHigh() {
        val dialog = File(src, "ReportDialog.kt").readText()
        val heights = Regex("""minHeight = Ui\.dp\(a, (\d+)f\)""").findAll(dialog).map { it.groupValues[1].toInt() }.toList()
        assertTrue(heights.size >= 6 && heights.all { it == 48 }, "$heights")
    }

    @Test
    fun switchIsLockedWhileAnAcceptedReportStillWaitsForItsFile() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("val free = !sending && !fixed" in dialog)
        assertTrue("part.isEnabled = free" in dialog, "an idea sent now would close the form and drop the waiting file")
    }

    @Test
    fun githubFileIsNotSavedForAClosedScreenAndItsErrorIsStillShown() {
        val report = File(src, "BugReport.kt").readText()
        val github = report.substringAfter("internal fun github(").substringBefore("fun saveTo(")
        assertTrue("SDK_INT >= 29 && !closed(a)) saveToDownloads(app, zip)" in github)
        assertTrue(github.indexOf("error != null ->") in 0 until github.indexOf("closed(a) -> {}"),
            "the error must be shown before a closed screen ends the route")
        val show = report.substringAfter("private fun openIssueWith(").substringBefore("fun openIssue(")
        assertTrue("if (closed(a))" in show && "Ui.toast(a.applicationContext, message" in show)
    }

    @Test
    fun closingTheFormKeepsTheSentDialog() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("if (sent == null) close(notify = true)" in dialog, "the form's dismiss message arrives after showSent")
    }

    @Test
    fun checkingTheStatusKeepsTheSentDialogOpen() {
        val sent = File(src, "ReportDialog.kt").readText().substringAfter("private fun showSent(").substringBefore("private fun openGithub(")
        assertTrue("setNegativeButton(R.string.btn_check_status, null)" in sent, "a builder listener closes the dialog and loses the reference")
        val onShow = sent.substringAfter("setOnShowListener {").substringBefore("setOnDismissListener")
        assertTrue("BUTTON_NEGATIVE).setOnClickListener { openReportStatus(a, id) }" in onShow)
        assertTrue("R.string.menu_check_report) { openReportStatus(this) }" in File(src, "MainActivity.kt").readText(), "the menu opens the page without a reference")
    }

    @Test
    fun debugBuildsNeverSend() {
        val dialog = File(src, "ReportDialog.kt").readText()
        assertTrue("FeedbackCore.base(BuildConfig.DEBUG)" in dialog, "the dialog must ask FeedbackCore.base for the address")
        assertFalse("LIVE_BASE" in dialog, "the dialog must not use the live address directly")
    }

    @Test
    fun releaseVersionIsWhatTheWorkerTakes() {
        val gradle = File("../app/build.gradle.kts").readText()
        val name = requireNotNull(Regex("""versionName\s*=\s*"([^"]+)"""").find(gradle)) { "no versionName" }.groupValues[1]
        assertTrue(Regex("""^\d{1,5}\.\d{1,5}\.\d{1,5}$""").matches(name), "versionName $name")
        assertFalse("versionNameSuffix" in gradle, "a versionName suffix would break the report version")
    }
}
