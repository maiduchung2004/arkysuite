package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.ui.Palette
import java.io.File
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

class DraftPanelScreenTest {
    private val res = File("../app/src/main/res")
    private val app = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val view = File(app, "DraftPanelView.kt").readText()
    private val session = File(app, "DraftSession.kt").readText()

    private val colours: Map<String, Int> by lazy {
        val raw = Regex("""<color name="(\w+)">([^<]+)</color>""").findAll(File(res, "values/colors.xml").readText()).associate { it.groupValues[1] to it.groupValues[2] }
        fun valueOf(name: String): Int = raw.getValue(name).let { value ->
            if (value.startsWith("@color/")) valueOf(value.removePrefix("@color/")) else value.removePrefix("#").padStart(8, 'F').toLong(16).toInt()
        }
        raw.keys.associateWith(::valueOf)
    }

    private fun strings(folder: String): Map<String, String> =
        Regex("""<string name="(\w+)"[^>]*>(.*?)</string>""", RegexOption.DOT_MATCHES_ALL).findAll(File(res, "$folder/strings.xml").readText())
            .associate { it.groupValues[1] to it.groupValues[2] }

    private fun argumentsOf(text: String): Int = Regex("%(\\d)\\$").findAll(text).map { it.groupValues[1].toInt() }.maxOrNull() ?: 0

    @Test fun everyToneCanBeReadOnThePanelAndOnAChosenRow() {
        val used = Regex("""PanelTone\.(\w+) -> R\.color\.(\w+)""").findAll(view).associate { it.groupValues[1] to it.groupValues[2] }
        assertEquals(PanelTone.entries.map { it.name }.toSet(), used.keys)
        val panel = colours.getValue("panel_bg")
        val tile = colours.getValue("panel_tile")
        val chosenRow = Palette.mix(panel, tile or (0xFF shl 24), (tile ushr 24) / 255f)
        for ((tone, colour) in used) for (behind in listOf(panel, chosenRow)) {
            val contrast = Palette.contrast(colours.getValue(colour), behind)
            assertTrue(contrast >= 4.5, "$tone ($colour): %.2f".format(contrast))
        }
        assertTrue(Palette.contrast(colours.getValue("panel_text"), colours.getValue("panel_btn_sec")) >= 4.5)
        for (dot in listOf("dot_idle", "dot_run", "dot_error")) assertTrue(Palette.contrast(colours.getValue(dot), panel) >= 3, dot)
    }

    @Test fun everyWordOfThePanelIsInBothLanguages() {
        val english = strings("values")
        val vietnamese = english + strings("values-vi")
        val choices = MatchChoices.of(MatchContext(), DraftWatchRig.RULES)
        val fixed = Regex("""Phrase\("(\w+)"""").findAll(DraftSources.core.joinToString("\n") { it.readText() }).map { it.groupValues[1] } - NOT_SHOWN
        val built = listOf(choices.myGrade, choices.oppGrade, choices.rule).flatMap { listOf(it.label) + it.options.mapNotNull { option -> (option.text as? PanelText.Words)?.phrase } }.map { it.key } +
            Side.entries.flatMap { side -> listOf("side", "first", "pick", "card", "preban").map { "${it}_${side.key}" } } +
            listOf("first_none", "stage_my_turn", "stage_opp_turn", "stage_ban", "turn_me_one", "turn_me_two", "turn_opp_one", "turn_opp_two", "threat_high", "threat_medium", "threat_low")
        val keys = fixed.toSet() + built
        assertTrue(keys.size > 50, "$keys")
        for (key in keys) {
            val text = english["draft_$key"] ?: error("no words for $key")
            assertEquals(argumentsOf(text), argumentsOf(vietnamese.getValue("draft_$key")), key)
        }
        assertEquals(emptySet(), strings("values-vi").keys - english.keys)
    }

    @Test fun thePanelTakesNoFocusAndLetsTheScreenTurnOff() {
        assertTrue("FLAG_NOT_FOCUSABLE" in session)
        assertTrue("TYPE_APPLICATION_OVERLAY" in session)
        for (unwanted in listOf("OUTSIDE_TOUCH", "ACTION_OUTSIDE")) {
            assertEquals(emptyList(), DraftSources.app.filter { unwanted in it.readText() }.map { it.name }, "a tap on the game leaves the card open")
        }
        for (unwanted in listOf("KEEP_SCREEN_ON", "keepScreenOn", "TapService", "WakeLock", "Vibrat")) {
            assertEquals(emptyList(), DraftSources.app.filter { unwanted in it.readText() }.map { it.name }, unwanted)
        }
    }

    @Test fun theSoundsAreThoseOfThePcTool() {
        for (sound in listOf("turn", "ban", "low_time")) {
            val original = File("../../draft-helper/assets/$sound.wav")
            assumeTrue("no ${original.path}", original.isFile)
            assertContentEquals(original.readBytes(), File(res, "raw/draft_$sound.wav").readBytes(), sound)
        }
    }

    @Test fun aSmallerReleaseKeepsTheWordsFoundByName() {
        assertTrue("@string/draft_*" in File(res, "raw/keep.xml").readText())
    }

    private companion object {
        val NOT_SHOWN = setOf("note_prebans", "turn_me", "turn_opp")
    }
}
