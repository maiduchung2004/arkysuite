package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftPcFixtures.board
import io.github.maiduchung2004.arkysuite.core.draft.DraftPcFixtures.boardAfter
import io.github.maiduchung2004.arkysuite.core.draft.DraftPcFixtures.reads
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.int
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.list
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.texts
import kotlin.math.abs
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNotSame
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue
import org.junit.Test

class DraftTrackerTest {
    private class Numbers<T : Any> {
        private val seen = ArrayList<T>()

        fun of(thing: T): Int {
            val at = seen.indexOfFirst { it === thing }
            if (at >= 0) return at
            seen += thing
            return seen.size - 1
        }
    }

    private fun keys(value: BySide<*>): Map<String, Any?> = Side.entries.associate { it.key to value[it] }

    private fun slotKey(slot: DraftSlot): String = when (slot) {
        is DraftSlot.Pick -> "pick.${slot.side.key}.${slot.card}"
        is DraftSlot.Preban -> "preban.${slot.side.key}.${slot.place}"
    }

    private fun plain(value: Any?): Any? = when (value) {
        is Number -> value.toDouble()
        is Map<*, *> -> value.entries.associate { it.key to plain(it.value) }
        is List<*> -> value.map(::plain)
        else -> value
    }

    private class Replay {
        val tracker = DraftTracker()
        val drafts = Numbers<TrackedDraft>()
        val turns = Numbers<DraftTurn>()
        var ended: TrackedDraft? = null
    }

    private fun Replay.event(event: TrackerEvent): Map<String, Any?> = when (event) {
        is TrackerEvent.Started -> mapOf("kind" to "start", "draft" to drafts.of(event.draft))
        is TrackerEvent.StageChanged -> mapOf("kind" to "stage", "stage" to event.stage.key)
        is TrackerEvent.Picked -> mapOf("kind" to "pick", "side" to event.side.key, "card" to event.card, "hero" to event.hero)
        is TrackerEvent.Banned -> mapOf("kind" to "banned", "side" to event.side.key, "hero" to event.hero)
        is TrackerEvent.Ended -> event.draft.let {
            mapOf(
                "kind" to "end", "draft" to drafts.of(it), "first_pick" to it.firstPick?.key, "prebans" to keys(it.prebans),
                "picks" to keys(it.picks), "banned" to keys(it.banned), "complete" to it.complete(),
            )
        }
    }

    private fun Replay.state(): Map<String, Any?>? {
        val d = tracker.draft ?: return null
        val turn = d.turn?.let { mapOf("number" to turns.of(it), "stage" to it.stage.key, "start" to it.start, "cards" to it.cards) }
        val afterBreak = ended?.let {
            mapOf("same_match" to DraftTracker.sameMatch(it.facts(), d.facts()), "same_turn" to DraftTracker.sameTurn(it, d))
        }
        return mapOf(
            "draft" to drafts.of(d), "start" to d.start, "stage" to d.stage?.key, "stage_since" to d.stageSince, "changed" to d.changed,
            "first_pick" to d.firstPick?.key, "picks" to keys(d.picks), "held" to keys(d.held), "prebans" to keys(d.prebans),
            "banned" to keys(d.banned), "turn" to turn, "guesses" to d.guessedSlots.associate { slotKey(it) to d.guesses(it) },
            "after_break" to afterBreak,
        )
    }

    private fun Replay.step(step: Map<String, Any?>, readings: List<BoardReading?>, name: String): Double? {
        if ("correct" in step) {
            val key = step["correct"] as String
            val value = step["value"] as String?
            DraftTestData.slot(key)?.let { tracker.correct(it, value) } ?: tracker.correctFirstPick(Side.of(value))
        } else if ("label_first" in step) {
            tracker.draft!!.labelFirstPick = Side.of(step["label_first"] as String?)
        } else {
            val events = tracker.update(step["t"].number(), step["reading"]?.let { readings[it.int()] })
            events.filterIsInstance<TrackerEvent.Ended>().forEach { ended = it.draft }
            assertEquals(plain(step["events"]), plain(events.map { event(it) }), name)
            return step["t"].number()
        }
        return tracker.draft?.last
    }

