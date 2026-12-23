package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.math.ceil
import kotlin.math.min

enum class PickRole {
    FIRST, SECOND;

    val other: PickRole get() = if (this == FIRST) SECOND else FIRST
}

data class PickStep(val role: PickRole, val card: Int)

object PickOrder {
    const val GUARD = 2
    val TURNS: List<Pair<PickRole, Int>> = listOf(
        PickRole.FIRST to 1, PickRole.SECOND to 2, PickRole.FIRST to 2, PickRole.SECOND to 2, PickRole.FIRST to 2, PickRole.SECOND to 1,
    )
    val STEPS: List<PickStep> = buildList {
        val done = IntArray(PickRole.entries.size)
        for ((role, size) in TURNS) repeat(size) { add(PickStep(role, done[role.ordinal]++)) }
    }

    fun numberOf(role: PickRole, card: Int): Int = STEPS.indexOf(PickStep(role, card)) + 1

    fun roleOf(side: Side, firstPick: Side): PickRole = if (side == firstPick) PickRole.FIRST else PickRole.SECOND

    fun sideOf(role: PickRole, firstPick: Side): Side = if (role == PickRole.FIRST) firstPick else firstPick.other
}

val Stage.picker: Side? get() = when (this) {
    Stage.MY_TURN -> Side.ME
    Stage.OPP_TURN -> Side.OPP
    else -> null
}

fun List<String?>.reachedCards(): Int = indexOfLast { it != null } + 1

class DraftTurn(val stage: Stage, val start: Double?, val cards: Int) {
    var lastSeen = 0.0
        internal set
    var waitingCards: Int? = null
        internal set
    var called = false
    var warned = false
}

data class TurnClock(val start: Double, val limit: Int, val lastRead: Double, val pickMissing: Boolean) {
    fun left(now: Double): Int? {
        if (now - lastRead > DraftTracker.CLOCK_GAP) return null
        val left = ceil(limit - (now - start)).toInt()
        return if (left >= 0) min(left, limit) else null
    }

    fun low(now: Double): Boolean {
        val left = left(now) ?: return false
        return pickMissing && left <= DraftTracker.LOW_TIME
    }
}

data class MatchFacts(
    val start: Double,
    val last: Double,
    val stage: Stage?,
    val picks: BySide<List<String?>>,
    val readPrebans: List<String?>,
    val corrected: Set<DraftSlot>,
)

sealed class TrackerEvent {
    data class Started(val draft: TrackedDraft) : TrackerEvent()
    data class StageChanged(val stage: Stage) : TrackerEvent()
    data class Picked(val side: Side, val card: Int, val hero: String) : TrackerEvent()
    data class Banned(val side: Side, val hero: String?) : TrackerEvent()
    data class Ended(val draft: TrackedDraft) : TrackerEvent()
}

internal class Tally<K> {
    private val amounts = LinkedHashMap<K, Double>()

    val isEmpty: Boolean get() = amounts.isEmpty()

    fun add(key: K, amount: Double = 1.0) {
        amounts[key] = (amounts[key] ?: 0.0) + amount
    }

    fun top(count: Int): List<Pair<K, Double>> = amounts.entries.sortedByDescending { it.value }.take(count).map { it.key to it.value }
}

internal class Repeats<T> {
    private var last: T? = null
    private var times = 0

    fun count(value: T?): Int {
        times = if (times > 0 && last == value) times + 1 else 1
        last = value
        return times
    }

    fun forget() {
        last = null
        times = 0
    }
}

class TrackedDraft internal constructor(val start: Double) {
    internal val cards = BySide.of { arrayOfNulls<String>(CARDS) }
    internal val heldCards = BySide.of { arrayOfNulls<String>(CARDS) }
    internal val bannedCards = arrayOfNulls<Int>(Side.entries.size)
    internal val cardRuns = BySide.of { List(CARDS) { Repeats<String>() } }
    internal val banRuns = BySide.of { Repeats<Int>() }
    internal val firstRun = Repeats<TurnEvidence>()
    internal val firstVotes = Tally<Side>()
    internal val firstEvidence = HashSet<TurnEvidence>()
    internal var firstConfirmed: Side? = null
    internal var emptyBoardTurn: Side? = null
    internal var newLabel: NewLabel? = null
    private val prebanVotes = List(2 * PREBANS) { Tally<String>() }
    private val guessVotes = HashMap<DraftSlot, Tally<String>>()
    private val corrections = HashMap<DraftSlot, String>()
    private val lastTurns = HashMap<Stage, DraftTurn>()
    private var pickTurns = 0

    var last = start
        internal set
    var changed = start
        internal set
    var stage: Stage? = null
        internal set
    var stageSince = start
        internal set
    var turn: DraftTurn? = null
        internal set
    var anyHeroRead = false
        internal set
    var correctedFirstPick: Side? = null
        internal set
    var labelFirstPick: Side? = null
    var opponentRank: OpponentRank? = null

