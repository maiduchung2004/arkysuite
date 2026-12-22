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
 * Port of forge.py ForgeBot (idle-forge/forge.py class ForgeBot): same jobs, job order (sell, FEVER, Mission, Request,
 * Upgrade, Challenge: Challenge only once no upgrade is left to buy), thresholds, timings and safety rules,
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
 * After a Challenge loss (forge.py _after_loss, not saved between runs) the Upgrade panel is opened even without an
 * arrow on the button and [ForgeVision.upgradesLeft] tells whether a card still has a price ([UpgradeVerdict]); the
 * Challenge is fought again only once every card is bought (or after [UNSURE_FIGHT_AFTER] looks that could not tell).
 * A loss with every card bought presses Retry (and Confirm on the "Promotion Challenge again?" dialog); any other
 * loss presses Back; [LOSS_STREAK_MAX] losses in a row stop the run.
 *
 * [run] returns the [StopReason]; [stopArgs] are its message arguments, [stopDiagPath] the diagnostic frame.
 * Arguments that start with '@' are string resource names :app resolves (Strings.byKey), alone or as a ", " list:
 *  - stop_forge_time_up [minutes]; err_forge_not_forge []; err_forge_screen_changed [@what];
 *  - err_forge_forbidden_tap [@what, @zone]; err_forge_unexpected [@what, @screen]; err_forge_no_effect [@what, taps];
 *  - err_forge_fever_no_effect [taps]; err_forge_fever_ignored_tired [misses in a row];
 *  - err_forge_popup_stuck [@screen]; err_forge_sell_failed [];
 *  - err_forge_sell_not_less [items still in the storage];
 *  - err_forge_upgrade_no_change [taps]; err_forge_connection []; err_forge_unknown_popup [];
 *  - err_forge_unknown_screen [secs]; err_forge_challenge_stuck [secs]; err_forge_challenge_lost_streak [losses];
 *  - shared: stop_user [], err_touch [secs], err_tap_failed [], err_no_capture [], err_unsupported_screen [],
 *    err_unexpected [exception].
 * "@what" is either a button name kept in English ("Sell All", "FEVER", "Challenge", "Confirm", "Back", "Retry",
 * "Upgrade", "Tap to close") or "@log_forge_what_*"; "@screen" is "@log_forge_scr_*"; "@zone" is "@log_forge_zone_*".
 *
 * Every tap is repeated until it works (user rule 13/12, [tapUntil]): a tap whose effect did not show within the
 * step's wait is sent again only when a fresh frame still passes the same check as the first tap (and nothing the
 * tap changes has changed), at most [MAX_TAP_TRIES] taps per step; then the step's no-effect error with the count.
 * A frame that fails its check right before a first tap is looked at again for [LOOK_AGAIN] ([click]).
 */
