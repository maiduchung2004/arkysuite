package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.ANSWER_WAIT
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.CONNECTION_TAP_EVERY
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.CONNECTION_WAIT
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.GAME_SEEN_EVERY
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.GAME_SEEN_FRAMES
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.GRAB_RETRY
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.GRAB_TIMEOUT
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.POINTER_POLL
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.POINTER_STILL
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.POINTER_TIMEOUT
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.SAME_LOSS
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.SPINNER_POLL
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.TAPS
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits.Companion.UNKNOWN_WAIT
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.ShopVision
import java.util.Locale
import kotlin.math.abs
import kotlin.random.Random

class ShopBot(
    val io: BotIO,
    val vision: ShopVision,
    val limits: Limits,
    val targets: List<Item>,
    val random: Random = Random.Default,
    val onStats: (Stats) -> Unit = {},
    val noLimitConfirmed: Boolean = false,
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
    val onActivity: () -> Unit = {},
    val onError: (Throwable) -> Unit = {},
) {
    val stats = Stats()
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set
    @Volatile var stopDiagPath: String? = null
        private set

    @Volatile private var gracefulFlag = false
    @Volatile private var nowFlag = false
    @Volatile private var roundsStarted = false
    private var stopLogged = false
    private val plan = TapPlan(vision.layout, random, randomDelay, randomOffset)
    private val expected = arrayOfNulls<Long>(2)
    private val numberErrorsLogged = mutableSetOf<Pair<Int, NumberError>>()
    private var listEnd: ListPos? = null
    private var lastGrabMs = 0L
    private var popupSeenAt = 0L
    private var pictureMs = 0L
    private val trace = RunTrace(io)
    private val spinner = ServerSpinner(trace)
    /** The spinner time up to which the list was looked at again: a shop behind the spinner may be a new one. */
    private var spinnerKnown = 0L
    /** Confirm was tapped and its result is not proven: the first Stop does not end the wait for it. */
    private var confirming = false
    private var lastTouchSeen: Long? = null
    private var loss: Loss? = null
    private var unsettledSince: Long? = null

    var gestures = 0
        private set

    private data class Stop(val reason: StopReason, val args: List<String> = emptyList())

    private class ShopWasAway : Exception()
    private class ConnectionStayedLost(path: String = "") :
        BotError(StopReason.CONNECTION, listOf(StopReason.SCREEN_CHANGED.key, path), path)
    private class WrongItem(val img: Img, val score: Double) : Exception()

    private enum class Cover { COVERED, STILL, MOVING }

    private enum class Step(val atLeast: Long) { OPEN(TAPS * ANSWER_WAIT), CANCEL(TAPS * ANSWER_WAIT), CONFIRM(SERVER_TIMEOUT) }

    /** [since], [tapped] in [now]: the spinner belongs to a loss. The rest in [gameTime]. */
    private class Loss(val since: Long, val startedAt: Long) {
        var tapped = since
            private set
        private var seen = startedAt
        private var coveredSince: Long? = startedAt

        fun tap(at: Long, t: Long) {
            tapped = at
            seen = t
            coveredSince = t
        }

        fun look(t: Long, covered: Boolean) {
            if (!covered) seen += t - (coveredSince ?: t)
            coveredSince = if (covered) coveredSince ?: t else null
        }

        fun isOver(t: Long) = (coveredSince ?: t) - seen >= SAME_LOSS
    }

    private class Taps(val first: Long) {
        var count = 1
        var refused = false
        var offeredSince = first
        var missedSince: Long? = null
        var unansweredLogged = 0
        var heldBack: String? = null
        val attempt: String get() = "$count/$TAPS"
    }

    private inner class Away(val afterConfirm: Boolean = false, var started: Long = gameTime()) {
        private var cover: Cover? = null
        private var since = 0L
        private var signature: ShortArray? = null
        private var messageSince: Long? = null
        private var messageFirstImg: Img? = null
        var lost: Loss? = null
            private set
        var wasLost = false
            private set
        var isSlow = false
            private set

        fun back(): Boolean {
            val loss = lost
            if (loss != null) started += gameTime() - maxOf(started, loss.startedAt)
            lost = null
            signature = null
            forgetCover()
            return loss != null
        }

        fun forgetCover() {
            cover = null
            clearMessage()
        }

        fun clearMessage() {
            messageSince = null
            messageFirstImg = null
        }

        fun confirmMessage(img: Img): Boolean {
            if (lost != null) return true
            val t = gameTime()
            val first = messageSince
            if (first == null) {
                messageSince = t
                messageFirstImg = img
                return false
            }
            return img !== messageFirstImg && t - first >= CONNECTION_CONFIRM_MS
        }

        fun lostWith(message: Loss) {
            lost = message
            wasLost = true
        }

        fun coverOf(img: Img, covered: Boolean): Cover {
            if (covered) return Cover.COVERED
            val small = vision.motionSignature(img)
            val prev = signature
            signature = small
            return if (prev != null && vision.motionDiff(small, prev) >= ShopLayout.STILL_DIFF) Cover.MOVING else Cover.STILL
        }

        fun isOver(seen: Cover, isMessage: Boolean): Boolean {
            val t = gameTime()
            if (seen != cover) {
                cover = seen
                since = t
            }
            val lostMs = lost?.let { now() - it.since }
            val isOver = if (lostMs != null) lostMs >= CONNECTION_WAIT else t - started >= UNKNOWN_WAIT
            if (t - started >= SLOW_WAIT) {
                isSlow = true
                if (!isMessage) trace.screen(if (seen == Cover.COVERED) "covered" else RunTrace.UNKNOWN)
            }
            if (isOver) trace {
                "gave up waiting after ${RunTrace.seconds(t - started)} s: ${seen.name.lowercase()} for ${RunTrace.seconds(t - since)} s" +
                    (lostMs?.let { ", connection lost for ${RunTrace.seconds(it)} s" } ?: "")
            }
            return isOver
        }
    }

    private data class StableResult(val img: Img, val fresh: Int, val cached: Int)

    private enum class NumberError(val tag: String) { UNREAD("number_unread"), DIFFERS("number_differs") }

    private enum class Kind(val key: String) { BUY("buy"), REFRESH("refresh") }

    val stopRequested: Boolean get() = gracefulFlag || nowFlag

    val stoppingNow: Boolean get() = nowFlag

    fun stop() {
        gracefulFlag = true
    }

    fun stopNow() {
        nowFlag = true
    }

    private fun haltNow(): Boolean = nowFlag || (gracefulFlag && !roundsStarted)

    private fun noticeStop() {
        if (stopLogged || !roundsStarted || !gracefulFlag || nowFlag) return
        stopLogged = true
        log("log_stop_after_round", level = Level.WARN)
    }

    private fun now() = io.clock.nowMs()

    /** The clock of every limit but the one of a lost connection. */
    private fun gameTime() = now() - spinner.totalMs

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun emit() = onStats(stats)

    private fun sleep(ms: Long) {
        if (ms > 0) io.sleeper.sleep(ms)
    }

    private fun nap(interval: Long) = sleep(interval - lastGrabMs)

    private fun save(img: Img?, tag: String): String = io.diag.save(img, tag) ?: ""

    private fun resource(img: Img, which: Int, expected: Long? = null): Long? =
        vision.readResource(img, which, expected)

    private fun setResource(which: Int, v: Long?) {
        if (which == 0) stats.gold = v else stats.skystone = v
    }

    /** The next picture without the server spinner, which has 60 s with the open loss it belongs to. */
    private fun grab(): Img {
        while (true) {
            val img = nextPicture()
            val turned = spinner.look(vision.isLoading(img), pictureMs) ?: return img
            if (nowFlag || gracefulFlag && !confirming) throw StopRequested()
            val lost = loss?.takeIf { !it.isOver(gameTime()) }?.let { now() - it.since } ?: turned
            if (lost >= CONNECTION_WAIT) throw ConnectionStayedLost(save(img, "screen_changed"))
            sleep(SPINNER_POLL)
        }
    }

    private fun nextPicture(): Img {
        val deadline = now() + GRAB_TIMEOUT
        var warned = false
        while (true) {
            noticeStop()
            watchTouch()
            val t0 = now()
            val img = io.frames.grab()
            pictureMs = now()
            lastGrabMs = pictureMs - t0
            if (img != null) {
                if (warned) log("log_capture_back")
                trace.picture(img)
                io.diag.remember(img)
                return img
            }
            trace.noPicture(io.frames.problem)
            warned = true
            if (haltNow()) throw StopRequested()
            if (now() > deadline) throw BotError(StopReason.NO_CAPTURE)
            listEnd = null
            sleep(GRAB_RETRY)
        }
    }

    private fun watchTouch() {
        val t = io.touch.lastUserTouchMs()
        if (t != null && t != lastTouchSeen) {
            lastTouchSeen = t
            listEnd = null
        }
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
                if (haltNow()) throw StopRequested()
                if (now() - since > POINTER_TIMEOUT) throw BotError(StopReason.TOUCH_BUSY, listOf(num(POINTER_TIMEOUT / 1000)))
                sleep(POINTER_POLL)
                watchTouch()
            }
        } finally {
            stats.status = null
            emit()
        }
        log("log_touch_back")
        unsettledSince = null
    }

    private fun requireGameOnTop() {
        if (!io.gate.gameOnTop()) {
            io.gate.requireService()
            if (shopSeenUnderLateEvent()) return
            val top = io.gate.requireService()
            log("log_gate_blocked", listOf(top ?: "none"), Level.WARN)
            for (e in io.gate.recentEvents()) trace { "window $e" }
            throw BotError(if (top == ForegroundGate.NO_SIGNAL) StopReason.GAME_NO_SIGNAL else StopReason.GAME_NOT_ON_TOP)
        }
    }

    private fun shopSeenUnderLateEvent(): Boolean {
        val token = io.gate.staleToken() ?: return false
        repeat(GAME_SEEN_FRAMES) {
            if (haltNow()) throw StopRequested()
            sleep(GAME_SEEN_EVERY)
            if (io.gate.gameOnTop()) return true
            io.gate.requireService()
            if (io.gate.staleToken() != token) return false
            val img = try { io.frames.peek() } catch (e: BotError) { null } ?: return false
            if (!vision.isShop(img)) return false
        }
        io.gate.requireService()
        if (!io.gate.confirmGame(token)) return false
        trace { "gate: the shop shows in $GAME_SEEN_FRAMES frames under a late window event: reopened" }
        return true
    }

    private fun ready(check: ((Img) -> Boolean)?): Img {
        var img: Img
        do {
            waitPointer()
            img = grab()
        } while (touchBusy())
        requireGameOnTop()
        if (check != null) waitBack(img, check)
        return img
    }

    private fun waitBack(first: Img, wanted: (Img) -> Boolean) {
        if (wanted(first) && (spinner.totalMs == spinnerKnown || !vision.isShop(first))) return looked(false)
        listEnd = null
        val away = Away(started = unsettledSince ?: gameTime().also { unsettledSince = it })
        var img = first
        while (!vision.isShop(img)) {
            if (stopRequested) throw StopRequested()
            if (!keepWaiting(away, img)) throw notAnswered(StopReason.SCREEN_CHANGED, away.wasLost, img, "screen_changed")
            nap(POLL_MS)
            img = grab()
            if (wanted(img)) break
        }
        gameInSight(away)
        if (!vision.isShop(img)) return
        val unsettled = unsettledSince
        if (unsettled != null && gameTime() - unsettled >= UNKNOWN_WAIT) {
            throw notAnswered(StopReason.SCREEN_CHANGED, false, img, "screen_changed")
        }
        expected.fill(null)
        spinnerKnown = spinner.totalMs
        throw ShopWasAway()
    }

    private fun notAnswered(reason: StopReason, connectionLost: Boolean, img: Img, tag: String): BotError {
        val path = save(img, tag)
        if (connectionLost) return BotError(StopReason.CONNECTION, listOf(reason.key, path), path)
        return BotError(reason, listOf(path), path)
    }

    private fun needShop(img: Img) = waitBack(img, vision::isShop)

    private fun <T> againWhenBack(action: () -> T): T {
        while (true) {
            try {
                return action()
            } catch (_: ShopWasAway) {
                trace { "the shop was away: starting this step again" }
            }
        }
    }

    private fun looked(covered: Boolean) {
        loss?.look(gameTime(), covered)
    }

    private fun gameInSight(away: Away) {
        looked(false)
        if (away.isSlow || away.lost != null) trace.screen("shop_or_popup")
        if (!away.back()) return
        unsettledSince = null
        log("log_reconnected")
    }

    private fun answerConnectionMessage(away: Away, img: Img) {
        val t = now()
        var message = loss?.takeIf { away.lost != null || !it.isOver(gameTime()) }
        if (message != null && t - message.since >= CONNECTION_WAIT) {
            if (!vision.isConnectionError(grab())) return
        } else {
            if (message != null && t - message.tapped < CONNECTION_TAP_EVERY) return
            tapRetryable(Button.CONNECTION_TAP, check = null, again = vision::isConnectionError)
                ?: return trace.heldBack(Button.CONNECTION_TAP.name, "the message is gone")
            message = message ?: Loss(now(), gameTime())
            message.tap(now(), gameTime())
        }
        if (away.lost == null) {
            listEnd = null
            log(if (away.afterConfirm) "log_connection_lost" else "log_connection_lost_btn", level = Level.WARN)
            save(img, "connection_error")
        }
        loss = message
        away.lostWith(message)
    }

    private fun keepWaiting(away: Away, img: Img): Boolean {
        val covered = vision.isShopCovered(img)
        looked(covered || away.lost != null)
        val isMessage = covered && vision.isConnectionError(img)
        val confirmed = if (isMessage) away.confirmMessage(img) else { away.clearMessage(); false }
        if (confirmed) {
            trace.screen("connection")
            answerConnectionMessage(away, img)
        }
        return !away.isOver(away.coverOf(img, covered), confirmed)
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

    /** Null when the tap was held back: the caller logs why, because only it knows. */
    private fun click(b: Button, rowY: Int = 0, check: ((Img) -> Boolean)?, beforeTap: (() -> Boolean)? = null,
                      again: ((Img) -> Boolean)? = null, attempt: String? = null): TapResult? {
        sleep(plan.delayMs())
        val newest = ready(check)
        if (again != null && !again(newest)) return null
        val (bx, by) = plan.tapPoint(b, rowY)
        if (beforeTap != null && !beforeTap()) return null
        val hold = plan.holdMs()
        val (dx, dy) = toDevice(bx, by)
        requireGameOnTop()
        gestures++
        val start = now()
        val r = io.tapper.tap(dx, dy, hold)
        trace.tap(b.name, bx, by, Pair(dx, dy), pictureMs, start, hold, r, attempt)
        if (r == TapResult.NOT_SENT) io.gate.requireService()
        return r
    }

    private fun tapRetryable(b: Button, rowY: Int = 0, check: ((Img) -> Boolean)?, again: ((Img) -> Boolean)? = null,
                             attempt: String? = null): TapResult? {
        val first = click(b, rowY, check, again = again, attempt = attempt)
        if (first != TapResult.NOT_SENT) return first
        val second = click(b, rowY, check, again = again, attempt = attempt)
        if (second == TapResult.NOT_SENT) throw BotError(StopReason.TAP_FAILED)
        return second
    }

    private fun swipe(x: Double, y0: Double, y1: Double, durationMs: Long) {
        repeat(2) {
            val a = toDevice(x, y0)
            val b = toDevice(x, y1)
            requireGameOnTop()
            gestures++
            val start = now()
            val r = io.tapper.drag(a.first, a.second, b.second, durationMs)
            trace { "swipe x=${f1(x)} y ${f1(y0)} -> ${f1(y1)} in $durationMs ms took ${now() - start} ms -> $r" }
            if (r != TapResult.NOT_SENT) return
            io.gate.requireService()
            if (it == 0) ready(vision::isShop)
        }
        throw BotError(StopReason.TAP_FAILED)
    }

    private fun wheel(notches: Int, durationMs: Long) {
        val lx = plan.listPoint.first.toDouble()
        val x = plan.scrollJitter(lx)
        val y0 = plan.scrollJitter(plan.listPoint.second.toDouble()).coerceIn(0.0, (vision.layout.baseH - 1).toDouble())
        val step = 60.0 * abs(notches).coerceIn(1, MAX_NOTCHES)
        val y1 = (if (notches > 0) y0 + step else y0 - step).coerceIn(0.0, (vision.layout.baseH - 1).toDouble())
        swipe(x, y0, y1, durationMs)
    }

    private fun drag(by0: Int, by1: Int) {
        val lx = plan.listPoint.first.toDouble()
        val (y0, y1) = TapPlan.shiftDragY(by0.toDouble(), by1.toDouble(), plan.scrollShift(), (vision.layout.baseH - 1).toDouble())
        swipe(plan.scrollJitter(lx), y0, y1, TapPlan.SWIPE_RETRY_MS)
    }

    private fun waitStable(timeout: Long = LIST_WAIT, interval: Long = STABLE_POLL_MS, want: ListPos? = null): StableResult {
        val started = gameTime()
        val deadline = started + timeout
        var prevImg: Img? = null
        var prevAt = started
        var prev: ShortArray? = null
        var calm = 0
        var fresh = 0
        var cached = 0
        var img = grab()
        while (gameTime() < deadline) {
            if (haltNow()) throw StopRequested()
            val t = gameTime()
            val same = img === prevImg
            val still: Boolean
            if (same) {
                cached++
                still = t - prevAt >= STATIC_FRAME_MS
            } else {
                fresh++
                prevImg = img
                prevAt = t
                val small = vision.motionSignature(img)
                calm = if (prev != null && vision.motionDiff(small, prev) < ShopLayout.STILL_DIFF) calm + 1 else 0
                prev = small
                still = calm >= 2
            }
            if (want != null && !same && !vision.isShop(img)) return StableResult(img, fresh, cached)
            if (still && (want == null || vision.listPosition(img) == want || t - started >= SCROLL_BOUNCE_WAIT)) {
                return StableResult(img, fresh, cached)
            }
            nap(interval)
            img = grab()
        }
        trace { "the list still moves after $timeout ms" }
        return StableResult(img, fresh, cached)
    }

    private fun waitSettled(point: Pair<Int, Int>, timeout: Long = SETTLE_WAIT, interval: Long = SETTLE_POLL_MS,
                            firstFrame: Img? = null, notBefore: Long = 0): Img? {
        var prev: Img? = null
        var prevAt = gameTime()
        var first = firstFrame
        var calm = 0
        val deadline = gameTime() + timeout
        while (gameTime() < deadline) {
            val at = gameTime()
            val cur = first ?: grab()
            first = null
            val still: Boolean
            if (cur === prev) {
                still = at - prevAt >= STATIC_FRAME_MS
            } else {
                calm = if (prev != null && vision.settleDiff(prev, cur, point) < ShopLayout.SETTLE_CALM) calm + 1 else 0
                prev = cur
                prevAt = at
                still = calm >= 2
            }
            if (still && at >= notBefore) return cur
            nap(interval)
        }
        trace { "the button at $point still moves after $timeout ms" }
        return prev
    }

    private fun readSteady(which: Int, first: Img? = null, timeout: Long = READ_WAIT): Long? {
        val t0 = gameTime()
        var img = first
        var frames = 0
        val vals = ArrayDeque<Long?>()
        var deadline = gameTime() + timeout
        var bannerExtended = false
        var boxes: Pair<Rect, Rect>? = null
        var prevImg: Img? = null
        var prevVal: Long? = null
        try {
            while (true) {
                if (haltNow()) throw StopRequested()
                val im = img ?: grab()
                img = null
                frames++
                val same = im === prevImg
                val v = if (same) prevVal else {
                    prevImg = im
                    needShop(im)
                    resource(im, which).also { prevVal = it }
                }
                vals.addLast(v)
                if (vals.size > 3) vals.removeFirst()
                if (vals.size == 3 && vals[0] != null && vals.all { it == vals[0] }) {
                    trace { "read ${NUMBERS[which]}=${vals[0]} in ${gameTime() - t0} ms" }
                    return vals[0]
                }
                if (gameTime() >= deadline) {
                    if (!bannerExtended) boxes = vision.resourceBoxes(im)
                    if (!bannerExtended && boxes == null) {
                        bannerExtended = true
                        deadline = gameTime() + BANNER_EXTEND_MS
                        stats.status = "wait_banner"
                        log("wait_banner", level = Level.WARN)
                        emit()
                    } else {
                        break
                    }
                }
                if (same) nap(POLL_MS) else if (bannerExtended) nap(BANNER_POLL_MS)
            }
        } finally {
            if (bannerExtended) {
                stats.status = null
                emit()
            }
        }
        trace {
            val place = (boxes ?: prevImg?.let(vision::resourceBoxes))?.let { if (which == 0) it.first else it.second }?.let { "in (${it.x0}, ${it.y0})-(${it.x1}, ${it.y1})" }
            "read ${NUMBERS[which]} failed after ${gameTime() - t0} ms, $frames looks, ${place ?: "gold and Skystone icons not seen"}"
        }
        return null
    }

    private fun numberError(which: Int, seen: Long?, worked: Long?, img: Img? = null) {
        stats.numberErrors += 1
        trace { "$NUMBER_ERROR ${NUMBERS[which]} seen=$seen expected=$worked" }
        val error = if (seen == null) NumberError.UNREAD else NumberError.DIFFERS
        if (!numberErrorsLogged.add(which to error)) return
        io.diag.keep(img ?: nextPicture(), error.tag)
        val name = if (which == 0) "gold" else "skystone"
        when {
            seen != null -> log("log_number_differs", listOf(name, num(seen), num(worked)), Level.WARN)
            worked != null -> log("log_number_unread", listOf(name, num(worked)), Level.WARN)
            else -> log("log_number_unknown", listOf(name), Level.WARN)
        }
    }

    private fun baseline(which: Int, img: Img? = null) {
        val exp = expected[which]
        if (img != null && exp != null && vision.isShop(img)) {
            val quick = resource(img, which, exp)
            if (quick == exp) return setResource(which, quick)
        }
        val wasUnread = (which to NumberError.UNREAD) in numberErrorsLogged
        val v = readSteady(which, img, if (wasUnread) READ_WAIT_AGAIN else READ_WAIT)
        val isWrong = v == null || (exp != null && v < exp)
        if (isWrong) numberError(which, v, exp)
        setResource(which, if (isWrong) exp else v)
    }

    private enum class Status { OK, MISMATCH, UNREAD, TIMEOUT, CONNECTION, POPUP_OPEN }

    private data class Result(val status: Status, val img: Img?, val value: Long?, val waitedMs: Long = 0)

    private fun waitResult(which: Int, expected: Long?, settledOk: (Img) -> Boolean, before: Long?, away: Away,
                           firstFrame: Img, popupOpen: (Img) -> Boolean, proven: (Img) -> Boolean = { true }): Result {
        var prev: ShortArray? = null
        var first: Img? = firstFrame
        val vals = ArrayDeque<Long?>()
        var last: Long? = null
        var since: Long? = null
        var readAny = false
        val start = gameTime()
        var deadline = start + SERVER_TIMEOUT
        var img: Img? = null

        fun done(status: Status, im: Img?, v: Long?) = Result(status, im, v, gameTime() - start)
        var prevImg: Img? = null
        var shopSeen: Boolean? = null
        var settled: Boolean? = null
        var proved: Boolean? = null
        while (gameTime() < deadline && (away.lost != null || gameTime() - away.started < UNKNOWN_WAIT)) {
            if (haltNow()) throw StopRequested()
            val im = first ?: grab()
            first = null
            img = im
            val sameImg = im === prevImg
            val calm: Boolean
            if (sameImg) {
                calm = true
            } else {
                prevImg = im
                shopSeen = null
                settled = null
                proved = null
                val small = vision.motionSignature(im)
                calm = prev != null && vision.motionDiff(small, prev) < ShopLayout.STILL_DIFF
                prev = small
            }
            val inShop = (calm || away.lost != null) && (shopSeen ?: vision.isShop(im).also { shopSeen = it })
            if (inShop) gameInSight(away)
            if (!(calm && inShop && (settled ?: settledOk(im).also { settled = it }))) {
                vals.clear(); since = null; readAny = false
                if (!inShop && popupOpen(im)) return done(Status.POPUP_OPEN, im, null)
                if (inShop || !vision.isShopCovered(im)) {
                    away.forgetCover()
                    looked(false)
                } else if (keepWaiting(away, im)) deadline = gameTime() + SERVER_TIMEOUT
                else break
                nap(POLL_MS)
                continue
            }
            val t = gameTime()
            val sure = proved ?: proven(im).also { proved = it }
            val s0 = since ?: t
            since = if (sure) s0 else null
            val v = if (sameImg && vals.isNotEmpty()) vals.last() else resource(im, which, expected)
            if (v != null) {
                last = v
                readAny = true
            }
            vals.addLast(v)
            if (vals.size > 3) vals.removeFirst()
            val full = vals.size == 3
            val steady = if (full && vals[0] != null && vals.all { it == vals[0] }) vals[0] else null
            if (full && sure && expected == null) return done(Status.OK, im, steady)
            if (full && expected != null && vals.all { it == expected }) return done(Status.OK, im, expected)
            val pending = steady != null && expected != null && before != null && expected < steady && steady <= before
            if (sure && steady != null && !pending && t - s0 > MISMATCH_AFTER) return done(Status.MISMATCH, im, steady)
            if (sure && !readAny && t - s0 > UNREAD_AFTER) return done(Status.UNREAD, im, null)
            nap(POLL_MS)
        }
        val provedAt = since
        val end = img
        if (end != null && provedAt != null && gameTime() - provedAt > MISMATCH_AFTER) {
            return done(if (last == null) Status.UNREAD else if (last == expected) Status.OK else Status.MISMATCH, end, last)
        }
        return done(if (away.wasLost) Status.CONNECTION else Status.TIMEOUT, end, last)
    }

    private fun timeUp(): Boolean = limits.maxMinutes > 0 && stats.elapsedMs(io.clock) >= limits.maxMinutes * 60_000L

    private fun checkTimeLimit() {
        if (timeUp()) throw BotError(StopReason.SHOP_TIME_UP)
    }

    private fun limitBeforeRefresh(): Stop? {
        if (limits.hasRefreshLimit && stats.refreshes >= limits.refreshCap) {
            return Stop(StopReason.MAX_REFRESHES, listOf(num(limits.refreshCap.toLong())))
        }
        val sky = stats.skystone
        if (sky != null && sky < REFRESH_COST) return Stop(StopReason.SKYSTONE_SHORT)
        if (targets.isNotEmpty() && targets.all { limits.maxFor(it) > 0 && (stats.bought[it] ?: 0) >= limits.maxFor(it) }) {
            return Stop(StopReason.ALL_BOUGHT)
        }
        return null
    }

    private fun canBuy(item: Item): Pair<Boolean, Stop?> {
        val cap = limits.maxFor(item)
        if (cap > 0 && (stats.bought[item] ?: 0) >= cap) return Pair(false, null)
        val gold = stats.gold
        if (gold != null && gold < item.price) return Pair(false, Stop(StopReason.GOLD_SHORT, listOf(item.displayName)))
        return Pair(true, null)
    }

    private fun ensureShop() {
        val deadline = gameTime() + OPEN_SHOP_WAIT
        while (true) {
            if (haltNow()) throw StopRequested()
            val img = grab()
            if (vision.isShop(img)) return
            if (gameTime() > deadline) {
                val path = save(img, "not_shop")
                throw BotError(StopReason.NOT_SHOP, listOf(path), path)
            }
            nap(OPEN_SHOP_POLL_MS)
        }
    }

    /** The server may answer right after its spinner: the button gets a new wait. */
    private fun mayStillAnswer(): Boolean = gameTime() - spinner.goneAt < ANSWER_WAIT

    private fun mayGoOn(): Boolean = !stopRequested && !timeUp()

    private fun leaveIfAsked() {
        if (stopRequested) throw StopRequested()
        checkTimeLimit()
    }

    private fun waitAnswer(b: Button, step: Step, away: Away, done: (Img) -> Boolean, offered: (Img) -> Boolean, same: (Img) -> Boolean,
                           taps: Taps = Taps(gameTime()), firstFrame: Img? = null, tapAgain: ((Img) -> Boolean, String) -> Boolean): Img? {
        var next = firstFrame
        fun noAnswer(waited: Long) {
            if (taps.unansweredLogged != taps.count) trace.noAnswer(b.name, waited, taps.attempt)
            taps.unansweredLogged = taps.count
        }
        fun gaveUp(): Img? = if (step == Step.OPEN && away.wasLost) throw ShopWasAway() else null
        while (true) {
            val img = next ?: grab()
            next = null
            val closed = done(img)
            val looked = gameTime()
            val seen = closed || offered(img)
            val t = gameTime()
            if (seen) {
                gameInSight(away)
                val missed = taps.missedSince
                if (closed) {
                    taps.missedSince = missed ?: t
                    return img
                }
                if (mayStillAnswer() && t - away.started >= UNKNOWN_WAIT) return gaveUp()
                if (missed != null && t - missed >= BUTTON_GONE) taps.offeredSince = t
                taps.missedSince = null
                if (t - taps.offeredSince >= ANSWER_WAIT && !mayStillAnswer()) {
                    noAnswer(t - taps.offeredSince)
                    if (taps.count < TAPS && !(taps.refused && step == Step.CONFIRM)) {
                        taps.refused = false
                        var why = ""
                        val sent = tapAgain({ newest ->
                            next = newest
                            if (done(newest)) false.also { why = "answered meanwhile" }
                            else if (!offered(newest) || mayStillAnswer()) false.also { why = "the button is covered or gone" }
                            else same(newest).also { taps.refused = !it; why = "stop asked, or not the same item, popup or balance as before" }
                        }, "${taps.count + 1}/$TAPS")
                        if (!sent && why != taps.heldBack) trace.heldBack(b.name, why)
                        taps.heldBack = if (sent) null else why
                        if (sent) {
                            taps.count++
                            taps.offeredSince = gameTime()
                            away.started = taps.offeredSince
                            next = null
                        }
                        if (!taps.refused) continue
                        next = null
                    }
                    val giveUp = taps.refused && step == Step.OPEN && (away.wasLost || !mayGoOn())
                    if (giveUp || t - taps.first >= step.atLeast) {
                        return gaveUp()
                    }
                }
            } else {
                val missed = taps.missedSince ?: t
                taps.missedSince = missed
                if (haltNow()) {
                    if (step != Step.CANCEL) throw StopRequested()
                    if (t - missed >= BUTTON_GONE) return null
                }
                if (!keepWaiting(away, img)) {
                    if (away.wasLost && step != Step.CANCEL) throw ConnectionStayedLost()
                    return null
                }
            }
            nap(POLL_MS - (t - looked))
        }
    }

    private fun clickUntil(b: Button, stuck: StopReason, tag: String, rowY: Int = 0, same: (Img) -> Boolean = { true },
                           cond: (Img) -> Boolean): Img {
        tapRetryable(b, rowY, check = vision::isShop, attempt = "1/$TAPS")
        var connectionLost = false
        val img = try {
            waitAnswer(b, Step.OPEN, Away(), cond, vision::isShop, { mayGoOn() && same(it) }) { again, attempt ->
                tapRetryable(b, rowY, check = null, again = again, attempt = attempt) != null
            }
        } catch (_: ConnectionStayedLost) {
            connectionLost = true
            null
        }
        if (img != null) return img.also {
            popupSeenAt = gameTime()
            trace.screen(if (b == Button.BUY_ROW) "popup_buy" else "popup_refresh")
        }
        leaveIfAsked()
        throw notAnswered(stuck, connectionLost, nextPicture(), tag)
    }

    private fun buttonSeen(settled: Img?, point: Pair<Int, Int>, onDiff: (Double) -> Unit = {}) = { im: Img ->
        (settled == null || vision.settleDiff(settled, im, point).also(onDiff) <= BUTTON_DIFF) && !vision.isConnectionError(im)
    }

    private fun isClosed(img: Img, isPopup: (Img) -> Boolean): Boolean = !isPopup(img) && !vision.isConnectionError(img)

    private fun closePopup(b: Button, isPopup: (Img) -> Boolean, check: (Img) -> Boolean = isPopup): Boolean {
        return try {
            val settled = waitSettled(plan.point(b))
            tapRetryable(b, check = check, attempt = "1/$TAPS")
            val closed = waitAnswer(b, Step.CANCEL, Away(), { isClosed(it, isPopup) }, buttonSeen(settled, plan.point(b)), { settled != null }) { again, attempt ->
                tapRetryable(b, check = null, again = again, attempt = attempt) != null
            } != null
            if (closed) trace.screen("popup_closed")
            closed
        } catch (_: ShopWasAway) {
            true
        } catch (_: ConnectionStayedLost) {
            false
        } catch (_: StopRequested) {
            false
        }
    }

    private fun uncertainTap(kind: Kind, name: String?): BotError {
        val path = try {
            save(nextPicture(), "${kind.key}_unverified")
        } catch (e: BotError) {
            if (e.reason != StopReason.A11Y_DISCONNECTED) throw e
            "-"
        }
        if (kind == Kind.BUY) return BotError(StopReason.UNCERTAIN_BUY, listOf(name ?: "", path), path)
        return BotError(StopReason.UNCERTAIN_REFRESH, listOf(path), path)
    }

    private fun tapConfirm(b: Button, kind: Kind, isPopup: (Img) -> Boolean, check: (Img) -> Boolean,
                           beforeTap: () -> Boolean, name: String?, count: () -> Unit, popup: Img, firstCheck: (Img) -> Boolean = check,
                           prove: (Img, Away, (Img) -> Boolean) -> Result): Result? {
        // A popup still opening can give a reference picture that no later one matches: then no Confirm is ever repeated.
        val settled = waitSettled(plan.point(b), firstFrame = popup, notBefore = popupSeenAt + CONFIRM_AFTER_SEEN)
        fun heldBack(): Result? = null.also { trace.heldBack(b.name, RunTrace.STOPPED) }
        if (!beforeTap()) return heldBack()
        val settledClear = settled == null || check(settled)
        var passed: Img? = null
        val passes = { im: Img -> firstCheck(im).also { if (it) passed = im } }
        when (click(b, check = passes, beforeTap = beforeTap, attempt = "1/$TAPS") ?: return heldBack()) {
            TapResult.NOT_SENT -> throw BotError(StopReason.TAP_FAILED)
            TapResult.CANCELLED -> {
                stats.unverified += 1
                count()
                throw uncertainTap(kind, name)
            }
            TapResult.COMPLETED -> {}
        }
        // A button that settled under a cover matches no later picture either.
        val reference = if (settledClear) settled else passed
        val unpaid = { im: Img ->
            reference != null && check(im) && vision.balanceDiff(reference, im) <= BALANCE_DIFF && mayGoOn()
        }
        var diff = 0.0
        var matchedAt: Long? = null
        val offered = buttonSeen(reference, plan.point(b)) { diff = it }
        val away = Away(afterConfirm = true)
        val taps = Taps(gameTime())
        val stillOffered = { im: Img -> offered(im).also { if (it) matchedAt = gameTime() } }
        var openAgain: Img? = null
        confirming = true
        try {
            while (true) {
                val after = waitAnswer(b, Step.CONFIRM, away, { isClosed(it, isPopup) }, stillOffered, unpaid, taps, openAgain) { again, attempt ->
                    val r = click(b, check = null, again = again, attempt = attempt)
                    if (r == TapResult.CANCELLED) throw uncertainTap(kind, name)
                    r != null
                }
                trace.screen(if (after != null) "popup_closed" else "popup_still_open")
                if (after == null) {
                    if (reference != null && diff > BUTTON_DIFF) {
                        save(reference, "confirm_reference")
                        trace {
                            val last = matchedAt?.let { "last matched ${RunTrace.seconds(it - taps.first)} s after the first tap" } ?: "never matched"
                            "tap ${b.name} held back: button differs from the reference by ${"%.1f".format(Locale.ROOT, diff)} (limit $BUTTON_DIFF), $last"
                        }
                    }
                    return Result(Status.POPUP_OPEN, null, null)
                }
                val res = prove(after, away) { offered(it) && isPopup(it) }
                if (res.status != Status.POPUP_OPEN) return res
                trace.screen("popup_open_again")
                openAgain = res.img
            }
        } catch (_: ConnectionStayedLost) {
            return Result(Status.CONNECTION, null, null)
        } catch (e: Throwable) {
            stats.unverified += 1
            count()
            if (e is StopRequested) log("log_stop_unconfirmed", level = Level.WARN)
            throw e
        } finally {
            confirming = false
            spinnerKnown = spinner.totalMs
        }
    }

    private fun scrollList(toTop: Boolean, onArrive: ((Img) -> Img)?, start: Img?): Img {
        val want = if (toTop) ListPos.TOP else ListPos.BOTTOM
        val notches = if (toTop) MAX_NOTCHES else -MAX_NOTCHES
        var img = start ?: run {
            listEnd = null
            waitStable().img
        }
        var swiped = false
        var settled: StableResult? = null
        var settleMs = 0L
        for (attempt in 0 until SCROLL_TRIES) {
            if (haltNow()) throw StopRequested()
            val seen = vision.listPosition(img)
            if (swiped) {
                val s = settled
                trace {
                    val base = "list at the ${seen.name.lowercase()} $settleMs ms after the swipe to the ${want.name.lowercase()}"
                    if (seen == want) base
                    else "$base (fresh=${s?.fresh ?: 0}, cached=${s?.cached ?: 0}, coins=[${vision.coinYs(img).joinToString(",")}])"
                }
            }
            if (seen == want && (swiped || listEnd == want)) {
                if (onArrive != null) img = onArrive(img)
                if (vision.listPosition(img) == want) return img
                listEnd = null
                swiped = false
                continue
            }
            sleep(plan.delayMs())
            val beforeSwipe = ready(vision::isShop)
            if (swiped && vision.listPosition(beforeSwipe) == want) {
                img = beforeSwipe
                if (onArrive != null) img = onArrive(img)
                if (vision.listPosition(img) == want) return img
                listEnd = null
                swiped = false
                continue
            }
            if (attempt < 4) wheel(notches, if (attempt == 0) TapPlan.SWIPE_MS else TapPlan.SWIPE_RETRY_MS)
            else if (toTop) drag(vision.layout.DRAG_Y.first, vision.layout.DRAG_Y.second)
            else drag(vision.layout.DRAG_Y.second, vision.layout.DRAG_Y.first)
            listEnd = want
            swiped = true
            val settleStart = gameTime()
            val res = waitStable(want = want)
            settled = res
            img = res.img
            settleMs = gameTime() - settleStart
        }
        val path = save(img, "scroll_${want.name.lowercase()}_failed")
        throw BotError(if (toTop) StopReason.SCROLL_TOP else StopReason.SCROLL_BOTTOM, listOf(path), path)
    }

    private fun scanAndBuy(start: Img, listEnd: ListPos, boughtInRound: MutableSet<Item>): Pair<Img, Stop?> {
        var img = start
        val blocked = mutableSetOf<Item>()
        val boughtRows = mutableListOf<Int>()
        var stop: Stop? = null
        repeat(6) {
            if (haltNow()) throw StopRequested()
            needShop(img)
            var todo: Triple<Item, Int, Double>? = null
            for (key in targets) {
                if (key in blocked) continue
                val (hits, im) = availableRows(img, key, boughtRows, boughtInRound)
                img = im
                if (hits.isEmpty()) continue
                baseline(0, img)
                val (ok, reason) = canBuy(key)
                if (!ok) {
                    blocked.add(key)
                    if (reason != null) {
                        log("log_skip", listOf(key.displayName, reason.reason.key), Level.WARN)
                        stop = stop ?: reason
                    }
                    continue
                }
                todo = Triple(key, hits[0].second, hits[0].first)
                break
            }
            val t = todo ?: run {
                runCatching { onActivity() }
                return Pair(img, stop)
            }
            val before = img
            save(img, "buy_${t.first.key}_decision")
            img = buy(t.first, t.second, t.third, listEnd)
            boughtRows.add(t.second)
            boughtInRound.add(t.first)
            img = waitRestored(before, img, t.second, boughtRows)
        }
        runCatching { onActivity() }
        return Pair(img, stop)
    }

    private fun availableRows(start: Img, item: Item, boughtRows: List<Int>,
                              boughtInRound: Set<Item> = emptySet()): Pair<List<Pair<Double, Int>>, Img> {
        var img = start
        val hits = vision.findItem(img, item)
        var rows = hits.filter { it.available }.map { Pair(it.score, it.buyY) }
        val doubtful = hits.filter { h -> !h.available && boughtRows.all { abs(h.buyY - it) > ROW_TOL } }.map { it.buyY }
        if (rows.isNotEmpty() || doubtful.isEmpty() || item in boughtInRound) return Pair(rows, img)
        val deadline = gameTime() + SOLD_RECHECK
        while (gameTime() < deadline && !haltNow()) {
            nap(POLL_MS)
            img = grab()
            rows = vision.findItem(img, item).filter { it.available }.map { Pair(it.score, it.buyY) }
            if (rows.isNotEmpty()) {
                trace { "${item.key}: Buy at y=$doubtful looked sold, available again on a newer frame" }
                save(img, "${item.key}_available_again")
                return Pair(rows, img)
            }
        }
        needShop(img)
        return Pair(emptyList(), img)
    }

    private fun waitRestored(before: Img, start: Img, by: Int, bought: List<Int>): Img {
        var img = start
        val skip = listOf(by) + bought
        fun other(buyY: Int) = skip.all { abs(buyY - it) > ROW_TOL }
        val expect = vision.rowStates(before).filterKeys { other(it) }
        val ref = vision.rowIcons(before).filterKeys { other(it + vision.layout.COIN_TO_BUY) }
        val t0 = gameTime()
        while (true) {
            val changed = expect.filter { (y, ok) -> vision.buyAvailable(img, y) != ok }.keys
            val covered = vision.iconsChanged(ref, vision.rowIcons(img))
            if (changed.isEmpty() && !covered) {
                val waited = gameTime() - t0
                if (waited > 10) {
                    trace { "list back to normal ${waited}ms after buying (rows at y=$by)" }
                    save(img, "after_buy_back_to_normal")
                }
                return img
            }
            if (haltNow()) throw StopRequested()
            if (gameTime() - t0 > POST_BUY_SETTLE) {
                val path = save(img, "after_buy")
                trace { "list not back to normal ${POST_BUY_SETTLE}ms after buying: Buy changed at $changed, icons covered=$covered ($path)" }
                return img
            }
            nap(POLL_MS)
            img = grab()
        }
    }

    private fun buy(item: Item, by: Int, score: Double, listEnd: ListPos): Img {
        checkTimeLimit()
        val name = item.displayName
        val goldBefore = stats.gold
        trace { "found ${item.key} at y=$by score=${f2(score)} limit=${f2(ShopLayout.ITEM_THRESHOLD)}" }

        val sameRow = { im: Img -> vision.findItem(im, item).any { it.available && abs(it.buyY - by) <= ROW_TOL } }
        var popup = clickUntil(Button.BUY_ROW, StopReason.NO_BUY_POPUP, "buy_no_popup", by, sameRow, vision::isBuyPopup)
        var itemScore = vision.popupItemScore(popup, item)
        val deadline = gameTime() + POPUP_RECHECK
        while (itemScore < ShopLayout.POPUP_ITEM_THRESHOLD && gameTime() < deadline) {
            nap(POLL_MS)
            val im = grab()
            if (vision.isBuyPopup(im)) {
                popup = im
                itemScore = vision.popupItemScore(im, item)
                if (itemScore >= ShopLayout.POPUP_ITEM_THRESHOLD) {
                    trace { "buy popup: ${item.key} matched ${f2(itemScore)} once the popup finished opening" }
                }
            }
        }
        fun cancelWrongItem(im: Img, score: Double): BotError {
            trace { "buy popup: not ${item.key}, score=${f2(score)} limit=${f2(ShopLayout.POPUP_ITEM_THRESHOLD)}" }
            val path = save(im, "buy_wrong_item")
            val closed = closePopup(Button.BUY_CANCEL, vision::isBuyPopup, vision::isBuyPopupClear)
            return BotError(if (closed) StopReason.WRONG_ITEM else StopReason.WRONG_ITEM_OPEN, listOf(name, f2(score), path), path)
        }
        // A loading overlay can hide the item: the check before Confirm waits for it.
        if (itemScore < ShopLayout.POPUP_ITEM_THRESHOLD && vision.isBuyPopupClear(popup)) throw cancelWrongItem(popup, itemScore)
        fun clearScore(im: Img) = if (vision.isBuyPopupClear(im)) vision.popupItemScore(im, item) else null
        val samePopup = { im: Img -> clearScore(im).let { it != null && it >= ShopLayout.POPUP_ITEM_THRESHOLD } }
        var wrongSince: Long? = null
        // Only before the first Confirm: once it is sent, another item must not end the wait for the answer.
        val sameOrWrong = { im: Img ->
            val score = clearScore(im)
            val same = score != null && score >= ShopLayout.POPUP_ITEM_THRESHOLD
            if (same || score == null) wrongSince = null
            else if (gameTime() - (wrongSince ?: gameTime().also { wrongSince = it }) >= POPUP_RECHECK) throw WrongItem(im, score)
            same
        }
        save(popup, "buy_${item.key}_popup")

        val exp = goldBefore?.minus(item.price)
        val res = if (haltNow()) null else try {
            tapConfirm(Button.BUY_CONFIRM, Kind.BUY, vision::isBuyPopup, samePopup, { !haltNow() && !timeUp() }, name,
                { countBuy(item) }, popup, sameOrWrong) { after, away, popupOpen ->
                waitResult(0, exp, { im -> !vision.buyAvailable(im, by) }, goldBefore, away, after, popupOpen) {
                    vision.listPosition(it) == listEnd
                }
            }
        } catch (e: WrongItem) {
            throw cancelWrongItem(e.img, e.score)
        }
        if (res == null) {
            closePopup(Button.BUY_CANCEL, vision::isBuyPopup)
            if (!haltNow()) checkTimeLimit()
            throw StopRequested()
        }
        if (res.status == Status.POPUP_OPEN) {
            stats.unverified += 1
            emit()
            val path = save(nextPicture(), "buy_popup_stuck")
            throw BotError(StopReason.BUY_POPUP_STUCK, listOf(num(TAPS.toLong())), path)
        }
        try {
            return confirm(Kind.BUY, res, 0, goldBefore, exp, "buy_${item.key}", name)
        } finally {
            countBuy(item)
        }
    }

    private fun countBuy(item: Item) {
        stats.bought[item] = (stats.bought[item] ?: 0) + 1
        stats.goldSpent += item.price
        log("log_bought", listOf(item.displayName, num((stats.bought[item] ?: 0).toLong())), Level.BUY)
        emit()
    }

    private fun countRefresh() {
        stats.refreshes += 1
        stats.skystoneSpent += REFRESH_COST
        emit()
    }

    private fun refresh(bottom: Img, iconsBefore: Map<ListPos, Map<Int, Img>>): Img {
        val newList = { im: Img ->
            val b = iconsBefore[vision.listPosition(im)]
            b != null && vision.iconsChanged(b, vision.rowIcons(im))
        }
        val stoneBefore = stats.skystone
        save(bottom, "refresh_before")
        if (stopRequested) throw StopRequested()
        checkTimeLimit()
        val popup = clickUntil(Button.REFRESH_BTN, StopReason.NO_REFRESH_POPUP, "refresh_no_popup", cond = vision::isRefreshPopup)
        val exp = stoneBefore?.minus(REFRESH_COST)
        val res = if (stopRequested) null else
            tapConfirm(Button.REFRESH_CONFIRM, Kind.REFRESH, vision::isRefreshPopup, vision::isRefreshPopupClear,
                { !stopRequested && !timeUp() }, null, ::countRefresh, popup) { after, away, popupOpen ->
                listEnd = if (io.touch.active()) ListPos.TOP else null
                waitResult(1, exp, newList, stoneBefore, away, after, popupOpen)
            }
        if (res == null) {
            noticeStop()
            closePopup(Button.REFRESH_CANCEL, vision::isRefreshPopup)
            log("log_refresh_cancelled", level = Level.WARN)
            if (!stopRequested) checkTimeLimit()
            throw StopRequested()
        }
        if (res.status == Status.POPUP_OPEN) {
            stats.unverified += 1
            emit()
            val path = save(nextPicture(), "refresh_popup_stuck")
            throw BotError(StopReason.REFRESH_POPUP_STUCK, listOf(num(TAPS.toLong()), path), path)
        }
        try {
            return confirm(Kind.REFRESH, res, 1, stoneBefore, exp, "refresh", null)
        } finally {
            countRefresh()
        }
    }

    private fun confirm(kind: Kind, res: Result, which: Int, before: Long?, exp: Long?, tag: String, name: String?): Img {
        trace {
            val proof = when {
                res.status !in PROVED -> "not proven"
                res.status == Status.OK && res.value != null -> "number"
                else -> if (kind == Kind.BUY) "sold row" else "new list"
            }
            "$tag ${res.status.name.lowercase()} in ${res.waitedMs} ms: ${NUMBERS[which]} before=$before after=${res.value} expected=$exp, proven by=$proof"
        }
        save(res.img, "${tag}_result_${res.status.name.lowercase()}")
        if (res.img != null && res.status in PROVED) {
            val isWrong = res.status != Status.OK || res.value == null
            if (isWrong) numberError(which, res.value, exp, res.img)
            setResource(which, if (isWrong) exp else res.value)
            expected[which] = exp
            unsettledSince = null
            return res.img
        }
        stats.unverified += 1
        setResource(which, null)
        emit()
        val path = save(res.img ?: nextPicture(), "${kind.key}_unverified")
        val inner = if (kind == Kind.BUY) {
            listOf(name ?: "", num(before), num(res.value), num(exp), path)
        } else {
            listOf(num(before), num(res.value), num(exp), path)
        }
        val innerReason = if (kind == Kind.BUY) StopReason.BUY_UNVERIFIED else StopReason.REFRESH_UNVERIFIED
        if (res.status == Status.CONNECTION) {
            throw BotError(StopReason.CONNECTION, listOf(innerReason.key) + inner, path)
        }
        throw BotError(innerReason, inner, path)
    }

    fun run(): StopReason {
        stats.startMs = now()
        var reason = StopReason.USER
        var args: List<String> = emptyList()
        var unexpected: Exception? = null
        try {
            if (targets.isEmpty()) throw BotError(StopReason.NO_TARGETS)
            if (!limits.hasRefreshLimit && !noLimitConfirmed) {
                throw BotError(StopReason.UNEXPECTED, listOf("no refresh or Skystone limit set and not confirmed"))
            }
            lastTouchSeen = io.touch.lastUserTouchMs()
            grab()
            if (io.frames.geometry == null) throw BotError(StopReason.TAP_FAILED)
            ensureShop()
            againWhenBack { baseline(0) }
            againWhenBack { baseline(1) }
            if (stopRequested) throw StopRequested()
            roundsStarted = true
            log("log_started", listOf(num(stats.gold), num(stats.skystone)))
            emit()
            var img: Img? = null
            loop@ while (true) {
                try {
                    var stop: Stop? = null
                    val icons = mutableMapOf<ListPos, Map<Int, Img>>()
                    val boughtInRound = mutableSetOf<Item>()
                    for (toTop in listOf(true, false)) {
                        checkTimeLimit()
                        val reasons = mutableListOf<Stop?>()
                        img = scrollList(toTop, { im ->
                            val (out, r) = scanAndBuy(im, if (toTop) ListPos.TOP else ListPos.BOTTOM, boughtInRound)
                            reasons.add(r)
                            out
                        }, img)
                        icons[if (toTop) ListPos.TOP else ListPos.BOTTOM] = vision.rowIcons(img)
                        stop = stop ?: reasons.firstOrNull { it != null }
                    }
                    if (stopRequested) {
                        noticeStop()
                        throw StopRequested()
                    }
                    if (stop != null) {
                        reason = stop.reason; args = stop.args
                        break@loop
                    }
                    baseline(1, img)
                    emit()
                    val s = limitBeforeRefresh()
                    if (s != null) {
                        reason = s.reason; args = s.args
                        break@loop
                    }
                    img = refresh(img!!, icons)
                } catch (_: ShopWasAway) {
                    trace { "the shop was away: scanning the list again from the top" }
                    if (stopRequested) throw StopRequested()
                    img = null
                }
            }
        } catch (e: StopRequested) {
            reason = StopReason.USER; args = emptyList()
        } catch (e: BotError) {
            reason = e.reason; args = e.args
            stopDiagPath = e.diagPath
            failed = e.reason.isError
        } catch (e: Exception) {
            reason = StopReason.UNEXPECTED; args = listOf(FeedbackCore.withoutFolders(e.toString()))
            failed = true
            unexpected = e
        }
        if (failed) trace.stop(reason.key)
        if (failed && reason.keepsPictures) io.diag.dumpRecent("error")
        stats.endMs = now()
        stopArgs = args
        log(reason.key, args, if (failed) Level.ERROR else Level.DONE)
        emit()
        unexpected?.let { runCatching { onError(it) } }
        return reason
    }

    companion object {
        const val BUTTON_GONE = 500L
        const val CONNECTION_CONFIRM_MS = 150L
        const val SERVER_TIMEOUT = 15_000L
        const val CONFIRM_AFTER_SEEN = 300L
        const val OPEN_SHOP_WAIT = 10_000L
        const val LIST_WAIT = 4_000L
        const val STATIC_FRAME_MS = 300L
        const val SCROLL_BOUNCE_WAIT = 1_250L
        const val READ_WAIT = 4_000L
        const val READ_WAIT_AGAIN = 1_000L
        const val NUMBER_ERROR = "number-error"
        private val NUMBERS = listOf("gold", "skystone")
        const val SLOW_WAIT = 2_000L
        private val PROVED = setOf(Status.OK, Status.MISMATCH, Status.UNREAD)
        const val SETTLE_WAIT = 1_500L
        const val SCROLL_TRIES = 7
        const val BUTTON_DIFF = 8.0
        const val BALANCE_DIFF = 16
        const val POLL_MS = 25L
        const val SETTLE_POLL_MS = 50L
        const val STABLE_POLL_MS = 50L
        const val OPEN_SHOP_POLL_MS = 250L
        const val POST_BUY_SETTLE = 2_000L
        const val SOLD_RECHECK = 500L
        const val BANNER_EXTEND_MS = 8_000L
        const val BANNER_POLL_MS = 250L
        const val POPUP_RECHECK = 1_000L
        const val MISMATCH_AFTER = 1_500L
        const val UNREAD_AFTER = 2_000L
        const val ROW_TOL = 8
        const val MAX_NOTCHES = 5

        fun num(n: Long?): String = if (n == null) "?" else String.format(Locale.ROOT, "%,d", n)
        internal fun f2(v: Double): String = String.format(Locale.ROOT, "%.2f", v)
        internal fun f1(v: Double): String = String.format(Locale.ROOT, "%.1f", v)
    }
}