    @Test fun everyRecordedStepEqualsThePc() {
        val data = DraftTestData.json("tracker")
        val readings = data["readings"].objects().map { DraftTestData.reading(it) }
        var steps = 0
        var skipped = 0
        for (case in data["cases"].objects()) {
            if (case["marks_bans_by_hand"] == true) {
                skipped++
                continue
            }
            val replay = Replay()
            var expected: Any? = null
            for ((at, step) in case["steps"].objects().withIndex()) {
                val name = "${case["name"]} step $at"
                val now = replay.step(step, readings, name)
                if ("state" in step) expected = plain(step["state"])
                assertEquals(expected, plain(replay.state()), name)
                val board = replay.tracker.board
                assertEquals(step["read_at"]?.number(), board?.readAt, name)
                if (board != null) {
                    assertEquals(step["time_left"]?.int(), replay.tracker.timeLeft(now!!), name)
                    assertEquals(step["time_low"], replay.tracker.timeLow(now), name)
                    assertEquals(replay.tracker.draft!!.picks, replay.tracker.known, name)
                    assertEquals(replay.tracker.draft!!.changed, board.changedAt, name)
                }
                steps++
            }
        }
        println("tracker: $steps steps equal the PC, $skipped cases with bans marked by hand left out")
        assertEquals(2, skipped)
        assertTrue(steps > 15_000)
    }

    @Test fun firstPickerTableEqualsThePc() {
        for (row in DraftTestData.json("tracker_rules")["first_picker"].objects()) {
            val first = DraftTracker.firstPicker(Side.of(row["turn"] as String)!!, row["me"].int(), row["opp"].int())
            assertEquals(row["first"], first?.key, "$row")
        }
    }

    @Test fun sameMatchTableEqualsThePc() {
        fun facts(value: Any?): MatchFacts = value.obj().let { fields ->
            MatchFacts(
                fields["start"].number(), fields["last"].number(), Stage.of(fields["stage"] as String?), DraftTestData.heroes(fields["picks"]),
                fields["read_prebans"].list().map { it as String? }, fields["fixed"].texts().mapNotNull { DraftTestData.slot(it) }.toSet(),
            )
        }
        val rows = DraftTestData.json("tracker_rules")["same_match"].objects()
        for (row in rows) assertEquals(row["same_match"], DraftTracker.sameMatch(facts(row["old"]), facts(row["new"])), "$row")
        assertEquals(setOf(true, false, null), rows.map { it["same_match"] }.toSet())
    }

    @Test fun everyTurn() {
        val counts = listOf(0 to 0, 1 to 0, 1 to 2, 3 to 2, 3 to 4, 5 to 4)
        for ((at, count) in counts.withIndex()) {
            val turn = if (at % 2 == 0) Side.ME else Side.OPP
            assertEquals(Side.ME, DraftTracker.firstPicker(turn, count.first, count.second))
            assertEquals(Side.OPP, DraftTracker.firstPicker(turn.other, count.second, count.first))
        }
    }

    @Test fun impossibleTurn() = assertNull(DraftTracker.firstPicker(Side.ME, 4, 0))

    @Test fun recordedVideo() {
        val tracker = DraftTracker()
        val drafts = ArrayList<TrackedDraft>()
        for ((t, reading) in reads) drafts += tracker.update(t, reading).filterIsInstance<TrackerEvent.Ended>().map { it.draft }
        tracker.draft?.let { drafts += it }
        assertEquals(2, drafts.size)
        val truth = DraftPcFixtures.json("reads_truth.json").objects()
        for (d in drafts) {
            assertTrue(d.complete())
            val matching = truth.filter { match ->
                match["first_pick"] == d.firstPick?.key && match["picks"] == keys(d.picks) && Side.entries.all { side ->
                    val banned = d.banned[side]?.let { d.picks[side][it] }
                    match["banned"].obj()[side.key] == banned && d.prebans[side].containsAll(match["prebans"].obj()[side.key].texts())
                }
            }
            assertEquals(1, matching.size)
        }
    }

    private val readyReads = reads.filter { (t, reading) -> reading?.stage == Stage.READY && t > 540 && t < 566 }

    @Test fun oneStrayReadChangesNothing() {
        val tracker = DraftTracker()
        for ((t, reading) in readyReads.take(8)) tracker.update(t, reading)
        val before = tracker.draft!!.picks
        val (t, reading) = readyReads[8]
        val mine = reading!!.cards.me.mapIndexed { i, card -> if (i == 0) card.copy(hero = "c1001", state = CardState.LOCKED) else card }
        tracker.update(t, reading.copy(cards = BySide(mine, reading.cards.opp)))
        assertEquals(before, tracker.draft!!.picks)
    }

