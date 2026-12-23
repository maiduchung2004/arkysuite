package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class CardContentTest {
    private val heroes = DraftWatchRig.HEROES
    private val draft = TrackedDraft(0.0)

    private fun pick(hero: String) = AdviceRow.Pick(hero, 0.1, 0.03, "+3.0", 10, null, Phrase("threat_low"), Phrase("often_first"))

    private val advice = DraftAdvice(
        AdviceKind.PICK, Phrase("turn_me_one", listOf("4")), notes = listOf(Phrase("note_prebans"), Phrase("note_guard")),
        rows = listOf(pick("c1000"), pick("c1001")), mates = listOf(listOf("c1002")), matesTitle = Phrase("best_with", listOf("Hero")),
    )

    private fun panel(facts: PanelFacts, steps: DraftPanel.() -> Unit = {}): DraftView = DraftPanel(heroes, DraftWatchRig.RULES).run {
        show(facts)
        open(facts)
        steps()
        show(facts)
    }

    private fun content(facts: PanelFacts, steps: DraftPanel.() -> Unit = {}): CardContent = CardContent.of(panel(facts, steps))!!

    private fun turn(advice: DraftAdvice = this.advice, board: Board = Board(Side.ME), state: PanelState = PanelState.MY_TURN) =
        PanelFacts(state, board, advice, MatchContext(), draft, false)

    private val beforeADraft = PanelFacts(
        PanelState.WATCHING, null, DraftAdvice(AdviceKind.PREBAN, Phrase("preban_title"), Phrase("preban_note"), rows = listOf(AdviceRow.Preban("c1000", 0.3, 0.8, "30%", "80%"))),
        MatchContext(), null, false,
    )

    private val CardContent.kinds: List<String> get() = blocks.map { it.javaClass.simpleName }

    @Test fun aClosedPanelHasNoCard() {
        assertNull(CardContent.of(DraftView.LOADING))
        assertNull(CardContent.of(DraftPanel(heroes, DraftWatchRig.RULES).show(turn())))
    }

    @Test fun inATurnTheListComesFirstAndTheNotesBelowIt() {
        val card = content(turn())
        assertEquals(PanelHeader(PanelTone.ACCENT, Phrase("turn_me_one", listOf("4"))), card.header)
        assertEquals(listOf("Rows", "Names", "Note", "Note", "Button"), card.kinds)
        assertEquals(PanelBlock.Button(PanelButton.CORRECT), card.blocks.last())
    }

    @Test fun beforeADraftTheRanksAndStopAreBelowTheList() {
        val card = content(beforeADraft)
        assertEquals(listOf("Note", "Rows", "Choice", "Choice", "Choice", "Button"), card.kinds)
        assertEquals(PanelChoice.entries - PanelChoice.FIRST_PICK, card.blocks.filterIsInstance<PanelBlock.Choice>().map { it.what })
        assertEquals(PanelBlock.Button(PanelButton.STOP), card.blocks.last())
    }

    @Test fun theBoardHasTenCardsFourPrebansAndTheFirstPick() {
        val facts = turn()
        val card = content(facts) { openBoard(facts) }
        assertEquals(PanelHeader(PanelTone.TEXT, null), card.header)
        val slots = card.blocks.filterIsInstance<PanelBlock.Slots>()
        assertEquals(listOf(5, 2, 5, 2), slots.map { it.slots.size })
        assertEquals(listOf(false, true, false, true), slots.map { it.prebans })
        val first = (card.blocks.last() as PanelBlock.Choice).view
        assertEquals(Phrase("first_me"), first.label)
        assertEquals(listOf(null, "me", "opp"), first.options.map { it.value })
        assertEquals(null, first.chosen.value)
    }

    @Test fun theHeroChoiceShowsHeroesOnlyForAChosenIcon() {
        val facts = turn(board = Board(Side.ME, picks = BySide(listOf("c1005", null, null, null, null), List(5) { null })))
        fun choice(steps: DraftPanel.() -> Unit) = content(facts) {
            openBoard(facts)
            openSlot(DraftSlot.Pick(Side.ME, 0))
            steps()
        }
        assertEquals(listOf("Heading", "Elements", "Roles", "Button"), choice { }.kinds)
        val fire = choice { press(HeroElement.FIRE) }
        assertEquals(listOf("Heading", "Elements", "Roles", "Heroes", "Button"), fire.kinds)
        assertEquals(PanelBlock.Button(PanelButton.CLEAR), fire.blocks.last())
        val none = choice {
            press(HeroElement.FIRE)
            press(HeroRole.WARRIOR)
        }
        assertEquals(emptyList(), heroes.listed(HeroElement.FIRE, HeroRole.WARRIOR))
        assertEquals(PanelBlock.Note(Phrase("no_such_hero")), none.blocks[3])
    }

    @Test fun onlyWhatChangedIsDrawnAgain() {
        val before = content(turn())
        assertEquals(emptyList(), content(turn(board = Board(Side.ME, readAt = 9.0))).changedSince(before))
        assertFalse(content(turn()).startsOverAfter(before))
        assertEquals(before.blocks.indices.toList(), before.changedSince(null))
        val otherNote = content(turn(advice.copy(notes = listOf(Phrase("note_guard")))))
        assertEquals(listOf(2, 3), otherNote.changedSince(before))
        val otherRows = content(turn(advice.copy(rows = listOf(pick("c1003")))))
        assertEquals(listOf(0), otherRows.changedSince(before).take(1))
        assertFalse(otherRows.startsOverAfter(before))
    }

    @Test fun aNewTurnOrPageStartsAtTheTop() {
        val before = content(turn())
        assertTrue(before.startsOverAfter(null))
        assertTrue(content(turn(advice.copy(title = Phrase("turn_me_one", listOf("5"))))).startsOverAfter(before))
        val facts = turn()
        assertTrue(content(facts) { openBoard(facts) }.startsOverAfter(before))
    }

    @Test fun theLineTakesTheLargestTextThatFits() {
        fun fitting(vararg rows: Int) = LineStyle.fitting { rows[it.ordinal] }
        assertEquals(LineStyle.ONE_ROW, fitting(1, 1, 1, 1))
        assertEquals(LineStyle.TWO_ROWS, fitting(2, 2, 1, 1))
        assertEquals(LineStyle.TWO_LONG_ROWS, fitting(4, 3, 2, 2))
        assertEquals(LineStyle.THREE_LONG_ROWS, fitting(5, 4, 3, 3))
        assertEquals(LineStyle.THREE_LONG_ROWS, fitting(9, 9, 9, 9))
    }

    @Test fun theClockIsDrawnWhenItsSecondEnds() {
        val clock = TurnClock(start = 100.4, limit = 30, lastRead = 110.0, pickMissing = true)
        for (now in listOf(110.0, 110.39, 110.41, 111.0, 112.9)) {
            val next = now + clock.msToNextSecond(now)!! / 1000.0
            assertEquals(clock.left(now)!! - 1, clock.copy(lastRead = next).left(next + 0.002), "at $now")
            assertEquals(clock.left(now), clock.copy(lastRead = next).left(next - 0.002), "just before $next")
        }
        assertNull(clock.msToNextSecond(113.1))
        assertNull(clock.copy(lastRead = 131.5).msToNextSecond(131.5))
    }
}
