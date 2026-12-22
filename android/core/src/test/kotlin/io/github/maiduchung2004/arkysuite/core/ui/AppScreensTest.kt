package io.github.maiduchung2004.arkysuite.core.ui

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import java.io.File
import org.junit.Test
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
        assertEquals(3, Regex("""Ui\.sectionRow\(this, getString\(R\.string\.sec_options\), firstInCard = false\) \{""").findAll(main).count(),
            "Secret Shop, Auto Repeat Battle and Idle Forge: the Options heading carries the tap help \"i\"")
        assertFalse(Regex("""withInfo\(checkBox\(getString\(R\.string\.opt_random_offset\)""").containsMatchIn(main),
            "the \"i\" is still after Random tap offset")
        assertFalse(Regex("""Ui\.section\(this, getString\(R\.string\.sec_options\)\)""").containsMatchIn(main),
            "an Options heading without the tap help \"i\"")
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
        assertTrue(Regex("""try\s*\{\s*manager\.addView\(v,\s*params\)\s*\}\s*catch\s*\([^)]*\)\s*\{\s*return\s+false\s*\}""").containsMatchIn(overlay),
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
}
