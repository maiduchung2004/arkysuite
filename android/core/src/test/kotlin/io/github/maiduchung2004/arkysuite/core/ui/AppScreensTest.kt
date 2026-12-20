package io.github.maiduchung2004.arkysuite.core.ui

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** Reads the app's strings.xml (EN, VI) and Kotlin sources and checks the "sync PC + Android" round (20/12): the
 *  Advanced part has no About section (its strings are gone, the version moved to the tool drawer), the risk notice
 *  keeps its bold key phrases on screen (getText, never getString, for risk_body), and the "i" of the random tap
 *  options sits after the Options heading, not after Random tap offset. */
class AppScreensTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val langs = listOf("values", "values-vi")

    /** name -> raw value of one strings.xml, comments left out. */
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
        // the drawer header (like iOS): app icon, title, version under it; no bottom footer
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
        // getString drops the <b> spans: every reader of risk_body uses getText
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
}