class IdleForgeBot(
    val io: BotIO,
    val vision: ForgeVision,
    val settings: ForgeSettings = ForgeSettings(),
    val random: Random = Random.Default,
    val onStats: (ForgeStats) -> Unit = {},
    val randomDelay: Boolean = false,
    val randomOffset: Boolean = false,
    /** Keeps the Request day mark between runs (every daily card was claimed: the leftmost card shows "Complete"). */
    val dayStore: ForgeDayStore = MemoryDayStore(),
    /** Time zone of the reset time in log_forge_request_done_today. */
    val zone: ZoneId = ZoneId.systemDefault(),
    val onActivity: () -> Unit = {},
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
    /** Clock time from which the usage-stats milestone (main screen with a readable storage) is checked again. */
    private var activityAtMs = Long.MIN_VALUE
    private var lastImg: Img? = null
    private var lastGrabMs = 0L
    private var lastTouchSeen: Long? = null
    /** Game-wait time not yet applied to the main loop's timers (forge.py _shift). */
    private var shiftMs = 0L
    /** Job -> clock time it may run again (forge.py _cool). */
    internal val cool = HashMap<String, Long>()
    /** After pressing Challenge / Back / Confirm: an unknown full screen is waited for until then. */
    private var graceUntil = 0L
    /** After pressing Challenge: no job and no tap (a main frame of the transition included) until the Challenge
     *  screen or a result popup shows, or until then ([CHALLENGE_WAIT]); 0 = no Challenge starting. */
    private var challengeStartUntil = 0L
    /** FEVER taps in a row the game ignored while Artena was tired ([fever]); reset once FEVER is on. */
    private var feverTiredMisses = 0
    /** The day mark log_forge_request_done_today was written for in this run (once per run and day). */
    private var doneTodayLogged: String? = null
    /** Request openings in a row with nothing to claim (the button kept its dot): each one doubles the next wait. */
    internal var requestIdle = 0
    /** When the last of those openings was. */
    private var requestIdleAt = 0L
    // after a Challenge loss (not saved: every run starts again)
    /** Challenge losses in a row (only a win resets it). */
    internal var lossStreak = 0
    /** A loss since the last win. */
    internal var afterLoss = false
    /** What the Upgrade panel showed after the loss ([UpgradeVerdict]). */
    internal var verdict = UpgradeVerdict.DUE
    /** Looks in a row that ended [UpgradeVerdict.UNSURE]. */
    internal var unsureChecks = 0
    /** The verdict line logged since the last loss (not logged twice). */
    private var verdictLogged: String? = null
    /** After the Retry tap: the "Promotion Challenge again?" dialog seen before then gets Confirm. */
    internal var retryUntil = 0L
    /** Retry was tapped and no result popup showed since. */
    internal var afterRetry = false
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

    /** [click] did not tap: the frame kept failing its check for [LOOK_AGAIN] but shows a screen the main loop
     *  handles (the forge, a known popup, the Upgrade panel, the Challenge): the step is dropped, redone later. */
    private class Redo : Exception("redo")

    /** [click] did not tap: the Challenge had started already (its intro or battle shows, or a result popup). */
    private class ChallengeStarted : Exception("challenge started")

    /** [tapUntil]: taps sent, and whether the last one took effect (false: a re-tap was not sent, see [tapUntil]). */
    private class Taps(val sent: Int, val took: Boolean)

    internal enum class Job { SELL, FEVER, MISSION, CHALLENGE, UPGRADE, REQUEST, WAIT_RESTED }

    /** forge _verdict, the Upgrade panel after a loss: DUE (look now, the Upgrade cooldown does not apply), PRICED (a
     *  card still has a price), UNSURE (no price seen but not sure every card is bought), BOUGHT (every card is
     *  "Complete" or unlocks at the next level). */
    internal enum class UpgradeVerdict { DUE, PRICED, UNSURE, BOUGHT }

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
            val t0 = now()
            val img = io.frames.grab()
            lastGrabMs = now() - t0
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
        val top = io.gate.requireService()
        val since = now()
        stats.status = "game"
        stats.waitingSinceMs = since
        // The argument is ForegroundGate.NO_SIGNAL ("switch away from the game and open it again") when the
        // service has seen no window yet; the panel shows this line as its message.
        log("wait_forge_game", listOf(top ?: "none"), Level.WARN)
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
                io.gate.requireService()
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
     * A frame that passes [started] (the Challenge steps) is not tapped: [ChallengeStarted].
     * Any other failing frame is looked at again for [LOOK_AGAIN] (time waiting for the game not counted): the check
     * passes again -> tap; still failing on a screen the main loop handles ([REDO_SCREENS]) -> [Redo], no error;
     * an unknown or covered screen -> err_forge_screen_changed.
     */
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
            // not delivered: the next round waits for the game if needed and checks the screen again
        }
    }

    /**
     * Every tap is repeated until it works (user rule 13/12). [tap] sends tap number k (1 = the first tap, through
     * [click] with its look-again rule; k > 1 = a re-tap, through [retap]) and returns false when a re-tap was not sent
     * because the fresh frame no longer passed the first tap's check (something else is on screen: the caller goes on
     * with its existing handling). [took] waits for the effect of tap k (the step's wait) and returns true once it
     * showed (or something else happened). After [MAX_TAP_TRIES] taps without effect [noEffect] gets the count.
     */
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

    /** A re-tap of [tapUntil] (forge tap_again): only when a fresh frame still passes [check] (the trace
     *  `<label> tap ignored, tapping again (try k/5)` then), through [click] (the same check on its own frame, the same
     *  no-tap areas and gate rules as the first tap); null (nothing tapped) when it does not, [retapSkipped] holds that
     *  frame. */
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

    /** The frame a [retap] was not sent on. */
    private var retapSkipped: Img? = null
    /** The trace name and the tap number of the next [retap]. */
    private var retapLabel = ""
    private var retapTry = 0

    /** The wait for the effect of tap [k] of [tapUntil]: [short] for the first taps, [ACTION_TIMEOUT] for the last. */
    private fun tapWait(k: Int, short: Long = RETAP_WAIT): Long = if (k < MAX_TAP_TRIES) short else max(short, ACTION_TIMEOUT)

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
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    // ------------------------------------------------------------------ waiting
    /** forge wait_for; time spent waiting for the game does not count against [timeout]. The grab already took part
     *  of [interval] (like ShopBot nap and forge nap on the ADB path). */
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

    /** forge settle: the screen stays [state] and [region] stays still for [hold]; null once it left [state].
     *  With [key], its value must stay the same too (e.g. the dot positions: a small thing that moves does not change
     *  the mean of the small grey picture enough). */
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

    /** forge request_open: the Request popup is open and its "Daily Delivery" tab shows (no reward banner over it):
     *  only then is the popup tapped. */
    private fun requestOpen(img: Img): Boolean = vision.popup(img) == ForgeScreen.REQUEST && vision.requestTab(img)

    /**
     * forge wait_request_tab: the Request popup with the game's reward banner over its tabs (known only by its footer
     * line): wait, tapping nothing, until the tab shows again. Returns the last frame: the tab shows, or it is no longer
     * the Request popup (the caller looks). After [REQUEST_BANNER_WAIT] (game-away time not counted) it stops like an
     * unknown popup.
     */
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

    /** forge settle_request: [settle] of the Request popup whose frame always shows the tab (the reward banner over the
     *  tabs: wait for it to leave, then for the popup to stand still again); [key] must stay the same too. Null once
     *  the popup left; stops like an unknown popup after [REQUEST_BANNER_WAIT]. */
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

    /** forge idle: nothing to do; a Stop ends it at once. */
    private fun idle(ms: Long) {
        val deadline = now() + ms
        while (now() < deadline && !gracefulFlag) {
            checkStop()
            io.sleeper.sleep(min(IDLE_SLICE, max(1L, deadline - now())))
        }
    }

    // ------------------------------------------------------------------ popups
    /** forge close_popup: tap "Tap to close.", then check the popup closed; still open -> tapped again ([tapUntil]),
     *  at most [MAX_TAP_TRIES] times. A point that fails [guard] is not tapped (the popup stays, nothing is counted).
     *  The Request popup with the reward banner over its tabs: wait for the banner to leave ([waitRequestTab]) first;
     *  it is tapped only while its tab shows ([requestOpen]). */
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
        // a re-tap not sent: the popup is no longer there (closed late, or covered): the main loop looks again
        tapUntil("Tap to close", tap = { k ->
            if (k > 1) retap(point, open, "Tap to close", kind, spread) != null
            else { click(point, still, "Tap to close", kind, spread); true }
        }, took = { k -> waitFor(tapWait(k)) { vision.popup(it) != kind } != null },
            noEffect = { throw fail(StopReason.FORGE_POPUP_STUCK, "popup_stuck", null, listOf("@" + kind.key)) })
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
        // Request before Upgrade and Challenge (user choice 17/12); the Request button is a left-column point, known
        // only once the layout is locked
        if (c.requests && requestIdle > 0 && !layout.provisional && !v.requestDot(img) && !v.requestNew(img)) {
            // the button's dot went away after openings with nothing to claim: waits start over (a new dot opens the popup
            // once REQUEST_COOLDOWN has passed since the last opening, not after the whole doubled wait)
            requestIdle = 0
            cool["request"] = minOf(cool["request"] ?: 0L, requestIdleAt + REQUEST_COOLDOWN)
        }
        if (c.requests && !cooling("request") && !requestsDoneToday() && !layout.provisional && (v.requestDot(img) || v.requestNew(img))) {
            return Job.REQUEST
        }
        // Upgrade before Challenge (user rule 13/12): the first Challenge only once the Upgrade button has no arrow (or
        // the last opening bought nothing, or upgrades are off); after a loss the Upgrade panel decides ([checkDue])
        if (c.upgrade && ((!cooling("upgrade") && (v.upgradeBadge(img) || v.upgradeNew(img))) || checkDue())) return Job.UPGRADE
        if (c.challenge && !cooling("challenge") && v.challengeDots(img) == layout.CHALLENGE_DOTS.size &&
                (!afterLossChecks() || challengeAllowedAfterLoss())) return Job.CHALLENGE
        return if (restedWait) Job.WAIT_RESTED else null
    }

    /** forge after_loss_checks: "after a loss" mode, with both Upgrade and Challenge on and a loss since the last win. */
    private fun afterLossChecks(): Boolean = settings.upgrade && settings.challenge && afterLoss

    /** forge check_due: after a loss the Upgrade panel must be opened to see if a card still has a price (even with no
     *  arrow on the Upgrade button): [UpgradeVerdict.DUE] at once, PRICED / UNSURE (fewer than [UNSURE_FIGHT_AFTER]
     *  looks) once [UPGRADE_COOLDOWN] is over. */
    internal fun checkDue(): Boolean {
        if (!afterLossChecks()) return false
        if (verdict == UpgradeVerdict.DUE) return true
        if (verdict == UpgradeVerdict.PRICED || (verdict == UpgradeVerdict.UNSURE && unsureChecks < UNSURE_FIGHT_AFTER)) {
            return !cooling("upgrade")
        }
        return false
    }

    /** forge challenge_allowed_after_loss: after a loss, fight again only once every upgrade is bought, or after
     *  [UNSURE_FIGHT_AFTER] looks in a row that could not tell. */
    private fun challengeAllowedAfterLoss(): Boolean =
        verdict == UpgradeVerdict.BOUGHT || (verdict == UpgradeVerdict.UNSURE && unsureChecks >= UNSURE_FIGHT_AFTER)

    /** forge retry_mode: a loss now presses Retry (a loss since the last win and every upgrade surely bought). Never
     *  before the lock (the Retry point is only proven safe on a locked layout). */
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

    /**
     * forge sell: open the storage, press Sell All, check "Full" is gone. Selling at [ForgeSettings.sellAt]
     * items ([trigger] has no "Full"): the storage is tapped only on a frame that still reads at least that many; a
     * main frame that cannot tell (line covered) or now reads fewer is looked at again for [SELL_RECHECK], then the job
     * is dropped without a tap (forge.py skips it too). Afterwards the line must read fewer items than on the tapped
     * frame (or be unreadable).
     *
     * A tap the game ignored is sent again ([tapUntil]; user report 12/12, Xiaomi: the storage tap landed, the forge
     * stayed), at most [MAX_TAP_TRIES] taps:
     * - the storage: still the forge main screen after [STORAGE_OPEN_WAIT] -> tapped again on a frame where the sale
     *   is still due (a covered or lower line, "Full" gone or a first Stop ends the job quietly); any other screen is
     *   waited for up to the rest of [ACTION_TIMEOUT];
     * - Sell All: only when it is proven ignored ([sellAllIgnored]: the storage unchanged since the first press). The
     *   forge is then waited for up to [SELL_TIMEOUT] from the last press.
     */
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
                    // first Stop: nothing was opened yet, so nothing is left to finish (a storage opening late is
                    // closed by the main loop like any popup)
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
            // Stop pressed, or still the forge but no longer due (line covered or lower, "Full" gone): not an error,
            // the main loop looks again; any other screen (the storage opening late) is waited for below
            if (gracefulFlag && retapSkipped == null) return
            if (retapSkipped?.let { v.screen(it) } == ForgeScreen.MAIN) {
                trace("storage no longer due after the ignored tap: not selling now")
                return
            }
        }
        if (opened.img == null) opened = waitState(setOf(ForgeScreen.STORAGE), ACTION_TIMEOUT - STORAGE_OPEN_WAIT)
        // the checks after Sell All compare with the frame of the tap that opened the storage
        val count = if (v.storageFull(before)) null else v.storageCount(before)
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
        val sellSpread = ForgeLayout.SPREAD.getValue("sell_all")
        var pressed: Img = img
        var pressedAt = now()
        var waitedAt = stats.waitedMs
        // a re-press not sent: the storage changed right before it (the last press took effect after all)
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
        // wait for the forge, SELL_TIMEOUT from the last press (as forge.py; time waiting for the game not counted);
        // still open (sold) -> close it with Tap to close
        val sinceLast = now() - pressedAt - (stats.waitedMs - waitedAt)
        var back = waitState(setOf(ForgeScreen.MAIN), (SELL_TIMEOUT - sinceLast).coerceAtLeast(0L))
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

    /** [img] is still the storage exactly as on [pressed] (the frame Sell All was pressed on): the storage popup with
     *  Sell All lit, the "N/cap" line at its top unchanged ([ForgeLayout.STRIP_CHANGED]) and the whole popup picture
     *  (that line, the item list and the total) unchanged ([ForgeLayout.PANEL_STILL]); forge.py untouched(). */
    private fun sameStorage(pressed: Img, img: Img): Boolean {
        val v = vision
        val l = layout
        fun diff(region: Rect) = v.meanAbsDiff(v.smallGray(img, region), v.smallGray(pressed, region))
        return v.screen(img) == ForgeScreen.STORAGE && v.sellAllReady(img) &&
            diff(l.STORAGE_COUNT_STRIP) <= ForgeLayout.STRIP_CHANGED && diff(l.STORAGE_SETTLE) <= ForgeLayout.PANEL_STILL
    }

    /** The Sell All press on [pressed] was ignored: every frame for [SELL_ALL_WAIT] is [sameStorage] (no closing, no
     *  popup or dialog, no emptied list, no other screen). Anything else counts as an effect: no re-press. */
    private fun sellAllIgnored(pressed: Img): Boolean =
        waitFor(SELL_ALL_WAIT) { !sameStorage(pressed, it) } == null

    /**
     * forge fever: tap FEVER; if the fire does not show and 100% still does, tap again ([MAX_TAP_TRIES] taps at most,
     * [FEVER_CONFIRM] apart). A tap ignored while Artena is tired (her ring drained right as it landed, real run
     * 12/12) is not an error: the main loop waits until she has rested and presses FEVER again; [FEVER_TIRED_MISSES]
     * such misses in a row stop the run.
     */
    private fun fever() {
        val v = vision
        val l = layout
        val spread = ForgeLayout.SPREAD.getValue("fever")
        pauseBefore(SETTLE_DEFAULT)
        val pre = grab()
        trace("FEVER check: stamina ${v.stamina(pre)}")    // live runs: what the tired check read
        if (v.artenaTired(pre)) return                   // tired: the main loop waits for Artena (not an error)
        // live run 11/12: the game sometimes ignores the FEVER tap and "100%" blinks out on some frames -> trust only
        // the fire ring; no fire while the ring is still 100% and Artena is rested -> tap again
        click(l.FEVER_TAP, { v.screen(it) == ForgeScreen.MAIN && !v.feverActive(it) }, "FEVER", ForgeScreen.MAIN, spread)
        val still = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.feverReady(im) && !v.artenaTired(im) }
        var taps = 1
        var img: Img?
        while (true) {
            var tiredSeen = false
            val started = { im: Img ->
                val main = v.screen(im) == ForgeScreen.MAIN
                if (main && v.artenaTired(im)) tiredSeen = true   // tired on any frame: the tap was ignored for that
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
            if (!againMain) return                       // another screen: the main loop handles it
            if (taps >= MAX_TAP_TRIES) throw fail(StopReason.FORGE_FEVER_NO_EFFECT, "fever", again, listOf(taps.toString()))
            retapLabel = "FEVER"
            retapTry = taps + 1
            if (retap(l.FEVER_TAP, still, "FEVER", ForgeScreen.MAIN, spread) == null) {
                val late = grab()
                if (started(late)) {                     // Fever came on late / another screen: as if the tap worked
                    img = late
                    break
                }
                if (v.artenaTired(late)) {               // Artena got tired right before the re-tap: one tired miss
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

    /** A FEVER tap the game ignored while Artena was tired: not an error, [FEVER_TIRED_MISSES] in a row stop the run. */
    private fun feverTiredMiss() {
        feverTiredMisses++
        if (feverTiredMisses >= FEVER_TIRED_MISSES) {
            throw fail(StopReason.FORGE_FEVER_IGNORED_TIRED, "fever", null, listOf(FEVER_TIRED_MISSES.toString()))
        }
        trace("FEVER tap ignored: Artena is tired, trying again when she has rested")
    }

    /**
     * forge challenge: 4/4 -> open Promotion Rewards, press Challenge only when the button is surely lit. Both taps are
     * repeated while proven ignored ([tapUntil]: still the forge with 4/4, or the popup with the button lit). The
     * Challenge intro, its battle or a result popup seen right before a tap: the Challenge has started, nothing is
     * tapped ([challengeStarted]).
     */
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
            if (!taps.took) return                          // no longer 4/4 after the ignored tap: the main loop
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
            // the button must go away (popup closes / intro); still lit after RETAP_WAIT -> pressed again. A re-press
            // not sent (the button went away right before it): the last press took effect after all
            tapUntil("Challenge", tap = { k ->
                if (k > 1) retap(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, btnSpread) != null
                else {
                    click(l.CHALLENGE_BTN, lit, "Challenge", ForgeScreen.CHALLENGE, btnSpread, started = started)
                    true
                }
            }, took = { k -> waitFor(tapWait(k)) { !lit(it) } != null },
                noEffect = { n -> throw fail(StopReason.FORGE_NO_EFFECT, "challenge", null, listOf("Challenge", n.toString())) })
        } catch (e: ChallengeStarted) {
            // the intro / battle / result already shows: nothing tapped, the result is waited for
        }
        challengeStarted()
    }

    /** The Challenge was pressed (or seen started): the main loop waits for its result, nothing else runs meanwhile. */
    private fun challengeStarted(logIt: Boolean = true) {
        graceUntil = now() + CHALLENGE_WAIT
        challengeStartUntil = now() + CHALLENGE_WAIT
        if (logIt) log("log_forge_challenge_started")
    }

    /** forge challenge_result: won -> Confirm, the loss count starts over. Lost (each popup counted once, as soon as
     *  the tap took effect):
     *  - [retryMode] (a loss since the last win and every upgrade surely bought), not yet the [LOSS_STREAK_MAX]th loss
     *    in a row, no Stop, time not up, after the lock -> Retry (allow 'retry_popup'); the "Promotion Challenge
     *    again?" dialog (if it shows) gets Confirm from the main loop within [CHALLENGE_WAIT];
     *  - else -> Back, fight again after [CHALLENGE_RETRY] at the earliest and (Upgrade on) after a look at the Upgrade
     *    panel; the [LOSS_STREAK_MAX]th loss in a row stops with err_forge_challenge_lost_streak (after Back).
     *  The first tap waits for the popup to stand still (its buttons faded in); a tap the game ignored is sent again
     *  while the popup is still there and in place ([tapUntil], [RESULT_RETAP_WAIT] apart).
     *  A point that fails [guard] is not tapped (false, nothing done); true once the popup was answered. */
    private fun challengeResult(kind: ForgeScreen, guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        val v = vision
        val l = layout
        val won = kind == ForgeScreen.CHALLENGE_SUCCESS
        // a guarded (pre-lock) popup never gets Retry: its point is Back / Confirm
        if (guard != null && !guard(if (won) l.CONFIRM_BTN else l.BACK_BTN)) return false
        retryUntil = 0L
        afterRetry = false
        // the first tap only once the row of buttons stood still for POPUP_SETTLE (real run 13/12: Back sent 0.84 s
        // after the popup showed, while it was still opening, was ignored); a popup gone meanwhile: nothing tapped, the
        // main loop looks again
        settle(kind, Rect(RESULT_BUTTONS.x0 + l.c, RESULT_BUTTONS.y0, RESULT_BUTTONS.x1 + l.c, RESULT_BUTTONS.y1),
            hold = POPUP_SETTLE) ?: return false
        // Back / Confirm are fixed points: tap them only when the popup sits where they belong (a shifted lost popup
        // could put Retry under the Back point, and the no-tap areas move with the assumed place, not the real one)
        // (a popup still sliding in gets a short look first)
        if (waitFor(POPUP_PLACE_WAIT) { v.popup(it) != kind || v.resultPopupAligned(it, kind) } == null) {
            trace("result popup ${kind.id} is not at its expected place")
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", null)
        }
        // decided once the popup stands still (a Stop pressed meanwhile gets Back)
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
        // a re-tap not sent while the popup is still there: it moved off its place (Retry could be under the point)
        if (!taps.took && retapSkipped?.let { v.popup(it) } == kind) {
            trace("result popup ${kind.id} is not at its expected place")
            throw fail(StopReason.UNSUPPORTED_SCREEN, "result_popup_place", retapSkipped)
        }
        graceUntil = now() + CHALLENGE_WAIT                   // animation back to the forge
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
            challengeStarted(logIt = false)                 // last: no other job until the fight starts again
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
                emit()                                      // the counters show all LOSS_STREAK_MAX losses before the stop
                throw fail(StopReason.FORGE_CHALLENGE_LOST_STREAK, "challenge_lost_streak", null, listOf(LOSS_STREAK_MAX.toString()))
            }
        }
        emit()
        return true
    }

    /** forge claim_mission: look again, tap the glowing card, check it changed, wait for the animation. Still the same
     *  glowing card after [MISSION_WAIT] -> tapped again ([tapUntil]). */
    private fun claimMission() {
        val v = vision
        val ok = { im: Img -> v.screen(im) == ForgeScreen.MAIN && v.missionClaimable(im) }
        val spread = ForgeLayout.SPREAD.getValue("mission")
        val allow = setOf("mission")
        pauseBefore(MISSION_LOOK)
        if (!ok(grab())) return                             // the glow only flashed: no tap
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
            // the re-tap was not sent: the card changed right before it (the last tap took effect late) is counted;
            // the glow gone without a change, or another screen: the main loop looks again
            val s = retapSkipped
            if (s == null || v.screen(s) != ForgeScreen.MAIN || !v.missionChanged(before!!, s)) return
            img = s
        }
        if (v.screen(img!!) != ForgeScreen.MAIN) return     // a popup / other screen: the main loop handles it
        stats.missions++
        log("log_forge_mission", listOf(stats.missions.toString()), Level.BUY)
        emit()
        nap(MISSION_SETTLE)
    }

    /**
     * The Request button shows its orange dot -> open the Request popup (Daily Delivery), wait for the card list to
     * stand still (band and dot positions the same for PANEL_HOLD), tap the
     * card of the leftmost finished one (orange dot on its reward): that claims every finished card at once.
     * Counted when the popup is still open and no dot is left within [REQUEST_TIMEOUT]. Then (and when the popup has no
     * dot) the leftmost card is read ([requestAllComplete]): "Complete" for sure -> every daily card is claimed, the
     * in-game day is stored in [dayStore] and the job does not run again before the server's next reset; otherwise
     * look again after [REQUEST_COOLDOWN] (the button's dot coming back later the same day is claimed again; openings in
     * a row with nothing to claim double the wait, up to [REQUEST_COOLDOWN_MAX]). The Request button and the card are
     * tapped again while the tap is proven ignored ([tapUntil]: still the forge with the dot, or the popup with the
     * leftmost dot at the same place after [REQUEST_TIMEOUT]). No dot in the popup and the leftmost card
     * not "Complete" -> `log_forge_request_none`. The popup is closed with "Tap to close.". A known popup over it goes
     * back to the main loop (after the claim tap with the cooldown set); any other screen stops.
     */
    private fun claimRequests() {
        val v = vision
        val l = layout
        val day = requestDayNow().first     // the in-game day when the popup opens: a reset while reading stores nothing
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
                        skip = { v.screen(it) == ForgeScreen.MAIN })          // the dot went away: nothing to open
                    true
                }
            }, took = { k ->
                opened = waitState(setOf(ForgeScreen.REQUEST), tapWait(k, STORAGE_OPEN_WAIT))
                opened.img != null || opened.screen != ForgeScreen.MAIN
            }, noEffect = { n ->
                throw fail(StopReason.FORGE_NO_EFFECT, "request_not_open", null, listOf(W_REQUEST_BTN, n.toString()))
            })
            if (!taps.took) return                          // the dot went away after the ignored tap: the main loop
        } catch (e: Skipped) {
            return
        }
        if (opened.img == null && opened.screen !in ForgeScreen.POPUPS) opened = waitState(setOf(ForgeScreen.REQUEST), ACTION_TIMEOUT)
        if (opened.img == null) {
            if (popupInstead(opened.screen, ForgeScreen.REQUEST, "the Request popup")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "request_not_open", null, listOf(W_REQUEST_BTN, scr(opened.screen)))
        }
        // wait for the card list to stand still (the opening / sliding animation) and for the tab to show (the reward
        // banner gone) before reading the dots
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
                null -> {                               // the popup left meanwhile: the main loop handles the new screen
                    cool["request"] = now() + REQUEST_COOLDOWN
                    return
                }
                true -> requestDayDone(day)             // every card claimed (maybe by hand): done for today
                false -> {                              // the button kept its dot with nothing to claim: wait longer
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
        // just before each tap: still the popup with its tab showing (no reward banner over it), and the leftmost dot
        // still where it was seen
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
                    // the reward banner over the tabs: no tap; still there after LOOK_AGAIN -> like dots moved
                    // (forge click returns None there; here Redo, caught below while the popup is still open)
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
            // the reward banner stayed over the tabs for LOOK_AGAIN (another screen: the main loop handles it)
            if (v.popup(grab()) != ForgeScreen.REQUEST) throw e
            notClaimed()
            return
        }
        if (!taps.took) {
            // the re-tap was not sent (the dots moved or went away right before it): a late claim is still counted
            // when the dots stay gone, else look again later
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
            // the claimed card moves to the right end: the leftmost one "Complete" means no card is left for today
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
        // another screen after the claim tap: not counted, the main loop handles it
        trace("request popup left after the claim tap")
        cool["request"] = now() + REQUEST_COOLDOWN
    }

    /**
     * forge wait_request_claimed: the frame once the Request popup has shown no card dot for [REQUEST_CONFIRM] in a row
     * (a dot coming back starts the count again: one frame without the dot is not a claim); null when the popup is gone
     * or the dots are still there after [REQUEST_TIMEOUT]. The reward banner over the tabs (real run 13/12): wait for
     * it to leave ([waitRequestTab], no tap), that time not counted in [REQUEST_TIMEOUT], then read the dots only on
     * frames that show the tab. (forge.py returns the frame when the popup is gone; here null: the caller treats both as
     * not counted.)
     */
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
                deadline += (now() - t0) - (stats.waitedMs - w0)     // game-away time is already added below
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

    /** "<server>|<in-game date>" of the server's daily period now (checklist.py period(server, 'daily', now)). */
    private fun requestDayNow(): Pair<String, Long> {
        val (date, reset) = ForgeServers.period(server, io.clock.wallMs())
        return Pair("$server|$date", reset)
    }

    /**
     * forge request_all_complete: wait until the Request cards stand still (the claimed card moving to the right end)
     * with the same "Complete" read for PANEL_HOLD, then read again on a fresh frame after [REQUEST_CONFIRM]. True only
     * when sure: both frames show the Request popup without a dot, the leftmost card "Complete" and the cards unchanged;
     * null when the popup left; false otherwise (no day mark: the popup may open again, no claim is ever missed). Both
     * frames show the tab (the reward banner over it is waited out: [settleRequest], [waitRequestTab]).
     */
    private fun requestAllComplete(): Boolean? {
        val v = vision
        val l = layout
        val img = settleRequest(l.REQUEST_CARDS_REGION, v::requestLeftmostComplete) ?: return null
        if (v.requestCardDots(img).isNotEmpty() || !v.requestLeftmostComplete(img)) return false
        nap(REQUEST_CONFIRM)
        val again = waitRequestTab()                // the reward banner over the tabs: wait for it to leave first
        if (v.popup(again) != ForgeScreen.REQUEST) return null
        val still = v.meanAbsDiff(v.smallGray(again, l.REQUEST_CARDS_REGION), v.smallGray(img, l.REQUEST_CARDS_REGION))
        return still <= ForgeLayout.PANEL_STILL && v.requestCardDots(again).isEmpty() && v.requestLeftmostComplete(again)
    }

    /** Every daily card of [day] (the in-game day when the popup was opened) is claimed: store it (the job does not run
     *  again before the next reset) and log `log_forge_request_done_today` now (once per run and day). The daily reset
     *  passed while the popup was read (the "Complete" stamps were yesterday's): nothing is stored, and the popup is
     *  opened again only after [REQUEST_COOLDOWN] (the old stamps never become the new day's mark). */
    private fun requestDayDone(day: String) {
        if (requestDayNow().first != day) {
            trace("daily reset while the Request popup was open: day not stored")
            cool["request"] = now() + REQUEST_COOLDOWN
            return
        }
        dayStore.setRequestDay(day)
        requestsDoneToday()
    }

    /** Every daily Request was claimed in this in-game day of this server (the leftmost card was "Complete"): the job
     *  does not run until the next reset (or a server change). Logged once per run and day. */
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

    /** forge open_upgrade: the Upgrade button only opens the panel (an arrow / "N" badge on the button, or after a
     *  loss [checkDue]); still the forge with the badge (or the panel still due) after [UPGRADE_OPEN_WAIT] -> tapped
     *  again ([tapUntil]). */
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
        if (!taps.took) return                              // the badge went away after the ignored tap: the main loop
        if (seen.img == null && seen.screen !in ForgeScreen.POPUPS) seen = waitState(setOf(ForgeScreen.UPGRADE), ACTION_TIMEOUT)
        if (seen.img == null) {
            if (popupInstead(seen.screen, null, "the Upgrade panel")) return
            throw fail(StopReason.FORGE_UNEXPECTED, "upgrade_not_open", null, listOf("Upgrade", scr(seen.screen)))
        }
        upgradePass()
    }

    /** forge upgrade_pass: buy the leftmost card with an orange arrow until none is left, scroll once, close. After a
     *  loss ([afterLossChecks]) [ForgeVision.upgradesLeft] is read on the first still frame with no arrow (r1), on a
     *  fresh frame after [ARROW_LOOK] (r2) and on the still frame after the drag (r3) to tell if a card still has a
     *  price ([setVerdict]); every purchase sets [UpgradeVerdict.DUE] (look again at once). */
    private fun upgradePass() {
        val v = vision
        val verdictOn = afterLossChecks()
        val reads = mutableListOf<Boolean?>()               // r1, r2, r3 (after a loss)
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
                    if (verdictOn) panelRead(img!!, reads)      // r3: the still frame after the drag
                    exhausted = false
                    break
                }
                if (verdictOn) {
                    panelRead(img!!, reads)                 // r1: the first still frame with no arrow
                    val again = grab()                      // r2: a fresh frame, after ARROW_LOOK
                    if (v.screen(again) != ForgeScreen.UPGRADE) return      // a popup: the main loop handles it
                    panelRead(again, reads)
                }
                scrollCards()
                scrolled = true
                continue
            }
            val ax = arrows[0].first
            val before: Img = img!!
            // just before the tap: still the Upgrade panel, and the card still shows an arrow or has not changed since
            // the arrow was seen. Still the panel but the card changed (the list re-sorted after the last purchase):
            // no tap, no stop; wait for the panel to be still again and look again (UPGRADE_MOVED_RETRIES in a row,
            // then err_forge_screen_changed). A tap the game ignored (the card unchanged after UPGRADE_TIMEOUT and once
            // the panel is still) is sent again only on a frame where the panel is still up and the card has not
            // changed ([tapUntil]); this port does not read the gold, like the PC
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
                        // the button may only have sunk for a moment: wait until the panel is still, check again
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
                continue                                    // ready is null: the next round settles the panel again
            }
            moved = 0
            val settled = taps.took
            if (!taps.took) {
                // the re-tap was not sent: the card changed late / another screen, as if the tap took effect; the frame
                // is not still yet, so the next round settles the panel again
                after = grab()
            }
            val last = after
            if (settled && last != null && v.screen(last) == ForgeScreen.UPGRADE) ready = last
            bought++
            if (verdictOn) {                                // just bought: look at the panel again at once (even if a
                verdict = UpgradeVerdict.DUE                // popup shows)
                unsureChecks = 0
            }
            stats.upgrades++
            log("log_forge_upgraded", listOf(stats.upgrades.toString()))
            emit()
            if (last == null || v.screen(last) != ForgeScreen.UPGRADE) return       // popup after buying (level up)
        }
        if (exhausted) log("log_forge_upgrade_cap", listOf(MAX_UPGRADE_TAPS.toString()), Level.WARN)
        if (bought == 0 && !interrupted) {
            cool["upgrade"] = now() + UPGRADE_COOLDOWN
            if (verdictOn) setVerdict(reads)
            else log("log_forge_upgrade_none", listOf(g(UPGRADE_COOLDOWN / 60_000.0)))
        }
        closeUpgrade()
    }

    /** forge panel_read: one [ForgeVision.upgradesLeft] read (true / false / null) after a loss, added to [reads]. A
     *  priced card seen while the verdict is BOUGHT or UNSURE: PRICED at once (a wrong verdict mends itself). */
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

    /** forge set_verdict: end of a look at the panel after a loss with nothing bought and no interruption: a true read
     *  -> PRICED; r1, r2 and r3 all false -> BOUGHT (the next loss presses Retry); else UNSURE ([UNSURE_FIGHT_AFTER]
     *  in a row: fight anyway, a loss presses Back). The line is logged only when it differs from the one logged since
     *  the last loss. */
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

    /** forge close_upgrade: tap the empty space above the panel, check the forge is back; still the panel after
     *  [RETAP_WAIT] -> tapped again ([tapUntil]). A point that fails [guard] is not tapped (false, the panel stays);
     *  true once the panel was closed. */
    private fun closeUpgrade(guard: ((Pair<Int, Int>) -> Boolean)? = null): Boolean {
        if (guard != null && !guard(layout.UPGRADE_CLOSE)) return false
        pauseBefore(SETTLE_DEFAULT)
        val panel = { im: Img -> vision.screen(im) == ForgeScreen.UPGRADE }
        val spread = ForgeLayout.SPREAD.getValue("close_upgrade")
        val back = setOf(ForgeScreen.MAIN) + ForgeScreen.POPUPS
        var r = Seen(null, null)
        // a re-tap not sent: the panel went away right before it (closed late): waited for below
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
                    if (s in ForgeScreen.RUNNING) {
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
        // the screen changed right before the tap (Redo): nothing tapped, the wait goes on with the new screen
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

    /** The "Promotion Challenge again?" dialog after Retry, lit: tap Confirm while it stays lit; still lit after
     *  [RESULT_RETAP_WAIT] -> tapped again ([tapUntil]); gone -> the fight starts again ([challengeStarted], not
     *  logged as a new Challenge). Dimmed or gone right before the first tap: nothing tapped, the main loop looks again
     *  ([Redo] when it shows a screen the loop handles). A re-tap not sent because the dialog is fading: the Confirm
     *  took (late). */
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
            return                                          // the dialog dimmed / closed right before the tap: look again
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
            val img = grab()                            // stopNow: grab() ends the run at once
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
                throw StopRequested()                   // first Stop: an open popup / panel is closed first
            }
            if (s != null && s != ForgeScreen.COVERED) unknownSince = null
            if (s !in ForgeScreen.RUNNING) runSince = null
            if (s in ForgeScreen.RUNNING || s in ForgeScreen.RESULTS) challengeStartUntil = 0L
            if (challengeStartUntil != 0L && now() >= challengeStartUntil) {
                trace("the Challenge screen did not show within ${CHALLENGE_WAIT}ms after the press")
                challengeStartUntil = 0L
            }
            if (challengeStartUntil != 0L && (s == ForgeScreen.MAIN || s in ForgeScreen.POPUPS || s == ForgeScreen.UPGRADE)) {
                // Challenge pressed: the forge or the closing popup may still show for a moment (real run 13/12: FEVER
                // was tapped 0.4 s after the press); no job and no tap until the Challenge screen or its result shows
                idleLogged = false
                nap(LOOP_SLEEP)
                continue
            }
            // Redo: the screen changed right before a tap and shows a screen this loop handles: nothing tapped
            try { when {
                s in ForgeScreen.RESULTS -> {
                    idleLogged = false
                    retryUntil = 0L                         // the fight after Retry ended: no dialog is waited for
                    afterRetry = false
                    challengeResult(s!!)
                }
                s in ForgeScreen.RUNNING -> {
                    // a Challenge runs: no tap at all (not even FEVER); wait for the result popup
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
                        verdict = UpgradeVerdict.DUE        // a forge level up opens new cards: look at the panel again
                        unsureChecks = 0
                    }
                }
                s == ForgeScreen.UPGRADE -> {
                    idleLogged = false
                    if (settings.upgrade) upgradePass() else closeUpgrade()
                }
                s == ForgeScreen.MAIN -> {
                    if (afterRetry) {
                        // Retry was pressed and the forge came back without a result popup (the fight did not start
                        // within CHALLENGE_WAIT, or it started and left): no guess, stop
                        throw fail(StopReason.FORGE_UNEXPECTED, "after_retry", img, listOf("Retry", scr(ForgeScreen.MAIN)))
                    }
                    if (timeUp()) throw Finished()
                    // usage stats (like forge.py): after a report, look again only after ACTIVITY_EVERY; the client
                    // keeps one send a day and the 15-min wait after a failed send, so a failed day is tried again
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
                    if (!io.gate.gameOnTop()) continue      // another app: grab() waits, nothing is concluded
                    // the "Promotion Challenge again?" dialog (screen() reads COVERED): Confirm only within
                    // CHALLENGE_WAIT after the Retry tap; showing / fading: wait; outside that time an unknown popup as before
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
                        // after Challenge: a full unknown screen (animation) is waited for until graceUntil
                        throw fail(StopReason.FORGE_UNKNOWN_SCREEN, "unknown_screen", img, listOf(g(UNKNOWN_WAIT / 1000.0)))
                    }
                    nap(LOOP_SLEEP)
                }
            } } catch (e: Redo) {
                idleLogged = false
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
        if (failed && reason != StopReason.A11Y_DISCONNECTED) io.diag.dumpRecent("error")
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
        /** Storage tap: still the forge main screen after this long -> the tap was ignored, tapped again (also the
         *  Request button and the Challenge label). */
        const val STORAGE_OPEN_WAIT = 1_500L
        /** Sell All: the storage unchanged for this long after the press -> the press was ignored, pressed again.
         *  A real sale closes the popup in < 0.6 s (PC calib); no phone timing is known, so the margin is wide. */
        const val SELL_ALL_WAIT = 3_000L
        /** Taps per step at most, the first included (user rule 13/12: every tap is repeated until it works). */
        const val MAX_TAP_TRIES = 5
        /** The wait for the effect of a tap before it is sent again (steps without a wait of their own); the last
         *  tap waits [ACTION_TIMEOUT]. */
        const val RETAP_WAIT = 1_000L
        /** The same for Back / Confirm of a Challenge result popup. */
        const val RESULT_RETAP_WAIT = 1_500L
        /** A frame that fails its check right before a first tap is looked at again this long ([click]). */
        const val LOOK_AGAIN = 2_000L
        /** Mission card: still the same glowing card this long after the tap -> tapped again. */
        const val MISSION_WAIT = 2_000L
        /** Result popups: the row of Back / Retry / Confirm (PC x, centre group) that must stand still (the buttons
         *  faded in) before the first Back / Confirm (forge.py RESULT_BUTTONS_REGION). */
        val RESULT_BUTTONS = Rect(377, 358, 587, 428)
        /** Screens the main loop handles: a first tap whose check keeps failing on one of them is dropped ([Redo]). */
        val REDO_SCREENS: Set<ForgeScreen> = ForgeScreen.POPUPS + ForgeScreen.RESULTS +
            ForgeScreen.RUNNING + setOf(ForgeScreen.MAIN, ForgeScreen.UPGRADE, ForgeScreen.CONNECTION)
        const val SELL_TIMEOUT = 8_000L
        const val UPGRADE_TIMEOUT = 5_000L
        const val PANEL_HOLD = 600L
        const val PANEL_MAX_WAIT = 5_000L
        const val MAX_UPGRADE_TAPS = 100
        /** forge UPGRADE_MOVED_RETRIES: cards re-sorted before the tap this many times in a row are looked at again;
         *  the next time the frame is looked at again for [LOOK_AGAIN], then the pass is dropped ([Redo]). */
        const val UPGRADE_MOVED_RETRIES = 3
        const val UNKNOWN_POPUP_WAIT = 3_000L
        const val UNKNOWN_WAIT = 6_000L
        /** After pressing Challenge: an unknown full screen is waited for this long, and no other job runs until the
         *  Challenge intro / battle / a result popup shows or this long has passed. */
        const val CHALLENGE_WAIT = 30_000L
        const val CHALLENGE_RUN_MAX = 40_000L
        const val CHALLENGE_RETRY = 60_000L
        const val MISSION_LOOK = 300L
        const val MISSION_SETTLE = 3_300L
        const val ARROW_LOOK = 800L
        const val UPGRADE_COOLDOWN = 120_000L
        const val CHALLENGE_COOLDOWN = 300_000L
        /** forge LOSS_STREAK_MAX: Challenge losses in a row (only a win resets the count): Back, then stop. */
        const val LOSS_STREAK_MAX = 10
        /** forge UNSURE_FIGHT_AFTER: looks at the Upgrade panel in a row that could not tell if every card is bought
         *  (no price seen): fight the Challenge anyway (a loss then presses Back). */
        const val UNSURE_FIGHT_AFTER = 2
        /** Request: nothing to claim, the dots stayed after the tap, or claimed with cards still unfinished -> look again
         *  after this long (the button's dot can stay after a claim on a phone). */
        const val REQUEST_COOLDOWN = 300_000L
        /** Request opened in a row with nothing to claim (the button's dot does not go away): the wait doubles each time,
         *  5 / 10 / 20 / 30 min; a claim or the dot seen off starts again from [REQUEST_COOLDOWN]. */
        const val REQUEST_COOLDOWN_MAX = 1_800_000L
        /** Request: how long the card dots may take to go away after the claim tap. */
        const val REQUEST_TIMEOUT = 5_000L
        /** Request: the card dots must stay gone this long before the claim counts (forge.py REQUEST_CONFIRM). */
        const val REQUEST_CONFIRM = 500L
        /** The game's reward banner over the Request tabs (real run 13/12: more than 3 s): wait for the tab, tapping
         *  nothing, at most this long (game-away time not counted), then stop as an unknown popup
         *  (forge.py REQUEST_BANNER_WAIT). */
        const val REQUEST_BANNER_WAIT = 20_000L
        const val LOOP_SLEEP = 300L
        /** While a Challenge intro/battle runs, poll every 800 ms (sliced in WAIT_SLICE chunks) to stay light on CPU. */
        const val CHALLENGE_SLEEP = 800L
        /** Usage stats: the milestone is looked at again after this long (the client's retry wait after a failure). */
        const val ACTIVITY_EVERY = io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore.RETRY_COOLDOWN_MS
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

        /** Python f'{x:g}' for the values used in texts (5.0 -> "5", 0.01 -> "0.01", 1.5 -> "1.5"). */
        fun g(v: Double): String {
            if (v == Math.floor(v) && abs(v) < 1e15) return v.toLong().toString()
            return BigDecimal(v).round(java.math.MathContext(6)).stripTrailingZeros().toPlainString()
        }

        internal fun f1(v: Double): String = String.format(Locale.ROOT, "%.1f", v)
        internal fun f0(v: Double): String = String.format(Locale.ROOT, "%.0f", v)
    }
}