    internal data class TurnEvidence(val picker: Side, val mine: Int, val theirs: Int)

    internal class NewLabel(val stage: Stage, val firstRead: Double, val turnStart: Double?)

    val firstPick: Side? get() = correctedFirstPick ?: readFirstPick

    private val readFirstPick: Side? get() {
        firstConfirmed?.let { return it }
        val top = firstVotes.top(2)
        return if (top.isEmpty() || (top.size > 1 && top[0].second == top[1].second)) labelFirstPick else top[0].first
    }

    val picks: BySide<List<String?>> get() = BySide.of { cards[it].toList() }
    val held: BySide<List<String?>> get() = BySide.of { heldCards[it].toList() }
    val banned: BySide<Int?> get() = BySide.of { bannedCards[it.ordinal] }
    val readPrebans: List<String?> get() = prebanVotes.map { it.top(1).firstOrNull()?.first }
    val prebans: BySide<List<String?>> get() {
        val read = readPrebans
        return BySide.of { side -> List(PREBANS) { corrections[DraftSlot.Preban(side, it)] ?: read[side.ordinal * PREBANS + it] } }
    }
    val corrected: Set<DraftSlot> get() = corrections.keys.toSet()
    val finishedPickTurns: Int get() = pickTurns - if (turn?.stage?.picker != null) 1 else 0
    val guessedSlots: Set<DraftSlot> get() = guessVotes.keys.toSet()

    fun count(side: Side): Int = cards[side].count { it != null }

    fun reached(side: Side): Int = cards[side].asList().reachedCards()

    fun guesses(slot: DraftSlot): List<String> = guessVotes[slot]?.top(MOST_GUESSES)?.map { it.first } ?: emptyList()

    fun complete(): Boolean = Side.entries.all { count(it) == CARDS && bannedCards[it.ordinal] != null } && firstPick != null

    fun facts(): MatchFacts = MatchFacts(start, last, stage, picks, readPrebans, corrected)

    fun board(): Board = Board(firstPick, picks, prebans, banned, stage, last, changed)

    fun correct(slot: DraftSlot, hero: String?) {
        if (hero == null) corrections.remove(slot) else corrections[slot] = hero
        if (slot !is DraftSlot.Pick) return
        cards[slot.side][slot.card] = hero
        cardRuns[slot.side][slot.card].forget()
        if (hero == null && bannedCards[slot.side.ordinal] == slot.card) {
            bannedCards[slot.side.ordinal] = null
            banRuns[slot.side].forget()
        }
    }

    fun correctFirstPick(side: Side?) {
        correctedFirstPick = side
    }

    fun waitingCards(stage: Stage): Int? = stage.picker?.let { reached(it.other) }

    internal fun isCorrected(slot: DraftSlot): Boolean = slot in corrections

    internal fun votePreban(at: Int, reading: PrebanReading) {
        if (reading.hero != null) {
            prebanVotes[at].add(reading.hero)
        } else if (prebanVotes[at].isEmpty) {
            guess(DraftSlot.Preban(Side.entries[at / PREBANS], at % PREBANS), reading.guess, reading.score, reading.gain)
        }
    }

    internal fun guess(slot: DraftSlot, hero: String?, score: Double, gain: Double) {
        if (hero != null && score >= GUESS_SCORE && gain >= GUESS_GAIN) guessVotes.getOrPut(slot) { Tally() }.add(hero, score)
    }

    internal fun startTurn(stage: Stage, start: Double?, firstRead: Double) {
        turn?.let { lastTurns[it.stage] = it }
        val before = lastTurns[stage]
        if (before != null && firstRead - before.lastSeen <= DraftTracker.MISREAD && before.waitingCards == waitingCards(stage)) {
            turn = before
            return
        }
        turn = DraftTurn(stage, start, reached(if (stage == Stage.OPP_TURN) Side.OPP else Side.ME))
        if (stage.picker != null) pickTurns++
    }

    internal fun resumeTurn(before: DraftTurn) {
        turn = before
    }

    fun turnCards(): Pair<Side, IntRange>? {
        val now = turn ?: return null
        val side = now.stage.picker ?: return null
        val role = PickOrder.roleOf(side, firstPick ?: return null)
        val done = IntArray(PickRole.entries.size)
        for ((owner, size) in PickOrder.TURNS) {
            val mine = done[role.ordinal]
            if (owner == role && mine == now.cards) {
                return if (reached(side.other) <= done[role.other.ordinal]) side to (mine until mine + size) else null
            }
            done[owner.ordinal] += size
        }
        return null
    }

