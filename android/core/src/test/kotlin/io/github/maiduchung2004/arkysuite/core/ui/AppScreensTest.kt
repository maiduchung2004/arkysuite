package io.github.maiduchung2004.arkysuite.core.ui

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.text.LastRunText
import java.io.File
import org.junit.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AppScreensTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val langs = listOf("values", "values-vi")

    private fun strings(folder: String): Map<String, String> {
        val text = File(res, "$folder/strings.xml").readText().replace(Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL), "")
        val entry = Regex("""<string\b[^>]*\bname="(\w+)"[^>]*>(.*?)</string>""", RegexOption.DOT_MATCHES_ALL)
        return entry.findAll(text).associate { it.groupValues[1] to it.groupValues[2] }
    }

    private fun source(name: String) = File(src, name).readText()

    @Test
    fun shortMessagesNeverQueue() {
        val makers = src.listFiles { file -> file.extension == "kt" }!!.filter { "Toast.makeText(" in it.readText() }
        assertEquals(listOf("Ui.kt"), makers.map { it.name })
        assertTrue("shownToast?.cancel()\n        shownToast = Toast.makeText(" in source("Ui.kt"))
    }

    @Test
    fun aboutSectionIsGone() {
        for (folder in langs) {
            val s = strings(folder)
            for (key in listOf("sec_about", "about_unofficial", "about_license")) {
                assertFalse(key in s, "$folder/strings.xml still has $key")
            }
            assertTrue("about_version" in s, "$folder/strings.xml lost about_version (the drawer shows it)")
            assertTrue("btn_risk_notice" in s, "$folder/strings.xml lost btn_risk_notice")
        }
        val main = source("MainActivity.kt")
        assertFalse("R.string.sec_about" in main, "MainActivity still builds the About heading")
        assertTrue("R.mipmap.ic_launcher" in main, "the tool drawer has no app icon")
        assertTrue("R.string.about_version, BuildConfig.VERSION_NAME" in main, "the tool drawer has no version")
        assertTrue("Ui.dp(this, 44f)" in main && "sheet.isFillViewport" !in main, "the drawer footer (fillViewport) is back")
        assertFalse("drawerCol.addView(View(this)" in main, "the drawer has a weighted footer spacer")
    }

    @Test
    fun waitingForTheTeamCallsThePlayerLikeThePcTool() {
        val pc = File("../../auto-repeat-battle/i18n.py").readText().substringAfter("'prog_story_team': {").substringBefore("}")
        for ((folder, lang) in listOf("values" to "en", "values-vi" to "vi")) {
            val words = pc.substringAfter("'$lang': '").substringBefore("'")
            assertEquals(words, strings(folder)["log_battle_story_team_wait"], folder)
        }
        assertContentEquals(File("../../assets/attention.wav").readBytes(), File(res, "raw/attention.wav").readBytes())
        val shown = source("OverlayService.kt").substringAfter("private fun onLogLine(").substringBefore("\n    }\n")
        assertTrue("if (e.key == \"log_battle_story_team_wait\" && Prefs.load(this).soundEnabled) SoundAlert.play(this, R.raw.attention)" in shown)
        assertTrue(shown.indexOf("R.raw.attention") in 0 until shown.indexOf("panel ?: return"), "a hidden panel must not silence the call")
    }

    @Test
    fun riskTextKeepsItsBold() {
        val bold = langs.map { folder ->
            val s = strings(folder)
            val short = requireNotNull(s["risk_short"]) { "$folder: no risk_short" }
            val body = requireNotNull(s["risk_body"]) { "$folder: no risk_body" }
            assertFalse('<' in short, "$folder risk_short must stay plain text (the floating panel shows it)")
            val open = Regex("<b>").findAll(body).count()
            assertEquals(open, Regex("</b>").findAll(body).count(), "$folder risk_body: unbalanced <b>")
            assertTrue(open > 0, "$folder risk_body has no bold key phrase")
            open
        }
        assertEquals(bold[0], bold[1], "EN and VI risk_body bold a different number of phrases")
        val readers = src.listFiles { f -> f.extension == "kt" }!!.filter { "R.string.risk_body" in it.readText() }
        assertTrue(readers.isNotEmpty(), "nothing shows risk_body")
        for (f in readers) {
            assertFalse(Regex("""getString\(\s*R\.string\.risk_body""").containsMatchIn(f.readText()),
                "${f.name} reads risk_body with getString (loses the bold)")
        }
        assertTrue("TextUtils.concat(a.getText(R.string.risk_short)" in source("Ui.kt"),
            "Screens.showRisk must join the risk texts as styled text")
    }

    @Test
    fun tapHelpSitsAfterOptionsHeading() {
        val main = source("MainActivity.kt")
        assertEquals(4, Regex("""topicCard\(R\.string\.sec_options\) \{""").findAll(main).count(),
            "Secret Shop, Auto Repeat Battle, Auto Labyrinth and Idle Forge: the Options heading carries the tap help \"i\"")
        assertFalse(Regex("""topicCard\(R\.string\.sec_options\)(?! \{)""").containsMatchIn(main),
            "an Options heading without the tap help \"i\"")
    }

    private fun body(main: String, name: String) =
        main.substringAfter("private fun $name(").substringBefore("\n    }\n")

    @Test
    fun everyTopicHasItsOwnTitledCard() {
        val main = source("MainActivity.kt")
        val topics = mapOf(
            "addShopCards" to listOf("box_items", "sec_limits", "sec_options"),
            "addBattleCards" to listOf("sec_modes", "sec_limits", "sec_options"),
            "addLabyrinthCards" to listOf("sec_laby", "sec_limits", "sec_options"),
            "addForgeCards" to listOf("sec_tasks", "sec_limits", "sec_options"),
        )
        for ((name, want) in topics) {
            val code = body(main, name)
            assertEquals(want, Regex("""topicCard\(R\.string\.(\w+)\)""").findAll(code).map { it.groupValues[1] }.toList(), name)
            assertFalse("Ui.card(" in code || "Ui.section" in code, "$name builds a card or heading outside topicCard")
        }
        assertTrue("Ui.card(this)" in body(main, "addAdvancedCard"), "Advanced has no card of its own")
        assertTrue("contentCol.addView(start" in body(main, "renderShopTab"), "Open floating panel must sit on the page")
        for (folder in langs) assertFalse("hint_autosave" in strings(folder), "$folder/strings.xml still has hint_autosave")
    }

    @Test
    fun infoButtonSitsBesideTheHeadingAndExplainsTheRowsBelow() {
        val main = source("MainActivity.kt")
        assertEquals(1, Regex("""Ui\.infoBtn\(""").findAll(main).count(), "only the Advanced heading places its own info button")
        assertTrue("Ui.infoBtn(this)" in body(main, "addAdvancedCard"), "Advanced has no info button beside its heading")
        val helps = listOf(
            Help("addBattleCards", "sec_modes", "msg_battle_modes_help",
                listOf("battle_mode_repeat", "battle_mode_story", "lbl_battle_runs", "lbl_battle_stages", "opt_battle_auto_on")),
            Help("addBattleCards", "sec_limits", "msg_battle_limits_help",
                listOf("opt_battle_buy_leif", "lbl_battle_max_leif", "lbl_battle_max_minutes", "lbl_battle_minutes")),
            Help("addLabyrinthCards", "sec_limits", "msg_laby_limits_help", listOf("lbl_battle_minutes")),
            Help("addForgeCards", "sec_tasks", "msg_forge_tasks_help",
                listOf("lbl_sell_at", "opt_upgrade", "opt_challenge", "opt_fever", "opt_missions", "opt_requests", "lbl_server")),
            Help("addForgeCards", "sec_limits", "msg_forge_limits_help", listOf("lbl_check_every", "lbl_max_minutes")),
            Help("addAdvancedCard", "sec_advanced", "msg_advanced_help",
                listOf("game_packages", "btn_show_top_app", "opt_auto_dnd", "opt_dim_screen")),
        )
        for (help in helps) {
            assertTrue("helpDialog(this, R.string.${help.heading}, R.string.${help.text})" in body(main, help.page),
                "${help.page}: ${help.heading} does not open ${help.text}")
            for (folder in langs) {
                val s = strings(folder)
                for (row in help.rows) assertTrue("• ${s.getValue(row)}" in s.getValue(help.text) || "/ ${s.getValue(row)}:" in s.getValue(help.text),
                    "$folder ${help.text} does not explain $row")
            }
        }
    }

    private class Help(val page: String, val heading: String, val text: String, val rows: List<String>)

    @Test
    fun fieldsPickersAndSegmentsUseTheFieldOutline() {
        val ui = source("Ui.kt")
        for ((part, use) in listOf(
            "class FieldBox " to "else -> 1f to R.color.arky_field",
            "fun fieldButton(" to "strokeColor = ColorStateList.valueOf(color(ctx, R.color.arky_field))",
            "fun segmented(" to "strokeColor = csl(R.color.arky_primary, R.color.arky_field)",
        )) assertTrue(use in ui.substringAfter(part).substringBefore("\n    }\n"), part)
    }

    @Test
    fun networkUseAndAdvancedProtectionAreExplained() {
        val words = mapOf(
            "values" to listOf("• It uses the network to check for updates, show news and download tool data. It sends usage statistics and errors " +
                "only if you turn those options on, and a report only when you send one.",
                "Android 17: if Advanced Protection is on, Android blocks this permission for Arkysuite."),
            "values-vi" to listOf("• Dùng mạng để kiểm tra bản mới, hiện tin và tải dữ liệu cho tool. Thống kê sử dụng và lỗi chỉ gửi khi bạn bật; " +
                "báo lỗi và góp ý chỉ gửi khi bạn bấm gửi.",
                "Android 17: nếu đang bật Bảo vệ nâng cao, Android chặn quyền này với Arkysuite."),
        )
        for ((folder, lines) in words) {
            assertTrue(lines[0] in strings(folder).getValue("risk_body").split("\\n"), folder)
            assertEquals(lines[1], strings(folder).getValue("onb_a11y").split("\\n").last(), folder)
        }
    }

    @Test
    fun fieldsShareOneBox() {
        for (name in listOf("MainActivity.kt", "ReportDialog.kt")) {
            assertTrue("Ui.FieldBox(" in source(name), "$name does not use the shared field box")
        }
        assertFalse("fieldTint" in source("MainActivity.kt") + source("Ui.kt"), "a field still has the underline tint")
    }

    @Test
    fun historyShowsRunsFirstAndDeletesLast() {
        val code = body(source("MainActivity.kt"), "renderHistoryTab")
        assertTrue(code.indexOf("historyCard(r)") in 0 until code.indexOf("R.string.btn_clear_history"), "runs must come first")
        for (action in listOf("clearHistoryAction(tool)", "deleteDiagnosticsAction()")) assertTrue("dangerText" in code && action in code)
        val main = source("MainActivity.kt")
        assertTrue("= confirmClearHistory(tool)" in main && "= confirmDeleteDiagnostics" in main, "deleting must ask first")
        for (folder in langs) {
            val s = strings(folder)
            for (key in listOf("status_done", "status_stopped", "hist_error")) {
                assertTrue(s.getValue(key).split(' ').size <= 2, "$folder $key is longer than two words")
            }
        }
    }

    @Test
    fun historyReasonsReadAsWholeSentences() {
        val code = body(source("MainActivity.kt"), "formatStopReason")
        assertTrue("LastRunText.shortReason(" in code, "History must shorten reasons with LastRunText.shortReason")
        fun reasons(text: String) = Regex("""StopReason\.([A-Z0-9_]+)""").findAll(text).map { it.groupValues[1] }.toSet()
        val short = reasons(code.substringAfter("val pill = when").substringBefore("else -> 0"))
        val filled = reasons(code.substringAfter("val args = when").substringBefore("else -> emptyList()"))
        val bad = langs.flatMap { folder ->
            val s = strings(folder)
            StopReason.entries.filter { it.name !in short }.mapNotNull { r ->
                val shown = LastRunText.shortReason(s.getValue(r.key))
                val emptyArg = r.name !in filled && Regex("""%\d+\$""").containsMatchIn(shown)
                val screenshotTail = Regex("""(Screenshot|Ảnh)\W*$""").containsMatchIn(shown)
                if (emptyArg || screenshotTail) "$folder ${r.name}: $shown" else null
            }
        }
        assertTrue(bad.isEmpty(), "give these a hist_* text:\n" + bad.joinToString("\n"))
    }

    @Test
    fun lockedSellRowKeepsReadableText() {
        val code = body(source("MainActivity.kt"), "addForgeCards")
        assertTrue("Ui.dim(on, sellField)" in code, "only the box is dimmed: the tick that unlocks it is on the same row")
        assertTrue("sellField.hint = if (on) getString(R.string.ph_full) else null" in code, "a locked blank field must not show a dimmed hint")
    }

    @Test
    fun overlayStartAndTopAppChecks() {
        val en = strings("values")
        val vi = strings("values-vi")
        for (key in listOf("err_overlay_permission", "err_overlay_open", "top_app_none")) {
            assertTrue(key in en, "values/strings.xml missing $key")
            assertTrue(key in vi, "values-vi/strings.xml missing $key")
        }
        val enTop = en.getValue("top_app_none")
        val viTop = vi.getValue("top_app_none")
        assertFalse("off" in enTop.lowercase(), "EN top_app_none should not claim Accessibility is off")
        assertFalse("đang tắt" in viTop.lowercase(), "VI top_app_none should not claim Accessibility is off")
        assertTrue("switch away" in enTop.lowercase() && "open it again" in enTop.lowercase())
        assertTrue("chuyển khỏi game" in viTop.lowercase() && "mở lại" in viTop.lowercase())

        val main = source("MainActivity.kt")
        assertTrue("if (!Perms.overlay(this))" in main, "MainActivity captureLauncher must recheck overlay permission")
        assertTrue("OverlayStartOutcome.OPENED" in main && "OverlayService.panelAttached" in main,
            "MainActivity must wait for confirmed panel attach before reporting success")
        assertTrue("ForegroundGate.NO_SERVICE" in main && "ForegroundGate.NO_SIGNAL" in main,
            "MainActivity btn_show_top_app must distinguish NO_SERVICE and NO_SIGNAL")

        val overlay = source("OverlayService.kt")
        assertTrue("if (!Settings.canDrawOverlays(this)) return false" in overlay,
            "OverlayService.addPanel must check canDrawOverlays")
        assertTrue(Regex("""try\s*\{\s*manager\.addView\(v,\s*params\)\s*\}\s*catch\s*\([^)]*\)\s*\{\s*startFailed\(step, e\)\s*return\s+false\s*\}""").containsMatchIn(overlay),
            "OverlayService.addPanel must catch WindowManager.addView failures")
    }

    @Test
    fun stringsAndStopReasonsStayInSync() {
        fun translatable(folder: String): Map<String, String> {
            val text = File(res, "$folder/strings.xml").readText()
                .replace(Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL), "")
            val entry = Regex("""<string\b([^>]*)>(.*?)</string>""", RegexOption.DOT_MATCHES_ALL)
            val nameRe = Regex("""\bname="(\w+)"""")
            return entry.findAll(text).mapNotNull { m ->
                val attrs = m.groupValues[1]
                if ("""translatable="false"""" in attrs) return@mapNotNull null
                val name = nameRe.find(attrs)?.groupValues?.get(1) ?: return@mapNotNull null
                name to m.groupValues[2]
            }.toMap()
        }
        val en = translatable("values")
        val vi = translatable("values-vi")
        assertEquals(emptySet(), en.keys - vi.keys, "EN strings missing in VI")
        assertEquals(emptySet(), vi.keys - en.keys, "VI strings missing in EN")
        val ph = Regex("""%\d+\$[sdfox]""")
        for (k in en.keys intersect vi.keys) {
            assertEquals(
                ph.findAll(en.getValue(k)).map { it.value }.toSet(),
                ph.findAll(vi.getValue(k)).map { it.value }.toSet(),
                "placeholder mismatch in $k"
            )
        }
        val keepXml = File(res, "raw/keep.xml").readText()
        val prefixes = Regex("""@string/([a-z0-9_]+)\*""").findAll(keepXml).map { it.groupValues[1] }.toList()
        val enAll = strings("values")
        val viAll = strings("values-vi")
        for (r in StopReason.entries) {
            assertTrue(prefixes.any { r.key.startsWith(it) }, "StopReason ${r.name} key ${r.key} not in keep.xml prefixes $prefixes")
            assertTrue(r.key in enAll && r.key in viAll, "StopReason ${r.name} key ${r.key} missing in EN/VI strings.xml")
        }
    }

    @Test
    fun manifestAndTapServiceHardening() {
        val manifest = File("../app/src/main/AndroidManifest.xml").readText()
        assertTrue("""android:allowBackup="false"""" in manifest)
        assertTrue("""android:usesCleartextTraffic="false"""" in manifest)
        val overlayMatch = Regex("""<service\b[^>]*android:name="\.OverlayService"[^>]*>""", RegexOption.DOT_MATCHES_ALL)
            .find(manifest)
        assertTrue(overlayMatch != null && """android:exported="false"""" in overlayMatch.value,
            "OverlayService must stay non-exported")

        val tapXml = File(res, "xml/tap_service.xml").readText()
        assertTrue("""android:canRetrieveWindowContent="false"""" in tapXml)
        assertTrue("""android:canPerformGestures="true"""" in tapXml)
        assertTrue("""android:accessibilityEventTypes="typeWindowStateChanged"""" in tapXml)
    }

    @Test
    fun advancedCardClosedAndOptionsDefaultOff() {
        val main = source("MainActivity.kt")
        val prefs = source("Prefs.kt")
        assertTrue("private var advancedExpanded = false" in main, "Advanced card must start collapsed")
        val body = main.substringAfter("private fun addAdvancedCard(").substringBefore("\n    private fun ")
        val getters = Regex("""isChecked\s*=\s*Prefs\.(\w+)\(""").findAll(body).map { it.groupValues[1] }.toSet()
        assertTrue(getters.size >= 2, "Expected at least 2 Advanced toggles in addAdvancedCard, found $getters")
        for (getter in getters) {
            val line = Regex("""fun\s+$getter\([^)]*\)[^\n]*""").find(prefs)?.value
                ?: error("Prefs.$getter not found in Prefs.kt")
            assertTrue(line.contains("getBoolean(") && line.contains(", false)"),
                "Advanced toggle Prefs.$getter must default to false: $line")
        }
    }
}
