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

/**
 * Port of forge.py ForgeBot (idle-forge/forge.py 552-1193): same jobs, job order, thresholds, timings and safety rules,
 * with the Android differences of the build spec (section 3):
 * - every tap: a fresh frame and the screen check right before it, the jittered point checked against the no-tap
 *   areas of that screen ([ForgeLayout.forbiddenZone]), then Geometry.toDevice, refused outside the content and inside
 *   the floating panel (TAP_FAILED);
 * - the game not in front (another app on top, home screen): the bot waits like the PC "minimised" state (no taps,
 *   frames taken meanwhile are never classified, the time is not counted in [ForgeSettings.maxMinutes] nor in the
 *   unknown-screen / Challenge timers). A tap or swipe that comes back NOT_SENT is sent again only after a new frame
 *   passed the same screen check; NOT_SENT twice with the game in front -> TAP_FAILED. CANCELLED is never re-sent;
 * - no Pause; Stop works like Secret Shop: [stop] finishes the current step (a purchase, closing the panel or popup
 *   it opened) and ends the run (also at once while waiting for the game), [stopNow] stops at the next wait or frame.
 *
 * The layout offsets are locked at the start ([ForgeVision.lock]): on frames wider than 16:9 the forge main screen
 * must show within 10 s, else err_forge_not_forge. Meanwhile the other event screens are handled like in the run when
 * the tap is proven safe before the lock ([lockLayout]): a known "Tap to close." popup is closed, the Upgrade panel is
 * closed, a Challenge result popup gets Back / Confirm, a Challenge in progress is waited for without a tap; any
 * other screen logs wait_forge_main.
 *
 * [run] returns the [StopReason]; [stopArgs] are its message arguments, [stopDiagPath] the diagnostic frame.
 * Arguments that start with '@' are string resource names :app resolves (Strings.byKey), alone or as a ", " list:
 *  - stop_forge_time_up [minutes]; err_forge_not_forge []; err_forge_screen_changed [@what];
 *  - err_forge_forbidden_tap [@what, @zone]; err_forge_unexpected [@what, @screen]; err_forge_no_effect [@what];
 *  - err_forge_fever_no_effect []; err_forge_fever_ignored_tired [misses in a row];
 *  - err_forge_popup_stuck [@screen]; err_forge_sell_failed [];
 *  - err_forge_sell_not_less [items still in the storage];
 *  - err_forge_upgrade_no_change []; err_forge_connection []; err_forge_unknown_popup [];
 *  - err_forge_unknown_screen [secs]; err_forge_challenge_stuck [secs];
 *  - shared: stop_user [], err_touch [secs], err_tap_failed [], err_no_capture [], err_unsupported_screen [],
 *    err_unexpected [exception].
 * "@what" is either a button name kept in English ("Sell All", "FEVER", "Challenge", "Confirm", "Back", "Upgrade",
 * "Tap to close") or "@log_forge_what_*"; "@screen" is "@log_forge_scr_*"; "@zone" is "@log_forge_zone_*".
 */
