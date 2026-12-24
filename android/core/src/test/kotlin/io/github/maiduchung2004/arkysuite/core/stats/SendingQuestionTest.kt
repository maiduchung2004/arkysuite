package io.github.maiduchung2004.arkysuite.core.stats

import io.github.maiduchung2004.arkysuite.core.errors.SavedErrorStore
import io.github.maiduchung2004.arkysuite.core.errors.SavedValues
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class SendingQuestionTest {
    private class Memory(vararg start: Pair<String, Any?>) : SavedValues {
        val values = mutableMapOf(*start)

        override fun read(key: String): Any? = values[key]

        override fun write(changes: Map<String, Any?>) = values.putAll(changes)
    }

    private val stats = "usage_stats_enabled"
    private val app = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")

    private fun question(saved: SavedValues) = SendingQuestion(saved, listOf(stats, SavedErrorStore.ENABLED))

    @Test
    fun dueOnlyAfterARunAndAlsoAfterARestart() {
        val saved = Memory()
        assertFalse(question(saved).isDue)
        question(saved).runEnded()
        assertTrue(question(saved).isDue)
        assertFalse(stats in saved.values || SavedErrorStore.ENABLED in saved.values, "a run must not turn anything on")
    }

    @Test
    fun anyAnswerEndsIt() {
        for (key in listOf(stats, SavedErrorStore.ENABLED)) for (choice in listOf(true, false)) {
            val saved = Memory()
            question(saved).runEnded()
            saved.write(mapOf(key to choice))
            question(saved).runEnded()
            assertFalse(question(saved).isDue, "$key=$choice")
        }
    }

    @Test
    fun aChoiceMadeInTheMenuBeforeTheFirstRunIsNotQuestioned() {
        val saved = Memory(SavedErrorStore.ENABLED to false)
        question(saved).runEnded()
        assertFalse(question(saved).isDue)
        assertEquals(setOf(SavedErrorStore.ENABLED), saved.values.keys)
    }

    @Test
    fun onlyAgreeSendsAndOnlyWhatIsTicked() {
        val dialog = File(app, "AskSending.kt").readText()
        assertTrue("?: booleanArrayOf(true, true)" in dialog && ".setCancelable(false)" in dialog)
        assertTrue("setPositiveButton(R.string.btn_agree) { _, _ -> answer(stats = ticks[0], errors = ticks[1]) }" in dialog)
        assertTrue("setNegativeButton(R.string.btn_dont_send) { _, _ -> answer(stats = false, errors = false) }" in dialog)
        assertTrue("getButton(AlertDialog.BUTTON_NEGATIVE)?.setTextColor(Ui.color(activity, R.color.err_red))" in dialog)
        assertEquals(1, Regex("""UsageStats\.setEnabled\(activity, stats\)""").findAll(dialog).count())
        assertEquals(1, Regex("""ErrorReports\.setEnabled\(activity, errors\)""").findAll(dialog).count())
    }

    @Test
    fun runsThatEndInAnErrorDoNotCount() {
        assertTrue("if (outcome != null && !reason.isError) AskSending.runEnded(this)" in File(app, "OverlayService.kt").readText())
        assertTrue("if (!end.isError) AskSending.runEnded(service)" in File(app, "DraftSession.kt").readText())
    }

    @Test
    fun askedOnlyWhenNoToolRunsAndNoOtherDialogIsOpen() {
        val main = File(app, "MainActivity.kt").readText()
        fun body(start: String) = main.substringAfter(start).substringBefore("\n    }\n")
        assertEquals(1, Regex("askSending\\.showIfDue\\(\\)").findAll(main).count())
        assertTrue(Regex("if \\(hasFocus && !OverlayService\\.sessionActive && !wasAskedToReport && activeReport == null\\) \\{\\s+" +
            "askSending\\.showIfDue\\(\\)").containsMatchIn(body("override fun onWindowFocusChanged(")))
        assertTrue("if (OverlayService.sessionActive) askSending.close()" in body("override fun onResume()"))
        val prompt = body("private fun maybeShowErrorPrompt()")
        assertTrue(prompt.indexOf("askSending.close()") in 0 until prompt.indexOf("errorPrompt = AlertDialog.Builder(this)"))
        assertTrue(prompt.indexOf("wasAskedToReport = false") in 0 until prompt.indexOf("Prefs.takePendingErrorReport("))
        assertTrue(prompt.indexOf("wasAskedToReport = true") in 0 until prompt.indexOf("errorPrompt = AlertDialog.Builder(this)"))
    }

    @Test
    fun wordsAreThoseOfThePcTool() {
        val pc = File("../../shared/opt_in.py").readText().replace(Regex("""'\s*\n\s*'"""), "")
        for ((folder, lang) in listOf("values" to "en", "values-vi" to "vi")) {
            val phone = File("../app/src/main/res/$folder/strings.xml").readText()
            for ((key, name) in listOf("ask_sending_title" to "title", "ask_sending_desc" to "desc",
                "ask_sending_stats" to "stats", "ask_sending_errors" to "errors")) {
                val words = phone.substringAfter("name=\"$key\">").substringBefore("</string>")
                assertTrue("'$lang': '$words'" in pc.substringAfter("ASK_TEXTS").substringAfter("'$name': {").substringBefore("}"),
                    "$folder $key: $words")
            }
        }
    }
}
