package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.battle.LookTimes
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.RunTrace
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import java.util.Locale
import kotlin.math.abs
import kotlin.math.min
import kotlin.math.roundToLong
import kotlin.random.Random

class LabyrinthBot(
    io: BotIO,
    private val settings: LabyrinthSettings = LabyrinthSettings(),
    private val onStats: (LabyrinthStats) -> Unit = {},
    private val vision: LabyrinthVision = RealLabyrinthVision(LabyrinthAssets.shared),
    private val random: Random = Random.Default,
    private val onActivity: () -> Unit = {},
    private val onError: (Throwable) -> Unit = {},
) : RunWaits(io, WaitTexts("wait_battle_game", "log_battle_game_back", "log_forge_stop_requested")) {
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set
    private var proving = false
    private val lookTimes = LookTimes()


    private val route = RouteTracker()
    private var battles = 0
    private var morale: Int? = null

    private var entered = false
    private var activityAtMs = Long.MIN_VALUE
    private var entryCheck = true
    private var leftLabyrinth = false
    private var pendingMove = false
    private var movedAt: Long? = null
    private var wayTaps = 0
    private var wayTappedAt = 0L
    private var wayBefore: Int? = null
    private var wayResumed = false
    private var wayUnsure = false
    private var teamSelected = false

    private var camped = false
    private var tentTries = 0
    private var tentAt = -1
    private var campHeroX: Int? = null
    private val campSkipped = ArrayList<Int>()
    private val campEmpty = Stretch()

    private var exiting = false
    private var leavePressed = false
    private var retryTapped = false
    private var retryTaps = 0
    private var retryTappedAt = 0L
    private var confirmTaps = 0
    private var confirmTappedAt = 0L
    private var retried = false
    private val questionGone = Stretch()
    private val defeatUntapped = Stretch()
    private var portalTaps = 0
    private var portalTappedAt = 0L
    private var portalStood = false
    private var pinTapped = false
    private var mapLooks = 0

    private var talkTaps = 0
    private var talkWarned = false
    private var heldBackTarget: String? = null
    private val heldBack = Stretch()

    private val walking = Stretch()
    private val unsettled = Stretch()
    private var autoCheckedAt: Long? = null

    private var inBattle = false
    private var battleStarted = 0L
    private var battleAutoAt: Long? = null
    private var battleAutoStreak = 0
    private var battleAutoTaps = 0

    private var knownAt = 0L
    private var stand = Stand(null)
    private var stillPicture: ShortArray? = null
    private var stillSince = 0L
    private var watching = false
    private var messageSince: Long? = null
    private var loss: Loss? = null
    private var disconnected = false
    private var assignSince: Long? = null
    private var tutorialAt: Long? = null
    private val tutorialShown = Stretch(isAnswer = true)
    private var tutorialTaps = 0

    private var stopCause = ""
    private var isMoraleUnread = false
    private var autoSeen: String? = null
    private var battleAutoLogged: Boolean? = null
    private val placesTraced = HashSet<LabyrinthScreen>()

    private class ConnectionLost : Exception()

    private class Finished(val reason: StopReason, val args: List<String> = emptyList()) : Exception(reason.key)

    private enum class Move { DONE, NONE, INTERRUPTED }

    private class Junction(val img: Img, val options: Map<LabyrinthDir, Pair<Int, Int>>, val stable: Boolean)

    /** [isAnswer]: the wait for the answer to a tap, which starts again after the spinner. */
    private inner class Stretch(private val isAnswer: Boolean = false) {
        private var since: Long? = null
        private var missingSince: Long? = null
        private var awayAtStart = 0L

        val running: Boolean get() = since != null

        fun reset() {
            since = null
            missingSince = null
        }

        fun look(seen: Boolean): Long {
            val missing = missingSince
            if (missing != null && gameTime() - missing >= GONE_HOLD) since = null
            if (!seen) {
                if (missing == null) missingSince = gameTime()
                return 0L
            }
            missingSince = null
            return ms()
        }

        fun ms(): Long {
            val t = gameTime()
            val from = since
            if (from == null || awayAtStart != awayMs) {
                since = t
                awayAtStart = awayMs
                return 0L
            }
            return if (isAnswer) unanswered(from, t) else t - from
        }
    }

    private inner class Stand(val screen: LabyrinthScreen?) {
        val since = gameTime()
        var taps = 0
            private set
        var at = since
            private set
        var place: Pair<Int, Int>? = null
            private set
        private var missingSince: Long? = null

        fun startOver() {
            taps = 0
            at = gameTime()
            place = null
        }

        fun tapped(on: Pair<Int, Int>? = null) {
            taps++
            at = gameTime()
            place = on
        }

        fun look(seen: Boolean) {
            val missing = missingSince
            if (missing != null && gameTime() - missing >= GONE_HOLD) startOver()
            missingSince = if (seen) null else missing ?: gameTime()
        }
    }

    /** [since], [tappedAt] in [lossTime]; the looks in [gameTime]. */
    internal class Loss(val since: Long, private var lookedAt: Long) {
        var tappedAt = since
        private var clear = 0L

        val over: Boolean get() = clear >= SAME_LOSS

        fun message(at: Long) {
            lookedAt = at
            clear = 0L
        }

        fun look(at: Long, inSight: Boolean) {
            if (inSight) clear += min(at - lookedAt, LONGEST_REST)
            lookedAt = at
        }
    }

    override val lossSince: Long? get() = loss?.since
    override val endsUnderSpinner: Boolean get() = gracefulFlag

    override fun isGame(img: Img): Boolean = vision.gameVisible(img)

    override fun connectionLost(img: Img, seconds: String): BotError = noConnection(img)

    override fun noEffect(what: String, taps: Int): BotError = if (what == "Start") notEntered(lastImg) else stuck(what, taps)

    override fun checkStop() {
        if (nowFlag || gracefulFlag && !proving) throw StopRequested()
    }

    private fun nameOf(what: String): String = what.substringAfter("_laby_")

    private fun took(what: String, taps: Int) = trace.took(nameOf(what), "$taps/$TAPS")

    private fun noAnswer(what: String, taps: Int, waitedMs: Long = ANSWER_WAIT) =
        trace.noAnswer(nameOf(what), waitedMs, "$taps/$TAPS")

    private fun emit() = onStats(LabyrinthStats(battles, morale, elapsedMs() / 60_000.0))

    private inline fun <T> proof(needed: Boolean = true, block: () -> T): T {
        val outer = proving
        proving = needed
        try {
            return block()
        } finally {
            proving = outer
        }
    }

    private fun pauseBefore(baseMs: Long) {
        val ms = TapPlan.toolDelayMs(random, settings.tapDelay, baseMs)
        if (ms > 0L) nap(ms)
    }

    private fun holdMs(): Long = TapPlan.toolHoldMs(random, settings.tapDelay)

    private fun fail(reason: StopReason, tag: String, img: Img?, args: List<String> = emptyList()): BotError {
        stopCause = "cause=$tag"
        return BotError(reason, args, io.diag.save(img ?: lastImg, tag))
    }

    private fun waitsText(): String {
        val known = gameTime() - knownAt
        val still = if (stillPicture == null) 0L else gameTime() - stillSince
        return (if (known >= WAIT_SAID) ", screen not known for ${RunTrace.seconds(known)} s" else "") +
            if (still >= WAIT_SAID) ", picture still for ${RunTrace.seconds(still)} s" else ""
    }

    private fun overdue(reason: StopReason, tag: String, img: Img?, limitMs: Long): BotError =
        fail(reason, tag, img, listOf(seconds(limitMs)))

    private fun stuck(what: String, taps: Int = TAPS): BotError =
        fail(StopReason.LABY_STUCK, "stuck", lastImg, listOf(what, taps.toString()))

    private fun standsTooLong(): Boolean = gameTime() - stand.since > UNKNOWN_WAIT

    private fun stuckOn(s: LabyrinthScreen, img: Img?): BotError = when (s) {
        LabyrinthScreen.CLEAR -> fail(StopReason.LABY_CLEAR_STUCK, "clear_stuck", img)
        LabyrinthScreen.TAP_CLOSE -> fail(StopReason.LABY_POPUP_STUCK, "popup_stuck", img)
        else -> overdue(StopReason.LABY_STATIC, "stuck_${s.id}", img, UNKNOWN_WAIT)
    }

    private fun grab(): Img {
        val img = picture()
        if (watching) watchConnection(img)
        return img
    }

    private fun watchConnection(img: Img) {
        val open = loss
        if (!vision.isConnectionError(img)) {
            messageSince = null
            val known = open != null && known(img, vision.screen(img)) != null
            if (known || !inBattle) watchLoss(known || assignSince != null)
            return
        }
        trace.screen(LabyrinthScreen.CONNECTION.id)
        val at = lossTime()
        val shown = at - (messageSince ?: at.also { messageSince = it })
        open?.message(gameTime())
        if (shown < LOOP_SLEEP) return
        if (open != null && at - open.since > CONNECTION_WAIT) throw noConnection(img)
        if (open == null || at - open.tappedAt >= CONNECTION_TAP_EVERY) {
            if (!tapMessage()) {
                messageSince = null
                return
            }
            loss = (open ?: Loss(lossTime(), gameTime())).also {
                it.tappedAt = lossTime()
                it.message(gameTime())
            }
        } else if (shown < GONE_HOLD) return
        if (!disconnected) log("log_battle_connection_lost", level = Level.WARN)
        disconnected = true
        throw ConnectionLost()
    }

    private fun tapMessage(): Boolean = proof(needed = false) {
        clickFound(
            RECONNECT, LabyrinthLayout.CONNECTION_TAP.spread, look = ::picture,
            find = place(LabyrinthLayout.CONNECTION_TAP) { vision.isConnectionError(it) },
        )
    }

    private fun watchLoss(inSight: Boolean) {
        loss?.look(gameTime(), inSight)
        if (loss?.over == true) loss = null
    }

    private fun startAfresh() {
        stand = Stand(null)
        knownAt = gameTime()
        for (stretch in listOf(walking, unsettled, campEmpty, defeatUntapped, questionGone, tutorialShown)) stretch.reset()
        heldBackTarget = null
        stillPicture = null
        tutorialAt = null
        tutorialTaps = 0
        portalTaps = 0
        wayTaps = 0
        wayResumed = pendingMove
        mapLooks = 0
        retryTaps = 0
    }

    private fun toDevice(bx: Double, by: Double): Pair<Float, Float> {
        val g = io.frames.geometry ?: throw BotError(StopReason.TAP_FAILED)
        val d = g.toDevice(bx, by)
        if (g.toBase(d.first, d.second) == null) throw BotError(StopReason.TAP_FAILED)
        val p = io.frames.panelRect
        if (p != null && d.first >= p.x && d.first < p.right && d.second >= p.y && d.second < p.bottom) {
            throw BotError(StopReason.TAP_FAILED)
        }
        return d
    }

    private fun clickFound(
        what: String,
        spread: Pair<Int, Int>,
        settle: Long = SETTLE_DEFAULT,
        look: () -> Img = ::grab,
        attempt: Int? = null,
        refusal: String = RunTrace.NOT_ALLOWED,
        find: (Img) -> Pair<Int, Int>?,
    ): Boolean {
        var notSent = 0
        while (true) {
            pauseBefore(settle)
            waitPointer()
            val at = find(look())
            if (at == null) {
                if (!io.gate.gameOnTop()) continue
                trace.heldBack(nameOf(what), refusal)
                return false
            }
            if (mayStillAnswer(what, again = attempt != null && attempt > 1)) continue
            var bx = at.first.toDouble()
            var by = at.second.toDouble()
            if (settings.tapOffset) {
                bx += TapPlan.offset(random, spread.first.toDouble(), true)
                by += TapPlan.offset(random, spread.second.toDouble(), true)
            }
            checkStop()
            if (touchBusy()) continue
            val hold = holdMs()
            val (dx, dy) = toDevice(bx, by)
            val start = now()
            val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else io.tapper.tap(dx, dy, hold)
            trace.tap(nameOf(what), bx, by, Pair(dx, dy), pictureMs, start, hold, r, attempt?.let { "$it/$TAPS" })
            if (r != TapResult.NOT_SENT) {
                if (what != RECONNECT) noteTap(what)
                return true
            }
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    private fun place(tap: LabyrinthTap, check: (Img) -> Boolean): (Img) -> Pair<Int, Int>? =
        { img -> if (check(img)) LabyrinthLayout.forWidth(img.width).point(tap) else null }

    private fun click(
        what: String, tap: LabyrinthTap, settle: Long = SETTLE_DEFAULT, attempt: Int? = null, refusal: String = RunTrace.NOT_ALLOWED,
        check: (Img) -> Boolean,
    ): Boolean = clickFound(what, tap.spread, settle, attempt = attempt, refusal = refusal, find = place(tap, check))

    private fun waitFor(timeoutMs: Long, since: Long = gameTime(), cond: (Img) -> Boolean): Img? {
        while (true) {
            val img = grab()
            if (cond(img)) return img
            if (unanswered(since) > timeoutMs) return null
            nap(POLL_MS - lastGrabMs)
        }
    }

    private fun screen(img: Img): LabyrinthScreen? {
        val since = gameTime()
        val s = vision.screen(img)
        val lookedMs = gameTime() - since
        lookTimes.add(img, inBattle, lastGrabMs, lookedMs)
        val kind = if (s == LabyrinthScreen.POPUP) vision.popup(img) else null
        if (known(s, kind) != null) knownAt = gameTime()
        val id = if (s != LabyrinthScreen.POPUP) s?.id ?: RunTrace.UNKNOWN
            else "${s.id} ${kind?.takeIf { it != LabyrinthPopup.OTHER }?.id ?: RunTrace.UNKNOWN}"
        trace.screen(id, "(grab $lastGrabMs ms, look $lookedMs ms)")
        return s
    }

    private fun known(img: Img, s: LabyrinthScreen?): LabyrinthScreen? =
        known(s, if (s == LabyrinthScreen.POPUP) vision.popup(img) else null)

    private fun known(s: LabyrinthScreen?, kind: LabyrinthPopup?): LabyrinthScreen? = when (s) {
        LabyrinthScreen.CONNECTION -> null
        LabyrinthScreen.POPUP -> s.takeUnless { kind == null || kind == LabyrinthPopup.OTHER }
        else -> s
    }

    private fun knownScreen(img: Img): LabyrinthScreen? = known(img, screen(img))

    private fun on(name: LabyrinthScreen): (Img) -> Boolean = { screen(it) == name }

    private fun otherThan(name: LabyrinthScreen): (Img) -> Boolean = { img -> knownScreen(img).let { it != null && it != name } }

    private fun unprovedTooLong(tappedAt: Long): Boolean {
        val waited = gameTime() - tappedAt
        if (gracefulFlag && waited >= STOP_WAIT) throw StopRequested()
        return waited >= UNKNOWN_WAIT
    }

    private fun waitAnswer(
        what: String,
        attempt: String?,
        offered: (Img) -> Boolean,
        answered: (Img) -> Boolean,
        unsettled: (Img) -> BotError? = { null },
        unanswered: () -> Unit = {},
        since: Long = gameTime(),
        wait: Long = ANSWER_WAIT,
    ): Img? = proof {
        val shown = Stretch(isAnswer = true)
        val elsewhere = Stretch()
        var img = grab()
        while (!answered(img)) {
            val here = offered(img)
            if (shown.look(here) >= wait) {
                trace.noAnswer(nameOf(what), wait, attempt)
                unanswered()
                return null
            }
            if (elsewhere.look(!here) >= ELSEWHERE_WAIT) return null
            if (unprovedTooLong(since)) throw unsettled(img) ?: return null
            nap(POLL_MS - lastGrabMs)
            img = grab()
        }
        img
    }

    private fun gone(still: (Img) -> Boolean, onTop: LabyrinthScreen?, vanished: Boolean = false): Boolean = proof {
        val since = gameTime()
        val missing = Stretch()
        if (vanished) missing.ms()
        while (missing.running || !vanished && unanswered(since) < ANSWER_WAIT) {
            val img = grab()
            if (still(img)) {
                missing.reset()
            } else {
                val s = knownScreen(img)
                val other = s != null && s != LabyrinthScreen.EXPLORE && s != onTop
                if (missing.ms() >= GONE_HOLD || other) return true
            }
            nap(PROOF_POLL)
        }
        false
    }

    private fun actFound(
        what: String,
        spread: Pair<Int, Int>,
        still: (Img) -> Boolean,
        settle: Long = SETTLE_DEFAULT,
        onTap: () -> Unit = {},
        find: (Img) -> Pair<Int, Int>?,
    ): Boolean {
        var onTop: LabyrinthScreen? = null
        var taps = 0
        var tapAt = 0L
        while (taps < TAPS) {
            var stays = false
            val sent = clickFound(what, spread, settle, attempt = taps + 1) { img ->
                onTop = screen(img)
                find(img).also { stays = it == null && still(img) }
            }
            if (sent) {
                tapAt = gameTime()
                if (++taps == 1) onTap()
            } else if (taps == 0 || stays) {
                return false
            } else if (gameTime() - tapAt >= UNKNOWN_WAIT) {
                break
            }
            if (gone(still, onTop, vanished = !sent)) {
                took(what, taps)
                return true
            }
            noAnswer(what, taps, gameTime() - tapAt)
        }
        throw stuck(what, taps)
    }

    private fun act(
        what: String,
        tap: LabyrinthTap,
        still: (Img) -> Boolean,
        check: (Img) -> Boolean = still,
        settle: Long = SETTLE_DEFAULT,
        onTap: () -> Unit = {},
    ): Boolean = actFound(what, tap.spread, still, settle, onTap, place(tap, check))

    private fun traceNames(img: Img, s: LabyrinthScreen) {
        val n = vision.nameScores(img, s) ?: return
        trace { "names ${s.id}: title ${score(n.titleA)} ${score(n.titleB)} area ${score(n.nameA)} ${score(n.nameB)}" }
    }

    private fun tracePlaces(img: Img, s: LabyrinthScreen) {
        val names = TRACED_PLACES[s] ?: return
        if (!placesTraced.add(s)) return
        val found = vision.places(img).filter { it.name in names }
        trace { "places ${s.id}: " + found.joinToString { "${it.name} ${score(it.score)} (${it.dx}, ${it.dy})" } }
        traceNames(img, s)
    }

    private fun nameUnknown(img: Img?, s: LabyrinthScreen): BotError {
        if (img != null) traceNames(img, s)
        return fail(StopReason.LABY_NAME, "name", img)
    }

    private fun startCheck() {
        val since = gameTime()
        while (true) {
            val img = grab()
            when (val s = screen(img)) {
                LabyrinthScreen.AUTO_ASSIGN -> return
                LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM -> return confirmStartNames(img, s)
                else -> if (gameTime() - since > NAME_REREAD) throw fail(StopReason.LABY_NOT_READY, "not_ready", img)
            }
            nap(NAME_EVERY)
        }
    }

    private fun confirmStartNames(first: Img, firstScreen: LabyrinthScreen) {
        var img = first
        var s = firstScreen
        val since = gameTime()
        while (true) {
            tracePlaces(img, s)
            if (vision.namesConfirmed(img, s)) return
            if (gameTime() - since > NAME_REREAD) throw nameUnknown(img, s)
            nap(NAME_EVERY)
            img = grab()
            s = screen(img)?.takeIf { it == LabyrinthScreen.AREA_SELECT || it == LabyrinthScreen.TEAM }
                ?: throw fail(StopReason.LABY_NOT_READY, "not_ready", img)
        }
    }

    private fun clickNamed(what: String, tap: LabyrinthTap, name: LabyrinthScreen, attempt: Int = 1, onFound: (Img) -> Unit = {}): Boolean {
        var since: Long? = null
        while (true) {
            var changed = false
            val sent = click(what, tap, attempt = attempt, refusal = "other screen, or names not confirmed") { img ->
                changed = screen(img) != name
                (!changed && vision.namesConfirmed(img, name)).also { if (it) onFound(img) }
            }
            if (sent) return true
            if (changed) return false
            val from = since ?: gameTime().also { since = it }
            if (gameTime() - from > NAME_REREAD) throw nameUnknown(lastImg, name)
        }
    }

    private fun selectTeam() {
        var taps = 0
        var tapAt = 0L
        while (taps < TAPS) {
            val sent = clickNamed("Select Team", LabyrinthLayout.SELECT_TEAM, LabyrinthScreen.AREA_SELECT, taps + 1)
            if (sent) {
                tapAt = gameTime()
                taps++
                teamSelected = true
            } else if (taps == 0) {
                if (teamSelected && lastImg?.let(::screen) == LabyrinthScreen.TEAM) return
                throw fail(StopReason.LABY_ENTRY_CHANGED, "entry_changed", lastImg)
            } else if (gameTime() - tapAt >= UNKNOWN_WAIT) {
                break
            }
            if (gone(on(LabyrinthScreen.AREA_SELECT), LabyrinthScreen.AREA_SELECT, vanished = !sent)) {
                return took("Select Team", taps)
            }
            noAnswer("Select Team", taps, gameTime() - tapAt)
        }
        throw stuck("Select Team", taps)
    }

    private fun pressStart() {
        var team = ShortArray(0)
        if (!clickNamed("Start", LabyrinthLayout.TEAM_START, LabyrinthScreen.TEAM) { team = vision.teamPower(it) }) {
            throw fail(StopReason.LABY_ENTRY_CHANGED, "entry_changed", lastImg)
        }
        entered = true
        entryCheck = true
        log("log_laby_wait_entry")
        waitEntry { img ->
            screen(img) == LabyrinthScreen.TEAM && vision.namesConfirmed(img, LabyrinthScreen.TEAM) && sameTeam(team, vision.teamPower(img))
        }
    }

    private fun sameTeam(before: ShortArray, now: ShortArray): Boolean =
        before.isNotEmpty() && before.size == now.size && vision.meanAbsDiff(before, now) < LabyrinthLayout.TEAM_POWER_DIFF

    private fun waitEntry(offered: (Img) -> Boolean) {
        var taps = 1
        var last: LabyrinthScreen? = null
        val shown = Stretch(isAnswer = true)
        val loading = Stretch().apply { ms() }
        val spinning = Stretch()
        while (true) {
            try {
                val img = proof { grab() }
                if (spinning.look(gracefulFlag && ColorChecks.connectionLoading(img)) >= STOP_WAIT) throw StopRequested()
                val s = screen(img)
                if (s != LabyrinthScreen.CONNECTION) {
                    updateClocks(s, known(img, s))
                    if (s == LabyrinthScreen.AUTO_ASSIGN) {
                        entered = false
                        return autoAssign(img)
                    }
                    if (s != null && s == last && s in ENTRY_SCREENS) {
                        took("Start", taps)
                        log("log_laby_entered")
                        markActivity()
                        return
                    }
                    last = s
                    if (disconnected) {
                        stillDisconnected(img)
                    } else {
                        val here = offered(img)
                        val shownMs = shown.look(here)
                        if (loading.ms() >= UNKNOWN_WAIT) throw notEntered(img)
                        if (shownMs >= ANSWER_WAIT) {
                            noAnswer("Start", taps, shownMs)
                            if (taps >= TAPS) throw notEntered(img)
                            if (click("Start", LabyrinthLayout.TEAM_START, attempt = taps + 1, check = offered)) {
                                taps++
                                shown.reset()
                                loading.reset()
                                loading.ms()
                            }
                        }
                    }
                }
            } catch (_: ConnectionLost) {
                startAfresh()
                last = null
                shown.reset()
                loading.reset()
            }
            proof { nap(LOOP_SLEEP) }
        }
    }

    private fun notEntered(img: Img?): BotError = fail(StopReason.LABY_ENTRY_TIMEOUT, "entry", img)

    private fun autoAssign(img: Img) {
        val since = assignSince
        if (since == null) {
            assignSince = gameTime()
            log("log_laby_set_team", level = Level.WARN)
        } else if (gameTime() - since > AUTO_ASSIGN_WAIT) {
            throw overdue(StopReason.LABY_ASSIGN_TIMEOUT, "auto_assign", img, AUTO_ASSIGN_WAIT)
        }
    }

    private fun readMorale(): Int? {
        var last: Int? = null
        repeat(MORALE_LOOKS) {
            val value = vision.morale(grab())
            if (value != null && value == last) {
                isMoraleUnread = false
                if (value != morale) {
                    morale = value
                    emit()
                }
                return value
            }
            last = value
            nap(MORALE_EVERY)
        }
        if (!isMoraleUnread) trace { "Morale not read in $MORALE_LOOKS looks, last look ${last ?: "nothing"}, keeping ${morale ?: "nothing"}" }
        isMoraleUnread = true
        return null
    }

    /**
     * Null when the pictures do not agree. The turning icon looks the same again about every 0.5 s, so the gaps are random
     * and a still icon must match every earlier picture.
     */
    private fun autoTurning(ready: (Img) -> Boolean): Boolean? {
        val icons = arrayListOf(grab().takeIf(ready)?.let(vision::autoIcon) ?: return null)
        var changes = 0
        var still = true
        repeat(AUTO_GAPS) {
            nap(random.nextLong(AUTO_GAP.first, AUTO_GAP.last + 1))
            val next = grab().takeIf(ready)?.let(vision::autoIcon) ?: return null
            if (turned(icons.last(), next) && ++changes == AUTO_ON_CHANGES) {
                traceAuto("turns: on")
                return true
            }
            if (icons.any { turned(it, next) }) still = false
            icons.add(next)
        }
        traceAuto(if (still) "stands still: off" else "unsure")
        return if (still) false else null
    }

    private fun traceAuto(seen: String) {
        if (seen == autoSeen) return
        autoSeen = seen
        trace { "Auto button $seen" }
    }

    private fun turned(a: ShortArray, b: ShortArray): Boolean =
        a.size == b.size && vision.meanAbsDiff(a, b) >= LabyrinthLayout.AUTO_SPIN

    private fun setAuto(on: Boolean): Boolean {
        val ready = { img: Img -> screen(img) == LabyrinthScreen.EXPLORE && vision.topbarOk(img) }
        if (autoTurning(ready) != !on) return false
        val sent = click("Auto", LabyrinthLayout.AUTO_BTN, check = ready)
        if (sent) {
            trace.expectNoScreen()
            log(if (on) "log_laby_auto_on" else "log_laby_auto_off")
            proof { nap(AUTO_TAP_WAIT) }
        }
        return sent
    }

    private fun entryAutoOn() {
        val deadline = gameTime() + ENTRY_TOPBAR_WAIT
        var img = grab()
        while (!vision.topbarOk(img) && gameTime() < deadline) {
            nap(TOPBAR_EVERY)
            img = grab()
        }
        tracePlaces(img, LabyrinthScreen.EXPLORE)
        for (tries in 1..ENTRY_AUTO_TAPS) if (!setAuto(true)) break
        autoCheckedAt = gameTime()
    }

    private fun advanceRoute(proof: String) {
        trace { "route step ${route.index + 1}/${route.total} done, proven by=$proof" }
        trace.expectNoScreen()
        route.advance()
        tapProven()
        pendingMove = false
        wayUnsure = false
        heldBackTarget = null
        wayTaps = 0
        movedAt = gameTime()
    }

    private fun stableCompass(first: Map<LabyrinthDir, Pair<Int, Int>>): Junction {
        var options = first
        val same = Stretch().apply { ms() }
        val deadline = gameTime() + JUNCTION_WAIT
        while (true) {
            nap(JUNCTION_EVERY)
            val img = grab()
            val now = if (screen(img) == LabyrinthScreen.EXPLORE) vision.compass(img) else emptyMap()
            if (now.keys != options.keys) {
                options = now
                same.reset()
            }
            val held = same.ms()
            if (options.isNotEmpty() && held >= if (options.size == 1) JUNCTION_STABLE_SINGLE else JUNCTION_STABLE) {
                return Junction(img, options, true)
            }
            if (gameTime() > deadline) return Junction(img, options, false)
        }
    }

    private fun confirmPendingMove(j: Junction) {
        val step = route.step
        if (!pendingMove || step == null) return
        val next = route.next
        if (j.options.keys == step.ways) {
            pendingMove = false
        } else if (if (next != null) j.options.keys == next.ways else vision.portalLabel(j.img) != null) {
            advanceRoute("the next junction")
        }
    }

    private fun movedBeforeTheLoss(j: Junction): Boolean {
        if (!wayResumed) return false
        wayResumed = false
        if (!pendingMove || j.options.keys != route.step?.ways) return false
        wayTappedAt = gameTime()
        val move = moved(wayBefore)
        trace { "direction tapped before the connection was lost: $move" }
        if (move == Move.DONE) {
            if (lastImg?.let(::screen) == LabyrinthScreen.BATTLE) {
                wayResumed = true
                wayUnsure = true
            } else {
                advanceRoute("the way tapped before the connection was lost")
            }
        }
        return move != Move.NONE
    }

    private fun atJunction(seen: Map<LabyrinthDir, Pair<Int, Int>>) {
        val j = stableCompass(seen)
        if (j.options.isEmpty() || !j.stable) {
            if (unsettled.ms() > UNKNOWN_WAIT) throw junctionUnsettled(j.img)
            return
        }
        unsettled.reset()
        movedAt?.let { trace { "compass ${LabyrinthRoute.dirsText(j.options.keys)} stable, walked ${RunTrace.seconds(gameTime() - it)} s" } }
        movedAt = null
        if (movedBeforeTheLoss(j)) return
        confirmPendingMove(j)
        if (route.done) return portalRoom(j)
        val step = try {
            route.check(j.options.keys)
        } catch (e: RouteUnexpected) {
            throw routeUnexpected(j.img, e.ways, LabyrinthRoute.dirsText(e.expected.orEmpty()))
        }
        val moraleHere = readMorale()
        if (wantsCamp(moraleHere)) return tapTent()
        if (step.talkTo != null) {
            val bubble = vision.npcBubble(j.img)
            if (bubble != null && route.wantsTalk(true)) return talk(step.talkTo, bubble)
            if (bubble != null && !talkWarned) {
                talkWarned = true
                if (talkTaps > 0) log("log_laby_npc_no_new_talk", listOf(step.talkTo, talkTaps.toString()))
                else trace { "${step.talkTo}: bubble never held still for a tap, going on" }
            }
        }
        go(step, moraleHere)
    }

    private fun junctionUnsettled(img: Img?): BotError =
        overdue(StopReason.LABY_JUNCTION_UNSETTLED, "stuck_junction", img, UNKNOWN_WAIT)

    private fun routeUnexpected(img: Img?, ways: Set<LabyrinthDir>, expected: String): BotError =
        fail(StopReason.LABY_ROUTE, "route_unexpected", img, listOf(LabyrinthRoute.dirsText(ways), expected))

    private fun wantsCamp(value: Int?): Boolean =
        settings.camp && !camped && value != null && value <= settings.campMorale &&
            tentTries < TAPS && tentAt != route.index

    private fun tapTent() {
        if (click("Camp", LabyrinthLayout.TENT, check = on(LabyrinthScreen.EXPLORE))) {
            val answer = waitAnswer("Camp", null, on(LabyrinthScreen.EXPLORE), otherThan(LabyrinthScreen.EXPLORE))?.let(::screen)
            if (answer == LabyrinthScreen.POPUP) return
        }
        tentTries++
        tentAt = route.index
        log("log_laby_tent_unavailable", level = Level.WARN)
    }

    private fun near(a: Pair<Int, Int>, b: Pair<Int, Int>, dx: Int, dy: Int): Boolean =
        abs(a.first - b.first) <= dx && abs(a.second - b.second) <= dy

    private fun inMaze(img: Img): Boolean = screen(img) == LabyrinthScreen.EXPLORE && vision.popup(img) == null

    private fun heldBackTooLong(what: String): Boolean {
        if (heldBackTarget != what) {
            heldBackTarget = what
            heldBack.reset()
        }
        return heldBack.ms() > UNKNOWN_WAIT
    }

    private fun talk(who: String, seen: Pair<Int, Int>) {
        var bubble = seen
        while (true) {
            val first = route.talkTries == 0
            val sameBubble = { img: Img ->
                vision.npcBubble(img)?.takeIf { inMaze(img) && near(it, bubble, TARGET_SHIFT, NPC_BOB) }
            }
            val sent = clickFound(who, LabyrinthLayout.NPC_SPREAD, refusal = MOVED) { img ->
                sameBubble(img)?.let {
                    Pair(it.first + LabyrinthLayout.NPC_TAP_DX, min(LabyrinthLayout.FOUND_TAP_MAX_Y, it.second + LabyrinthLayout.NPC_TAP_DY))
                }
            }
            if (!sent) {
                if (heldBackTooLong(who)) {
                    heldBackTarget = null
                    route.talked()
                }
                return
            }
            heldBackTarget = null
            route.talked()
            talkTaps++
            if (first) log("log_laby_talk_npc")
            val attempt = "${route.talkTries}/${LabyrinthRoute.TALK_TRIES}"
            val answer = waitAnswer(
                who, attempt, { sameBubble(it) != null }, { knownScreen(it) != null && sameBubble(it) == null },
                wait = if (first) NPC_WAKE_WAIT else ANSWER_WAIT,
            )
            if (answer != null) return trace.took(who, attempt)
            if (!first) return
            bubble = vision.npcBubble(grab()) ?: return
        }
    }

    private fun go(step: RouteStep, before: Int?) {
        val what = step.go.name
        do {
            if (wayTaps < TAPS) {
                val sent = clickFound(what, LabyrinthLayout.COMPASS_SPREAD, attempt = wayTaps + 1, refusal = "the direction buttons changed or are covered") { img ->
                    if (screen(img) != LabyrinthScreen.EXPLORE) null
                    else vision.compass(img).takeIf { it.keys == step.ways }?.get(step.go)
                }
                if (!sent) {
                    if (heldBackTooLong(what)) throw junctionUnsettled(lastImg)
                    return
                }
                wayTappedAt = gameTime()
                heldBackTarget = null
                if (++wayTaps == 1) {
                    log("log_laby_route_step", listOf((route.index + 1).toString(), route.total.toString(), what))
                }
            }
            pendingMove = true
            wayUnsure = false
            wayBefore = before
            when (moved(before)) {
                Move.DONE -> {
                    return advanceRoute("the way moved ${gameTime() - wayTappedAt} ms after $what, try $wayTaps/$TAPS")
                }
                Move.INTERRUPTED -> return
                Move.NONE -> noAnswer(what, wayTaps, gameTime() - wayTappedAt)
            }
        } while (wayTaps < TAPS)
        throw stuck(what)
    }

    private fun moved(before: Int?): Move = proof {
        val standing = Stretch(isAnswer = true).apply { look(true) }
        val noCompass = Stretch()
        val elsewhere = Stretch()
        while (!unprovedTooLong(wayTappedAt)) {
            val img = grab()
            val s = knownScreen(img)
            var compass = false
            when (s) {
                LabyrinthScreen.BATTLE -> return Move.DONE
                LabyrinthScreen.EXPLORE -> {
                    val value = vision.morale(img)
                    if (before != null && value != null && value != before) return Move.DONE
                    compass = vision.compass(img).isNotEmpty()
                    if (compass) noCompass.reset() else if (noCompass.ms() >= MOVE_HOLD) return Move.DONE
                }
                null -> Unit
                else -> return Move.INTERRUPTED
            }
            if (standing.look(compass) >= ANSWER_WAIT) return Move.NONE
            if (elsewhere.look(s == null) >= ELSEWHERE_WAIT) return Move.INTERRUPTED
            nap(PROOF_POLL)
        }
        throw junctionUnsettled(lastImg)
    }

    private fun portalRoom(j: Junction) {
        val img = j.img.takeIf { vision.portalLabel(it) != null }
            ?: waitFor(PORTAL_WAIT) { vision.portalLabel(it) != null }
            ?: throw routeUnexpected(lastImg, j.options.keys, CLEAR_PORTAL)
        tapPortal(img)
    }

    private fun tapPortal(img: Img) {
        val label = vision.portalLabel(img) ?: return
        if (portalTaps >= TAPS && portalStood) throw stuck(CLEAR_PORTAL)
        if (portalTaps < TAPS) {
            readMorale()
            val sent = clickFound(CLEAR_PORTAL, LabyrinthLayout.PORTAL_SPREAD, attempt = portalTaps + 1, refusal = MOVED) { live ->
                vision.portalLabel(live)?.takeIf { inMaze(live) && near(it, label, TARGET_SHIFT, LABEL_BOB) }?.let {
                    Pair(it.first, min(LabyrinthLayout.FOUND_TAP_MAX_Y, it.second + LabyrinthLayout.LABEL_TAP_DY))
                }
            }
            if (!sent) {
                if (heldBackTooLong(CLEAR_PORTAL)) throw portalUnsettled(lastImg)
                return
            }
            portalTappedAt = gameTime()
            portalStood = false
            heldBackTarget = null
            portalTaps++
            log("log_laby_tap_portal", level = Level.STEP)
        }
        waitAnswer(
            CLEAR_PORTAL, "$portalTaps/$TAPS", { vision.portalLabel(it) != null }, otherThan(LabyrinthScreen.EXPLORE), ::portalUnsettled,
            unanswered = { portalStood = true }, since = portalTappedAt,
        )
    }

    private fun portalUnsettled(img: Img?): BotError =
        overdue(StopReason.LABY_TARGET_MOVING, "stuck_portal", img, UNKNOWN_WAIT)

    private fun handlePopup(img: Img) {
        val kind = vision.popup(img)
        if (kind == null || kind == LabyrinthPopup.OTHER) {
            if (gameTime() - knownAt > UNKNOWN_WAIT) throw unknownPopup(img)
            return
        }
        val still = { im: Img -> screen(im) == LabyrinthScreen.POPUP && vision.popup(im) == kind }
        val confirm = LabyrinthLayout.POPUP_CONFIRM
        if (kind == LabyrinthPopup.CAMPING && settings.camp && !camped && !exiting) {
            if (act("Confirm", confirm, still) { log("log_laby_camp") }) camped = true
        } else if (kind == LabyrinthPopup.WAYPOINT && exiting && pinTapped && vision.waypointConfirm(img)) {
            val confirmed = act("Confirm", confirm, still, check = { still(it) && vision.waypointConfirm(it) }) { log("log_laby_waypoint") }
            if (confirmed) pinTapped = false
        } else if (kind == LabyrinthPopup.PORTAL && (exiting || route.done)) {
            portalTaps = 0
            if (act("Stop Exploring", confirm, still) { log("log_laby_portal") }) leftLabyrinth = true
        } else if (waitFor(FADE_WAIT) { !still(it) } == null) {
            act("Cancel", LabyrinthLayout.POPUP_CANCEL, still) { log("log_laby_popup_cancel", listOf(kind.id), Level.STEP) }
        }
    }

    private fun unknownPopup(img: Img?): BotError = fail(StopReason.LABY_UNKNOWN_POPUP, "unknown_popup", img)

    private fun closePopups(img: Img) {
        val before = stand.place
        val shown = if (before == null) null else vision.tapClosePoint(img)
        if (before != null && shown != null && !near(shown, before, TARGET_SHIFT, TARGET_SHIFT)) stand.startOver()
        var words: Pair<Int, Int>? = null
        while (true) {
            if (stand.taps > 0 && proof { waitFor(ANSWER_WAIT, stand.at) { screen(it) != LabyrinthScreen.TAP_CLOSE } } != null) {
                return took("Tap to close", stand.taps)
            }
            if (stand.taps > 0) noAnswer("Tap to close", stand.taps, gameTime() - stand.at)
            if (stand.taps >= TAPS || standsTooLong()) throw stuckOn(LabyrinthScreen.TAP_CLOSE, lastImg)
            val sent = clickFound("Tap to close", LabyrinthLayout.TAP_OFFSET, SETTLE_POPUP, attempt = stand.taps + 1) { live ->
                words = if (screen(live) == LabyrinthScreen.TAP_CLOSE) vision.tapClosePoint(live) else null
                words
            }
            if (!sent) return
            stand.tapped(words)
        }
    }

    private fun tutorial() {
        if (tutorialShown.ms() < ANSWER_WAIT && tutorialAt != null) return
        if (tutorialTaps > 0) noAnswer("Skip Tutorial", tutorialTaps, tutorialShown.ms())
        if (tutorialTaps >= TAPS) throw stuck("Skip Tutorial")
        val sent = clickFound("Skip Tutorial", LabyrinthLayout.STORY_SPREAD, attempt = tutorialTaps + 1) { img ->
            if (screen(img) == LabyrinthScreen.TUTORIAL) vision.skipTutorialPoint(img) else null
        }
        if (!sent) return
        if (tutorialTaps == 0) log("log_laby_skip_tutorial")
        tutorialAt = gameTime()
        tutorialShown.reset()
        tutorialTaps++
    }

    private fun passClear() {
        val left = { img: Img -> screen(img) != LabyrinthScreen.CLEAR }
        while (true) {
            val untapped = stand.taps == 0
            if ((if (untapped) waitFor(CLEAR_FIRST, stand.at, left) else proof { waitFor(ANSWER_WAIT, stand.at, left) }) != null) {
                if (!untapped) took("CLEAR", stand.taps)
                return
            }
            if (!untapped) noAnswer("CLEAR", stand.taps, gameTime() - stand.at)
            if (stand.taps >= TAPS || standsTooLong()) throw stuckOn(LabyrinthScreen.CLEAR, lastImg)
            if (click("CLEAR", LabyrinthLayout.CLEAR_TAP, settle = 0L, attempt = stand.taps + 1, check = on(LabyrinthScreen.CLEAR))) stand.tapped()
        }
    }

    private fun passResult() {
        act("Confirm", LabyrinthLayout.MVP_CONFIRM, on(LabyrinthScreen.MVP), settle = SETTLE_RESULT) {
            log("log_laby_cleared", level = Level.BUY)
        }
        leftLabyrinth = true
    }

    private fun handleDefeat(img: Img) {
        if (retried && waitFor(FADE_WAIT) { screen(it) != LabyrinthScreen.DEFEAT } != null) return
        val tapped = if (retried || !vision.retryFree(img)) leave(img) else tapRetry()
        if (tapped) defeatUntapped.reset()
        else if (defeatUntapped.ms() > UNKNOWN_WAIT) {
            throw overdue(StopReason.LABY_STATIC, "stuck_defeat", lastImg, UNKNOWN_WAIT)
        }
    }

    private fun tapRetry(): Boolean {
        val defeat = on(LabyrinthScreen.DEFEAT)
        if (retryTaps > 0 && unanswered(retryTappedAt) < ANSWER_WAIT) return true
        if (retryTaps >= TAPS) throw stuck("Retry")
        if (!click("Retry", LabyrinthLayout.RETRY, SETTLE_RESULT, retryTaps + 1) { defeat(it) && vision.retryFree(it) }) return false
        retryTapped = true
        retryTaps++
        retryTappedAt = gameTime()
        if (proof { waitFor(ANSWER_WAIT) { !defeat(it) } } != null) took("Retry", retryTaps) else noAnswer("Retry", retryTaps)
        return true
    }

    private fun leave(seen: Img): Boolean {
        val canLeave = { img: Img ->
            screen(img) == LabyrinthScreen.DEFEAT && vision.leaveOk(img) && (retried || !vision.retryFree(img))
        }
        var tapped = false
        act("Leave", LabyrinthLayout.LEAVE, canLeave, settle = SETTLE_RESULT) {
            tapped = true
            if (!leavePressed) io.diag.keep(seen, RunLogs.LOST_BATTLE_TAG)
            leavePressed = true
            trace { "Retry not taken: used=$retried ${vision.retryScores(seen)}" }
            log(if (retried) "log_laby_leave_paid" else "log_laby_leave_no_free_retry", level = Level.WARN)
        }
        return tapped
    }

    private fun handleRetryPopup(img: Img) {
        val question = on(LabyrinthScreen.RETRY_POPUP)
        if (!retryTapped || retried || !vision.retryPopFree(img)) {
            watching = false
            act("Cancel", LabyrinthLayout.RETRY_POP_CANCEL, question)
            trace { "Retry question refused: Retry tapped=$retryTapped used=$retried ${vision.retryScores(img)}" }
            throw fail(StopReason.LABY_RETRY_NOT_FREE, "retry_not_free", img)
        }
        if (confirmTaps > 0 && unanswered(confirmTappedAt) < ANSWER_WAIT) return
        if (confirmTaps >= TAPS) throw stuck("Confirm (Free)")
        val sent = click("Confirm (Free)", LabyrinthLayout.RETRY_POP_CONFIRM, attempt = confirmTaps + 1) { question(it) && vision.retryPopFree(it) }
        if (!sent) return
        confirmTaps++
        confirmTappedAt = gameTime()
        questionGone.reset()
        if (!gone(question, LabyrinthScreen.RETRY_POPUP)) return noAnswer("Confirm (Free)", confirmTaps)
        took("Confirm (Free)", confirmTaps)
        freeRetryUsed()
        waitFor(FADE_WAIT) { screen(it) != LabyrinthScreen.DEFEAT }
    }

    private fun freeRetryUsed() {
        retried = true
        exiting = true
        log("log_laby_retry", level = Level.WARN)
    }

    private fun lateConfirm(s: LabyrinthScreen?) {
        if (confirmTaps == 0 || retried) return
        when (s) {
            LabyrinthScreen.RETRY_POPUP -> questionGone.reset()
            null -> if (questionGone.ms() >= GONE_HOLD) freeRetryUsed()
            else -> freeRetryUsed()
        }
    }

    private fun headForExit(img: Img) {
        if (vision.portalLabel(img) != null) return tapPortal(img)
        pinTapped = false
        setAuto(false)
        act(MINIMAP, LabyrinthLayout.MINIMAP_TAP, on(LabyrinthScreen.EXPLORE)) { log("log_laby_open_map") }
    }

    private fun handleMap(img: Img) {
        val isMap = on(LabyrinthScreen.MAP)
        if (!exiting) {
            act("Close", LabyrinthLayout.MAP_CLOSE, isMap)
            return
        }
        val pin = vision.startPin(img)
        mapLooks++
        if (pin == null || mapLooks > TAPS) throw fail(StopReason.LABY_NO_EXIT, "no_exit", img)
        val sent = clickFound("Starting waypoint", LabyrinthLayout.PIN_SPREAD, attempt = mapLooks) { live ->
            if (isMap(live)) vision.startPin(live)?.takeIf { near(it, pin, PIN_SHIFT, PIN_SHIFT) } else null
        }
        if (!sent) return
        pinTapped = true
        if (waitAnswer("Starting waypoint", "$mapLooks/$TAPS", isMap, otherThan(LabyrinthScreen.MAP)) != null) return
        pinTapped = false
        log("log_laby_pin_no_popup", level = Level.WARN)
        act("Close", LabyrinthLayout.MAP_CLOSE, isMap)
    }

    private fun camp(img: Img, s: LabyrinthScreen) {
        camped = true
        when (s) {
            LabyrinthScreen.CAMP_SCENE -> campScene(img)
            LabyrinthScreen.CAMP_TOPIC -> campTopic()
            else -> campDialog()
        }
    }

    private fun campHeroes(img: Img): List<Pair<Int, Int>> =
        vision.campBubbles(img).filter { b -> campSkipped.all { abs(b.first - it) > CAMP_HERO_NEAR } }

    private fun campScene(img: Img) {
        if (vision.campBubbles(img).isEmpty()) {
            if (campEmpty.ms() > STILL_WAIT) {
                throw overdue(StopReason.LABY_CAMP_NO_TALK, "camp_no_talk", img, STILL_WAIT)
            }
            return
        }
        campEmpty.reset()
        val scene = on(LabyrinthScreen.CAMP_SCENE)
        if (campHeroes(img).isEmpty()) {
            if (standsTooLong()) throw stuckOn(LabyrinthScreen.CAMP_SCENE, img)
            act("Back", LabyrinthLayout.CAMP_BACK, scene) { log("log_laby_camp_leave", level = Level.WARN) }
            return
        }
        val sent = clickFound("Hero", LabyrinthLayout.CAMP_HERO_SPREAD) { live ->
            val hero = if (scene(live)) campHeroes(live).firstOrNull() else null
            campHeroX = hero?.first ?: campHeroX
            hero?.let { Pair(it.first, it.second + LabyrinthLayout.CAMP_BUBBLE_DY) }
        }
        if (!sent) return
        waitAnswer("Hero", null, scene, otherThan(LabyrinthScreen.CAMP_SCENE))
    }

    private fun campTopic() {
        nap(SETTLE_CAMP)
        val topics = on(LabyrinthScreen.CAMP_TOPIC)
        val img = grab()
        if (!topics(img)) return
        if (vision.campTopic(img) == null) {
            campHeroX?.let { campSkipped.add(it) }
            act("Back", LabyrinthLayout.CAMP_TOPIC_BACK, topics) { log("log_laby_no_good_topic", level = Level.WARN) }
            return
        }
        actFound(TOPIC, LabyrinthLayout.CAMP_TOPICS.first().spread, topics) { live ->
            if (topics(live)) vision.campTopic(live) else null
        }
    }

    private fun campDialog() {
        click("Dialogue", LabyrinthLayout.DIALOG_TAP, SETTLE_CAMP, check = on(LabyrinthScreen.CAMP_DIALOG))
        trace.expectNoScreen()
        nap(DIALOG_EVERY)
    }

    private fun battle(img: Img) {
        if (!inBattle) {
            inBattle = true
            battleStarted = gameTime()
            battleAutoAt = null
            battleAutoStreak = 0
            battleAutoTaps = 0
            battleAutoLogged = null
            log("log_laby_battle", listOf((battles + 1).toString()))
            if (pendingMove && !wayUnsure && !route.done) {
                advanceRoute("a battle")
            }
        }
        val last = battleAutoAt
        val wait = if (battleAutoStreak > 0) BATTLE_AUTO_AGAIN else BATTLE_AUTO_EVERY
        if (battleAutoTaps >= BATTLE_AUTO_TAPS || last != null && gameTime() - last < wait) return
        battleAutoAt = gameTime()
        val isOff = vision.battleAutoOffPoint(img) != null
        if (battleAutoLogged != isOff) {
            battleAutoLogged = isOff
            trace { "AUTO looks ${if (isOff) "off" else "on or hidden"}: ${vision.battleAutoSeen}" }
        }
        if (!isOff) {
            battleAutoStreak = 0
            return
        }
        if (++battleAutoStreak < BATTLE_AUTO_LOOKS) return
        battleAutoStreak = 0
        if (tapBattleAuto()) {
            trace.expectNoScreen()
            battleAutoTaps++
            log("log_battle_auto_on")
        }
    }

    private fun tapBattleAuto(): Boolean {
        waitPointer()
        val touchedAt = io.touch.lastUserTouchMs()
        return battleAutoStaysOff() && clickFound("Auto", LabyrinthLayout.BATTLE_AUTO_SPREAD) { img ->
            vision.battleAutoOffPoint(img).takeIf { io.touch.lastUserTouchMs() == touchedAt }
        }
    }

    private fun battleAutoStaysOff(): Boolean {
        val since = gameTime()
        var looks = 0
        while (looks < BATTLE_AUTO_STILL_LOOKS || gameTime() - since < BATTLE_AUTO_STILL) {
            if (vision.battleAutoOffPoint(grab()) == null) return false
            looks++
            nap(random.nextLong(BATTLE_AUTO_STILL_GAP.first, BATTLE_AUTO_STILL_GAP.last + 1))
        }
        return true
    }

    private fun endBattle(s: LabyrinthScreen?) {
        if (!inBattle || s == null || s in BATTLE_GOES_ON) return
        inBattle = false
        val secs = ((gameTime() - battleStarted) / 1000.0).roundToLong().toString()
        if (s == LabyrinthScreen.DEFEAT) {
            log("log_laby_battle_lost", listOf((battles + 1).toString(), secs), Level.WARN)
        } else {
            battles++
            autoCheckedAt = null
            log("log_laby_battle_won", listOf(battles.toString(), secs), Level.BUY)
        }
        emit()
        if (s == LabyrinthScreen.EXPLORE) readMorale()?.let { log("log_laby_morale", listOf(it.toString())) }
    }

    private fun markActivity() {
        val at = gameTime()
        if (at < activityAtMs) return
        activityAtMs = at + UsageStatsCore.RETRY_COOLDOWN_MS
        runCatching { onActivity() }
    }

    private fun explore(img: Img) {
        entered = true
        markActivity()
        if (exiting) return headForExit(img)
        if (entryCheck) {
            entryCheck = false
            return entryAutoOn()
        }
        val checked = autoCheckedAt
        if (checked == null || gameTime() - checked >= AUTO_CHECK_EVERY) {
            autoCheckedAt = gameTime()
            setAuto(true)
            return
        }
        if (pendingMove && route.index == route.total - 1 && vision.portalLabel(img) != null) {
            advanceRoute("the Clear Portal label")
        }
        val options = vision.compass(img)
        if (options.isNotEmpty()) {
            walking.reset()
            atJunction(options)
        } else if (route.done && vision.portalLabel(img) != null) {
            tapPortal(img)
        } else if (walking.ms() > UNKNOWN_WAIT) {
            throw overdue(StopReason.LABY_NO_JUNCTION, "stuck_explore", img, UNKNOWN_WAIT)
        }
    }

    private fun stillDisconnected(img: Img) {
        val since = loss?.since ?: return
        if (lossTime() - since > CONNECTION_WAIT) throw noConnection(img)
    }

    private fun noticeReconnected(s: LabyrinthScreen?) {
        if (!disconnected || s == null && loss != null) return
        disconnected = false
        log("log_battle_reconnected")
    }

    private fun noConnection(img: Img): BotError = fail(StopReason.LABY_CONNECTION, "connection", img)

    private fun unknown(img: Img) {
        val skipped = tutorialAt
        if (assignSince != null) {
            knownAt = gameTime()
            return autoAssign(img)
        }
        if (disconnected && !inBattle) return stillDisconnected(img)
        if (skipped != null && gameTime() - skipped > STILL_WAIT) throw unknownPopup(img)
        val small = vision.smallGray(img)
        val before = stillPicture
        val moved = before != null && vision.meanAbsDiff(small, before) > STILL_DIFF
        if (before == null || moved) {
            stillPicture = small
            stillSince = gameTime()
        }
        if (moved && inBattle) {
            watchLoss(true)
            noticeReconnected(null)
        }
        if (disconnected && gameTime() - stillSince > STILL_WAIT) throw noConnection(img)
        if (inBattle) knownAt = stillSince
        if (gameTime() - knownAt > UNKNOWN_WAIT) {
            throw overdue(if (inBattle) StopReason.LABY_STATIC else StopReason.LABY_UNKNOWN_SCREEN, "unknown_screen", img, UNKNOWN_WAIT)
        }
    }

    private fun finish(): Nothing = throw when {
        leavePressed && retried -> Finished(StopReason.LABY_LOST_TWICE)
        leavePressed -> Finished(StopReason.LABY_LOST_NO_RETRY)
        exiting -> Finished(StopReason.LABY_LOST_LEFT)
        !route.done -> Finished(StopReason.LABY_NOT_FINISHED)
        else -> Finished(StopReason.LABY_DONE, LabyrinthStats(battles, morale).let { listOf(it.battles.toString(), it.moraleText) })
    }

    private fun updateClocks(s: LabyrinthScreen?, known: LabyrinthScreen?) {
        if (known != null && known != stand.screen) stand = Stand(known)
        stand.look(known != null)
        tutorialShown.look(s == LabyrinthScreen.TUTORIAL)
        if (known != null) {
            if (known != LabyrinthScreen.EXPLORE) {
                walking.reset()
                unsettled.reset()
                heldBackTarget = null
            }
            if (known != LabyrinthScreen.CAMP_SCENE) campEmpty.reset()
            if (known != LabyrinthScreen.DEFEAT) defeatUntapped.reset()
        }
        if (s in TEAM_WAS_SET) assignSince = null
        if (s != null && s !in TUTORIAL_GOES_ON) {
            tutorialAt = null
            tutorialTaps = 0
        }
        noticeReconnected(s)
        if (s != null || assignSince != null || disconnected && !inBattle) stillPicture = null
        lateConfirm(known)
    }

    private fun handle(img: Img, s: LabyrinthScreen?) {
        when (s) {
            LabyrinthScreen.SKIP ->
                actFound("Skip", LabyrinthLayout.STORY_SPREAD, on(LabyrinthScreen.SKIP), onTap = { log("log_laby_skip_button", level = Level.STEP) }) {
                    if (screen(it) == LabyrinthScreen.SKIP) vision.skipPoint(it) else null
                }
            LabyrinthScreen.STORY_SKIP -> act("Confirm", LabyrinthLayout.SKIP_CONFIRM, on(LabyrinthScreen.STORY_SKIP))
            LabyrinthScreen.TUTORIAL -> tutorial()
            LabyrinthScreen.POPUP -> handlePopup(img)
            LabyrinthScreen.AUTO_ASSIGN -> autoAssign(img)
            LabyrinthScreen.TAP_CLOSE -> closePopups(img)
            LabyrinthScreen.DEFEAT -> handleDefeat(img)
            LabyrinthScreen.RETRY_POPUP -> handleRetryPopup(img)
            LabyrinthScreen.BATTLE -> battle(img)
            LabyrinthScreen.EXPLORE -> explore(img)
            LabyrinthScreen.MAP -> handleMap(img)
            LabyrinthScreen.CAMP_SCENE, LabyrinthScreen.CAMP_TOPIC, LabyrinthScreen.CAMP_DIALOG -> camp(img, s)
            LabyrinthScreen.CLEAR -> passClear()
            LabyrinthScreen.MVP -> passResult()
            LabyrinthScreen.AREA_SELECT -> {
                if (leftLabyrinth || entered) finish()
                tracePlaces(img, s)
                selectTeam()
            }
            LabyrinthScreen.TEAM -> {
                if (leftLabyrinth) finish()
                if (entered) throw fail(StopReason.LABY_TEAM_AGAIN, "team_again", img)
                tracePlaces(img, s)
                pressStart()
            }
            LabyrinthScreen.CONNECTION, null -> unknown(img)
        }
    }

    private fun loop() {
        startCheck()
        log("log_laby_route_scope")
        emit()
        watching = true
        while (true) {
            try {
                lookOnce()
            } catch (_: ConnectionLost) {
                startAfresh()
                nap(LOOP_SLEEP)
            }
        }
    }

    private fun lookOnce() {
        val img = grab()
        val s = screen(img)
        if (s == LabyrinthScreen.CONNECTION) return nap(LOOP_SLEEP)
        val known = known(img, s)
        updateClocks(s, known)
        endBattle(s)
        if (inBattle && gameTime() - battleStarted > settings.battleMinutes * 60_000L) {
            throw fail(StopReason.BATTLE_TIMEOUT, "battle_timeout", img)
        }
        val answers = known in ANSWERING_SCREENS || known == LabyrinthScreen.EXPLORE && exiting
        if (known != null && answers && !inBattle && standsTooLong()) throw stuckOn(known, img)
        handle(img, s)
        nap(if (inBattle && (s == null || s == LabyrinthScreen.BATTLE)) BATTLE_SLEEP else LOOP_SLEEP)
    }

    fun run(): StopReason {
        startMs = now()
        endMs = null
        knownAt = gameTime()
        var reason = StopReason.USER
        var unexpected: Exception? = null
        try {
            grab()
            if (io.frames.geometry == null) throw BotError(StopReason.TAP_FAILED)
            loop()
        } catch (e: Finished) {
            reason = e.reason
            stopArgs = e.args
            failed = e.reason.isError
        } catch (_: StopRequested) {
            reason = StopReason.USER
        } catch (e: BotError) {
            reason = e.reason
            stopArgs = e.args
            failed = e.reason.isError
        } catch (e: Exception) {
            reason = StopReason.UNEXPECTED
            stopArgs = listOf(FeedbackCore.withoutFolders(e.toString()))
            failed = true
            unexpected = e
        }
        endMs = now()
        if (failed) trace.stop(reason.key, "${if (route.done) "route done" else "route step=${route.index + 1}/${route.total}"} in battle=$inBattle $stopCause${waitsText()}")
        if (failed && reason.keepsPictures) io.diag.dumpRecent("error")
        trace { lookTimes.summary() }
        log(reason.key, stopArgs, if (failed) Level.ERROR else if (reason == StopReason.LABY_LOST_LEFT) Level.WARN else Level.DONE)
        emit()
        unexpected?.let { runCatching { onError(it) } }
        return reason
    }

    companion object {
        const val SETTLE_DEFAULT = 300L
        const val SETTLE_RESULT = 1_500L
        const val SETTLE_POPUP = 600L
        const val SETTLE_CAMP = 400L
        /** The NPC ignores the first tap however long its bubble was in sight, so the second one follows soon. */
        const val NPC_WAKE_WAIT = 600L
        const val GONE_HOLD = 750L
        const val LOOP_SLEEP = 100L
        const val ELSEWHERE_WAIT = 15_000L
        /** After Stop: how long the proof of the last tap is still waited for. */
        const val STOP_WAIT = 15_000L
        const val BATTLE_SLEEP = 800L
        const val LONGEST_REST = 1_000L
        const val JUNCTION_EVERY = 150L
        const val JUNCTION_STABLE = 600L
        const val JUNCTION_STABLE_SINGLE = 1_800L
        const val JUNCTION_WAIT = 4_000L
        const val MOVE_HOLD = 400L
        const val ENTRY_TOPBAR_WAIT = 6_000L
        const val ENTRY_AUTO_TAPS = 2
        const val TOPBAR_EVERY = 200L
        const val FADE_WAIT = 1_500L
        const val NAME_REREAD = 3_000L
        const val NAME_EVERY = 300L
        const val PORTAL_WAIT = 6_000L
        const val AUTO_ASSIGN_WAIT = 600_000L
        const val AUTO_CHECK_EVERY = 20_000L
        val AUTO_GAP = 100L..600L
        const val AUTO_GAPS = 6
        const val AUTO_ON_CHANGES = 2
        const val AUTO_TAP_WAIT = 800L
        const val BATTLE_AUTO_EVERY = 10_000L
        const val BATTLE_AUTO_AGAIN = 1_200L
        const val BATTLE_AUTO_TAPS = 6
        const val BATTLE_AUTO_LOOKS = 2
        const val BATTLE_AUTO_STILL = 600L
        const val BATTLE_AUTO_STILL_LOOKS = 5
        val BATTLE_AUTO_STILL_GAP = 50L..150L
        const val MORALE_LOOKS = 6
        const val MORALE_EVERY = 150L
        const val CAMP_HERO_NEAR = 25
        const val DIALOG_EVERY = 500L
        const val TARGET_SHIFT = 8
        /** The bubble moves up and down by 13. */
        const val NPC_BOB = 16
        const val LABEL_BOB = 24
        const val PIN_SHIFT = 4
        const val CLEAR_FIRST = 2_100L
        const val STILL_DIFF = 2.0

        const val POLL_MS = 100L
        const val WAIT_SAID = 2_000L
        const val PROOF_POLL = 50L

        const val CLEAR_PORTAL = "Clear Portal"
        private const val MOVED = "moved, gone or covered"
        const val MINIMAP = "@what_laby_minimap"
        const val TOPIC = "@what_laby_topic"

        val ENTRY_SCREENS: Set<LabyrinthScreen> = setOf(
            LabyrinthScreen.EXPLORE, LabyrinthScreen.BATTLE, LabyrinthScreen.STORY_SKIP,
            LabyrinthScreen.SKIP, LabyrinthScreen.TUTORIAL, LabyrinthScreen.TAP_CLOSE,
        )
        private val ANSWERING_SCREENS: Set<LabyrinthScreen> = setOf(
            LabyrinthScreen.SKIP, LabyrinthScreen.STORY_SKIP, LabyrinthScreen.TUTORIAL, LabyrinthScreen.POPUP,
            LabyrinthScreen.TAP_CLOSE, LabyrinthScreen.DEFEAT, LabyrinthScreen.RETRY_POPUP, LabyrinthScreen.MAP,
            LabyrinthScreen.CAMP_TOPIC, LabyrinthScreen.CLEAR, LabyrinthScreen.MVP, LabyrinthScreen.AREA_SELECT,
        )
        private val BATTLE_GOES_ON: Set<LabyrinthScreen> = setOf(
            LabyrinthScreen.BATTLE, LabyrinthScreen.SKIP, LabyrinthScreen.STORY_SKIP, LabyrinthScreen.RETRY_POPUP,
        )
        private val TEAM_WAS_SET: Set<LabyrinthScreen> =
            setOf(LabyrinthScreen.TEAM, LabyrinthScreen.EXPLORE, LabyrinthScreen.BATTLE)
        private val TUTORIAL_GOES_ON: Set<LabyrinthScreen> =
            setOf(LabyrinthScreen.TUTORIAL, LabyrinthScreen.STORY_SKIP, LabyrinthScreen.POPUP)
        private val TRACED_PLACES: Map<LabyrinthScreen, Set<String>> = mapOf(
            LabyrinthScreen.AREA_SELECT to setOf("area_select_team"),
            LabyrinthScreen.TEAM to setOf("team_start"),
            LabyrinthScreen.EXPLORE to setOf("hud_potion", "topbar"),
        )

        fun seconds(ms: Long): String = (ms / 1000).toString()

        private fun score(value: Double): String = String.format(Locale.US, "%.3f", value)
    }
}
