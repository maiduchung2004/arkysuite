package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.FakeClock
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.math.abs
import kotlin.random.Random

class BattleBotTest {
    @get:Rule
    val timeout: Timeout = Timeout.seconds(30)

    private data class TapRecord(val x: Double, val y: Double, val holdMs: Long, val state: BattleScreen?)

    private class FakeBattle(
        initialScreen: BattleScreen? = BattleScreen.READY,
        val baseW: Int = BattleLayout.PC_W,
    ) {
        val clock = FakeClock()
        val layout = BattleLayout.forWidth(baseW)
        var screen: BattleScreen? = initialScreen
        var gameOnTop = true
        var awayPackage = "com.android.launcher"
        var lastTouchMs: Long? = null
        var panelRect: IntRect? = null
        var nextTapResult: TapResult = TapResult.COMPLETED
        var autoState = "on"
        var battleAutoOff = false
        var battleAutoLooksOff: (Long) -> Boolean = { battleAutoOff }
        var storyTeamEmpty = false
        var energyLayoutOk = true
        var leifSelected = true
        var stageTitleId = 1
        var stageCanAdvance = true
        var screenFrameCounter = 0
        var grabMs = 0L
        val sleeps = ArrayList<Long>()

        val taps = ArrayList<TapRecord>()
        val logs = ArrayList<LogEvent>()
        val diagTags = ArrayList<String>()
        var onTick: (() -> Unit)? = null
        var onSleep: ((Long) -> Unit)? = null
        var onTap: ((TapRecord) -> Unit)? = null

        private fun stubImg(): Img = Img(baseW, BattleLayout.PC_H, 3, ByteArray(baseW * BattleLayout.PC_H * 3))

        val vision = object : BattleVision {
            override fun screen(img: Img): BattleScreen? = this@FakeBattle.screen
            override fun isScreen(img: Img, state: BattleScreen): Boolean =
                this@FakeBattle.screen == state &&
                    !(state != BattleScreen.CONNECTION && this@FakeBattle.screen == BattleScreen.CONNECTION) &&
                    !(state != BattleScreen.ENERGY_POPUP && this@FakeBattle.screen == BattleScreen.ENERGY_POPUP)

            override fun gameVisible(img: Img): Boolean = this@FakeBattle.screen in BattleScreen.SURE_SCREENS
            override fun readyState(img: Img): String? = when (this@FakeBattle.screen) {
                BattleScreen.READY, BattleScreen.STORY_TEAM -> "ready"
                BattleScreen.COVERED -> "covered"
                else -> null
            }

            override fun autoCheck(img: Img): String = autoState
            override fun readyAutoPoint(img: Img): Pair<Int, Int>? =
                if (autoState == "off") layout.ptR(Pair(642, 406)) else null

            override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? =
                if (battleAutoLooksOff(clock.t)) layout.ptR(Pair(845, 30)) else null

            override fun storyTeamHasEmpty(img: Img): Boolean = storyTeamEmpty
            override fun isEnergyPopup(img: Img): Boolean = this@FakeBattle.screen == BattleScreen.ENERGY_POPUP
            override fun energyPopup(img: Img): EnergyPopup = EnergyPopup(
                leifIcon = if (energyLayoutOk) 0.95 else 0.2,
                stoneIcon = if (energyLayoutOk) 0.95 else 0.2,
                leifBorder = if (leifSelected) 210.0 else 50.0,
                stoneBorder = if (leifSelected) 50.0 else 210.0,
            )

            override fun isConnectionError(img: Img): Boolean = this@FakeBattle.screen == BattleScreen.CONNECTION
            override fun skipPoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.SKIP) layout.ptR(Pair(916, 30)) else null

            override fun tapClosePoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.TAP_CLOSE) layout.ptC(Pair(480, 480)) else null

            override fun friendlyDir(img: Img): FriendlyDirHit? =
                if (this@FakeBattle.screen == BattleScreen.FRIENDLY_DIR) FriendlyDirHit("N", layout.ptC(Pair(95, 189)), true) else null

            override fun smallGray(img: Img): ShortArray {
                screenFrameCounter++
                val v = if (this@FakeBattle.screen == null) screenFrameCounter.toShort() else 10.toShort()
                return ShortArray(16) { v }
            }

