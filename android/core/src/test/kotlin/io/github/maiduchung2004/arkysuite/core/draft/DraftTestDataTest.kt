package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class DraftTestDataTest {
    @Test fun everyExportedReadingCanBeUsed() {
        val frames = DraftTestData.json("vision")["frames"].objects()
        for (frame in frames) for (case in frame["readings"].objects()) {
            assertEquals(Stage.of(frame["stage"] as String?), DraftTestData.reading(case["reading"])?.stage, "${frame["name"]}")
            case["known"]?.let { assertEquals(CARDS, DraftTestData.heroes(it)[Side.OPP].size) }
        }
        val readings = DraftTestData.json("tracker")["readings"].objects().map { assertNotNull(DraftTestData.reading(it)) }
        assertTrue(readings.all { reading -> Side.entries.all { reading.cards[it].size == CARDS } })
        assertTrue(readings.all { it.prebans == null || it.prebans.size == 2 * PREBANS })
    }

    @Test fun everyExportedScreenCanBeUsed() {
        val screens = DraftTestData.json("screens")["screens"].objects().map { it["expected"].obj() to DraftTestData.screen(it["expected"]) }
        for ((pc, screen) in screens) {
            assertEquals(listOf(pc["screen"], pc["first_pick"], pc["rank"]), listOf(screen.screen?.key, screen.firstPick?.key, screen.rank?.key))
        }
        assertEquals(PreDraftScreen.entries.toSet(), screens.mapNotNull { it.second.screen }.toSet())
    }

    @Test fun everyExportedAdviceCanBeUsed() {
        val kinds = LinkedHashSet<AdviceKind>()
        for (case in DraftTestData.json("advisor")["cases"].objects()) {
            DraftTestData.context(case["context"])
            val board = DraftTestData.board(case["board"])
            assertEquals(case["board"] == null, board == null, "${case["name"]}")
            val advice = DraftTestData.advice(case["expected"])
            assertEquals(case["expected"].obj()["rows"].objects().map { it["hero"] }, advice.rows.map { it.hero }, "${case["name"]}")
            kinds += advice.kind
        }
        assertEquals(AdviceKind.entries.toSet() - AdviceKind.PREPARE, kinds)
        val watched = DraftTestData.json("watch")["runs"].objects().flatMap { it["steps"].objects() }.mapNotNull { it["advice"] }
        assertTrue(watched.map { DraftTestData.advice(it).kind }.contains(AdviceKind.PREPARE))
    }

    @Test fun everyCorrectedSlotCanBeUsed() {
        val slots = DraftTestData.json("tracker")["cases"].objects().filter { it["marks_bans_by_hand"] == false }
            .flatMap { it["steps"].objects() }.mapNotNull { it["correct"] as String? }.toSet()
        assertEquals(setOf("first_pick"), slots.filter { DraftTestData.slot(it) == null }.toSet())
    }
}
