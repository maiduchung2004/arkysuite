package io.github.maiduchung2004.arkysuite.core.battle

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
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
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
    private val io: BotIO,
    private val settings: BattleSettings = BattleSettings(),
    private val onStats: (BattleStats) -> Unit = {},
    private val vision: BattleVision = RealBattleVision(BattleAssets.shared),
    private val random: Random = Random.Default,
    private val onActivity: () -> Unit = {},
    private val onError: (Throwable) -> Unit = {},
) {
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set
    @Volatile private var gracefulFlag = false
    @Volatile private var nowFlag = false
    private var stopLogged = false
    private var lastImg: Img? = null
    private var lastGrabMs = 0L
    private var pictureMs = 0L

    private var runsDone = 0
    private var leifUsed = 0
    private var startMs = 0L
    private var endMs: Long? = null
    private var waitedMs = 0L
    private var shiftMs = 0L
    private var screenAt = 0L
    private var popup: SeenPopup? = null
    private var popupTappedAt = -POPUP_BLINK
    private var lastScreen: Any? = "start"
    private var reconnectedAt: Long? = null
    private var inBattle = false
    private var purchaseUnproven = false
    private var stopCause = ""
    private var battleAutoLogged: Boolean? = null
    private val trace = RunTrace(io)
    private val lookTimes = LookTimes()

    fun stop() {
        gracefulFlag = true
    }

    fun stopNow() {
        gracefulFlag = true
        nowFlag = true
    }

    private class Finished(val reason: StopReason) : Exception(reason.key)

    private class PopupLeft : Exception("popup left")

    private class SeenPopup(val at: Pair<Int, Int>, val since: Long, val from: Long, var seen: Long)

    private enum class BuyAnswer { PROVEN, STILL_OFFERED, NOT_PROVEN }

    private fun now(): Long = io.clock.nowMs()

    private fun gameTime(): Long = now() - waitedMs

    fun elapsedMs(): Long = if (startMs == 0L) 0L else max(0L, (endMs ?: now()) - startMs - waitedMs)

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun emit() = onStats(BattleStats(runs = runsDone, leif = leifUsed))

    private fun checkStop() {
        if (nowFlag) throw StopRequested()
    }

    private fun noticeStop() {
        if (stopLogged || !gracefulFlag || nowFlag) return
        stopLogged = true
        log("log_battle_stop_requested", level = Level.WARN)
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
        val ms = TapPlan.toolDelayMs(random, settings.tapDelay, baseMs)
        if (ms > 0L) nap(ms)
    }

    private fun settle(state: BattleScreen) =
        pauseBefore(max(SETTLE_DEFAULT, (SETTLE_MS[state] ?: SETTLE_SEEN) - (now() - screenAt)))

    private fun holdMs(): Long = TapPlan.toolHoldMs(random, settings.tapDelay)

    private fun fail(reason: StopReason, tag: String, img: Img?, seen: String = ""): BotError {
        stopCause = "cause=$tag $seen"
        return BotError(reason, emptyList(), io.diag.save(img ?: lastImg, tag))
    }

    private fun secondsSince(ms: Long): String = RunTrace.seconds(now() - ms)

    private fun idOf(s: BattleScreen?): String = s?.id ?: RunTrace.UNKNOWN

    private fun grab(timeout: Long = GRAB_TIMEOUT): Img {
        var deadline = now() + timeout
        while (true) {
            checkStop()
            noticeStop()
            if (!io.gate.gameOnTop()) {
                waitForGame()
                deadline = now() + timeout
                continue
            }
            val t0 = now()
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

    private inline fun <T> timed(img: Img, judge: () -> T): T {
        val since = now()
        return judge().also { lookTimes.add(img, inBattle, lastGrabMs, now() - since) }
    }

    private fun screen(img: Img): BattleScreen? = timed(img) { vision.screen(img) }

    private fun isScreen(img: Img, state: BattleScreen): Boolean = timed(img) { vision.isScreen(img, state) }

    private fun waitForGame() {
        val top = io.gate.requireService()
        val since = now()
        log("wait_battle_game", listOf(top ?: "none"), Level.WARN)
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
                        val img = try { io.frames.peek() } catch (_: BotError) { null }
                        seen = if (img != null && vision.gameVisible(img)) seen + 1 else 0
                        if (seen >= GAME_SEEN_FRAMES) {
                            seen = 0
                            io.gate.requireService()
                            if (io.gate.confirmGame(t)) {
                                trace { "gate: battle visible in $GAME_SEEN_FRAMES frames under late window event: reopened" }
                            }
                        }
                    }
                }
                io.sleeper.sleep(GATE_POLL)
            }
        } finally {
            val waited = now() - since
            waitedMs += waited
            shiftMs += waited
        }
        log("log_battle_game_back")
        nap(GAME_BACK_SETTLE)
    }

    private fun touchBusy(): Boolean {
        val t = io.touch.lastUserTouchMs() ?: return false
        return now() - t < POINTER_STILL
    }

    private fun waitPointer() {
        if (!touchBusy()) return
        log("wait_touch", level = Level.WARN)
        val since = now()
        while (touchBusy()) {
            checkStop()
            if (now() - since > POINTER_TIMEOUT) {
                throw BotError(StopReason.TOUCH_BUSY, listOf((POINTER_TIMEOUT / 1000).toString()))
            }
            io.sleeper.sleep(POINTER_POLL)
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

    private fun click(
        point: Pair<Int, Int>,
        check: (Img) -> Boolean,
        what: String,
        stopBeforeTap: Boolean = false,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        attempt: String? = null,
        refusal: () -> String = { RunTrace.NOT_ALLOWED },
    ): Boolean = clickFound(what, stopBeforeTap, spread, attempt, refusal) { im -> point.takeIf { check(im) } }

    private fun clickFound(
        what: String,
        stopBeforeTap: Boolean = false,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        attempt: String? = null,
        refusal: () -> String = { RunTrace.NOT_ALLOWED },
        find: (Img) -> Pair<Int, Int>?,
    ): Boolean {
        var notSent = 0
        while (true) {
            waitPointer()
            val at = find(grab())
            if (at == null) {
                if (!io.gate.gameOnTop()) continue
                trace.heldBack(what, refusal())
                return false
            }
            var bx = at.first.toDouble()
            var by = at.second.toDouble()
            if (settings.tapOffset) {
                bx += TapPlan.offset(random, spread.first.toDouble(), true)
                by += TapPlan.offset(random, spread.second.toDouble(), true)
            }
            checkStop()
            if (stopBeforeTap && gracefulFlag) throw StopRequested()
            if (touchBusy()) continue
            val hold = holdMs()
            val (dx, dy) = toDevice(bx, by)
            val start = now()
            val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else io.tapper.tap(dx, dy, hold)
            trace.tap(what, bx, by, Pair(dx, dy), pictureMs, start, hold, r, attempt)
            if (r != TapResult.NOT_SENT) return true
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    private fun waitFor(timeoutMs: Long, intervalMs: Long = POLL_MS, cond: (Img) -> Boolean): Img? {
        val waited0 = waitedMs
        val deadline = now() + timeoutMs
        while (true) {
            val img = grab()
            if (cond(img)) return img
            if (now() > deadline + (waitedMs - waited0)) return null
            nap(intervalMs - lastGrabMs)
        }
    }

    private fun leftState(state: BattleScreen): Boolean = hasGone(state).also { if (it) lastScreen = "left" }

    private fun hasGone(state: BattleScreen): Boolean {
        val holdMs = GONE_HOLD_MS[state] ?: GONE_HOLD
        val t0 = now()
        nap(80L)
        val waited0 = waitedMs
        val deadline = t0 + ANSWER_WAIT
        var since: Long? = null
        while (now() < deadline + (waitedMs - waited0)) {
            val im = grab()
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
                if (since == null) since = now()
                if (now() - since >= holdMs) {
                    trace.screen(RunTrace.UNKNOWN)
                    return true
                }
            }
            nap(50L)
        }
        return since != null
    }

    private fun act(
        point: Pair<Int, Int>,
        state: BattleScreen,
        what: String,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
        allowed: (Img) -> Boolean = { true },
    ) {
        val isState = { im: Img -> isScreen(im, state) && allowed(im) }
        settle(state)
        for (tap in 1..TAPS) {
            if (tap > 1) pauseBefore(0L)
            val startsRun = state in BETWEEN_BATTLE_SCREENS || state == BattleScreen.STORY_TEAM
            if (!click(point, isState, what, stopBeforeTap = startsRun, spread = spread, attempt = "$tap/$TAPS")) {
                return
            }
            if (leftState(state)) return
            trace.noAnswer(what, ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "stuck_${state.id}", grab())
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
        throw fail(StopReason.BATTLE_FAILED, "clear_stuck", grab())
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
                if (now() - popupTappedAt < POPUP_BLINK) popup = null
                return false
            }
            val before = popup?.takeIf { now() - it.seen <= POPUP_BLINK }
            val seen = before?.takeIf { isAt(it.at, at) }
                ?: SeenPopup(at, since = now(), from = before?.from ?: now(), seen = now()).also { popup = it }
            seen.seen = now()
            if (now() - seen.since >= SETTLE_POPUP - SETTLE_DEFAULT || now() - seen.from >= ANSWER_WAIT) break
            nap(POLL_MS - lastGrabMs)
            img = grab()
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
            popupTappedAt = now()
            val closed = waitFor(ANSWER_WAIT) { im -> popupPoint(im)?.let { !isAt(it, tapped ?: it) } ?: true }
            if (closed != null) {
                log("log_battle_popup_closed", level = Level.STEP)
                return
            }
            trace.noAnswer("Tap to close", ANSWER_WAIT, "$tap/$TAPS")
        }
        throw fail(StopReason.BATTLE_FAILED, "popup_stuck", grab())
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
        if (reconnectedAt?.let { now() - it < CONNECTION_TAP_EVERY } == true) return true
        val point = BattleLayout.forWidth(img.width).ptC(BattleLayout.CONNECTION_TAP)
        pauseBefore(0L)
        if (!click(point, vision::isConnectionError, "Reconnect")) return false
        reconnectedAt = now()
        return true
    }

    private fun waitForPurchase(isOffered: (Img) -> Boolean): BuyAnswer {
        val tappedAt = gameTime()
        var offeredSince: Long? = tappedAt
        var coveredSince: Long? = null
        while (true) {
            val img = grab()
            val s = screen(img)
            trace.screen(idOf(s))
            if (s in BETWEEN_BATTLE_SCREENS) return BuyAnswer.PROVEN
            val at = gameTime()
            val offered = s == BattleScreen.ENERGY_POPUP && isOffered(img)
            val covered = !offered && (s == BattleScreen.ENERGY_POPUP || s == BattleScreen.COVERED)
            offeredSince = if (offered) offeredSince ?: at else null
            coveredSince = if (covered) coveredSince ?: at else null
            if (offeredSince != null && at - offeredSince >= ANSWER_WAIT) return BuyAnswer.STILL_OFFERED
            if ((coveredSince != null && at - coveredSince >= COVERED_LIMIT) || at - tappedAt >= UNKNOWN_LIMIT) {
                trace {
                    "Buy: not proven after ${RunTrace.seconds(at - tappedAt)} s, screen=${idOf(s)}" +
                        (coveredSince?.let { " covered for ${RunTrace.seconds(at - it)} s" } ?: "") +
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
        val img = grab()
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
            img = grab()
            if (!isScreen(img, BattleScreen.STORY_TEAM)) return false
            looks++
        }
    }

    private fun waitStoryTeam(): BattleScreen? {
        val since = gameTime()
        log("log_battle_story_team_wait", level = Level.WARN)
        var leftSince: Long? = null
        try {
            while (true) {
                checkStop()
                if (gracefulFlag) throw StopRequested()
                if (!io.gate.gameOnTop()) {
                    waitForGame()
                    continue
                }
                val im = grab()
                val s = screen(im)
                trace.screen(idOf(s))
                if (s != BattleScreen.STORY_TEAM) {
                    if (s in STORY_TEAM_FAST_LEAVE) break
                    if (leftSince == null) leftSince = now()
                    if (now() - leftSince >= STORY_TEAM_LEFT_HOLD) break
                } else {
                    leftSince = null
                }
                nap(250L)
            }
        } finally {
            val waited = gameTime() - since
            waitedMs += waited
            shiftMs += waited
        }
        log("log_battle_story_team_resumed")
        return screen(grab())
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
        val since = now()
        var looks = 0
        while (looks < BattleLayout.BATTLE_AUTO_STILL_LOOKS || now() - since < BattleLayout.BATTLE_AUTO_STILL_MS) {
            if (vision.battleAutoOffPoint(grab()) == null) return false
            looks++
            val gap = BattleLayout.BATTLE_AUTO_STILL_GAP_MS
            nap(random.nextLong(gap.first, gap.last + 1))
        }
        return true
    }

    private fun isAnotherStage(img: Img, entered: ShortArray?): Boolean {
        if (entered == null) return false
        val title = vision.stageTitleGray(img)
        return RealBattleVision.isStageChanged(title, entered, vision.meanAbsDiff(title, entered))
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
        val firstImg = grab()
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
        var stillSince = now()
        var coveredSince: Long? = null
        var knownAt = now()
        var connLost = false
        var connSince: Long? = null
        var connSeenAt = 0L
        var messageSince: Long? = null

        while (true) {
            val img = grab()
            val shift = shiftMs
            shiftMs = 0L
            if (shift > 0L) {
                stillSince += shift
                knownAt += shift
                battleStarted += shift
                coveredSince = coveredSince?.plus(shift)
                messageSince = messageSince?.plus(shift)
                if (connLost) {
                    connSince = connSince?.plus(shift)
                    connSeenAt += shift
                }
                ref = null
            }
            val lookedAt = now()
            val s = screen(img)
            if (s != lastScreen) {
                screenAt = now()
                trace.screen(idOf(s), "(grab $lastGrabMs ms, look ${screenAt - lookedAt} ms)")
                lastScreen = s
            }
            if (s != null) knownAt = now()
            if (s == BattleScreen.COVERED) {
                coveredSince = coveredSince ?: now()
            } else {
                coveredSince?.let { connSeenAt += now() - it }
                coveredSince = null
            }
            messageSince = if (s == BattleScreen.CONNECTION) messageSince ?: now() else null
            if (connLost && s !in setOf(null, BattleScreen.COVERED, BattleScreen.CONNECTION)) {
                connLost = false
                log("log_battle_reconnected")
            }
            if (s != null) {
                ref = null
                stillSince = now()
            }

            val l = BattleLayout.forWidth(img.width)
            if (s == BattleScreen.CONNECTION) {
                val seenAt = now()
                if (!connLost && seenAt - connSeenAt >= COVERED_LIMIT) connSince = null
                val firstSeen = connSince ?: messageSince ?: seenAt
                if (seenAt - firstSeen >= CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "lost for ${secondsSince(firstSeen)} s")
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
            } else if (s == BattleScreen.CONNECTION_UNLOCKED) {
                log("log_battle_connection_unlocked", level = Level.STEP)
                act(l.ptC(BattleLayout.CONN_UNLOCK_OK), BattleScreen.CONNECTION_UNLOCKED, "OK")
            } else if (s == BattleScreen.STORY_TEAM) {
                if (teamStaysFull(img)) {
                    if (done() || timeUp()) throw Finished(StopReason.BATTLE_DONE)
                    if (gracefulFlag) throw StopRequested()
                    log("log_battle_story_team_full", level = Level.STEP)
                    act(l.ptR(BattleLayout.START_BTN), BattleScreen.STORY_TEAM, "Start", allowed = ::teamIsFull)
                    inBattle = true
                    battleReported = false
                    battleStarted = now() - shiftMs
                    clearSeen = false
                } else {
                    if (gracefulFlag && !inBattle) throw StopRequested()
                    val after = waitStoryTeam()
                    if (after in STORY_TEAM_AUTO_BATTLE) {
                        inBattle = true
                        battleReported = false
                        battleStarted = now() - shiftMs
                        clearSeen = (after == BattleScreen.CLEAR || after == BattleScreen.RESULT)
                    }
                }
                ref = null
                stillSince = now()
                knownAt = now()
            } else if (s == BattleScreen.TAP_CLOSE) {
                closePopups(img)
            } else if (s == BattleScreen.RANK_UP) {
                log("log_battle_rank_up", level = Level.STEP)
                act(l.ptC(BattleLayout.RANK_UP_TAP), BattleScreen.RANK_UP, "Rank Up", spread = BattleLayout.RANK_UP_SPREAD)
            } else if (s == BattleScreen.SKIP_TUTORIAL) {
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
                val skipPt = vision.skipPoint(img)
                if (skipPt != null) {
                    log("log_battle_skip", level = Level.STEP)
                    act(skipPt, BattleScreen.SKIP, "Skip", spread = BattleLayout.STORY_SPREAD)
                }
            } else if (s == BattleScreen.STORY_SKIP) {
                act(l.ptC(BattleLayout.SKIP_CONFIRM), BattleScreen.STORY_SKIP, "Confirm")
                if (storyMode && stageEntered && !inBattle) {
                    storySkipped = true
                }
            } else if (s == BattleScreen.FRIEND) {
                log("log_battle_friend_cancel", level = Level.STEP)
                act(l.ptC(BattleLayout.FRIEND_CANCEL), BattleScreen.FRIEND, "Cancel")
            } else if (s == BattleScreen.CLEAR_PORTAL_POPUP) {
                log("log_battle_stop_exploring", level = Level.STEP)
                act(l.ptC(BattleLayout.STOP_EXPLORING_BTN), BattleScreen.CLEAR_PORTAL_POPUP, "Stop Exploring")
            } else if (s == BattleScreen.CLEAR_PORTAL) {
                log("log_battle_clear_portal", level = Level.STEP)
                act(l.ptC(BattleLayout.CLEAR_PORTAL_TAP), BattleScreen.CLEAR_PORTAL, "Clear Portal", spread = BattleLayout.FRIENDLY_DIR_SPREAD)
            } else if (s == BattleScreen.FRIENDLY_DIR) {
                val hit = vision.friendlyDir(img)
                if (hit != null) {
                    log("log_battle_friendly_dir", listOf(hit.dir), Level.STEP)
                    act(hit.point, BattleScreen.FRIENDLY_DIR, "Direction ${hit.dir}", spread = BattleLayout.FRIENDLY_DIR_SPREAD)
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
                        battleStarted = now() - shiftMs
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
                            stage = grab()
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
                                    stage = grab()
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
                if (connSince != null && now() - connSince >= CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "lost for ${secondsSince(connSince)} s")
                }
            } else if (s == BattleScreen.COVERED) {
                if (coveredSince != null && now() - coveredSince > COVERED_LIMIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_popup", img, "covered for ${secondsSince(coveredSince)} s")
                }
            } else {
                val small = vision.smallGray(img)
                val moved = ref != null && vision.meanAbsDiff(small, ref) > BattleLayout.STILL_DIFF
                if (ref == null || moved) {
                    ref = small
                    stillSince = now()
                }
                if (connLost) {
                    if (now() - stillSince > STATIC_LIMIT) {
                        throw fail(StopReason.BATTLE_CONNECTION, "connection", img, "picture still for ${secondsSince(stillSince)} s")
                    }
                    if (moved && now() - connSeenAt >= COVERED_LIMIT) {
                        connLost = false
                        log("log_battle_reconnected")
                    }
                }
                if (now() - stillSince > STATIC_LIMIT || (!inBattle && now() - knownAt > UNKNOWN_LIMIT)) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_screen", img,
                        "unknown for ${secondsSince(knownAt)} s, picture still for ${secondsSince(stillSince)} s")
                }
                val autoWait = if (battleAutoStreak > 0) BattleLayout.BATTLE_AUTO_AGAIN_MS else BattleLayout.BATTLE_AUTO_EVERY_MS
                if (inBattle && !connLost && settings.autoOn && now() - battleAutoAt >= autoWait) {
                    battleAutoAt = now()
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
                if (inBattle && settings.battleMinutes > 0 && now() - battleStarted - shiftMs > settings.battleMinutes * 60_000L) {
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
            val first = grab()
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
            BattleScreen.RESULT to 1_000L,
            BattleScreen.SKIP to SETTLE_DEFAULT,
            BattleScreen.STORY_SKIP to SETTLE_DEFAULT,
        )
        const val POPUP_MOVED = 6
        const val POPUP_BLINK = 1_000L
        const val ANSWER_WAIT = 3_000L
        const val TAPS = 3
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
        const val LOOP_SLEEP = 100L
        const val BATTLE_SLEEP = 800L
        const val UNKNOWN_LIMIT = 60_000L
        const val STATIC_LIMIT = 30_000L
        const val COVERED_LIMIT = 15_000L
        const val CONNECTION_WAIT = 60_000L
        const val CONNECTION_TAP_EVERY = 5_000L

        const val POINTER_STILL = 1_000L
        const val POINTER_TIMEOUT = 10_000L
        const val POINTER_POLL = 50L
        const val GRAB_TIMEOUT = 15_000L
        const val GRAB_RETRY = 300L
        const val POLL_MS = 100L
        const val WAIT_SLICE = 100L
        const val GATE_POLL = 200L
        const val GAME_BACK_SETTLE = 1_000L
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L

        val BETWEEN_BATTLE_SCREENS: Set<BattleScreen> = setOf(
            BattleScreen.READY,
            BattleScreen.STORY_TEAM,
            BattleScreen.TRY_AGAIN,
            BattleScreen.SUPPORTER,
            BattleScreen.STAGE,
            BattleScreen.QUICK,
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
