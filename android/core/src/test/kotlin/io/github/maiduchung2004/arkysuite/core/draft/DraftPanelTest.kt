package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftPanel.Companion.takenFor
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.texts
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class DraftPanelTest {
    private val heroes = DraftWatchRig.HEROES
    private val draft = TrackedDraft(0.0)
    private val newWords = mapOf(
        "line_pick" to 1, "line_threat" to 1, "line_ban" to 1, "line_none" to 0, "screen_unread" to 0, "note_unknown" to 0, "loading" to 0,
    )

    private fun panel(heroes: HeroList = this.heroes) = DraftPanel(heroes, DraftWatchRig.RULES)

    private fun facts(
        state: PanelState, advice: DraftAdvice, board: Board? = Board(), settings: MatchContext = MatchContext(), nothingReadable: Boolean = false,
    ) = PanelFacts(state, board, advice, settings, draft.takeIf { board != null && !board.upcoming }, nothingReadable)

    private fun card(facts: PanelFacts): SuggestionsPage = panel().run {
        open(facts)
        show(facts).suggestions!!
    }

    private fun pick(hero: String, change: Double, sample: String? = null, threat: String = "threat_low", reason: Phrase? = null) =
        AdviceRow.Pick(hero, 0.1, change, DraftNumbers.change(change), 10, sample?.let { Phrase(it) }, Phrase(threat), reason)

    private fun wordsOf(text: PanelText): List<Phrase> = when (text) {
        is PanelText.Words -> listOf(text.phrase)
        is PanelText.Plain -> emptyList()
        is PanelText.Labelled -> listOf(text.label) + wordsOf(text.value)
    }

    private fun words(view: DraftView): List<Phrase> = buildList {
        view.status?.let(::add)
        view.line?.let { addAll(listOf(it.turn, it.advice)) }
        view.suggestions?.let { page ->
            addAll(listOfNotNull(page.title, page.lead, page.valueTitle) + page.names.map { it.title } + page.notes)
            for (row in page.rows) (row.below + listOfNotNull(row.value)).forEach { addAll(wordsOf(it.text)) }
            page.choices?.let { choices ->
                for (choice in listOf(choices.myGrade, choices.oppGrade, choices.rule)) {
                    add(choice.label)
                    choice.options.forEach { addAll(wordsOf(it.text)) }
                }
            }
        }
        view.board?.let { page ->
            addAll(listOfNotNull(page.note, page.firstPick) + page.firstPickOptions.map { it.words })
            for (side in Side.entries) page.sides[side].let { shown ->
                add(shown.title)
                (shown.cards + shown.prebans).forEach { slot -> slot.unread?.let(::add) }
            }
        }
        view.heroChoice?.let { addAll(listOfNotNull(it.title, it.guessTitle)) }
    }

    private fun stateOf(board: Board?): PanelState = when (board?.stage) {
        Stage.MY_TURN -> PanelState.MY_TURN
        Stage.OPP_TURN -> PanelState.OPP_TURN
        Stage.BAN, Stage.READY -> PanelState.FINAL_BAN
        null -> if (board?.upcoming == true) PanelState.VS else PanelState.WATCHING
    }

    @Test fun everyExportedBoardIsShownWithKnownWords() {
        val pcWords = DraftTestData.json("words")
        val assets = DraftTestData.assets
        val shownKeys = sortedSetOf<String>()
        var views = 0
        fun check(view: DraftView, where: String) {
            for (phrase in words(view)) {
                val count = newWords[phrase.key] ?: pcWords[phrase.key]?.obj()?.get("args")?.texts()?.size
                assertEquals(count, phrase.args.size, "${phrase.key} in $where")
                shownKeys += phrase.key
            }
            views++
        }
        for (case in DraftTestData.json("advisor")["cases"].objects()) {
            val name = case["name"] as String
            val advice = DraftTestData.advice(case["expected"])
            val board = DraftTestData.board(case["board"])
            val state = stateOf(board)
            val facts = PanelFacts(state, board, advice, DraftTestData.context(case["context"]), draft.takeIf { board != null && !board.upcoming }, false)
            val panel = DraftPanel(assets.heroes, assets.model.rules)
            check(panel.show(facts), name)
            panel.open(facts)
            val card = panel.show(facts)
            check(card, name)
            val hidden = state == PanelState.FINAL_BAN && advice.kind != AdviceKind.BAN
            assertEquals(if (hidden) emptyList() else advice.rows.map { it.hero }, card.suggestions!!.rows.map { it.hero.code }, name)
            panel.openBoard(facts)
            check(panel.show(facts), name)
            for (slot in listOf(DraftSlot.Pick(Side.ME, 4), DraftSlot.Preban(Side.OPP, 0))) {
                panel.openSlot(slot)
                check(panel.show(facts), name)
                panel.back()
            }
        }
        check(DraftView.LOADING, "loading")
        println("panel: $views views, words: $shownKeys")
        assertTrue(views > 2_000)
    }

    @Test fun aHeroWithoutMatchesShowsNoNumbers() {
        val rows = listOf(pick("c1000", 0.034, reason = Phrase("often_first", listOf("60%"))), pick("c1001", -0.02, "sample_low"), pick("c1002", 0.2, "sample_none"))
        val mine = card(facts(PanelState.MY_TURN, DraftAdvice(AdviceKind.PICK, Phrase("turn_me_one"), rows = rows)))
        assertEquals(
            listOf(
                ToneText(PanelText.Plain("+3.4"), PanelTone.GOOD), ToneText(PanelText.Plain("-2.0"), PanelTone.BAD),
                ToneText(PanelText.Plain("\u2014"), PanelTone.MUTED),
            ),
            mine.rows.map { it.value },
        )
        assertEquals(listOf(ToneText(PanelText.Words(Phrase("sample_none")), PanelTone.WARNING)), mine.rows[2].below)
        val threats = listOf(pick("c2000", 0.1, threat = "threat_high"), pick("c2001", 0.02, threat = "threat_medium"), pick("c2002", 0.1, "sample_none", "threat_high"))
        val theirs = card(facts(PanelState.OPP_TURN, DraftAdvice(AdviceKind.OPP_PICK, Phrase("turn_opp_one"), rows = threats)))
        assertEquals(listOf(PanelTone.BAD, PanelTone.WARNING, PanelTone.MUTED), theirs.rows.map { it.below.single().tone })
        assertEquals(PanelText.Labelled(Phrase("col_threat"), PanelText.Plain("\u2014")), theirs.rows[2].below.single().text)
        assertTrue(theirs.rows.all { it.value == null })
    }

    @Test fun prebanSharesFollowTheSideOfThePlayer() {
        val row = AdviceRow.Preban("c1000", 0.3, 0.8, "30%", "80%")
        for ((side, share) in listOf(Side.ME to "30%", Side.OPP to "80%", null to "80%")) {
            val page = card(facts(PanelState.VS, DraftAdvice(AdviceKind.PREBAN, Phrase("preban_title"), rows = listOf(row)), Board(side, upcoming = true)))
            assertEquals(PanelText.Plain(share), page.rows.single().below.single().text)
            assertEquals(Triple(true, true, false), Triple(page.choices != null, page.canStop, page.canCorrect))
        }
    }

    @Test fun nothingToSuggestSaysSo() {
        val none = DraftAdvice(AdviceKind.PICK, Phrase("turn_me_one"), notes = listOf(Phrase("note_none_mine")))
        assertEquals(Phrase("line_none"), panel().show(facts(PanelState.MY_TURN, none)).line!!.advice)
        assertEquals(listOf(Phrase("note_none_mine")), card(facts(PanelState.MY_TURN, none)).notes)
        val wait = DraftAdvice(AdviceKind.WAIT, Phrase("reading"))
        assertEquals(Phrase("reading"), panel().show(facts(PanelState.OPP_TURN, wait)).line!!.advice)
        assertEquals(Phrase("unread"), panel().show(facts(PanelState.FINAL_BAN, wait)).line!!.advice)
        val prebans = DraftAdvice(AdviceKind.PICK, Phrase("turn_me_one"), notes = listOf(Phrase("note_prebans")), rows = listOf(pick("c1000", 0.0)))
        assertEquals(listOf(Phrase("note_prebans_missing")), card(facts(PanelState.MY_TURN, prebans)).notes)
    }

    @Test fun aHeroWithoutNumbersInTheFinalBanIsNotAnUnreadCard() {
        val full = Board(Side.ME, BySide(List(CARDS) { "c1%03d".format(it) }, List(CARDS) { "c2%03d".format(it) }), stage = Stage.BAN)
        val facts = facts(PanelState.FINAL_BAN, DraftAdvice(AdviceKind.WAIT, Phrase("reading"), notes = listOf(Phrase("note_no_stats", listOf("Hero c1-0")))), full)
        assertEquals(Phrase("line_none"), panel().show(facts).line!!.advice)
        assertEquals(listOf(Phrase("note_no_stats", listOf("Hero c1-0"))), card(facts).notes)
    }

    @Test fun warfareIsOffBelowChampion() {
        val rule = DraftWatchRig.RULES[0]
        for ((grade, blocked) in listOf(null to false, "legend" to false, "champion" to false, "challenger" to true, "gold" to true)) {
            val choice = MatchChoices.of(MatchContext(oppGrade = grade, rule = rule), DraftWatchRig.RULES).rule
            assertEquals(!blocked, choice.enabled)
            assertEquals(if (blocked) null else rule, choice.chosen.value)
            assertEquals(PanelText.Words(Phrase(if (blocked) "rule_none" else "rank_any")), choice.options[0].text)
        }
        assertEquals(PanelText.Plain("New rule 10"), MatchChoices.ruleText(DraftWatchRig.RULES[1]))
        assertEquals(false, MatchChoices.of(MatchContext(), emptyList()).rule.enabled)
    }

    @Test fun heroesOnTheBoardAreNotOfferedAgain() {
        val picks = BySide.of { side -> listOf(if (side == Side.ME) "c1000" else "c2000", null, null, null, null) }
        val board = Board(Side.ME, picks, BySide(listOf("c1001", "c1002"), listOf("c1003", null)))
        assertEquals(setOf("c2000", "c1001", "c1002", "c1003"), takenFor(DraftSlot.Pick(Side.ME, 0), board))
        assertEquals(setOf("c1000", "c2000", "c1003"), takenFor(DraftSlot.Preban(Side.OPP, 1), board))
        assertEquals(setOf("c1000", "c2000", "c1002"), takenFor(DraftSlot.Preban(Side.ME, 0), board))
    }

    @Test fun closestGuessesComeFirst() {
        val facts = facts(PanelState.MY_TURN, DraftAdvice(AdviceKind.WAIT))
        val slot = DraftSlot.Pick(Side.ME, 1)
        for ((hero, score) in listOf("c1004" to 0.7, "c1005" to 0.6, "c1006" to 0.55, "c1007" to 0.51)) draft.guess(slot, hero, score, 0.5)
        val panel = panel()
        panel.open(facts)
        panel.show(facts)
        panel.openBoard(facts)
        panel.openSlot(slot)
        val page = panel.show(facts).heroChoice!!
        assertEquals(Triple(Phrase("card_me", listOf("2")), Phrase("guess_first"), false), Triple(page.title, page.guessTitle, page.canClear))
        assertEquals(listOf("c1004", "c1005", "c1006"), page.guesses.map { it.code })
        assertEquals(listOf(5, 6), listOf(page.elements.size, page.roles.size))
        panel.back()
        panel.openSlot(DraftSlot.Pick(Side.ME, 2))
        assertNull(panel.show(facts).heroChoice!!.guessTitle)
    }

    @Test fun theNamesUnderTheListLeaveOutTheHeroOfTheRow() {
        val advice = DraftAdvice(
            AdviceKind.PICK, Phrase("turn_me_two"), rows = listOf(pick("c1000", 0.02)), matesTitle = Phrase("mates_of", listOf("Hero c1-0")),
            mates = listOf(listOf("c1000", "c1003"), listOf("c1004", "c1000")), replies = listOf(ReplyAdvice("c2003", 0.2)),
        )
        val names = card(facts(PanelState.MY_TURN, advice)).names
        assertEquals(listOf("Hero c1-3", "Hero c1-4"), names[0].heroes.map { it.name })
        assertEquals(Phrase("replies_title") to listOf("Hero c2-3"), names[1].let { view -> view.title to view.heroes.map { it.name } })
    }
}
