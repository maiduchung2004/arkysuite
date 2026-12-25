package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class DraftWatchTest {
    private val prebans = listOf("c0001", "c0002", "c0003", "c0004")
    private val vs = Scene.of(PreDraftScreen.VS)
    private val prebanWindow = Scene.of(PreDraftScreen.PREBAN)
    private val emptyBoard = Scene(DraftPcFixtures.board(Stage.READY), ScreenReading(PreDraftScreen.EMPTY_BOARD, null, null))
    private val fullBan = Scene(DraftPcFixtures.boardAfter(Stage.BAN, 6))

    private fun scene(stage: Stage, me: List<String?> = emptyList(), opp: List<String?> = emptyList(), prebans: List<String?>? = this.prebans) =
        Scene(DraftPcFixtures.board(stage, me, opp, prebans))

    private fun numbered(stage: Stage, me: Int, opp: Int) = scene(stage, List(me) { "c1%03d".format(it) }, List(opp) { "c2%03d".format(it) })

    private class RecordingReader : DraftReader, PreDraftReader {
        val calls = ArrayList<String>()
        val known = ArrayList<BySide<List<String?>>?>()
        var windowsAsBefore = 0

        override fun label(canon: Img) = SceneReader.label(canon).also { calls += "label" }

        override fun read(canon: Img, stage: Stage?) = SceneReader.read(canon, stage).also { calls += "screens" }

        override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? {
            calls += "cards"
            this.known += known
            return SceneReader.read(canon, label, known)
        }

        override fun endLook() = windowsAsBefore
    }

    @Test fun readsTheLabelThenTheScreensThenTheCards() {
        val reader = RecordingReader()
        val rig = DraftWatchRig(reader = reader, screens = reader)
        for ((picture, calls) in listOf<Pair<Scene?, List<String>>>(
            null to emptyList(), vs to listOf("label", "screens"), prebanWindow to listOf("label", "screens"),
            emptyBoard to listOf("label", "screens"), numbered(Stage.OPP_TURN, 0, 1) to listOf("label", "screens", "cards"),
        )) {
            reader.calls.clear()
            rig.step(picture)
            assertEquals(calls, reader.calls)
        }
        rig.step(numbered(Stage.OPP_TURN, 0, 1))
        assertEquals(2 to 2, reader.known.size to reader.known.count { it == null })
        rig.feed(1.0, numbered(Stage.OPP_TURN, 0, 1))
        assertEquals(listOf("c2000", null, null, null, null), reader.known.last()?.opp)
        reader.calls.clear()
        rig.step(emptyBoard)
        assertEquals(listOf("label", "screens", "cards"), reader.calls)
        assertEquals(10, rig.draftScreensRead)
    }

    @Test fun screensBeforeADraftNeverStartOne() {
        val rig = DraftWatchRig()
        for (screen in listOf(vs, prebanWindow, emptyBoard, vs)) rig.feed(5.0, screen)
        assertNull(rig.watch.tracker.draft)
        assertEquals(emptyList(), rig.log)
        assertEquals(listOf(PanelState.VS, PanelState.PREBAN_WINDOW, PanelState.EMPTY_BOARD, PanelState.VS), rig.views.map { it.state })
    }

    @Test fun readsFasterOnceAMatchIsKnown() {
        val rig = DraftWatchRig()
        val taken = ArrayList<Double>()
        val turn = numbered(Stage.MY_TURN, 0, 1)
        val script = listOf(Scene.NOTHING, null, vs, null, Scene.NOTHING, turn, turn, null, turn)
        val end = rig.run(*script.map { picture -> { taken += rig.now; picture } }.toTypedArray())
        assertEquals(listOf(1.0, 1.0, 0.25, 1.0, 0.25, 0.25, 0.25, 0.25), taken.zipWithNext { a, b -> b - a })
        assertTrue(rig.pauses.all { it == DraftWatch.ACTIVE_MS })
        assertEquals(DraftEnd(StopReason.USER, false), end)
        assertEquals(listOf("log_draft_watch", "log_draft_start"), rig.log.map { it.first }.take(2))
    }

    @Test fun prebansReadInPartAreLoggedOnceAtTheFirstPick() {
        val rig = DraftWatchRig()
        val prebans = listOf(null, "c1009", null, null).map { PrebanReading(it) }
        fun board(stage: Stage, me: Int, all: List<PrebanReading>) = Scene(numbered(stage, me, 0).reading!!.copy(prebans = all))
        rig.feed(2.0, board(Stage.MY_TURN, 0, prebans))
        assertEquals(listOf("log_draft_start"), rig.log.map { it.first })
        rig.feed(2.0, board(Stage.OPP_TURN, 1, prebans))
        rig.feed(2.0, board(Stage.OPP_TURN, 1, listOf("c1008", "c1009", "c2008", "c2009").map { PrebanReading(it) }))
        assertEquals(
            listOf("log_draft_start" to emptyList(), "log_draft_prebans_me" to listOf("Hero c1-9"), "log_draft_pick_me" to listOf("Hero c1-0")),
            rig.log,
        )
    }

    @Test fun aDraftIsOverTwelveSecondsAfterItsLastPicture() {
        for (picture in listOf(null, Scene.NOTHING)) {
            val rig = DraftWatchRig()
            rig.feed(2.0, numbered(Stage.MY_TURN, 0, 1))
            val before = rig.views.size
            assertEquals(PanelState.MY_TURN, rig.view.state)
            rig.feed(12.0, picture)
            assertNotNull(rig.watch.tracker.draft)
            assertEquals(before, rig.views.size)
            rig.step(picture)
            assertNull(rig.watch.tracker.draft)
            assertEquals(PanelState.WATCHING, rig.view.state)
            assertEquals(listOf("log_draft_start", "log_draft_end"), rig.log.map { it.first }.let { listOf(it.first(), it.last()) })
        }
    }

    @Test fun aDraftWithAdviceIsCountedOnce() {
        val rig = DraftWatchRig()
        rig.feed(2.0, vs)
        rig.feed(2.0, prebanWindow)
        assertEquals(0, rig.counts)
        for (draft in 1..2) {
            rig.feed(2.0, numbered(Stage.MY_TURN, 0, 1))
            rig.feed(2.0, numbered(Stage.OPP_TURN, 1, 1))
            assertEquals(draft, rig.counts)
            rig.feed(13.0, null)
        }
        assertEquals(2, rig.counts)
    }

    @Test fun savedDraftsSoundOncePerTurn() {
        for (bell in listOf(true, false)) {
            val rig = DraftWatchRig()
            rig.bell = bell
            var warned = 0
            for ((t, reading) in DraftPcFixtures.reads) {
                rig.step(reading?.let { Scene(it) }, t - rig.now)
                if (rig.view.lineTop(rig.now)?.low == true) warned++
            }
            val expected = "TURN TURN TURN BAN TURN TURN LOW_TIME TURN LOW_TIME BAN".split(' ').map(DraftSound::valueOf)
            assertEquals(if (bell) expected else emptyList(), rig.sounds)
            assertTrue(warned > 2)
        }
    }

    @Test fun aBreakDoesNotAnnounceTheSameTurnAgain() {
        val rig = DraftWatchRig()
        val lost = DraftTracker.END_AFTER + 2
        fun turn(me: List<String>, opp: List<String>, prebans: List<String> = this.prebans) = scene(Stage.MY_TURN, me, opp, prebans)
        rig.feed(5.0, scene(Stage.OPP_TURN))
        rig.feed(10.0, turn(emptyList(), listOf("c0010")))
        assertEquals(listOf(DraftSound.TURN) to "0:51", rig.sounds to rig.clock)
        rig.feed(lost, null)
        assertNull(rig.watch.tracker.draft)
        assertNull(rig.view.lineTop(rig.now))
        rig.feed(6.0, turn(listOf("c0011"), listOf("c0010")))
        assertEquals(listOf(DraftSound.TURN) to "0:31", rig.sounds to rig.clock)
        rig.feed(22.0, turn(listOf("c0011"), listOf("c0010")))
        assertEquals(listOf(DraftSound.TURN, DraftSound.LOW_TIME), rig.sounds)
        assertEquals("time_almost_up", rig.view.lineTop(rig.now)?.words?.key)
        rig.feed(lost, null)
        rig.forgetSounds()
        rig.feed(3.0, turn(listOf("c0011", "c0012"), listOf("c0010", "c0013", "c0014")))
        assertEquals(listOf(DraftSound.TURN) to null, rig.sounds to rig.clock)
        rig.feed(lost, null)
        rig.forgetSounds()
        rig.feed(3.0, turn(emptyList(), emptyList(), listOf("c0005", "c0006", "c0007", "c0008")))
        assertEquals(listOf(DraftSound.TURN), rig.sounds)
    }

    @Test fun wrongLabelsDoNotAnnounceTheTurnAgain() {
        class Part(val seconds: Double, val stage: Stage?, val me: Int, val opp: Int)
        class Plan(val period: Double, val parts: List<Part>, val sounds: List<DraftSound>, val clock: String?)

        val mine = Stage.MY_TURN
        val theirs = Stage.OPP_TURN
        val opening = listOf(Part(5.0, theirs, 0, 0), Part(20.0, mine, 0, 1))
        for (plan in listOf(
            Plan(1.0, listOf(Part(5.0, mine, 1, 1), Part(1.0, theirs, 1, 1), Part(27.0, mine, 1, 1)), listOf(DraftSound.TURN, DraftSound.LOW_TIME), "0:08"),
            Plan(1.0, listOf(Part(5.0, mine, 0, 1), Part(2.0, theirs, 0, 1), Part(5.0, mine, 0, 1)), listOf(DraftSound.TURN), "0:29"),
            Plan(
                0.25, listOf(Part(0.5, mine, 2, 1), Part(10.0, null, 0, 0), Part(1.0, theirs, 2, 3), Part(10.0, mine, 2, 3)),
                listOf(DraftSound.TURN, DraftSound.TURN), null,
            ),
        )) {
            val rig = DraftWatchRig()
            for (part in opening + plan.parts) rig.feed(part.seconds, part.stage?.let { numbered(it, part.me, part.opp) }, plan.period)
            assertEquals(plan.sounds, rig.sounds)
            if (plan.clock != null) assertEquals(plan.clock, rig.clock)
        }
    }

    @Test fun panelFollowsTheScreens() {
        val rig = DraftWatchRig()
        val seen = listOf(
            Scene.NOTHING to Triple(PanelState.WATCHING, PanelZone.BUBBLE, null),
            vs to Triple(PanelState.VS, PanelZone.BUBBLE, null),
            prebanWindow to Triple(PanelState.PREBAN_WINDOW, null, null),
            Scene.NOTHING to Triple(PanelState.VS, PanelZone.BUBBLE, null),
            emptyBoard to Triple(PanelState.EMPTY_BOARD, null, null),
            numbered(Stage.OPP_TURN, 0, 0) to Triple(PanelState.OPP_TURN, PanelZone.LINE, PanelTone.OPPONENT),
            numbered(Stage.MY_TURN, 0, 1) to Triple(PanelState.MY_TURN, PanelZone.LINE, PanelTone.ACCENT),
            fullBan to Triple(PanelState.FINAL_BAN, PanelZone.LINE, PanelTone.FINAL_BAN),
            Scene(DraftPcFixtures.boardAfter(Stage.READY, 6)) to Triple(PanelState.READY, null, null),
        )
        for ((picture, expected) in seen) {
            rig.feed(2.0, picture)
            assertEquals(expected, rig.view.let { Triple(it.state, it.zone, it.line?.tone) })
        }
        assertEquals(StatusDot.WATCHING, rig.view.dot)
    }

    @Test fun emptyBoardStaysHiddenOnlyWhileItCanStillStart() {
        val rig = DraftWatchRig()
        rig.feed(1.0, emptyBoard)
        rig.feed(11.75, Scene.NOTHING)
        assertEquals(PanelState.EMPTY_BOARD, rig.view.state)
        rig.feed(0.5, Scene.NOTHING)
        assertEquals(PanelState.VS, rig.view.state)
        rig.feed(LobbyWatch.LOBBY_KEPT, Scene.NOTHING)
        assertEquals(PanelState.WATCHING, rig.view.state)
    }

    @Test fun theLineSaysWhoseTurnItIsAndWhatToDo() {
        val rig = DraftWatchRig()
        rig.feed(2.0, numbered(Stage.OPP_TURN, 0, 0))
        assertEquals(Phrase("stage_opp_turn") to Phrase("line_threat", listOf("Hero c2-9")), rig.view.line!!.let { it.turn to it.advice })
        rig.feed(2.0, numbered(Stage.MY_TURN, 0, 1))
        val line = rig.view.line!!
        assertEquals(Phrase("stage_my_turn") to Phrase("line_pick", listOf("Hero c1-9")), line.turn to line.advice)
        assertEquals(HeroCell("c1009", "Hero c1-9"), line.hero)
        assertEquals(LineTop(Phrase("stage_my_turn"), "0:59", false), rig.view.lineTop(rig.now))
        rig.feed(49.0, numbered(Stage.MY_TURN, 1, 1))
        assertEquals(LineTop(Phrase("time_almost_up", listOf("0:10")), null, true), rig.view.lineTop(rig.now))
        assertEquals(LineTop(Phrase("stage_my_turn"), null, false), rig.view.lineTop(rig.now + 3.25))
        rig.feed(2.0, fullBan)
        assertEquals(Phrase("stage_ban") to Phrase("line_ban", listOf("Hero c2-1")), rig.view.line!!.let { it.turn to it.advice })
    }

    @Test fun theFinalBanNeedsEveryHero() {
        val rig = DraftWatchRig()
        rig.feed(2.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.feed(2.0, numbered(Stage.MY_TURN, 0, 1))
        rig.feed(2.0, scene(Stage.BAN, List(5) { "c1%03d".format(it) }, listOf("c2000", "c2001", null, "c2003", "c2004")))
        assertEquals(Phrase("unread"), rig.view.line!!.advice)
        assertNull(rig.view.line!!.hero)
        rig.watch.openCard()
        val card = rig.view.suggestions!!
        assertEquals(Triple(Phrase("final_ban"), emptyList<RowView>(), listOf(Phrase("note_unknown"))), Triple(card.title, card.rows, card.notes))
        rig.watch.openBoard()
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 2))
        rig.watch.chooseHero("c2002")
        assertEquals(PanelPage.BOARD, rig.view.page)
        assertEquals("Hero c2-2", rig.view.board!!.sides.opp.cards[2].hero?.name)
        assertEquals(Phrase("line_ban", listOf("Hero c2-1")), rig.view.line!!.advice)
        rig.watch.back()
        assertEquals(1, rig.view.suggestions!!.rows.size)
    }

    @Test fun cardOpensOnTheBubbleOrLineAndClosesOnHiddenScreens() {
        val rig = DraftWatchRig()
        rig.feed(1.0, Scene.NOTHING)
        rig.watch.openCard()
        assertEquals(Triple(PanelZone.PRE_DRAFT_CARD, PanelPage.SUGGESTIONS, true), Triple(rig.view.zone, rig.view.page, rig.view.suggestions!!.canStop))
        rig.feed(1.0, vs)
        assertEquals(PanelZone.PRE_DRAFT_CARD to PanelPage.SUGGESTIONS, rig.view.zone to rig.view.page)
        rig.feed(1.0, prebanWindow)
        assertEquals(null to null, rig.view.zone to rig.view.page)
        rig.watch.openCard()
        assertNull(rig.view.page)
        rig.feed(1.0, numbered(Stage.OPP_TURN, 0, 0))
        assertEquals(PanelZone.LINE to null, rig.view.zone to rig.view.page)
        rig.watch.openCard()
        assertEquals(Triple(PanelZone.DRAFT_CARD, false, true), rig.view.suggestions!!.let { Triple(rig.view.zone, it.canStop, it.canCorrect) })
        rig.feed(1.0, numbered(Stage.MY_TURN, 0, 1))
        assertEquals(PanelZone.DRAFT_CARD to PanelTone.ACCENT, rig.view.zone to rig.view.suggestions!!.tone)
        rig.watch.closeCard()
        assertEquals(PanelZone.LINE to null, rig.view.zone to rig.view.page)
        rig.watch.openCard()
        rig.feed(1.0, Scene(DraftPcFixtures.boardAfter(Stage.READY, 6)))
        assertEquals(null to null, rig.view.zone to rig.view.page)
    }

    @Test fun suggestionsAreAskedForOnlyWhenTheBoardChanges() {
        val adviser = SimpleAdviser()
        val rig = DraftWatchRig(adviser = adviser)
        rig.feed(4.0, numbered(Stage.MY_TURN, 0, 1))
        val asked = adviser.asked.size
        rig.watch.openCard()
        val card = rig.view.suggestions!!
        rig.feed(20.0, numbered(Stage.MY_TURN, 0, 1))
        assertEquals(asked, adviser.asked.size)
        assertEquals(card, rig.view.suggestions)
        rig.watch.chooseRule("rta_cs_dodge_down_desc")
        assertEquals(asked + 1, adviser.asked.size)
        assertEquals("rta_cs_dodge_down_desc", adviser.asked.last().second.rule)
    }

    @Test fun boardCanBeCorrectedAndClearedByHand() {
        val rig = DraftWatchRig()
        rig.feed(5.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.feed(2.0, numbered(Stage.MY_TURN, 0, 1))
        rig.watch.openBoard()
        assertNull(rig.view.page)
        rig.watch.openCard()
        rig.watch.openBoard()
        val board = rig.view.board!!
        assertEquals(Phrase("first_opp") to null, board.firstPick to board.chosenFirstPick.side)
        assertEquals(listOf("first_auto", "first_me", "first_opp"), board.firstPickOptions.map { it.words.key })
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 0))
        val choice = rig.view.heroChoice!!
        assertEquals(Triple(Phrase("pick_opp", listOf("1")), true, emptyList<HeroCell>()), Triple(choice.title, choice.canClear, choice.heroes))
        rig.watch.press(HeroElement.FIRE)
        rig.watch.press(HeroRole.KNIGHT)
        assertEquals(listOf("c1000", "c2000"), rig.view.heroChoice!!.heroes.map { it.code })
        rig.watch.press(HeroElement.FIRE)
        assertEquals(listOf("Hero c1-0", "Hero c1-6", "Hero c2-0", "Hero c2-6"), rig.view.heroChoice!!.heroes.map { it.name })
        rig.watch.chooseHero("c2006")
        rig.feed(3.0, numbered(Stage.MY_TURN, 0, 1))
        assertEquals("c2006", rig.view.board!!.sides.opp.cards[0].hero?.code)
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 0))
        rig.watch.chooseHero(null)
        assertNull(rig.view.board!!.sides.opp.cards[0].hero)
        rig.feed(3.0, numbered(Stage.MY_TURN, 0, 1))
        assertEquals("c2000", rig.view.board!!.sides.opp.cards[0].hero?.code)
        rig.watch.chooseFirstPick(Side.ME)
        assertEquals(Phrase("first_me") to Side.ME, rig.view.board!!.let { it.firstPick to it.chosenFirstPick.side })
        rig.watch.chooseFirstPick(null)
        assertEquals(Phrase("first_opp") to null, rig.view.board!!.let { it.firstPick to it.chosenFirstPick.side })
        rig.watch.openSlot(DraftSlot.Preban(Side.OPP, 1))
        assertEquals(Phrase("preban_opp", listOf("2")), rig.view.heroChoice!!.title)
        rig.watch.back()
        rig.watch.back()
        assertEquals(PanelPage.SUGGESTIONS, rig.view.page)
    }

    @Test fun aPhoneThatReadsNoCardSaysSo() {
        val nothing = listOf<String?>(null, null, null, null)
        val rig = DraftWatchRig()
        rig.feed(8.0, scene(Stage.OPP_TURN, prebans = nothing))
        rig.feed(10.0, scene(Stage.MY_TURN, prebans = nothing))
        assertEquals(false to "line_pick", rig.view.line!!.let { it.opensBoard to it.advice.key })
        rig.feed(2.0, scene(Stage.OPP_TURN, prebans = nothing))
        assertEquals(LineView(PanelTone.OPPONENT, Phrase("stage_opp_turn"), null, Phrase("unread"), true), rig.view.line)
        rig.watch.openCard()
        assertEquals(PanelPage.BOARD to Phrase("screen_unread"), rig.view.page to rig.view.board!!.note)
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 0))
        rig.watch.chooseHero("c2000")
        assertEquals(null to false, rig.view.board!!.note to rig.view.line!!.opensBoard)
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 0))
        rig.watch.chooseHero(null)
        assertTrue(rig.view.line!!.opensBoard)
        rig.step(scene(Stage.OPP_TURN, opp = listOf("c2000"), prebans = nothing))
        assertEquals(false to "line_threat", rig.view.line!!.let { it.opensBoard to it.advice.key })
    }

    @Test fun aHeroReadOnceMeansTheCardsAreReadable() {
        val rig = DraftWatchRig()
        val nothing = listOf<String?>(null, null, null, null)
        rig.feed(8.0, scene(Stage.OPP_TURN, prebans = nothing))
        rig.step(scene(Stage.OPP_TURN, prebans = listOf(null, null, "c0003", null)))
        rig.feed(10.0, scene(Stage.MY_TURN, prebans = nothing))
        rig.feed(10.0, scene(Stage.OPP_TURN, prebans = nothing))
        assertEquals("line_threat", rig.view.line!!.advice.key)
    }

    @Test fun aWrongLabelIsNotAFinishedTurn() {
        val rig = DraftWatchRig()
        val nothing = listOf<String?>(null, null, null, null)
        rig.feed(8.0, scene(Stage.OPP_TURN, prebans = nothing))
        rig.feed(1.0, scene(Stage.MY_TURN, prebans = nothing))
        rig.feed(1.0, scene(Stage.OPP_TURN, prebans = nothing))
        assertEquals(false, rig.view.line!!.opensBoard)
    }

    @Test fun onlyTheScreenAndTheCaptureEndTheSession() {
        fun fail(reason: StopReason): () -> Img? = { throw BotError(reason) }
        for (reason in listOf(StopReason.SCREEN_OFF, StopReason.CAPTURE_STOPPED)) {
            val end = DraftWatchRig().run({ vs }, fail(reason), { vs })
            assertEquals(Triple(reason, false, true), Triple(end.reason, end.isError, end.cause is BotError))
        }
        val noGamePicture = listOf(
            StopReason.SCREEN_CHANGED, StopReason.GAME_NOT_ON_TOP, StopReason.UNSUPPORTED_SCREEN, StopReason.A11Y_DISCONNECTED,
            StopReason.TOO_SMALL, StopReason.NO_CAPTURE,
        )
        val rig = DraftWatchRig()
        assertEquals(DraftEnd(StopReason.USER, false), rig.run(*noGamePicture.map(::fail).toTypedArray(), { vs }))
        assertEquals(noGamePicture.size to PanelState.VS, rig.measuredAgain to rig.view.state)
        val crash = IllegalStateException("crash")
        assertEquals(DraftEnd(StopReason.UNEXPECTED, true, crash), DraftWatchRig().run({ throw crash }))
    }

    @Test fun aStopIsNeverAnError() {
        val rig = DraftWatchRig()
        assertEquals(DraftEnd(StopReason.USER, false), rig.run({ rig.watch.stop(); error("the capture is closed") }))
        for (stop in listOf(StopRequested(), InterruptedException())) {
            assertEquals(DraftEnd(StopReason.USER, false), DraftWatchRig().run({ throw stop }))
        }
    }

    @Test fun rankReadOnTheScreenIsUsedButNotSaved() {
        val adviser = SimpleAdviser()
        val rig = DraftWatchRig(MatchContext(myGrade = "legend"), adviser = adviser)
        rig.feed(1.0, Scene.of(PreDraftScreen.VS, Side.ME, OpponentRank.SILVER))
        assertEquals(MatchContext("legend", "gold"), adviser.asked.last().second)
        assertEquals(Side.ME, adviser.asked.last().first!!.firstPick)
        rig.feed(1.0, numbered(Stage.MY_TURN, 0, 0))
        assertEquals(Side.ME to "gold", rig.watch.tracker.draft!!.firstPick to adviser.asked.last().second.oppGrade)
        rig.feed(13.0, null)
        assertNull(adviser.asked.last().second.oppGrade)
        assertEquals(emptyList(), rig.saved)
    }

    @Test fun rankAndRuleChosenByHandAreSavedAndLastOneDraft() {
        val rule = "rta_cs_dodge_down_desc"
        val rig = DraftWatchRig()
        rig.watch.chooseMyGrade("legend")
        rig.watch.chooseOpponentGrade("champion")
        rig.watch.chooseRule(rule)
        assertEquals(MatchContext("legend", "champion", rule), rig.saved.last())
        rig.feed(2.0, numbered(Stage.MY_TURN, 1, 1))
        assertEquals(3, rig.saved.size)
        rig.feed(13.0, null)
        assertEquals(MatchContext("legend"), rig.saved.last())
        rig.feed(3.0, numbered(Stage.MY_TURN, 1, 1))
        assertEquals(MatchContext("legend", "champion", rule), rig.saved.last())
        rig.run({ null })
        assertEquals(MatchContext("legend"), rig.saved.last())
    }

    @Test fun usedHeroesAreTickedAfterADraft() {
        val rig = DraftWatchRig(MatchContext(owned = setOf("c1000", "c1011")))
        rig.feed(2.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.feed(2.0, fullBan)
        rig.feed(13.0, null)
        assertEquals((0..4).map { "c1%03d".format(it) }.toSet() + "c1011", rig.saved.last().owned)
        assertEquals("draft_auto_ticked" to listOf("Hero c1-1, Hero c1-2, Hero c1-3, Hero c1-4"), rig.log.last())
    }

    @Test fun usedHeroesAreTickedWhenTheSessionEndsAfterTheFinalBan() {
        fun ownedAtTheEnd(last: Scene): Set<String>? {
            val rig = DraftWatchRig(MatchContext(owned = setOf("c1000")))
            rig.feed(2.0, numbered(Stage.OPP_TURN, 0, 0))
            rig.feed(2.0, last)
            rig.run({ last })
            return rig.saved.lastOrNull()?.owned
        }
        assertEquals((0..4).map { "c1%03d".format(it) }.toSet(), ownedAtTheEnd(fullBan))
        assertNull(ownedAtTheEnd(numbered(Stage.MY_TURN, 1, 1)))
    }

    @Test fun aCaptureProblemIsLoggedOnceUntilItChanges() {
        fun fail(reason: StopReason): () -> Img? = { throw BotError(reason) }
        val rig = DraftWatchRig()
        val small = fail(StopReason.TOO_SMALL)
        rig.run(small, { null }, small, fail(StopReason.SCREEN_CHANGED), { vs }, fail(StopReason.SCREEN_CHANGED))
        assertEquals(
            listOf("err_too_small", "err_screen_changed", "err_screen_changed").map { "no game picture: $it" },
            rig.traces.filter { it.startsWith("no game picture") },
        )
        assertEquals(4, rig.measuredAgain)
    }

    @Test fun theTimeOfAReadingIsTakenBeforeThePicture() {
        val rig = DraftWatchRig()
        val slowCapture: () -> Img? = {
            rig.sleep(400)
            numbered(Stage.MY_TURN, 1, 1)
        }
        rig.run(slowCapture, slowCapture, slowCapture)
        assertEquals(rig.now - 0.65, rig.watch.tracker.draft!!.last, 1e-9)
    }

    @Test fun theLogNamesUnreadCardsOnce() {
        val rig = DraftWatchRig()
        rig.feed(5.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.feed(5.0, numbered(Stage.MY_TURN, 0, 1))
        rig.feed(5.0, scene(Stage.OPP_TURN, listOf("c1000", null), listOf("c2000")))
        rig.feed(5.0, scene(Stage.OPP_TURN, listOf("c1000", null), listOf("c2000", "c2001", "c2002")))
        assertEquals(1, rig.traces.count { it.startsWith("unread me card 2: empty") })
        assertTrue(rig.traces.any { it == "pick opp card 1: c2000" })
        assertTrue(rig.traces.any { it.matches(Regex("""read my_turn 1\.000 off 0\.0 in 0\.000 s, (\d more like the last line, )?0 windows as before, 1x1""")) })
        assertEquals(rig.traces.count { it.startsWith("stage ") }, rig.traces.count { it.startsWith("board (state, closest, score/gap/gain) me: ") })
    }

    @Test fun readingsLikeTheLastOneAreCountedNotWritten() {
        val rig = DraftWatchRig()
        repeat(25) { rig.step(numbered(Stage.OPP_TURN, 0, 1)) }
        val reads = rig.traces.filter { it.startsWith("read ") }
        assertEquals(3, reads.size, "$reads")
        assertEquals(listOf(false, true, true), reads.map { "s, 9 more like the last line, " in it })
        assertTrue(reads.all { it.endsWith(", 1x1") })
    }

    @Test fun theLogSaysWhatACorrectionReplaced() {
        val rig = DraftWatchRig()
        rig.feed(5.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.feed(5.0, scene(Stage.OPP_TURN, listOf("c1000", null), listOf("c2000")))
        rig.watch.openCard()
        rig.watch.openBoard()
        rig.watch.openSlot(DraftSlot.Pick(Side.OPP, 0))
        rig.watch.chooseHero("c2003")
        rig.watch.chooseFirstPick(Side.ME)
        assertTrue("corrected opp card 1: c2003, was c2000" in rig.traces, "${rig.traces}")
        assertTrue(rig.traces.any { it.startsWith("corrected first pick: me, was ") }, "${rig.traces}")
    }

    @Test fun aLabelNeverReadLeavesItsBestScore() {
        val rig = DraftWatchRig(reader = object : DraftReader by RecordingReader() {
            override fun label(canon: Img) = LabelReading(null, 0.71)
        })
        rig.feed(10.0, numbered(Stage.OPP_TURN, 0, 0))
        rig.step(vs)
        assertEquals(1, rig.traces.count { it.startsWith("no draft screen for ") && it.endsWith("best label score=0.710 (limit 0.75)") }, "${rig.traces}")
    }

    @Test fun theLogCountsTheWindowsKeptFromTheLookBefore() {
        val reader = RecordingReader()
        val rig = DraftWatchRig(reader = reader, screens = reader)
        rig.step(numbered(Stage.OPP_TURN, 0, 1))
        reader.windowsAsBefore = 14
        rig.step(numbered(Stage.MY_TURN, 0, 1), 5.0)
        assertEquals(listOf("0", "14"), rig.traces.filter { it.startsWith("read ") }.map { it.substringAfter(" s, ").substringBefore(" windows") })
    }

    @Test fun realPicturesGiveThePanelOfTheSpec() {
        val reader = DraftWatchReplay.RecordedReader()
        val assets = DraftTestData.assets
        val rig = DraftWatchRig(reader = reader, screens = reader, adviser = DraftAdvisor(assets), heroes = assets.heroes)
        fun look(name: String) = rig.feed(3.0, DraftWatchReplay.Picture("vision/${name}_1280x720_canon.png"))
        for (name in listOf("04_pick", "09_pick")) {
            look(name)
            assertEquals(Triple(PanelZone.LINE, PanelTone.OPPONENT, "line_threat"), rig.view.line!!.let { Triple(rig.view.zone, it.tone, it.advice.key) })
        }
        look("16_stage")
        assertEquals(LineView(PanelTone.FINAL_BAN, Phrase("stage_ban"), null, Phrase("unread"), false), rig.view.line)
        rig.watch.openCard()
        rig.watch.openBoard()
        for ((card, hero) in listOf(2 to "c2071", 4 to "c5190")) {
            rig.watch.openSlot(DraftSlot.Pick(Side.OPP, card))
            rig.watch.chooseHero(hero)
        }
        rig.watch.back()
        val rows = rig.view.suggestions!!.rows
        assertEquals(CARDS - 1, rows.size)
        assertEquals(Phrase("line_ban", listOf(rows[0].hero.name)), rig.view.line!!.advice)
        look("20_banned")
        assertEquals(PanelState.READY to null, rig.view.state to rig.view.zone)
    }

    @Test fun recordedRunsEqualThePc() {
        val reader = DraftWatchReplay.RecordedReader()
        val steps = DraftWatchReplay.compareWithThePc(reader, reader) { DraftWatchReplay.Picture(it) }
        assertEquals(916, steps)
    }
}
