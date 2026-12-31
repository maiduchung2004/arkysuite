package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.RunTrace
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import java.math.BigDecimal
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.random.Random

class IdleForgeBot(
    val io: BotIO,
    val vision: ForgeVision,
    val settings: ForgeSettings = ForgeSettings(),
    val random: Random = Random.Default,
    val onStats: (ForgeStats) -> Unit = {},
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
    val dayStore: ForgeDayStore = MemoryDayStore(),
    val zone: ZoneId = ZoneId.systemDefault(),
    val onActivity: () -> Unit = {},
    val onError: (Throwable) -> Unit = {},
) {
    val stats = ForgeStats()
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set
    @Volatile var stopDiagPath: String? = null
        private set

    var gestures = 0
        private set

    @Volatile private var gracefulFlag = false
    @Volatile private var nowFlag = false
    private var stopLogged = false
    private var activityAtMs = Long.MIN_VALUE
    private var lastImg: Img? = null
    private var lastGrabMs = 0L
    private var lastTouchSeen: Long? = null
    private var frameAt = 0L
    private var pictureMs = 0L
    private var pressedAt = 0L
    private var saleSeenAt = -SALE_SETTLE
    private var notSent = 0
    private var seenImg: Img? = null
    private var seen: ForgeScreen? = null
    private var stillGray: ShortArray? = null
    private var coveredSince: Long? = null
    private var closeWordsSince: Long? = null
    private var untitled = false
    private var blindSince: Long? = null
    private var stillSince: Long? = null
    private var dotsGoneSince: Long? = null
    private var claimedNow = false
    private var interrupted = false
    private var comebacks = 0
    private var countedResult: ForgeScreen? = null
    private var popupTapped: ForgeScreen? = null
    private var popupTaps = 0
    private var popupAway: Long? = null
    private var closing: ForgeScreen? = null
    private var closingSince = 0L
    private var lostSince = 0L
    private var lostSeen = 0L
    private var lostClear: Long? = null
    private var lostTapped = 0L
    private var lostBack = 0L
    private var notedAt = 0L
    private var lostMs = 0L
    private var fightSince: Long? = null
    private var challengeUnanswered = false
    private var ignoredChallenges = 0
    internal val cool = HashMap<String, Long>()
    private var graceUntil = 0L
    private var challengeStartUntil = 0L
    private var feverTiredMisses = 0
    private var doneTodayLogged: String? = null
    internal var requestIdle = 0
    private var requestIdleAt = 0L
    internal var lossStreak = 0
    internal var afterLoss = false
    internal var verdict = UpgradeVerdict.DUE
    internal var unsureChecks = 0
    private var verdictLogged: String? = null
    internal var retryUntil = 0L
    internal var afterRetry = false
    private var stopCause = ""
    private var tiredAt: Long? = null
    private var idleTotals: List<Int>? = null
    private var unreadSince: Long? = null
    private var unreadLogged = false
    private val trace = RunTrace(io)
    private val server = ForgeServers.normalize(settings.server)

    private val layout: ForgeLayout get() = vision.layout

    val stopRequested: Boolean get() = gracefulFlag || nowFlag

    val stoppingNow: Boolean get() = nowFlag

    fun stop() {
        gracefulFlag = true
    }

    fun stopNow() {
        gracefulFlag = true
        nowFlag = true
    }

    private class Finished : Exception("time limit")

    private class ConnectionLost : Exception("connection lost")

    private enum class Answer { TOOK, IGNORED, COVERED }

    private enum class Press { TOOK, GAVE_UP, LEFT, LOST, NOT_TAPPED }

    internal enum class Job { SELL, FEVER, MISSION, CHALLENGE, UPGRADE, REQUEST, WAIT_RESTED }

    internal enum class UpgradeVerdict { DUE, PRICED, UNSURE, BOUGHT }

    private fun now() = io.clock.nowMs()

    private fun gameTime() = now() - stats.waitedMs

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun emit() = onStats(stats)

    private fun checkStop() {
        if (nowFlag) throw StopRequested()
    }

    private fun noticeStop() {
        if (stopLogged || !gracefulFlag || nowFlag) return
        stopLogged = true
        log("log_forge_stop_requested", level = Level.WARN)
    }

    private fun nap(ms: Long) {
        var left = ms
        while (left > 0) {
            checkStop()
            val s = min(left, WAIT_SLICE)
            io.sleeper.sleep(s)
            left -= s
        }
    }

    private fun pauseBefore(baseMs: Long) {
        val ms = TapPlan.toolDelayMs(random, randomDelay, baseMs)
        rest(max(ms, saleSeenAt + SALE_SETTLE - gameTime()))
    }

    private fun rest(ms: Long) {
        var left = ms
        while (left > LOSS_REST && lossOpen) {
            nap(LOSS_REST)
            look()
            left -= LOSS_REST
        }
        nap(left)
    }

    private fun holdMs(): Long = TapPlan.toolHoldMs(random, randomDelay)

    private fun fail(reason: StopReason, tag: String, img: Img?, args: List<String> = emptyList()): BotError {
        stopCause = "cause=$tag"
        return BotError(reason, args, io.diag.save(img ?: lastImg, tag))
    }

    private fun waitsText(): String =
        listOf("covered" to coveredSince, "unreadable" to blindSince, "picture still" to stillSince)
            .mapNotNull { (what, since) -> since?.let { ", $what for ${RunTrace.seconds(frameAt - it)} s" } }.joinToString("")

    /** The English name of a thing to tap: its i18n key without the prefix. */
    private fun nameOf(what: String): String =
        what.replace(I18N_PREFIX, "").replace('_', ' ')

    private fun grab(timeout: Long = GRAB_TIMEOUT): Img {
        var deadline = now() + timeout
        while (true) {
            checkStop()
            noticeStop()
            watchTouch()
            if (!io.gate.gameOnTop()) {
                waitForGame()
                deadline = now() + timeout
                continue
            }
            val t0 = now()
            frameAt = gameTime()
            val img = io.frames.grab()
            pictureMs = now()
            lastGrabMs = pictureMs - t0
            if (!io.gate.gameOnTop()) continue
            if (img != null) {
                trace.picture(img)
                io.diag.remember(img)
                lastImg = img
                return img
            }
            trace.noPicture(io.frames.problem)
            if (now() > deadline) throw BotError(StopReason.NO_CAPTURE)
            io.sleeper.sleep(GRAB_RETRY)
        }
    }

    private fun waitForGame() {
        val top = io.gate.requireService()
        val since = now()
        stats.status = "game"
        stats.waitingSinceMs = since
        log("wait_forge_game", listOf(top ?: "none"), Level.WARN)
        traceWindowEvents()
        emit()
        var token: Long? = null
        var seen = 0
        var nextLook = since + GAME_SEEN_EVERY
        try {
            while (!io.gate.gameOnTop()) {
                io.gate.requireService()
                if (gracefulFlag) throw StopRequested()
                if (now() >= nextLook) {
                    nextLook = now() + GAME_SEEN_EVERY
                    val t = io.gate.staleToken()
                    if (t != token) {
                        token = t
                        seen = 0
                    }
                    if (t != null) {
                        val img = try { io.frames.peek() } catch (e: BotError) { null }
                        seen = if (img != null && vision.gameVisible(img)) seen + 1 else 0
                        if (seen >= GAME_SEEN_FRAMES) {
                            seen = 0
                            io.gate.requireService()
                            if (io.gate.confirmGame(t)) {
                                trace { "gate: the forge shows in $GAME_SEEN_FRAMES frames under a late window event: reopened" }
                                traceWindowEvents()
                            }
                        }
                    }
                }
                io.sleeper.sleep(GATE_POLL)
            }
        } finally {
            val waited = now() - since
            stats.waitedMs += waited
            stats.waitingSinceMs = null
            stats.status = null
            emit()
        }
        log("log_forge_game_back")
        nap(GAME_BACK_SETTLE)
    }

    private fun traceWindowEvents() {
        for (e in io.gate.recentEvents()) trace { "window $e" }
    }

    private fun watchTouch() {
        val t = io.touch.lastUserTouchMs()
        if (t != null && t != lastTouchSeen) lastTouchSeen = t
    }

    private fun touchBusy(): Boolean {
        val t = io.touch.lastUserTouchMs() ?: return false
        return now() - t < POINTER_STILL
    }

    private fun waitPointer() {
        watchTouch()
        if (!touchBusy()) return
        stats.status = "touch"
        log("wait_touch", level = Level.WARN)
        emit()
        val since = now()
        try {
            while (touchBusy()) {
                checkStop()
                if (now() - since > POINTER_TIMEOUT) {
                    throw BotError(StopReason.TOUCH_BUSY, listOf((POINTER_TIMEOUT / 1000).toString()))
                }
                io.sleeper.sleep(POINTER_POLL)
                watchTouch()
            }
        } finally {
            stats.status = null
            emit()
        }
        log("log_touch_back")
    }

    private fun toDevice(bx: Double, by: Double): Pair<Float, Float> {
        val g = io.frames.geometry ?: throw BotError(StopReason.TAP_FAILED)
        val d = g.toDevice(bx, by)
        if (g.toBase(d.first, d.second) == null) throw BotError(StopReason.TAP_FAILED)
        val p = io.frames.panelRect
        if (p != null && d.first >= p.x && d.first < p.x + p.w && d.second >= p.y && d.second < p.y + p.h) {
            throw BotError(StopReason.TAP_FAILED)
        }
        return d
    }

    private fun look(): Img {
        if (see(grab()) == ForgeScreen.CONNECTION && reconnect()) throw ConnectionLost()
        return lastImg!!
    }

    private fun see(img: Img): ForgeScreen? {
        if (img !== seenImg) {
            seenImg = img
            seen = vision.screen(img)
            noteCloseWords(img)
            trace.screen(idOf(seen))
            if (seen != ForgeScreen.MAIN && !unreadLogged) unreadSince = null
            if (seen != ForgeScreen.CONNECTION) noteWaits(img)
        }
        return seen
    }

    private fun idOf(s: ForgeScreen?): String = s?.id ?: RunTrace.UNKNOWN

    private fun noteCloseWords(img: Img) {
        val shown = seen == ForgeScreen.COVERED && vision.tapClosePoint(img) != null && vision.retryConfirm(img) == null
        val since = lasting(closeWordsSince, shown, frameAt)
        closeWordsSince = since
        untitled = since != null && frameAt - since >= CLOSE_WORDS
        if (untitled) seen = ForgeScreen.LEVELUP
    }

    private fun popupIn(img: Img): ForgeScreen? =
        vision.popup(img) ?: ForgeScreen.LEVELUP.takeIf { see(img) == ForgeScreen.LEVELUP && untitled }

    private fun lasting(since: Long?, lasts: Boolean, at: Long): Long? = if (lasts) since ?: at else null

    private fun noteWaits(img: Img) {
        val covered = seen == ForgeScreen.COVERED || (seen == ForgeScreen.REQUEST && !vision.requestTab(img))
        coveredSince = lasting(coveredSince, covered, frameAt)
        blindSince = lasting(blindSince, covered || seen == null, frameAt)
        if (!covered) lostClear = lostClear?.plus(frameAt - notedAt)
        notedAt = frameAt
        notePopup(img)
        if (seen != null) {
            stillSince = null
            return
        }
        val gray = vision.smallGray(img, layout.PANEL_REGION)
        val same = stillGray?.let { vision.meanAbsDiff(gray, it) <= ForgeLayout.PANEL_STILL } ?: false
        if (stillSince == null || !same) {
            stillSince = frameAt
            stillGray = gray
        }
    }

    private fun notePopup(img: Img) {
        val popup = popupTapped
        val away = popup != null && (if (popup == ForgeScreen.COVERED) vision.retryConfirm(img) == null else seen != popup)
        val since = lasting(popupAway, away, frameAt)
        popupAway = since
        if (since != null && frameAt - since >= POPUP_AWAY) popupTapped = null
        if (seen != null && seen != ForgeScreen.COVERED && seen != closing) closing = null
    }

    private fun forgetWaits() {
        coveredSince = null
        blindSince = null
        stillSince = null
    }

    private fun waitedTooLong(): Long? {
        fun over(since: Long?, limit: Long) = since != null && frameAt - since > limit
        return when {
            over(coveredSince, COVERED_WAIT) -> COVERED_WAIT
            frameAt < graceUntil -> null
            over(stillSince, STILL_WAIT) -> STILL_WAIT
            over(blindSince, UNKNOWN_WAIT) -> UNKNOWN_WAIT
            else -> null
        }
    }

    private fun stopWaiting(img: Img) {
        if (waitedTooLong() != null) throw hiddenTooLong(img)
    }

    private fun hiddenTooLong(img: Img): BotError {
        if (coveredSince != null) {
            return fail(StopReason.FORGE_UNKNOWN_POPUP, if (see(img) == ForgeScreen.REQUEST) "request_banner" else "unknown_popup", img)
        }
        return fail(StopReason.FORGE_UNKNOWN_SCREEN, "unknown_screen", img, listOf(g((waitedTooLong() ?: UNKNOWN_WAIT) / 1000.0)))
    }

    private fun forgetOldScreens(s: ForgeScreen?) {
        if (s == null || s == ForgeScreen.COVERED) return
        if (s !in ForgeScreen.RESULTS) countedResult = null
        if (s !in ForgeScreen.RUNNING) fightSince = null
        if (s != popupTapped) popupTapped = null
    }

    private fun waitForFightEnd(runSince: Long, at: Long, img: Img) {
        val total = fightSince ?: at.also { fightSince = it }
        if (at - runSince > CHALLENGE_RUN_MAX || at - total > CHALLENGE_RUN_MAX + UNKNOWN_WAIT) {
            throw fail(StopReason.FORGE_CHALLENGE_STUCK, "challenge_stuck", img, listOf(g(CHALLENGE_RUN_MAX / 1000.0)))
        }
    }

    private fun isBack(img: Img): Boolean =
        see(img).let { it != null && it != ForgeScreen.COVERED } || vision.retryConfirm(img) != null

    private val lossOpen: Boolean get() = lostClear.let { it != null && it < COVERED_WAIT }

    private fun reconnect(): Boolean {
        if (layout.provisional) {
            if (see(grab()) == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", lastImg)
            return false
        }
        val entered = gameTime()
        val sameLoss = lossOpen
        val since = if (sameLoss) lostSince else frameAt
        val away = if (sameLoss) lostBack else entered
        var tapped = if (sameLoss) lostTapped else null
        var sent = false
        var messageShows = true
        while (true) {
            val due = messageShows && tapped.let { it == null || gameTime() - it >= CONNECTION_TAP_EVERY }
            if (due) waitPointer()
            val img = grab()
            messageShows = see(img) == ForgeScreen.CONNECTION
            if (!messageShows && !sent) return false
            if (!messageShows && isBack(img)) break
            stats.screen = ForgeScreen.CONNECTION.id
            if (gracefulFlag) throw StopRequested()
            if (timeUp()) throw Finished()
            if (frameAt - since > CONNECTION_WAIT) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
            if (due && messageShows) {
                if (randomDelay) {
                    pauseBefore(0L)
                    if (gracefulFlag) throw StopRequested()
                    if (timeUp()) throw Finished()
                    messageShows = see(grab()) == ForgeScreen.CONNECTION
                    if (!messageShows) continue
                }
                if (sendTap(layout.CONNECTION_TAP, "@" + ForgeScreen.CONNECTION.key, ForgeScreen.CONNECTION,
                        ForgeLayout.SPREAD.getValue("connection"))) {
                    if (!sent) log("log_battle_connection_lost", level = Level.WARN)
                    sent = true
                    tapped = pressedAt
                    lostSince = since
                    lostTapped = pressedAt
                }
            }
            if (messageShows && tapped != null) {
                lostSeen = frameAt
                notedAt = frameAt
                lostClear = 0L
            }
            napToNextLook()
        }
        lostBack = gameTime()
        lostMs += lostBack - away
        val lostHere = lostBack - entered
        graceUntil += lostHere
        retryUntil += lostHere
        if (challengeStartUntil != 0L) challengeStartUntil += lostHere
        afterRetry = false
        challengeUnanswered = false
        popupTapped = null
        closing = null
        comebacks++
        log("log_battle_reconnected")
        return true
    }

    internal fun click(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, screen: ForgeScreen,
                       spread: Pair<Int, Int>, allow: Set<String> = emptySet(), skip: (Img) -> Boolean = { false },
                       attempt: String? = null): Img? {
        var changedAt: Long? = null
        notSent = 0
        while (true) {
            waitPointer()
            val img = look()
            if (check(img)) {
                forgetWaits()
                if (sendTap(point, what, screen, spread, allow, attempt)) return img
            } else if (io.gate.gameOnTop()) {
                if (skip(img)) {
                    trace.heldBack(nameOf(what), "no longer needed")
                    return null
                }
                val since = changedAt ?: gameTime().also {
                    changedAt = it
                    trace { "${nameOf(what)}: the screen changed before the tap, looking again" }
                }
                if (gameTime() - since >= LOOK_AGAIN) {
                    trace.heldBack(nameOf(what), "${idOf(see(img))} on screen, doing it later")
                    return null
                }
                nap(POLL_MS)
            }
        }
    }

    private fun clickAgain(tries: Int, point: Pair<Int, Int>, still: (Img) -> Boolean, what: String,
                           screen: ForgeScreen, spread: Pair<Int, Int>, took: (Img) -> Boolean,
                           allow: Set<String> = emptySet()): Img? {
        val over = { im: Img -> took(im) || gracefulFlag || see(im).let { it != null && it != ForgeScreen.COVERED && it != screen } }
        if (tries < TAPS) {
            if (still(lastImg!!)) noAnswer(what, tries)
            pauseBefore(0L)
            return click(point, still, what, screen, spread, allow, skip = over, attempt = "${tries + 1}/$TAPS")
        }
        return (lastImg!!.takeIf(still) ?: waitFor(LOOK_AGAIN) { still(it) || over(it) }?.takeIf(still))?.also { noAnswer(what, tries) }
    }

    private fun noAnswer(what: String, tries: Int) = trace.noAnswer(nameOf(what), gameTime() - pressedAt, "$tries/$TAPS")

    private fun sendTap(point: Pair<Int, Int>, what: String, screen: ForgeScreen, spread: Pair<Int, Int>,
                        allow: Set<String> = emptySet(), attempt: String? = null): Boolean {
        var bx = point.first.toDouble()
        var by = point.second.toDouble()
        if (randomOffset) {
            bx += TapPlan.offset(random, spread.first.toDouble(), true)
            by += TapPlan.offset(random, spread.second.toDouble(), true)
        }
        val zone = layout.forbiddenZone(bx, by, screen, allow)
        if (zone != null) {
            trace.heldBack(nameOf(what), "(${f0(bx)}, ${f0(by)}) is in the $zone zone of ${screen.id}")
            throw fail(StopReason.FORGE_FORBIDDEN_TAP, "forbidden", lastImg, listOf(what, "@log_forge_zone_$zone"))
        }
        checkStop()
        val hold = holdMs()
        val (dx, dy) = toDevice(bx, by)
        val start = now()
        val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else {
            gestures++
            io.tapper.tap(dx, dy, hold)
        }
        trace.tap(nameOf(what), bx, by, Pair(dx, dy), pictureMs, start, hold, r, attempt)
        return isSent(r)
    }

    private fun isSent(r: TapResult): Boolean {
        if (r != TapResult.NOT_SENT) {
            pressedAt = gameTime()
            notSent = 0
            return true
        }
        io.gate.requireService()
        if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        return false
    }

    private fun waitAnswer(home: ForgeScreen, took: (Img) -> Boolean, shown: ((Img) -> Boolean)? = null, from: Long? = null,
                           rest: () -> Unit = ::napToNextLook, stoppable: Boolean = false): Answer {
        var since = from
        val ends = gameTime() - lostMs + UNKNOWN_WAIT
        interrupted = false
        while (true) {
            try {
                val img = look()
                if (took(img)) return Answer.TOOK
                val s = see(img)
                if (s != home && s in ForgeScreen.POPUPS) return Answer.IGNORED
                val offered = if (shown == null) blindSince == null else shown(img)
                if (offered) forgetWaits()
                else if (waitedTooLong() != null) return Answer.COVERED
                else if (stoppable && gracefulFlag && (s == null || s == ForgeScreen.COVERED)) throw StopRequested()
                since = lasting(since, offered, frameAt)
                if (since != null && frameAt - max(since, lostSeen) > ANSWER_WAIT) return Answer.IGNORED
                if (frameAt - lostMs > ends) return if (blindSince == null) Answer.IGNORED else Answer.COVERED
                rest()
            } catch (e: ConnectionLost) {
                interrupted = true
                since = null
            }
        }
    }

    private fun press(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, screen: ForgeScreen, spread: Pair<Int, Int>,
                      took: (Img) -> Boolean, tag: String, still: (Img) -> Boolean = check, shown: ((Img) -> Boolean)? = null,
                      allow: Set<String> = emptySet(), skip: (Img) -> Boolean = { false },
                      tapped: (Img, Int) -> Unit = { _, _ -> }, rest: () -> Unit = ::napToNextLook,
                      stuck: (() -> BotError)? = null, popup: Boolean = false): Press {
        val ignored = { img: Img, n: Int -> stuck?.invoke() ?: fail(StopReason.FORGE_NO_EFFECT, tag, img, listOf(what, n.toString())) }
        if (popup && closing == screen) {
            if (gameTime() - closingSince >= UNKNOWN_WAIT) throw ignored(lastImg!!, TAPS)
        } else if (popup) {
            closing = screen
            closingSince = gameTime()
        }
        var tries = if (popup && popupTapped == screen) popupTaps else 0
        if (tries == 0) {
            val pressed = click(point, check, what, screen, spread, allow, skip, attempt = "1/$TAPS") ?: return Press.NOT_TAPPED
            tries = 1
            tapped(pressed, tries)
        }
        while (true) {
            if (popup) {
                popupTapped = screen
                popupTaps = tries
                popupAway = null
            }
            val answer = waitAnswer(screen, took, shown, pressedAt, rest, stoppable = true)
            if (answer == Answer.TOOK) {
                trace.took(nameOf(what), "$tries/$TAPS")
                return Press.TOOK
            }
            if (answer == Answer.COVERED) throw hiddenTooLong(lastImg!!)
            if (interrupted) return Press.LOST
            if (shown == null && see(lastImg!!) != screen) return Press.LEFT
            val pressed = clickAgain(tries, point, still, what, screen, spread, took, allow)
                ?: return if (took(lastImg!!)) Press.TOOK else Press.GAVE_UP
            if (tries >= TAPS) throw ignored(pressed, tries)
            tries++
            tapped(pressed, tries)
        }
    }

    private fun spendingIsOver(): Boolean = gracefulFlag || timeUp()

    private fun spendUntilProven(point: Pair<Int, Int>, what: String, screen: ForgeScreen, spread: Pair<Int, Int>,
                                 proven: (Img) -> Boolean, offered: (Img) -> Boolean): Pair<Answer, Int> {
        var since: Long? = pressedAt
        var taps = 1
        var tries = 1
        while (true) {
            val answer = waitAnswer(screen, proven, from = since)
            if (answer == Answer.IGNORED && since != null) noAnswer(what, tries)
            if (answer != Answer.IGNORED || tries >= TAPS) return Pair(answer, taps)
            if (spendingIsOver()) {
                trace.heldBack(nameOf(what), RunTrace.STOPPED)
                return Pair(answer, taps)
            }
            since = null
            try {
                if (!offered(lastImg!!) && !offered(look())) {
                    trace.heldBack(nameOf(what), RunTrace.NOT_ALLOWED)
                    return Pair(answer, taps)
                }
                waitPointer()
                if (randomDelay) pauseBefore(0L)
                val fits = offered(look())
                tries++
                if (!fits) {
                    trace.heldBack(nameOf(what), RunTrace.NOT_ALLOWED)
                } else if (spendingIsOver()) {
                    trace.heldBack(nameOf(what), RunTrace.STOPPED)
                } else if (sendTap(point, what, screen, spread, attempt = "$tries/$TAPS")) {
                    since = pressedAt
                    taps++
                }
            } catch (e: ConnectionLost) {
                continue
            }
        }
    }

    private fun napToNextLook() = nap(POLL_MS - lastGrabMs)

    private fun waitFor(timeout: Long, cond: (Img) -> Boolean): Img? {
        val deadline = gameTime() + timeout
        while (true) {
            val img = look()
            if (cond(img)) return img
            if (gameTime() > deadline) return null
            napToNextLook()
        }
    }

    private fun popupInstead(seen: ForgeScreen?, expected: ForgeScreen, what: String): Boolean {
        if (seen == null || seen == expected || seen !in ForgeScreen.POPUPS) return false
        trace { "${seen.id} popup appeared instead of $what: closing it first" }
        return true
    }

    private fun checkOtherScreen(expected: ForgeScreen, name: String, what: String, tag: String) {
        val s = see(lastImg!!)
        if (s == expected || popupInstead(s, expected, name)) return
        if (blindSince != null) {
            trace { "$name is covered: waiting for it" }
            return
        }
        throw fail(StopReason.FORGE_UNEXPECTED, tag, null, listOf(what, scr(s)))
    }

    private fun settle(state: ForgeScreen, region: Rect, key: ((Img) -> Any?)? = null, hold: Long = PANEL_HOLD,
                       mark: ((Img) -> Int?)? = null): Img? {
        val deadline = gameTime() + PANEL_MAX_WAIT
        var ref: ShortArray? = null
        var refKey: Any? = null
        var refMark: Int? = null
        var since = gameTime()
        while (true) {
            val img = look()
            if (see(img) != state) return null
            val cur = vision.smallGray(img, region)
            val curKey = key?.invoke(img)
            val curMark = mark?.invoke(img)
            val lastMark = refMark
            val moved = if (curMark != null && lastMark != null) abs(curMark - lastMark) > REQUEST_DOT_TOL
                else curMark != lastMark || ref == null || vision.meanAbsDiff(cur, ref) > ForgeLayout.PANEL_STILL
            if (moved || curKey != refKey) {
                ref = cur
                refKey = curKey
                refMark = curMark
                since = gameTime()
            } else if (gameTime() - since >= hold) {
                return img
            }
            if (gameTime() > deadline) return img
            nap(POLL_MS)
        }
    }

    private fun requestOpen(img: Img): Boolean = vision.popup(img) == ForgeScreen.REQUEST && vision.requestTab(img)

    private fun bannerOverRequest(img: Img): Boolean = vision.popup(img) == ForgeScreen.REQUEST && !vision.requestTab(img)

    private fun waitRequestTab(first: Img? = null): Img {
        var img = first ?: look()
        var since: Long? = null
        while (bannerOverRequest(img) && !claimedNow) {
            if (since == null) {
                since = gameTime()
                trace { "reward banner over the Request tabs: waiting, tapping nothing" }
            }
            stopWaiting(img)
            nap(POLL_MS)
            img = look()
        }
        if (since != null) trace { "Request tabs visible again after ${f1((gameTime() - since) / 1000.0)} s" }
        return img
    }

    private fun settleRequest(region: Rect, key: ((Img) -> Any?)? = null, mark: ((Img) -> Int?)? = null): Img? {
        val v = vision
        val deadline = gameTime() + COVERED_WAIT + PANEL_MAX_WAIT
        while (true) {
            if (!requestOpen(waitRequestTab())) return null
            val img = settle(ForgeScreen.REQUEST, region, key = { im -> Pair(v.requestTab(im), key?.invoke(im)) }, mark = mark)
            if (img == null || v.requestTab(img)) return img
            if (gameTime() > deadline) throw fail(StopReason.FORGE_UNKNOWN_POPUP, "request_banner", img)
        }
    }

    private fun cooling(job: String): Boolean = now() < (cool[job] ?: Long.MIN_VALUE)

    private fun idle(ms: Long) {
        val deadline = now() + if (lossOpen) min(ms, LOSS_REST) else ms
        while (now() < deadline && !gracefulFlag) {
            checkStop()
            io.sleeper.sleep(min(IDLE_SLICE, max(1L, deadline - now())))
        }
    }

    private fun closePopup(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null) {
        pauseBefore(POPUP_SETTLE)
        var img = look()
        val still: (Img) -> Boolean = if (kind == ForgeScreen.REQUEST) {
            img = waitRequestTab(img)
            ::requestOpen
        } else { im -> popupIn(im) == kind }
        val point = if (still(img)) vision.tapClosePoint(img) else null
        if (point == null || (guard != null && !guard(point))) return
        if (untitled) {
            io.diag.save(img, "untitled_popup")
            trace { "a popup without a title it knows: closing it by its Tap to close words at $point" }
        }
        val closed = press(point, still, "Tap to close", kind, ForgeLayout.SPREAD.getValue("tap_close"),
            took = { popupIn(it) != kind }, tag = "popup_stuck", still = { still(it) && vision.tapClosePoint(it) != null },
            stuck = { fail(StopReason.FORGE_POPUP_STUCK, "popup_stuck", null, listOf("@" + kind.key)) }, popup = true)
        if (closed != Press.TOOK) return
        stats.popupsClosed++
        log("log_forge_popup_closed", listOf("@" + kind.key), Level.STEP)
        emit()
    }

    private fun closeRequestUnderBanner() {
        val closed = { im: Img -> vision.popup(im) != ForgeScreen.REQUEST }
        val closable = { im: Img -> !closed(im) && vision.requestDotsUnderBanner(im).isEmpty() && vision.tapClosePoint(im) != null }
        pauseBefore(POPUP_SETTLE)
        val img = look()
        val point = if (closable(img)) vision.tapClosePoint(img) else null
        if (point != null) {
            trace { "reward banner over the Request tabs: closing the popup under it" }
            if (click(point, closable, "Tap to close", ForgeScreen.REQUEST, ForgeLayout.SPREAD.getValue("tap_close"), skip = closed) != null) {
                popupTapped = ForgeScreen.REQUEST
                popupTaps = 1
                popupAway = null
                if (waitFor(ANSWER_WAIT, closed) != null) {
                    stats.popupsClosed++
                    log("log_forge_popup_closed", listOf("@" + ForgeScreen.REQUEST.key), Level.STEP)
                    emit()
                    return
                }
            }
        }
        closePopup(ForgeScreen.REQUEST)
    }

    private fun sellDue(img: Img): Boolean? {
        if (vision.storageFull(img)) return true
        if (settings.sellAt <= 0) return false
        val n = vision.storageCount(img)
        noteStorage(n)
        if (n == null) return null
        return n.first >= settings.sellAt
    }

    /** Without this a tool that never sells looks like one that has nothing to do. */
    private fun noteStorage(count: Pair<Int, Int>?) {
        val since = unreadSince
        if (count != null) {
            if (unreadLogged && since != null) {
                trace { "storage number read again after ${RunTrace.seconds(frameAt - since)} s: ${count.first}/${count.second}" }
            }
            unreadSince = null
            unreadLogged = false
        } else if (since == null) {
            unreadSince = frameAt
        } else if (!unreadLogged && frameAt - since >= UNREAD_LOG) {
            unreadLogged = true
            trace { "storage number not read for ${RunTrace.seconds(frameAt - since)} s, not full: not selling (limit ${settings.sellAt})" }
        }
    }

    internal fun nextJob(img: Img): Job? {
        val v = vision
        val c = settings
        if (c.sell && sellDue(img) == true) return Job.SELL
        var restedWait = false
        if (v.feverActive(img)) feverTiredMisses = 0
        if (c.fever && v.feverReady(img)) {
            if (!v.artenaTired(img)) return Job.FEVER
            restedWait = true
        }
        if (c.missions && !cooling("mission") && v.missionClaimable(img)) return Job.MISSION
        if (c.requests && requestIdle > 0 && !layout.provisional && !v.requestDot(img) && !v.requestNew(img)) {
            requestIdle = 0
            cool["request"] = minOf(cool["request"] ?: 0L, requestIdleAt + REQUEST_COOLDOWN)
        }
        if (c.requests && !cooling("request") && !requestsDoneToday() && !layout.provisional && (v.requestDot(img) || v.requestNew(img))) {
            return Job.REQUEST
        }
        if (c.upgrade && ((!cooling("upgrade") && (v.upgradeBadge(img) || v.upgradeNew(img))) || checkDue())) return Job.UPGRADE
        if (c.challenge && !cooling("challenge") && v.challengeDots(img) == layout.CHALLENGE_DOTS.size &&
                (!afterLossChecks() || challengeAllowedAfterLoss())) return Job.CHALLENGE
        return if (restedWait) Job.WAIT_RESTED else null
    }

    private fun afterLossChecks(): Boolean = settings.upgrade && settings.challenge && afterLoss

    internal fun checkDue(): Boolean {
        if (!afterLossChecks()) return false
        if (verdict == UpgradeVerdict.DUE) return true
        if (verdict == UpgradeVerdict.PRICED || (verdict == UpgradeVerdict.UNSURE && unsureChecks < UNSURE_FIGHT_AFTER)) {
            return !cooling("upgrade")
        }
        return false
    }

    private fun challengeAllowedAfterLoss(): Boolean =
        verdict == UpgradeVerdict.BOUGHT || (verdict == UpgradeVerdict.UNSURE && unsureChecks >= UNSURE_FIGHT_AFTER)

    private fun retryMode(): Boolean = afterLossChecks() && verdict == UpgradeVerdict.BOUGHT && !layout.provisional

    private fun doJob(job: Job) = when (job) {
        Job.SELL -> sell()
        Job.FEVER -> fever()
        Job.MISSION -> claimMission()
        Job.CHALLENGE -> challenge()
        Job.UPGRADE -> openUpgrade()
        Job.REQUEST -> claimRequests()
        Job.WAIT_RESTED -> {
            if (tiredAt == null) {
                tiredAt = frameAt
                trace { "FEVER ready but Artena is tired, waiting: stamina ${vision.stamina(lastImg!!)}" }
            }
            idle(TIRED_RECHECK)
        }
    }

    private fun sell() {
        val v = vision
        val l = layout
        val due = { im: Img -> see(im) == ForgeScreen.MAIN && sellDue(im) == true }
        var count: Pair<Int, Int>? = null
        pauseBefore(SETTLE_DEFAULT)
        val opened = press(l.STORAGE_TAP, due, W_STORAGE, ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("storage"),
            took = { see(it) == ForgeScreen.STORAGE }, tag = "storage_not_open", still = { !gracefulFlag && due(it) },
            tapped = { im, tries ->
                count = if (v.storageFull(im)) null else v.storageCount(im)
                if (tries == 1) {
                    count?.let { log("log_forge_storage_at", listOf(it.first.toString(), settings.sellAt.toString()), Level.STEP) }
                        ?: log("log_forge_storage_full", level = Level.STEP)
                }
            })
        when (opened) {
            Press.LEFT -> checkOtherScreen(ForgeScreen.STORAGE, "the storage", W_STORAGE, "storage_not_open")
            Press.GAVE_UP ->
                if (gracefulFlag) trace { "storage did not open and Stop was pressed: not tapping again" }
                else trace { "storage no longer due after the ignored tap: not selling now" }
            else -> Unit
        }
        if (opened != Press.TOOK) return
        val img = settle(ForgeScreen.STORAGE, l.STORAGE_SETTLE)
        if (img == null) {
            look()
            checkOtherScreen(ForgeScreen.STORAGE, "the storage", W_STORAGE, "storage_changed")
            return
        }
        if (!v.sellAllReady(img)) {
            throw fail(StopReason.FORGE_UNEXPECTED, "storage_changed", img, listOf(W_STORAGE, scr(see(img))))
        }
        val pressed = click(l.SELL_ALL, v::sellAllReady, "Sell All", ForgeScreen.STORAGE, ForgeLayout.SPREAD.getValue("sell_all"),
            attempt = "1/$TAPS")
        if (pressed != null) proveSale(pressed, count?.first)
    }

    private fun storageChanged(pressed: Img, img: Img): Boolean {
        val v = vision
        fun diff(region: Rect) = v.meanAbsDiff(v.smallGray(img, region), v.smallGray(pressed, region))
        return diff(layout.STORAGE_COUNT_STRIP) > ForgeLayout.STRIP_CHANGED || diff(layout.STORAGE_SETTLE) > ForgeLayout.PANEL_STILL
    }

    private fun proveSale(pressed: Img, count: Int?) {
        val v = vision
        val comebacksBefore = comebacks
        val answered = { im: Img -> see(im).let { it == ForgeScreen.MAIN || (it != ForgeScreen.STORAGE && it in ForgeScreen.POPUPS) } }
        var (answer, taps) = spendUntilProven(layout.SELL_ALL, "Sell All", ForgeScreen.STORAGE, ForgeLayout.SPREAD.getValue("sell_all"),
            answered, offered = { see(it) == ForgeScreen.STORAGE && v.sellAllReady(it) && !storageChanged(pressed, it) })
        if (answer != Answer.TOOK && see(lastImg!!) == ForgeScreen.STORAGE && storageChanged(pressed, lastImg!!)) {
            trace { "the storage changed but its popup is still open: closing it" }
            try {
                closePopup(ForgeScreen.STORAGE)
            } catch (e: ConnectionLost) {
                trace { "the connection was lost while closing the storage" }
            }
            answer = waitAnswer(ForgeScreen.STORAGE, answered)
        }
        val after = lastImg!!
        val s = see(after)
        if (answer != Answer.TOOK) {
            if (s == ForgeScreen.STORAGE) throw fail(StopReason.FORGE_NO_EFFECT, "sell_all", after, listOf("Sell All", taps.toString()))
            throw fail(StopReason.FORGE_UNEXPECTED, "after_sell", after, listOf("Sell All", scr(s)))
        }
        if (popupInstead(s, ForgeScreen.STORAGE, "the forge after Sell All")) return
        saleSeenAt = frameAt
        val full = v.storageFull(after)
        val left = if (full || count == null) null else v.storageCount(after)?.first
        val notLess = left != null && count != null && left >= count
        trace {
            val proof = if (full || notLess) "not proven" else if (count == null) "proven by=the full mark is gone"
                else if (left != null) "proven by=number" else "counted, the number is not read"
            "sale before=${count ?: "full"} after=${if (full) "full" else if (count == null) "not full" else left ?: "not read"} screen=${idOf(s)}, $proof, taps=$taps"
        }
        if ((full || notLess) && comebacks != comebacksBefore) {
            trace { "the connection was lost and the storage is not lower: nothing was sold" }
            return
        }
        if (full) throw fail(StopReason.FORGE_SELL_FAILED, "sell_failed", after)
        if (notLess) throw fail(StopReason.FORGE_SELL_NOT_LESS, "sell_not_less", after, listOf(left.toString()))
        stats.sold++
        log("log_forge_sold", listOf(stats.sold.toString()), Level.BUY)
        emit()
    }

    private fun fever() {
        val v = vision
        val l = layout
        val spread = ForgeLayout.SPREAD.getValue("fever")
        pauseBefore(SETTLE_DEFAULT)
        var first: Img? = null
        val ready = { im: Img ->
            if (first == null) {
                first = im
                trace { "FEVER check: stamina ${v.stamina(im)}" }
            }
            !v.artenaTired(im) && see(im) == ForgeScreen.MAIN && !v.feverActive(im)
        }
        click(l.FEVER_TAP, ready, "FEVER", ForgeScreen.MAIN, spread,
            skip = { im -> v.artenaTired(im) && (im === first || see(im) == ForgeScreen.MAIN) }, attempt = "1/$TAPS") ?: return
        val still = { im: Img -> see(im) == ForgeScreen.MAIN && v.feverReady(im) && !v.artenaTired(im) }
        var tiredSeen = false
        val started = { im: Img ->
            val main = see(im) == ForgeScreen.MAIN
            if (main && v.artenaTired(im)) tiredSeen = true
            if (main) v.feverActive(im) else blindSince == null
        }
        var taps = 1
        while (true) {
            val answer = waitAnswer(ForgeScreen.MAIN, started, from = pressedAt, stoppable = true)
            if (answer == Answer.TOOK) break
            trace { "FEVER is not on after the tap: stamina ${v.stamina(lastImg!!)}, tired seen=$tiredSeen" }
            if (answer == Answer.COVERED) throw hiddenTooLong(lastImg!!)
            if (interrupted) return
            if (tiredSeen) {
                feverTiredMiss()
                return
            }
            if (clickAgain(taps, l.FEVER_TAP, still, "FEVER", ForgeScreen.MAIN, spread,
                    took = { started(it) || tiredSeen }) == null) {
                if (started(lastImg!!)) break
                if (tiredSeen) feverTiredMiss()
                return
            }
            if (taps >= TAPS) throw fail(StopReason.FORGE_FEVER_NO_EFFECT, "fever", lastImg, listOf(taps.toString()))
            taps++
        }
        feverTiredMisses = 0
        trace.took("FEVER", "$taps/$TAPS")
        if (see(lastImg!!) == ForgeScreen.MAIN) {
            stats.fevers++
            log("log_forge_fever", listOf(stats.fevers.toString()), Level.BUY)
            emit()
        }
        pauseBefore(FEVER_SETTLE)
    }

    private fun feverTiredMiss() {
        feverTiredMisses++
        if (feverTiredMisses >= FEVER_TIRED_MISSES) {
            throw fail(StopReason.FORGE_FEVER_IGNORED_TIRED, "fever", null, listOf(FEVER_TIRED_MISSES.toString()))
        }
        trace { "FEVER tap ignored: Artena is tired, trying again when she has rested" }
    }

    private fun challenge() {
        val v = vision
        val l = layout
        challengeUnanswered = false
        pauseBefore(SETTLE_DEFAULT)
        val full = l.CHALLENGE_DOTS.size
        var begun = false
        val started = { im: Img ->
            see(im).let { it in ForgeScreen.RUNNING || it in ForgeScreen.RESULTS }.also { if (it) begun = true }
        }
        val opened = press(l.CHALLENGE_LABEL, { see(it) == ForgeScreen.MAIN && v.challengeDots(it) == full }, W_CHALLENGE_POPUP,
            ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("challenge_label"), took = { see(it) == ForgeScreen.CHALLENGE },
            tag = "challenge_not_open", skip = started)
        if (begun) {
            challengeStarted()
            return
        }
        if (opened == Press.LEFT) checkOtherScreen(ForgeScreen.CHALLENGE, "Promotion Rewards", "Challenge", "challenge_not_open")
        if (opened == Press.GAVE_UP) trace { "Challenge no longer 4/4 after an ignored tap: not opening now" }
        if (opened != Press.TOOK) return
        val img = settle(ForgeScreen.CHALLENGE, l.CHALLENGE_SETTLE)
        if (img == null && blindSince != null) return
        val state = img?.let { v.challengeButton(it) }
        if (state != ButtonState.LIT) {
            val s = img?.let { v.buttonStyle(it) } ?: ButtonStyle(0.0, 0.0, 0)
            log("log_forge_challenge_not_lit", listOf(g(CHALLENGE_COOLDOWN / 60_000.0)), Level.WARN)
            trace { "Challenge button: state=$state mean=${f0(s.mean)} sat=${f0(s.sat)} white=${s.white}" }
            cool["challenge"] = now() + CHALLENGE_COOLDOWN
            closePopup(ForgeScreen.CHALLENGE)
            return
        }
        val lit = { im: Img -> v.popup(im) == ForgeScreen.CHALLENGE && v.challengeButton(im) == ButtonState.LIT }
        val pressed = press(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, ForgeLayout.SPREAD.getValue("challenge_btn"),
            took = { !lit(it) }, tag = "challenge", skip = started)
        if (begun || (pressed != Press.NOT_TAPPED && pressed != Press.LOST)) {
            challengeUnanswered = !begun
            challengeStarted()
        }
    }

    private fun challengeStarted(logIt: Boolean = true) {
        graceUntil = gameTime() + CHALLENGE_WAIT
        challengeStartUntil = graceUntil
        if (logIt) log("log_forge_challenge_started", level = Level.STEP)
    }

    private fun challengeResult(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        val v = vision
        val l = layout
        val won = kind == ForgeScreen.CHALLENGE_SUCCESS
        if (guard != null && !guard(if (won) l.CONFIRM_BTN else l.BACK_BTN)) return false
        retryUntil = 0L
        afterRetry = false
        settle(kind, Rect(RESULT_BUTTONS.x0 + l.c, RESULT_BUTTONS.y0, RESULT_BUTTONS.x1 + l.c, RESULT_BUTTONS.y1),
            hold = POPUP_SETTLE) ?: return false
        if (waitFor(POPUP_PLACE_WAIT) { v.popup(it) != kind || v.resultPopupAligned(it, kind) } == null) {
            trace { "result popup ${kind.id} is not at its expected place" }
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", null)
        }
        val cameBack = forgetResult(kind)
        val useRetry = !won && retryMode() && lossStreak + 1 < LOSS_STREAK_MAX && !gracefulFlag && !timeUp() && guard == null
        val point = if (won) l.CONFIRM_BTN else if (useRetry) l.RETRY_BTN else l.BACK_BTN
        val what = if (won) "Confirm" else if (useRetry) "Retry" else "Back"
        val allow = if (useRetry) setOf("retry_popup") else emptySet()
        val inPlace = { im: Img -> v.popup(im) == kind && v.resultPopupAligned(im, kind) }
        val spread = ForgeLayout.SPREAD.getValue(if (won) "confirm_btn" else if (useRetry) "retry_btn" else "back_btn")
        val pressed = press(point, inPlace, what, kind, spread, took = { v.popup(it) != kind }, tag = "challenge_result", allow = allow,
            popup = true)
        val leftByItself = pressed == Press.NOT_TAPPED && cameBack && v.popup(lastImg!!) != kind
        if ((pressed == Press.NOT_TAPPED && !leftByItself) || pressed == Press.LOST) return false
        if (pressed == Press.GAVE_UP && v.popup(lastImg!!) == kind) {
            trace { "result popup ${kind.id} is not at its expected place" }
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", lastImg)
        }
        graceUntil = gameTime() + CHALLENGE_WAIT
        countedResult = kind
        challengeStartUntil = 0L
        if (won) {
            stats.challenges++
            lossStreak = 0
            afterLoss = false
            verdict = UpgradeVerdict.DUE
            unsureChecks = 0
            log("log_forge_challenge_won", listOf(stats.challenges.toString()), Level.BUY)
        } else if (useRetry) {
            stats.challengeFails++
            lossStreak++
            afterRetry = !interrupted
            challengeStarted(logIt = false)
            retryUntil = challengeStartUntil
            log("log_forge_challenge_lost_retry", listOf(stats.challengeFails.toString(), lossStreak.toString()), Level.WARN)
        } else {
            stats.challengeFails++
            lossStreak++
            afterLoss = true
            verdictLogged = null
            if (settings.upgrade) {
                verdict = UpgradeVerdict.DUE
                unsureChecks = 0
            }
            cool["challenge"] = now() + CHALLENGE_RETRY
            log("log_forge_challenge_lost", listOf(stats.challengeFails.toString(), lossStreak.toString(),
                g(CHALLENGE_RETRY / 1000.0)), Level.WARN)
            if (lossStreak >= LOSS_STREAK_MAX) {
                emit()
                throw fail(StopReason.FORGE_CHALLENGE_LOST_STREAK, "challenge_lost_streak", null, listOf(LOSS_STREAK_MAX.toString()))
            }
        }
        emit()
        return true
    }

    private fun forgetResult(kind: ForgeScreen): Boolean {
        if (countedResult != kind) return false
        countedResult = null
        trace { "the result popup is back: its last tap did not work" }
        if (kind == ForgeScreen.CHALLENGE_SUCCESS) stats.challenges--
        else {
            stats.challengeFails--
            lossStreak--
        }
        return true
    }

    private fun claimMission() {
        val v = vision
        val ok = { im: Img -> see(im) == ForgeScreen.MAIN && v.missionClaimable(im) }
        pauseBefore(MISSION_LOOK)
        if (waitFor(MISSION_PULSE) { ok(it) || see(it) != ForgeScreen.MAIN }?.let(ok) != true) return
        var before: Img? = null
        val changed = { im: Img -> v.missionChanged(before!!, im) }
        val pressed = press(layout.MISSION_TAP, ok, W_MISSION, ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("mission"),
            took = { if (see(it) == ForgeScreen.MAIN) changed(it) else blindSince == null }, tag = "mission",
            still = { ok(it) && !changed(it) }, allow = setOf("mission"),
            tapped = { im, tries -> if (tries == 1) before = im })
        if (pressed == Press.GAVE_UP) trace { "Mission card not glowing on the check before tapping again: back to the main loop" }
        if (pressed != Press.TOOK || see(lastImg!!) != ForgeScreen.MAIN) return
        stats.missions++
        log("log_forge_mission", listOf(stats.missions.toString()), Level.BUY)
        emit()
        cool["mission"] = now() + MISSION_SETTLE
    }

    private fun claimRequests() {
        val v = vision
        val l = layout
        val day = requestDayNow().first
        pauseBefore(SETTLE_DEFAULT)
        val opened = press(l.REQUEST_BTN, { see(it) == ForgeScreen.MAIN && (v.requestDot(it) || v.requestNew(it)) }, W_REQUEST_BTN,
            ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("request_btn"), took = { see(it) == ForgeScreen.REQUEST },
            tag = "request_not_open", allow = setOf("request"), skip = { see(it) == ForgeScreen.MAIN })
        if (opened == Press.LEFT) checkOtherScreen(ForgeScreen.REQUEST, "the Request popup", W_REQUEST_BTN, "request_not_open")
        if (opened == Press.GAVE_UP) trace { "Request button dot gone after an ignored tap: not opening now" }
        if (opened != Press.TOOK) return
        val img = settleRequest(l.REQUEST_DOT_BAND, mark = { v.requestCardDots(it).firstOrNull() })
        if (img == null) {
            look()
            checkOtherScreen(ForgeScreen.REQUEST, "the Request popup", W_REQUEST_BTN, "request_changed")
            return
        }
        val dots = v.requestCardDots(img)
        if (dots.isEmpty()) {
            when (requestAllComplete()) {
                null -> {
                    cool["request"] = now() + REQUEST_COOLDOWN
                    return
                }
                true -> requestDayDone(day)
                false -> {
                    val pause = minOf(REQUEST_COOLDOWN shl minOf(requestIdle, 8), REQUEST_COOLDOWN_MAX)
                    cool["request"] = now() + pause
                    requestIdle++
                    requestIdleAt = now()
                    log("log_forge_request_none", listOf(g(pause / 60_000.0)), Level.STEP)
                }
            }
            closePopup(ForgeScreen.REQUEST)
            return
        }
        val dx = dots[0]
        dotsGoneSince = null
        val claimed = press(l.requestCardTap(dx),
            { im -> requestOpen(im) && v.requestCardDots(im).firstOrNull()?.let { abs(it - dx) <= REQUEST_DOT_TOL } == true },
            W_REQUEST_CARD, ForgeScreen.REQUEST, ForgeLayout.SPREAD.getValue("request_card"), took = ::requestClaimed,
            tag = "request_card", skip = ::requestOpen, rest = ::napOnePoll)
        if (claimed == Press.LOST) return
        if (claimed == Press.NOT_TAPPED) {
            if (v.popup(lastImg!!) != ForgeScreen.REQUEST) return
            trace { "request dots moved before the tap: not claiming now" }
            cool["request"] = now() + REQUEST_COOLDOWN
            closePopup(ForgeScreen.REQUEST)
            return
        }
        if (claimed == Press.GAVE_UP) {
            val answer = waitAnswer(ForgeScreen.REQUEST, ::requestClaimed, rest = ::napOnePoll)
            if (answer == Answer.COVERED) throw hiddenTooLong(lastImg!!)
            if (answer != Answer.TOOK) {
                if (interrupted) return
                trace { "request dots changed after the ignored claim tap: not claiming now" }
                cool["request"] = now() + REQUEST_COOLDOWN
                closePopup(ForgeScreen.REQUEST)
                return
            }
        }
        if (see(lastImg!!) != ForgeScreen.REQUEST) {
            trace { "request popup left after the claim tap" }
            cool["request"] = now() + REQUEST_COOLDOWN
            return
        }
        stats.requests++
        requestIdle = 0
        log("log_forge_request", listOf(stats.requests.toString()), Level.BUY)
        emit()
        claimedNow = true
        val all = try { requestAllComplete() } finally { claimedNow = false }
        when (all) {
            null -> {
                cool["request"] = now() + REQUEST_COOLDOWN
                if (bannerOverRequest(lastImg!!)) closeRequestUnderBanner()
                return
            }
            true -> requestDayDone(day)
            false -> cool["request"] = now() + REQUEST_COOLDOWN
        }
        closePopup(ForgeScreen.REQUEST)
    }

    private fun napOnePoll() = nap(POLL_MS)

    private fun requestClaimed(img: Img): Boolean {
        val s = see(img)
        val dots = if (vision.requestTab(img)) vision.requestCardDots(img) else vision.requestDotsUnderBanner(img)
        val gone = s == ForgeScreen.REQUEST && dots.isEmpty()
        dotsGoneSince = lasting(dotsGoneSince, gone, frameAt)
        return (s != ForgeScreen.REQUEST && blindSince == null) || dotsGoneSince?.let { frameAt - it >= REQUEST_CONFIRM } == true
    }

    private fun requestDayNow(): Pair<String, Long> {
        val (date, reset) = ForgeServers.period(server, io.clock.wallMs())
        return Pair("$server|$date", reset)
    }

    private fun requestAllComplete(): Boolean? {
        val v = vision
        val l = layout
        val img = settleRequest(l.REQUEST_CARDS_REGION, v::requestLeftmostComplete) ?: return null
        if (v.requestCardDots(img).isNotEmpty() || !v.requestLeftmostComplete(img)) return false
        nap(REQUEST_CONFIRM)
        val again = waitRequestTab()
        if (!requestOpen(again)) return null
        val still = v.meanAbsDiff(v.smallGray(again, l.REQUEST_CARDS_REGION), v.smallGray(img, l.REQUEST_CARDS_REGION))
        return still <= ForgeLayout.PANEL_STILL && v.requestCardDots(again).isEmpty() && v.requestLeftmostComplete(again)
    }

    private fun requestDayDone(day: String) {
        if (requestDayNow().first != day) {
            trace { "daily reset while the Request popup was open: day not stored" }
            cool["request"] = now() + REQUEST_COOLDOWN
            return
        }
        dayStore.setRequestDay(day)
        requestsDoneToday()
    }

    private fun requestsDoneToday(): Boolean {
        val (mark, reset) = requestDayNow()
        if (dayStore.requestDay() != mark) return false
        if (doneTodayLogged != mark) {
            doneTodayLogged = mark
            val at = DateTimeFormatter.ofPattern("HH:mm", Locale.ROOT).format(Instant.ofEpochMilli(reset).atZone(zone))
            log("log_forge_request_done_today", listOf(at))
        }
        return true
    }

    private fun openUpgrade() {
        val v = vision
        pauseBefore(SETTLE_DEFAULT)
        val opened = press(layout.UPGRADE_BTN,
            { see(it) == ForgeScreen.MAIN && (v.upgradeBadge(it) || v.upgradeNew(it) || checkDue()) }, "Upgrade", ForgeScreen.MAIN,
            ForgeLayout.SPREAD.getValue("upgrade_btn"), took = { see(it) == ForgeScreen.UPGRADE }, tag = "upgrade_not_open")
        when (opened) {
            Press.LEFT -> checkOtherScreen(ForgeScreen.UPGRADE, "the Upgrade panel", "Upgrade", "upgrade_not_open")
            Press.GAVE_UP -> trace { "Upgrade arrow gone after an ignored tap: not opening now" }
            Press.TOOK -> upgradePass()
            else -> Unit
        }
    }

    private fun upgradePass() {
        val v = vision
        val verdictOn = afterLossChecks()
        val reads = mutableListOf<Boolean?>()
        var bought = 0
        var interrupted = false
        var moved = 0
        var ready: Img? = null
        var exhausted = true
        for (i in 0 until MAX_UPGRADE_TAPS) {
            var img: Img? = ready ?: settle(ForgeScreen.UPGRADE, layout.PANEL_REGION)
            ready = null
            if (img == null) return
            if (gracefulFlag) {
                interrupted = true
                exhausted = false
                break
            }
            var arrows = v.priceArrows(img)
            if (arrows.isEmpty()) {
                val later = waitFor(ARROW_LOOK) { see(it) != ForgeScreen.UPGRADE || v.priceArrows(it).isNotEmpty() }
                if (later != null && see(later) != ForgeScreen.UPGRADE) return
                if (later != null) {
                    img = later
                    arrows = v.priceArrows(later)
                }
            }
            arrows = arrows.filter { layout.priceTapInPanel(it.first) }
            if (arrows.isEmpty()) {
                if (verdictOn) {
                    panelRead(img!!, reads)
                    val again = look()
                    if (see(again) != ForgeScreen.UPGRADE) return
                    panelRead(again, reads)
                }
                exhausted = false
                break
            }
            val ax = arrows[0].first
            val before: Img = img!!
            val price = Pair(ax + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y)
            val spread = ForgeLayout.SPREAD.getValue("price")
            val pressed = click(price, { im ->
                see(im) == ForgeScreen.UPGRADE &&
                    (!v.cardChanged(before, im, ax) || v.priceArrows(im).any { abs(it.first - ax) <= 6 })
            }, W_UPGRADE_CARD, ForgeScreen.UPGRADE, spread,
                skip = { moved < UPGRADE_MOVED_RETRIES && see(it) == ForgeScreen.UPGRADE }, attempt = "1/$TAPS")
            if (pressed == null) {
                if (moved >= UPGRADE_MOVED_RETRIES && see(look()) == ForgeScreen.UPGRADE) {
                    throw fail(StopReason.FORGE_SCREEN_CHANGED, "screen_changed", null, listOf(W_UPGRADE_CARD))
                }
                moved++
                trace { "upgrade cards moved before the tap: looking again" }
                continue
            }
            moved = 0
            proveUpgrade(price, before, pressed, ax)
            bought++
            if (verdictOn) {
                verdict = UpgradeVerdict.DUE
                unsureChecks = 0
            }
            stats.upgrades++
            log("log_forge_upgraded", listOf(stats.upgrades.toString()), Level.BUY)
            emit()
            if (see(lastImg!!) != ForgeScreen.UPGRADE) return
            ready = lastImg
        }
        if (exhausted) log("log_forge_upgrade_cap", listOf(MAX_UPGRADE_TAPS.toString()), Level.WARN)
        if (bought == 0 && !interrupted) {
            cool["upgrade"] = now() + UPGRADE_COOLDOWN
            if (verdictOn) setVerdict(reads)
            else log("log_forge_upgrade_none", listOf(g(UPGRADE_COOLDOWN / 60_000.0)), Level.STEP)
        }
        closeUpgrade()
    }

    private fun proveUpgrade(price: Pair<Int, Int>, before: Img, pressed: Img, ax: Int) {
        val v = vision
        val otherCard = { im: Img -> v.cardChanged(before, im, ax) && v.cardChanged(pressed, im, ax) }
        val proven = { im: Img ->
            if (see(im) == ForgeScreen.UPGRADE && otherCard(im)) {
                val still = settle(ForgeScreen.UPGRADE, layout.PANEL_REGION)
                see(lastImg!!) in ForgeScreen.POPUPS || (still != null && otherCard(still))
            } else see(im) in ForgeScreen.POPUPS
        }
        val (answer, taps) = spendUntilProven(price, W_UPGRADE_CARD, ForgeScreen.UPGRADE, ForgeLayout.SPREAD.getValue("price"), proven,
            offered = { see(it) == ForgeScreen.UPGRADE && !v.cardChanged(before, it, ax) })
        val s = see(lastImg!!)
        trace {
            val proof = if (answer != Answer.TOOK) "not proven"
                else if (s == ForgeScreen.UPGRADE) "proven by=another card in its place" else "proven by=a popup"
            "upgrade $proof, screen=${idOf(s)}, taps=$taps"
        }
        trace.expectNoScreen()
        if (answer != Answer.TOOK) throw fail(StopReason.FORGE_UPGRADE_NO_CHANGE, "upgrade_no_change", null, listOf(taps.toString()))
    }

    private fun panelRead(img: Img, reads: MutableList<Boolean?>): Boolean? {
        val left = vision.upgradesLeft(img)
        reads.add(left)
        trace { "upgrade panel read r${reads.size}: $left" }
        if (left == true && (verdict == UpgradeVerdict.BOUGHT || verdict == UpgradeVerdict.UNSURE)) {
            verdict = UpgradeVerdict.PRICED
            unsureChecks = 0
        }
        return left
    }

    private fun setVerdict(reads: List<Boolean?>) {
        val stage: String
        val key: String
        var args = emptyList<String>()
        if (reads.any { it == true }) {
            verdict = UpgradeVerdict.PRICED
            unsureChecks = 0
            stage = "priced"
            key = "log_forge_upgrades_left"
        } else if (reads.size >= 2 && reads.all { it == false }) {
            verdict = UpgradeVerdict.BOUGHT
            unsureChecks = 0
            stage = "bought"
            key = "log_forge_upgrades_all_bought"
        } else {
            verdict = UpgradeVerdict.UNSURE
            unsureChecks++
            if (unsureChecks < UNSURE_FIGHT_AFTER) {
                stage = "unsure"
                key = "log_forge_upgrades_unsure"
                args = listOf(g(UPGRADE_COOLDOWN / 60_000.0))
            } else {
                stage = "unsure_fight"
                key = "log_forge_upgrades_unsure_fight"
            }
        }
        trace { "upgrade verdict $verdict (reads $reads, unsure $unsureChecks)" }
        if (stage != verdictLogged) {
            verdictLogged = stage
            log(key, args)
        }
    }

    private fun closeUpgrade(guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        if (guard != null && !guard(layout.UPGRADE_CLOSE)) return false
        pauseBefore(SETTLE_DEFAULT)
        val closed = press(layout.UPGRADE_CLOSE, { see(it) == ForgeScreen.UPGRADE }, W_CLOSE_UPGRADE, ForgeScreen.UPGRADE,
            ForgeLayout.SPREAD.getValue("close_upgrade"),
            took = { see(it).let { s -> s == ForgeScreen.MAIN || s in ForgeScreen.POPUPS } }, tag = "upgrade_not_closed")
        if (closed == Press.LEFT) checkOtherScreen(ForgeScreen.MAIN, "the forge", W_CLOSE_UPGRADE, "upgrade_not_closed")
        return closed != Press.NOT_TAPPED
    }

    private fun lockLayout(first: Img): Img {
        var deadline = gameTime() + LOCK_WAIT
        var img = first
        var traced = false
        var logged = false
        var closes = 0
        var runSince: Long? = null
        val refused = HashSet<ForgeScreen>()
        while (true) {
            val fighting = runSince != null && layout.provisional && vision.screen(img) == ForgeScreen.CHALLENGE_RUN
            when (val r = if (fighting) ForgeLock.NotForge("a Challenge is running") else vision.lock(img)) {
                is ForgeLock.Locked -> {
                    trace { "layout ${r.layout}" }
                    return img
                }
                is ForgeLock.Unsupported -> {
                    trace { "lock: unsupported ${r.detail}" }
                    throw fail(StopReason.UNSUPPORTED_SCREEN, "unsupported", img)
                }
                is ForgeLock.NotForge -> {
                    if (gracefulFlag) throw StopRequested()
                    if (!traced) {
                        traced = true
                        trace { "lock: ${r.detail}" }
                    }
                    val s = see(img)
                    if (s == ForgeScreen.CONNECTION) {
                        img = grab()
                        if (vision.screen(img) == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
                        continue
                    }
                    forgetOldScreens(s)
                    if (s in ForgeScreen.RUNNING) {
                        val t = gameTime()
                        val since = runSince ?: t.also {
                            runSince = it
                            trace { "lock: a Challenge is running, waiting for its result" }
                        }
                        waitForFightEnd(since, t, img)
                        deadline = max(t + LOCK_WAIT, graceUntil)
                        nap(LOOP_SLEEP)
                        img = grab()
                        continue
                    }
                    runSince = null
                    if (closes < LOCK_CLOSES && closeBeforeLock(s, refused)) {
                        closes++
                        deadline = max(gameTime() + LOCK_WAIT, graceUntil)
                        img = grab()
                        continue
                    }
                    if (!logged) {
                        logged = true
                        log("wait_forge_main", level = Level.WARN)
                    }
                    if (gameTime() > deadline) {
                        throw fail(StopReason.FORGE_NOT_FORGE, "not_forge", img)
                    }
                    nap(LOCK_RETRY)
                    img = grab()
                }
            }
        }
    }

    private fun closeBeforeLock(s: ForgeScreen?, refused: MutableSet<ForgeScreen>): Boolean {
        val l = layout
        if (s == null || !l.provisional) return false
        val safe = { p: Pair<Int, Int>, spread: String ->
            l.tapBoxSafe(p, ForgeLayout.SPREAD.getValue(spread), s).also {
                if (!it && refused.add(s)) trace { "lock: ${s.id} not closed, tap $p not proven safe on $l" }
            }
        }
        return closeNow(s, safe)
    }

    private fun closeNow(s: ForgeScreen, safe: (Pair<Int, Int>, String) -> Boolean): Boolean {
        return when (s) {
            in ForgeScreen.POPUPS -> {
                val closed = stats.popupsClosed
                closePopup(s) { safe(it, "tap_close") }
                stats.popupsClosed > closed
            }
            in ForgeScreen.RESULTS ->
                challengeResult(s) { safe(it, if (s == ForgeScreen.CHALLENGE_SUCCESS) "confirm_btn" else "back_btn") }
            ForgeScreen.UPGRADE -> closeUpgrade { safe(it, "close_upgrade") }
            else -> false
        }
    }

    private fun jobsText(): String {
        val c = settings
        val keys = buildList {
            if (c.sell) add("sell")
            if (c.upgrade) add("upgrade")
            if (c.challenge) add("challenge")
            if (c.fever) add("fever")
            if (c.missions) add("missions")
            if (c.requests) add("requests")
        }
        return if (keys.isEmpty()) "@log_forge_job_none" else keys.joinToString(", ") { "@log_forge_job_$it" }
    }

    private fun retryConfirm() {
        val v = vision
        val lit = { im: Img -> v.retryConfirm(im) == RetryAsk.LIT }
        val pressed = press(layout.RETRY_CONFIRM_BTN, lit, "Confirm", ForgeScreen.COVERED, ForgeLayout.SPREAD.getValue("retry_confirm"),
            took = { v.retryConfirm(it) == null }, tag = "retry_confirm", shown = { v.retryConfirm(it) != null }, skip = { !lit(it) },
            popup = true)
        if (pressed != Press.TOOK && pressed != Press.GAVE_UP) return
        challengeStarted(logIt = false)
        retryUntil = challengeStartUntil
        log("log_forge_retry_confirm", level = Level.STEP)
    }

    private fun totals(): List<Int> =
        listOf(stats.sold, stats.upgrades, stats.fevers, stats.challenges, stats.challengeFails, stats.missions, stats.requests)

    private fun timeUp(): Boolean =
        settings.maxMinutes > 0 && stats.elapsedMs(io.clock) >= settings.maxMinutes * 60_000.0

    private fun loop(start: Img) {
        val v = vision
        var opening = start
        while (see(opening) == ForgeScreen.COVERED && closeWordsSince != null) {
            nap(LOOP_SLEEP)
            opening = grab()
        }
        if (see(opening) !in START_SCREENS) throw fail(StopReason.FORGE_NOT_FORGE, "not_forge", opening)
        log("log_forge_begin", listOf(jobsText(), g(settings.checkEverySec)))
        if (settings.maxMinutes > 0) log("log_forge_time_limit", listOf(g(settings.maxMinutes)))
        emit()
        while (true) {
            try {
                play()
            } catch (e: ConnectionLost) {
                continue
            }
        }
    }

    private fun play() {
        val v = vision
        var idleLogged = false
        var runSince: Long? = null
        while (true) {
            val img = look()
            val s = see(img)
            stats.screen = idOf(s)
            if (gracefulFlag && s !in ForgeScreen.POPUPS && s !in ForgeScreen.RESULTS && s != ForgeScreen.UPGRADE) {
                throw StopRequested()
            }
            if (s !in ForgeScreen.RUNNING) runSince = null
            forgetOldScreens(s)
            if (s in ForgeScreen.RUNNING || s in ForgeScreen.RESULTS) {
                challengeStartUntil = 0L
                challengeUnanswered = false
                ignoredChallenges = 0
            }
            if (challengeStartUntil != 0L && gameTime() >= challengeStartUntil) {
                trace { "the Challenge screen did not show within ${CHALLENGE_WAIT}ms after the press" }
                challengeStartUntil = 0L
            }
            if (s == ForgeScreen.CHALLENGE) {
                if (challengeUnanswered) ignoredChallenges++
                challengeUnanswered = false
                if (ignoredChallenges >= TAPS && challengeStartUntil == 0L) {
                    throw fail(StopReason.FORGE_NO_EFFECT, "challenge", img, listOf("Challenge", TAPS.toString()))
                }
            }
            if (challengeStartUntil != 0L && (s == ForgeScreen.MAIN || s in ForgeScreen.POPUPS || s == ForgeScreen.UPGRADE)) {
                idleLogged = false
                nap(LOOP_SLEEP)
                continue
            }
            when {
                s in ForgeScreen.RESULTS -> {
                    idleLogged = false
                    retryUntil = 0L
                    afterRetry = false
                    challengeResult(s!!)
                }
                s in ForgeScreen.RUNNING -> {
                    idleLogged = false
                    val at = frameAt - lostMs
                    waitForFightEnd(runSince ?: at.also { runSince = it }, at, img)
                    nap(CHALLENGE_SLEEP)
                }
                s in ForgeScreen.POPUPS -> {
                    idleLogged = false
                    closePopup(s!!)
                    if (s == ForgeScreen.LEVELUP && afterLoss) {
                        verdict = UpgradeVerdict.DUE
                        unsureChecks = 0
                    }
                }
                s == ForgeScreen.UPGRADE -> {
                    idleLogged = false
                    if (settings.upgrade) upgradePass() else closeUpgrade()
                }
                s == ForgeScreen.MAIN -> {
                    if (afterRetry) {
                        throw fail(StopReason.FORGE_UNEXPECTED, "after_retry", img, listOf("Retry", scr(ForgeScreen.MAIN)))
                    }
                    if (timeUp()) throw Finished()
                    val tAct = now()
                    if (tAct >= activityAtMs && (v.storageFull(img) || v.storageCount(img) != null)) {
                        activityAtMs = tAct + ACTIVITY_EVERY
                        runCatching { onActivity() }
                    }
                    val job = nextJob(img)
                    if (job != Job.WAIT_RESTED) {
                        tiredAt?.let { trace { "waited ${RunTrace.seconds(frameAt - it)} s for Artena to rest" } }
                        tiredAt = null
                    }
                    if (job != null) {
                        idleLogged = false
                        doJob(job)
                        continue
                    }
                    if (!idleLogged) {
                        val totals = totals()
                        log("log_forge_idle", listOf(g(settings.checkEverySec)), if (totals == idleTotals) Level.STEP else Level.INFO)
                        idleTotals = totals
                        idleLogged = true
                    }
                    val every = (settings.checkEverySec * 1000).toLong()
                    idle(if (settings.missions && cooling("mission")) min(every, cool.getValue("mission") - now()) else every)
                }
                else -> {
                    if (!io.gate.gameOnTop()) continue
                    val ask = if (gameTime() < retryUntil) v.retryConfirm(img) else null
                    if (ask != null) {
                        forgetWaits()
                        countedResult = null
                    }
                    if (ask == RetryAsk.LIT) {
                        retryConfirm()
                        continue
                    }
                    stopWaiting(img)
                    nap(LOOP_SLEEP)
                }
            }
        }
    }

    fun run(): StopReason {
        stats.startMs = now()
        var reason = StopReason.USER
        var args: List<String> = emptyList()
        var unexpected: Exception? = null
        try {
            lastTouchSeen = io.touch.lastUserTouchMs()
            val first = grab()
            if (io.frames.geometry == null) throw BotError(StopReason.TAP_FAILED)
            loop(lockLayout(first))
        } catch (e: Finished) {
            reason = StopReason.FORGE_TIME_UP
            args = listOf(g(settings.maxMinutes))
        } catch (e: StopRequested) {
            reason = StopReason.USER
            args = emptyList()
        } catch (e: BotError) {
            reason = e.reason
            args = e.args
            stopDiagPath = e.diagPath
            failed = e.reason.isError
        } catch (e: Exception) {
            reason = StopReason.UNEXPECTED
            args = listOf(FeedbackCore.withoutFolders(e.toString()))
            failed = true
            unexpected = e
        }
        if (failed) trace.stop(reason.key, stopCause + waitsText())
        if (failed && reason != StopReason.A11Y_DISCONNECTED) io.diag.dumpRecent("error")
        stats.endMs = now()
        stopArgs = args
        log(reason.key, args, if (failed) Level.ERROR else Level.DONE)
        emit()
        unexpected?.let { runCatching { onError(it) } }
        return reason
    }

    private fun scr(s: ForgeScreen?): String = "@" + ForgeScreen.keyOf(s)

    companion object {
        const val SETTLE_DEFAULT = 150L
        /** The game ignores a tap made right after the storage closes (measured: 0.35 s after the forge showed again). */
        const val SALE_SETTLE = 1_000L
        const val TIRED_RECHECK = 500L
        const val FEVER_TIRED_MISSES = 3
        const val FEVER_SETTLE = 1_000L
        const val POPUP_SETTLE = 500L
        const val TAPS = 3
        const val ANSWER_WAIT = 3_000L
        const val COVERED_WAIT = 15_000L
        const val STILL_WAIT = 30_000L
        const val UNKNOWN_WAIT = 60_000L
        const val CONNECTION_WAIT = 60_000L
        const val CONNECTION_TAP_EVERY = 5_000L
        const val LOSS_REST = 1_000L
        const val POPUP_AWAY = 1_000L
        const val CLOSE_WORDS = 1_000L
        const val LOOK_AGAIN = 2_000L
        val RESULT_BUTTONS = Rect(377, 358, 587, 428)
        const val PANEL_HOLD = 600L
        const val PANEL_MAX_WAIT = 5_000L
        const val MAX_UPGRADE_TAPS = 100
        const val UPGRADE_MOVED_RETRIES = 3
        const val CHALLENGE_WAIT = 30_000L
        const val CHALLENGE_RUN_MAX = 40_000L
        const val CHALLENGE_RETRY = 60_000L
        const val MISSION_LOOK = 300L
        const val MISSION_PULSE = 2_000L
        const val MISSION_SETTLE = 3_300L
        const val ARROW_LOOK = 800L
        const val UPGRADE_COOLDOWN = 120_000L
        const val CHALLENGE_COOLDOWN = 300_000L
        const val LOSS_STREAK_MAX = 10
        const val UNSURE_FIGHT_AFTER = 2
        const val REQUEST_COOLDOWN = 300_000L
        const val REQUEST_COOLDOWN_MAX = 1_800_000L
        const val REQUEST_CONFIRM = 500L
        const val REQUEST_DOT_TOL = 6
        const val LOOP_SLEEP = 300L
        const val CHALLENGE_SLEEP = 800L
        const val ACTIVITY_EVERY = io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore.RETRY_COOLDOWN_MS
        const val POPUP_PLACE_WAIT = 1_000L
        const val POLL_MS = 100L
        private val I18N_PREFIX = Regex("^@log_forge_(what|zone|scr)_")
        const val UNREAD_LOG = 2_000L
        const val GAME_BACK_SETTLE = 1_000L
        const val GATE_POLL = 200L
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L
        const val IDLE_SLICE = 200L
        const val WAIT_SLICE = 100L
        const val LOCK_WAIT = 10_000L
        const val LOCK_RETRY = 300L
        const val LOCK_CLOSES = 5
        const val POINTER_STILL = 1_000L
        const val POINTER_TIMEOUT = 10_000L
        const val POINTER_POLL = 50L
        const val GRAB_TIMEOUT = 15_000L
        const val GRAB_RETRY = 300L

        val START_SCREENS: Set<ForgeScreen> = setOf(ForgeScreen.MAIN, ForgeScreen.UPGRADE) + ForgeScreen.RUNNING +
            ForgeScreen.POPUPS + ForgeScreen.RESULTS

        const val W_STORAGE = "@log_forge_what_storage"
        const val W_CHALLENGE_POPUP = "@log_forge_what_challenge_popup"
        const val W_UPGRADE_CARD = "@log_forge_what_upgrade_card"
        const val W_CLOSE_UPGRADE = "@log_forge_what_close_upgrade"
        const val W_MISSION = "@log_forge_what_mission"
        const val W_REQUEST_BTN = "@log_forge_zone_request"
        const val W_REQUEST_CARD = "@log_forge_what_request_card"

        fun g(v: Double): String {
            if (v == Math.floor(v) && abs(v) < 1e15) return v.toLong().toString()
            return BigDecimal(v).round(java.math.MathContext(6)).stripTrailingZeros().toPlainString()
        }

        internal fun f1(v: Double): String = String.format(Locale.ROOT, "%.1f", v)
        internal fun f0(v: Double): String = String.format(Locale.ROOT, "%.0f", v)
    }
}
