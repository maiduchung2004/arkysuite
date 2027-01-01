package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.RunTrace
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.random.Random

internal class LookTimes {
    private class Part {
        private var looks = 0
        private var grabSum = 0L
        private var grabMax = 0L
        private var lookSum = 0L
        private var lookMax = 0L

        fun add(grabMs: Long, lookMs: Long) {
            looks++
            grabSum += grabMs
            grabMax = max(grabMax, grabMs)
            lookSum += lookMs
            lookMax = max(lookMax, lookMs)
        }

        private fun ms(sum: Long, highest: Long) = String.format(Locale.US, "avg %.1f max %d ms", sum.toDouble() / looks, highest)

        fun text(): String = if (looks == 0) "0" else "$looks, grab ${ms(grabSum, grabMax)}, look ${ms(lookSum, lookMax)}"
    }

    private val battle = Part()
    private val other = Part()
    private var picture: Img? = null
    private var part = other
    private var grabMs = 0L
    private var lookMs = 0L

    fun add(img: Img, inBattle: Boolean, grabMs: Long, lookMs: Long) {
        if (img !== picture) {
            close()
            picture = img
            part = if (inBattle) battle else other
            this.grabMs = grabMs
        }
        this.lookMs += lookMs
    }

    private fun close() {
        if (picture != null) part.add(grabMs, lookMs)
        picture = null
        lookMs = 0L
    }

    fun summary(): String {
        close()
        return "looks in battle ${battle.text()}; other ${other.text()}"
    }
}