    fun clock(): TurnClock? {
        val current = turn ?: return null
        val began = current.start ?: return null
        if (current.stage.picker == null) return TurnClock(began, DraftTracker.TURN_TIME, last, false)
        val (side, due) = turnCards() ?: return null
        val missing = current.stage == Stage.MY_TURN && due.any { cards[side][it] == null }
        return TurnClock(began, DraftTracker.TURN_TIME * due.count(), last, missing)
    }

    private companion object {
        const val MOST_GUESSES = 3
        const val GUESS_SCORE = 0.5
        const val GUESS_GAIN = 0.3
    }
}

class DraftTracker {
    var draft: TrackedDraft? = null
        private set
    private var draftReads = 0
    private var otherPrebanReads = 0

    val board: Board? get() = draft?.board()
    val known: BySide<List<String?>>? get() = draft?.picks

    fun guesses(slot: DraftSlot): List<String> = draft?.guesses(slot) ?: emptyList()

    fun correct(slot: DraftSlot, hero: String?) {
        draft?.correct(slot, hero)
    }

    fun correctFirstPick(side: Side?) {
        draft?.correctFirstPick(side)
    }

    fun timeLeft(now: Double): Int? = draft?.clock()?.left(now)

    fun timeLow(now: Double): Boolean = draft?.clock()?.low(now) ?: false

    fun update(t: Double, reading: BoardReading?): List<TrackerEvent> {
        val events = ArrayList<TrackerEvent>()
        draft?.takeIf { t - it.last > END_AFTER }?.let { end(it, events) }
        val drafting = reading != null && (reading.stage.picker != null || Side.entries.any { side -> reading.cards[side].any { it.hero != null } })
        draftReads = if (drafting) draftReads + 1 else 0
        if (reading == null || (draft == null && draftReads < CONFIRM)) {
            draft?.firstRun?.forget()
            return events
        }
        draft?.takeIf { restarted(it, reading) }?.let { end(it, events) }
        val now = draft ?: TrackedDraft(t).also {
            draft = it
            otherPrebanReads = 0
            events += TrackerEvent.Started(it)
        }
        follow(now, t, reading, events)
        return events
    }

    private fun end(draft: TrackedDraft, events: MutableList<TrackerEvent>) {
        events += TrackerEvent.Ended(draft)
        this.draft = null
    }

    private fun follow(d: TrackedDraft, t: Double, reading: BoardReading, events: MutableList<TrackerEvent>) {
        val readBefore = d.last
        val stage = reading.stage
        d.last = t
        for (side in Side.entries) for ((i, card) in reading.cards[side].withIndex()) readCard(d, DraftSlot.Pick(side, i), card, events)
        if (reading.prebans?.any { it.hero != null } == true) d.anyHeroRead = true
        if (stage == d.stage) {
            d.newLabel = null
        } else if (d.newLabel?.stage != stage) {
            d.newLabel = TrackedDraft.NewLabel(stage, t, if (d.stage != null && t - readBefore <= START_GAP) (readBefore + t) / 2 else null)
        }
        val label = d.newLabel
        val waiting = label != null && opponentCardIsLate(d, stage) && t - label.firstRead < TURN_SETTLE
        if (!waiting && label != null) {
            d.startTurn(stage, label.turnStart, label.firstRead)
            d.newLabel = null
            d.stage = stage
            d.stageSince = t
            events += TrackerEvent.StageChanged(stage)
        }
        if (stage == d.stage) d.turn?.let {
            it.lastSeen = t
            it.waitingCards = d.waitingCards(stage)
        }
        val picker = if (waiting) null else stage.picker
        if (picker == null) {
            d.firstRun.forget()
            if (stage == Stage.READY) for (side in Side.entries) readBan(d, side, reading.cards[side], events)
            return
        }
        readFirstPick(d, picker, reading)
        reading.prebans?.forEachIndexed { at, preban -> d.votePreban(at, preban) }
    }

    private fun restarted(d: TrackedDraft, reading: BoardReading): Boolean {
        val before = d.readPrebans
        val differ = reading.prebans.orEmpty().withIndex().count { (at, now) -> now.hero != null && before[at] != null && now.hero != before[at] }
        otherPrebanReads = if (differ >= PREBANS_OF_ANOTHER_MATCH) otherPrebanReads + 1 else 0
        return otherPrebanReads >= REPLACE
    }

    private fun opponentCardIsLate(d: TrackedDraft, stage: Stage): Boolean = d.stage == Stage.OPP_TURN && when (stage) {
        Stage.MY_TURN -> d.count(Side.OPP) <= d.count(Side.ME)
        Stage.BAN -> d.count(Side.OPP) < CARDS
        else -> false
    }