            override fun stageTitleGray(img: Img): ShortArray =
                ShortArray(16) { (stageTitleId * 24).toShort() }

            override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double {
                if (a.isEmpty() || a.size != b.size) return 0.0
                var s = 0.0
                for (i in a.indices) s += abs(a[i] - b[i])
                return s / a.size
            }
        }

        val io = BotIO(
            frames = object : FrameSource {
                override val geometry: Geometry = Geometry(
                    captureW = baseW,
                    captureH = BattleLayout.PC_H,
                    captureScale = 1.0,
                    content = IntRect(0, 0, baseW, BattleLayout.PC_H),
                    mode = if (baseW == BattleLayout.PC_W) FrameMode.FULL_16_9 else FrameMode.WIDE,
                    baseW = baseW,
                    baseH = BattleLayout.PC_H,
                )
                override val panelRect: IntRect? get() = this@FakeBattle.panelRect
                override fun grab(): Img {
                    clock.t += grabMs
                    onTick?.invoke()
                    return stubImg()
                }
            },
            tapper = object : Tapper {
                override fun tap(x: Float, y: Float, durationMs: Long): TapResult {
                    val rec = TapRecord(x.toDouble(), y.toDouble(), durationMs, screen)
                    taps.add(rec)
                    val res = nextTapResult
                    if (res != TapResult.NOT_SENT) onTap?.invoke(rec)
                    return res
                }

                override fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult = TapResult.NOT_SENT
            },
            gate = object : ForegroundGate {
                override fun gameOnTop(): Boolean = gameOnTop
                override fun topPackage(): String = if (gameOnTop) "com.stove.epic7.google" else awayPackage
            },
            touch = object : TouchWatch {
                override fun active(): Boolean = lastTouchMs != null && clock.nowMs() - lastTouchMs!! < 1000L
                override fun lastUserTouchMs(): Long? = lastTouchMs
            },
            clock = clock,
            sleeper = object : Sleeper {
                override fun sleep(ms: Long) {
                    sleeps.add(ms)
                    clock.t += ms
                    onTick?.invoke()
                    onSleep?.invoke(ms)
                }
            },
            log = object : BotLog {
                override fun log(e: LogEvent) { logs.add(e) }
            },
            diag = object : DiagSink {
                override fun remember(img: Img) {}
                override fun save(img: Img?, tag: String): String {
                    diagTags.add(tag)
                    return "diag/$tag.jpg"
                }

                override fun dumpRecent(tag: String) {
                    diagTags.add("dump:$tag")
                }
            },
        )
    }

    @Test fun lossBeforeOrDuringGameWaitStopsWithoutImages() {
        for (immediate in listOf(true, false)) {
            val f = FakeBattle()
            f.gameOnTop = false
            if (immediate) f.awayPackage = ForegroundGate.NO_SERVICE
            f.onSleep = {
                check(f.sleeps.size < 10)
                f.awayPackage = ForegroundGate.NO_SERVICE
            }
            val bot = BattleBot(f.io, BattleSettings(runs = 2), vision = f.vision)
            assertEquals(StopReason.A11Y_DISCONNECTED, bot.run())
            assertEquals(if (immediate) 0 else 1, f.logs.count { it.key == "wait_battle_game" })
            assertEquals(1, f.logs.count { it.key == StopReason.A11Y_DISCONNECTED.key })
            assertTrue(f.taps.isEmpty() && f.diagTags.isEmpty())
        }
    }

    @Test
    fun repeatMode_completesRequestedRuns() {
        val f = FakeBattle(BattleScreen.READY)
        var battleTicks = 0
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> {
                    f.screen = null
                    battleTicks = 0
                }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                BattleScreen.TRY_AGAIN -> f.screen = BattleScreen.READY
                else -> {}
            }
        }
        f.onTick = {
            if (f.screen == null && ++battleTicks >= 3) {
                f.screen = BattleScreen.CLEAR
            }
        }
        val statsHistory = ArrayList<BattleStats>()
        val bot = BattleBot(f.io, BattleSettings(runs = 2), onStats = { statsHistory.add(it) }, vision = f.vision)
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertFalse(bot.failed)
        assertEquals(2, statsHistory.last().runs)
        assertEquals(0, statsHistory.last().leif)
    }

    @Test
    fun storyMode_advancesStagesAndFinishes() {
        val f = FakeBattle(BattleScreen.STAGE)
        var battleTicks = 0
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> {
                    if (tap.x < 100.0) {
                        if (f.stageCanAdvance) {
                            f.stageTitleId++
                        }
                    } else {
                        f.screen = BattleScreen.SUPPORTER
                    }
                }
                BattleScreen.SUPPORTER -> f.screen = BattleScreen.READY
                BattleScreen.READY -> {
                    f.screen = null
                    battleTicks = 0
                }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                BattleScreen.TRY_AGAIN -> {
                    assertTrue("Expected Leave tap on left, got x=${tap.x}", tap.x < 200.0)
                    f.screen = BattleScreen.STAGE
                }
                else -> {}
            }
        }
        f.onTick = {
            if (f.screen == null && ++battleTicks >= 2) f.screen = BattleScreen.CLEAR
        }
        val statsHistory = ArrayList<BattleStats>()
        val bot = BattleBot(f.io, BattleSettings(runs = 2, story = true), onStats = { statsHistory.add(it) }, vision = f.vision)
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(2, statsHistory.last().runs)
    }

    @Test
    fun storyMode_endOfChapterStopsDone() {
        val f = FakeBattle(BattleScreen.STAGE)
        f.stageCanAdvance = false
        var battleTicks = 0
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> {
                    if (tap.x > 500.0) f.screen = BattleScreen.READY
                }
                BattleScreen.READY -> {
                    f.screen = null
                    battleTicks = 0
                }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                BattleScreen.TRY_AGAIN -> f.screen = BattleScreen.STAGE
                else -> {}
            }
        }
        f.onTick = {
            if (f.screen == null && ++battleTicks >= 2) f.screen = BattleScreen.CLEAR
        }
        val bot = BattleBot(f.io, BattleSettings(runs = 5, story = true), vision = f.vision)
        assertEquals(StopReason.BATTLE_DONE, bot.run())
    }

    @Test
    fun defeat_stopsWithBattleFailed() {
        val f = FakeBattle(BattleScreen.READY)
        var battleTicks = 0
        f.onTap = { tap ->
            if (tap.state == BattleScreen.READY) {
                f.screen = null
                battleTicks = 0
            }
        }
        f.onTick = {
            if (f.screen == null && ++battleTicks >= 2) {
                f.screen = BattleScreen.TRY_AGAIN
            }
        }
        val bot = BattleBot(f.io, BattleSettings(runs = 3), vision = f.vision)
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_FAILED, reason)
        assertTrue(bot.failed)
        assertTrue("defeat" in f.diagTags)
    }

    @Test
    fun energyPopup_buysOnlyVerifiedLeifAndRespectsMaxLeif() {
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        f.leifSelected = false
        f.onTap = { tap ->
            if (tap.state == BattleScreen.ENERGY_POPUP) {
                when {
                    abs(tap.x - BattleLayout.PE_LEIF_OPTION.first) < 5 -> f.leifSelected = true
                    abs(tap.x - BattleLayout.PE_BUY.first) < 5 -> {
                        assertTrue("Buy tapped without Leif selected!", f.leifSelected)
                        f.screen = BattleScreen.READY
                    }
                    abs(tap.x - BattleLayout.PE_CANCEL.first) < 5 -> f.screen = BattleScreen.READY
                }
            } else if (tap.state == BattleScreen.READY) {
                f.screen = BattleScreen.ENERGY_POPUP
            }
        }
        val statsHistory = ArrayList<BattleStats>()
        val bot = BattleBot(
            f.io,
            BattleSettings(runs = 2, buyLeif = true, maxLeif = 1),
            onStats = { statsHistory.add(it) },
            vision = f.vision,
        )
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_ENERGY, reason)
        assertFalse(bot.failed)
        assertEquals(1, statsHistory.last().leif)
    }

    @Test
    fun unexpectedErrorIsPassedOnceAfterTheLogAndIntendedStopsAreNot() {
        for (error in listOf(IllegalStateException("boom"), BotError(StopReason.UNEXPECTED))) {
            val f = FakeBattle()
            var ticks = 0
            f.onTick = { if (++ticks == 5) throw error }
            val passed = ArrayList<Throwable>()
            val bot = BattleBot(f.io, BattleSettings(runs = 2), vision = f.vision, onError = {
                passed.add(it)
                assertEquals(StopReason.UNEXPECTED.key, f.logs.last().key)
                throw OutOfMemoryError()
            })
            assertEquals(StopReason.UNEXPECTED, bot.run())
            assertTrue(bot.failed)
            assertEquals(if (error is BotError) emptyList<Throwable>() else listOf(error), passed)
        }
    }

    @Test
    fun defaultsMatchPc() {
        val d = BattleSettings()
        assertEquals(10, d.runs)
        assertEquals(1, d.maxLeif)
        assertFalse(d.buyLeif)
    }

    @Test
    fun maxLeifZeroIsUnlimited() {
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        var popups = 1
        var ticks = 0
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.ENERGY_POPUP -> {
                    assertTrue("Cancel tapped with Max Leif 0", abs(tap.x - BattleLayout.PE_CANCEL.first) >= 5)
                    if (abs(tap.x - BattleLayout.PE_BUY.first) < 5) f.screen = BattleScreen.READY
                }
                BattleScreen.READY -> if (popups < 2) {
                    popups++
                    f.screen = BattleScreen.ENERGY_POPUP
                } else {
                    f.screen = null
                    ticks = 0
                }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f.onTick = { if (f.screen == null && ++ticks >= 3) f.screen = BattleScreen.CLEAR }
        var stats = BattleStats()
        val bot = BattleBot(
            f.io,
            BattleSettings(runs = 1, buyLeif = true, maxLeif = 0),
            onStats = { stats = it },
            vision = f.vision,
        )
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertFalse(bot.failed)
        assertEquals(2, popups)
        assertEquals(2, stats.leif)
        assertEquals(1, stats.runs)
    }

    @Test
    fun clampedKeepsZeroAndSavedValues() {
        assertEquals(0, BattleSettings(maxLeif = 0).clamped().maxLeif)
        assertEquals(3, BattleSettings(maxLeif = 3).clamped().maxLeif)
        assertEquals(0, BattleSettings(maxLeif = -1).clamped().maxLeif)
        assertEquals(1, BattleSettings(battleMinutes = 0).clamped().battleMinutes)
        assertEquals(0, BattleSettings(runs = -5).clamped().runs)
        assertEquals(0, BattleSettings(maxMinutes = -2).clamped().maxMinutes)
        val saved = BattleSettings(runs = 1, story = true, buyLeif = true, maxLeif = 4, maxMinutes = 30, battleMinutes = 7)
        assertEquals(saved, saved.clamped())
    }

    @Test
    fun stopDuringFinalEnergyCheckPreventsPurchase() {
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        lateinit var bot: BattleBot
        val vision = object : BattleVision by f.vision {
            var checks = 0
            override fun energyPopup(img: Img): EnergyPopup {
                if (++checks == 2) bot.stop()
                return f.vision.energyPopup(img)
            }
        }
        bot = BattleBot(f.io, BattleSettings(buyLeif = true), vision = vision)
        assertEquals(StopReason.USER, bot.run())
        assertTrue(f.taps.isEmpty())
    }

    @Test
    fun energyPopup_refusesInvalidLayout_neverBuysSkystone() {
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        f.energyLayoutOk = false
        f.leifSelected = false
        val bot = BattleBot(
            f.io,
            BattleSettings(runs = 1, buyLeif = true, maxLeif = 1),
            vision = f.vision,
        )
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_FAILED, reason)
        assertTrue(f.taps.none { abs(it.x - BattleLayout.PE_BUY.first) < 5 })
    }

    @Test
    fun autoOff_failsWhenAutoOnDisabled() {
        val f = FakeBattle(BattleScreen.READY)
        f.autoState = "off"
        val bot = BattleBot(f.io, BattleSettings(runs = 1, autoOn = false), vision = f.vision)
        assertEquals(StopReason.BATTLE_AUTO, bot.run())
        assertTrue(bot.failed)
    }

    private fun runWithAutoAnswers(vararg answers: String): Triple<StopReason, BattleStats, BattleBot> {
        val f = FakeBattle(BattleScreen.READY)
        var calls = 0
        val vision = object : BattleVision by f.vision {
            override fun autoCheck(img: Img): String = answers[minOf(calls++, answers.size - 1)]
        }
        var ticks = 0
        f.onTick = { if (f.screen == null && ++ticks >= 3) f.screen = BattleScreen.CLEAR }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        var stats = BattleStats()
        val bot = BattleBot(f.io, BattleSettings(runs = 1, autoOn = false), onStats = { stats = it }, vision = vision)
        val reason = bot.run()
        assertTrue("autoCheck calls: $calls", calls > answers.size - 1)
        return Triple(reason, stats, bot)
    }

    @Test
    fun autoOff_fadeInRecovers_doesNotFail() {
        val (reason, stats, bot) = runWithAutoAnswers("off", "no_supporter")
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(1, stats.runs)
        assertFalse(bot.failed)
    }

    @Test
    fun autoOff_fadeInOnLaterReady_doesNotFail() {
        val (reason, stats, bot) = runWithAutoAnswers("on", "off", "on")
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(1, stats.runs)
        assertFalse(bot.failed)
    }

    @Test
    fun stop_finishesCurrentBattle_stopNow_stopsImmediately() {
        val f1 = FakeBattle(BattleScreen.READY)
        lateinit var bot1: BattleBot
        var ticks1 = 0
        f1.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> {
                    f1.screen = null
                    bot1.stop()
                }
                BattleScreen.CLEAR -> f1.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f1.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f1.onTick = {
            if (f1.screen == null && ++ticks1 >= 2) f1.screen = BattleScreen.CLEAR
        }
        var stats1 = BattleStats()
        bot1 = BattleBot(f1.io, BattleSettings(runs = 5), onStats = { stats1 = it }, vision = f1.vision)
        assertEquals(StopReason.USER, bot1.run())
        assertEquals(1, stats1.runs)

        val f2 = FakeBattle(BattleScreen.READY)
        lateinit var bot2: BattleBot
        f2.onTap = { tap ->
            if (tap.state == BattleScreen.READY) {
                f2.screen = null
                bot2.stopNow()
            }
        }
        var stats2 = BattleStats()
        bot2 = BattleBot(f2.io, BattleSettings(runs = 5), onStats = { stats2 = it }, vision = f2.vision)
        assertEquals(StopReason.USER, bot2.run())
        assertEquals(0, stats2.runs)
    }

    @Test
    fun panelCollision_refusesTapWithTapFailed() {
        val f = FakeBattle(BattleScreen.READY)
        f.panelRect = IntRect(800, 460, 100, 80)
        val bot = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision)
        assertEquals(StopReason.TAP_FAILED, bot.run())
        assertTrue(f.taps.isEmpty())
    }

    @Test
    fun battleTimeout_stopsWithBattleTimeout() {
        val f = FakeBattle(BattleScreen.READY)
        f.onTap = { tap ->
            if (tap.state == BattleScreen.READY) f.screen = null
        }
        val bot = BattleBot(f.io, BattleSettings(runs = 1, battleMinutes = 1), vision = f.vision)
        assertEquals(StopReason.BATTLE_TIMEOUT, bot.run())
        assertTrue(bot.failed)
    }

    private fun oneBattle(battleMs: Long, minutes: Int = 10): Pair<FakeBattle, () -> StopReason> {
        val f = FakeBattle(BattleScreen.READY)
        f.grabMs = 20L
        var startedAt = Long.MAX_VALUE
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> { f.screen = null; startedAt = f.clock.t }
                null -> f.battleAutoOff = false
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f.onTick = {
            if (f.screen == null && f.clock.t - startedAt >= battleMs) f.screen = BattleScreen.CLEAR
        }
        val settings = BattleSettings(runs = 1, autoOn = true, battleMinutes = minutes)
        return f to { BattleBot(f.io, settings, vision = f.vision, random = Random(1)).run() }
    }

    @Test
    fun turningBattleAutoIcon_isNeverTapped() {
        for (phase in 0L until 450L step 15L) {
            val (f, play) = oneBattle(battleMs = 400_000L)
            f.battleAutoLooksOff = { (it + phase) % 450L < 200L }
            assertEquals(StopReason.BATTLE_DONE, play())
            assertTrue("phase $phase: ${f.taps}", f.taps.none { it.state == null })
        }
    }

    @Test
    fun battleAuto_turnedOnByThePlayerDuringTheLooks_isNotTappedOff() {
        for (afterMs in 0L..3_000L step 20L) {
            val (f, play) = oneBattle(battleMs = 20_000L)
            var firstLook: Long? = null
            var turnedOnAt: Long? = null
            f.battleAutoOff = true
            f.battleAutoLooksOff = { t ->
                val first = firstLook ?: t.also { firstLook = it }
                if (turnedOnAt == null && f.battleAutoOff && t - first >= afterMs) {
                    turnedOnAt = t
                    f.lastTouchMs = t
                }
                turnedOnAt?.let { (t - it) % 450L < 200L } ?: f.battleAutoOff
            }
            assertEquals(StopReason.BATTLE_DONE, play())
            val taps = f.taps.count { it.state == null }
            assertTrue("$afterMs ms: $taps", taps == if (turnedOnAt == null) 1 else 0)
        }
    }

    @Test
    fun battleAuto_isTappedOnlyAfterItStayedOffForAWhile() {
        val (f, play) = oneBattle(battleMs = 20_000L)
        val looks = ArrayList<Long>()
        f.battleAutoOff = true
        f.battleAutoLooksOff = { t -> f.battleAutoOff.also { if (it) looks.add(t) } }
        assertEquals(StopReason.BATTLE_DONE, play())
        assertEquals(1, f.taps.count { it.state == null })
        assertTrue("$looks", looks[1] - looks[0] >= 1_200L)
        val unbroken = looks.zipWithNext().takeLastWhile { (a, b) -> b - a <= 170L }
        assertTrue("$looks", unbroken.size >= 5 && unbroken.last().second - unbroken.first().first >= 600L)
    }

    @Test
    fun battleAuto_turnedOffByThePlayer_comesBackWithin15Seconds() {
        val waits = (5_000L..15_000L step 500L).map { offAfterMs ->
            val (f, play) = oneBattle(battleMs = 40_000L)
            var offAt = Long.MAX_VALUE
            var tappedAt = 0L
            val tap = f.onTap
            f.onTap = {
                if (it.state == BattleScreen.READY) offAt = f.clock.t + offAfterMs
                if (it.state == null) tappedAt = f.clock.t
                tap?.invoke(it)
            }
            val battle = f.onTick
            f.onTick = {
                if (tappedAt == 0L && f.clock.t >= offAt) f.battleAutoOff = true
                battle?.invoke()
            }
            assertEquals(StopReason.BATTLE_DONE, play())
            assertEquals(1, f.taps.count { it.state == null })
            tappedAt - offAt
        }
        assertTrue("$waits", waits.max() in 9_000L..15_000L)
    }

    @Test
    fun awayDuringTheLooksAtBattleAuto_isNotCountedAsBattleTime() {
        val (f, play) = oneBattle(battleMs = 200_000L, minutes = 1)
        var looks = 0
        var backAt = Long.MAX_VALUE
        f.battleAutoLooksOff = { t ->
            if (++looks == 4) {
                f.gameOnTop = false
                backAt = t + 185_000L
            }
            looks <= 4
        }
        val battle = f.onTick
        f.onTick = {
            if (f.clock.t >= backAt) f.gameOnTop = true
            battle?.invoke()
        }
        assertEquals(StopReason.BATTLE_DONE, play())
        assertTrue("$looks", looks > 4)
    }

    @Test
    fun waitFor_napSubtractsGrabTime_timeoutUnchanged() {
        for ((grabMs, nap) in listOf(0L to 100L, 40L to 60L, 150L to null)) {
            val f = FakeBattle(BattleScreen.READY)
            f.autoState = "off"
            f.grabMs = grabMs
            val bot = BattleBot(f.io, BattleSettings(runs = 1, autoOn = false), vision = f.vision)
            val t0 = f.clock.t
            assertEquals(StopReason.BATTLE_AUTO, bot.run())
            val spent = f.clock.t - t0
            if (nap == null) assertTrue("grab $grabMs: ${f.sleeps}", f.sleeps.isEmpty())
            else assertTrue("grab $grabMs: ${f.sleeps}", f.sleeps.isNotEmpty() && f.sleeps.all { it == nap })
            assertTrue("grab $grabMs: $spent ms", spent >= BattleBot.AUTO_CONFIRM && spent <= BattleBot.AUTO_CONFIRM + 600)
        }
    }

    @Test
    fun inBattleSleep_usesBattleSleepInWaitSlices_andStopNowInterrupts() {
        val f1 = FakeBattle(BattleScreen.READY)
        var ticks = 0
        f1.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> { f1.screen = null; ticks = 0; f1.sleeps.clear() }
                BattleScreen.CLEAR -> f1.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f1.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f1.onTick = {
            if (f1.screen == null && ++ticks >= 2) f1.screen = BattleScreen.CLEAR
        }
        val bot1 = BattleBot(f1.io, BattleSettings(runs = 1), vision = f1.vision)
        assertEquals(StopReason.BATTLE_DONE, bot1.run())
        val expectedSlices = (BattleBot.BATTLE_SLEEP / BattleBot.WAIT_SLICE).toInt()
        assertEquals(800L, BattleBot.BATTLE_SLEEP)
        val battleSleeps = f1.sleeps.dropWhile { it != BattleBot.WAIT_SLICE }
        assertTrue("Expected $expectedSlices wait slices during battle, got $battleSleeps", battleSleeps.size >= expectedSlices)
        assertTrue("Expected WAIT_SLICE chunks, got ${battleSleeps.take(expectedSlices)}",
            battleSleeps.take(expectedSlices).all { it == BattleBot.WAIT_SLICE })

        val f2 = FakeBattle(BattleScreen.READY)
        lateinit var bot2: BattleBot
        var inBattleSleeps = 0
        f2.onTap = { tap ->
            if (tap.state == BattleScreen.READY) {
                f2.screen = null
                f2.sleeps.clear()
            }
        }
        f2.onSleep = { ms ->
            if (f2.screen == null && ms == BattleBot.WAIT_SLICE && ++inBattleSleeps == 2) bot2.stopNow()
        }
        bot2 = BattleBot(f2.io, BattleSettings(runs = 1), vision = f2.vision)
        assertEquals(StopReason.USER, bot2.run())
        assertEquals(2, inBattleSleeps)
        assertEquals(listOf(BattleBot.WAIT_SLICE, BattleBot.WAIT_SLICE), f2.sleeps.filter { it == BattleBot.WAIT_SLICE })

        val f3 = FakeBattle(BattleScreen.READY)
        var battleStartMs = Long.MAX_VALUE
        f3.battleAutoOff = true
        f3.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> { f3.screen = null; battleStartMs = f3.clock.t }
                null -> if (abs(tap.x - 845.0) < 10.0) f3.battleAutoOff = false
                BattleScreen.CLEAR -> f3.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f3.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f3.onTick = {
            if (f3.screen == null && f3.clock.t - battleStartMs >= 5_000L) f3.screen = BattleScreen.CLEAR
        }
        val bot3 = BattleBot(f3.io, BattleSettings(runs = 1, autoOn = true), vision = f3.vision)
        assertEquals(StopReason.BATTLE_DONE, bot3.run())
        assertTrue("Expected in-battle AUTO tap, got ${f3.taps}", f3.taps.any { it.state == null && abs(it.x - 845.0) < 10.0 })
    }

    @Test
    fun wideAnchoredLayout_shiftsLeftCenterRightProperly() {
        val wide = BattleLayout.forWidth(1200)
        assertEquals(8, wide.dxL)
        assertEquals(120, wide.dxC)
        assertEquals(232, wide.dxR)
        assertEquals(Pair(89, 495), wide.ptL(BattleLayout.LEAVE_BTN))
        assertEquals(Pair(520, 413), wide.ptC(BattleLayout.PE_CANCEL))
        assertEquals(Pair(1077, 495), wide.ptR(BattleLayout.START_BTN))
    }
}
