package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue
import org.junit.Test

class PreDraftCardTest {
    @Test fun showsTheListOfThePanelBeforeADraft() {
        val adviser = SimpleAdviser()
        val card = PreDraftCard.of(DraftWatchRig.HEROES, DraftWatchRig.RULES, adviser)
        assertEquals(listOf<Pair<Board?, MatchContext>>(null to MatchContext()), adviser.asked)
        assertEquals("preban_title", card.title.key)
        assertEquals(listOf(HeroCell("c1000", "Hero c1-0")), card.rows.map { it.hero })
        assertEquals(listOf(ToneText(PanelText.Plain("80%"))), card.rows.single().below)
    }

    @Test fun thePackedDataGivesSixHeroesWithTheirShare() {
        DraftTestData.orSkip()
        val assets = DraftTestData.assets
        val card = PreDraftCard.of(assets.heroes, assets.model.rules, DraftAdvisor(assets))
        assertEquals(Phrase("preban_title"), card.title)
        assertEquals(Phrase("preban_note"), card.lead)
        assertEquals(DraftAdvisor.PREBAN_SUGGESTIONS, card.rows.size)
        val shares = card.rows.map { row -> ((row.below.single().text as PanelText.Plain).text).removeSuffix("%").toInt() }
        assertEquals(shares.sortedDescending(), shares)
        assertTrue(shares.all { it in 1..100 })
        assertNotNull(card.choices)
    }
}