    private fun picksOf(vararg teams: Pair<Side, List<String>>): BySide<List<String>> = BySide.of { side -> teams.toMap()[side].orEmpty() }

    private fun frame(stage: Stage, picks: BySide<List<String>>): BoardReading = board(stage, picks.me, picks.opp)

    @Test fun openingPickSurvivesConflictingTurnReadings() {
        for ((first, start, next) in listOf(Triple(Side.ME, Stage.MY_TURN, Stage.OPP_TURN), Triple(Side.OPP, Stage.OPP_TURN, Stage.MY_TURN))) {
            val tracker = DraftTracker()
            for (tick in 0 until 4) tracker.update(tick / 4.0, board(start))
            assertEquals(first, tracker.draft!!.firstPick)
            for (tick in 4 until 8) tracker.update(tick / 4.0, frame(next, picksOf(first to listOf("c0001"))))
            assertEquals(1, PickOrder.numberOf(PickOrder.roleOf(first, tracker.draft!!.firstPick!!), 0))
            val conflicting = frame(start, picksOf(first to listOf("c0001"), first.other to listOf("c0002")))
            for (tick in 8 until 48) tracker.update(tick / 4.0, conflicting)
            assertEquals(first, tracker.draft!!.firstPick)
        }
    }

    @Test fun midDraftUsesDistinctConfirmedTurnEvidence() {
        val tracker = DraftTracker()
        val frames = listOf(
            board(Stage.MY_TURN, opp = listOf("c0001")),
            board(Stage.MY_TURN, listOf("c0002", "c0003"), listOf("c0001")),
            board(Stage.OPP_TURN, listOf("c0002", "c0003", "c0006"), listOf("c0001", "c0004", "c0005")),
        )
        for ((i, reading) in frames.withIndex()) for (tick in 0 until if (i == 2) 40 else 8) tracker.update(2 * i + tick / 4.0, reading)
        assertEquals(Side.OPP, tracker.draft!!.firstPick)
    }

    @Test fun endsAfterAGap() {
        val tracker = DraftTracker()
        val reading = reads.first { it.second?.stage == Stage.MY_TURN }.second
        tracker.update(0.0, reading)
        tracker.update(0.25, reading)
        assertEquals(emptyList(), tracker.update(DraftTracker.END_AFTER, null))
        assertTrue(tracker.update(DraftTracker.END_AFTER + 1, null).first() is TrackerEvent.Ended)
        assertNull(tracker.board)
    }

    @Test fun sameMatchAfterABreak() {
        val mine = listOf("c0001", "c0002")
        val usual = mine + listOf("c0003", "c0004")
        val ten = (10 until 20).map { "c00$it" }

        fun match(start: Double, picks: List<String> = emptyList(), prebans: List<String> = usual, stage: Stage = Stage.MY_TURN) = MatchFacts(
            start, start + 2, stage, BySide(List(CARDS) { picks.getOrNull(CARDS + it) }, List(CARDS) { picks.getOrNull(it) }),
            List(2 * PREBANS) { prebans.getOrNull(it) }, emptySet(),
        )
        val old = match(0.0, listOf("c0010", "c0011"))
        val bare = match(0.0)
        val opponentPrebanDiffers = mine + listOf("c0003", "c0006")
        val cases = listOf(
            Triple("same picks", old to match(20.0, listOf("c0010", "c0011")), true),
            Triple("one more pick", old to match(20.0, listOf("c0010", "c0011", "c0012")), true),
            Triple("cards not read yet", old to match(20.0), null),
            Triple("one card not read yet", old to match(20.0, listOf("c0010")), null),
            Triple("no pre-bans on the final ban screen", old to match(20.0, listOf("c0010", "c0011"), emptyList()), true),
            Triple("another pick", old to match(20.0, listOf("c0012")), false),
            Triple("other pre-bans", old to match(20.0, emptyList(), mine + listOf("c0005", "c0006")), false),
            Triple("same picks, one opponent pre-ban differs", old to match(20.0, listOf("c0010", "c0011"), opponentPrebanDiffers), null),
            Triple("back on the formation screen", match(0.0, ten) to match(20.0, ten, emptyList(), Stage.READY), true),
            Triple("picking again after ten picks", match(0.0, ten) to match(20.0, emptyList(), emptyList()), false),
            Triple("no pick yet, same pre-bans", bare to match(20.0), true),
            Triple("only my usual pre-bans", bare to match(20.0, emptyList(), mine), null),
            Triple("one opponent pre-ban differs", bare to match(20.0, emptyList(), opponentPrebanDiffers), null),
            Triple("nothing read", bare to match(20.0, emptyList(), emptyList()), null),
            Triple("too late", old to match(3 + DraftTracker.RESUME_WITHIN, listOf("c0010", "c0011")), false),
        )
        for ((name, pair, want) in cases) assertEquals(want, DraftTracker.sameMatch(pair.first, pair.second), name)
        val slot = DraftSlot.Pick(Side.OPP, 0)
        val corrected = old.copy(picks = BySide(old.picks.me, listOf("c0020") + old.picks.opp.drop(1)), corrected = setOf(slot))
        assertEquals(true, DraftTracker.sameMatch(corrected, match(20.0, listOf("c0010", "c0011"))))
    }