    private fun readFirstPick(d: TrackedDraft, picker: Side, reading: BoardReading) {
        if (d.firstConfirmed != null) return
        val counts = BySide.of { d.count(it) }
        val sure = Side.entries.all { side ->
            d.reached(side) == counts[side] &&
                reading.cards[side].withIndex().all { (i, card) -> (card.state == CardState.LOCKED) == (d.cards[side][i] != null) }
        }
        if (!sure) {
            d.firstRun.forget()
            return
        }
        val opening = d.emptyBoardTurn
        if (opening != null && counts[opening] == 1 && counts[opening.other] == 0) {
            d.firstConfirmed = opening
            return
        }
        val evidence = TrackedDraft.TurnEvidence(picker, counts.me, counts.opp)
        if (d.firstRun.count(evidence) < CONFIRM || evidence in d.firstEvidence) return
        if (counts.me == 0 && counts.opp == 0) {
            if (opening != null) return
            d.emptyBoardTurn = picker
        }
        d.firstEvidence += evidence
        firstPicker(picker, counts.me, counts.opp)?.let { d.firstVotes.add(it) }
    }

    private fun readBan(d: TrackedDraft, side: Side, cards: List<CardReading>, events: MutableList<TrackerEvent>) {
        val dark = cards.indices.filter { it != PickOrder.GUARD && (cards[it].dimmed || cards[it].state == CardState.DARK) }.singleOrNull()
        val reads = d.banRuns[side].count(dark)
        if (reads < CONFIRM || dark == null || d.bannedCards[side.ordinal] == dark) return
        d.bannedCards[side.ordinal] = dark
        val hero = d.cards[side][dark] ?: cards[dark].hero
        d.cards[side][dark] = hero
        events += TrackerEvent.Banned(side, hero)
    }

    private fun readCard(d: TrackedDraft, slot: DraftSlot.Pick, card: CardReading, events: MutableList<TrackerEvent>) {
        val cards = d.cards[slot.side]
        if (card.hero != null) d.anyHeroRead = true
        d.heldCards[slot.side][slot.card] = card.hero.takeIf { card.state == CardState.HELD }
        val hero = card.hero.takeIf { card.state == CardState.LOCKED }
        val reads = d.cardRuns[slot.side][slot.card].count(hero)
        val now = cards[slot.card]
        if (card.hero == null && now == null) d.guess(slot, card.guess, card.score, card.gain)
        if (hero == null || hero == now || reads < (if (now == null) CONFIRM else REPLACE) || d.isCorrected(slot)) return
        cards[slot.card] = hero
        d.changed = d.last
        events += TrackerEvent.Picked(slot.side, slot.card, hero)
    }

    companion object {
        const val CONFIRM = 2
        const val REPLACE = 4
        const val TURN_SETTLE = 0.75
        const val END_AFTER = 12.0
        const val RESUME_WITHIN = 360.0
        const val MISREAD = 3.5
        const val START_GAP = 2.0
        const val CLOCK_GAP = 3.0
        const val TURN_TIME = 30
        const val LOW_TIME = 10
        private const val PREBANS_OF_ANOTHER_MATCH = 2

        fun firstPicker(turn: Side, mine: Int, theirs: Int): Side? = Side.entries.filter { first ->
            val count = { role: PickRole -> if (PickOrder.sideOf(role, first) == Side.ME) mine else theirs }
            val done = IntArray(PickRole.entries.size)
            PickOrder.TURNS.any { (role, size) ->
                val before = done[role.ordinal]
                val fits = PickOrder.sideOf(role, first) == turn && count(role.other) == done[role.other.ordinal] && count(role) in before..before + size
                done[role.ordinal] += size
                fits
            }
        }.singleOrNull()

        fun sameTurn(old: TrackedDraft, new: TrackedDraft): Boolean {
            val stage = old.turn?.stage ?: return false
            return new.turn?.stage == stage && old.waitingCards(stage) == new.waitingCards(stage)
        }

        fun sameMatch(old: MatchFacts, new: MatchFacts): Boolean? {
            val full = Side.entries.all { side -> old.picks[side].all { it != null } }
            if (new.start - old.last > RESUME_WITHIN || (full && new.stage?.picker != null)) return false
            val prebans = old.readPrebans.zip(new.readPrebans) { a, b -> if (a != null && b != null) a == b else null }
            if (prebans.count { it == false } >= PREBANS_OF_ANOTHER_MATCH) return false
            val picks = Side.entries.flatMap { side -> (0 until CARDS).map { DraftSlot.Pick(side, it) } }
                .filter { old.picks[it.side][it.card] != null && it !in old.corrected && it !in new.corrected }
                .map { old.picks[it.side][it.card] to new.picks[it.side][it.card] }
            if (picks.any { (before, now) -> now != null && now != before }) return false
            val read = if (picks.isEmpty()) prebans.drop(PREBANS).any { it == true } else picks.all { it.second != null }
            return if (read && prebans.none { it == false }) true else null
        }
    }
}
