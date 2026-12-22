package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import kotlin.math.max
import kotlin.math.min
import kotlin.random.Random

/**
 * Android Kotlin port of `auto-repeat-battle/arb.py` (`RepeatBot`) supporting both Repeat and Story modes,
 * using [BotIO] for foreground gate, user touch safety, floating panel exclusion, frame capture, and diagnostics.
 */
class BattleBot(
    private val io: BotIO,
    private val settings: BattleSettings = BattleSettings(),
    private val onStats: (BattleStats) -> Unit = {},
    private val vision: BattleVision = RealBattleVision(BattleAssets.shared),
    private val random: Random = Random.Default,
    private val onActivity: () -> Unit = {},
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

    private var runsDone = 0
    private var leifUsed = 0
    private var startMs = 0L
    private var endMs: Long? = null
    private var waitedMs = 0L
    private var shiftMs = 0L
    private var screenAt = 0L

    fun stop() {
        gracefulFlag = true
    }

    fun stopNow() {
        gracefulFlag = true
        nowFlag = true
    }

    private class Finished(val reason: StopReason) : Exception(reason.key)

    private fun now(): Long = io.clock.nowMs()

    fun elapsedMs(): Long = if (startMs == 0L) 0L else max(0L, (endMs ?: now()) - startMs - waitedMs)

    private fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    private fun trace(msg: String) = log("trace", listOf(msg), Level.TRACE)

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

    private fun uniform(a: Double, b: Double): Double = if (b <= a) a else a + random.nextDouble() * (b - a)

    private fun pauseBefore(baseMs: Long) {
        val ms = if (settings.tapDelay) {
            val lo = max(baseMs, TapPlan.TAP_DELAY_MS.first)
            uniform(lo.toDouble(), (lo + TapPlan.TAP_DELAY_MS.last - TapPlan.TAP_DELAY_MS.first).toDouble()).toLong()
        } else baseMs
        nap(ms)
    }

    private fun holdMs(): Long =
        if (settings.tapDelay) uniform(TapPlan.TAP_HOLD_MS.first.toDouble(), TapPlan.TAP_HOLD_MS.last.toDouble()).toLong()
        else TapPlan.FIXED_HOLD_MS

    private fun fail(reason: StopReason, tag: String, img: Img?): BotError =
        BotError(reason, emptyList(), io.diag.save(img ?: lastImg, tag))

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
                                trace("gate: battle visible in $GAME_SEEN_FRAMES frames under late window event: reopened")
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
        strict: Boolean = true,
        stopBeforeTap: Boolean = false,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
    ): Boolean {
        var notSent = 0
        while (true) {
            waitPointer()
            val img = grab()
            if (!check(img)) {
                if (!io.gate.gameOnTop()) continue
                if (!strict) return false
                throw fail(StopReason.BATTLE_UNKNOWN, "screen_changed", img)
            }
            var bx = point.first.toDouble()
            var by = point.second.toDouble()
            if (settings.tapOffset) {
                bx += uniform(-spread.first.toDouble(), spread.first.toDouble())
                by += uniform(-spread.second.toDouble(), spread.second.toDouble())
            }
            checkStop()
            if (stopBeforeTap && gracefulFlag) throw StopRequested()
            if (touchBusy()) continue
            val hold = holdMs()
            val (dx, dy) = toDevice(bx, by)
            val r = if (!io.gate.gameOnTop()) TapResult.NOT_SENT else {
                io.tapper.tap(dx, dy, hold)
            }
            trace("click $what (${bx.toInt()}, ${by.toInt()}) hold=${hold}ms -> $r")
            if (r != TapResult.NOT_SENT) return true
            io.gate.requireService()
            if (io.gate.gameOnTop() && ++notSent >= 2) throw BotError(StopReason.TAP_FAILED)
        }
    }

    /** arb wait_for; the grab already took part of [intervalMs] (like ShopBot nap and arb nap on the ADB path). */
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

    private fun leftState(state: BattleScreen, timeoutMs: Long, holdMs: Long = GONE_HOLD): Boolean {
        val t0 = now()
        nap(80L)
        val waited0 = waitedMs
        val deadline = t0 + timeoutMs
        var since: Long? = null
        while (now() < deadline + (waitedMs - waited0)) {
            val im = grab()
            if (state != BattleScreen.COVERED && vision.isScreen(im, state)) {
                since = null
                nap(50L)
                continue
            }
            val s = vision.screen(im)
            if (s == state) {
                since = null
            } else if (s != null) {
                trace("${state.id} -> ${s.id} (+${now() - t0}ms)")
                return true
            } else {
                if (since == null) since = now()
                if (now() - since >= holdMs) {
                    trace("${state.id} -> ? (+${now() - t0}ms)")
                    return true
                }
            }
            nap(50L)
        }
        return false
    }

    private fun act(
        point: Pair<Int, Int>,
        state: BattleScreen,
        what: String,
        spread: Pair<Int, Int> = BattleLayout.TAP_OFFSET,
    ) {
        val isState = { im: Img ->
            vision.isScreen(im, state) && when (state) {
                BattleScreen.READY -> vision.autoCheck(im) != "off"
                BattleScreen.STORY_TEAM -> vision.readyState(im) == "ready" && !vision.storyTeamHasEmpty(im)
                else -> true
            }
        }
        pauseBefore(SETTLE_MS[state] ?: SETTLE_DEFAULT)
        for (attempt in 0 until ACT_ATTEMPTS) {
            val seenDt = if (screenAt != 0L) " (+${now() - screenAt}ms)" else ""
            val startsRun = state in BETWEEN_BATTLE_SCREENS || state == BattleScreen.STORY_TEAM
            if (!click(point, isState, "$what$seenDt", strict = false, stopBeforeTap = startsRun, spread = spread)) {
                return
            }
            if (leftState(state, ACT_RETRY, holdMs = GONE_HOLD_MS[state] ?: GONE_HOLD)) {
                return
            }
            trace("${state.id}: no change after ${ACT_RETRY}ms, retry ${attempt + 1}/$ACT_ATTEMPTS")
        }
        throw fail(StopReason.BATTLE_FAILED, "stuck_${state.id}", grab())
    }

    private fun passClear(img: Img) {
        val l = BattleLayout.forWidth(img.width)
        val isClear = { im: Img -> vision.isScreen(im, BattleScreen.CLEAR) }
        val clearPt = l.ptC(BattleLayout.CLEAR_TAP)
        for (i in 0 until CLEAR_TAPS) {
            if (waitFor(if (i == 0) CLEAR_FIRST else CLEAR_DELAY) { !isClear(it) } != null) {
                return
            }
            pauseBefore(0L)
            click(clearPt, isClear, "Clear", strict = false)
        }
        throw fail(StopReason.BATTLE_FAILED, "clear_stuck", grab())
    }

    private fun closePopups() {
        val isPopup = { im: Img -> vision.isScreen(im, BattleScreen.TAP_CLOSE) }
        for (i in 0 until POPUP_TAPS) {
            pauseBefore(SETTLE_DEFAULT)
            val img = grab()
            val point = if (isPopup(img)) vision.tapClosePoint(img) else null
            if (point == null) return
            log("log_battle_popup_closed")
            if (click(point, isPopup, "Tap to close", strict = false)) {
                waitFor(ACTION_TIMEOUT) { !isPopup(it) }
            }
        }
        throw fail(StopReason.BATTLE_FAILED, "popup_stuck", grab())
    }

    private fun leifLimitReached(): Boolean = settings.maxLeif > 0 && leifUsed >= settings.maxLeif

    private fun handleEnergyPopup(img: Img) {
        val l = BattleLayout.forWidth(img.width)
        val isPopup = { im: Img -> vision.isEnergyPopup(im) }
        val cancelPt = l.ptC(BattleLayout.PE_CANCEL)
        val leifPt = l.ptC(BattleLayout.PE_LEIF_OPTION)
        val buyPt = l.ptC(BattleLayout.PE_BUY)
        val allowed = settings.buyLeif && !leifLimitReached()
        if (!allowed) {
            click(cancelPt, isPopup, "Cancel")
            waitFor(5_000L) { !isPopup(it) }
            throw Finished(StopReason.BATTLE_ENERGY)
        }
        val info = vision.energyPopup(img)
        if (!info.layoutOk) {
            click(cancelPt, isPopup, "Cancel")
            throw fail(StopReason.BATTLE_FAILED, "energy_popup_layout", img)
        }
        var current = img
        if (!info.leifSelected) {
            click(leifPt, { im -> isPopup(im) && vision.energyPopup(im).layoutOk }, "Leif")
            current = waitFor(3_000L) { im -> isPopup(im) && vision.energyPopup(im).leifSelected }
                ?: run {
                    click(cancelPt, isPopup, "Cancel")
                    throw fail(StopReason.BATTLE_FAILED, "leif_select", current)
                }
        }
        pauseBefore(SETTLE_DEFAULT)
        if (gracefulFlag) throw StopRequested()
        click(buyPt, { im -> isPopup(im) && vision.energyPopup(im).leifSelected }, "Buy", stopBeforeTap = true)
        val after = waitFor(SERVER_TIMEOUT) { im ->
            val sc = vision.screen(im)
            sc == BattleScreen.READY || sc == BattleScreen.TRY_AGAIN
        } ?: throw fail(StopReason.BATTLE_FAILED, "after_buy", null)
        lastImg = after
        leifUsed++
        log("log_battle_bought_leif", listOf(leifUsed.toString()))
        emit()
    }

    private fun ensureReadyAuto(img: Img) {
        val pt = vision.readyAutoPoint(img) ?: throw fail(StopReason.BATTLE_AUTO, "ready_auto_off", img)
        for (i in 0 until 2) {
            pauseBefore(SETTLE_DEFAULT)
            if (!click(
                    pt,
                    { im -> vision.isScreen(im, BattleScreen.READY) && vision.autoCheck(im) == "off" },
                    "AUTO",
                    strict = false,
                    spread = BattleLayout.READY_AUTO_SPREAD,
                )) {
                return
            }
            if (waitFor(2_000L) { im -> vision.autoCheck(im) == "on" } != null) {
                log("log_battle_ready_auto_on")
                return
            }
        }
        throw fail(StopReason.BATTLE_AUTO, "ready_auto_off", grab())
    }

    private fun storyTeamReady(img: Img): Boolean {
        if (vision.readyState(img) != "ready" || vision.storyTeamHasEmpty(img)) return false
        nap(250L)
        val im2 = grab()
        return vision.isScreen(im2, BattleScreen.STORY_TEAM) &&
            vision.readyState(im2) == "ready" &&
            !vision.storyTeamHasEmpty(im2)
    }

    private fun waitStoryTeam(): BattleScreen? {
        val since = now()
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
                val s = vision.screen(im)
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
            val waited = now() - since
            waitedMs += waited
            shiftMs += waited
        }
        log("log_battle_story_team_resumed")
        return vision.screen(grab())
    }

    private fun selectNextStage(img: Img): Boolean {
        val l = BattleLayout.forWidth(img.width)
        val before = vision.stageTitleGray(img)
        val isStage = { im: Img -> vision.isScreen(im, BattleScreen.STAGE) }
        pauseBefore(SETTLE_DEFAULT)
        val nextPt = l.ptL(BattleLayout.NEXT_STAGE_BTN)
        for (i in 0 until 2) {
            if (!click(nextPt, isStage, "Next stage", strict = false, spread = BattleLayout.NEXT_STAGE_SPREAD)) {
                return true
            }
            val changed = waitFor(2_000L) { im ->
                !isStage(im) || vision.meanAbsDiff(vision.stageTitleGray(im), before) > BattleLayout.STAGE_CHANGED_DIFF
            }
            if (changed != null) {
                nap(350L)
                return true
            }
        }
        return false
    }

    private fun done(): Boolean = settings.runs > 0 && runsDone >= settings.runs

    private fun timeUp(): Boolean = settings.maxMinutes > 0 && elapsedMs() >= settings.maxMinutes * 60_000L

    private fun loop() {
        val firstImg = grab()
        val first = vision.screen(firstImg)
        if (first == BattleScreen.INVENTORY_FULL) {
            throw fail(StopReason.BATTLE_FAILED, "inventory_full", firstImg)
        }
        if (first !in BattleScreen.START_SCREENS) {
            throw fail(StopReason.BATTLE_UNKNOWN, "not_ready", firstImg)
        }
        if (first == BattleScreen.READY && vision.autoCheck(firstImg) == "off" && !settings.autoOn) {
            if (waitFor(AUTO_CONFIRM) { vision.screen(it) != BattleScreen.READY || vision.autoCheck(it) != "off" } == null) {
                throw fail(StopReason.BATTLE_AUTO, "auto_off_start", firstImg)
            }
        }
        emit()
        var warnedNoSupporter = false
        val storyMode = settings.story
        var needNext = false
        var enteredStage: ShortArray? = null
        var stageEntered = false
        var storySkipped = false

        var inBattle = false
        var battleReported = false
        var battleStarted = 0L
        var clearSeen = false
        var battleAutoAt = 0L
        var battleAutoStreak = 0

        var ref: ShortArray? = null
        var stillSince = now()
        var coveredSince: Long? = null
        var knownAt = now()
        var connSince: Long? = null
        var connTapped = 0L
        var lastScreen: Any? = "start"

        while (true) {
            val img = grab()
            val shift = shiftMs
            shiftMs = 0L
            if (shift > 0L) {
                stillSince += shift
                knownAt += shift
                battleStarted += shift
                coveredSince = coveredSince?.plus(shift)
                connSince = connSince?.plus(shift)
                ref = null
            }
            val s = vision.screen(img)
            if (s != lastScreen) {
                screenAt = now()
                trace("screen ${s?.id}")
                lastScreen = s
            }
            if (s != null) knownAt = now()
            if (s != BattleScreen.COVERED) coveredSince = null
            if (connSince != null && s !in setOf(null, BattleScreen.COVERED, BattleScreen.CONNECTION)) {
                connSince = null
                log("log_battle_reconnected")
            }
            if (s != null || connSince != null) {
                ref = null
                stillSince = now()
            }

            val l = BattleLayout.forWidth(img.width)
            if (s == BattleScreen.CONNECTION) {
                if (connSince == null) {
                    connSince = now()
                    log("log_battle_connection_lost", level = Level.WARN)
                }
                if (now() - connSince > CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_FAILED, "connection", img)
                }
                if (now() - connTapped > CONNECTION_RETAP) {
                    click(
                        l.ptC(BattleLayout.CONNECTION_TAP),
                        { im -> vision.isConnectionError(im) },
                        "Reconnect",
                        strict = false,
                    )
                    connTapped = now()
                }
            } else if (s == BattleScreen.ENERGY_POPUP) {
                if (gracefulFlag) throw StopRequested()
                handleEnergyPopup(img)
            } else if (s == BattleScreen.INVENTORY_FULL) {
                throw fail(StopReason.BATTLE_FAILED, "inventory_full", img)
            } else if (s == BattleScreen.CONNECTION_UNLOCKED) {
                log("log_battle_connection_unlocked")
                act(l.ptC(BattleLayout.CONN_UNLOCK_OK), BattleScreen.CONNECTION_UNLOCKED, "OK")
            } else if (s == BattleScreen.STORY_TEAM) {
                if (storyTeamReady(img)) {
                    if (done() || timeUp()) throw Finished(StopReason.BATTLE_DONE)
                    if (gracefulFlag) throw StopRequested()
                    log("log_battle_story_team_full")
                    act(l.ptR(BattleLayout.START_BTN), BattleScreen.STORY_TEAM, "Start")
                    inBattle = true
                    battleReported = false
                    battleStarted = now()
                    clearSeen = false
                } else {
                    if (gracefulFlag && !inBattle) throw StopRequested()
                    val after = waitStoryTeam()
                    if (after in STORY_TEAM_AUTO_BATTLE) {
                        inBattle = true
                        battleReported = false
                        battleStarted = now()
                        clearSeen = (after == BattleScreen.CLEAR || after == BattleScreen.RESULT)
                    }
                }
                ref = null
                stillSince = now()
                knownAt = now()
            } else if (s == BattleScreen.TAP_CLOSE) {
                closePopups()
            } else if (s == BattleScreen.SKIP) {
                val skipPt = vision.skipPoint(img)
                if (skipPt != null) {
                    log("log_battle_skip")
                    act(skipPt, BattleScreen.SKIP, "Skip", spread = BattleLayout.STORY_SPREAD)
                }
            } else if (s == BattleScreen.STORY_SKIP) {
                act(l.ptC(BattleLayout.SKIP_CONFIRM), BattleScreen.STORY_SKIP, "Confirm")
                if (storyMode && stageEntered && !inBattle) {
                    storySkipped = true
                }
            } else if (s == BattleScreen.FRIEND) {
                log("log_battle_friend_cancel")
                act(l.ptC(BattleLayout.FRIEND_CANCEL), BattleScreen.FRIEND, "Cancel")
            } else if (s == BattleScreen.CLEAR_PORTAL_POPUP) {
                log("log_battle_stop_exploring")
                act(l.ptC(BattleLayout.STOP_EXPLORING_BTN), BattleScreen.CLEAR_PORTAL_POPUP, "Stop Exploring")
            } else if (s == BattleScreen.CLEAR_PORTAL) {
                log("log_battle_clear_portal")
                act(l.ptC(BattleLayout.CLEAR_PORTAL_TAP), BattleScreen.CLEAR_PORTAL, "Clear Portal", spread = BattleLayout.FRIENDLY_DIR_SPREAD)
            } else if (s == BattleScreen.FRIENDLY_DIR) {
                val hit = vision.friendlyDir(img)
                if (hit != null) {
                    log("log_battle_friendly_dir", listOf(hit.dir))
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
                        val auto = vision.autoCheck(img)
                        if (auto == "off") {
                            if (!settings.autoOn) {
                                if (waitFor(AUTO_CONFIRM) { vision.screen(it) != BattleScreen.READY || vision.autoCheck(it) != "off" } == null) {
                                    throw fail(StopReason.BATTLE_AUTO, "auto_off", img)
                                }
                                continue
                            }
                            ensureReadyAuto(img)
                            continue
                        }
                        if (auto == "no_supporter" && !warnedNoSupporter) {
                            warnedNoSupporter = true
                            log("log_battle_no_supporter", level = Level.WARN)
                        }
                        act(l.ptR(BattleLayout.START_BTN), BattleScreen.READY, "Start")
                        inBattle = true
                        battleReported = false
                        battleStarted = now()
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
                        if (storyMode && needNext) {
                            val currentTitle = vision.stageTitleGray(img)
                            if (enteredStage != null && vision.meanAbsDiff(currentTitle, enteredStage) > BattleLayout.STAGE_CHANGED_DIFF) {
                                needNext = false
                                log("log_battle_next_stage")
                            } else {
                                if (!selectNextStage(img)) {
                                    throw Finished(StopReason.BATTLE_DONE)
                                }
                                needNext = false
                                log("log_battle_next_stage")
                                continue
                            }
                        }
                        enteredStage = vision.stageTitleGray(img)
                        act(l.ptR(BattleLayout.STAGE_READY), BattleScreen.STAGE, "Ready")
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
                    log("log_battle_won", listOf(runsDone.toString()), Level.BUY)
                    emit()
                }
                act(l.ptR(BattleLayout.RESULT_CONFIRM), BattleScreen.RESULT, "Confirm")
            } else if (s == BattleScreen.COVERED) {
                if (coveredSince == null) coveredSince = now()
                if (now() - coveredSince > UNKNOWN_POPUP_WAIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_popup", img)
                }
            } else if (connSince != null) {
                if (now() - connSince > CONNECTION_WAIT) {
                    throw fail(StopReason.BATTLE_FAILED, "connection", img)
                }
            } else {
                val small = vision.smallGray(img)
                if (ref == null || vision.meanAbsDiff(small, ref) > BattleLayout.STILL_DIFF) {
                    ref = small
                    stillSince = now()
                }
                if (now() - stillSince > STATIC_LIMIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_screen", img)
                }
                if (!inBattle && now() - knownAt > UNKNOWN_LIMIT) {
                    throw fail(StopReason.BATTLE_UNKNOWN, "unknown_screen", img)
                }
                if (inBattle && settings.autoOn && now() - battleAutoAt >= BattleLayout.BATTLE_AUTO_EVERY_MS) {
                    battleAutoAt = now()
                    val autoPt = vision.battleAutoOffPoint(img)
                    if (autoPt != null) {
                        battleAutoStreak++
                        if (battleAutoStreak >= 2) {
                            if (click(
                                    autoPt,
                                    { im -> vision.battleAutoOffPoint(im) != null },
                                    "AUTO",
                                    strict = false,
                                    spread = BattleLayout.BATTLE_AUTO_SPREAD,
                                )) {
                                log("log_battle_auto_on")
                            }
                            battleAutoStreak = 0
                        }
                    } else {
                        battleAutoStreak = 0
                    }
                }
                if (inBattle && settings.battleMinutes > 0 && now() - battleStarted > settings.battleMinutes * 60_000L) {
                    throw fail(StopReason.BATTLE_TIMEOUT, "battle_timeout", img)
                }
            }

            if (s != null) battleAutoStreak = 0
            if (inBattle && connSince == null && (s == null || s == BattleScreen.CLEAR || s == BattleScreen.RESULT) && !battleReported) {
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
            stopArgs = listOf(e.toString())
            failed = true
        }
        endMs = now()
        if (failed && reason != StopReason.A11Y_DISCONNECTED) io.diag.dumpRecent("error")
        log(reason.key, stopArgs, if (failed) Level.ERROR else Level.DONE)
        emit()
        return reason
    }

    companion object {
        const val SETTLE_DEFAULT = 80L
        // PC waits 1.0 s (SETTLE_RESULT_TO_STAGE) when the result Confirm leads to the stage screen (Story or the last
        // battle, Steam 14/12); Android keeps 800 ms until a phone trace shows the same.
        val SETTLE_MS: Map<BattleScreen, Long> = mapOf(BattleScreen.RESULT to 800L)
        const val ACT_RETRY = 2_500L
        const val ACT_ATTEMPTS = 3
        const val GONE_HOLD = 600L
        val GONE_HOLD_MS: Map<BattleScreen, Long> = mapOf(
            BattleScreen.READY to 1_000L,
            BattleScreen.STORY_TEAM to 1_500L,
            BattleScreen.RESULT to 800L,
        )
        const val AUTO_CONFIRM = 500L
        const val STORY_TEAM_LEFT_HOLD = 2_000L
        const val CLEAR_FIRST = 350L
        const val CLEAR_DELAY = 1_000L
        const val CLEAR_TAPS = 8
        const val POPUP_TAPS = 8
        const val SERVER_TIMEOUT = 12_000L
        const val ACTION_TIMEOUT = 8_000L
        const val LOOP_SLEEP = 100L
        // Redmi K70 Pro thermal benchmark (21/12): 150 ms in-battle polling kept arkysuite at ~83% CPU (peak 118%).
        // Sleep 800 ms while in battle (still sliced by WAIT_SLICE = 100 ms so stopNow() stays responsive); PC stays 0.15 s.
        const val BATTLE_SLEEP = 800L
        const val UNKNOWN_LIMIT = 60_000L
        const val STATIC_LIMIT = 30_000L
        const val UNKNOWN_POPUP_WAIT = 12_000L
        const val CONNECTION_RETAP = 3_000L
        const val CONNECTION_WAIT = 120_000L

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
            BattleScreen.SKIP,
            BattleScreen.STORY_SKIP,
            BattleScreen.CLEAR,
            BattleScreen.RESULT,
        )
    }
}