    @Test fun waitsForOpponentCardOnTurnSwitch() {
        val tracker = DraftTracker()
        tracker.update(0.0, board(Stage.OPP_TURN))
        tracker.update(0.25, board(Stage.OPP_TURN))
        assertEquals(Stage.OPP_TURN, tracker.draft!!.stage)
        assertEquals(emptyList(), tracker.update(10.0, board(Stage.MY_TURN, opp = listOf("c0001"))))
        assertEquals(Stage.OPP_TURN, tracker.draft!!.stage)
        val events = tracker.update(10.25, board(Stage.MY_TURN, opp = listOf("c0001")))
        assertEquals(listOf(TrackerEvent.Picked(Side.OPP, 0, "c0001"), TrackerEvent.StageChanged(Stage.MY_TURN)), events)
        assertEquals("c0001", tracker.draft!!.picks.opp[0])

        val slow = DraftTracker()
        slow.update(0.0, board(Stage.OPP_TURN))
        slow.update(0.25, board(Stage.OPP_TURN))
        for (t in listOf(10.0, 10.5)) {
            slow.update(t, board(Stage.MY_TURN))
            assertEquals(Stage.OPP_TURN, slow.draft!!.stage)
        }
        assertEquals(listOf<TrackerEvent>(TrackerEvent.StageChanged(Stage.MY_TURN)), slow.update(10.8, board(Stage.MY_TURN)))
    }

    private class Clocked {
        val tracker = DraftTracker()
        var now = 0.0

        fun read(seconds: Double, stage: Stage?, turns: Int, extra: Int = 0, period: Double = 0.25): Int? {
            val end = now + seconds
            while (now + period <= end + 1e-6) {
                now += period
                tracker.update(now, stage?.let { boardAfter(it, turns, extra) })
            }
            return tracker.timeLeft(now)
        }
    }

    @Test fun countsFromTheFirstReadOfTheNewLabel() {
        with(Clocked()) {
            assertNull(read(10.0, Stage.OPP_TURN, 0))
            assertNull(read(0.5, Stage.MY_TURN, 0))
            assertEquals(Stage.OPP_TURN, tracker.draft!!.stage)
            assertEquals(51, read(9.5, Stage.MY_TURN, 1))
            assertEquals(46, read(5.0, Stage.MY_TURN, 1, 1))
            assertEquals(51, read(10.0, Stage.OPP_TURN, 2))
            assertEquals(51, read(10.0, Stage.MY_TURN, 3))
            assertNull(read(70.0, Stage.OPP_TURN, 4))
            assertEquals(21, read(10.0, Stage.MY_TURN, 5))
            assertEquals(21, read(10.0, Stage.BAN, 6))
            assertEquals(21, read(10.0, Stage.READY, 6))
            assertEquals(1, read(20.0, Stage.READY, 6))
            assertNull(read(5.0, Stage.READY, 6))
        }
    }

    private fun turnAfterAGap(gap: Double = 0.0, before: Int = 0, turns: Int = 1): Pair<Int?, Clocked> {
        val clocked = Clocked()
        clocked.read(10.0, Stage.OPP_TURN, before)
        if (gap > 0) clocked.read(gap, null, 0)
        return clocked.read(10.0, Stage.MY_TURN, turns) to clocked
    }

