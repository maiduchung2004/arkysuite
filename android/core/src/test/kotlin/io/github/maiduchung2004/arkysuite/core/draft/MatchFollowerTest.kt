package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertNull
import org.junit.Test

class MatchFollowerTest {
    private val rule = "rta_cs_dodge_down_desc"

    private fun follower(settings: MatchContext = MatchContext()) = MatchFollower(settings, DraftWatchRig.HEROES)

    private fun lobby(rank: OpponentRank? = null) = Lobby(1.0, PreDraftScreen.VS).apply { opponentRank = rank }

    private fun draft(start: Double, rank: OpponentRank? = null) = TrackedDraft(start).apply { opponentRank = rank }

    private fun played(me: Int, opp: Int, stage: Stage, firstHero: Int = 0): TrackedDraft {
        val tracker = DraftTracker()
        val heroes = { side: String, count: Int -> List(count) { "$side%03d".format(firstHero + it) } }
        val reading = DraftPcFixtures.board(stage, heroes("c1", me), heroes("c2", opp))
        repeat(8) { tracker.update(it / 4.0, reading) }
        return tracker.draft!!
    }

    @Test fun opponentRankReadByTheTool() {
        val match = follower()
        for ((rank, grade) in listOf(OpponentRank.PLACEMENT to null, OpponentRank.SILVER to "gold", OpponentRank.MASTER to "master")) {
            val lobby = lobby()
            match.follow(null, lobby)
            assertNull(match.settings.oppGrade)
            lobby.opponentRank = rank
            match.follow(null, lobby)
            assertEquals(grade, match.settings.oppGrade)
            lobby.opponentRank = null
            match.follow(null, lobby)
            assertEquals(grade, match.settings.oppGrade)
            match.follow(null, null)
            assertNull(match.settings.oppGrade)
        }

        val lobby = lobby(OpponentRank.SILVER)
        match.follow(null, lobby)
        val draft = draft(2.0, OpponentRank.SILVER)
        match.follow(draft, null)
        assertEquals("gold", match.settings.oppGrade)
        for (choice in listOf("champion", null)) {
            match.chooseOpponentGrade(choice)
            match.follow(draft, null)
            assertEquals(choice, match.settings.oppGrade)
        }
        match.follow(null, null)
        match.follow(draft(500.0, OpponentRank.MASTER), null)
        assertEquals("master", match.settings.oppGrade)
        match.follow(null, null)
        assertNull(match.settings.oppGrade)

        match.chooseOpponentGrade("champion")
        match.follow(null, lobby)
        assertEquals("champion", match.settings.oppGrade)
        match.chooseOpponentGrade(null)
        match.follow(null, lobby)
        assertNull(match.settings.oppGrade)
        match.follow(null, null)
        match.chooseOpponentGrade(null)
        for ((at, choice) in listOf("champion", null).withIndex()) {
            match.follow(null, lobby(OpponentRank.SILVER))
            assertEquals("gold", match.settings.oppGrade)
            for (grade in listOf("champion", choice)) match.chooseOpponentGrade(grade)
            val next = draft(701.0 + at, OpponentRank.SILVER)
            repeat(2) { match.follow(next, null) }
            assertEquals(choice, match.settings.oppGrade)
            match.follow(null, null)
            assertNull(match.settings.oppGrade)
        }
        match.follow(null, lobby(OpponentRank.MASTER))
        assertEquals("master", match.settings.oppGrade)
        match.follow(null, null)
        assertNull(match.settings.oppGrade)
    }

    @Test fun rankReadByTheToolIsNotSavedButAChoiceIsAlsoAfterABreak() {
        for (chosen in listOf(false, true)) {
            val match = follower()
            match.follow(null, lobby(OpponentRank.SILVER))
            if (chosen) match.chooseOpponentGrade("gold")
            match.follow(played(1, 1, Stage.MY_TURN).apply { opponentRank = OpponentRank.SILVER }, null)
            assertEquals("gold" to "gold".takeIf { chosen }, match.settings.oppGrade to match.settingsToSave.oppGrade)
            match.follow(null, null)
            assertNull(match.settings.oppGrade)
            match.follow(played(1, 1, Stage.MY_TURN), null)
            assertEquals("gold" to "gold".takeIf { chosen }, match.settings.oppGrade to match.settingsToSave.oppGrade)
        }
    }

    @Test fun rankAndRuleLastOneDraft() {
        val chosen = MatchContext("legend", "champion", rule)
        val ends = listOf<(MatchFollower) -> Unit>({ it.follow(null, null) }, { it.follow(draft(900.0), null) })
        for (end in ends) {
            val match = follower(chosen)
            match.follow(played(1, 1, Stage.MY_TURN), null)
            assertEquals(chosen, match.settings)
            end(match)
            assertEquals(MatchContext("legend"), match.settings)
        }
    }

    @Test fun rankAndRuleReturnWithTheSameMatchOnly() {
        val match = follower(MatchContext("legend", "champion", rule))
        match.follow(played(1, 1, Stage.MY_TURN), null)
        match.follow(null, null)
        match.follow(played(1, 1, Stage.MY_TURN), null)
        assertEquals(MatchContext("legend", "champion", rule), match.settings)
        match.follow(null, null)
        match.follow(played(1, 1, Stage.MY_TURN, firstHero = 5), null)
        assertEquals(MatchContext("legend"), match.settings)

        val changed = follower(MatchContext("legend", "champion", rule))
        changed.follow(played(1, 1, Stage.MY_TURN), null)
        changed.follow(null, null)
        changed.chooseOpponentGrade(null)
        changed.follow(played(1, 1, Stage.MY_TURN), null)
        assertEquals(MatchContext("legend", null, rule), changed.settings)
    }

    @Test fun lobbyWithoutADraftGivesTheOldChoicesBack() {
        val match = follower(MatchContext(oppGrade = null, rule = rule))
        match.follow(null, lobby(OpponentRank.MASTER))
        assertEquals(MatchContext(oppGrade = "master", rule = rule), match.settings)
        assertNull(match.contextForAdvice.rule)
        match.follow(null, null)
        assertEquals(MatchContext(rule = rule), match.settings)
        assertEquals(rule, match.contextForAdvice.rule)
    }

    @Test fun usedHeroesAreTickedOnlyAfterAFullDraft() {
        val mine = (0..4).map { "c1%03d".format(it) }
        fun finish(owned: Set<String>, draft: TrackedDraft): Pair<List<String>, Set<String>> {
            val match = follower(MatchContext(owned = owned))
            assertEquals(emptyList(), match.follow(draft, null))
            return match.follow(null, null) to match.settings.owned
        }
        assertEquals(emptyList<String>() to emptySet(), finish(emptySet(), played(5, 5, Stage.READY)))
        assertEquals(emptyList<String>() to setOf("c1010"), finish(setOf("c1010"), played(3, 4, Stage.OPP_TURN)))
        assertEquals(mine to setOf("c1010") + mine, finish(setOf("c1010"), played(5, 5, Stage.READY)))
        assertEquals(emptyList<String>() to mine.toSet(), finish(mine.toSet(), played(5, 5, Stage.READY)))
    }

    @Test fun oldCodesOfAHeroTickTheNewestOne() {
        val heroes = HeroList(listOf(HeroInfo("c1001", "Same", null, null), HeroInfo("c2001", "Same", null, null), HeroInfo("c1002", "Other", null, null)))
        assertEquals(listOf("c2001", "c1002"), heroes.newestCodes(listOf("c1001", "c2001", "c1002", "c9999")))
    }
}
