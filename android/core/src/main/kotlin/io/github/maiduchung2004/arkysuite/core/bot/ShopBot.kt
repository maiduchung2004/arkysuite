package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.ShopVision
import java.util.Locale
import kotlin.math.abs
import kotlin.random.Random

/**
 * Port of e7bot.ShopBot (adb branch) with the Android safety rules of SPEC 1.7.1 - 1.7.3:
 * - a fresh frame, the foreground gate and the screen check before every gesture;
 * - tap delay, hold and position from [TapPlan] (random delay / offset are off by default: no delay, 45 ms hold,
 *   button centre; the user can turn them on);
 * - one-shot confirm taps (never re-tapped);
 * - balance proof: a buy counts as proved only when gold drops by the price, a refresh only when Skystone drops by 3;
 *   anything else stops the run with a diagnostic frame.
 *
 * [noLimitConfirmed] = the user confirmed the msg_no_limit dialog (required when [limits] has no refresh cap).
 *
 * Stopping: [stop] is graceful - the round in progress (a round starts at [run] and again at every refresh Confirm
 * tap) is finished, i.e. both ends of the list are scanned and every allowed target is bought, then the run ends
 * instead of refreshing; an open refresh popup that was not confirmed is cancelled. Before the first scan a graceful
 * stop ends the run at once. [stopNow] is immediate (an unconfirmed buy or refresh popup is cancelled, scrolling and
 * waiting end at once). A confirm tap that was sent is always counted, unless the popup is still open
 * after SERVER_TIMEOUT (BUY/REFRESH_POPUP_STUCK, marked unverified). Both end with [StopReason.USER].
 *
 * Stop reasons come back from [run]; their message arguments are in [stopArgs] (pre-formatted strings for the string
 * resource [StopReason.key]) and the diagnostic frame in [stopDiagPath]. For [StopReason.CONNECTION] the arguments
 * are the inner reason key (err_buy_unverified / err_refresh_unverified) followed by that reason's arguments.
 */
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
    /** True once the first scan began: from then on a graceful stop waits for the end of the round. */
    @Volatile private var roundsStarted = false
    private var stopLogged = false
    private val plan = TapPlan(vision.layout, random, randomDelay, randomOffset)
    /** Value expected after the last verified action, index 0 = gold, 1 = Skystone (e7bot self.expected). */
    private val expected = arrayOfNulls<Long>(2)
    /** End of the list the game is known to show (e7bot self._list_end); null = not sure. */
    private var listEnd: ListPos? = null
    private var lastGrabMs = 0L
    private var lastTouchSeen: Long? = null

    /** Number of gestures sent to the Tapper (for logs and tests). */
    var gestures = 0
        private set

    private data class Stop(val reason: StopReason, val args: List<String> = emptyList())

    private enum class Kind(val key: String) { BUY("buy"), REFRESH("refresh") }
    private enum class Confirm { CLOSED, OPEN, SKIPPED }

    /** A graceful or an immediate stop was requested. */
    val stopRequested: Boolean get() = gracefulFlag || nowFlag

    /** An immediate stop was requested. */
    val stoppingNow: Boolean get() = nowFlag

    /** Graceful stop: finish the round in progress, then stop instead of refreshing (any thread). */
    fun stop() {
        gracefulFlag = true
    }

    /** Immediate stop (any thread). */
    fun stopNow() {
        nowFlag = true
    }

    /** Whether the bot must stop at once: an immediate stop, or any stop before the first scan began. */
    private fun haltNow(): Boolean = nowFlag || (gracefulFlag && !roundsStarted)

    /** Logs log_stop_after_round once, on the bot thread, when a graceful stop is first seen during the rounds. */
    private fun noticeStop() {
        if (stopLogged || !roundsStarted || !gracefulFlag || nowFlag) return
        stopLogged = true
        log("log_stop_after_round", level = Level.WARN)
    }

    // ------------------------------------------------------------------ utilities
    private fun now() = io.clock.nowMs()

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun trace(msg: String) = log("trace", listOf(msg), Level.TRACE)

    private fun emit() = onStats(stats)

    private fun sleep(ms: Long) {
        if (ms > 0) io.sleeper.sleep(ms)
    }

    /** e7bot nap 626-633, adb branch: the grab already took part of the interval. */
    private fun nap(interval: Long) = sleep(interval - lastGrabMs)

    private fun save(img: Img?, tag: String): String = io.diag.save(img, tag) ?: ""

    private fun resource(img: Img, which: Int, expected: Long? = null): Long? =
        vision.readResource(img, which, expected)

    private fun setResource(which: Int, v: Long?) {
        if (which == 0) stats.gold = v else stats.skystone = v
    }

    // ------------------------------------------------------------------ frames and user touches
    /** e7bot grab 635-689: null frames are retried every 300 ms for up to 15 s. */
    private fun grab(timeout: Long = GRAB_TIMEOUT): Img {
        val deadline = now() + timeout
        var warned = false
        while (true) {
            noticeStop()
            watchTouch()
            val t0 = now()
            val img = io.frames.grab()
            lastGrabMs = now() - t0
            if (img != null) {
                if (warned) log("log_capture_back")
                io.diag.remember(img)
                return img
            }
            warned = true
            if (haltNow()) throw StopRequested()
            if (now() > deadline) throw BotError(StopReason.NO_CAPTURE)
            listEnd = null          // no frame: the user may have used the game
            sleep(GRAB_RETRY)
        }
    }

    /** e7bot watch_pointer: a new user touch means the list may have moved. */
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

    /** e7bot wait_pointer 711-733: wait until the user stops touching; more than 10 s -> TOUCH_BUSY. */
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
    }

    private fun requireGameOnTop() {
        if (!io.gate.gameOnTop()) {
            io.gate.requireService()
            if (shopSeenUnderLateEvent()) return
            val top = io.gate.requireService()
            log("log_gate_blocked", listOf(top ?: "none"), Level.WARN)
            for (e in io.gate.recentEvents()) trace("window $e")
            throw BotError(if (top == ForegroundGate.NO_SIGNAL) StopReason.GAME_NO_SIGNAL else StopReason.GAME_NOT_ON_TOP)
        }
    }

    /**
     * SPEC 5.5: the gate is shut by a late window event (the home screen as it stops behind the game, our own screen
     * after it launched the game) while the game may be back in front. Only then: GAME_SEEN_FRAMES looks,
     * GAME_SEEN_EVERY apart, must all show the shop under that same event; then the gate is reopened. Anything else
     * (no such event, a newer event, a portrait or refused frame, not the shop) gives up at once: GAME_NOT_ON_TOP.
     */
    private fun shopSeenUnderLateEvent(): Boolean {
        val token = io.gate.staleToken() ?: return false
        repeat(GAME_SEEN_FRAMES) {
            if (haltNow()) throw StopRequested()
            sleep(GAME_SEEN_EVERY)
            if (io.gate.gameOnTop()) return true                 // the game's own event came meanwhile
            io.gate.requireService()
            if (io.gate.staleToken() != token) return false
            val img = try { io.frames.peek() } catch (e: BotError) { null } ?: return false
            if (!vision.isShop(img)) return false
        }
        io.gate.requireService()
        if (!io.gate.confirmGame(token)) return false
        trace("gate: the shop shows in $GAME_SEEN_FRAMES frames under a late window event: reopened")
        return true
    }

    // ------------------------------------------------------------------ gestures
    /** Android ready(): wait for the user, then always a fresh frame, the gate and the screen check. */
    private fun ready(check: ((Img) -> Boolean)?) {
        waitPointer()
        val t0 = now()
        val img = grab()
        val grabMs = now() - t0
        requireGameOnTop()
        val tCheck = now()
        if (check != null && !check(img)) {
            val path = save(img, "screen_changed")
            throw BotError(StopReason.SCREEN_CHANGED, listOf(path), path)
        }
        trace("ready grab=${grabMs}ms check=${now() - tCheck}ms")
    }

    /** Base point -> device px, refusing points outside the content rect or inside the panel. */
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

    /** e7bot click 763-777. Returns null when [beforeTap] said no (nothing sent). */
    private fun click(b: Button, rowY: Int = 0, check: ((Img) -> Boolean)?, beforeTap: (() -> Boolean)? = null): TapResult? {
        sleep(plan.delayMs())
        ready(check)
        val (bx, by) = plan.tapPoint(b, rowY)
        if (beforeTap != null && !beforeTap()) return null
        val hold = plan.holdMs()
        val (dx, dy) = toDevice(bx, by)
        requireGameOnTop()
        gestures++
        val r = io.tapper.tap(dx, dy, hold)
        if (r == TapResult.NOT_SENT) io.gate.requireService()
        trace("tap ${b.name} base=(${f1(bx)}, ${f1(by)}) hold=${hold}ms -> $r")
        return r
    }

    /** A retryable tap (table 1.7.2): NOT_SENT -> re-check the screen and send once more; twice -> TAP_FAILED. */
    private fun tapRetryable(b: Button, rowY: Int = 0, check: ((Img) -> Boolean)?) {
        if (click(b, rowY, check) != TapResult.NOT_SENT) return
        trace("${b.name}: tap not sent, checking the screen and trying once more")
        if (click(b, rowY, check) == TapResult.NOT_SENT) throw BotError(StopReason.TAP_FAILED)
    }

    private fun swipe(x: Double, y0: Double, y1: Double, durationMs: Long) {
        repeat(2) {
            val a = toDevice(x, y0)
            val b = toDevice(x, y1)
            requireGameOnTop()
            gestures++
            val start = now()
            val r = io.tapper.drag(a.first, a.second, b.second, durationMs)
            trace("swipe x=${f1(x)} y ${f1(y0)} -> ${f1(y1)} requested=${durationMs}ms elapsed=${now() - start}ms -> $r")
            if (r != TapResult.NOT_SENT) return
            io.gate.requireService()
            if (it == 0) ready(vision::isShop)
        }
        throw BotError(StopReason.TAP_FAILED)
    }

    /** e7bot wheel + adb_game 1046-1050: a swipe of 60 base px per notch (at most 5). */
    private fun wheel(notches: Int, durationMs: Long) {
        ready(vision::isShop)
        val lx = plan.listPoint.first.toDouble()
        val x = plan.scrollJitter(lx)
        val y0 = plan.scrollJitter(plan.listPoint.second.toDouble())
        val step = 60.0 * abs(notches).coerceIn(1, MAX_NOTCHES)
        val y1 = (if (notches > 0) y0 + step else y0 - step).coerceIn(0.0, (vision.layout.baseH - 1).toDouble())
        swipe(x, y0, y1, durationMs)
    }

    /** e7bot drag + adb_game 1052-1063. */
    private fun drag(by0: Int, by1: Int) {
        ready(vision::isShop)
        val lx = plan.listPoint.first.toDouble()
        swipe(plan.scrollJitter(lx), by0.toDouble(), by1.toDouble(), TapPlan.SWIPE_RETRY_MS)
    }

    // ------------------------------------------------------------------ waiting
    /** e7bot wait_stable 797-814 (50 ms interval > 1 frame at 30 fps so cached frames do not look calm). */
    private fun waitStable(timeout: Long = 4000, interval: Long = STABLE_POLL_MS): Img {
        val t0 = now()
        var prev: ShortArray? = null
        var calm = 0
        var frames = 1
        var img = grab()
        val deadline = now() + timeout
        while (now() < deadline) {
            if (haltNow()) throw StopRequested()
            val small = vision.motionSignature(img)
            if (prev != null && vision.motionDiff(small, prev) < ShopLayout.STILL_DIFF) {
                calm++
                if (calm >= 2) {
                    trace("waitStable ${now() - t0}ms frames=$frames")
                    return img
                }
            } else {
                calm = 0
            }
            prev = small
            nap(interval)
            img = grab()
            frames++
        }
        trace("waitStable timeout ${now() - t0}ms frames=$frames")
        return img
    }

    /** e7bot wait_for 816-824. [stoppable] = an immediate stop ends the wait; false around popups (a popup that opens
     *  must still be cancelled, the wait after a confirm tap must still count it). */
    private fun waitFor(timeout: Long = 3000, interval: Long = POLL_MS, stoppable: Boolean = false,
                        cond: (Img) -> Boolean): Img? {
        val deadline = now() + timeout
        while (true) {
            if (stoppable && haltNow()) throw StopRequested()
            val img = grab()
            if (cond(img)) return img
            if (now() > deadline) return null
            nap(interval)
        }
    }

    /** e7bot wait_settled 1024-1040: the area around a button stops animating, optionally starting with [firstFrame]. */
    private fun waitSettled(point: Pair<Int, Int>, timeout: Long = 1500, interval: Long = SETTLE_POLL_MS,
                            firstFrame: Img? = null) {
        val t0 = now()
        var prev: Img? = null
        var first = firstFrame
        var calm = 0
        var frames = 0
        val deadline = now() + timeout
        while (now() < deadline) {
            val cur = first ?: grab()
            first = null
            frames++
            if (prev != null && vision.settleDiff(prev, cur, point) < ShopLayout.SETTLE_CALM) {
                calm++
                if (calm >= 2) {
                    trace("waitSettled ${now() - t0}ms frames=$frames")
                    return
                }
            } else {
                calm = 0
            }
            prev = cur
            nap(interval)
        }
        trace("waitSettled timeout ${now() - t0}ms frames=$frames")
    }

    // ------------------------------------------------------------------ gold / Skystone
    /** e7bot read_steady: 3 equal non-null reads in a row, only while the shop shows. When [timeout] runs out with the
     *  shop still under a banner that hides the top bar (Gold / Skystone icons not found, [ShopVision.resourceBoxes]
     *  null), waits [BANNER_EXTEND_MS] more, once per call; icons found but the number unread or unsteady: no extra
     *  wait. An immediate stop ends the read at once ([StopRequested]). */
    private fun readSteady(which: Int, first: Img? = null, timeout: Long = 4000): Long? {
        val t0 = now()
        var img = first
        var frames = 0
        val vals = ArrayDeque<Long?>()
        var deadline = now() + timeout
        var bannerExtended = false
        var lastShop = false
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
                    lastShop = vision.isShop(im)
                    (if (lastShop) resource(im, which) else null).also { prevVal = it }
                }
                vals.addLast(v)
                if (vals.size > 3) vals.removeFirst()
                if (vals.size == 3 && vals[0] != null && vals.all { it == vals[0] }) {
                    trace("readSteady which=$which ${now() - t0}ms frames=$frames -> ${vals[0]}")
                    return vals[0]
                }
                if (now() >= deadline) {
                    if (!bannerExtended && lastShop && vision.resourceBoxes(im) == null) {
                        bannerExtended = true
                        deadline = now() + BANNER_EXTEND_MS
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
        trace("readSteady timeout which=$which ${now() - t0}ms frames=$frames")
        return null
    }

    /** e7bot baseline 858-871. A value below the expected one -> RESOURCE_LOW. Unreadable -> the expected value. */
    private fun baseline(which: Int, img: Img? = null): Long? {
        val exp = expected[which]
        if (img != null && exp != null && vision.isShop(img)) {
            val t0 = now()
            val quick = resource(img, which, exp)
            if (quick == exp) {
                trace("baseline quick which=$which ${now() - t0}ms -> $quick")
                setResource(which, quick)
                return quick
            }
        }
        val v = readSteady(which, img)
        if (v != null && exp != null && v < exp) {
            val path = save(grab(), "resource_mismatch")
            val name = if (which == 0) "gold" else "Skystone"
            throw BotError(StopReason.RESOURCE_LOW, listOf(name, num(v), num(exp), path), path)
        }
        val out = v ?: exp
        setResource(which, out)
        return out
    }

    private enum class Status { OK, MISMATCH, UNREAD, TIMEOUT, CONNECTION }

    private data class Result(val status: Status, val img: Img?, val value: Long?)

    /** e7bot wait_result 873-944 (statuses ok / mismatch / unread / timeout / connection). Never re-taps a confirm
     *  button; on a connection error it taps CONNECTION_TAP at most every 3 s. */
    private fun waitResult(which: Int, expected: Long, settledOk: (Img) -> Boolean, before: Long,
                           timeout: Long = SERVER_TIMEOUT, firstFrame: Img? = null): Result {
        var prev: ShortArray? = null
        var first = firstFrame
        val vals = ArrayDeque<Long?>()
        var last: Long? = null
        var since: Long? = null
        var readAny = false
        var lost = false
        var tapped: Long? = null
        val start = now()
        var deadline = start + timeout
        var img: Img? = null
        var frames = 0

        fun done(status: Status, im: Img, v: Long?): Result {
            if (lost) log("log_reconnected")
            trace("waitResult which=$which ${now() - start}ms frames=$frames -> $status")
            return Result(status, im, v)
        }
        var prevImg: Img? = null
        var prevChecked = false
        var prevShop = false
        var prevSettled = false
        while (now() < deadline) {
            if (haltNow()) throw StopRequested()
            val im = first ?: grab()
            first = null
            frames++
            img = im
            val sameImg = im === prevImg
            val calm: Boolean
            if (sameImg) {
                calm = true
            } else {
                prevImg = im
                prevChecked = false
                val small = vision.motionSignature(im)
                calm = prev != null && vision.motionDiff(small, prev) < ShopLayout.STILL_DIFF
                prev = small
            }
            val shopOk = if (!calm) {
                false
            } else if (prevChecked) {
                prevShop && prevSettled
            } else {
                prevChecked = true
                prevShop = vision.isShop(im)
                prevSettled = if (prevShop) settledOk(im) else false
                prevShop && prevSettled
            }
            if (!(calm && shopOk)) {
                vals.clear(); since = null; readAny = false
                if (vision.isShopCovered(im)) {
                    deadline = minOf(start + CONNECTION_WAIT, maxOf(deadline, now() + timeout))
                    if (vision.isConnectionError(im) && (tapped == null || now() - tapped > CONN_TAP_EVERY)) {
                        if (!lost) {
                            log("log_connection_lost", level = Level.WARN)
                            save(im, "connection_error")
                        }
                        lost = true
                        listEnd = null
                        waitPointer()
                        if (vision.isConnectionError(grab())) {
                            tapRetryable(Button.CONNECTION_TAP, check = vision::isConnectionError)
                        }
                        tapped = now()
                    }
                }
                nap(POLL_MS)
                continue
            }
            val t = now()
            val s0 = since ?: t
            since = s0
            val v = if (sameImg && vals.isNotEmpty()) vals.last() else resource(im, which, expected)
            if (v != null) {
                last = v
                readAny = true
            }
            vals.addLast(v)
            if (vals.size > 3) vals.removeFirst()
            val full = vals.size == 3
            val steady = if (full && vals[0] != null && vals.all { it == vals[0] }) vals[0] else null
            if (full && vals.all { it == expected }) return done(Status.OK, im, expected)
            val pending = steady != null && expected < steady && steady <= before
            if (steady != null && !pending && t - s0 > MISMATCH_AFTER) return done(Status.MISMATCH, im, steady)
            if (!readAny && t - s0 > UNREAD_AFTER) return done(Status.UNREAD, im, null)
            nap(POLL_MS)
        }
        return Result(if (lost) Status.CONNECTION else Status.TIMEOUT, img, last)
    }

    // ------------------------------------------------------------------ limits
    /** e7bot limit_before_refresh 947-956 with refreshCap. */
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

    /** e7bot can_buy 958-968: (allowed, stop reason). */
    private fun canBuy(item: Item): Pair<Boolean, Stop?> {
        val cap = limits.maxFor(item)
        if (cap > 0 && (stats.bought[item] ?: 0) >= cap) return Pair(false, null)
        val gold = stats.gold
        if (gold != null && gold < item.price) return Pair(false, Stop(StopReason.GOLD_SHORT, listOf(item.displayName)))
        return Pair(true, null)
    }

    // ------------------------------------------------------------------ actions
    /** e7bot ensure_shop 971-976. */
    private fun ensureShop(timeout: Long = 10_000): Img {
        return waitFor(timeout, 250, stoppable = true, cond = vision::isShop) ?: run {
            val path = save(grab(), "not_shop")
            throw BotError(StopReason.NOT_SHOP, listOf(path), path)
        }
    }

    /** e7bot click_until 978-992 (retryable taps only). Not cut by a stop: a popup it opens is closed by the caller. */
    private fun clickUntil(b: Button, rowY: Int = 0, attempts: Int = 2, timeout: Long = 3000, cond: (Img) -> Boolean): Img? {
        for (i in 0 until attempts) {
            if (i > 0) {
                val img = grab()
                if (cond(img)) return img
            }
            tapRetryable(b, rowY, check = vision::isShop)
            val tWait = now()
            val img = waitFor(timeout, cond = cond) ?: waitCover(cond)
            trace("clickUntil ${b.name} waitOpen=${now() - tWait}ms ok=${img != null}")
            if (img != null) return img
        }
        return null
    }

    /** e7bot wait_cover 994-1022: a covered shop after a tap (server wait / connection error). */
    private fun waitCover(cond: (Img) -> Boolean): Img? {
        val deadline = now() + CONNECTION_WAIT
        var lost = false
        var tapped: Long? = null
        var found: Img? = null
        while (now() < deadline) {
            if (haltNow()) throw StopRequested()
            val img = grab()
            if (cond(img)) {
                found = img
                break
            }
            if (!vision.isShopCovered(img)) break
            if (vision.isConnectionError(img) && (tapped == null || now() - tapped > CONN_TAP_EVERY)) {
                if (!lost) {
                    log("log_connection_lost_btn", level = Level.WARN)
                    save(img, "connection_error")
                }
                lost = true
                listEnd = null
                waitPointer()
                if (vision.isConnectionError(grab())) tapRetryable(Button.CONNECTION_TAP, check = vision::isConnectionError)
                tapped = now()
            }
            nap(POLL_MS)
        }
        if (lost && now() < deadline) log("log_reconnected")
        return found
    }

    /** e7bot close_popup 1042-1057 for retryable (cancel) buttons; works after a stop. True = the popup closed. */
    private fun closePopup(b: Button, isPopup: (Img) -> Boolean, attempts: Int = 3, timeout: Long = 2500): Boolean {
        repeat(attempts) {
            waitSettled(plan.point(b))
            tapRetryable(b, check = isPopup)
            if (waitFor(timeout) { !isPopup(it) } != null) return true
            if (!isPopup(grab())) return true
        }
        return false
    }

    /** A one-shot confirm (table 1.7.2): exactly one tap, then wait up to SERVER_TIMEOUT for the popup to close.
     *  Returns the outcome and the first frame seen after the popup closed (for waitResult).
     *  NOT_SENT -> TAP_FAILED (nothing spent); CANCELLED -> [count] (the game may have taken it), UNCERTAIN_*.
     *  COMPLETED: if the wait for the popup to close throws (stop, capture lost), [count] runs before rethrowing;
     *  otherwise the caller counts after the result. */
    private fun confirmOnce(b: Button, kind: Kind, isPopup: (Img) -> Boolean, check: (Img) -> Boolean,
                            beforeTap: () -> Boolean, name: String?, count: () -> Unit,
                            firstFrame: Img? = null): Pair<Confirm, Img?> {
        waitSettled(plan.point(b), firstFrame = firstFrame)
        if (!beforeTap()) return Pair(Confirm.SKIPPED, null)
        val r = click(b, check = check, beforeTap = beforeTap) ?: return Pair(Confirm.SKIPPED, null)
        when (r) {
            TapResult.NOT_SENT -> throw BotError(StopReason.TAP_FAILED)
            TapResult.CANCELLED -> {
                stats.unverified += 1
                count()
                val path = try {
                    save(grab(), "${kind.key}_unverified")
                } catch (e: BotError) {
                    if (e.reason != StopReason.A11Y_DISCONNECTED) throw e
                    "-"
                }
                if (kind == Kind.BUY) throw BotError(StopReason.UNCERTAIN_BUY, listOf(name ?: "", path), path)
                throw BotError(StopReason.UNCERTAIN_REFRESH, listOf(path), path)
            }
            TapResult.COMPLETED -> {}
        }
        try {
            val tClose = now()
            val after = waitFor(SERVER_TIMEOUT) { !isPopup(it) }
            if (after != null) {
                trace("confirmOnce ${b.name} waitClose=${now() - tClose}ms -> CLOSED")
                return Pair(Confirm.CLOSED, after)
            }
            val last = grab()
            val outcome = if (!isPopup(last)) Confirm.CLOSED else Confirm.OPEN
            trace("confirmOnce ${b.name} waitClose=${now() - tClose}ms -> $outcome")
            return if (outcome == Confirm.CLOSED) Pair(Confirm.CLOSED, last) else Pair(Confirm.OPEN, null)
        } catch (e: Throwable) {    // the tap reached the game: count it even if a stop or capture loss ends the wait
            stats.unverified += 1
            count()
            if (e is StopRequested) log("log_stop_unconfirmed", level = Level.WARN)
            throw e
        }
    }

    /** e7bot scroll_list 1059-1114, adb branch (no confirming swipe). */
    private fun scrollList(toTop: Boolean, onArrive: ((Img) -> Img)?, start: Img?): Img {
        val want = if (toTop) ListPos.TOP else ListPos.BOTTOM
        val notches = if (toTop) MAX_NOTCHES else -MAX_NOTCHES
        var img = start ?: run {
            listEnd = null
            waitStable()
        }
        var swiped = false
        for (attempt in 0 until 7) {
            if (haltNow()) throw StopRequested()
            val seen = vision.listPosition(img)
            if (seen == want && (swiped || listEnd == want)) {
                if (onArrive != null) img = onArrive(img)
                if (vision.listPosition(img) == want) return img
                listEnd = null          // the list moved while buying: swipe back and scan again
                swiped = false
                continue
            }
            trace("swipe to the ${want.name.lowercase()} (list looked: ${seen.name.lowercase()})")
            if (attempt < 4) wheel(notches, if (attempt == 0) TapPlan.SWIPE_MS else TapPlan.SWIPE_RETRY_MS)
            else if (toTop) drag(vision.layout.DRAG_Y.first, vision.layout.DRAG_Y.second)
            else drag(vision.layout.DRAG_Y.second, vision.layout.DRAG_Y.first)
            listEnd = want
            swiped = true
            val settleStart = now()
            img = waitStable()
            trace("scroll settle ${now() - settleStart}ms")
        }
        val path = save(img, "scroll_${want.name.lowercase()}_failed")
        throw BotError(if (toTop) StopReason.SCROLL_TOP else StopReason.SCROLL_BOTTOM, listOf(path), path)
    }

    /** e7bot scan_and_buy 1116-1150. */
    private fun scanAndBuy(start: Img, boughtInRound: MutableSet<Item> = mutableSetOf()): Pair<Img, Stop?> {
        val t0 = now()
        var img = start
        val blocked = mutableSetOf<Item>()
        val boughtRows = mutableListOf<Int>()
        var stop: Stop? = null
        repeat(6) {
            if (haltNow()) throw StopRequested()
            var todo: Triple<Item, Int, Double>? = null
            for (key in targets) {
                if (key in blocked) continue
                val (hits, im) = availableRows(img, key, boughtRows, boughtInRound)
                img = im
                if (hits.isEmpty()) continue
                baseline(0, img)
                if (stats.gold == null) throw BotError(StopReason.UNREADABLE_BALANCE)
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
                trace("scanAndBuy ${now() - t0}ms bought=${boughtRows.size}")
                runCatching { onActivity() }
                return Pair(img, stop)
            }
            val before = img
            save(img, "buy_${t.first.key}_decision")
            img = buy(t.first, t.second, t.third)
            boughtRows.add(t.second)
            boughtInRound.add(t.first)
            img = waitRestored(before, img, t.second, boughtRows)
        }
        trace("scanAndBuy ${now() - t0}ms bought=${boughtRows.size}")
        runCatching { onActivity() }
        return Pair(img, stop)
    }

    /** e7bot available_rows 1161-1180: ([(score, buy y)] in stock, newest frame). */
    private fun availableRows(start: Img, item: Item, boughtRows: List<Int>,
                              boughtInRound: Set<Item> = emptySet()): Pair<List<Pair<Double, Int>>, Img> {
        var img = start
        val hits = vision.findItem(img, item)
        var rows = hits.filter { it.available }.map { Pair(it.score, it.buyY) }
        val doubtful = hits.filter { h -> !h.available && boughtRows.all { abs(h.buyY - it) > ROW_TOL } }.map { it.buyY }
        if (rows.isNotEmpty() || doubtful.isEmpty() || item in boughtInRound) return Pair(rows, img)
        val deadline = now() + SOLD_RECHECK
        while (now() < deadline && !haltNow()) {
            nap(POLL_MS)
            img = grab()
            rows = vision.findItem(img, item).filter { it.available }.map { Pair(it.score, it.buyY) }
            if (rows.isNotEmpty()) {
                trace("${item.key}: Buy at y=$doubtful looked sold, available again on a newer frame")
                save(img, "${item.key}_available_again")
                return Pair(rows, img)
            }
        }
        return Pair(emptyList(), img)
    }

    /** e7bot wait_restored 1182-1212: wait until the other rows look as before the buy. */
    private fun waitRestored(before: Img, start: Img, by: Int, bought: List<Int>): Img {
        var img = start
        val skip = listOf(by) + bought
        fun other(buyY: Int) = skip.all { abs(buyY - it) > ROW_TOL }
        val expect = vision.rowStates(before).filterKeys { other(it) }
        val ref = vision.rowIcons(before).filterKeys { other(it + vision.layout.COIN_TO_BUY) }
        val t0 = now()
        while (true) {
            val changed = expect.filter { (y, ok) -> vision.buyAvailable(img, y) != ok }.keys
            val covered = vision.iconsChanged(ref, vision.rowIcons(img))
            if (changed.isEmpty() && !covered) {
                val waited = now() - t0
                if (waited > 10) {
                    trace("list back to normal ${waited}ms after buying (rows at y=$by)")
                    save(img, "after_buy_back_to_normal")
                }
                return img
            }
            if (haltNow()) throw StopRequested()     // the buy was already counted
            if (now() - t0 > POST_BUY_SETTLE) {
                val path = save(img, "after_buy")
                trace("list not back to normal ${POST_BUY_SETTLE}ms after buying: Buy changed at $changed, " +
                    "icons covered=$covered ($path)")
                return img
            }
            nap(POLL_MS)
            img = grab()
        }
    }

    /** e7bot buy 1214-1263 with the one-shot confirm and the balance proof. */
    private fun buy(item: Item, by: Int, score: Double): Img {
        checkTimeLimit()
        val name = item.displayName
        val goldBefore = stats.gold ?: throw BotError(StopReason.UNREADABLE_BALANCE)
        trace("Found $name (match ${f2(score)}) - buying...")

        var popup = clickUntil(Button.BUY_ROW, by, cond = vision::isBuyPopup) ?: run {
            val path = save(grab(), "buy_no_popup")
            throw BotError(StopReason.NO_BUY_POPUP, listOf(path), path)
        }
        var itemScore = vision.popupItemScore(popup, item)
        val deadline = now() + POPUP_RECHECK
        while (itemScore < ShopLayout.POPUP_ITEM_THRESHOLD && now() < deadline) {
            nap(POLL_MS)
            val im = grab()
            if (vision.isBuyPopup(im)) {
                popup = im
                itemScore = vision.popupItemScore(im, item)
                if (itemScore >= ShopLayout.POPUP_ITEM_THRESHOLD) {
                    trace("buy popup: $name matched ${f2(itemScore)} once the popup finished opening")
                }
            }
        }
        if (itemScore < ShopLayout.POPUP_ITEM_THRESHOLD) {
            val path = save(popup, "buy_wrong_item")
            val closed = closePopup(Button.BUY_CANCEL, vision::isBuyPopup)
            throw BotError(if (closed) StopReason.WRONG_ITEM else StopReason.WRONG_ITEM_OPEN,
                listOf(name, f2(itemScore), path), path)
        }
        val samePopup = { im: Img ->
            vision.isBuyPopup(im) && vision.popupItemScore(im, item) >= ShopLayout.POPUP_ITEM_THRESHOLD
        }
        save(popup, "buy_${item.key}_popup")

        // Android: an immediate stop while the buy popup is open -> Cancel, nothing spent (a graceful stop buys)
        val (outcome, afterPopup) = if (haltNow()) Pair(Confirm.SKIPPED, null) else
            confirmOnce(Button.BUY_CONFIRM, Kind.BUY, vision::isBuyPopup, samePopup, { !haltNow() && !timeUp() }, name,
                { countBuy(item) }, firstFrame = popup)
        if (outcome == Confirm.SKIPPED) {
            closePopup(Button.BUY_CANCEL, vision::isBuyPopup)
            if (!haltNow()) checkTimeLimit()
            throw StopRequested()
        }
        if (outcome == Confirm.OPEN) {
            stats.unverified += 1
            emit()
            val path = save(grab(), "buy_popup_stuck")
            throw BotError(StopReason.BUY_POPUP_STUCK, emptyList(), path)
        }

        val exp = goldBefore - item.price
        var stopped = false
        var img: Img? = null
        try {
            img = confirm(Kind.BUY, 0, goldBefore, exp, { im -> !vision.buyAvailable(im, by) }, "buy_${item.key}", name,
                firstFrame = afterPopup)
        } catch (e: StopRequested) {        // Confirm was tapped: the game took the gold even if we did not see it
            stopped = true
            stats.unverified += 1
            log("log_stop_unconfirmed", level = Level.WARN)
        } finally {                         // every outcome after the confirm tap counts the buy (SPEC 1.7.3)
            countBuy(item)
        }
        if (stopped) throw StopRequested()
        return img!!
    }

    /** Counts a buy whose Confirm tap reached the game (proved or not, SPEC 1.7.3). */
    private fun countBuy(item: Item) {
        stats.bought[item] = (stats.bought[item] ?: 0) + 1
        stats.goldSpent += item.price
        log("log_bought", listOf(item.displayName, num((stats.bought[item] ?: 0).toLong())), Level.BUY)
        emit()
    }

    /** Counts a refresh whose Confirm tap reached the game (proved or not, SPEC 1.7.3). */
    private fun countRefresh() {
        stats.refreshes += 1
        stats.skystoneSpent += REFRESH_COST
        emit()
    }

    /** e7bot refresh 1265-1316 with the one-shot confirm and the balance proof. */
    private fun refresh(views: Map<ListPos, Img>): Img {
        val tPrep = now()
        val before = views.mapValues { vision.rowIcons(it.value) }
        val newList = { im: Img ->
            val b = before[vision.listPosition(im)]
            b != null && vision.iconsChanged(b, vision.rowIcons(im))
        }
        val stoneBefore = stats.skystone ?: throw BotError(StopReason.UNREADABLE_BALANCE)
        views[ListPos.BOTTOM]?.let { save(it, "refresh_before") }
        trace("refresh prep=${now() - tPrep}ms")
        if (stopRequested) throw StopRequested()     // a graceful stop never opens the refresh popup
        checkTimeLimit()
        val popup = clickUntil(Button.REFRESH_BTN, cond = vision::isRefreshPopup) ?: run {
            val path = save(grab(), "refresh_no_popup")
            throw BotError(StopReason.NO_REFRESH_POPUP, listOf(path), path)
        }
        val (outcome, afterPopup) = if (stopRequested) Pair(Confirm.SKIPPED, null) else
            confirmOnce(Button.REFRESH_CONFIRM, Kind.REFRESH, vision::isRefreshPopup, vision::isRefreshPopup,
                { !stopRequested && !timeUp() }, null, ::countRefresh, firstFrame = popup)
        if (outcome == Confirm.SKIPPED) {      // any Stop before Confirm -> Cancel, no Skystone spent
            noticeStop()
            closePopup(Button.REFRESH_CANCEL, vision::isRefreshPopup)
            log("log_refresh_cancelled", level = Level.WARN)
            if (!stopRequested) checkTimeLimit()
            throw StopRequested()
        }
        if (outcome == Confirm.OPEN) {
            stats.unverified += 1
            emit()
            val path = save(grab(), "refresh_popup_stuck")
            throw BotError(StopReason.REFRESH_POPUP_STUCK, listOf(num(SERVER_TIMEOUT / 1000), path), path)
        }
        // The game shows the new list from the top; trust that only while user touches are watched.
        listEnd = if (io.touch.active()) ListPos.TOP else null
        val exp = stoneBefore - REFRESH_COST
        var stopped = false
        var img: Img? = null
        try {
            img = confirm(Kind.REFRESH, 1, stoneBefore, exp, newList, "refresh", null, firstFrame = afterPopup)
        } catch (e: StopRequested) {
            stopped = true
            stats.unverified += 1
            log("log_stop_unconfirmed", level = Level.WARN)
        } finally {                         // every outcome after the confirm tap counts the refresh
            countRefresh()
        }
        if (stopped) throw StopRequested()
        return img!!
    }

    /** e7bot confirm 1318-1336, Android rule: only "ok" passes; unread stops with UNCERTAIN_*. */
    private fun confirm(kind: Kind, which: Int, before: Long, exp: Long, settledOk: (Img) -> Boolean,
                        tag: String, name: String?, firstFrame: Img? = null): Img {
        val res = try {
            waitResult(which, exp, settledOk, before, firstFrame = firstFrame)
        } catch (e: BotError) {             // e.g. GAME_NOT_ON_TOP / TAP_FAILED on a connection tap: not proved
            stats.unverified += 1
            emit()
            throw e
        }
        save(res.img, "${tag}_result_${res.status.name.lowercase()}")
        if (res.status == Status.OK && res.value != null && res.img != null) {
            setResource(which, res.value)
            expected[which] = res.value
            return res.img
        }
        // not proved: counted (by the caller), marked unverified, the run stops with a diagnostic frame
        stats.unverified += 1
        setResource(which, if (res.status == Status.MISMATCH) res.value else null)
        emit()
        val path = save(res.img ?: grab(), "${kind.key}_unverified")
        if (res.status == Status.UNREAD) {
            if (kind == Kind.BUY) throw BotError(StopReason.UNCERTAIN_BUY, listOf(name ?: "", path), path)
            throw BotError(StopReason.UNCERTAIN_REFRESH, listOf(path), path)
        }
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

    // ------------------------------------------------------------------ main loop
    /** Blocking; :app runs it on one dedicated thread. */
    fun run(): StopReason {
        stats.startMs = now()
        var reason = StopReason.USER
        var args: List<String> = emptyList()
        try {
            if (targets.isEmpty()) throw BotError(StopReason.NO_TARGETS)
            if (!limits.hasRefreshLimit && !noLimitConfirmed) {
                throw BotError(StopReason.UNEXPECTED, listOf("no refresh or Skystone limit set and not confirmed"))
            }
            lastTouchSeen = io.touch.lastUserTouchMs()
            grab()                                  // the geometry is known after the first frame
            if (io.frames.geometry == null) throw BotError(StopReason.TAP_FAILED)
            ensureShop()
            baseline(0)
            baseline(1)
            if (stats.gold == null || stats.skystone == null) {
                log("hint_unreadable", level = Level.WARN)
                throw BotError(StopReason.UNREADABLE_BALANCE)
            }
            if (stopRequested) throw StopRequested()  // stopped during startup: nothing scanned, nothing bought
            roundsStarted = true
            log("log_started", listOf(num(stats.gold), num(stats.skystone)))
            emit()
            var img: Img? = null
            // One round = scan and buy at the top and at the bottom, then refresh; a graceful stop ends before refresh.
            loop@ while (true) {
                val roundStart = now()
                var stop: Stop? = null
                val views = mutableMapOf<ListPos, Img>()
                val boughtInRound = mutableSetOf<Item>()
                for (toTop in listOf(true, false)) {
                    checkTimeLimit()
                    val reasons = mutableListOf<Stop?>()
                    img = scrollList(toTop, { im ->
                        val (out, r) = scanAndBuy(im, boughtInRound)
                        reasons.add(r)
                        out
                    }, img)
                    views[if (toTop) ListPos.TOP else ListPos.BOTTOM] = img
                    stop = stop ?: reasons.firstOrNull { it != null }
                }
                if (stopRequested) {                    // the round is done: stop instead of refreshing
                    noticeStop()
                    throw StopRequested()
                }
                if (stop != null) {
                    reason = stop.reason; args = stop.args
                    break@loop
                }
                baseline(1, img)
                if (stats.skystone == null) throw BotError(StopReason.UNREADABLE_BALANCE)
                emit()
                val s = limitBeforeRefresh()
                if (s != null) {
                    reason = s.reason; args = s.args
                    break@loop
                }
                img = refresh(views)
                trace("round ${stats.refreshes} total=${now() - roundStart}ms")
            }
        } catch (e: StopRequested) {
            reason = StopReason.USER; args = emptyList()
        } catch (e: BotError) {
            reason = e.reason; args = e.args
            stopDiagPath = e.diagPath
            failed = e.reason.isError
        } catch (e: Exception) {
            reason = StopReason.UNEXPECTED; args = listOf(e.toString())
            failed = true
        }
        // GAME_NOT_ON_TOP / GAME_NO_SIGNAL: the recent frames may show another app; do not dump them
        if (failed && reason != StopReason.A11Y_DISCONNECTED && reason != StopReason.GAME_NOT_ON_TOP && reason != StopReason.GAME_NO_SIGNAL) io.diag.dumpRecent("error")
        stats.endMs = now()
        stopArgs = args
        log(reason.key, args, if (failed) Level.ERROR else Level.DONE)
        emit()
        return reason
    }

    companion object {
        const val SERVER_TIMEOUT = 12_000L
        const val POLL_MS = 25L
        const val SETTLE_POLL_MS = 40L
        const val STABLE_POLL_MS = 50L
        const val CONNECTION_WAIT = 60_000L
        const val CONN_TAP_EVERY = 3_000L
        const val POST_BUY_SETTLE = 2_000L
        const val SOLD_RECHECK = 500L
        const val POINTER_STILL = 1_000L
        const val POINTER_TIMEOUT = 10_000L
        const val POINTER_POLL = 50L
        const val BANNER_EXTEND_MS = 8_000L
        const val BANNER_POLL_MS = 250L
        const val POPUP_RECHECK = 1_000L
        const val GRAB_TIMEOUT = 15_000L
        const val GRAB_RETRY = 300L
        /** Reopening a gate shut by a late window event (SPEC 5.5): frames in a row, and the time between them. */
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L
        const val MISMATCH_AFTER = 1_500L
        const val UNREAD_AFTER = 2_000L
        const val ROW_TOL = 8
        /** Swipe notches of a scroll (60 base px each). */
        const val MAX_NOTCHES = 5

        /** Comma groups independent of the locale, like shared/numfmt.py number(); null -> "?" (e7bot _fmt). */
        fun num(n: Long?): String = if (n == null) "?" else String.format(Locale.ROOT, "%,d", n)
        internal fun f2(v: Double): String = String.format(Locale.ROOT, "%.2f", v)
        internal fun f1(v: Double): String = String.format(Locale.ROOT, "%.1f", v)
    }
}