    @Test fun noClockWhenItWouldBeAGuess() {
        assertEquals(50, turnAfterAGap(gap = 1.5).first)
        assertNull(turnAfterAGap(gap = 2.5).first)
        assertEquals(51, turnAfterAGap(before = 2, turns = 3).first)
        val (left, clocked) = turnAfterAGap()
        val tracker = clocked.tracker
        val now = clocked.now
        assertEquals(left!! - 3, tracker.timeLeft(now + DraftTracker.CLOCK_GAP))
        assertNull(tracker.timeLeft(now + DraftTracker.CLOCK_GAP + 0.1))
        val draft = tracker.draft!!
        val turn = draft.turn!!
        draft.resumeTurn(DraftTurn(turn.stage, turn.start, 1))
        assertNull(tracker.timeLeft(now))
        draft.resumeTurn(turn)
        tracker.correctFirstPick(Side.ME)
        assertNull(tracker.timeLeft(now))
        tracker.correctFirstPick(null)
        assertEquals(left, tracker.timeLeft(now))
    }

    @Test fun noClockWhileTheFirstPickIsUnknown() {
        val tracker = DraftTracker()
        for (tick in 0 until 3) tracker.update(tick / 4.0, board(Stage.OPP_TURN, listOf("c0001", null, "c0002")))
        for (tick in 3 until 12) tracker.update(tick / 4.0, board(Stage.MY_TURN, listOf("c0001", null, "c0002")))
        assertNull(tracker.draft!!.firstPick)
        assertNotNull(tracker.draft!!.turn!!.start)
        assertNull(tracker.timeLeft(2.75))
        assertFalse(tracker.timeLow(2.75))
    }

    @Test fun oneWrongLabelDoesNotRestartTheTurn() {
        with(Clocked()) {
            read(10.0, Stage.OPP_TURN, 0)
            assertEquals(51, read(10.0, Stage.MY_TURN, 1))
            val turn = tracker.draft!!.turn
            read(0.25, Stage.READY, 1)
            assertNotSame(turn, tracker.draft!!.turn)
            assertEquals(41, read(9.75, Stage.MY_TURN, 1))
            assertSame(turn, tracker.draft!!.turn)
        }
    }

    @Test fun wrongLabelsDoNotRestartTheTurnAtAnyReadingPace() {
        val opp = Stage.OPP_TURN
        val wrongLabels = listOf(listOf(opp), listOf(opp, opp), listOf(Stage.READY), listOf(Stage.BAN, opp), listOf(opp, Stage.MY_TURN, opp))
        var checked = 0
        for (period in listOf(0.25, 1.0)) for (extra in 0..1) for (wrong in wrongLabels) {
            if (period * (wrong.size + 1) > DraftTracker.MISREAD) continue
            val name = "$period $extra $wrong"
            with(Clocked()) {
                read(10.0, opp, 0, period = period)
                read(5.0, Stage.MY_TURN, 1, period = period)
                val left = read(5.0, Stage.MY_TURN, 1, extra, period)
                assertTrue(left in 50..51, name)
                val turn = tracker.draft!!.turn
                val at = now
                for (stage in wrong) read(period, stage, 1, extra, period)
                val later = read(10.0, Stage.MY_TURN, 1, extra, period)
                assertSame(turn, tracker.draft!!.turn, name)
                assertTrue(abs(left!! - later!! - (now - at)) <= 1, name)
            }
            checked++
        }
        assertEquals(18, checked)
    }

    @Test fun aShortLookAtTheOpponentTurnIsNotAWrongLabel() {
        for (period in listOf(0.25, 1.0)) for ((gap, seen, turns) in listOf(Triple(10.0, 1.0, 3), Triple(0.0, 2.0, 3), Triple(0.0, 5.0, 2))) {
            val name = "$period $gap $seen $turns"
            with(Clocked()) {
                read(10.0, Stage.OPP_TURN, 0, period = period)
                read(10.0, Stage.MY_TURN, 2, period = period)
                val turn = tracker.draft!!.turn
                read(gap, null, 0, period = period)
                read(seen, Stage.OPP_TURN, turns, period = period)
                val left = read(10.0, Stage.MY_TURN, turns, period = period)
                assertNotSame(turn, tracker.draft!!.turn, name)
                assertEquals(Stage.MY_TURN, tracker.draft!!.turn!!.stage, name)
                if (turns == 3) assertTrue(left in 50..51, name)
            }
        }
    }

