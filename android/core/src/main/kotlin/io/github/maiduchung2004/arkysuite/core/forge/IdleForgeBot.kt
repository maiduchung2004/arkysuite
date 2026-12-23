package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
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
    private var shiftMs = 0L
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

    private class NotDue : Exception("not due")

    private class Skipped : Exception("skipped")

    private class Redo : Exception("redo")

    private class ChallengeStarted : Exception("challenge started")

    private class Taps(val sent: Int, val took: Boolean)

    internal enum class Job { SELL, FEVER, MISSION, CHALLENGE, UPGRADE, REQUEST, WAIT_RESTED }

    internal enum class UpgradeVerdict { DUE, PRICED, UNSURE, BOUGHT }

    private fun now() = io.clock.nowMs()

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun trace(msg: String) = log("trace", listOf(msg), Level.TRACE)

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

    private fun uniform(a: Double, b: Double): Double = if (b <= a) a else a + random.nextDouble() * (b - a)

    private fun pauseBefore(baseMs: Long) {
        val ms = if (randomDelay) {
            val lo = max(baseMs, TapPlan.TAP_DELAY_MS.first)
            uniform(lo.toDouble(), (lo + TapPlan.TAP_DELAY_MS.last - TapPlan.TAP_DELAY_MS.first).toDouble()).toLong()
        } else baseMs
        nap(ms)
    }

    private fun holdMs(): Long =
        if (randomDelay) uniform(TapPlan.TAP_HOLD_MS.first.toDouble(), TapPlan.TAP_HOLD_MS.last.toDouble()).toLong()
        else TapPlan.FIXED_HOLD_MS

    private fun fail(reason: StopReason, tag: String, img: Img?, args: List<String> = emptyList()): BotError =
        BotError(reason, args, io.diag.save(img ?: lastImg, tag))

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
            val img = io.frames.grab()
            lastGrabMs = now() - t0
            if (!io.gate.gameOnTop()) continue
            if (img != null) {
                io.diag.remember(img)
                lastImg = img
                return img
            }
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
                                trace("gate: the forge shows in $GAME_SEEN_FRAMES frames under a late window event: reopened")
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
            shiftMs += waited
            stats.waitingSinceMs = null
            stats.status = null
            emit()
        }
        log("log_forge_game_back")
        nap(GAME_BACK_SETTLE)
    }

    private fun traceWindowEvents() {
        for (e in io.gate.recentEvents()) trace("window $e")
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

    internal fun click(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, screen: ForgeScreen,
                       spread: Pair<Int, Int>, allow: Set<String> = emptySet(),
                       lookAgain: ((Img) -> Boolean)? = null, lookAgainMs: Long = 0,
                       skip: ((Img) -> Boolean)? = null, started: ((Img) -> Boolean)? = null): Img {
        var notSent = 0
        val waited0 = stats.waitedMs
        val deadline = now() + lookAgainMs
        var changedSince: Long? = null
        var changedWaited0 = 0L
        while (true) {
            waitPointer()
            val img = grab()
            if (!check(img)) {
                if (!io.gate.gameOnTop()) continue
                if (lookAgain != null && lookAgain(img)) {
                    if (now() > deadline + (stats.waitedMs - waited0)) throw NotDue()
                    nap(POLL_MS)
                    continue
                }
                if (skip != null && skip(img)) {
                    trace("not clicking $what: no longer needed")
                    throw Skipped()
                }
                if (started != null && started(img)) {
                    trace("not clicking $what: the Challenge has started")
                    throw ChallengeStarted()
                }
                val t = now()
                val since = changedSince ?: t.also {
                    changedSince = it
                    changedWaited0 = stats.waitedMs
                    trace("$what: the screen changed before the tap (${vision.screen(img)?.id}), looking again")
                }
                if (t - since < LOOK_AGAIN + (stats.waitedMs - changedWaited0)) {
                    nap(POLL_MS)
                    continue
                }
                val s = vision.screen(img)
                if (s in REDO_SCREENS) {
                    trace("not clicking $what: ${s?.id} on screen, doing it later")
                    throw Redo()
                }
                throw fail(StopReason.FORGE_SCREEN_CHANGED, "screen_changed", img, listOf(what))
            }
            var bx = point.first.toDouble()
            var by = point.second.toDouble()
            if (randomOffset) {
                bx += uniform(-spread.first.toDouble(), spread.first.toDouble())
                by += uniform(-spread.second.toDouble(), spread.second.toDouble())
            }
            val zone = layout.forbiddenZone(bx, by, screen, allow)
            if (zone != null) {
                throw fail(StopReason.FORGE_FORBIDDEN_TAP, "forbidden", img, listOf(what, "@log_forge_zone_$zone"))
            }
            val hold = holdMs()
            val (dx, dy) = toDevice(bx, by)
            val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else {
                gestures++
                io.tapper.tap(dx, dy, hold)
            }
            trace("click $what (${f1(bx)}, ${f1(by)}) on ${screen.id} hold=${hold}ms -> $r")
            if (r != TapResult.NOT_SENT) return img
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    private fun tapUntil(what: String, tap: (Int) -> Boolean, took: (Int) -> Boolean, noEffect: (Int) -> Nothing): Taps {
        var k = 1
        if (!tap(k)) return Taps(0, false)
        while (true) {
            if (took(k)) return Taps(k, true)
            if (k >= MAX_TAP_TRIES) noEffect(k)
            k++
            retapLabel = what
            retapTry = k
            if (!tap(k)) return Taps(k - 1, false)
        }
    }

    private fun retap(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, screen: ForgeScreen,
                      spread: Pair<Int, Int>, allow: Set<String> = emptySet()): Img? {
        retapSkipped = null
        val im = grab()
        if (!check(im)) {
            retapSkipped = im
            return null
        }
        trace("$retapLabel tap ignored, tapping again (try $retapTry/$MAX_TAP_TRIES)")
        return try {
            click(point, check, what, screen, spread, allow, skip = { retapSkipped = it; true })
        } catch (e: Skipped) {
            null
        }
    }

    private var retapSkipped: Img? = null
    private var retapLabel = ""
    private var retapTry = 0

    private fun tapWait(k: Int, short: Long = RETAP_WAIT): Long = if (k < MAX_TAP_TRIES) short else max(short, ACTION_TIMEOUT)

    private fun scrollCards() {
        val l = layout
        for (x in intArrayOf(l.SCROLL_FROM, l.SCROLL_TO)) {
            val zone = l.forbiddenZone(x.toDouble(), ForgeLayout.SCROLL_Y.toDouble(), ForgeScreen.UPGRADE)
            if (zone != null) {
                throw fail(StopReason.FORGE_FORBIDDEN_TAP, "forbidden", null, listOf(W_SCROLL, "@log_forge_zone_$zone"))
            }
        }
        var notSent = 0
        while (true) {
            waitPointer()
            val img = grab()
            if (vision.screen(img) != ForgeScreen.UPGRADE) {
                if (!io.gate.gameOnTop()) continue
                throw fail(StopReason.FORGE_SCREEN_CHANGED, "screen_changed", img, listOf(W_SCROLL))
            }
            val y = ForgeLayout.SCROLL_Y.toDouble()
            val a = toDevice(l.SCROLL_FROM.toDouble(), y)
            val b = toDevice(l.SCROLL_TO.toDouble(), y)
            val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else {
                gestures++
                io.tapper.swipe(a.first, a.second, b.first, b.second, SWIPE_MS)
            }
            trace("drag cards left ${l.SCROLL_FROM} -> ${l.SCROLL_TO} -> $r")
            if (r != TapResult.NOT_SENT) return
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    private fun waitFor(timeout: Long, interval: Long = POLL_MS, cond: (Img) -> Boolean): Img? {
        val waited0 = stats.waitedMs
        val deadline = now() + timeout
        while (true) {
            val img = grab()
            if (cond(img)) return img
            if (now() > deadline + (stats.waitedMs - waited0)) return null
            nap(interval - lastGrabMs)
        }
    }

    private data class Seen(val img: Img?, val screen: ForgeScreen?)

    private fun waitState(states: Set<ForgeScreen>, timeout: Long): Seen {
        var seen: ForgeScreen? = null
        val img = waitFor(timeout) { im -> vision.screen(im).also { seen = it } in states }
        return Seen(img, seen)
    }

    private fun popupInstead(seen: ForgeScreen?, expected: ForgeScreen?, what: String): Boolean {
        if (seen == null || seen == expected || seen !in ForgeScreen.POPUPS) return false
        trace("${seen.id} popup appeared instead of $what: closing it first")
        return true
    }

    private fun settle(state: ForgeScreen, region: Rect, timeout: Long = PANEL_MAX_WAIT, key: ((Img) -> Any?)? = null,
                       hold: Long = PANEL_HOLD): Img? {
        val waited0 = stats.waitedMs
        val deadline = now() + timeout
        var ref: ShortArray? = null
        var refKey: Any? = null
        var since = now()
        while (true) {
            val img = grab()
            if (vision.screen(img) != state) return null
            val cur = vision.smallGray(img, region)
            val curKey = key?.invoke(img)
            if (ref == null || vision.meanAbsDiff(cur, ref) > ForgeLayout.PANEL_STILL || curKey != refKey) {
                ref = cur
                refKey = curKey
                since = now()
            } else if (now() - since >= hold) {
                return img
            }
            if (now() > deadline + (stats.waitedMs - waited0)) return img
            nap(POLL_MS)
        }
    }

    private fun requestOpen(img: Img): Boolean = vision.popup(img) == ForgeScreen.REQUEST && vision.requestTab(img)

    private fun waitRequestTab(first: Img? = null): Img {
        var img = first ?: grab()
        var since: Long? = null
        var waited0 = 0L
        while (vision.popup(img) == ForgeScreen.REQUEST && !vision.requestTab(img)) {
            val t = now()
            if (since == null) {
                since = t
                waited0 = stats.waitedMs
                trace("reward banner over the Request tabs: waiting, tapping nothing")
            } else if (t - since - (stats.waitedMs - waited0) > REQUEST_BANNER_WAIT) {
                throw fail(StopReason.FORGE_UNKNOWN_POPUP, "request_banner", img)
            }
            nap(POLL_MS)
            img = grab()
        }
        if (since != null) trace("Request tabs visible again after ${f1((now() - since) / 1000.0)} s")
        return img
    }

    private fun settleRequest(region: Rect, key: (Img) -> Any?): Img? {
        val v = vision
        val waited0 = stats.waitedMs
        val deadline = now() + REQUEST_BANNER_WAIT
        while (true) {
            if (v.popup(waitRequestTab()) != ForgeScreen.REQUEST) return null
            val img = settle(ForgeScreen.REQUEST, region, key = { im -> Pair(v.requestTab(im), key(im)) })
            if (img == null || v.requestTab(img)) return img
            if (now() > deadline + (stats.waitedMs - waited0)) throw fail(StopReason.FORGE_UNKNOWN_POPUP, "request_banner", img)
        }
    }

    private fun cooling(job: String): Boolean = now() < (cool[job] ?: Long.MIN_VALUE)

    private fun idle(ms: Long) {
        val deadline = now() + ms
        while (now() < deadline && !gracefulFlag) {
            checkStop()
            io.sleeper.sleep(min(IDLE_SLICE, max(1L, deadline - now())))
        }
    }

    private fun closePopup(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null) {
        pauseBefore(POPUP_SETTLE)
        var img = grab()
        val still: (Img) -> Boolean = if (kind == ForgeScreen.REQUEST) {
            img = waitRequestTab(img)
            ::requestOpen
        } else { im -> vision.popup(im) == kind }
        val point = if (still(img)) vision.tapClosePoint(img) else null
        if (point == null || (guard != null && !guard(point))) return
        val spread = ForgeLayout.SPREAD.getValue("tap_close")
        val open = { im: Img -> still(im) && vision.tapClosePoint(im) != null }
        tapUntil("Tap to close", tap = { k ->
            if (k > 1) retap(point, open, "Tap to close", kind, spread) != null
            else { click(point, still, "Tap to close", kind, spread); true }
        }, took = { k -> waitFor(tapWait(k)) { vision.popup(it) != kind } != null },
            noEffect = { throw fail(StopReason.FORGE_POPUP_STUCK, "popup_stuck", null, listOf("@" + kind.key)) })
        stats.popupsClosed++
        log("log_forge_popup_closed", listOf("@" + kind.key))
        emit()
    }

    private fun sellDue(img: Img): Boolean? {
        if (vision.storageFull(img)) return true
        if (settings.sellAt <= 0) return false
        val n = vision.storageCount(img) ?: return null
        return n.first >= settings.sellAt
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
        if (c.missions && v.missionClaimable(img)) return Job.MISSION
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

    private fun doJob(job: Job, img: Img) = when (job) {
        Job.SELL -> sell(img)
        Job.FEVER -> fever()
        Job.MISSION -> claimMission()
        Job.CHALLENGE -> challenge()
        Job.UPGRADE -> openUpgrade()
        Job.REQUEST -> claimRequests()
        Job.WAIT_RESTED -> {
            trace("FEVER ready but Artena is tired: waiting")
            idle(TIRED_RECHECK)
        }
    }

    private fun sell(trigger: Img) {
        val v = vision
        val l = layout
        val atLimit = !v.storageFull(trigger)
        val due = { im: Img -> v.screen(im) == ForgeScreen.MAIN && sellDue(im) == true }
        val spread = ForgeLayout.SPREAD.getValue("storage")
        pauseBefore(SETTLE_DEFAULT)
        var before: Img = trigger
        var opened = Seen(null, null)
        val taps = try {
            tapUntil("storage", tap = { k ->
                if (k == 1) {
                    before = click(l.STORAGE_TAP, due, W_STORAGE, ForgeScreen.MAIN, spread,
                        lookAgain = if (atLimit) { { v.screen(it) == ForgeScreen.MAIN && sellDue(it) != true } } else null,
                        lookAgainMs = if (atLimit) SELL_RECHECK else 0)
                    val count0 = if (v.storageFull(before)) null else v.storageCount(before)
                    if (count0 == null) log("log_forge_storage_full")
                    else log("log_forge_storage_at", listOf(count0.first.toString(), settings.sellAt.toString()))
                    true
                } else if (gracefulFlag) {
                    trace("storage did not open and Stop was pressed: not tapping again")
                    retapSkipped = null
                    false
                } else retap(l.STORAGE_TAP, due, W_STORAGE, ForgeScreen.MAIN, spread)?.also { before = it } != null
            }, took = { k ->
                opened = waitState(setOf(ForgeScreen.STORAGE), tapWait(k, STORAGE_OPEN_WAIT))
                opened.img != null || opened.screen != ForgeScreen.MAIN
            }, noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "storage_not_open", null, listOf(W_STORAGE, n.toString())) })
        } catch (e: NotDue) {
            trace("storage line unreadable or below the limit for ${SELL_RECHECK}ms: not selling now")
            return
        }
        if (!taps.took) {
            if (gracefulFlag && retapSkipped == null) return
            if (retapSkipped?.let { v.screen(it) } == ForgeScreen.MAIN) {
                trace("storage no longer due after the ignored tap: not selling now")
                return
            }
        }
        if (opened.img == null) opened = waitState(setOf(ForgeScreen.STORAGE), ACTION_TIMEOUT - STORAGE_OPEN_WAIT)
        val count = if (v.storageFull(before)) null else v.storageCount(before)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.STORAGE, "the storage")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "storage_not_open", null, listOf(W_STORAGE, scr(opened.screen)))
        }
        val img = settle(ForgeScreen.STORAGE, l.STORAGE_SETTLE)
        if (img == null && popupInstead(v.screen(grab()), ForgeScreen.STORAGE, "the storage")) return
        if (img == null || !v.sellAllReady(img)) {
            throw fail(StopReason.FORGE_UNEXPECTED, "storage_changed", img,
                listOf(W_STORAGE, scr(img?.let { v.screen(it) })))
        }
        val sellSpread = ForgeLayout.SPREAD.getValue("sell_all")
        var pressed: Img = img
        var pressedAt = now()
        var waitedAt = stats.waitedMs
        tapUntil("Sell All", tap = { k ->
            if (k == 1) pressed = click(l.SELL_ALL, v::sellAllReady, "Sell All", ForgeScreen.STORAGE, sellSpread)
            else if (retap(l.SELL_ALL, { sameStorage(pressed, it) }, "Sell All", ForgeScreen.STORAGE, sellSpread) == null) {
                return@tapUntil false
            }
            pressedAt = now()
            waitedAt = stats.waitedMs
            true
        }, took = { !sellAllIgnored(pressed) },
            noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "sell_all", null, listOf("Sell All", n.toString())) })
        val sinceLast = now() - pressedAt - (stats.waitedMs - waitedAt)
        var back = waitState(setOf(ForgeScreen.MAIN), (SELL_TIMEOUT - sinceLast).coerceAtLeast(0L))
        if (back.img == null && back.screen == ForgeScreen.STORAGE) {
            closePopup(ForgeScreen.STORAGE)
            back = waitState(setOf(ForgeScreen.MAIN), ACTION_TIMEOUT)
        }
        if (back.img == null && popupInstead(back.screen, ForgeScreen.STORAGE, "the forge after Sell All")) return
        val after = back.img
            ?: throw fail(StopReason.FORGE_UNEXPECTED, "after_sell", null, listOf("Sell All", scr(back.screen)))
        if (v.storageFull(after)) throw fail(StopReason.FORGE_SELL_FAILED, "sell_failed", after)
        if (count != null) {
            val left = v.storageCount(after)
            if (left != null && left.first >= count.first) {
                throw fail(StopReason.FORGE_SELL_NOT_LESS, "sell_not_less", after, listOf(left.first.toString()))
            }
        }
        stats.sold++
        log("log_forge_sold", listOf(stats.sold.toString()), Level.BUY)
        emit()
    }

    private fun sameStorage(pressed: Img, img: Img): Boolean {
        val v = vision
        val l = layout
        fun diff(region: Rect) = v.meanAbsDiff(v.smallGray(img, region), v.smallGray(pressed, region))
        return v.screen(img) == ForgeScreen.STORAGE && v.sellAllReady(img) &&
            diff(l.STORAGE_COUNT_STRIP) <= ForgeLayout.STRIP_CHANGED && diff(l.STORAGE_SETTLE) <= ForgeLayout.PANEL_STILL
    }

    private fun sellAllIgnored(pressed: Img): Boolean =
        waitFor(SELL_ALL_WAIT) { !sameStorage(pressed, it) } == null

    private fun fever() {
        val v = vision
        val l = layout
        val spread = ForgeLayout.SPREAD.getValue("fever")
        pauseBefore(SETTLE_DEFAULT)
        val pre = grab()
        trace("FEVER check: stamina ${v.stamina(pre)}")
        if (v.artenaTired(pre)) return
        click(l.FEVER_TAP, { v.screen(it) == ForgeScreen.MAIN && !v.feverActive(it) }, "FEVER", ForgeScreen.MAIN, spread)
        val still = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.feverReady(im) && !v.artenaTired(im) }
        var taps = 1
        var img: Img?
        while (true) {
            var tiredSeen = false
            val started = { im: Img ->
                val main = v.screen(im) == ForgeScreen.MAIN
                if (main && v.artenaTired(im)) tiredSeen = true
                !main || v.feverActive(im)
            }
            img = waitFor(max(FEVER_CONFIRM, RETAP_WAIT)) { started(it) }
            if (img != null) break
            val again = grab()
            val againMain = v.screen(again) == ForgeScreen.MAIN
            trace("FEVER not on after the tap: stamina ${v.stamina(again)}, tired seen $tiredSeen")
            if (tiredSeen || (againMain && v.artenaTired(again))) {
                feverTiredMiss()
                return
            }
            if (!againMain) return
            if (taps >= MAX_TAP_TRIES) throw fail(StopReason.FORGE_FEVER_NO_EFFECT, "fever", again, listOf(taps.toString()))
            retapLabel = "FEVER"
            retapTry = taps + 1
            if (retap(l.FEVER_TAP, still, "FEVER", ForgeScreen.MAIN, spread) == null) {
                val late = grab()
                if (started(late)) {
                    img = late
                    break
                }
                if (v.artenaTired(late)) {
                    feverTiredMiss()
                    return
                }
                throw fail(StopReason.FORGE_FEVER_NO_EFFECT, "fever", late, listOf(taps.toString()))
            }
            taps++
        }
        feverTiredMisses = 0
        if (v.screen(img!!) == ForgeScreen.MAIN) {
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
        trace("FEVER tap ignored: Artena is tired, trying again when she has rested")
    }

    private fun challenge() {
        val v = vision
        val l = layout
        pauseBefore(SETTLE_DEFAULT)
        val full = l.CHALLENGE_DOTS.size
        val started = { im: Img -> v.screen(im).let { it in ForgeScreen.RUNNING || it in ForgeScreen.RESULTS } }
        val ready = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.challengeDots(im) == full }
        val labelSpread = ForgeLayout.SPREAD.getValue("challenge_label")
        var opened = Seen(null, null)
        try {
            val taps = tapUntil("Challenge popup", tap = { k ->
                if (k > 1) retap(l.CHALLENGE_LABEL, ready, W_CHALLENGE_POPUP, ForgeScreen.MAIN, labelSpread) != null
                else {
                    click(l.CHALLENGE_LABEL, ready, W_CHALLENGE_POPUP, ForgeScreen.MAIN, labelSpread, started = started)
                    true
                }
            }, took = { k ->
                opened = waitState(setOf(ForgeScreen.CHALLENGE), tapWait(k, STORAGE_OPEN_WAIT))
                opened.img != null || opened.screen != ForgeScreen.MAIN
            }, noEffect = { n ->
                throw fail(StopReason.FORGE_NO_EFFECT, "challenge_not_open", null, listOf(W_CHALLENGE_POPUP, n.toString()))
            })
            if (!taps.took) return
        } catch (e: ChallengeStarted) {
            challengeStarted()
            return
        }
        if (opened.img == null && opened.screen !in ForgeScreen.POPUPS) opened = waitState(setOf(ForgeScreen.CHALLENGE), ACTION_TIMEOUT)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.CHALLENGE, "Promotion Rewards")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "challenge_not_open", null, listOf("Challenge", scr(opened.screen)))
        }
        val img = settle(ForgeScreen.CHALLENGE, l.CHALLENGE_SETTLE)
        val state = img?.let { v.challengeButton(it) }
        if (state != ButtonState.LIT) {
            val s = img?.let { v.buttonStyle(it) } ?: ButtonStyle(0.0, 0.0, 0)
            log("log_forge_challenge_not_lit", listOf(g(CHALLENGE_COOLDOWN / 60_000.0)), Level.WARN)
            trace("challenge button: state=$state mean=${f0(s.mean)} sat=${f0(s.sat)} white=${s.white}")
            cool["challenge"] = now() + CHALLENGE_COOLDOWN
            closePopup(ForgeScreen.CHALLENGE)
            return
        }
        val lit = { im: Img -> v.popup(im) == ForgeScreen.CHALLENGE && v.challengeButton(im) == ButtonState.LIT }
        val btnSpread = ForgeLayout.SPREAD.getValue("challenge_btn")
        try {
            tapUntil("Challenge", tap = { k ->
                if (k > 1) retap(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, btnSpread) != null
                else {
                    click(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, btnSpread, started = started)
                    true
                }
            }, took = { k -> waitFor(tapWait(k)) { !lit(it) } != null },
                noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "challenge", null, listOf("Challenge", n.toString())) })
        } catch (e: ChallengeStarted) {
        }
        challengeStarted()
    }

    private fun challengeStarted(logIt: Boolean = true) {
        graceUntil = now() + CHALLENGE_WAIT
        challengeStartUntil = now() + CHALLENGE_WAIT
        if (logIt) log("log_forge_challenge_started")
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
            trace("result popup ${kind.id} is not at its expected place")
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", null)
        }
        val useRetry = !won && retryMode() && lossStreak + 1 < LOSS_STREAK_MAX && !gracefulFlag && !timeUp() && guard == null
        val point = if (won) l.CONFIRM_BTN else if (useRetry) l.RETRY_BTN else l.BACK_BTN
        val what = if (won) "Confirm" else if (useRetry) "Retry" else "Back"
        val allow = if (useRetry) setOf("retry_popup") else emptySet()
        val inPlace = { im: Img -> v.popup(im) == kind && v.resultPopupAligned(im, kind) }
        val spread = ForgeLayout.SPREAD.getValue(if (won) "confirm_btn" else if (useRetry) "retry_btn" else "back_btn")
        val taps = tapUntil(what, tap = { k ->
            if (k > 1) retap(point, inPlace, what, kind, spread, allow) != null
            else {
                click(point, inPlace, what, kind, spread, allow)
                true
            }
        }, took = { k -> waitFor(tapWait(k, RESULT_RETAP_WAIT)) { v.popup(it) != kind } != null },
            noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "challenge_result", null, listOf(what, n.toString())) })
        if (!taps.took && retapSkipped?.let { v.popup(it) } == kind) {
            trace("result popup ${kind.id} is not at its expected place")
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", retapSkipped)
        }
        graceUntil = now() + CHALLENGE_WAIT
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
            retryUntil = now() + CHALLENGE_WAIT
            afterRetry = true
            challengeStarted(logIt = false)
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

    private fun claimMission() {
        val v = vision
        val ok = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.missionClaimable(im) }
        val spread = ForgeLayout.SPREAD.getValue("mission")
        val allow = setOf("mission")
        pauseBefore(MISSION_LOOK)
        if (!ok(grab())) return
        var before: Img? = null
        var img: Img? = null
        val taps = tapUntil("Mission card", tap = { k ->
            if (k > 1) retap(layout.MISSION_TAP, { ok(it) && !v.missionChanged(before!!, it) }, W_MISSION, ForgeScreen.MAIN,
                spread, allow) != null
            else {
                before = click(layout.MISSION_TAP, ok, W_MISSION, ForgeScreen.MAIN, spread, allow = allow)
                true
            }
        }, took = { k ->
            img = waitFor(tapWait(k, MISSION_WAIT)) { v.screen(it) != ForgeScreen.MAIN || v.missionChanged(before!!, it) }
            img != null
        }, noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "mission", null, listOf(W_MISSION, n.toString())) })
        if (!taps.took) {
            val s = retapSkipped
            if (s == null || v.screen(s) != ForgeScreen.MAIN || !v.missionChanged(before!!, s)) return
            img = s
        }
        if (v.screen(img!!) != ForgeScreen.MAIN) return
        stats.missions++
        log("log_forge_mission", listOf(stats.missions.toString()), Level.BUY)
        emit()
        nap(MISSION_SETTLE)
    }

    private fun claimRequests() {
        val v = vision
        val l = layout
        val day = requestDayNow().first
        pauseBefore(SETTLE_DEFAULT)
        val btnReady = { im: Img -> v.screen(im) == ForgeScreen.MAIN && (v.requestDot(im) || v.requestNew(im)) }
        val btnSpread = ForgeLayout.SPREAD.getValue("request_btn")
        val btnAllow = setOf("request")
        var opened = Seen(null, null)
        try {
            val taps = tapUntil("Request button", tap = { k ->
                if (k > 1) retap(l.REQUEST_BTN, btnReady, W_REQUEST_BTN, ForgeScreen.MAIN, btnSpread, btnAllow) != null
                else {
                    click(l.REQUEST_BTN, btnReady, W_REQUEST_BTN, ForgeScreen.MAIN, btnSpread, allow = btnAllow,
                        skip = { v.screen(it) == ForgeScreen.MAIN })
                    true
                }
            }, took = { k ->
                opened = waitState(setOf(ForgeScreen.REQUEST), tapWait(k, STORAGE_OPEN_WAIT))
                opened.img != null || opened.screen != ForgeScreen.MAIN
            }, noEffect = { n ->
                throw fail(StopReason.FORGE_NO_EFFECT, "request_not_open", null, listOf(W_REQUEST_BTN, n.toString()))
            })
            if (!taps.took) return
        } catch (e: Skipped) {
            return
        }
        if (opened.img == null && opened.screen !in ForgeScreen.POPUPS) opened = waitState(setOf(ForgeScreen.REQUEST), ACTION_TIMEOUT)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.REQUEST, "the Request popup")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "request_not_open", null, listOf(W_REQUEST_BTN, scr(opened.screen)))
        }
        val img = settleRequest(l.REQUEST_DOT_BAND, v::requestCardDots)
        if (img == null) {
            val gone = grab()
            val s = v.screen(gone)
            if (popupInstead(s, ForgeScreen.REQUEST, "the Request popup")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "request_changed", gone, listOf(W_REQUEST_BTN, scr(s)))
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
                    cool["request"] = now() + minOf(REQUEST_COOLDOWN shl minOf(requestIdle, 8), REQUEST_COOLDOWN_MAX)
                    requestIdle++
                    requestIdleAt = now()
                    log("log_forge_request_none")
                }
            }
            closePopup(ForgeScreen.REQUEST)
            return
        }
        val dx = dots[0]
        val sameCard = { im: Img ->
            requestOpen(im) && v.requestCardDots(im).firstOrNull()?.let { abs(it - dx) <= 6 } == true
        }
        val cardSpread = ForgeLayout.SPREAD.getValue("request_card")
        fun notClaimed() {
            trace("request dots moved before the tap: not claiming now")
            cool["request"] = now() + REQUEST_COOLDOWN
            closePopup(ForgeScreen.REQUEST)
        }
        var done: Img? = null
        val taps = try {
            tapUntil("Request card", tap = { k ->
                if (k > 1) retap(l.requestCardTap(dx), sameCard, W_REQUEST_CARD, ForgeScreen.REQUEST, cardSpread) != null
                else {
                    click(l.requestCardTap(dx), sameCard, W_REQUEST_CARD, ForgeScreen.REQUEST, cardSpread,
                        skip = ::requestOpen)
                    true
                }
            }, took = {
                done = waitRequestClaimed()
                done != null || v.popup(grab()) != ForgeScreen.REQUEST
            }, noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "request_card", null, listOf(W_REQUEST_CARD, n.toString())) })
        } catch (e: Skipped) {
            notClaimed()
            return
        } catch (e: Redo) {
            if (v.popup(grab()) != ForgeScreen.REQUEST) throw e
            notClaimed()
            return
        }
        if (!taps.took) {
            if (retapSkipped?.let { v.popup(it) } == ForgeScreen.REQUEST) done = waitRequestClaimed()
            if (done == null) {
                trace("request dots changed after the ignored claim tap: not claiming now")
                cool["request"] = now() + REQUEST_COOLDOWN
                closePopup(ForgeScreen.REQUEST)
                return
            }
        }
        if (done != null) {
            stats.requests++
            requestIdle = 0
            log("log_forge_request", listOf(stats.requests.toString()), Level.BUY)
            emit()
            when (requestAllComplete()) {
                null -> {
                    cool["request"] = now() + REQUEST_COOLDOWN
                    return
                }
                true -> requestDayDone(day)
                false -> cool["request"] = now() + REQUEST_COOLDOWN
            }
            closePopup(ForgeScreen.REQUEST)
            return
        }
        trace("request popup left after the claim tap")
        cool["request"] = now() + REQUEST_COOLDOWN
    }

    private fun waitRequestClaimed(): Img? {
        val v = vision
        val waited0 = stats.waitedMs
        var deadline = now() + REQUEST_TIMEOUT
        var since: Long? = null
        while (true) {
            var img = grab()
            if (v.popup(img) == ForgeScreen.REQUEST && !v.requestTab(img)) {
                val t0 = now()
                val w0 = stats.waitedMs
                img = waitRequestTab(img)
                deadline += (now() - t0) - (stats.waitedMs - w0)
                since = null
            }
            if (v.popup(img) != ForgeScreen.REQUEST) return null
            if (v.requestCardDots(img).isNotEmpty()) since = null
            else if (since == null) since = now()
            else if (now() - since >= REQUEST_CONFIRM) return img
            if (since == null && now() > deadline + (stats.waitedMs - waited0)) return null
            nap(POLL_MS)
        }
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
        if (v.popup(again) != ForgeScreen.REQUEST) return null
        val still = v.meanAbsDiff(v.smallGray(again, l.REQUEST_CARDS_REGION), v.smallGray(img, l.REQUEST_CARDS_REGION))
        return still <= ForgeLayout.PANEL_STILL && v.requestCardDots(again).isEmpty() && v.requestLeftmostComplete(again)
    }

    private fun requestDayDone(day: String) {
        if (requestDayNow().first != day) {
            trace("daily reset while the Request popup was open: day not stored")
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
        val ready = { im: Img -> v.screen(im) == ForgeScreen.MAIN && (v.upgradeBadge(im) || v.upgradeNew(im) || checkDue()) }
        val spread = ForgeLayout.SPREAD.getValue("upgrade_btn")
        var seen = Seen(null, null)
        val taps = tapUntil("Upgrade", tap = { k ->
            if (k > 1) retap(layout.UPGRADE_BTN, ready, "Upgrade", ForgeScreen.MAIN, spread) != null
            else {
                click(layout.UPGRADE_BTN, ready, "Upgrade", ForgeScreen.MAIN, spread)
                true
            }
        }, took = { k ->
            seen = waitState(setOf(ForgeScreen.UPGRADE), tapWait(k, UPGRADE_OPEN_WAIT))
            seen.img != null || seen.screen != ForgeScreen.MAIN
        }, noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "upgrade_not_open", null, listOf("Upgrade", n.toString())) })
        if (!taps.took) return
        if (seen.img == null && seen.screen !in ForgeScreen.POPUPS) seen = waitState(setOf(ForgeScreen.UPGRADE), ACTION_TIMEOUT)
        if (seen.img == null) {
            if (popupInstead(seen.screen, null, "the Upgrade panel")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "upgrade_not_open", null, listOf("Upgrade", scr(seen.screen)))
        }
        upgradePass()
    }

    private fun upgradePass() {
        val v = vision
        val verdictOn = afterLossChecks()
        val reads = mutableListOf<Boolean?>()
        var bought = 0
        var scrolled = false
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
                val look = waitFor(ARROW_LOOK) { v.screen(it) != ForgeScreen.UPGRADE || v.priceArrows(it).isNotEmpty() }
                if (look != null && v.screen(look) != ForgeScreen.UPGRADE) return
                if (look != null) {
                    img = look
                    arrows = v.priceArrows(look)
                }
            }
            arrows = arrows.filter { layout.priceTapInPanel(it.first) }
            if (arrows.isEmpty()) {
                if (scrolled) {
                    if (verdictOn) panelRead(img!!, reads)
                    exhausted = false
                    break
                }
                if (verdictOn) {
                    panelRead(img!!, reads)
                    val again = grab()
                    if (v.screen(again) != ForgeScreen.UPGRADE) return
                    panelRead(again, reads)
                }
                scrollCards()
                scrolled = true
                continue
            }
            val ax = arrows[0].first
            val before: Img = img!!
            val price = Pair(ax + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y)
            val spread = ForgeLayout.SPREAD.getValue("price")
            val changed = { im: Img -> v.screen(im) != ForgeScreen.UPGRADE || v.cardChanged(before, im, ax) }
            val unchanged = { im: Img -> !changed(im) }
            var after: Img? = null
            val taps = try {
                tapUntil("upgrade card", tap = { k ->
                    if (k == 1) {
                        click(price, { im ->
                            v.screen(im) == ForgeScreen.UPGRADE &&
                                (v.priceArrows(im).any { abs(it.first - ax) <= 6 } || !v.cardChanged(before, im, ax))
                        }, W_UPGRADE_CARD, ForgeScreen.UPGRADE, spread,
                            skip = { im -> moved < UPGRADE_MOVED_RETRIES && v.screen(im) == ForgeScreen.UPGRADE })
                        true
                    } else retap(price, unchanged, W_UPGRADE_CARD, ForgeScreen.UPGRADE, spread) != null
                }, took = {
                    after = waitFor(UPGRADE_TIMEOUT, cond = changed)
                    if (after != null && v.screen(after!!) == ForgeScreen.UPGRADE) {
                        after = settle(ForgeScreen.UPGRADE, layout.PANEL_REGION)
                        after == null || changed(after!!)
                    } else after != null
                }, noEffect = { n -> throw fail(StopReason.FORGE_UPGRADE_NO_CHANGE, "upgrade_no_change", after, listOf(n.toString())) })
            } catch (e: Exception) {
                if (e !is Skipped && e !is Redo) throw e
                if (moved >= UPGRADE_MOVED_RETRIES && v.screen(grab()) == ForgeScreen.UPGRADE) {
                    throw fail(StopReason.FORGE_SCREEN_CHANGED, "screen_changed", null, listOf(W_UPGRADE_CARD))
                }
                if (e is Redo) throw e
                moved++
                trace("upgrade cards moved before the tap: looking again")
                continue
            }
            moved = 0
            val settled = taps.took
            if (!taps.took) {
                after = grab()
            }
            val last = after
            if (settled && last != null && v.screen(last) == ForgeScreen.UPGRADE) ready = last
            bought++
            if (verdictOn) {
                verdict = UpgradeVerdict.DUE
                unsureChecks = 0
            }
            stats.upgrades++
            log("log_forge_upgraded", listOf(stats.upgrades.toString()))
            emit()
            if (last == null || v.screen(last) != ForgeScreen.UPGRADE) return
        }
        if (exhausted) log("log_forge_upgrade_cap", listOf(MAX_UPGRADE_TAPS.toString()), Level.WARN)
        if (bought == 0 && !interrupted) {
            cool["upgrade"] = now() + UPGRADE_COOLDOWN
            if (verdictOn) setVerdict(reads)
            else log("log_forge_upgrade_none", listOf(g(UPGRADE_COOLDOWN / 60_000.0)))
        }
        closeUpgrade()
    }

    private fun panelRead(img: Img, reads: MutableList<Boolean?>): Boolean? {
        val left = vision.upgradesLeft(img)
        reads.add(left)
        trace("upgrade panel read r${reads.size}: $left")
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
        } else if (reads.size >= 3 && reads.all { it == false }) {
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
        trace("upgrade verdict $verdict (reads $reads, unsure $unsureChecks)")
        if (stage != verdictLogged) {
            verdictLogged = stage
            log(key, args)
        }
    }

    private fun closeUpgrade(guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        if (guard != null && !guard(layout.UPGRADE_CLOSE)) return false
        pauseBefore(SETTLE_DEFAULT)
        val panel = { im: Img -> vision.screen(im) == ForgeScreen.UPGRADE }
        val spread = ForgeLayout.SPREAD.getValue("close_upgrade")
        val back = setOf(ForgeScreen.MAIN) + ForgeScreen.POPUPS
        var r = Seen(null, null)
        tapUntil("close Upgrade", tap = { k ->
            if (k > 1) retap(layout.UPGRADE_CLOSE, panel, W_CLOSE_UPGRADE, ForgeScreen.UPGRADE, spread) != null
            else {
                click(layout.UPGRADE_CLOSE, panel, W_CLOSE_UPGRADE, ForgeScreen.UPGRADE, spread)
                true
            }
        }, took = { k ->
            r = waitState(back, tapWait(k))
            r.img != null || r.screen != ForgeScreen.UPGRADE
        }, noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "upgrade_not_closed", null, listOf(W_CLOSE_UPGRADE, n.toString())) })
        if (r.img == null) r = waitState(back, ACTION_TIMEOUT)
        if (r.img == null) {
            throw fail(StopReason.FORGE_UNEXPECTED, "upgrade_not_closed", null, listOf(W_CLOSE_UPGRADE, scr(r.screen)))
        }
        return true
    }

    private fun lockLayout(first: Img): Img {
        var waited0 = stats.waitedMs
        var deadline = now() + LOCK_WAIT
        var img = first
        var traced = false
        var logged = false
        var closes = 0
        var runSince: Long? = null
        var runWaited0 = 0L
        val refused = HashSet<ForgeScreen>()
        while (true) {
            when (val r = vision.lock(img)) {
                is ForgeLock.Locked -> {
                    trace("layout ${r.layout}")
                    return img
                }
                is ForgeLock.Unsupported -> {
                    trace("lock: unsupported ${r.detail}")
                    throw fail(StopReason.UNSUPPORTED_SCREEN, "unsupported", img)
                }
                is ForgeLock.NotForge -> {
                    if (gracefulFlag) throw StopRequested()
                    if (!traced) {
                        traced = true
                        trace("lock: ${r.detail}")
                    }
                    val s = vision.screen(img)
                    if (s == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
                    if (s in ForgeScreen.RUNNING) {
                        val t = now()
                        val since = runSince ?: t.also {
                            runSince = it
                            runWaited0 = stats.waitedMs
                            trace("lock: a Challenge is running, waiting for its result")
                        }
                        if (t - since > CHALLENGE_RUN_MAX + (stats.waitedMs - runWaited0)) {
                            throw fail(StopReason.FORGE_CHALLENGE_STUCK, "challenge_stuck", img, listOf(g(CHALLENGE_RUN_MAX / 1000.0)))
                        }
                        waited0 = stats.waitedMs
                        deadline = max(t + LOCK_WAIT, graceUntil)
                        nap(LOOP_SLEEP)
                        img = grab()
                        continue
                    }
                    runSince = null
                    if (closes < LOCK_CLOSES && closeBeforeLock(s, refused)) {
                        closes++
                        waited0 = stats.waitedMs
                        deadline = max(now() + LOCK_WAIT, graceUntil)
                        img = grab()
                        continue
                    }
                    if (!logged) {
                        logged = true
                        log("wait_forge_main", level = Level.WARN)
                    }
                    if (now() > deadline + (stats.waitedMs - waited0)) {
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
                if (!it && refused.add(s)) trace("lock: ${s.id} not closed, tap $p not proven safe on $l")
            }
        }
        return try { closeNow(s, safe) } catch (e: Redo) { false }
    }

    private fun closeNow(s: ForgeScreen, safe: (Pair<Int, Int>, String) -> Boolean): Boolean {
        return when (s) {
            in ForgeScreen.POPUPS -> {
                val closed = stats.popupsClosed
                closePopup(s) { safe(it, "tap_close") }
                stats.popupsClosed > closed
            }
            in ForgeScreen.RESULTS ->
                challengeResult(s) { safe(it, if (s == ForgeScreen.CHALLENGE_SUCCESS) "confirm_btn" else "back_btn") }.also {
                    if (it) shiftMs = 0
                }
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
        val spread = ForgeLayout.SPREAD.getValue("retry_confirm")
        val point = layout.RETRY_CONFIRM_BTN
        try {
            tapUntil("Confirm", tap = { k ->
                if (k > 1) retap(point, lit, "Confirm", ForgeScreen.COVERED, spread) != null
                else {
                    click(point, lit, "Confirm", ForgeScreen.COVERED, spread, skip = { im -> !lit(im) })
                    true
                }
            }, took = { k -> waitFor(tapWait(k, RESULT_RETAP_WAIT)) { v.retryConfirm(it) == null } != null },
                noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "retry_confirm", null, listOf("Confirm", n.toString())) })
        } catch (e: Skipped) {
            return
        }
        retryUntil = 0L
        challengeStarted(logIt = false)
        log("log_forge_retry_confirm")
    }

    private fun timeUp(): Boolean =
        settings.maxMinutes > 0 && stats.elapsedMs(io.clock) >= settings.maxMinutes * 60_000.0

    private fun loop(start: Img) {
        val v = vision
        val first = v.screen(start)
        if (first !in START_SCREENS) throw fail(StopReason.FORGE_NOT_FORGE, "not_forge", start)
        log("log_forge_begin", listOf(jobsText(), g(settings.checkEverySec)))
        if (settings.maxMinutes > 0) log("log_forge_time_limit", listOf(g(settings.maxMinutes)))
        emit()
        var unknownSince: Long? = null
        var idleLogged = false
        var last: Any? = "start"
        var runSince: Long? = null
        while (true) {
            val img = grab()
            val shift = shiftMs
            shiftMs = 0
            if (shift > 0) {
                unknownSince = unknownSince?.plus(shift)
                runSince = runSince?.plus(shift)
                if (graceUntil != 0L) graceUntil += shift
                if (challengeStartUntil != 0L) challengeStartUntil += shift
                if (retryUntil != 0L) retryUntil += shift
            }
            val s = v.screen(img)
            stats.screen = s?.id ?: "unknown"
            if (s != last) {
                trace("screen ${s?.id}")
                last = s
            }
            if (s == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
            if (gracefulFlag && s !in ForgeScreen.POPUPS && s !in ForgeScreen.RESULTS && s != ForgeScreen.UPGRADE) {
                throw StopRequested()
            }
            if (s != null && s != ForgeScreen.COVERED) unknownSince = null
            if (s !in ForgeScreen.RUNNING) runSince = null
            if (s in ForgeScreen.RUNNING || s in ForgeScreen.RESULTS) challengeStartUntil = 0L
            if (challengeStartUntil != 0L && now() >= challengeStartUntil) {
                trace("the Challenge screen did not show within ${CHALLENGE_WAIT}ms after the press")
                challengeStartUntil = 0L
            }
            if (challengeStartUntil != 0L && (s == ForgeScreen.MAIN || s in ForgeScreen.POPUPS || s == ForgeScreen.UPGRADE)) {
                idleLogged = false
                nap(LOOP_SLEEP)
                continue
            }
            try { when {
                s in ForgeScreen.RESULTS -> {
                    idleLogged = false
                    retryUntil = 0L
                    afterRetry = false
                    challengeResult(s!!)
                }
                s in ForgeScreen.RUNNING -> {
                    idleLogged = false
                    val t = now()
                    if (runSince == null) runSince = t
                    if (t - runSince!! > CHALLENGE_RUN_MAX) {
                        throw fail(StopReason.FORGE_CHALLENGE_STUCK, "challenge_stuck", img, listOf(g(CHALLENGE_RUN_MAX / 1000.0)))
                    }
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
                    if (job != null) {
                        idleLogged = false
                        doJob(job, img)
                        continue
                    }
                    if (!idleLogged) {
                        log("log_forge_idle", listOf(g(settings.checkEverySec)))
                        idleLogged = true
                    }
                    idle((settings.checkEverySec * 1000).toLong())
                }
                else -> {
                    val t = now()
                    if (unknownSince == null) unknownSince = t
                    if (!io.gate.gameOnTop()) continue
                    val ask = if (t < retryUntil) v.retryConfirm(img) else null
                    if (ask != null) {
                        unknownSince = null
                        if (ask == RetryAsk.FADING) {
                            nap(LOOP_SLEEP)
                            continue
                        }
                        retryConfirm()
                        continue
                    }
                    if (s == ForgeScreen.COVERED && t - unknownSince!! > UNKNOWN_POPUP_WAIT) {
                        throw fail(StopReason.FORGE_UNKNOWN_POPUP, "unknown_popup", img)
                    } else if (s == null && t - unknownSince!! > UNKNOWN_WAIT && t >= graceUntil) {
                        throw fail(StopReason.FORGE_UNKNOWN_SCREEN, "unknown_screen", img, listOf(g(UNKNOWN_WAIT / 1000.0)))
                    }
                    nap(LOOP_SLEEP)
                }
            } } catch (e: Redo) {
                idleLogged = false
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
            args = listOf(e.toString())
            failed = true
            unexpected = e
        }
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
        const val TIRED_RECHECK = 500L
        const val FEVER_CONFIRM = 2_000L
        const val FEVER_TIRED_MISSES = 3
        const val FEVER_SETTLE = 1_000L
        const val POPUP_SETTLE = 500L
        const val ACTION_TIMEOUT = 6_000L
        const val UPGRADE_OPEN_WAIT = 1_500L
        const val STORAGE_OPEN_WAIT = 1_500L
        const val SELL_ALL_WAIT = 3_000L
        const val MAX_TAP_TRIES = 5
        const val RETAP_WAIT = 1_000L
        const val RESULT_RETAP_WAIT = 1_500L
        const val LOOK_AGAIN = 2_000L
        const val MISSION_WAIT = 2_000L
        val RESULT_BUTTONS = Rect(377, 358, 587, 428)
        val REDO_SCREENS: Set<ForgeScreen> = ForgeScreen.POPUPS + ForgeScreen.RESULTS +
            ForgeScreen.RUNNING + setOf(ForgeScreen.MAIN, ForgeScreen.UPGRADE, ForgeScreen.CONNECTION)
        const val SELL_TIMEOUT = 8_000L
        const val UPGRADE_TIMEOUT = 5_000L
        const val PANEL_HOLD = 600L
        const val PANEL_MAX_WAIT = 5_000L
        const val MAX_UPGRADE_TAPS = 100
        const val UPGRADE_MOVED_RETRIES = 3
        const val UNKNOWN_POPUP_WAIT = 3_000L
        const val UNKNOWN_WAIT = 6_000L
        const val CHALLENGE_WAIT = 30_000L
        const val CHALLENGE_RUN_MAX = 40_000L
        const val CHALLENGE_RETRY = 60_000L
        const val MISSION_LOOK = 300L
        const val MISSION_SETTLE = 3_300L
        const val ARROW_LOOK = 800L
        const val UPGRADE_COOLDOWN = 120_000L
        const val CHALLENGE_COOLDOWN = 300_000L
        const val LOSS_STREAK_MAX = 10
        const val UNSURE_FIGHT_AFTER = 2
        const val REQUEST_COOLDOWN = 300_000L
        const val REQUEST_COOLDOWN_MAX = 1_800_000L
        const val REQUEST_TIMEOUT = 5_000L
        const val REQUEST_CONFIRM = 500L
        const val REQUEST_BANNER_WAIT = 20_000L
        const val LOOP_SLEEP = 300L
        const val CHALLENGE_SLEEP = 800L
        const val ACTIVITY_EVERY = io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore.RETRY_COOLDOWN_MS
        const val POPUP_PLACE_WAIT = 1_000L
        const val POLL_MS = 100L
        const val GAME_BACK_SETTLE = 1_000L
        const val GATE_POLL = 200L
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L
        const val IDLE_SLICE = 200L
        const val WAIT_SLICE = 100L
        const val LOCK_WAIT = 10_000L
        const val LOCK_RETRY = 300L
        const val LOCK_CLOSES = 5
        const val SELL_RECHECK = 2_000L
        const val SWIPE_MS = 550L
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
        const val W_SCROLL = "@log_forge_what_scroll"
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