class BattleBot(
    io: BotIO,
    private val settings: BattleSettings = BattleSettings(),
    private val onStats: (BattleStats) -> Unit = {},
    private val vision: BattleVision = RealBattleVision(BattleAssets.shared),
    private val random: Random = Random.Default,
    private val onActivity: () -> Unit = {},
    private val onError: (Throwable) -> Unit = {},
) : RunWaits(io, WaitTexts("wait_battle_game", "log_battle_game_back", "log_battle_stop_requested")) {
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set

    private var runsDone = 0
    private var leifUsed = 0
    private var screenAt = 0L
    override var lossSince: Long? = null
    private var popup: SeenPopup? = null
    private var popupTappedAt = -POPUP_BLINK
    private var lastScreen: Any? = "start"
    private var reconnectedAt: Long? = null
    private var inBattle = false
    private var purchaseUnproven = false
    private var stopCause = ""
    private var battleAutoLogged: Boolean? = null
    private val lookTimes = LookTimes()
    /** Skip was tapped and its question has not been answered. */
    private var skipTapped = false
    private var lastTapResult = TapResult.NOT_SENT

    private class Finished(val reason: StopReason) : Exception(reason.key)

    private class PopupLeft : Exception("popup left")

    private class SeenPopup(val at: Pair<Int, Int>, val since: Long, val from: Long, var seen: Long)

    private enum class Cutscene { NOT_SEEN, STAYS, SKIPPED }

    private enum class BuyAnswer { PROVEN, STILL_OFFERED, NOT_PROVEN }

    private fun emit() = onStats(BattleStats(runs = runsDone, leif = leifUsed))

    private fun pauseBefore(baseMs: Long) {
        val ms = TapPlan.toolDelayMs(random, settings.tapDelay, baseMs)
        if (ms > 0L) nap(ms)
    }

    private fun settle(state: BattleScreen) =
        pauseBefore(max(SETTLE_DEFAULT, (SETTLE_MS[state] ?: SETTLE_SEEN) - (gameTime() - screenAt)))

    private fun holdMs(): Long = TapPlan.toolHoldMs(random, settings.tapDelay)

    private fun fail(reason: StopReason, tag: String, img: Img?, seen: String = ""): BotError {
        stopCause = "cause=$tag $seen"
        return BotError(reason, emptyList(), io.diag.save(img ?: lastImg, tag))
    }

    private fun secondsSince(ms: Long, at: Long = gameTime()): String = RunTrace.seconds(at - ms)

    override fun isGame(img: Img): Boolean = vision.gameVisible(img)

    override fun connectionLost(img: Img, seconds: String): BotError =
        fail(StopReason.BATTLE_CONNECTION, "connection", img, "lost for $seconds s")

    override fun noEffect(what: String, taps: Int): BotError = fail(StopReason.BATTLE_FAILED, "no_effect", lastImg, "$what taps=$taps")

    override fun onSpinner() {
        if (gracefulFlag && !purchaseUnproven) throw StopRequested()
    }

    private fun idOf(s: BattleScreen?): String = s?.id ?: RunTrace.UNKNOWN

    private inline fun <T> timed(img: Img, judge: () -> T): T {
        val since = now()
        return judge().also { lookTimes.add(img, inBattle, lastGrabMs, now() - since) }
    }

    private fun screen(img: Img): BattleScreen? = timed(img) { vision.screen(img) }

    private fun isScreen(img: Img, state: BattleScreen): Boolean = timed(img) { vision.isScreen(img, state) }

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

    private fun click(
        point: Pair<Int, Int>,
        check: (Img) -> Boolean,
        what: String,
        stopBeforeTap: Boolean = false,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        attempt: String? = null,
        refusal: () -> String = { RunTrace.NOT_ALLOWED },
        holdUntil: (() -> Boolean)? = null,
    ): Boolean = clickFound(what, stopBeforeTap, spread, attempt, refusal, holdUntil) { im -> point.takeIf { check(im) } }

    /** [holdUntil]: the finger stays down for [CUTSCENE_HOLD] or until this is true, instead of a tap. */
    private fun clickFound(
        what: String,
        stopBeforeTap: Boolean = false,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        attempt: String? = null,
        refusal: () -> String = { RunTrace.NOT_ALLOWED },
        holdUntil: (() -> Boolean)? = null,
        find: (Img) -> Pair<Int, Int>?,
    ): Boolean {
        var notSent = 0
        while (true) {
            waitPointer()
            val at = find(picture())
            if (at == null) {
                if (!io.gate.gameOnTop()) continue
                trace.heldBack(what, refusal())
                return false
            }
            if (mayStillAnswer(what)) continue
            var bx = at.first.toDouble()
            var by = at.second.toDouble()
            if (settings.tapOffset) {
                bx += TapPlan.offset(random, spread.first.toDouble(), true)
                by += TapPlan.offset(random, spread.second.toDouble(), true)
            }
            checkStop()
            if (stopBeforeTap && gracefulFlag) throw StopRequested()
            if (touchBusy()) continue
            val hold = if (holdUntil == null) holdMs() else CUTSCENE_HOLD
            val (dx, dy) = toDevice(bx, by)
            val start = now()
            val r = when {
                !io.gate.gameOnTop() -> TapResult.NOT_SENT
                holdUntil == null -> io.tapper.tap(dx, dy, hold)
                else -> io.tapper.hold(dx, dy, hold, holdUntil)
            }
            trace.tap(what, bx, by, Pair(dx, dy), pictureMs, start, hold, r, attempt)
            lastTapResult = r
            if (r != TapResult.NOT_SENT) {
                if (what != RECONNECT) noteTap(what)
                return true
            }
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    private fun waitFor(timeoutMs: Long, intervalMs: Long = POLL_MS, cond: (Img) -> Boolean): Img? {
        val since = gameTime()
        while (true) {
            val img = picture()
            if (cond(img)) return img
            if (unanswered(since) > timeoutMs) return null
            nap(intervalMs - lastGrabMs)
        }
    }

    private fun leftState(state: BattleScreen): Boolean = hasGone(state).also { if (it) lastScreen = "left" }

    private fun hasGone(state: BattleScreen): Boolean {
        val holdMs = GONE_HOLD_MS[state] ?: GONE_HOLD
        val tappedAt = gameTime()
        nap(80L)
        var since: Long? = null
        while (unanswered(tappedAt) < ANSWER_WAIT) {
            val im = picture()
            if (isScreen(im, state)) {
                since = null
                nap(50L)
                continue
            }
            val s = screen(im)
            if (s == state) {
                since = null
            } else if (s != null) {
                trace.screen(s.id)
                return true
            } else {
                if (since == null) since = gameTime()
                if (gameTime() - since >= holdMs) {
                    trace.screen(RunTrace.UNKNOWN)
                    return true
                }
            }
            nap(50L)
        }
        return since != null
    }

    /** False if no tap was sent. */
    private fun act(
        point: Pair<Int, Int>,
        state: BattleScreen,
        what: String,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        allowed: (Img) -> Boolean = { true },
    ): Boolean {
        val isState = { im: Img -> isScreen(im, state) && allowed(im) }
        settle(state)
        for (tap in 1..TAPS) {
            if (tap > 1) pauseBefore(0L)
            val startsRun = state in BETWEEN_BATTLE_SCREENS || state == BattleScreen.STORY_TEAM
            if (!click(point, isState, what, stopBeforeTap = startsRun, spread = spread, attempt = "$tap/$TAPS")) {
                return tap > 1
            }
            if (leftState(state)) return true
            trace.noAnswer(what, ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "stuck_${state.id}", picture())
    }

    private fun passClear(img: Img) {
        val l = BattleLayout.forWidth(img.width)
        val isClear = { im: Img -> isScreen(im, BattleScreen.CLEAR) }
        val clearPt = l.ptC(BattleLayout.CLEAR_TAP)
        if (waitFor(CLEAR_FIRST) { !isClear(it) } != null) return
        for (tap in 1..TAPS) {
            pauseBefore(0L)
            val isSent = click(clearPt, isClear, "Clear", attempt = "$tap/$TAPS")
            if (waitFor(ANSWER_WAIT) { !isClear(it) } != null) return
            if (isSent) trace.noAnswer("Clear", ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "clear_stuck", picture())
    }

    /** A video without any button. The game shows how to skip it only after the first or second touch, so at most [TAPS] short
     *  taps go to a spot that holds no button; without that answer nothing is held. */
    private fun skipCutscene(img: Img): Cutscene {
        val l = BattleLayout.forWidth(img.width)
        trace { "moving picture without a button: trying the touch that skips a cutscene" }
        var seen: Img? = null
        for (tap in 1..TAPS) {
            pauseBefore(0L)
            if (!click(l.ptC(BattleLayout.CUTSCENE_TAP), ::hasNoButton, "cutscene", spread = BattleLayout.CUTSCENE_TAP_SPREAD,
                    attempt = "$tap/$TAPS")) return Cutscene.NOT_SEEN
            seen = waitFor(CUTSCENE_MARK_WAIT) { vision.cutsceneMarks(it).isShown || !hasNoButton(it) }
            if (seen != null) break
            trace.noAnswer("cutscene", CUTSCENE_MARK_WAIT, "$tap/$TAPS")
        }
        val marks = seen?.let(vision::cutsceneMarks)?.takeIf { it.isShown } ?: return Cutscene.NOT_SEEN
        trace {
            String.format(Locale.US, "cutscene marks hint=%.2f ring=%.2f limit=%.2f", marks.hint, marks.ring, BattleLayout.CUTSCENE_THRESHOLD)
        }
        for (nth in 1..TAPS) {
            if (holdCutscene(l.ptC(BattleLayout.CUTSCENE_PRESS), "$nth/$TAPS")) return Cutscene.SKIPPED
        }
        return Cutscene.STAYS
    }

    private fun hasNoButton(img: Img): Boolean = screen(img) == null && !vision.battleHud(img)

    /** True when the video is gone. While the finger is down nothing may wait, so [picture] is not used. A touch of the player
     *  cancels the press; the touch watch sees nothing of it. The player may now hold the screen too, and a new press would cut
     *  that off, so the next one waits as long as a whole hold takes. */
    private fun holdCutscene(point: Pair<Int, Int>, attempt: String): Boolean {
        var ring = 0.0
        var isGone = false
        var looked: Img? = null
        fun isOver(): Boolean {
            if (nowFlag || !io.gate.gameOnTop()) return true
            val img = io.frames.grab()
            if (img == null) {
                isGone = isGone || ring >= BattleLayout.CUTSCENE_THRESHOLD
                return false
            }
            if (img === looked) return false
            looked = img
            ring = max(ring, vision.cutsceneMarks(img).ring)
            return !hasNoButton(img)
        }
        if (!click(point, ::hasNoButton, "cutscene hold", spread = Pair(0, 0), attempt = attempt, holdUntil = ::isOver)) return true
        trace { String.format(Locale.US, "cutscene hold try %s ring=%.2f limit=%.2f", attempt, ring, BattleLayout.CUTSCENE_THRESHOLD) }
        val playersHold = if (lastTapResult == TapResult.CANCELLED) CUTSCENE_HOLD else 0L
        return waitFor(playersHold + ANSWER_WAIT) { !hasNoButton(it) } != null || isGone
    }

    /** Talk without a Skip button: one touch shows the next line or ends it. False if nothing was tapped. */
    private fun nextLine(): Boolean {
        val isWaiting = { im: Img -> screen(im) == null && vision.talkArrow(im) != null }
        var line = BooleanArray(0)
        val isAnswered = { im: Img ->
            !isWaiting(im) || vision.talkLine(im).let { now -> now.indices.count { now[it] != line[it] } } >= BattleLayout.TALK_LINE_CHANGED_PX
        }
        for (tap in 1..TAPS) {
            pauseBefore(if (tap == 1) SETTLE_SEEN else 0L)
            val isSent = clickFound("dialogue", spread = BattleLayout.TALK_SPREAD, attempt = "$tap/$TAPS") { im ->
                if (!isWaiting(im)) return@clickFound null
                line = vision.talkLine(im)
                BattleLayout.forWidth(im.width).ptC(BattleLayout.TALK_TAP)
            }
            if (!isSent) return tap > 1
            if (waitFor(ANSWER_WAIT, cond = isAnswered) != null) return true
            trace.noAnswer("dialogue", ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "stuck_talk", picture())
    }

    private fun popupPoint(img: Img): Pair<Int, Int>? =
        if (isScreen(img, BattleScreen.TAP_CLOSE)) vision.tapClosePoint(img) else null

    private fun isAt(a: Pair<Int, Int>, b: Pair<Int, Int>): Boolean =
        abs(a.first - b.first) <= POPUP_MOVED && abs(a.second - b.second) <= POPUP_MOVED

    private fun popupSettles(first: Img): Boolean {
        var img = first
        while (true) {
            val at = popupPoint(img)
            if (at == null) {
                if (gameTime() - popupTappedAt < POPUP_BLINK) popup = null
                return false
            }
            val before = popup?.takeIf { gameTime() - it.seen <= POPUP_BLINK }
            val seen = before?.takeIf { isAt(it.at, at) }
                ?: SeenPopup(at, since = gameTime(), from = before?.from ?: gameTime(), seen = gameTime()).also { popup = it }
            seen.seen = gameTime()
            if (gameTime() - seen.since >= SETTLE_POPUP - SETTLE_DEFAULT || gameTime() - seen.from >= ANSWER_WAIT) break
            nap(POLL_MS - lastGrabMs)
            img = picture()
        }
        pauseBefore(SETTLE_DEFAULT)
        return true
    }

    private fun closePopups(first: Img) {
        if (!popupSettles(first)) return
        for (tap in 1..TAPS) {
            if (tap > 1) pauseBefore(SETTLE_DEFAULT)
            var tapped: Pair<Int, Int>? = null
            val isSent = clickFound("Tap to close", attempt = "$tap/$TAPS") { im -> popupPoint(im).also { tapped = it } }
            popup = null
            if (!isSent) return
            popupTappedAt = gameTime()
            val closed = waitFor(ANSWER_WAIT) { im -> popupPoint(im)?.let { !isAt(it, tapped ?: it) } ?: true }
            if (closed != null) {
                log("log_battle_popup_closed", level = Level.STEP)
                return
            }
            trace.noAnswer("Tap to close", ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "popup_stuck", picture())
    }

    private fun lastPopupState(): BattleScreen? = lastImg?.let { vision.energyPopupState(it) }

    private fun popupClickRefused(): Exception =
        if (lastPopupState() == BattleScreen.ENERGY_POPUP) fail(StopReason.BATTLE_UNKNOWN, "screen_changed", lastImg) else PopupLeft()

    private fun clickInPopup(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, done: (Img) -> Boolean): Boolean {
        for (tap in 1..TAPS) {
            pauseBefore(0L)
            if (!click(point, check, what, attempt = "$tap/$TAPS")) {
                if (lastImg?.let(done) == true) return true
                if (tap == 1 || lastPopupState() != BattleScreen.COVERED) throw popupClickRefused()
            }
            if (waitFor(ANSWER_WAIT, cond = done) != null) {
                trace.took(what, "$tap/$TAPS")
                return true
            }
            trace.noAnswer(what, ANSWER_WAIT, "$tap/$TAPS")
        }
        return false
    }

    private fun reconnect(img: Img): Boolean {
        if (reconnectedAt?.let { lossTime() - it < CONNECTION_TAP_EVERY } == true) return true
        val point = BattleLayout.forWidth(img.width).ptC(BattleLayout.CONNECTION_TAP)
        pauseBefore(0L)
        if (!click(point, vision::isConnectionError, RECONNECT)) return false
        reconnectedAt = lossTime()
        lossSince = lossSince ?: lossTime()
        return true
    }

    private fun waitForPurchase(isOffered: (Img) -> Boolean): BuyAnswer {
        val tappedAt = gameTime()
        var offeredSince: Long? = tappedAt
        while (true) {
            val img = picture()
            val s = screen(img)
            trace.screen(idOf(s))
            if (s in BETWEEN_BATTLE_SCREENS) return BuyAnswer.PROVEN
            val at = gameTime()
            val offered = s == BattleScreen.ENERGY_POPUP && isOffered(img)
            offeredSince = if (offered) offeredSince ?: at else null
            if (offeredSince != null && unanswered(offeredSince, at) >= ANSWER_WAIT) return BuyAnswer.STILL_OFFERED
            if (at - tappedAt >= UNKNOWN_WAIT) {
                trace {
                    "Buy: not proven after ${RunTrace.seconds(at - tappedAt)} s, screen=${idOf(s)}" +
                        if (s == BattleScreen.ENERGY_POPUP) ", the Leif number or the choice changed: ${vision.energyPopup(img)}" else ""
                }
                return BuyAnswer.NOT_PROVEN
            }
            if (s == BattleScreen.CONNECTION) reconnect(img)
            nap(POLL_MS - lastGrabMs)
        }
    }

    private fun buyUntilProven(point: Pair<Int, Int>, isOffered: (Img) -> Boolean): Boolean {
        pauseBefore(0L)
        if (!click(point, isOffered, "Buy", stopBeforeTap = true, attempt = "1/$TAPS")) throw popupClickRefused()
        purchaseUnproven = true
        for (next in 2..TAPS + 1) {
            val answer = waitForPurchase(isOffered)
            purchaseUnproven = answer != BuyAnswer.PROVEN
            if (answer != BuyAnswer.STILL_OFFERED) return !purchaseUnproven
            trace.noAnswer("Buy", ANSWER_WAIT, "${next - 1}/$TAPS")
            if (next > TAPS || gracefulFlag || timeUp()) return false
            pauseBefore(0L)
            click(point, { im -> !gracefulFlag && !timeUp() && isOffered(im) }, "Buy", attempt = "$next/$TAPS",
                refusal = { if (gracefulFlag || timeUp()) RunTrace.STOPPED else RunTrace.NOT_ALLOWED })
        }
        return false
    }

    private fun leifLimitReached(): Boolean = settings.maxLeif > 0 && leifUsed >= settings.maxLeif

    private fun handleEnergyPopup() {
        settle(BattleScreen.ENERGY_POPUP)
        val img = picture()
        val l = BattleLayout.forWidth(img.width)
        val isPopup = { im: Img -> vision.energyPopupState(im) == BattleScreen.ENERGY_POPUP }
        val isGone = { im: Img -> vision.energyPopupState(im) == null }
        if (!isPopup(img)) return
        if (gracefulFlag) throw StopRequested()
        val cancelPt = l.ptC(BattleLayout.PE_CANCEL)
        val leifPt = l.ptC(BattleLayout.PE_LEIF_OPTION)
        val buyPt = l.ptC(BattleLayout.PE_BUY)
        val allowed = settings.buyLeif && !leifLimitReached()
        if (!allowed) {
            clickInPopup(cancelPt, isPopup, "Cancel", isGone)
            throw Finished(StopReason.BATTLE_ENERGY)
        }
        val info = vision.energyPopup(img)
        if (!info.layoutOk) {
            clickInPopup(cancelPt, isPopup, "Cancel", isGone)
            throw fail(StopReason.BATTLE_FAILED, "energy_popup_layout", img, "$info")
        }
        val isRight = { im: Img -> isPopup(im) && vision.energyPopup(im).layoutOk }
        val isSelected = { im: Img -> isPopup(im) && vision.energyPopup(im).leifSelected }
        if (!info.leifSelected && !clickInPopup(leifPt, isRight, "Leif", isSelected)) {
            val unmarked = lastImg
            clickInPopup(cancelPt, isPopup, "Cancel", isGone)
            trace { "Leif not selected: ${unmarked?.let(vision::energyPopup)} limit=${BattleLayout.BORDER_ON}" }
            throw fail(StopReason.BATTLE_FAILED, "leif_select", unmarked)
        }
        pauseBefore(SETTLE_BUY)
        if (gracefulFlag) throw StopRequested()
        var ownedBefore: ShortArray? = null
        val isOffered = { im: Img ->
            isSelected(im) && vision.ownedLeif(im).let { now -> RealBattleVision.isSameNumber(now, ownedBefore ?: now.also { ownedBefore = it }) }
        }
        if (!buyUntilProven(buyPt, isOffered)) throw fail(StopReason.BATTLE_FAILED, "after_buy", null)
        leifUsed++
        trace { "Leif used before=${leifUsed - 1} after=$leifUsed limit=${settings.maxLeif}, proven by=the popup closed" }
        log("log_battle_bought_leif", listOf(leifUsed.toString()), Level.BUY)
        emit()
    }

    private fun teamIsFull(img: Img): Boolean = vision.readyState(img) == "ready" && !vision.storyTeamHasEmpty(img)

    private fun teamStaysFull(first: Img): Boolean {
        var img = first
        var wasFull = false
        var looks = 1
        while (true) {
            if (vision.storyTeamHasEmpty(img)) return false
            val full = vision.readyState(img) == "ready"
            if (full && wasFull) return true
            if (!full && looks >= TEAM_NOT_FULL_LOOKS) return false
            wasFull = full
            nap(TEAM_AGAIN)
            img = picture()
            if (!isScreen(img, BattleScreen.STORY_TEAM)) return false
            looks++
        }
    }

    /** The time of the player counts for no limit, only for telling two losses apart. */
    private fun waitStoryTeam(messageAt: Long): BattleScreen? {
        val since = gameTime()
        val away = awayMs
        log("log_battle_story_team_wait", level = Level.WARN)
        var leftSince: Long? = null
        try {
            while (true) {
                checkStop()
                if (gracefulFlag) throw StopRequested()
                val im = picture()
                val s = screen(im)
                trace.screen(idOf(s))
                if (s != BattleScreen.STORY_TEAM) {
                    if (s in STORY_TEAM_FAST_LEAVE) break
                    if (leftSince == null) leftSince = gameTime()
                    if (gameTime() - leftSince >= STORY_TEAM_LEFT_HOLD) break
                } else {
                    leftSince = null
                    awayMs += gameTime() - since
                    if (awayMs - away >= SAME_LOSS - (since - messageAt)) lossSince = null
                }
                nap(250L)
            }
        } finally {
            awayMs += gameTime() - since
        }
        log("log_battle_story_team_resumed")
        return screen(picture())
    }

    private fun tapBattleAuto(point: Pair<Int, Int>): Boolean {
        waitPointer()
        val touchedAt = io.touch.lastUserTouchMs()
        if (!battleAutoStaysOff()) return false
        pauseBefore(0L)
        return click(
            point,
            { im -> io.touch.lastUserTouchMs() == touchedAt && vision.battleAutoOffPoint(im) != null },
            "AUTO",
            spread = BattleLayout.BATTLE_AUTO_SPREAD,
        )
    }

    private fun battleAutoStaysOff(): Boolean {
        val since = gameTime()
        var looks = 0
        while (looks < BattleLayout.BATTLE_AUTO_STILL_LOOKS || gameTime() - since < BattleLayout.BATTLE_AUTO_STILL_MS) {
            if (vision.battleAutoOffPoint(picture()) == null) return false
            looks++
            val gap = BattleLayout.BATTLE_AUTO_STILL_GAP_MS
            nap(random.nextLong(gap.first, gap.last + 1))
        }
        return true
    }

    private fun enterStage(point: Pair<Int, Int>, seen: ShortArray): ShortArray {
        var entered = seen
        var doubts = TITLE_DOUBTS
        while (true) {
            var isInDoubt = false
            act(point, BattleScreen.STAGE, "Ready") { im ->
                if (doubts > 0) {
                    val title = vision.stageTitleGray(im)
                    val differs = RealBattleVision.isStageChanged(title, entered, vision.meanAbsDiff(title, entered))
                    doubts = if (differs) doubts - 1 else 0
                    entered = title
                    isInDoubt = doubts > 0
                }
                !isInDoubt
            }
            if (!isInDoubt) return entered
            nap(TITLE_AGAIN)
        }
    }

    private fun done(): Boolean = settings.runs > 0 && runsDone >= settings.runs

    private fun timeUp(): Boolean = settings.maxMinutes > 0 && elapsedMs() >= settings.maxMinutes * 60_000L

    private fun loop() {
        val firstImg = picture()
        val first = screen(firstImg)
        if (first == BattleScreen.INVENTORY_FULL) {
            throw fail(StopReason.BATTLE_FAILED, "inventory_full", firstImg)
        }
        if (first !in BattleScreen.START_SCREENS) {
            throw fail(StopReason.BATTLE_UNKNOWN, "not_ready", firstImg)
        }
        emit()
        val storyMode = settings.story
        var needNext = false
        var enteredStage: ShortArray? = null
        var stageEntered = false
        var storySkipped = false

        var battleReported = false
        var battleStarted = 0L
        var clearSeen = false
        var battleAutoAt = 0L
        var battleAutoStreak = 0

        var ref: ShortArray? = null
        var stillSince = gameTime()
        var coveredSince: Long? = null
        var knownAt = gameTime()
        var unknownSince: Long? = null
        var movedAt: Long? = null
        var cutsceneTried = false
        var bareSince: Long? = null
        var bareLimit = CUTSCENE_AFTER_START
        var talked = false
        var arrow: Int? = null
        var connLost = false
        var away = awayMs
        var connSince: Long? = null
        var connSeenAt = 0L
        var messageSince: Long? = null

        while (true) {
            lossSince = connSince.takeIf { connLost || gameTime() + awayMs - away - connSeenAt < SAME_LOSS }
            val img = picture()
            if (awayMs != away) {
                // Time away counts for telling two losses apart.
                if (!connLost) connSeenAt -= awayMs - away
                away = awayMs
                ref = null
            }
            val lookedAt = gameTime()
            val shown = screen(img)
            if (shown != lastScreen) {
                screenAt = gameTime()
                trace.screen(idOf(shown), "(grab $lastGrabMs ms, look ${screenAt - lookedAt} ms)")
                lastScreen = shown
            }
            // The same Cancel / Confirm also spends Skystone elsewhere.
            val isOtherQuestion = shown == BattleScreen.STORY_SKIP && !skipTapped && !vision.asksToSkip(img)
            val s = if (isOtherQuestion) BattleScreen.COVERED else shown
            if (s !in SKIP_QUESTION_STAYS) skipTapped = false
            if (s != null && s != BattleScreen.COVERED) {
                knownAt = gameTime()
                cutsceneTried = false
            }
            unknownSince = if (s == null && !inBattle) unknownSince ?: gameTime() else null
            if (!inBattle) {
                bareSince = null
                bareLimit = CUTSCENE_AFTER_START
            } else if (s != null) {
                bareSince = null
                if (s == BattleScreen.SKIP || s == BattleScreen.STORY_SKIP) bareLimit = CUTSCENE_AFTER_SKIP
            } else if (vision.battleHud(img)) {
                bareSince = null
                bareLimit = CUTSCENE_AFTER_FIGHT
                cutsceneTried = false
            } else {
                bareSince = bareSince ?: gameTime()
            }
            if (s == BattleScreen.COVERED || s == null && !inBattle) {
                coveredSince = coveredSince ?: gameTime()
            } else {
                coveredSince?.let { connSeenAt += gameTime() - it }
                coveredSince = null
            }
            messageSince = if (s == BattleScreen.CONNECTION) messageSince ?: lossTime() else null
            if (connLost && s !in setOf(null, BattleScreen.COVERED, BattleScreen.CONNECTION)) {
                connLost = false
                log("log_battle_reconnected")
            }
            if (s != null) {
                ref = null
                stillSince = gameTime()
            }
            val lastArrow = arrow
            arrow = if (s == null && !connLost) vision.talkArrow(img) else null

            val l = BattleLayout.forWidth(img.width)
            if (s == BattleScreen.CONNECTION) {
                val seenAt = gameTime()
                if (!connLost && seenAt - connSeenAt >= SAME_LOSS) connSince = null
                val firstSeen = connSince ?: messageSince ?: lossTime()
                if (lossTime() - firstSeen >= CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "lost for ${secondsSince(firstSeen, lossTime())} s")
                }
                if (reconnect(img)) {
                    connSince = firstSeen
                    connSeenAt = seenAt
                    if (!connLost) {
                        connLost = true
                        log("log_battle_connection_lost", level = Level.WARN)
                    }
                }
            } else if (s == BattleScreen.ENERGY_POPUP) {
                if (gracefulFlag) throw StopRequested()
                try {
                    handleEnergyPopup()
                } catch (_: PopupLeft) {
                }
            } else if (s == BattleScreen.INVENTORY_FULL) {
                throw fail(StopReason.BATTLE_FAILED, "inventory_full", img)
            } else if (s == BattleScreen.OK_POPUP) {
                log("log_battle_ok_popup", level = Level.STEP)
                act(l.ptC(BattleLayout.OK_POPUP_BTN), BattleScreen.OK_POPUP, "OK")
            } else if (s == BattleScreen.STORY_TEAM) {
                if (teamStaysFull(img)) {
                    if (done() || timeUp()) throw Finished(StopReason.BATTLE_DONE)
                    if (gracefulFlag) throw StopRequested()
                    log("log_battle_story_team_full", level = Level.STEP)
                    act(l.ptR(BattleLayout.START_BTN), BattleScreen.STORY_TEAM, "Start", allowed = ::teamIsFull)
                    inBattle = true
                    battleReported = false
                    battleStarted = gameTime()
                    clearSeen = false
                } else {
                    if (gracefulFlag && !inBattle) throw StopRequested()
                    val after = waitStoryTeam(connSeenAt)
                    if (after in STORY_TEAM_AUTO_BATTLE) {
                        inBattle = true
                        battleReported = false
                        battleStarted = gameTime()
                        clearSeen = (after == BattleScreen.CLEAR || after == BattleScreen.RESULT)
                    }
                }
                ref = null
                stillSince = gameTime()
                knownAt = gameTime()
            } else if (s == BattleScreen.TAP_CLOSE) {
                closePopups(img)
            } else if (s == BattleScreen.RANK_UP) {
                log("log_battle_rank_up", level = Level.STEP)
                act(l.ptC(BattleLayout.RANK_UP_TAP), BattleScreen.RANK_UP, "Rank Up", spread = BattleLayout.RANK_UP_SPREAD)
            } else if (s == BattleScreen.SKIP_TUTORIAL) {
                skipTapped = true
                val pt = vision.skipTutorialPoint(img)
                if (pt != null) {
                    log("log_battle_skip_tutorial", level = Level.STEP)
                    act(pt, BattleScreen.SKIP_TUTORIAL, "Skip Tutorial", spread = BattleLayout.STORY_SPREAD)
                }
            } else if (s == BattleScreen.QUICK_MENU) {
                val pt = vision.quickMenuClosePoint(img)
                if (pt != null) {
                    log("log_battle_quick_menu_close", level = Level.STEP)
                    act(pt, BattleScreen.QUICK_MENU, "Quick Menu", spread = BattleLayout.QUICK_MENU_SPREAD)
                }
            } else if (s == BattleScreen.SKIP) {
                skipTapped = true
                val skipPt = vision.skipPoint(img)
                if (skipPt != null) {
                    log("log_battle_skip", level = Level.STEP)
                    act(skipPt, BattleScreen.SKIP, "Skip", spread = BattleLayout.STORY_SPREAD)
                }
            } else if (s == BattleScreen.STORY_SKIP) {
                act(l.ptC(BattleLayout.SKIP_CONFIRM), BattleScreen.STORY_SKIP, "Confirm")
                skipTapped = false
                if (storyMode && stageEntered && !inBattle) {
                    storySkipped = true
                }
            } else if (s == BattleScreen.FRIEND) {
                log("log_battle_friend_cancel", level = Level.STEP)
                act(l.ptC(BattleLayout.FRIEND_CANCEL), BattleScreen.FRIEND, "Cancel")
            } else if (s == BattleScreen.WANTED_POSTER) {
                log("log_battle_wanted_poster", level = Level.STEP)
                act(l.ptC(BattleLayout.WANTED_CONFIRM), BattleScreen.WANTED_POSTER, "Confirm")
            } else if (s == BattleScreen.CLEAR_PORTAL_POPUP) {
                log("log_battle_stop_exploring", level = Level.STEP)
                act(l.ptC(BattleLayout.STOP_EXPLORING_BTN), BattleScreen.CLEAR_PORTAL_POPUP, "Stop Exploring")
            } else if (s == BattleScreen.CLEAR_PORTAL) {
                log("log_battle_clear_portal", level = Level.STEP)
                act(l.ptC(BattleLayout.CLEAR_PORTAL_TAP), BattleScreen.CLEAR_PORTAL, "Clear Portal", spread = BattleLayout.FRIENDLY_DIR_SPREAD)
            } else if (s == BattleScreen.FRIENDLY_DIR) {
                val bubble = if (talked) null else vision.npcBubble(img)
                val hit = vision.friendlyDir(img)
                if (bubble != null) {
                    talked = act(bubble, BattleScreen.FRIENDLY_DIR, "NPC", spread = BattleLayout.NPC_SPREAD,
                        allowed = { vision.npcBubble(it) != null })
                    if (talked) log("log_battle_npc_talk", level = Level.STEP)
                } else if (hit != null) {
                    val isPassed = talked
                    if (act(hit.point, BattleScreen.FRIENDLY_DIR, "Direction ${hit.dir}", spread = BattleLayout.FRIENDLY_DIR_SPREAD,
                            allowed = { isPassed || vision.npcBubble(it) == null })) {
                        talked = false
                        log("log_battle_friendly_dir", listOf(hit.dir), Level.STEP)
                    }
                }
            } else if (s == BattleScreen.NEW_ALLY) {
                if (act(l.ptR(BattleLayout.NEW_ALLY_CONFIRM), BattleScreen.NEW_ALLY, "Confirm")) {
                    log("log_battle_new_ally", level = Level.STEP)
                }
            } else if (s in BETWEEN_BATTLE_SCREENS) {
                if (s == BattleScreen.TRY_AGAIN && inBattle && !clearSeen) {
                    throw fail(StopReason.BATTLE_FAILED, "defeat", img)
                }
                if (storyMode && s == BattleScreen.STAGE && !needNext && stageEntered && storySkipped) {
                    needNext = true
                    stageEntered = false
                    storySkipped = false
                }
                if (done() || timeUp()) throw Finished(StopReason.BATTLE_DONE)
                if (gracefulFlag) throw StopRequested()
                when (s) {
                    BattleScreen.READY -> {
                        act(l.ptR(BattleLayout.START_BTN), BattleScreen.READY, "Start")
                        inBattle = true
                        battleReported = false
                        battleStarted = gameTime()
                        clearSeen = false
                    }
                    BattleScreen.TRY_AGAIN -> {
                        if (storyMode) {
                            act(l.ptL(BattleLayout.LEAVE_BTN), BattleScreen.TRY_AGAIN, "Leave")
                        } else {
                            act(l.ptR(BattleLayout.TRY_AGAIN), BattleScreen.TRY_AGAIN, "Try again")
                        }
                    }
                    BattleScreen.STAGE -> {
                        var stage = img
                        if (storyMode && needNext) {
                            nap(TITLE_AGAIN)
                            stage = picture()
                            if (!isScreen(stage, BattleScreen.STAGE)) continue
                            if (enteredStage != null) {
                                var title = vision.stageTitleGray(stage)
                                var diff = vision.meanAbsDiff(title, enteredStage)
                                var px = RealBattleVision.stageChangedPx(title, enteredStage)
                                var changed = RealBattleVision.isStageChanged(title, enteredStage, diff)
                                var waited = TITLE_AGAIN
                                while (!changed && waited < STAGE_NEXT_WAIT) {
                                    nap(TITLE_AGAIN)
                                    waited += TITLE_AGAIN
                                    stage = picture()
                                    if (!isScreen(stage, BattleScreen.STAGE)) break
                                    title = vision.stageTitleGray(stage)
                                    diff = vision.meanAbsDiff(title, enteredStage)
                                    px = RealBattleVision.stageChangedPx(title, enteredStage)
                                    changed = RealBattleVision.isStageChanged(title, enteredStage, diff)
                                }
                                if (!isScreen(stage, BattleScreen.STAGE)) continue
                                val clearedScore = vision.stageClearedScore(stage)
                                val cleared = RealBattleVision.isStageCleared(clearedScore)
                                val belowScore = vision.stageBelowScore(stage)
                                val below = RealBattleVision.hasStageBelow(belowScore)
                                val chapterEnd = !changed && cleared && !below
                                val yn = { b: Boolean -> if (b) "yes" else "no" }
                                trace {
                                    String.format(
                                        Locale.US,
                                        "story stage: changed=%s diff=%.1f/%.1f px=%d/%d cleared=%s(%.2f) below=%s(%.1f) chapter_end=%s",
                                        yn(changed), diff, BattleLayout.STAGE_CHANGED_DIFF,
                                        px, BattleLayout.STAGE_CHANGED_PX,
                                        yn(cleared), clearedScore,
                                        yn(below), belowScore,
                                        yn(chapterEnd),
                                    )
                                }
                                needNext = false
                                if (changed) log("log_battle_next_stage", level = Level.STEP)
                            } else {
                                needNext = false
                                log("log_battle_next_stage", level = Level.STEP)
                            }
                        }
                        val readyPt = l.ptR(BattleLayout.STAGE_READY)
                        if (storyMode) enteredStage = enterStage(readyPt, vision.stageTitleGray(stage))
                        else act(readyPt, BattleScreen.STAGE, "Ready")
                        stageEntered = true
                        storySkipped = false
                    }
                    BattleScreen.QUICK -> {
                        log("log_battle_quick_off")
                        act(l.ptR(BattleLayout.QUICK_TOGGLE), BattleScreen.QUICK, "Quick Battling", spread = BattleLayout.QUICK_SPREAD)
                    }
                    BattleScreen.SUPPORTER -> {
                        act(l.ptR(BattleLayout.SELECT_TEAM), BattleScreen.SUPPORTER, "Select Team")
                    }
                    else -> {}
                }
            } else if (s == BattleScreen.CLEAR) {
                clearSeen = true
                passClear(img)
            } else if (s == BattleScreen.RESULT) {
                if (inBattle) {
                    inBattle = false
                    runsDone++
                    if (storyMode) {
                        needNext = true
                        stageEntered = false
                        storySkipped = false
                    }
                    log("log_battle_won", listOf(runsDone.toString()))
                    emit()
                }
                act(l.ptR(BattleLayout.RESULT_CONFIRM), BattleScreen.RESULT, "Confirm")
            } else if (connLost && !(inBattle && s == null)) {
                if (connSince != null && lossTime() - connSince >= CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "lost for ${secondsSince(connSince, lossTime())} s")
                }
            } else if (s == BattleScreen.COVERED) {
                if (gameTime() - knownAt > UNKNOWN_WAIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_popup", img, "unknown for ${secondsSince(knownAt)} s")
                }
            } else if (arrow != null && lastArrow != null && arrow != lastArrow) {
                if (nextLine()) {
                    log("log_battle_talk_next", level = Level.STEP)
                    knownAt = gameTime()
                    unknownSince = null
                    cutsceneTried = false
                    ref = null
                }
                arrow = null
            } else {
                val small = vision.smallGray(img)
                val moved = ref != null && vision.meanAbsDiff(small, ref) > BattleLayout.STILL_DIFF
                if (ref == null || moved) {
                    ref = small
                    stillSince = gameTime()
                }
                if (moved) movedAt = gameTime()
                if (connLost) {
                    if (gameTime() - stillSince > STILL_WAIT) {
                        throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "picture still for ${secondsSince(stillSince)} s")
                    }
                    if (moved && gameTime() - connSeenAt >= SAME_LOSS) {
                        connLost = false
                        log("log_battle_reconnected")
                    }
                }
                if (inBattle) knownAt = stillSince
                val bareFor = (if (inBattle) bareSince else unknownSince)?.let { gameTime() - it } ?: 0L
                if (!connLost && !cutsceneTried && bareFor >= (if (inBattle) bareLimit else CUTSCENE_AFTER) &&
                    movedAt != null && gameTime() - movedAt < CUTSCENE_MOVED) {
                    cutsceneTried = true
                    val end = skipCutscene(img)
                    if (end != Cutscene.NOT_SEEN && storyMode && stageEntered && !inBattle) storySkipped = true
                    if (end == Cutscene.SKIPPED) {
                        knownAt = gameTime()
                        unknownSince = null
                        bareSince = null
                        cutsceneTried = false
                        ref = null
                        log("log_battle_cutscene", level = Level.STEP)
                    }
                    continue
                }
                if (gameTime() - knownAt > UNKNOWN_WAIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_screen", img,
                        "unknown for ${secondsSince(knownAt)} s, picture still for ${secondsSince(stillSince)} s")
                }
                val autoWait = if (battleAutoStreak > 0) BattleLayout.BATTLE_AUTO_AGAIN_MS else BattleLayout.BATTLE_AUTO_EVERY_MS
                if (inBattle && !connLost && settings.autoOn && gameTime() - battleAutoAt >= autoWait) {
                    battleAutoAt = gameTime()
                    val autoPt = vision.battleAutoOffPoint(img)
                    if (battleAutoLogged != (autoPt != null)) {
                        battleAutoLogged = autoPt != null
                        trace { "AUTO looks ${if (autoPt != null) "off" else "on or hidden"}: ${vision.battleAutoSeen}" }
                    }
                    if (autoPt != null) {
                        battleAutoStreak++
                        if (battleAutoStreak >= 2) {
                            if (tapBattleAuto(autoPt)) {
                                trace.expectNoScreen()
                                log("log_battle_auto_on")
                            }
                            battleAutoStreak = 0
                        }
                    } else {
                        battleAutoStreak = 0
                    }
                }
                if (inBattle && settings.battleMinutes > 0 && gameTime() - battleStarted > settings.battleMinutes * 60_000L) {
                    throw fail(StopReason.BATTLE_TIMEOUT, "battle_timeout", img)
                }
            }

            if (s != null) battleAutoStreak = 0
            if (!inBattle) battleAutoLogged = null
            if (inBattle && !connLost && (s == null || s == BattleScreen.CLEAR || s == BattleScreen.RESULT) && !battleReported) {
                battleReported = true
                runCatching { onActivity() }
            }
            if (s == null || s == BattleScreen.COVERED || s == BattleScreen.CONNECTION) {
                nap(if (inBattle && s == null) BATTLE_SLEEP else LOOP_SLEEP)
            }
        }
    }

    fun run(): StopReason {
        startMs = now()
        endMs = null
        var reason = StopReason.USER
        var unexpected: Exception? = null
        try {
            val first = picture()
            if (io.frames.geometry == null) throw BotError(StopReason.TAP_FAILED)
            lastImg = first
            loop()
        } catch (e: Finished) {
            reason = e.reason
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
        if (purchaseUnproven) log("log_battle_leif_unproven", level = Level.WARN)
        if (failed) trace.stop(reason.key, "in battle=$inBattle $stopCause")
        if (failed && reason.keepsPictures) io.diag.dumpRecent("error")
        trace { lookTimes.summary() }
        log(reason.key, stopArgs, if (failed) Level.ERROR else Level.DONE)
        emit()
        unexpected?.let { runCatching { onError(it) } }
        return reason
    }

    companion object {
        const val SETTLE_DEFAULT = 100L
        const val SETTLE_SEEN = 300L
        const val SETTLE_POPUP = 600L
        const val SETTLE_BUY = 300L
        val SETTLE_MS: Map<BattleScreen, Long> = mapOf(
            BattleScreen.RESULT to 1_500L,
            BattleScreen.FRIENDLY_DIR to 1_500L,
            BattleScreen.OK_POPUP to 1_000L,
            BattleScreen.SKIP to SETTLE_DEFAULT,
            BattleScreen.STORY_SKIP to SETTLE_DEFAULT,
        )
        const val POPUP_MOVED = 6
        const val POPUP_BLINK = 1_000L
        const val GONE_HOLD = 600L
        val GONE_HOLD_MS: Map<BattleScreen, Long> = mapOf(
            BattleScreen.READY to 1_000L,
            BattleScreen.STORY_TEAM to 1_500L,
            BattleScreen.RESULT to 800L,
            BattleScreen.SKIP to 300L,
            BattleScreen.STORY_SKIP to 300L,
        )
        const val STORY_TEAM_LEFT_HOLD = 2_000L
        const val TEAM_AGAIN = 250L
        const val TEAM_NOT_FULL_LOOKS = 3
        const val TITLE_AGAIN = 250L
        const val STAGE_NEXT_WAIT = 1_500L
        const val TITLE_DOUBTS = 3
        const val CLEAR_FIRST = 350L
        /** Unknown pictures for this long: loading outside a battle takes at most 2.4 s. */
        const val CUTSCENE_AFTER = 4_000L
        /** In a battle: time without Chat and Pause, which a skill hides for 1.7 s at most. After Skip, after the fight was seen, and
         *  while the battle still loads. */
        const val CUTSCENE_AFTER_SKIP = 4_000L
        const val CUTSCENE_AFTER_FIGHT = 6_000L
        const val CUTSCENE_AFTER_START = 15_000L
        const val CUTSCENE_MOVED = 1_000L
        const val CUTSCENE_MARK_WAIT = 1_200L
        /** The ring fills in 2.9 s. */
        const val CUTSCENE_HOLD = 3_500L
        const val LOOP_SLEEP = 100L
        const val BATTLE_SLEEP = 800L

        const val POLL_MS = 100L

        val BETWEEN_BATTLE_SCREENS: Set<BattleScreen> = setOf(
            BattleScreen.READY,
            BattleScreen.STORY_TEAM,
            BattleScreen.TRY_AGAIN,
            BattleScreen.SUPPORTER,
            BattleScreen.STAGE,
            BattleScreen.QUICK,
        )

        /** The question of a tapped Skip can still come after these. */
        val SKIP_QUESTION_STAYS: Set<BattleScreen?> = setOf(
            null,
            BattleScreen.COVERED,
            BattleScreen.CONNECTION,
            BattleScreen.SKIP,
            BattleScreen.SKIP_TUTORIAL,
            BattleScreen.STORY_SKIP,
        )

        val STORY_TEAM_FAST_LEAVE: Set<BattleScreen?> = setOf(
            BattleScreen.SKIP,
            BattleScreen.STORY_SKIP,
            BattleScreen.CLEAR,
            BattleScreen.RESULT,
            BattleScreen.STAGE,
            BattleScreen.TRY_AGAIN,
        )

        val STORY_TEAM_AUTO_BATTLE: Set<BattleScreen?> = setOf(
            null,
            BattleScreen.COVERED,
            BattleScreen.CONNECTION,
            BattleScreen.SKIP,
            BattleScreen.STORY_SKIP,
            BattleScreen.CLEAR,
            BattleScreen.RESULT,
        )
    }
}