    @Test fun lowTimeOnlyWhileAPickIsMissing() {
        with(Clocked()) {
            fun low(seconds: Double, stage: Stage, turns: Int, extra: Int = 0): Boolean {
                read(seconds, stage, turns, extra)
                return tracker.timeLow(now)
            }
            read(10.0, Stage.OPP_TURN, 0)
            assertFalse(low(49.0, Stage.MY_TURN, 1))
            assertTrue(low(2.0, Stage.MY_TURN, 1))
            assertTrue(low(2.0, Stage.MY_TURN, 1, 1))
            assertFalse(low(1.0, Stage.MY_TURN, 2))
            assertFalse(low(55.0, Stage.OPP_TURN, 2))
            assertTrue(tracker.timeLeft(now)!! < DraftTracker.LOW_TIME)
        }
    }

    @Test fun agreesWithTheGameInTheSavedDrafts() {
        var checked = 0
        for ((n, match) in DraftPcFixtures.json("clock.json").objects().withIndex()) {
            val period = match["period"].number()
            val wait = mapOf(0.28 to 0.84, 1.0 to 1.0).getValue(period)
            val tracker = DraftTracker()
            var now = -5.0
            var turns = 0
            var before: Stage? = null
            for ((k, shown) in match["frames"].list().map { it.list() }.withIndex()) {
                val at = shown[0].number()
                val stage = Stage.of(shown[1] as String)!!
                val previous = before ?: stage
                val nextPickTurn = previous != stage && stage != Stage.READY
                if (nextPickTurn) turns++
                val starts = at - if (previous == Stage.OPP_TURN && stage != Stage.OPP_TURN) wait else 0.0
                while (now + period < starts - 0.01) {
                    now += period
                    tracker.update(now, boardAfter(previous, turns - if (nextPickTurn) 1 else 0))
                }
                if (previous != stage) now = starts - period
                while (now < at - 0.01) {
                    now = minOf(now + period, at)
                    tracker.update(now, boardAfter(stage, turns))
                }
                val left = tracker.timeLeft(at)
                val number = shown[2]?.int()
                if (turns == 0) {
                    assertNull(left)
                } else if (number != null) {
                    assertTrue(abs(assertNotNull(left, "match $n frame $k") - number) <= 1, "match $n frame $k: $number, not $left")
                    checked++
                }
                before = stage
            }
        }
        assertEquals(51, checked)
    }

    @Test fun handCorrectionSurvivesReading() {
        val tracker = DraftTracker()
        for ((t, reading) in readyReads.take(8)) tracker.update(t, reading)
        val draft = tracker.draft!!
        val slot = DraftSlot.Pick(Side.ME, 1)
        val right = draft.picks.me[1]
        tracker.correct(slot, "c1001")
        tracker.correctFirstPick(Side.OPP)
        for ((t, reading) in readyReads.subList(8, 30)) tracker.update(t, reading)
        assertSame(draft, tracker.draft)
        assertEquals("c1001" to Side.OPP, draft.picks.me[1] to draft.firstPick)
        assertEquals(setOf<DraftSlot>(slot), draft.corrected)
        tracker.correct(slot, null)
        for ((t, reading) in readyReads.subList(30, 45)) tracker.update(t, reading)
        assertEquals(right, draft.picks.me[1])
        tracker.correctFirstPick(null)
        assertNull(draft.correctedFirstPick)
    }

    private fun formation(dark: Int): BoardReading {
        val reading = board(Stage.READY, (0 until CARDS).map { "c000$it" }, (0 until CARDS).map { "c001$it" })
        return reading.copy(cards = BySide(reading.cards.me, reading.cards.opp.mapIndexed { i, card -> card.copy(dimmed = i == dark) }))
    }

    @Test fun clearingABannedCardAlsoClearsTheBan() {
        val tracker = DraftTracker()
        var now = 0.0
        fun read(dark: Int): Int? {
            repeat(8) { tracker.update(0.25.let { now += it; now }, formation(dark)) }
            return tracker.draft!!.banned.opp
        }
        assertEquals(1, read(1))
        tracker.correct(DraftSlot.Pick(Side.OPP, 1), "c0020")
        assertEquals(1, tracker.draft!!.banned.opp)
        tracker.correct(DraftSlot.Pick(Side.OPP, 1), null)
        assertEquals(null to null, tracker.draft!!.banned.opp to tracker.draft!!.picks.opp[1])
        assertEquals(1, read(1))
        assertEquals("c0011", tracker.draft!!.picks.opp[1])
        assertEquals(3, read(3))
        assertEquals(3, read(PickOrder.GUARD))
    }