class IdleForgeBot(
    val io: BotIO,
    val vision: ForgeVision,
    val settings: ForgeSettings = ForgeSettings(),
    val random: Random = Random.Default,
    val onStats: (ForgeStats) -> Unit = {},
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
    /** Keeps the Request day mark between runs (the Requests are done for the in-game day after a claim). */
    val dayStore: ForgeDayStore = MemoryDayStore(),
    /** Time zone of the reset time in log_forge_request_done_today. */
    val zone: ZoneId = ZoneId.systemDefault(),
) {
    val stats = ForgeStats()
    @Volatile var failed: Boolean = false
        private set
    @Volatile var stopArgs: List<String> = emptyList()
        private set
    @Volatile var stopDiagPath: String? = null
        private set

    /** Number of gestures sent to the Tapper. */
    var gestures = 0
        private set

    @Volatile private var gracefulFlag = false
    @Volatile private var nowFlag = false
    private var stopLogged = false
    private var lastImg: Img? = null
    private var lastTouchSeen: Long? = null
    /** Game-wait time not yet applied to the main loop's timers (forge.py _shift). */
    private var shiftMs = 0L
    /** Job -> clock time it may run again (forge.py _cool). */
    internal val cool = HashMap<String, Long>()
    /** After pressing Challenge / Back / Confirm: an unknown full screen is waited for until then. */
    private var graceUntil = 0L
    /** The last Challenge was lost: retry only once every upgrade is bought. */
    internal var lostChallenge = false
    /** FEVER taps in a row the game ignored while Artena was tired ([fever]); reset once FEVER is on. */
    private var feverTiredMisses = 0
    /** The day mark log_forge_request_done_today was written for in this run (once per run and day). */
    private var doneTodayLogged: String? = null
    private val server = ForgeServers.normalize(settings.server)

    private val layout: ForgeLayout get() = vision.layout

    /** A graceful or an immediate stop was requested. */
    val stopRequested: Boolean get() = gracefulFlag || nowFlag

    /** An immediate stop was requested. */
    val stoppingNow: Boolean get() = nowFlag

    /** First Stop: finish the current step, then stop (any thread). */
    fun stop() {
        gracefulFlag = true
    }

    /** Second Stop: stop at once (any thread). */
    fun stopNow() {
        gracefulFlag = true
        nowFlag = true
    }

    private class Finished : Exception("time limit")

    /** [click] gave up: the frame stayed inconclusive ([click]'s lookAgain) for its whole wait; nothing was tapped. */
    private class NotDue : Exception("not due")

    /** [click] did not tap: the frame failed its check but passed [click]'s skip (forge click returns None). */
    private class Skipped : Exception("skipped")

    internal enum class Job { SELL, FEVER, MISSION, CHALLENGE, UPGRADE, REQUEST, WAIT_RESTED }

    // ------------------------------------------------------------------ utilities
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

    /** forge `_stop_now.wait(s)`: sleeps in short slices, an immediate stop ends it. */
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

    /** forge pause(base): with random tap delay, a random wait of at least the Android 50-150 ms tap delay. */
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

    // ------------------------------------------------------------------ frames, the game in front, user touches
    /** forge grab: waits while the game is not in front; null frames are retried every 300 ms for up to 15 s.
     *  A frame is returned only if the game was in front before and after it was taken. */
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
            val img = io.frames.grab()
            if (!io.gate.gameOnTop()) continue          // another app came on top meanwhile: never classify it
            if (img != null) {
                io.diag.remember(img)
                lastImg = img
                return img
            }
            if (now() > deadline) throw BotError(StopReason.NO_CAPTURE)
            io.sleeper.sleep(GRAB_RETRY)
        }
    }

    /** forge wait_restored: the game is not in front; wait (no taps, time not counted). A Stop ends the run. */
    private fun waitForGame() {
        val since = now()
        stats.status = "game"
        stats.waitingSinceMs = since
        // The argument is ForegroundGate.NO_SIGNAL ("switch away from the game and open it again") when the
        // service has seen no window yet; the panel shows this line as its message.
        log("wait_forge_game", listOf(io.gate.topPackage() ?: "none"), Level.WARN)
        traceWindowEvents()
        emit()
        // A late window event (MIUI's home screen as it stops, our own screen after it launched the game) can shut
        // the gate while the game is back in front, and the game sends no event after that. Only while such a window
        // shut it, the frames may reopen it: GAME_SEEN_FRAMES sure forge frames in a row, GAME_SEEN_EVERY apart,
        // the first one GAME_SEEN_EVERY after the wait began, all under the same window event.
        var token: Long? = null
        var seen = 0
        var nextLook = since + GAME_SEEN_EVERY
        try {
            while (!io.gate.gameOnTop()) {
                if (gracefulFlag) throw StopRequested()     // nothing can be finished without the game
                if (now() >= nextLook) {
                    nextLook = now() + GAME_SEEN_EVERY
                    val t = io.gate.staleToken()
                    if (t != token) {
                        token = t
                        seen = 0
                    }
                    if (t != null) {
                        // a look must never end the run (the wait used to read no frame at all): a frame the
                        // source refuses (another app's size or bars) is no frame
                        val img = try { io.frames.peek() } catch (e: BotError) { null }
                        seen = if (img != null && vision.gameVisible(img)) seen + 1 else 0
                        if (seen >= GAME_SEEN_FRAMES) {
                            seen = 0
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

    /** forge wait_pointer: wait until the user stops touching; more than 10 s -> TOUCH_BUSY. */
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

    /** Base point -> device px, refusing points outside the content rect or inside the panel (ShopBot rule). */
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

    // ------------------------------------------------------------------ gestures
    /**
     * forge click: tap [point] only if a fresh frame still passes [check]; the final point (after the random offset)
     * must be outside the no-tap areas of [screen] except [allow]. Returns the checked frame.
     * A frame that fails [check] but passes [lookAgain] (it cannot tell, e.g. the storage line is covered) is not
     * tapped: new frames are looked at for up to [lookAgainMs] (time waiting for the game not counted), then [NotDue].
     * A frame that fails [check] but passes [skip] is not tapped and does not stop the run: [Skipped] (redo it later).
     */
    internal fun click(point: Pair<Int, Int>, check: (Img) -> Boolean, what: String, screen: ForgeScreen,
                       spread: Pair<Int, Int>, allow: Set<String> = emptySet(),
                       lookAgain: ((Img) -> Boolean)? = null, lookAgainMs: Long = 0,
                       skip: ((Img) -> Boolean)? = null): Img {
        var notSent = 0
        val waited0 = stats.waitedMs
        val deadline = now() + lookAgainMs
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
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
            // not delivered: the next round waits for the game if needed and checks the screen again
        }
    }

    /** forge scroll_cards: one sideways drag of the Upgrade cards (right to left). */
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
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    // ------------------------------------------------------------------ waiting
    /** forge wait_for; time spent waiting for the game does not count against [timeout]. */
    private fun waitFor(timeout: Long, interval: Long = POLL_MS, cond: (Img) -> Boolean): Img? {
        val waited0 = stats.waitedMs
        val deadline = now() + timeout
        while (true) {
            val img = grab()
            if (cond(img)) return img
            if (now() > deadline + (stats.waitedMs - waited0)) return null
            nap(interval)
        }
    }

    private data class Seen(val img: Img?, val screen: ForgeScreen?)

    /** forge wait_state: (frame, screen) once the screen is one of [states], or (null, the last screen seen). */
    private fun waitState(states: Set<ForgeScreen>, timeout: Long): Seen {
        var seen: ForgeScreen? = null
        val img = waitFor(timeout) { im -> vision.screen(im).also { seen = it } in states }
        return Seen(img, seen)
    }

    /**
     * A known "Tap to close." popup other than [expected] showed instead of [what] after a tap (Forge Level Up appears
     * by itself when the forge levels up, real run 12/12): not an error. True after a trace line; the caller returns
     * to the main loop, which closes the popup and picks the next job again. Main, unknown or other screens: false.
     */
    private fun popupInstead(seen: ForgeScreen?, expected: ForgeScreen?, what: String): Boolean {
        if (seen == null || seen == expected || seen !in ForgeScreen.POPUPS) return false
        trace("${seen.id} popup appeared instead of $what: closing it first")
        return true
    }

    /** forge settle: the screen stays [state] and [region] stays still for PANEL_HOLD; null once it left [state].
     *  With [key], its value must stay the same too (e.g. the dot positions: a small thing that moves does not change
     *  the mean of the small grey picture enough). */
    private fun settle(state: ForgeScreen, region: Rect, timeout: Long = PANEL_MAX_WAIT, key: ((Img) -> Any?)? = null): Img? {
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
            } else if (now() - since >= PANEL_HOLD) {
                return img
            }
            if (now() > deadline + (stats.waitedMs - waited0)) return img
            nap(POLL_MS)
        }
    }

    private fun cooling(job: String): Boolean = now() < (cool[job] ?: Long.MIN_VALUE)

    /** forge idle: nothing to do; a Stop ends it at once. */
    private fun idle(ms: Long) {
        val deadline = now() + ms
        while (now() < deadline && !gracefulFlag) {
            checkStop()
            io.sleeper.sleep(min(IDLE_SLICE, max(1L, deadline - now())))
        }
    }

    // ------------------------------------------------------------------ popups
    /** forge close_popup: tap "Tap to close." once, then check the popup closed (never tapped again). A point that
     *  fails [guard] is not tapped (the popup stays, nothing is counted). */
    private fun closePopup(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null) {
        pauseBefore(POPUP_SETTLE)
        val img = grab()
        val point = if (vision.popup(img) == kind) vision.tapClosePoint(img) else null
        if (point == null || (guard != null && !guard(point))) return
        click(point, { vision.popup(it) == kind }, "Tap to close", kind, ForgeLayout.SPREAD.getValue("tap_close"))
        waitFor(ACTION_TIMEOUT) { vision.popup(it) != kind }
            ?: throw fail(StopReason.FORGE_POPUP_STUCK, "popup_stuck", null, listOf("@" + kind.key))
        stats.popupsClosed++
        log("log_forge_popup_closed", listOf("@" + kind.key))
        emit()
    }

    // ------------------------------------------------------------------ jobs
    /** Selling is due on [img]: true ("Full" shows, or the storage line reads at least [ForgeSettings.sellAt] items),
     *  false, or null when only the line could tell and it cannot be read (flying numbers cover it). */
    private fun sellDue(img: Img): Boolean? {
        if (vision.storageFull(img)) return true
        if (settings.sellAt <= 0) return false
        val n = vision.storageCount(img) ?: return null
        return n.first >= settings.sellAt
    }

    /** forge next_job: the job to do on the forge main screen, or null. */
    internal fun nextJob(img: Img): Job? {
        val v = vision
        val c = settings
        if (c.sell && sellDue(img) == true) return Job.SELL
        var restedWait = false
        if (v.feverActive(img)) feverTiredMisses = 0      // FEVER is on (the 100% ring is used up): a new count
        if (c.fever && v.feverReady(img)) {
            if (!v.artenaTired(img)) return Job.FEVER
            restedWait = true
        }
        if (c.missions && v.missionClaimable(img)) return Job.MISSION
        val upgradesLeft = c.upgrade && v.upgradeBadge(img) && !cooling("upgrade")
        if (c.challenge && !cooling("challenge") && v.challengeDots(img) == layout.CHALLENGE_DOTS.size &&
            !(lostChallenge && upgradesLeft)) return Job.CHALLENGE
        if (c.upgrade && !cooling("upgrade") && v.upgradeBadge(img)) return Job.UPGRADE
        // lowest priority; the Request button is a left-column point, known only once the layout is locked
        if (c.requests && !cooling("request") && !requestsDoneToday() && !layout.provisional && v.requestDot(img)) {
            return Job.REQUEST
        }
        return if (restedWait) Job.WAIT_RESTED else null
    }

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

    /**
     * forge sell: open the storage, press Sell All exactly once, check "Full" is gone. Selling at [ForgeSettings.sellAt]
     * items ([trigger] has no "Full"): the storage is tapped only on a frame that still reads at least that many; a
     * main frame that cannot tell (line covered) or now reads fewer is looked at again for [SELL_RECHECK], then the job
     * is dropped without a tap (forge.py skips it too). Afterwards the line must read fewer items than on the tapped
     * frame (or be unreadable).
     */
    private fun sell(trigger: Img) {
        val v = vision
        val l = layout
        val atLimit = !v.storageFull(trigger)
        pauseBefore(SETTLE_DEFAULT)
        val before = try {
            click(l.STORAGE_TAP, { v.screen(it) == ForgeScreen.MAIN && sellDue(it) == true }, W_STORAGE, ForgeScreen.MAIN,
                ForgeLayout.SPREAD.getValue("storage"),
                // a "Full" sale keeps the old rule ("Full" gone and not due -> screen changed, even with the line covered)
                lookAgain = if (atLimit) { { v.screen(it) == ForgeScreen.MAIN && sellDue(it) != true } } else null,
                lookAgainMs = if (atLimit) SELL_RECHECK else 0)
        } catch (e: NotDue) {
            trace("storage line unreadable or below the limit for ${SELL_RECHECK}ms: not selling now")
            return
        }
        val full = v.storageFull(before)
        val count = if (full) null else v.storageCount(before)
        if (count == null) log("log_forge_storage_full")
        else log("log_forge_storage_at", listOf(count.first.toString(), settings.sellAt.toString()))
        val opened = waitState(setOf(ForgeScreen.STORAGE), ACTION_TIMEOUT)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.STORAGE, "the storage")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "storage_not_open", null, listOf(W_STORAGE, scr(opened.screen)))
        }
        val img = settle(ForgeScreen.STORAGE, l.STORAGE_SETTLE)
        // the storage left before Sell All (nothing sold yet): a known popup now covering it is closed by the main loop
        if (img == null && popupInstead(v.screen(grab()), ForgeScreen.STORAGE, "the storage")) return
        if (img == null || !v.sellAllReady(img)) {
            throw fail(StopReason.FORGE_UNEXPECTED, "storage_changed", img,
                listOf(W_STORAGE, scr(img?.let { v.screen(it) })))
        }
        click(l.SELL_ALL, v::sellAllReady, "Sell All", ForgeScreen.STORAGE, ForgeLayout.SPREAD.getValue("sell_all"))
        // never Sell All again: wait for the forge; still open (sold) -> close it with Tap to close
        var back = waitState(setOf(ForgeScreen.MAIN), SELL_TIMEOUT)
        if (back.img == null && back.screen == ForgeScreen.STORAGE) {
            closePopup(ForgeScreen.STORAGE)
            back = waitState(setOf(ForgeScreen.MAIN), ACTION_TIMEOUT)
        }
        // a known popup instead of the forge: the main loop closes it (Sell All is never pressed again). The "Full" /
        // item count check of this sale is skipped and the sale is not counted; the next look sells again if needed.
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

    /**
     * forge fever: tap FEVER once; if the fire does not show and 100% still does, tap exactly once more. A tap ignored
     * while Artena is tired (her ring drained right as it landed, real run 12/12) is not an error: the main loop waits
     * until she has rested and presses FEVER again; [FEVER_TIRED_MISSES] such misses in a row stop the run.
     */
    private fun fever() {
        val v = vision
        val l = layout
        pauseBefore(SETTLE_DEFAULT)
        var img: Img? = null
        for (attempt in 0..1) {
            val pre = grab()
            trace("FEVER check: stamina ${v.stamina(pre)}")    // live runs: what the tired check read
            if (v.artenaTired(pre)) {                    // tired: the main loop waits for Artena (not an error)
                if (attempt == 1) feverTiredMiss()       // the first tap was ignored and she is tired now
                return
            }
            click(l.FEVER_TAP, { v.screen(it) == ForgeScreen.MAIN && !v.feverActive(it) }, "FEVER", ForgeScreen.MAIN,
                ForgeLayout.SPREAD.getValue("fever"))
            var tiredSeen = false
            img = waitFor(FEVER_CONFIRM) {
                val main = v.screen(it) == ForgeScreen.MAIN
                if (main && v.artenaTired(it)) tiredSeen = true
                !main || v.feverActive(it)
            }
            if (img != null) break
            val again = grab()
            val againMain = v.screen(again) == ForgeScreen.MAIN
            trace("FEVER not on after the tap: stamina ${v.stamina(again)}, tired seen $tiredSeen")
            if (tiredSeen || (againMain && v.artenaTired(again))) {
                feverTiredMiss()
                return
            }
            if (attempt == 1 || !(againMain && v.feverReady(again))) break
            trace("FEVER tap ignored, tapping once more")
        }
        if (img == null) throw fail(StopReason.FORGE_FEVER_NO_EFFECT, "fever", null)
        feverTiredMisses = 0
        if (v.screen(img) == ForgeScreen.MAIN) {
            stats.fevers++
            log("log_forge_fever", listOf(stats.fevers.toString()), Level.BUY)
            emit()
        }
        pauseBefore(FEVER_SETTLE)
    }

    /** A FEVER tap the game ignored while Artena was tired: not an error, [FEVER_TIRED_MISSES] in a row stop the run. */
    private fun feverTiredMiss() {
        feverTiredMisses++
        if (feverTiredMisses >= FEVER_TIRED_MISSES) {
            throw fail(StopReason.FORGE_FEVER_IGNORED_TIRED, "fever", null, listOf(FEVER_TIRED_MISSES.toString()))
        }
        trace("FEVER tap ignored: Artena is tired, trying again when she has rested")
    }

    /** forge challenge: 4/4 -> open Promotion Rewards, press Challenge only when the button is surely lit. */
    private fun challenge() {
        val v = vision
        val l = layout
        pauseBefore(SETTLE_DEFAULT)
        val full = l.CHALLENGE_DOTS.size
        click(l.CHALLENGE_LABEL, { v.screen(it) == ForgeScreen.MAIN && v.challengeDots(it) == full }, W_CHALLENGE_POPUP,
            ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("challenge_label"))
        val opened = waitState(setOf(ForgeScreen.CHALLENGE), ACTION_TIMEOUT)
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
        click(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, ForgeLayout.SPREAD.getValue("challenge_btn"))
        // never pressed again: the button must go away (popup closes / countdown)
        waitFor(ACTION_TIMEOUT) { !lit(it) } ?: throw fail(StopReason.FORGE_NO_EFFECT, "challenge", null, listOf("Challenge"))
        graceUntil = now() + CHALLENGE_WAIT
        log("log_forge_challenge_started")
    }

    /** forge challenge_result: won -> Confirm once; lost -> Back once (never Retry), retry after CHALLENGE_RETRY.
     *  A point that fails [guard] is not tapped (false, nothing done); true once the popup was answered. */
    private fun challengeResult(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        val v = vision
        val l = layout
        val won = kind == ForgeScreen.CHALLENGE_SUCCESS
        val point = if (won) l.CONFIRM_BTN else l.BACK_BTN
        if (guard != null && !guard(point)) return false
        pauseBefore(POPUP_SETTLE)
        val what = if (won) "Confirm" else "Back"
        // Back / Confirm are fixed points: tap them only when the popup sits where they belong (a shifted lost popup
        // could put Retry under the Back point, and the no-tap areas move with the assumed place, not the real one)
        // (a popup still sliding in gets a short look first)
        if (waitFor(POPUP_PLACE_WAIT) { v.popup(it) != kind || v.resultPopupAligned(it, kind) } == null) {
            trace("result popup ${kind.id} is not at its expected place")
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", null)
        }
        click(point, { v.popup(it) == kind && v.resultPopupAligned(it, kind) }, what, kind,
            ForgeLayout.SPREAD.getValue(if (won) "confirm_btn" else "back_btn"))
        waitFor(ACTION_TIMEOUT) { v.popup(it) != kind }
            ?: throw fail(StopReason.FORGE_NO_EFFECT, "challenge_result", null, listOf(what))
        graceUntil = now() + CHALLENGE_WAIT                   // animation back to the forge
        if (won) {
            stats.challenges++
            lostChallenge = false
            log("log_forge_challenge_won", listOf(stats.challenges.toString()), Level.BUY)
        } else {
            stats.challengeFails++
            lostChallenge = true
            cool["challenge"] = now() + CHALLENGE_RETRY
            log("log_forge_challenge_lost", listOf(stats.challengeFails.toString(), g(CHALLENGE_RETRY / 1000.0)), Level.WARN)
        }
        emit()
        return true
    }

    /** forge claim_mission: look again, tap the glowing card once, check it changed, wait for the animation. */
    private fun claimMission() {
        val v = vision
        val ok = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.missionClaimable(im) }
        pauseBefore(MISSION_LOOK)
        if (!ok(grab())) return                             // the glow only flashed: no tap
        val before = click(layout.MISSION_TAP, ok, W_MISSION, ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("mission"),
            allow = setOf("mission"))
        val img = waitFor(ACTION_TIMEOUT) { v.screen(it) != ForgeScreen.MAIN || v.missionChanged(before, it) }
            ?: throw fail(StopReason.FORGE_NO_EFFECT, "mission", null, listOf(W_MISSION))
        if (v.screen(img) != ForgeScreen.MAIN) return       // a popup / other screen: the main loop handles it
        stats.missions++
        log("log_forge_mission", listOf(stats.missions.toString()), Level.BUY)
        emit()
        nap(MISSION_SETTLE)
    }

    /**
     * The Request button shows its orange dot -> open the Request popup (Daily Delivery), wait for the card list to
     * stand still (band and dot positions the same for PANEL_HOLD), tap the
     * card of the leftmost finished one (orange dot on its reward) exactly once: that claims every finished card at once.
     * Counted when the popup is still open and no dot is left within [REQUEST_TIMEOUT]; the in-game day is then stored
     * in [dayStore] and the job does not run again before the server's next reset. Dots left -> never tapped again,
     * `log_forge_request_unchanged`. No dot in the popup -> `log_forge_request_none`. Both look again after
     * [REQUEST_COOLDOWN]. The popup is closed with "Tap to close.". A known popup over it goes back to the main loop
     * (after the claim tap with the cooldown set, so the card is never tapped twice); any other screen stops.
     */
    private fun claimRequests() {
        val v = vision
        val l = layout
        pauseBefore(SETTLE_DEFAULT)
        try {
            click(l.REQUEST_BTN, { v.screen(it) == ForgeScreen.MAIN && v.requestDot(it) }, W_REQUEST_BTN, ForgeScreen.MAIN,
                ForgeLayout.SPREAD.getValue("request_btn"), allow = setOf("request"),
                skip = { v.screen(it) == ForgeScreen.MAIN })                 // the dot went away: nothing to open
        } catch (e: Skipped) {
            return
        }
        val opened = waitState(setOf(ForgeScreen.REQUEST), ACTION_TIMEOUT)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.REQUEST, "the Request popup")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "request_not_open", null, listOf(W_REQUEST_BTN, scr(opened.screen)))
        }
        // wait for the card list to stand still (the opening / sliding animation) before reading the dots
        val img = settle(ForgeScreen.REQUEST, l.REQUEST_DOT_BAND, key = v::requestCardDots)
        if (img == null) {
            val gone = grab()
            val s = v.screen(gone)
            if (popupInstead(s, ForgeScreen.REQUEST, "the Request popup")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "request_changed", gone, listOf(W_REQUEST_BTN, scr(s)))
        }
        val dots = v.requestCardDots(img)
        if (dots.isEmpty()) {
            requestCooldown("log_forge_request_none")
            closePopup(ForgeScreen.REQUEST)
            return
        }
        val dx = dots[0]
        try {
            // just before the tap: still the popup, and the leftmost dot still where it was seen
            click(l.requestCardTap(dx), { im ->
                v.popup(im) == ForgeScreen.REQUEST &&
                    v.requestCardDots(im).firstOrNull()?.let { abs(it - dx) <= 6 } == true
            }, W_REQUEST_CARD, ForgeScreen.REQUEST, ForgeLayout.SPREAD.getValue("request_card"),
                skip = { v.popup(it) == ForgeScreen.REQUEST })
        } catch (e: Skipped) {
            trace("request dots moved before the tap: not claiming now")
            cool["request"] = now() + REQUEST_COOLDOWN
            closePopup(ForgeScreen.REQUEST)
            return
        }
        val done = waitRequestClaimed()
        if (done != null) {
            dayStore.setRequestDay(requestDayNow().first)     // once a day: not opened again until the next reset
            stats.requests++
            log("log_forge_request", listOf(stats.requests.toString()), Level.BUY)
            emit()
            closePopup(ForgeScreen.REQUEST)
            return
        }
        if (v.popup(grab()) != ForgeScreen.REQUEST) {       // another screen: not counted, the main loop handles it
            trace("request popup left after the claim tap")
            cool["request"] = now() + REQUEST_COOLDOWN      // the card is never tapped a second time
            return
        }
        requestCooldown("log_forge_request_unchanged", Level.WARN)
        closePopup(ForgeScreen.REQUEST)
    }

    /**
     * forge wait_request_claimed: the frame once the Request popup has shown no card dot for [REQUEST_CONFIRM] in a row
     * (a dot coming back starts the count again: one frame without the dot is not a claim); null when the popup is gone
     * or the dots are still there after [REQUEST_TIMEOUT].
     */
    private fun waitRequestClaimed(): Img? {
        val v = vision
        val waited0 = stats.waitedMs
        val deadline = now() + REQUEST_TIMEOUT
        var since: Long? = null
        while (true) {
            val img = grab()
            if (v.popup(img) != ForgeScreen.REQUEST) return null
            if (v.requestCardDots(img).isNotEmpty()) since = null
            else if (since == null) since = now()
            else if (now() - since >= REQUEST_CONFIRM) return img
            if (since == null && now() > deadline + (stats.waitedMs - waited0)) return null
            nap(POLL_MS)
        }
    }

    /** "<server>|<in-game date>" of the server's daily period now (checklist.py period(server, 'daily', now)). */
    private fun requestDayNow(): Pair<String, Long> {
        val (date, reset) = ForgeServers.period(server, io.clock.wallMs())
        return Pair("$server|$date", reset)
    }

    /** The Requests were claimed in this in-game day of this server (Requests can be done once a day): the job does not
     *  run until the next reset (or a server change). Logged once per run and day. */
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

    private fun requestCooldown(key: String, level: Level = Level.INFO) {
        cool["request"] = now() + REQUEST_COOLDOWN
        log(key, level = level)
    }

    /** forge open_upgrade: the Upgrade button only opens the panel, so it may be tapped once more if ignored. */
    private fun openUpgrade() {
        val v = vision
        pauseBefore(SETTLE_DEFAULT)
        val ready = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.upgradeBadge(im) }
        var seen = Seen(null, null)
        for (attempt in 0..1) {
            click(layout.UPGRADE_BTN, ready, "Upgrade", ForgeScreen.MAIN, ForgeLayout.SPREAD.getValue("upgrade_btn"))
            seen = waitState(setOf(ForgeScreen.UPGRADE), if (attempt == 1) ACTION_TIMEOUT else UPGRADE_OPEN_WAIT)
            if (seen.img != null || seen.screen != ForgeScreen.MAIN) break
            trace("upgrade panel did not open, tapping Upgrade once more")
        }
        if (seen.img == null) {
            if (popupInstead(seen.screen, null, "the Upgrade panel")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "upgrade_not_open", null, listOf("Upgrade", scr(seen.screen)))
        }
        upgradePass()
    }

    /** forge upgrade_pass: buy the leftmost card with an orange arrow until none is left, scroll once, close. */
    private fun upgradePass() {
        val v = vision
        var bought = 0
        var scrolled = false
        var interrupted = false
        var moved = 0                                       // cards re-sorted just before the tap in a row (nothing bought)
        var ready: Img? = null                              // settled frame right after the last purchase
        var exhausted = true
        for (i in 0 until MAX_UPGRADE_TAPS) {
            var img: Img? = ready ?: settle(ForgeScreen.UPGRADE, layout.PANEL_REGION)
            ready = null
            if (img == null) return                         // panel closed / popup: the main loop looks again
            if (gracefulFlag) {                             // Stop: close the panel, not "nothing to buy"
                interrupted = true
                exhausted = false
                break
            }
            var arrows = v.priceArrows(img)
            if (arrows.isEmpty()) {
                // the arrows blink: look a little longer before concluding nothing can be bought
                val look = waitFor(ARROW_LOOK) { v.screen(it) != ForgeScreen.UPGRADE || v.priceArrows(it).isNotEmpty() }
                if (look != null && v.screen(look) != ForgeScreen.UPGRADE) return
                if (look != null) {
                    img = look
                    arrows = v.priceArrows(look)
                }
            }
            // a card cut by the edge of the panel / frame, or an orange shape beside the panel of a wide frame: only
            // arrows whose whole price tap box is inside the panel count; cut cards come in after the scroll
            arrows = arrows.filter { layout.priceTapInPanel(it.first) }
            if (arrows.isEmpty()) {
                if (scrolled) {
                    exhausted = false
                    break
                }
                scrollCards()
                scrolled = true
                continue
            }
            val ax = arrows[0].first
            val before: Img = img!!
            // just before the tap: still the Upgrade panel, and the card still shows an arrow or has not changed since
            // the arrow was seen. Still the panel but the card changed (the list re-sorted after the last purchase):
            // no tap, no stop; wait for the panel to be still again and look again (UPGRADE_MOVED_RETRIES in a row)
            try {
                click(Pair(ax + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y), { im ->
                    v.screen(im) == ForgeScreen.UPGRADE &&
                        (v.priceArrows(im).any { abs(it.first - ax) <= 6 } || !v.cardChanged(before, im, ax))
                }, W_UPGRADE_CARD, ForgeScreen.UPGRADE, ForgeLayout.SPREAD.getValue("price"),
                    skip = { im -> moved < UPGRADE_MOVED_RETRIES && v.screen(im) == ForgeScreen.UPGRADE })
            } catch (e: Skipped) {
                moved++
                trace("upgrade cards moved before the tap: looking again")
                continue                                    // ready is null: the next round settles the panel again
            }
            moved = 0
            val changed = { im: Img -> v.screen(im) != ForgeScreen.UPGRADE || v.cardChanged(before, im, ax) }
            var after: Img? = waitFor(UPGRADE_TIMEOUT, cond = changed)
                ?: throw fail(StopReason.FORGE_UPGRADE_NO_CHANGE, "upgrade_no_change", null)
            if (v.screen(after!!) == ForgeScreen.UPGRADE) {
                // the button may only have sunk for a moment: wait until the panel is still, check again (no re-tap)
                after = settle(ForgeScreen.UPGRADE, layout.PANEL_REGION)
                if (after != null && !changed(after)) throw fail(StopReason.FORGE_UPGRADE_NO_CHANGE, "upgrade_no_change", after)
                ready = after
            }
            bought++
            stats.upgrades++
            log("log_forge_upgraded", listOf(stats.upgrades.toString()))
            emit()
            if (after == null || v.screen(after) != ForgeScreen.UPGRADE) return     // popup after buying (level up)
        }
        if (exhausted) log("log_forge_upgrade_cap", listOf(MAX_UPGRADE_TAPS.toString()), Level.WARN)
        if (bought == 0 && !interrupted) {
            cool["upgrade"] = now() + UPGRADE_COOLDOWN
            log("log_forge_upgrade_none", listOf(g(UPGRADE_COOLDOWN / 60_000.0)))
        }
        closeUpgrade()
    }

    /** forge close_upgrade: tap the empty space above the panel once, check the forge is back. A point that fails
     *  [guard] is not tapped (false, the panel stays); true once the panel was closed. */
    private fun closeUpgrade(guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        if (guard != null && !guard(layout.UPGRADE_CLOSE)) return false
        pauseBefore(SETTLE_DEFAULT)
        click(layout.UPGRADE_CLOSE, { vision.screen(it) == ForgeScreen.UPGRADE }, W_CLOSE_UPGRADE, ForgeScreen.UPGRADE,
            ForgeLayout.SPREAD.getValue("close_upgrade"))
        val r = waitState(setOf(ForgeScreen.MAIN) + ForgeScreen.POPUPS, ACTION_TIMEOUT)
        if (r.img == null) {
            throw fail(StopReason.FORGE_UNEXPECTED, "upgrade_not_closed", null, listOf(W_CLOSE_UPGRADE, scr(r.screen)))
        }
        return true
    }

    // ------------------------------------------------------------------ main loop
    /**
     * Lock the layout offsets: a wide frame needs the forge main screen within LOCK_WAIT. Before the lock the frame is
     * read on the provisional layout (only c is known) and the other event screens are handled like in the run:
     *  - a known "Tap to close." popup is closed, the Upgrade panel is closed (UPGRADE_CLOSE, nothing bought before
     *    the lock) and a Challenge result popup gets Back / Confirm ([challengeResult], with its place check). Each tap
     *    is a centre-group point, the same as after the lock, and is sent only when its box with the full random
     *    offset is proven outside every no-tap area whatever the lock turns out to be ([ForgeLayout.tapBoxSafe]);
     *    the wait then starts again (at most LOCK_CLOSES times; after Back / Confirm it lasts at least until the
     *    animation back to the forge may end, like the run's unknown-screen grace);
     *  - a Challenge in progress gets no tap: the wait goes on until its result popup (CHALLENGE_RUN_MAX, then
     *    err_forge_challenge_stuck); a connection error stops at once;
     *  - anything else (main screen that does not lock, covered or unknown screen, a tap not proven safe) logs
     *    wait_forge_main once and keeps the 10 s wait, then err_forge_not_forge.
     * A first Stop ends the wait at once (the bot opened nothing yet), except during a step it already began.
     */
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
                    if (gracefulFlag) throw StopRequested()  // nothing was opened yet: a first Stop ends the wait
                    if (!traced) {
                        traced = true
                        trace("lock: ${r.detail}")
                    }
                    val s = vision.screen(img)
                    if (s == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
                    if (s == ForgeScreen.CHALLENGE_RUN) {
                        // a Challenge runs: no tap at all; wait for its result popup (time away from the game not counted)
                        val t = now()
                        val since = runSince ?: t.also {
                            runSince = it
                            runWaited0 = stats.waitedMs
                            trace("lock: a Challenge is running, waiting for its result")
                        }
                        if (t - since > CHALLENGE_RUN_MAX + (stats.waitedMs - runWaited0)) {
                            throw fail(StopReason.FORGE_CHALLENGE_STUCK, "challenge_stuck", img, listOf(g(CHALLENGE_RUN_MAX / 1000.0)))
                        }
                        waited0 = stats.waitedMs                  // the 10 s wait counts from the end of the Challenge
                        deadline = max(t + LOCK_WAIT, graceUntil) // (or the animation after Back / Confirm)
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

    /**
     * Before the lock: close the screen [s] like the run does, with the tap proven safe on the provisional layout for
     * every plausible lock. True when something was closed / answered; false (nothing tapped) for any other screen or
     * when the tap is not proven safe ([refused]: kinds already traced).
     */
    private fun closeBeforeLock(s: ForgeScreen?, refused: MutableSet<ForgeScreen>): Boolean {
        val l = layout
        if (s == null || !l.provisional) return false
        val safe = { p: Pair<Int, Int>, spread: String ->
            l.tapBoxSafe(p, ForgeLayout.SPREAD.getValue(spread), s).also {
                if (!it && refused.add(s)) trace("lock: ${s.id} not closed, tap $p not proven safe on $l")
            }
        }
        return when (s) {
            in ForgeScreen.POPUPS -> {
                val closed = stats.popupsClosed
                closePopup(s) { safe(it, "tap_close") }
                stats.popupsClosed > closed
            }
            in ForgeScreen.RESULTS ->
                challengeResult(s) { safe(it, if (s == ForgeScreen.CHALLENGE_SUCCESS) "confirm_btn" else "back_btn") }.also {
                    // graceUntil was just set: game-away time from before it must not push it back in the main loop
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
            val img = grab()                            // stopNow: grab() ends the run at once
            val shift = shiftMs
            shiftMs = 0
            if (shift > 0) {
                unknownSince = unknownSince?.plus(shift)
                runSince = runSince?.plus(shift)
                if (graceUntil != 0L) graceUntil += shift
            }
            val s = v.screen(img)
            stats.screen = s?.id ?: "unknown"
            if (s != last) {
                trace("screen ${s?.id}")
                last = s
            }
            if (s == ForgeScreen.CONNECTION) throw fail(StopReason.FORGE_CONNECTION, "connection", img)
            if (gracefulFlag && s !in ForgeScreen.POPUPS && s !in ForgeScreen.RESULTS && s != ForgeScreen.UPGRADE) {
                throw StopRequested()                   // first Stop: an open popup / panel is closed first
            }
            if (s != null && s != ForgeScreen.COVERED) unknownSince = null
            if (s != ForgeScreen.CHALLENGE_RUN) runSince = null
            when {
                s in ForgeScreen.RESULTS -> {
                    idleLogged = false
                    challengeResult(s!!)
                }
                s == ForgeScreen.CHALLENGE_RUN -> {
                    // a Challenge runs: no tap at all (not even FEVER); wait for the result popup
                    idleLogged = false
                    val t = now()
                    if (runSince == null) runSince = t
                    if (t - runSince!! > CHALLENGE_RUN_MAX) {
                        throw fail(StopReason.FORGE_CHALLENGE_STUCK, "challenge_stuck", img, listOf(g(CHALLENGE_RUN_MAX / 1000.0)))
                    }
                    nap(LOOP_SLEEP)
                }
                s in ForgeScreen.POPUPS -> {
                    idleLogged = false
                    closePopup(s!!)
                }
                s == ForgeScreen.UPGRADE -> {
                    idleLogged = false
                    if (settings.upgrade) upgradePass() else closeUpgrade()
                }
                s == ForgeScreen.MAIN -> {
                    if (timeUp()) throw Finished()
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
                    if (!io.gate.gameOnTop()) continue      // another app: grab() waits, nothing is concluded
                    if (s == ForgeScreen.COVERED && t - unknownSince!! > UNKNOWN_POPUP_WAIT) {
                        throw fail(StopReason.FORGE_UNKNOWN_POPUP, "unknown_popup", img)
                    } else if (s == null && t - unknownSince!! > UNKNOWN_WAIT && t >= graceUntil) {
                        // after Challenge: a full unknown screen (animation) is waited for until graceUntil
                        throw fail(StopReason.FORGE_UNKNOWN_SCREEN, "unknown_screen", img, listOf(g(UNKNOWN_WAIT / 1000.0)))
                    }
                    nap(LOOP_SLEEP)
                }
            }
        }
    }

    /** Blocking; :app runs it on one dedicated thread. */
    fun run(): StopReason {
        stats.startMs = now()
        var reason = StopReason.USER
        var args: List<String> = emptyList()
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
        }
        if (failed) io.diag.dumpRecent("error")
        stats.endMs = now()
        stopArgs = args
        log(reason.key, args, if (failed) Level.ERROR else Level.DONE)
        emit()
        return reason
    }

    private fun scr(s: ForgeScreen?): String = "@" + ForgeScreen.keyOf(s)

    companion object {
        // forge.py timings (seconds there, ms here)
        const val SETTLE_DEFAULT = 150L
        const val TIRED_RECHECK = 500L
        const val FEVER_CONFIRM = 2_000L
        const val FEVER_TIRED_MISSES = 3
        const val FEVER_SETTLE = 1_000L
        const val POPUP_SETTLE = 500L
        const val ACTION_TIMEOUT = 6_000L
        const val UPGRADE_OPEN_WAIT = 1_500L
        const val SELL_TIMEOUT = 8_000L
        const val UPGRADE_TIMEOUT = 5_000L
        const val PANEL_HOLD = 600L
        const val PANEL_MAX_WAIT = 5_000L
        const val MAX_UPGRADE_TAPS = 100
        /** forge UPGRADE_MOVED_RETRIES: cards re-sorted before the tap this many times in a row are looked at again;
         *  the next time is err_forge_screen_changed. */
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
        /** Request: nothing to claim, or the dots stayed after the tap -> look again after this long. */
        const val REQUEST_COOLDOWN = 300_000L
        /** Request: how long the card dots may take to go away after the claim tap. */
        const val REQUEST_TIMEOUT = 5_000L
        /** Request: the card dots must stay gone this long before the claim counts (forge.py REQUEST_CONFIRM). */
        const val REQUEST_CONFIRM = 500L
        const val LOOP_SLEEP = 300L
        /** Android: how long a Challenge result popup may take to sit at its place before Back / Confirm. */
        const val POPUP_PLACE_WAIT = 1_000L
        /** forge wait_for / settle interval. */
        const val POLL_MS = 100L
        /** forge wait_restored: pause after the game is back in front. */
        const val GAME_BACK_SETTLE = 1_000L
        const val GATE_POLL = 200L
        /** Reopening a gate shut by a late window event (waitForGame): frames in a row, and the time between them. */
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L
        const val IDLE_SLICE = 200L
        const val WAIT_SLICE = 100L
        // Android
        /** Wide frames: wait this long for the forge main screen to lock the layout. */
        const val LOCK_WAIT = 10_000L
        const val LOCK_RETRY = 300L
        /** Popups, Upgrade panels and Challenge result popups closed at most while waiting for the lock (each one
         *  starts the LOCK_WAIT again). */
        const val LOCK_CLOSES = 5
        /** Selling at N items: how long the storage line is looked at again before the storage tap when a frame
         *  cannot tell (forge.py drops the job at the first such frame). */
        const val SELL_RECHECK = 2_000L
        /** Sideways card drag: forge drag_h moves for 0.4 s then holds 0.15 s before release. */
        const val SWIPE_MS = 550L
        const val POINTER_STILL = 1_000L
        const val POINTER_TIMEOUT = 10_000L
        const val POINTER_POLL = 50L
        const val GRAB_TIMEOUT = 15_000L
        const val GRAB_RETRY = 300L

        /** Screens the run may start on (forge _loop). */
        val START_SCREENS: Set<ForgeScreen> = setOf(ForgeScreen.MAIN, ForgeScreen.UPGRADE, ForgeScreen.CHALLENGE_RUN) +
            ForgeScreen.POPUPS + ForgeScreen.RESULTS

        const val W_STORAGE = "@log_forge_what_storage"
        const val W_CHALLENGE_POPUP = "@log_forge_what_challenge_popup"
        const val W_UPGRADE_CARD = "@log_forge_what_upgrade_card"
        const val W_CLOSE_UPGRADE = "@log_forge_what_close_upgrade"
        const val W_SCROLL = "@log_forge_what_scroll"
        const val W_MISSION = "@log_forge_what_mission"
        const val W_REQUEST_BTN = "@log_forge_zone_request"
        const val W_REQUEST_CARD = "@log_forge_what_request_card"

        /** Python f'{x:g}' for the values used in texts (5.0 -> "5", 0.01 -> "0.01", 1.5 -> "1.5"). */
        fun g(v: Double): String {
            if (v == Math.floor(v) && abs(v) < 1e15) return v.toLong().toString()
            return BigDecimal(v).round(java.math.MathContext(6)).stripTrailingZeros().toPlainString()
        }

        internal fun f1(v: Double): String = String.format(Locale.ROOT, "%.1f", v)
        internal fun f0(v: Double): String = String.format(Locale.ROOT, "%.0f", v)
    }
}
