package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.Clock
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.trace
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToLong

interface DraftGeometry {
    fun draftScreenRead()

    fun measureAgain()
}

interface DraftWatchListener {
    fun show(view: DraftView)

    fun play(sound: DraftSound)

    fun save(settings: MatchContext)
}

data class DraftEnd(val reason: StopReason, val isError: Boolean, val cause: Throwable? = null)

class DraftWatch(
    private val frames: FrameSource,
    private val geometry: DraftGeometry,
    private val reader: DraftReader,
    private val screens: PreDraftReader,
    private val adviser: DraftAdviser,
    heroes: HeroList,
    rules: List<String>,
    settings: MatchContext,
    private val clock: Clock,
    private val sleeper: Sleeper,
    private val log: BotLog,
    private val bellIsOn: () -> Boolean,
    private val listener: DraftWatchListener,
    private val onActivity: () -> Unit = {},
) {
    private data class AdviceQuestion(val board: Board?, val labelDecides: Boolean, val context: MatchContext)

    private class SeenScreen(val screen: PreDraftScreen?, val at: Double)

    private val lock = Any()
    internal val tracker = DraftTracker()
    internal val lobbyWatch = LobbyWatch()
    private val match = MatchFollower(settings, heroes)
    private val panel = DraftPanel(heroes, rules)
    private val names = heroes
    private val place = BoardPlace()
    private var isGeometryLocked = false
    private val unreadLogged = HashSet<DraftSlot>()
    private var prebansLogged = false
    private var screenLogged: PreDraftScreen? = null
    private var nothingSince: Double? = null
    private var bestUnreadLabel = 0.0
    private var lastReading: BoardReading? = null
    private var readLogged: Triple<Stage, Double, Double>? = null
    private var readsSkipped = 0
    private var pictureAt: Double? = null
    private var adviceLogged = ""
    private var seen = SeenScreen(null, Double.NEGATIVE_INFINITY)
    private var question: AdviceQuestion? = null
    private var answer = DraftAdvice(AdviceKind.PREBAN)
    private var shown: DraftView? = null
    private var counted: TrackedDraft? = null
    private var saved = match.settingsToSave
    private var captureProblem: StopReason? = null
    @Volatile private var stopping = false

    fun stop() {
        stopping = true
    }

    fun run(): DraftEnd {
        log("log_draft_watch")
        val end = try {
            refresh()
            while (!stopping) {
                val taken = now()
                val picture = nextPicture()
                if (stopping) break
                pause(if (feed(taken, picture)) ACTIVE_MS else IDLE_MS)
            }
            DraftEnd(StopReason.USER, false)
        } catch (e: BotError) {
            DraftEnd(e.reason, e.reason !in NORMAL_ENDS, e)
        } catch (e: Throwable) {
            val stopped = stopping || e is StopRequested || e is InterruptedException
            if (stopped) DraftEnd(StopReason.USER, false) else DraftEnd(StopReason.UNEXPECTED, true, e)
        }
        synchronized(lock) {
            nothingUntil(now())
            followMatch(null, null)
            save()
        }
        return end
    }

    private fun now(): Double = clock.nowMs() / 1000.0

    private fun nextPicture(): Img? = try {
        frames.grab()?.also { captureProblem = null }
    } catch (e: BotError) {
        if (e.reason in NORMAL_ENDS) throw e
        if (e.reason != captureProblem) trace { "no game picture: ${e.reason.key}" }
        captureProblem = e.reason
        geometry.measureAgain()
        place.forget()
        isGeometryLocked = false
        null
    }

    private fun pause(ms: Long) {
        var left = ms
        while (left > 0 && !stopping) {
            val slice = minOf(left, ACTIVE_MS)
            sleeper.sleep(slice)
            left -= slice
        }
    }

    internal fun feed(t: Double, picture: Img?): Boolean {
        val (known, drafting) = synchronized(lock) { tracker.known to (tracker.draft != null) }
        val label = picture?.let(::labelOn)
        var screen = if (picture != null && label != null) screenOn(picture, label.stage) else ScreenReading.NOTHING
        if (drafting && screen.screen == PreDraftScreen.EMPTY_BOARD) screen = screen.copy(screen = null)
        val reading = if (picture != null && label != null && screen.screen == null) place.cards(picture) { reader.read(it, label, known) } else null
        val reused = reader.endLook()
        val isInPlace = if (label?.stage != null) label.isInPlace else screen.screen != null
        if (isInPlace) {
            geometry.draftScreenRead()
            isGeometryLocked = true
        }
        if (reading != null) traceReading(t, picture, reading, label, reused)
        return synchronized(lock) {
            pictureAt = t
            if (picture != null) noteScreen(t, screen.screen, label)
            if (reading != null) lastReading = reading
            if (picture != null) seen = SeenScreen(screen.screen, t)
            lobbyWatch.feed(t, screen)
            for (event in tracker.update(t, reading)) {
                handle(event)
                if (event is TrackerEvent.StageChanged || event is TrackerEvent.Ended) traceBoard()
            }
            tracker.draft?.let {
                lobbyWatch.follow(it)
                if (it.stage != null && Side.entries.none { side -> null in it.prebans[side] }) logPrebans(it)
                if (reading != null) traceUnread(it, reading)
            }
            follow()
            pictureAt = null
            tracker.draft != null || (lobbyWatch.lobby != null && picture != null)
        }
    }

    private fun labelOn(picture: Img): LabelReading {
        val before = place.labelCut
        val label = place.label(picture, isGeometryLocked, reader::label)
        if (place.labelCut != before) trace { "board cut ${place.labelCut.left} and ${place.labelCut.right} of ${picture.width}" }
        return label
    }

    private fun screenOn(picture: Img, stage: Stage?): ScreenReading {
        val seen = screens.read(place.cardCut.of(picture), stage)
        if (seen.screen != null || !place.isCut || (stage != null && stage != Stage.READY)) return seen
        return screens.read(picture, stage).takeIf { it.screen == PreDraftScreen.VS || it.screen == PreDraftScreen.PREBAN } ?: seen
    }

    private fun handle(event: TrackerEvent) {
        when (event) {
            is TrackerEvent.Started -> {
                lobbyWatch.started(event.draft)
                unreadLogged.clear()
                prebansLogged = false
                log("log_draft_start")
            }
            is TrackerEvent.Ended -> log("log_draft_end")
            is TrackerEvent.StageChanged -> trace { "stage ${event.stage.key}" }
            is TrackerEvent.Picked -> {
                tracker.draft?.let(::logPrebans)
                trace { "pick ${event.side.key} card ${event.card + 1}: ${event.hero}" }
                logHeroes(event.side, "log_draft_pick_me", "log_draft_pick_opp", listOf(event.hero))
            }
            is TrackerEvent.Banned -> {
                trace { "banned ${event.side.key}: ${event.hero ?: "?"}" }
                logHeroes(event.side, "log_draft_banned_me", "log_draft_banned_opp", listOfNotNull(event.hero))
            }
        }
    }

    private fun logPrebans(draft: TrackedDraft) {
        if (prebansLogged) return
        prebansLogged = true
        for (side in Side.entries) logHeroes(side, "log_draft_prebans_me", "log_draft_prebans_opp", draft.prebans[side].filterNotNull())
    }

    private fun logHeroes(side: Side, mine: String, theirs: String, heroes: List<String>) {
        if (heroes.isNotEmpty()) log(if (side == Side.ME) mine else theirs, listOf(heroes.joinToString(", ") { names.name(it) }))
    }

    private fun followMatch(draft: TrackedDraft?, lobby: Lobby?) {
        val used = match.follow(draft, lobby)
        if (used.isNotEmpty()) log("draft_auto_ticked", listOf(used.joinToString(", ") { names.name(it) }))
    }

    private fun follow() {
        followMatch(tracker.draft, lobbyWatch.lobby)
        val sounds = match.sounds(now())
        if (bellIsOn()) sounds.forEach(listener::play)
        refresh()
    }

    private fun refresh() = synchronized(lock) {
        save()
        val facts = facts()
        val view = panel.show(facts)
        if (view != shown) {
            shown = view
            listener.show(view)
        }
        countUse(facts)
    }

    private fun countUse(facts: PanelFacts) {
        val draft = facts.followed ?: return
        if (draft === counted || facts.advice.kind == AdviceKind.WAIT || facts.advice.rows.isEmpty()) return
        if (draft.stage == null && !draft.anyHeroRead) return
        counted = draft
        runCatching { onActivity() }
    }

    private fun save() {
        val settings = match.settingsToSave
        if (settings == saved) return
        saved = settings
        listener.save(settings)
    }

    private fun facts(): PanelFacts {
        val screen = seen.screen.takeIf { now() - seen.at <= DraftTracker.END_AFTER }
        val lobby = lobbyWatch.lobby
        val draft = tracker.draft.takeIf { lobby == null || screen == null }
        val board = draft?.board() ?: lobby?.let { Board(firstPick = it.firstPick, upcoming = true) }
        val advice = adviceFor(board)
        val nothingReadable = draft != null && !draft.anyHeroRead && draft.finishedPickTurns >= TURNS_BEFORE_UNREADABLE &&
            Side.entries.all { side -> board!!.picks[side].all { it == null } && board.prebans[side].all { it == null } }
        return PanelFacts(state(screen, draft, lobby, advice), board, advice, match.settings, draft, nothingReadable)
    }

    private fun adviceFor(board: Board?): DraftAdvice {
        val asked = AdviceQuestion(
            board?.copy(readAt = 0.0, changedAt = 0.0), board != null && DraftAdvisor.labelDecidesTheTurn(board), match.contextForAdvice,
        )
        if (asked != question) {
            answer = adviser.view(board, asked.context)
            question = asked
            traceAdvice()
        }
        return answer
    }

    private fun state(screen: PreDraftScreen?, draft: TrackedDraft?, lobby: Lobby?, advice: DraftAdvice): PanelState = when {
        screen == PreDraftScreen.VS -> PanelState.VS
        screen == PreDraftScreen.PREBAN -> PanelState.PREBAN_WINDOW
        draft != null -> if (advice.kind == AdviceKind.PREPARE) PanelState.READY else stateOf(draft.stage)
        lobby == null -> PanelState.WATCHING
        lobby.screen == PreDraftScreen.EMPTY_BOARD && now() - lobby.last <= DraftTracker.END_AFTER -> PanelState.EMPTY_BOARD
        else -> PanelState.VS
    }

    private fun stateOf(stage: Stage?): PanelState = when (stage) {
        Stage.MY_TURN -> PanelState.MY_TURN
        Stage.OPP_TURN -> PanelState.OPP_TURN
        Stage.BAN -> PanelState.FINAL_BAN
        Stage.READY -> PanelState.READY
        null -> PanelState.WATCHING
    }

    private fun act(action: () -> Unit) = synchronized(lock) {
        action()
        refresh()
    }

    fun openCard() = act { panel.open(facts()) }

    fun closeCard() = act { panel.close() }

    fun openBoard() = act { panel.openBoard(facts()) }

    fun openSlot(slot: DraftSlot) = act { panel.openSlot(slot) }

    fun back() = act { panel.back() }

    fun press(element: HeroElement) = act { panel.press(element) }

    fun press(role: HeroRole) = act { panel.press(role) }

    fun chooseHero(hero: String?) = act {
        val slot = panel.chosenSlot
        if (slot != null) {
            val draft = tracker.draft
            val (place, before) = when (slot) {
                is DraftSlot.Pick -> "card ${slot.card + 1}" to draft?.picks?.get(slot.side)?.get(slot.card)
                is DraftSlot.Preban -> "preban ${slot.place + 1}" to draft?.prebans?.get(slot.side)?.get(slot.place)
            }
            tracker.correct(slot, hero)
            trace { "corrected ${slot.side.key} $place: ${hero ?: "cleared"}, was ${before ?: "not read"}" }
            panel.back()
        }
    }

    fun chooseFirstPick(side: Side?) = act {
        val before = tracker.draft?.firstPick
        tracker.correctFirstPick(side)
        trace { "corrected first pick: ${side?.key ?: "cleared"}, was ${before?.key ?: "not read"}" }
    }

    fun chooseMyGrade(grade: String?) = act {
        match.chooseMyGrade(grade)
        trace { "chosen rank: $grade" }
    }

    fun chooseOpponentGrade(grade: String?) = act {
        match.chooseOpponentGrade(grade)
        trace { "chosen opponent rank: $grade" }
    }

    fun chooseRule(rule: String?) = act {
        match.chooseRule(rule)
        trace { "chosen rule: $rule" }
    }

    fun chooseHeroes(owned: Set<String>) = act { match.chooseHeroes(owned) }

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        log.log(LogEvent(key, args, level, clock.wallMs()))

    private fun trace(text: () -> String) = log.trace(clock, text)

    private fun noteScreen(t: Double, screen: PreDraftScreen?, label: LabelReading?) {
        if (screen == null && label?.stage == null) {
            if (nothingSince == null) nothingSince = t
            bestUnreadLabel = maxOf(bestUnreadLabel, label?.score ?: 0.0)
        } else {
            nothingUntil(t)
        }
        if (screen == screenLogged) return
        screenLogged = screen
        trace { "screen ${screen?.key ?: "none"}, label ${label?.stage?.key ?: "none"} score=${number(label?.score ?: 0.0)}" }
    }

    /** A label just under its limit looks like a phone that is not in a draft: the best score tells them apart. */
    private fun nothingUntil(t: Double) {
        val since = nothingSince ?: return
        if (t - since >= NOTHING_SAID) {
            trace { "no draft screen for ${number(t - since)} s, best label score=${number(bestUnreadLabel)} (limit ${DraftVision.LABEL_MIN})" }
        }
        nothingSince = null
        bestUnreadLabel = 0.0
    }

    private fun traceBoard() {
        val reading = lastReading ?: return
        trace {
            fun part(hero: String?, state: String, score: Double, gap: Double, gain: Double) =
                "$state ${hero ?: "none"} ${number(score)}/${number(gap)}/${number(gain)}"
            "board (state, closest, score/gap/gain) " + Side.entries.joinToString("; ") { side ->
                "${side.key}: " + reading.cards[side].joinToString(", ") { part(it.guess ?: it.hero, it.state.key, it.score, it.gap, it.gain) }
            } + "; prebans: " + reading.prebans.orEmpty().joinToString(", ") {
                part(it.guess ?: it.hero, if (it.hero == null) "unread" else "read", it.score, it.gap, it.gain)
            }
        }
    }

    private fun traceAdvice() {
        val text = "advice ${answer.kind.key}: " + answer.rows.take(ADVICE_ROWS).joinToString(", ") { it.hero }
            .ifEmpty { (answer.lead ?: answer.notes.firstOrNull())?.key ?: "nothing" }
        if (text == adviceLogged) return
        adviceLogged = text
        val at = pictureAt
        trace { text + (at?.let { ", ${((now() - it) * 1000).roundToLong()} ms after the picture" } ?: "") }
    }

    private fun number(value: Double): String = String.format(Locale.ROOT, "%.3f", value)

    private fun traceReading(taken: Double, picture: Img?, reading: BoardReading, label: LabelReading?, reused: Int) {
        val seconds = now() - taken
        val off = label?.offCentre ?: 0.0
        val last = readLogged
        val isUsual = last != null && last.first == reading.stage && abs(last.second - off) < OFF_CHANGE && seconds <= last.third * SLOW_READ
        if (isUsual && readsSkipped < READS_SKIPPED) {
            readsSkipped++
            return
        }
        val skipped = if (readsSkipped == 0) "" else "$readsSkipped more like the last line, "
        readLogged = Triple(reading.stage, off, seconds)
        readsSkipped = 0
        trace {
            "read ${reading.stage.key} ${number(reading.stageScore)} off $off in ${number(seconds)} s, $skipped" +
                "$reused windows as before, ${picture?.let { "${it.width}x${it.height}" }}"
        }
    }

    private fun traceUnread(draft: TrackedDraft, reading: BoardReading) {
        for (turn in DraftAdvisor.unread(draft.board())) {
            if (!unreadLogged.add(DraftSlot.Pick(turn.side, turn.card))) continue
            val card = reading.cards[turn.side][turn.card]
            trace {
                "unread ${turn.side.key} card ${turn.card + 1}: ${card.state.key}, closest ${card.guess ?: "none"}, score ${number(card.score)}, " +
                    "gap ${number(card.gap)}, gain ${number(card.gain)}"
            }
        }
    }

    companion object {
        const val IDLE_MS = 1000L
        const val ACTIVE_MS = 250L
        private const val TURNS_BEFORE_UNREADABLE = 2
        private const val NOTHING_SAID = 2.0
        private const val ADVICE_ROWS = 3
        private const val READS_SKIPPED = 9
        private const val SLOW_READ = 1.5
        private const val OFF_CHANGE = 2.0
        private val NORMAL_ENDS = setOf(StopReason.SCREEN_OFF, StopReason.CAPTURE_STOPPED)
    }
}