    @Test fun closestGuessesOfAnUnreadCard() {
        val tracker = DraftTracker()
        val seen = listOf(
            Triple(null, 0.0, 0.0), Triple("c0005", 0.6, 0.4), Triple("c0006", 0.7, 0.4), Triple("c0005", 0.6, 0.4), Triple("c0007", 0.8, 0.1),
            Triple("c0008", 0.4, 0.4),
        )
        for ((tick, cell) in seen.withIndex()) {
            val (guess, score, gain) = cell
            val plain = board(Stage.MY_TURN, opp = listOf("c0001"))
            val unread = CardReading(null, CardState.LOCKED, guess, score, 0.0, gain)
            val prebans = List(2 * PREBANS) { PrebanReading(null, guess, score, 0.0, gain) }
            tracker.update(tick / 4.0, plain.copy(cards = BySide(listOf(unread) + plain.cards.me.drop(1), plain.cards.opp), prebans = prebans))
        }
        for (slot in listOf(DraftSlot.Pick(Side.ME, 0), DraftSlot.Preban(Side.OPP, 1))) assertEquals(listOf("c0005", "c0006"), tracker.guesses(slot))
        for (slot in listOf(DraftSlot.Pick(Side.OPP, 0), DraftSlot.Pick(Side.ME, 3))) assertEquals(emptyList(), tracker.guesses(slot))
        assertNull(tracker.draft!!.picks.me[0])
    }

    @Test fun correctedPrebansDoNotStartANewDraft() {
        val tracker = DraftTracker()
        val start = reads.indexOfFirst { it.second?.stage == Stage.MY_TURN }
        for ((t, reading) in reads.subList(start, start + 10)) tracker.update(t, reading)
        val draft = tracker.draft
        for (side in Side.entries) for (place in 0 until PREBANS) tracker.correct(DraftSlot.Preban(side, place), "c000$place")
        for ((t, reading) in reads.subList(start + 10, start + 60)) tracker.update(t, reading)
        assertSame(draft, tracker.draft)
        assertEquals(BySide.of { listOf<String?>("c0000", "c0001") }, tracker.board!!.prebans)
    }

    @Test fun turnsWinOverTheLabelAndAHandChoiceOverBoth() {
        fun played(label: Side?, byHand: Side? = null): Pair<List<TrackedDraft>, List<Side?>> {
            val tracker = DraftTracker()
            val drafts = ArrayList<TrackedDraft>()
            val opening = ArrayList<Side?>()
            for ((t, reading) in reads) for (event in tracker.update(t, reading)) if (event is TrackerEvent.Started) {
                event.draft.labelFirstPick = label
                if (byHand != null) event.draft.correctFirstPick(byHand)
                drafts += event.draft
                opening += event.draft.firstPick
            }
            return drafts to opening
        }
        val result = { drafts: List<TrackedDraft> -> drafts.map { it.board().copy(readAt = 0.0, changedAt = 0.0) } }
        val plain = result(played(null).first)
        for (label in Side.entries) {
            val (drafts, opening) = played(label)
            assertEquals(plain, result(drafts))
            assertEquals(listOf<Side?>(label, label), opening)
            assertTrue(drafts.all { it.correctedFirstPick == null })
        }
        assertEquals(setOf<Side?>(Side.OPP), played(Side.ME, Side.OPP).first.map { it.firstPick }.toSet())
    }

    @Test fun countsThePickTurnsThatEnded() {
        with(Clocked()) {
            read(5.0, Stage.OPP_TURN, 0)
            assertEquals(0 to true, tracker.draft!!.finishedPickTurns to !tracker.draft!!.anyHeroRead)
            read(5.0, Stage.MY_TURN, 1)
            assertEquals(1 to true, tracker.draft!!.finishedPickTurns to tracker.draft!!.anyHeroRead)
            read(0.25, Stage.READY, 1)
            read(5.0, Stage.MY_TURN, 1)
            assertEquals(1, tracker.draft!!.finishedPickTurns)
            read(5.0, Stage.OPP_TURN, 2)
            assertEquals(2, tracker.draft!!.finishedPickTurns)
        }
    }
}
