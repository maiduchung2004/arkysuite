package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.FakeClock
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.LongPress
import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.spinning
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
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
        /** Start was the last known screen, so an unknown picture is the battle. */
        private var isInBattle = false
        var screen: BattleScreen? = initialScreen
            set(value) {
                if (value == null) isInBattle = isInBattle || field == BattleScreen.READY || field == BattleScreen.STORY_TEAM
                else if (value !in listOf(BattleScreen.COVERED, BattleScreen.CONNECTION)) isInBattle = false
                field = value
            }
        /** Chat and Pause in sight; null: as in the game, only while it fights. */
        var hud: Boolean? = null
        var isNpcLit = false
        /** Height of the "▼" in the next picture; null: none. */
        var arrow: () -> Int? = { null }
        var lineOfTalk = 0
        var gameOnTop = true
        var awayPackage = "com.android.launcher"
        var lastTouchMs: Long? = null
        var panelRect: IntRect? = null
        var isMessageGoneBeforeTap = false
        var nextTapResult: TapResult = TapResult.COMPLETED
        var battleAutoOff = false
        var battleAutoLooksOff: (Long) -> Boolean = { battleAutoOff }
        var storyTeamEmpty = false
        var energyLayoutOk = true
        var leifSelected = true
        var leifOwned = 0
        var battleStep = 1
        var asksToSkip = true
        var hint = 0.0
        var ring = 0.0
        var isBlack = false
        var isFingerDown = false
        /** The player touches the screen during a hold: the system cancels the press and the touch watch sees nothing. */
        var isTouched = false
        /** How long each hold kept the finger down. */
        val holds = ArrayList<Long>()
        /** Gets how long the finger has been down. */
        var onHold: ((Long) -> Unit)? = null
        var stageTitleId = 1
        var stageCanAdvance = true
        var stageClearedScore = 0.9
        var stageBelowScore = 0.0
        var screenFrameCounter = 0
        var grabMs = 0L
        var isFrozen = false
        private var lastPicture: Img? = null
        var lookMs = 0L
        var pictures = 0
        val sleeps = ArrayList<Long>()

        val taps = ArrayList<TapRecord>()
        val logs = ArrayList<LogEvent>()
        val diagTags = ArrayList<String>()
        var onTick: (() -> Unit)? = null
        var onSleep: ((Long) -> Unit)? = null
        var onTap: ((TapRecord) -> Unit)? = null

        private fun stubImg(): Img = Img(baseW, BattleLayout.PC_H, 3, ByteArray(baseW * BattleLayout.PC_H * 3))

        val vision = object : BattleVision {
            override fun screen(img: Img): BattleScreen? {
                clock.t += lookMs
                return this@FakeBattle.screen
            }

            override fun isScreen(img: Img, state: BattleScreen): Boolean = screen(img) == state

            override fun gameVisible(img: Img): Boolean = this@FakeBattle.screen in BattleScreen.SURE_SCREENS
            override fun readyState(img: Img): String? = when (this@FakeBattle.screen) {
                BattleScreen.READY, BattleScreen.STORY_TEAM -> "ready"
                BattleScreen.COVERED -> "covered"
                else -> null
            }

            override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? =
                if (battleAutoLooksOff(clock.t)) layout.ptR(Pair(845, 30)) else null

            override fun storyTeamHasEmpty(img: Img): Boolean = storyTeamEmpty
            override fun energyPopupState(img: Img): BattleScreen? =
                this@FakeBattle.screen.takeIf { it == BattleScreen.ENERGY_POPUP || it == BattleScreen.COVERED }

            override fun ownedLeif(img: Img): ShortArray = ShortArray(16) { (leifOwned * 100).toShort() }

            override fun energyPopup(img: Img): EnergyPopup = EnergyPopup(
                leifIcon = if (energyLayoutOk) 0.95 else 0.2,
                stoneIcon = if (energyLayoutOk) 0.95 else 0.2,
                leifBorder = if (leifSelected) 210.0 else 50.0,
                stoneBorder = if (leifSelected) 50.0 else 210.0,
            )

            override fun isConnectionError(img: Img): Boolean =
                this@FakeBattle.screen == BattleScreen.CONNECTION && !isMessageGoneBeforeTap
            override fun asksToSkip(img: Img): Boolean = asksToSkip
            override fun cutsceneMarks(img: Img): CutsceneMarks = CutsceneMarks(hint, ring)
            override fun skipPoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.SKIP) layout.ptR(Pair(916, 30)) else null

            override fun skipTutorialPoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.SKIP_TUTORIAL) layout.ptR(Pair(871, 25)) else null

            override fun quickMenuClosePoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.QUICK_MENU) layout.ptR(Pair(930, 24)) else null

            override fun tapClosePoint(img: Img): Pair<Int, Int>? =
                if (this@FakeBattle.screen == BattleScreen.TAP_CLOSE) layout.ptC(Pair(480, 480)) else null

            override fun friendlyDir(img: Img): FriendlyDirHit? =
                if (this@FakeBattle.screen == BattleScreen.FRIENDLY_DIR) FriendlyDirHit("N", layout.ptC(Pair(95, 189)), true) else null

            override fun npcBubble(img: Img): Pair<Int, Int>? = layout.ptC(NPC).takeIf { isNpcLit }
            override fun talkArrow(img: Img): Int? = this@FakeBattle.arrow()
            override fun talkLine(img: Img): BooleanArray = BooleanArray(200) { it / 100 == lineOfTalk % 2 }
            override fun battleHud(img: Img): Boolean = hud ?: (this@FakeBattle.screen == null && isInBattle)

            override fun smallGray(img: Img): ShortArray {
                screenFrameCounter++
                val v = if (this@FakeBattle.screen == null) (screenFrameCounter * battleStep).toShort() else 10.toShort()
                return ShortArray(16) { v }
            }

            override fun stageTitleGray(img: Img): ShortArray =
                ShortArray(16) { (stageTitleId * 24).toShort() }

            override fun stageClearedScore(img: Img): Double = stageClearedScore

            override fun stageBelowScore(img: Img): Double = stageBelowScore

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
                override fun grab(): Img? {
                    pictures++
                    clock.t += grabMs
                    onTick?.invoke()
                    if (isBlack) return null
                    return (lastPicture.takeIf { isFrozen } ?: stubImg()).also { lastPicture = it }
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

                override fun hold(x: Float, y: Float, durationMs: Long, over: () -> Boolean): TapResult {
                    assertEquals(layout.ptC(BattleLayout.CUTSCENE_PRESS), Pair(x.toInt(), y.toInt()))
                    val since = clock.t
                    try {
                        return LongPress.run(clock, durationMs, over) { ms, stays ->
                            clock.t += ms
                            isFingerDown = stays
                            if (stays) onHold?.invoke(clock.t - since)
                            if (isTouched) TapResult.CANCELLED else TapResult.COMPLETED
                        }.also { isTouched = false }
                    } finally {
                        holds.add(clock.t - since)
                    }
                }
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
                BattleScreen.STAGE -> f.screen = BattleScreen.SUPPORTER
                BattleScreen.SUPPORTER -> f.screen = BattleScreen.READY
                BattleScreen.READY -> {
                    f.screen = null
                    battleTicks = 0
                }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                BattleScreen.TRY_AGAIN -> {
                    assertTrue("Expected Leave tap on left, got x=${tap.x}", tap.x < 200.0)
                    if (f.stageCanAdvance) f.stageTitleId++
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
        assertEquals(5, f.taps.count { it.state == BattleScreen.READY })
        assertTrue(f.traces().any { "chapter_end=yes" in it })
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
    fun ready_isStartedWithOneTapWhateverAutoOnSays() {
        for (autoOn in listOf(false, true)) {
            val f = FakeBattle(BattleScreen.READY)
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
            val bot = BattleBot(f.io, BattleSettings(runs = 1, autoOn = autoOn), onStats = { stats = it }, vision = f.vision)
            assertEquals("autoOn $autoOn", StopReason.BATTLE_DONE, bot.run())
            assertFalse(bot.failed)
            assertEquals(1, stats.runs)
            val tap = f.taps.single { it.state == BattleScreen.READY }
            val start = f.layout.ptR(BattleLayout.START_BTN)
            assertTrue("autoOn $autoOn: $tap", abs(tap.x - start.first) <= BattleLayout.TAP_OFFSET.first + 1 &&
                abs(tap.y - start.second) <= BattleLayout.TAP_OFFSET.second + 1)
        }
    }

    @Test
    fun readyThatNeverLeaves_failsAsStuckAndTapsOnlyStart() {
        for (autoOn in listOf(false, true)) {
            val f = FakeBattle(BattleScreen.READY)
            val bot = BattleBot(f.io, BattleSettings(runs = 1, autoOn = autoOn), vision = f.vision)
            assertEquals("autoOn $autoOn", StopReason.BATTLE_FAILED, bot.run())
            assertTrue("${f.diagTags}", "stuck_ready" in f.diagTags)
            val start = f.layout.ptR(BattleLayout.START_BTN)
            assertEquals(RunWaits.TAPS, f.taps.size)
            assertTrue("${f.taps}", f.taps.all {
                abs(it.x - start.first) <= BattleLayout.TAP_OFFSET.first + 1 &&
                    abs(it.y - start.second) <= BattleLayout.TAP_OFFSET.second + 1
            })
        }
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
            val f = FakeBattle(BattleScreen.ENERGY_POPUP)
            f.grabMs = grabMs
            var tappedAt = 0L
            f.onTap = {
                tappedAt = f.clock.t
                f.sleeps.clear()
            }
            val bot = BattleBot(f.io, BattleSettings(runs = 1, buyLeif = false), vision = f.vision)
            assertEquals(StopReason.BATTLE_ENERGY, bot.run())
            assertEquals(RunWaits.TAPS, f.taps.size)
            val spent = f.clock.t - tappedAt
            if (nap == null) assertTrue("grab $grabMs: ${f.sleeps}", f.sleeps.isEmpty())
            else assertTrue("grab $grabMs: ${f.sleeps}", f.sleeps.isNotEmpty() && f.sleeps.all { it == nap })
            assertTrue("grab $grabMs: $spent ms", spent >= RunWaits.ANSWER_WAIT && spent <= RunWaits.ANSWER_WAIT + 600L)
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
        val expectedSlices = (BattleBot.BATTLE_SLEEP / RunWaits.WAIT_SLICE).toInt()
        assertEquals(800L, BattleBot.BATTLE_SLEEP)
        val battleSleeps = f1.sleeps.dropWhile { it != RunWaits.WAIT_SLICE }
        assertTrue("Expected $expectedSlices wait slices during battle, got $battleSleeps", battleSleeps.size >= expectedSlices)
        assertTrue("Expected WAIT_SLICE chunks, got ${battleSleeps.take(expectedSlices)}",
            battleSleeps.take(expectedSlices).all { it == RunWaits.WAIT_SLICE })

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
            if (f2.screen == null && ms == RunWaits.WAIT_SLICE && ++inBattleSleeps == 2) bot2.stopNow()
        }
        bot2 = BattleBot(f2.io, BattleSettings(runs = 1), vision = f2.vision)
        assertEquals(StopReason.USER, bot2.run())
        assertEquals(2, inBattleSleeps)
        assertEquals(listOf(RunWaits.WAIT_SLICE, RunWaits.WAIT_SLICE), f2.sleeps.filter { it == RunWaits.WAIT_SLICE })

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
    fun lookTimes_countEachPictureOnce_battleApartFromTheRest() {
        val times = LookTimes()
        fun picture() = Img(1, 1, 1, ByteArray(1))
        assertEquals("looks in battle 0; other 0", times.summary())
        val seenTwice = picture()
        times.add(seenTwice, true, 4, 30)
        times.add(seenTwice, true, 4, 10)
        times.add(picture(), true, 8, 20)
        times.add(picture(), false, 3, 5)
        assertEquals(
            "looks in battle 2, grab avg 6.0 max 8 ms, look avg 30.0 max 40 ms; other 1, grab avg 3.0 max 3 ms, look avg 5.0 max 5 ms",
            times.summary(),
        )
    }

    @Test
    fun run_tracesTheTimeOfEachNewScreenAndOneSummaryBeforeTheReason() {
        val (f, play) = oneBattle(battleMs = 20_000L)
        f.lookMs = 7L
        assertEquals(StopReason.BATTLE_DONE, play())
        val traces = f.logs.filter { it.key == "trace" }.map { it.args.first() }
        assertTrue("$traces", traces.any { it.startsWith("screen ready ") && it.endsWith("(grab 20 ms, look 7 ms)") } &&
            traces.any { it.startsWith("screen unknown ") && it.endsWith(" ms after Start") })
        val summary = traces.single { it.startsWith("looks in battle ") }
        assertTrue(summary, Regex("""looks in battle [1-9]\d*, grab avg 20\.0 max 20 ms, .*; other [1-9]\d*, grab avg 20\.0 .*""").matches(summary))
        assertEquals(listOf("trace", StopReason.BATTLE_DONE.key), f.logs.takeLast(2).map { it.key })
    }

    private fun FakeBattle.traces() = logs.filter { it.level == Level.TRACE }.map { it.args.single() }

    @Test
    fun aFailureStopSaysWhatWasTappedAndWhy() {
        val f = FakeBattle(BattleScreen.READY)
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        val lines = f.traces()
        assertEquals("$lines", (1..3).map { "no answer to Start in 2.5 s, try $it/3, picture still for 0.0 s" }, lines.filter { it.startsWith("no answer to ") })
        assertEquals("$lines", 3, lines.count { it.startsWith("tap Start ") })
        val stop = lines.single { it.startsWith("stop ") }
        assertTrue(stop, stop.startsWith("stop code=${StopReason.BATTLE_FAILED.key} screen=ready last tap=Start ") && "in battle=false cause=stuck_ready" in stop)
    }

    @Test
    fun aTapThatIsHeldBackSaysSo() {
        val f = FakeBattle(BattleScreen.READY)
        f.onTick = { if (f.pictures == 4) f.screen = BattleScreen.CONNECTION }
        f.onSleep = { if (f.sleeps.size > 40) f.gameOnTop = false; if (!f.gameOnTop) f.awayPackage = ForegroundGate.NO_SERVICE }
        BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
        assertTrue("${f.traces()}", f.traces().any { it == "tap Start held back: the last picture does not allow it" })
    }

    @Test
    fun aPictureThatStandsStillIsSaidWithTheMissingAnswer() {
        val f = FakeBattle(BattleScreen.READY)
        f.onTap = { f.isFrozen = true }
        BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
        val still = f.traces().filter { it.startsWith("no answer to Start ") }.map { it.substringAfter("still for ").substringBefore(" s").toDouble() }
        assertEquals("$still", 3, still.size)
        for ((n, seconds) in still.withIndex()) assertTrue("$still", seconds >= (RunWaits.ANSWER_WAIT / 1000.0 - 0.1) * (n + 1))
    }

    @Test
    fun aClearTapThatWasHeldBackHasNoMissingAnswer() {
        var heldBack = 0
        for (goneAt in 1..20) {
            val f = FakeBattle(BattleScreen.READY)
            var looks = 0
            f.onTap = { if (it.state == BattleScreen.READY) f.screen = BattleScreen.CLEAR }
            f.onTick = {
                if (f.screen == null) f.screen = BattleScreen.CLEAR
                else if (f.screen == BattleScreen.CLEAR && ++looks == goneAt) f.screen = null
            }
            BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
            val lines = f.traces()
            if ("tap Clear held back: the last picture does not allow it" in lines) heldBack++
            val unanswered = lines.indexOfFirst { it.startsWith("no answer to Clear ") }
            assertTrue("$goneAt $lines", lines.indexOfFirst { it.startsWith("tap Clear (") } in 0 until unanswered)
        }
        assertTrue("$heldBack", heldBack > 0)
    }

    @Test
    fun aBuyThatIsNotRepeatedBecauseOfStopSaysSo() {
        val f = FakeBattle(BattleScreen.READY)
        val bot = BattleBot(f.io, BattleSettings(runs = 1, buyLeif = true), vision = f.vision)
        f.onTap = { if (it.state == BattleScreen.READY) f.screen = BattleScreen.ENERGY_POPUP }
        f.onTick = { if (f.traces().any { it.startsWith("no answer to Buy ") }) bot.stop() }
        bot.run()
        assertEquals("${f.traces()}", 1, f.traces().count { it.startsWith("tap Buy (") })
        assertTrue("${f.traces()}", "tap Buy held back: stop asked or time is up" in f.traces())
    }

    @Test
    fun routineLinesAreSteps() {
        val f = popups(2)
        BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
        assertEquals(setOf(Level.STEP), f.logs.filter { it.key == "log_battle_popup_closed" }.map { it.level }.toSet())
    }

    private fun popups(count: Int): FakeBattle {
        val f = FakeBattle(BattleScreen.TAP_CLOSE)
        var left = count
        f.onTap = { tap -> if (tap.state == BattleScreen.TAP_CLOSE && --left == 0) f.screen = BattleScreen.TRY_AGAIN }
        return f
    }

    private val shortRun = BattleSettings(runs = 1, maxMinutes = 1)

    @Test
    fun rewardPopup_isTappedWhereThePictureBeforeTheTapShowsIt() {
        val f = popups(1)
        val places = ArrayList<Int>()
        val vision = object : BattleVision by f.vision {
            override fun tapClosePoint(img: Img): Pair<Int, Int>? =
                f.vision.tapClosePoint(img)?.let { Pair(it.first, 100 + f.pictures) }
        }
        val tapped = f.onTap
        f.onTap = {
            places.add(100 + f.pictures)
            tapped?.invoke(it)
        }
        BattleBot(f.io, shortRun, vision = vision).run()
        assertEquals(places.first().toDouble(), f.taps.first { it.state == BattleScreen.TAP_CLOSE }.y, 0.6)
    }

    @Test
    fun rewardPopup_isLoggedOnce_andOnlyWhenItHasClosed() {
        val f = popups(1)
        BattleBot(f.io, shortRun, vision = f.vision).run()
        assertEquals(1, f.taps.count { it.state == BattleScreen.TAP_CLOSE })
        assertEquals(1, f.logs.count { it.key == "log_battle_popup_closed" })

        val refused = popups(1)
        refused.nextTapResult = TapResult.NOT_SENT
        assertEquals(StopReason.TAP_FAILED, BattleBot(refused.io, vision = refused.vision).run())
        assertEquals(0, refused.logs.count { it.key == "log_battle_popup_closed" })

        val gone = popups(1)
        gone.onSleep = { gone.screen = BattleScreen.TRY_AGAIN }
        BattleBot(gone.io, shortRun, vision = gone.vision).run()
        assertEquals(0, gone.logs.count { it.key == "log_battle_popup_closed" })
        assertTrue(gone.taps.none { it.state == BattleScreen.TAP_CLOSE })
    }

    @Test
    fun rewardPopupThatStays_failsAfterThreeTaps() {
        val f = popups(Int.MAX_VALUE)
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, vision = f.vision).run())
        assertEquals(RunWaits.TAPS, f.taps.size)
        assertEquals(0, f.logs.count { it.key == "log_battle_popup_closed" })
        assertTrue("${f.diagTags}", "popup_stuck" in f.diagTags)
    }

    @Test
    fun rewardPopup_isTappedOnlyAfterTheFingerIsAway() {
        val f = popups(1)
        val touchedAt = f.clock.t
        f.lastTouchMs = touchedAt
        var tappedAt = 0L
        val tapped = f.onTap
        f.onTap = {
            if (tappedAt == 0L) tappedAt = f.clock.t
            tapped?.invoke(it)
        }
        BattleBot(f.io, shortRun, vision = f.vision).run()
        assertEquals(1, f.logs.count { it.key == "wait_touch" })
        assertTrue(tappedAt - touchedAt >= RunWaits.POINTER_STILL)
    }

    private fun teamLooks(looks: String): FakeBattle {
        val f = FakeBattle(BattleScreen.STORY_TEAM)
        lateinit var bot: BattleBot
        val look = { looks.getOrElse(f.pictures - 3) { 'f' } }
        val vision = object : BattleVision by f.vision {
            override fun storyTeamHasEmpty(img: Img): Boolean = look() == 'e'
            override fun readyState(img: Img): String? = if (look() == 'd') "covered" else "ready"
        }
        f.onTap = { bot.stopNow() }
        f.onSleep = { if (f.logs.any { it.key == "log_battle_story_team_wait" }) bot.stopNow() }
        bot = BattleBot(f.io, BattleSettings(runs = 1, story = true), vision = vision)
        assertEquals(StopReason.USER, bot.run())
        return f
    }

    @Test
    fun storyTeam_startsOnTwoFullLooksInARow_andWaitsAtOnceForAnEmptySlot() {
        for (looks in listOf("ff", "dff", "fdff", "ddff")) {
            val f = teamLooks(looks)
            assertEquals(looks, 1, f.taps.size)
            assertEquals(looks, 0, f.logs.count { it.key == "log_battle_story_team_wait" })
            assertEquals(looks, (looks.length - 1) * 250L + BattleBot.SETTLE_DEFAULT, f.sleeps.sum())
        }
        for (looks in listOf("e", "fe", "de", "dfe", "ddd", "fdd", "dfd", "ddfd", "fdfd")) {
            val f = teamLooks(looks)
            assertTrue("$looks: ${f.taps}", f.taps.isEmpty())
            assertEquals(looks, 1, f.logs.count { it.key == "log_battle_story_team_wait" })
            val waitedAt = f.sleeps.sum() - 100L
            assertEquals(looks, (looks.length - 1) * 250L, waitedAt)
        }
    }

    @Test
    fun storyTeam_filledByThePlayer_isNeverStartedByTheTool() {
        for (isStartedByThePlayer in listOf(false, true)) {
            val f = FakeBattle(BattleScreen.STORY_TEAM)
            lateinit var bot: BattleBot
            f.storyTeamEmpty = true
            var waitsSince: Long? = null
            f.onSleep = {
                if (waitsSince == null && f.logs.any { it.key == "log_battle_story_team_wait" }) waitsSince = f.clock.t
                val waited = waitsSince?.let { f.clock.t - it } ?: 0L
                if (waited > 1_000L) f.storyTeamEmpty = false
                if (waited > 6_000L) if (isStartedByThePlayer) f.screen = null else bot.stopNow()
                if (waited > 12_000L) bot.stopNow()
            }
            bot = BattleBot(f.io, BattleSettings(runs = 1, story = true), vision = f.vision)
            assertEquals(StopReason.USER, bot.run())
            assertTrue("${f.taps}", f.taps.isEmpty())
            assertEquals(1, f.logs.count { it.key == "log_battle_story_team_wait" })
            assertEquals(if (isStartedByThePlayer) 1 else 0, f.logs.count { it.key == "log_battle_story_team_resumed" })
        }
    }

    @Test
    fun storyTeam_thatLeavesBetweenTheLooks_isNotTapped() {
        val f = FakeBattle(BattleScreen.STORY_TEAM)
        f.storyTeamEmpty = true
        f.onSleep = { f.screen = BattleScreen.TRY_AGAIN }
        BattleBot(f.io, shortRun.copy(story = true), vision = f.vision).run()
        assertEquals(1, f.logs.count { it.key == "log_battle_story_team_wait" })
        assertEquals(1, f.logs.count { it.key == "log_battle_story_team_resumed" })
        assertTrue(f.taps.none { it.state == BattleScreen.STORY_TEAM })
    }

    private fun stageAfterAWin(title: (Int) -> Int?): FakeBattle {
        val f = FakeBattle(BattleScreen.STAGE)
        lateinit var bot: BattleBot
        var ticks = 0
        var readings = 0
        var isWon = false
        val vision = object : BattleVision by f.vision {
            override fun stageTitleGray(img: Img): ShortArray {
                if (isWon) title(++readings)?.let { f.stageTitleId = it }
                return f.vision.stageTitleGray(img)
            }
        }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> if (isWon) bot.stopNow() else f.screen = BattleScreen.READY
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> { isWon = true; f.screen = BattleScreen.STAGE }
                else -> {}
            }
        }
        f.onTick = { if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR }
        bot = BattleBot(f.io, BattleSettings(runs = 2, story = true), vision = vision)
        assertEquals(StopReason.USER, bot.run())
        return f
    }

    @Test
    fun stage_stopsWhenTitleDoesNotChangeAfterWin() {
        val f = FakeBattle(BattleScreen.STAGE)
        var ticks = 0
        var won = false
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> f.screen = BattleScreen.READY
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> { won = true; f.screen = BattleScreen.STAGE }
                else -> {}
            }
        }
        f.onTick = { if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR }
        val reason = BattleBot(f.io, BattleSettings(runs = 2, story = true), vision = f.vision).run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(2, f.taps.count { it.state == BattleScreen.READY })
        assertEquals(0, f.logs.count { it.key == "log_battle_next_stage" })
        assertTrue(f.traces().any { "story stage: changed=no" in it && "chapter_end=yes" in it })
    }

    @Test
    fun stage_enteredLastIsTheTitleReadAtTheTap() {
        val f = FakeBattle(BattleScreen.STAGE)
        var ticks = 0
        var isWon = false
        val since = f.clock.t
        val vision = object : BattleVision by f.vision {
            override fun stageTitleGray(img: Img): ShortArray {
                f.stageTitleId = if (!isWon && f.clock.t - since < 250L) 9 else 1
                return f.vision.stageTitleGray(img)
            }
        }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> f.screen = BattleScreen.READY
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> { isWon = true; f.screen = BattleScreen.STAGE }
                else -> {}
            }
        }
        f.onTick = { if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR }
        val reason = BattleBot(f.io, BattleSettings(runs = 2, story = true), vision = vision).run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(2, f.taps.count { it.state == BattleScreen.READY })
        assertEquals(0, f.logs.count { it.key == "log_battle_next_stage" })
    }

    @Test
    fun stage_titleThatNeverSettles_doesNotBlockReady() {
        val f = FakeBattle(BattleScreen.STAGE)
        lateinit var bot: BattleBot
        val vision = object : BattleVision by f.vision {
            override fun stageTitleGray(img: Img): ShortArray {
                f.stageTitleId = f.pictures
                return f.vision.stageTitleGray(img)
            }
        }
        f.onTap = { bot.stopNow() }
        bot = BattleBot(f.io, BattleSettings(runs = 1, story = true), vision = vision)
        assertEquals(StopReason.USER, bot.run())
        assertEquals(1, f.taps.size)
        assertEquals(BattleBot.SETTLE_SEEN + 2 * (BattleBot.TITLE_AGAIN + BattleBot.SETTLE_DEFAULT), f.sleeps.sum())
    }

    private class Opening(val f: FakeBattle, private val game: (TapRecord) -> Unit) {
        var ignored = 0
        private var shown = f.screen
        private var shownAt = f.clock.t

        fun look() {
            if (f.screen == shown) return
            shown = f.screen
            shownAt = f.clock.t
        }

        fun tap(tap: TapRecord) {
            val needs = when (tap.state) {
                BattleScreen.RESULT -> 1_500L
                BattleScreen.TAP_CLOSE -> 500L
                else -> 300L
            }
            if (f.clock.t - shownAt < needs) ignored++ else game(tap)
            look()
        }
    }

    @Test
    fun taps_waitUntilTheScreenHasOpened_howeverFastPicturesAre() {
        for (pictureMs in listOf(5L, 60L, 250L)) {
            val f = FakeBattle(BattleScreen.STAGE)
            f.grabMs = pictureMs
            f.leifSelected = false
            var ticks = 0
            var energy = 1
            val opening = Opening(f) { tap ->
                when (tap.state) {
                    BattleScreen.STAGE -> f.screen = BattleScreen.QUICK
                    BattleScreen.QUICK -> f.screen = BattleScreen.READY
                    BattleScreen.READY -> { ticks = 0; f.screen = if (energy-- > 0) BattleScreen.ENERGY_POPUP else null }
                    BattleScreen.ENERGY_POPUP -> if (f.leifSelected) f.screen = BattleScreen.READY else f.leifSelected = true
                    BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                    BattleScreen.RESULT -> f.screen = BattleScreen.TAP_CLOSE
                    BattleScreen.TAP_CLOSE -> f.screen = BattleScreen.TRY_AGAIN
                    BattleScreen.TRY_AGAIN -> f.screen = BattleScreen.STAGE
                    else -> {}
                }
            }
            f.onTick = {
                if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR
                opening.look()
            }
            f.onTap = opening::tap
            val bot = BattleBot(f.io, BattleSettings(runs = 3, buyLeif = true, maxLeif = 1), vision = f.vision)
            assertEquals(StopReason.BATTLE_DONE, bot.run())
            assertEquals("$pictureMs ms: ${f.taps}", 0, opening.ignored)
            assertEquals(3, f.taps.count { it.state == BattleScreen.RESULT })
            assertEquals(3, f.taps.count { it.state == BattleScreen.TAP_CLOSE })
            assertEquals(3, f.logs.count { it.key == "log_battle_popup_closed" })
        }
    }

    private fun popupTappedAfter(place: (Long) -> Int?): Long {
        val f = FakeBattle(BattleScreen.TAP_CLOSE)
        lateinit var bot: BattleBot
        val since = f.clock.t
        f.onTick = { f.screen = if (place(f.clock.t - since) == null) null else BattleScreen.TAP_CLOSE }
        val vision = object : BattleVision by f.vision {
            override fun tapClosePoint(img: Img): Pair<Int, Int>? = place(f.clock.t - since)?.let { Pair(480, it) }
        }
        f.onTap = { bot.stopNow() }
        bot = BattleBot(f.io, BattleSettings(runs = 1), vision = vision)
        assertEquals(StopReason.USER, bot.run())
        assertEquals(1, f.taps.size)
        return f.clock.t - since
    }

    @Test
    fun rewardPopup_isTappedOnlyAfterItStoodStillForAWhile() {
        assertTrue(popupTappedAfter { 400 } in 600L..720L)
        assertTrue(popupTappedAfter { t -> if (t in 200L..450L) null else 400 } in 600L..900L)
        assertTrue(popupTappedAfter { t -> if (t in 200L..1_500L) null else 400 } in 2_100L..2_400L)
        assertTrue(popupTappedAfter { t -> if (t < 500L) 480 - (t / 10).toInt() else 430 } in 1_050L..1_300L)
    }

    @Test
    fun rewardPopup_atAnotherPlaceIsTheNextOne() {
        val f = FakeBattle(BattleScreen.TAP_CLOSE)
        val tappedAt = ArrayList<Long>()
        val vision = object : BattleVision by f.vision {
            override fun tapClosePoint(img: Img): Pair<Int, Int>? = Pair(480, if (tappedAt.size % 2 == 0) 480 else 400)
        }
        f.onTap = { tap ->
            if (tap.state == BattleScreen.TAP_CLOSE) {
                tappedAt.add(f.clock.t)
                if (tappedAt.size == 3) f.screen = BattleScreen.TRY_AGAIN
            }
        }
        BattleBot(f.io, shortRun, vision = vision).run()
        assertEquals(3, f.logs.count { it.key == "log_battle_popup_closed" })
        assertEquals(3, tappedAt.size)
        for (i in 1..2) assertTrue("$tappedAt", tappedAt[i] - tappedAt[i - 1] in 600L..900L)
    }

    @Test
    fun stage_thatLeavesBeforeTheSecondReading_isNotTapped() {
        val f = FakeBattle(BattleScreen.STAGE)
        var ticks = 0
        var isRead = false
        val vision = object : BattleVision by f.vision {
            override fun stageTitleGray(img: Img): ShortArray {
                if (f.stageTitleId == 2) isRead = true
                return f.vision.stageTitleGray(img)
            }
        }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> f.screen = BattleScreen.READY
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> { f.stageTitleId = 2; f.screen = BattleScreen.STAGE }
                else -> {}
            }
        }
        f.onTick = { if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR }
        f.onSleep = { if (f.stageTitleId == 2) f.screen = BattleScreen.INVENTORY_FULL }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 2, story = true), vision = vision).run())
        assertTrue("${f.diagTags}", "inventory_full" in f.diagTags)
        assertEquals(1, f.taps.count { it.state == BattleScreen.STAGE })
        assertEquals(0, f.logs.count { it.key == "log_battle_next_stage" })
    }

    private fun FakeBattle.tapsNear(point: Pair<Int, Int>) =
        taps.filter { abs(it.x - point.first) <= 40.0 && abs(it.y - point.second) <= 20.0 }

    private class Purchase(val f: FakeBattle, val stats: BattleStats, val reason: StopReason, val buyAt: List<Long>, val endedAt: Long)

    private fun purchase(
        settings: BattleSettings = BattleSettings(runs = 1, buyLeif = true, maxLeif = 1),
        afterTick: (FakeBattle, BattleBot, List<Long>) -> Unit = { _, _, _ -> },
        onBuy: (FakeBattle, Int) -> Unit,
    ): Purchase {
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        val buyAt = ArrayList<Long>()
        var stats = BattleStats()
        lateinit var bot: BattleBot
        f.onTap = { tap ->
            if (tap.state == BattleScreen.READY) bot.stopNow()
            if (tap.state == BattleScreen.ENERGY_POPUP && abs(tap.x - BattleLayout.PE_BUY.first) < 5) {
                buyAt.add(f.clock.t)
                onBuy(f, buyAt.size)
            }
        }
        f.onTick = { if (buyAt.isNotEmpty()) afterTick(f, bot, buyAt) }
        bot = BattleBot(f.io, settings, onStats = { stats = it }, vision = f.vision)
        val reason = bot.run()
        return Purchase(f, stats, reason, buyAt, f.clock.t)
    }

    private fun assertApart(times: List<Long>, ms: Long = RunWaits.ANSWER_WAIT) =
        times.zipWithNext().forEach { (a, b) -> assertTrue("$times", b - a in ms..ms + 700L) }

    @Test
    fun purchase_isTappedUntilItWorks_andCountedOnce() {
        for (worksAt in 1..RunWaits.TAPS) {
            val p = purchase { f, tap -> if (tap == worksAt) f.screen = BattleScreen.READY }
            assertEquals(StopReason.USER, p.reason)
            assertEquals(worksAt, p.buyAt.size)
            assertApart(p.buyAt)
            assertEquals(1, p.stats.leif)
            assertEquals(1, p.f.logs.count { it.key == "log_battle_bought_leif" })
        }
    }

    @Test
    fun purchase_thatNeverReacts_stopsAfterThreeTapsUnproven() {
        val p = purchase { _, _ -> }
        assertEquals(StopReason.BATTLE_FAILED, p.reason)
        assertTrue("${p.f.diagTags}", "after_buy" in p.f.diagTags)
        assertEquals(RunWaits.TAPS, p.buyAt.size)
        assertEquals(RunWaits.TAPS, p.f.taps.size)
        assertApart(p.buyAt + p.endedAt)
        assertEquals(0, p.stats.leif)
        assertEquals(1, p.f.logs.count { it.key == "log_battle_leif_unproven" })
    }

    @Test
    fun purchase_waitsWithoutATapWhileTheGameIsBusy() {
        for ((busy, ms) in listOf(BattleScreen.COVERED to 13_000L, null to 40_000L, BattleScreen.CONNECTION to 40_000L)) {
            for (after in listOf(BattleScreen.READY, BattleScreen.ENERGY_POPUP)) {
                val p = purchase(afterTick = { f, _, buyAt ->
                    if (buyAt.size == 1 && f.screen == busy && f.clock.t - buyAt[0] >= ms) f.screen = after
                }) { f, tap -> f.screen = if (tap == 1) busy else BattleScreen.READY }
                assertEquals("$busy $after", StopReason.USER, p.reason)
                assertEquals("$busy $after", 1, p.stats.leif)
                assertEquals("$busy $after", if (after == BattleScreen.READY) 1 else 2, p.buyAt.size)
                assertApart(p.buyAt, ms + RunWaits.ANSWER_WAIT)
                assertEquals("$busy $after", if (busy == BattleScreen.CONNECTION) 8 else 0,
                    p.f.taps.count { it.state == BattleScreen.CONNECTION })
            }
        }
    }

    @Test
    fun purchase_popupThatIsNotTheSameIsNotTappedAgain() {
        val p = purchase { f, _ -> f.leifSelected = false }
        assertEquals(StopReason.BATTLE_FAILED, p.reason)
        assertEquals(1, p.f.taps.size)
        assertTrue(p.endedAt - p.buyAt[0] in RunWaits.UNKNOWN_WAIT..RunWaits.UNKNOWN_WAIT + 600L)
    }

    @Test
    fun purchase_isNotTappedAgainOnceTheOwnedNumberHasChanged() {
        for (closes in listOf(true, false)) {
            val p = purchase(afterTick = { f, _, buyAt ->
                if (f.clock.t - buyAt[0] >= 2_000L) f.leifOwned = 1
                if (closes && f.clock.t - buyAt[0] >= 8_000L) f.screen = BattleScreen.READY
            }) { _, _ -> }
            assertEquals("$closes", if (closes) StopReason.USER else StopReason.BATTLE_FAILED, p.reason)
            assertEquals("$closes", 1, p.buyAt.size)
            assertEquals("$closes", if (closes) 1 else 0, p.stats.leif)
            assertEquals("$closes", if (closes) 0 else 1, p.f.logs.count { it.key == "log_battle_leif_unproven" })
        }
    }

    @Test
    fun energyPopup_thatLeavesOrIsCoveredBeforeATap_isLookedAtAgain() {
        for (away in listOf(BattleScreen.COVERED, BattleScreen.READY)) for (selected in listOf(true, false)) for (picture in 3..8) {
            val f = FakeBattle(BattleScreen.ENERGY_POPUP)
            f.leifSelected = selected
            lateinit var bot: BattleBot
            var bought = 0
            f.onTap = { tap ->
                when {
                    tap.state == BattleScreen.READY -> bot.stopNow()
                    abs(tap.x - BattleLayout.PE_LEIF_OPTION.first) < 5 -> f.leifSelected = true
                    else -> { bought++; f.screen = BattleScreen.READY }
                }
            }
            f.onTick = {
                if (f.pictures == picture && f.taps.isEmpty()) f.screen = away
                if (f.pictures == picture + 20 && away == BattleScreen.COVERED && f.screen == away) f.screen = BattleScreen.ENERGY_POPUP
            }
            bot = BattleBot(f.io, BattleSettings(runs = 1, buyLeif = true, maxLeif = 1), vision = f.vision)
            assertEquals("$away $selected $picture ${f.diagTags}", StopReason.USER, bot.run())
            assertTrue("$away $selected $picture", bought <= 1)
        }
    }

    @Test
    fun purchase_givesUpWhenTheGameStaysBusy() {
        val limits = listOf(BattleScreen.COVERED to RunWaits.UNKNOWN_WAIT, null to RunWaits.UNKNOWN_WAIT, BattleScreen.CONNECTION to RunWaits.UNKNOWN_WAIT)
        for ((busy, ms) in limits) {
            val p = purchase { f, _ -> f.screen = busy }
            assertEquals("$busy", StopReason.BATTLE_FAILED, p.reason)
            assertTrue("$busy ${p.f.diagTags}", "after_buy" in p.f.diagTags)
            assertEquals("$busy", 1, p.buyAt.size)
            assertEquals("$busy", 0, p.stats.leif)
            assertTrue("$busy ${p.endedAt - p.buyAt[0]}", p.endedAt - p.buyAt[0] in ms..ms + 600L)
        }
    }

    @Test
    fun purchase_isNotRepeatedAfterStopOrTheTimeLimit() {
        for (stop in listOf(BattleBot::stop, BattleBot::stopNow)) {
            val stopped = purchase(afterTick = { f, bot, buyAt -> if (f.clock.t - buyAt[0] >= 2_000L) stop(bot) }) { _, _ -> }
            assertEquals(1, stopped.buyAt.size)
            assertEquals(1, stopped.f.logs.count { it.key == "log_battle_leif_unproven" })
        }
        val late = purchase(BattleSettings(runs = 1, buyLeif = true, maxLeif = 1, maxMinutes = 1),
            afterTick = { f, _, buyAt -> if (f.clock.t - buyAt[0] in 1_000L..30_000L) f.clock.t += 60_000L }) { _, _ -> }
        assertEquals(1, late.buyAt.size)
    }

    @Test
    fun energyPopup_LeifBoxAndCancelAreTappedAgain() {
        for (ignored in 0 until RunWaits.TAPS) {
            val f = FakeBattle(BattleScreen.ENERGY_POPUP)
            f.leifSelected = false
            var leifTaps = 0
            var cancelTaps = 0
            lateinit var bot: BattleBot
            f.onTap = { tap ->
                when {
                    tap.state == BattleScreen.READY -> f.screen = BattleScreen.ENERGY_POPUP
                    abs(tap.x - BattleLayout.PE_LEIF_OPTION.first) < 5 -> if (leifTaps++ == ignored) f.leifSelected = true
                    abs(tap.x - BattleLayout.PE_CANCEL.first) < 5 -> if (cancelTaps++ == ignored) f.screen = BattleScreen.READY
                    else -> f.screen = BattleScreen.READY
                }
            }
            bot = BattleBot(f.io, BattleSettings(runs = 1, buyLeif = true, maxLeif = 1), vision = f.vision)
            assertEquals(StopReason.BATTLE_ENERGY, bot.run())
            assertEquals(ignored + 1, leifTaps)
            assertEquals(ignored + 1, cancelTaps)
        }
        val f = FakeBattle(BattleScreen.ENERGY_POPUP)
        f.leifSelected = false
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(buyLeif = true), vision = f.vision).run())
        assertTrue("${f.diagTags}", "leif_select" in f.diagTags)
        assertEquals(RunWaits.TAPS, f.tapsNear(BattleLayout.PE_LEIF_OPTION).size)
        assertTrue(f.taps.none { abs(it.x - BattleLayout.PE_BUY.first) < 5 })
    }

    @Test
    fun energyPopup_coveredAfterCancel_isWaitedFor() {
        for ((back, cancels) in listOf(BattleScreen.ENERGY_POPUP to 2, BattleScreen.READY to 1)) {
            val f = FakeBattle(BattleScreen.ENERGY_POPUP)
            var tappedAt = 0L
            f.onTap = {
                tappedAt = f.clock.t
                f.screen = if (f.taps.size == 1) BattleScreen.COVERED else BattleScreen.READY
            }
            f.onTick = { if (f.screen == BattleScreen.COVERED && f.clock.t - tappedAt >= 2_000L) f.screen = back }
            assertEquals("$back", StopReason.BATTLE_ENERGY, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("$back", cancels, f.taps.size)
        }
    }

    @Test
    fun ignoredTaps_areRepeatedEveryFiveSeconds() {
        val steps = mapOf(
            BattleScreen.READY to null,
            BattleScreen.CLEAR to BattleScreen.RESULT,
            BattleScreen.RESULT to BattleScreen.TAP_CLOSE,
            BattleScreen.TAP_CLOSE to BattleScreen.TRY_AGAIN,
        )
        for (ignored in 0 until RunWaits.TAPS) {
            val f = FakeBattle(BattleScreen.READY)
            val times = HashMap<BattleScreen, ArrayList<Long>>()
            var ticks = 0
            f.onTap = { tap ->
                val at = times.getOrPut(tap.state!!) { ArrayList() }
                at.add(f.clock.t)
                if (at.size > ignored && tap.state in steps) f.screen = steps[tap.state]
            }
            f.onTick = { if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR }
            assertEquals(StopReason.BATTLE_DONE, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            for (step in steps.keys) {
                assertEquals("$step", ignored + 1, times[step]!!.size)
                assertApart(times[step]!!)
            }
        }
    }

    @Test
    fun screenThatLeavesLateAfterTheLastTap_isASuccess() {
        for (leaving in listOf(BattleScreen.READY, BattleScreen.CLEAR, BattleScreen.TAP_CLOSE)) {
            val f = FakeBattle(leaving.takeIf { it != BattleScreen.CLEAR } ?: BattleScreen.READY)
            var lastTapAt = Long.MAX_VALUE
            var isDone = false
            f.onTap = { tap ->
                if (tap.state == leaving) {
                    if (f.taps.count { it.state == leaving } == RunWaits.TAPS) lastTapAt = f.clock.t
                } else if (tap.state == BattleScreen.READY) f.screen = BattleScreen.CLEAR
                else f.screen = BattleScreen.INVENTORY_FULL
            }
            f.onTick = {
                if (!isDone && f.clock.t - lastTapAt >= RunWaits.ANSWER_WAIT - 200L) {
                    isDone = true
                    f.screen = BattleScreen.INVENTORY_FULL
                }
            }
            assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 5), vision = f.vision).run())
            assertEquals("$leaving", listOf("inventory_full", "dump:error"), f.diagTags)
            assertEquals("$leaving", RunWaits.TAPS, f.taps.count { it.state == leaving })
        }
    }

    private fun busyBeforeStart(busy: BattleScreen?, backAt: Long, back: BattleScreen?): Pair<FakeBattle, StopReason> {
        val f = FakeBattle(BattleScreen.READY)
        lateinit var bot: BattleBot
        val since = f.clock.t
        f.onTap = { tap -> if (tap.state == BattleScreen.READY) bot.stopNow() }
        f.onTick = {
            if (f.pictures > 2) {
                if (f.clock.t - since < backAt) f.screen = busy else if (f.screen == busy) f.screen = back
            }
        }
        bot = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision)
        return f to bot.run()
    }

    @Test
    fun unknownWindow_isWaitedFor60Seconds() {
        val (back, reason) = busyBeforeStart(BattleScreen.COVERED, 58_000L, BattleScreen.READY)
        assertEquals(StopReason.USER, reason)
        assertEquals(1, back.taps.size)
        val since = FakeClock().t
        val (stays, failed) = busyBeforeStart(BattleScreen.COVERED, Long.MAX_VALUE, null)
        assertEquals(StopReason.BATTLE_UNKNOWN, failed)
        assertTrue("${stays.diagTags}", "unknown_popup" in stays.diagTags)
        assertTrue(stays.taps.isEmpty())
        assertTrue("${stays.clock.t - since}", stays.clock.t - since in 60_000L..61_500L)
    }

    @Test
    fun lostConnection_isTappedEveryFiveSecondsForAMinute() {
        val since = FakeClock().t
        val (lost, failed) = busyBeforeStart(BattleScreen.CONNECTION, Long.MAX_VALUE, null)
        assertEquals(StopReason.BATTLE_CONNECTION, failed)
        assertTrue("${lost.diagTags}", "connection" in lost.diagTags)
        assertEquals(12, lost.taps.size)
        assertTrue("${lost.clock.t - since}", lost.clock.t - since in 60_000L..61_000L)

        for (back in listOf(BattleScreen.READY, BattleScreen.COVERED, null)) {
            val (f, reason) = busyBeforeStart(BattleScreen.CONNECTION, 40_000L, back)
            assertEquals("$back", if (back == BattleScreen.READY) StopReason.USER else StopReason.BATTLE_CONNECTION, reason)
            assertEquals("$back", 8, f.taps.count { it.state == BattleScreen.CONNECTION })
            if (back != BattleScreen.READY) {
                assertTrue("$back ${f.diagTags}", "connection" in f.diagTags)
                assertTrue("$back ${f.clock.t - since}", f.clock.t - since in 60_000L..61_000L)
            }
        }
    }

    private data class LostBattle(val f: FakeBattle, val reason: StopReason, val endedAt: Long, val autoTapsAt: List<Long>)

    private fun connectionInBattle(
        moves: Boolean = true,
        autoOffFrom: Long = Long.MAX_VALUE,
        away: LongRange = LongRange.EMPTY,
        isLost: (Long) -> Boolean,
    ): LostBattle {
        val f = FakeBattle(BattleScreen.READY)
        f.battleStep = 10
        var startedAt = Long.MAX_VALUE
        val autoTapsAt = ArrayList<Long>()
        f.battleAutoLooksOff = { it - startedAt >= autoOffFrom && autoTapsAt.isEmpty() }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> { startedAt = f.clock.t; f.screen = null }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.STAGE
                null -> autoTapsAt.add(f.clock.t - startedAt)
                else -> {}
            }
        }
        f.onTick = {
            val at = f.clock.t - startedAt
            f.gameOnTop = at !in away
            if (f.screen == null || f.screen == BattleScreen.CONNECTION) {
                f.screen = if (at >= 100_000L) BattleScreen.CLEAR else if (isLost(at)) BattleScreen.CONNECTION else null
                if (f.screen == BattleScreen.CONNECTION && !moves) f.battleStep = 0
            }
        }
        val settings = BattleSettings(runs = 1, story = true, autoOn = autoOffFrom != Long.MAX_VALUE)
        val reason = BattleBot(f.io, settings, vision = f.vision).run()
        return LostBattle(f, reason, f.clock.t - startedAt, autoTapsAt)
    }

    @Test
    fun lostConnectionInABattle_isBackWhenTheBattleGoesOn() {
        for (lost in listOf(3_000L, 40_000L, 58_000L)) {
            val (f, _, _) = connectionInBattle { it in 5_000L until 5_000L + lost }
            assertEquals("$lost ${f.diagTags}", 1, f.logs.count { it.key == "log_battle_reconnected" })
            assertEquals("$lost", 1, f.logs.count { it.key == "log_battle_won" })
        }
        val (still, _, stoppedAt) = connectionInBattle(moves = false) { it in 5_000L until 15_000L }
        assertTrue("${still.diagTags}", "connection" in still.diagTags)
        assertTrue("$stoppedAt", stoppedAt in 45_000L..48_000L)
        for (isLost in listOf<(Long) -> Boolean>({ it >= 5_000L }, { it >= 5_000L && (it - 5_000L) % 18_000L < 4_000L })) {
            val (f, reason, at) = connectionInBattle(isLost = isLost)
            assertEquals(StopReason.BATTLE_CONNECTION, reason)
            assertTrue("${f.diagTags}", "connection" in f.diagTags)
            assertTrue("$at", at in 65_000L..78_000L)
            assertEquals(0, f.logs.count { it.key == "log_battle_reconnected" })
        }
        val (twice, _, _) = connectionInBattle { it in 5_000L until 8_000L || it in 70_000L until 73_000L }
        assertEquals(2, twice.logs.count { it.key == "log_battle_reconnected" })
        assertEquals(1, twice.logs.count { it.key == "log_battle_won" })
        val (often, _, _) = connectionInBattle { it >= 5_000L && (it - 5_000L) % 20_500L < 4_000L }
        assertTrue("${often.logs}", often.logs.count { it.key == "log_battle_reconnected" } >= 4)
        assertEquals(1, often.logs.count { it.key == "log_battle_won" })
    }

    @Test
    fun battleAuto_isNotTappedUntilTheConnectionIsBack() {
        for (away in listOf(LongRange.EMPTY, 10_000L until 40_000L)) {
            val (f, _, _, tapsAt) = connectionInBattle(autoOffFrom = 5_000L, away = away) { it in 5_000L until 8_000L }
            assertEquals("$tapsAt", 1, tapsAt.size)
            val awayMs = if (away.isEmpty()) 0L else 30_000L
            assertTrue("$tapsAt", tapsAt[0] - awayMs in 23_000L..29_000L)
            assertEquals(1, f.logs.count { it.key == "log_battle_reconnected" })
            assertEquals(1, f.logs.count { it.key == "log_battle_won" })
        }
    }

    @Test
    fun connectionThatNeverComesBack_endsTheRunThoughReadyShowsUpInBetween() {
        for ((shownMs, coveredMs) in listOf(50L to 7_000L, 300L to 7_000L, 1_000L to 7_000L, 5_000L to 7_000L, 1_000L to 14_700L)) {
            val f = FakeBattle(BattleScreen.READY)
            val since = f.clock.t
            var tappedAt: Long? = null
            f.onTap = { tap -> if (tap.state == BattleScreen.CONNECTION) tappedAt = f.clock.t }
            f.onTick = {
                val awayMs = tappedAt?.let { f.clock.t - it }
                if (f.pictures > 2) f.screen = when {
                    awayMs == null || awayMs >= shownMs + coveredMs -> BattleScreen.CONNECTION
                    awayMs < shownMs -> BattleScreen.READY
                    else -> BattleScreen.COVERED
                }
            }
            val reason = BattleBot(f.io, BattleSettings(runs = 5), vision = f.vision).run()
            assertEquals("$shownMs $coveredMs ${f.diagTags}", StopReason.BATTLE_CONNECTION, reason)
            assertTrue("$shownMs $coveredMs ${f.clock.t - since}", f.clock.t - since in 60_000L..78_000L)
        }
    }

    @Test
    fun spinnerSharesTheMinuteOfTheOpenLoss() {
        for (back in listOf(BattleScreen.CONNECTION, BattleScreen.STORY_TEAM)) {
            val f = FakeBattle(BattleScreen.READY)
            f.battleStep = 10
            f.storyTeamEmpty = true
            val since = f.clock.t
            f.onTick = { if (f.pictures > 2) f.screen = if (f.clock.t - since < 20_000) BattleScreen.CONNECTION else back }
            val io = f.io.spinning(since + 21_000, Long.MAX_VALUE)
            assertEquals(StopReason.BATTLE_CONNECTION, BattleBot(io, BattleSettings(runs = 1), vision = f.vision).run())
            assertTrue("$back ${f.clock.t - since}", f.clock.t - since in 60_000L..61_500L)
            assertTrue(f.taps.none { it.state != BattleScreen.CONNECTION })
        }
    }

    @Test
    fun spinnerAfterAnOpenLossAndTheWaitForTheTeam_hasItsOwnMinute() {
        for (from in listOf(125_000L, 130_100L)) {
            val f = FakeBattle(BattleScreen.READY)
            f.battleStep = 10
            f.storyTeamEmpty = true
            val since = f.clock.t
            f.onTap = { tap ->
                when (tap.state) {
                    BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                    BattleScreen.RESULT -> f.screen = BattleScreen.STAGE
                    else -> {}
                }
            }
            f.onTick = {
                if (f.pictures > 2) when (f.clock.t - since) {
                    in 0L until 5_000L -> f.screen = BattleScreen.CONNECTION
                    in 5_000L until 130_000L -> f.screen = BattleScreen.STORY_TEAM
                    in 130_000L until 200_000L -> f.screen = null
                    else -> if (f.screen == null) f.screen = BattleScreen.CLEAR
                }
            }
            val bot = BattleBot(f.io.spinning(since + from, since + from + 58_000), BattleSettings(runs = 1), vision = f.vision)
            assertEquals("$from ${f.diagTags}", StopReason.BATTLE_DONE, bot.run())
        }
    }

    /** A battle whose [screen] ignores every tap; the screen is [dark] and the spinner [turns] by the time since the first of them. */
    private fun stubborn(screen: BattleScreen, delay: Boolean = false, dark: LongRange = LongRange.EMPTY,
                         turns: (Long) -> Boolean): Triple<StopReason, List<Long>, Long> {
        val f = FakeBattle(BattleScreen.READY)
        f.grabMs = 40
        val at = ArrayList<Long>()
        f.onTick = {
            if (f.pictures > 2) f.screen = if (at.isNotEmpty() && f.clock.t - at.first() in dark) BattleScreen.COVERED else screen
        }
        f.onTap = { at.add(f.clock.t) }
        val io = f.io.spinning { t -> at.firstOrNull()?.let { turns(t - it) } == true }
        val reason = BattleBot(io, BattleSettings(runs = 1, buyLeif = true, tapDelay = delay), vision = f.vision, random = Random(7)).run()
        return Triple(reason, at.map { it - at.first() }, f.clock.t - at.first())
    }

    @Test
    fun aDeadConnectionBehindUnknownPictures_endsAfterAMinute() {
        val f = FakeBattle(BattleScreen.READY)
        f.battleStep = 10
        var lostAt = 0L
        var tappedAt = 0L
        f.onTap = { tap -> if (tap.state != null) tappedAt = f.clock.t }
        f.onTick = {
            val since = f.clock.t - tappedAt
            if (f.pictures > 2) {
                if (lostAt == 0L) lostAt = f.clock.t
                check(f.clock.t - lostAt < 300_000) { "the run did not end" }
                f.screen = if (f.taps.isEmpty() || since > 16_300) BattleScreen.CONNECTION else if (since < 300) BattleScreen.TAP_CLOSE else null
            }
        }
        assertEquals(StopReason.BATTLE_CONNECTION, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertTrue("${f.clock.t - lostAt}", f.clock.t - lostAt in 60_000L..80_000L)
    }

    @Test
    fun noTapIsRepeatedRightAfterTheSpinnerThatFollowsReconnect() {
        for (screen in listOf(BattleScreen.READY, BattleScreen.TRY_AGAIN)) {
            val f = FakeBattle(BattleScreen.READY)
            val at = ArrayList<Long>()
            f.onTap = { if (it.state == screen) at.add(f.clock.t) }
            fun since() = at.firstOrNull()?.let { f.clock.t - it } ?: 0L
            fun isBack() = f.taps.any { it.state == BattleScreen.CONNECTION }
            f.onTick = { if (f.pictures > 2) f.screen = if (since() >= 9_000 && !isBack()) BattleScreen.CONNECTION else screen }
            val io = f.io.spinning { since() in 1_000L until 18_000L && (since() < 9_000 || isBack()) }
            BattleBot(io, BattleSettings(runs = 1), vision = f.vision).run()
            assertEquals(1, f.taps.count { it.state == BattleScreen.CONNECTION })
            assertTrue("$screen $at", at.size > 1 && at[1] - at[0] >= 18_000 + RunWaits.ANSWER_WAIT)
        }
    }

    private val answeringScreens = listOf(BattleScreen.ENERGY_POPUP, BattleScreen.READY, BattleScreen.STAGE, BattleScreen.RESULT,
        BattleScreen.CLEAR, BattleScreen.TAP_CLOSE)

    @Test
    fun noTapIsRepeatedRightAfterTheSpinner() {
        for (screen in answeringScreens) for (delay in listOf(false, true)) for (after in 100L..2_900L step 200) {
            val (reason, at, _) = stubborn(screen, delay) { it in after until after + 10_000 }
            val m = "$screen delay=$delay after=$after $at"
            assertEquals(m, StopReason.BATTLE_FAILED, reason)
            assertEquals(m, RunWaits.TAPS, at.size)
            assertTrue(m, at.none { it in after + 200 until after + 10_000 + RunWaits.ANSWER_WAIT })
        }
    }

    @Test
    fun noTapIsRepeatedRightAfterTheSpinnerOverAScreenThatGotDark() {
        for (screen in answeringScreens) for (after in 300L..2_100L step 200) {
            val (_, at, _) = stubborn(screen, dark = after - 200..after) { it in after until after + 10_000 }
            assertTrue("$screen after=$after $at", at.size > 1 && at.none { it in 1 until after + 10_000 + RunWaits.ANSWER_WAIT })
        }
    }

    @Test
    fun spinnersOneAfterAnother_doNotKeepAButtonForEver() {
        for (screen in answeringScreens) {
            val (reason, at, end) = stubborn(screen) { it >= 1_000 && (it - 1_000) % 3_000 < 1_000 }
            assertEquals("$screen $at", StopReason.BATTLE_FAILED, reason)
            assertEquals("$screen", 1, at.size)
            assertTrue("$screen $end", end in 85_000L..110_000L)
        }
    }

    @Test
    fun gameThatLeavesUnderTheSpinner_startsTheWaitAgainWhenItIsBack() {
        val f = FakeBattle(BattleScreen.READY)
        val at = ArrayList<Long>()
        f.onTap = { at.add(f.clock.t) }
        f.onSleep = { f.gameOnTop = at.isEmpty() || f.clock.t - at.first() !in 3_000L until 8_000L }
        val io = f.io.spinning { t -> at.isNotEmpty() && t - at.first() in 1_000L until 5_000L }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(io, BattleSettings(runs = 1), vision = f.vision).run())
        assertTrue("$at", at.size == RunWaits.TAPS && at[1] - at[0] >= 8_000 + RunWaits.ANSWER_WAIT)
    }

    @Test
    fun firstStopUnderTheSpinner_waitsOnlyForATappedBuy() {
        for (screen in listOf(BattleScreen.READY, BattleScreen.ENERGY_POPUP)) for (ms in listOf(30_000L, Long.MAX_VALUE / 2)) {
            val f = FakeBattle(screen)
            val isBuy = screen == BattleScreen.ENERGY_POPUP
            var at = Long.MAX_VALUE / 2
            if (isBuy) f.onTick = { if (f.pictures > 2 && f.taps.isEmpty()) f.screen = screen }
            f.screen = BattleScreen.READY.takeIf { isBuy } ?: screen
            f.onTap = {
                at = f.clock.t
                f.screen = if (isBuy) BattleScreen.READY else null
            }
            var leif = 0
            val bot = BattleBot(f.io.spinning { it - at in 0 until ms }, BattleSettings(runs = 2, buyLeif = true), { leif = it.leif }, f.vision)
            f.onSleep = { if (f.clock.t - at > 5_000) bot.stop() }
            val reason = bot.run()
            val m = "$screen $ms $reason ${f.clock.t - at}"
            assertEquals(m, 1, f.taps.size)
            assertEquals(m, if (isBuy && ms > 30_000) StopReason.BATTLE_CONNECTION else StopReason.USER, reason)
            assertEquals(m, if (isBuy && ms == 30_000L) 1 else 0, leif)
            assertEquals(m, isBuy && ms > 30_000, f.logs.any { it.key == "log_battle_leif_unproven" })
            assertTrue(m, f.clock.t - at in if (!isBuy) 5_000L..5_500L else if (ms > 30_000) 60_000L..61_000L else 30_000L..32_000L)
        }
    }

    @Test
    fun messageGoneBeforeEveryTap_stillEndsTheRunAfterAMinute() {
        val f = FakeBattle(BattleScreen.READY)
        f.isMessageGoneBeforeTap = true
        val since = f.clock.t
        f.onTick = { if (f.pictures > 2) f.screen = BattleScreen.CONNECTION }
        assertEquals(StopReason.BATTLE_CONNECTION, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertTrue("${f.clock.t - since}", f.clock.t - since in 60_000L..61_000L)
        assertTrue(f.taps.isEmpty())
    }

    @Test
    fun connectionLostBeforeAndAfterTheTeam_hasAMinuteEachTime() {
        val f = FakeBattle(BattleScreen.READY)
        f.battleStep = 10
        f.storyTeamEmpty = true
        val since = f.clock.t
        f.onTick = {
            if (f.pictures > 2) f.screen = when (f.clock.t - since) {
                in 0L until 40_000L -> BattleScreen.CONNECTION
                in 40_000L until 340_000L -> BattleScreen.STORY_TEAM
                in 340_000L until 346_000L -> null
                else -> BattleScreen.CONNECTION
            }
        }
        assertEquals(StopReason.BATTLE_CONNECTION, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertTrue("${f.clock.t - since}", f.clock.t - since in 406_000L..408_000L)
    }

    @Test
    fun gameThatIsBusyAfterThePlayerStarts_isStillOneBattle() {
        for (busy in listOf(BattleScreen.CONNECTION, BattleScreen.COVERED)) {
            val f = FakeBattle(BattleScreen.STORY_TEAM)
            f.battleStep = 10
            f.storyTeamEmpty = true
            val since = f.clock.t
            f.onTap = { tap ->
                when (tap.state) {
                    BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                    BattleScreen.RESULT -> f.screen = BattleScreen.STAGE
                    else -> {}
                }
            }
            f.onTick = {
                when (f.clock.t - since) {
                    in 0L until 20_000L -> f.screen = BattleScreen.STORY_TEAM
                    in 20_000L until 25_000L -> f.screen = busy
                    in 25_000L until 115_000L -> f.screen = null
                    else -> if (f.screen == null) f.screen = BattleScreen.CLEAR
                }
            }
            val bot = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision)
            assertEquals("$busy ${f.diagTags}", StopReason.BATTLE_DONE, bot.run())
            assertEquals("$busy", 1, f.logs.count { it.key == "log_battle_won" })
        }
    }

    @Test
    fun messageSeenInOnePictureOnly_isNoLostConnection() {
        val (f, play) = oneBattle(battleMs = 180_000L)
        f.battleStep = 10
        var blinkedAt = f.clock.t
        var blinks = 0
        var pictures = 0
        val battle = f.onTick
        f.onTick = {
            battle?.invoke()
            val isNewPicture = f.pictures != pictures
            pictures = f.pictures
            if (isNewPicture && f.screen == BattleScreen.CONNECTION) f.screen = null
            else if (isNewPicture && f.screen == null && f.clock.t - blinkedAt >= 10_000L) {
                blinkedAt = f.clock.t
                blinks++
                f.screen = BattleScreen.CONNECTION
            }
        }
        assertEquals(StopReason.BATTLE_DONE, play())
        assertTrue("$blinks", blinks >= 15)
        assertEquals(0, f.taps.count { it.state == BattleScreen.CONNECTION })
        assertEquals(0, f.logs.count { it.key == "log_battle_connection_lost" })
    }

    @Test
    fun waitingForTheTeamOrTheGame_isNotBattleTime() {
        for ((start, waitedMs) in listOf(BattleScreen.STORY_TEAM to 300_000L, BattleScreen.READY to 200_000L)) {
            val f = FakeBattle(start)
            f.battleStep = 10
            f.storyTeamEmpty = true
            val since = f.clock.t
            var tappedAt = Long.MAX_VALUE
            f.onTap = {
                tappedAt = f.clock.t
                f.screen = null
            }
            f.onTick = {
                if (start == BattleScreen.STORY_TEAM) {
                    f.gameOnTop = f.clock.t - since !in 100_000L until 200_000L
                    if (f.clock.t - since >= waitedMs) f.screen = null
                } else {
                    f.gameOnTop = f.clock.t - tappedAt !in 300L until 300L + waitedMs
                }
            }
            val bot = BattleBot(f.io, BattleSettings(runs = 1, battleMinutes = 1), vision = f.vision)
            assertEquals("$start", StopReason.BATTLE_TIMEOUT, bot.run())
            assertTrue("$start ${f.clock.t - since}", f.clock.t - since - waitedMs in 60_000L..66_000L)
            assertTrue("$start ${bot.elapsedMs()}", bot.elapsedMs() in 60_000L..66_000L)
        }
    }

    @Test
    fun startThatIsGoneForAMoment_isLeftOnlyWhenItStaysAway() {
        for (staysAway in listOf(true, false)) {
            val f = FakeBattle(BattleScreen.READY)
            f.battleStep = 10
            val tapsAt = ArrayList<Long>()
            f.onTap = { tap -> if (tap.state == BattleScreen.READY) tapsAt.add(f.clock.t) else f.screen = BattleScreen.INVENTORY_FULL }
            f.onTick = {
                val at = f.clock.t - (tapsAt.lastOrNull() ?: Long.MAX_VALUE)
                if (staysAway && tapsAt.size == RunWaits.TAPS) {
                    if (at >= 9_000L) f.screen = BattleScreen.INVENTORY_FULL else if (at >= RunWaits.ANSWER_WAIT - 200L) f.screen = null
                } else {
                    f.screen = if (at in 300L until 600L) null else BattleScreen.READY
                }
            }
            assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("$tapsAt", RunWaits.TAPS, tapsAt.size)
            assertTrue("${f.diagTags}", (if (staysAway) "inventory_full" else "stuck_ready") in f.diagTags)
        }
    }

    private fun storyAutoAdvance(autoAdvance: Boolean, leaves: Boolean = false): Pair<FakeBattle, StopReason> {
        val f = FakeBattle(BattleScreen.STAGE)
        var ticks = 0
        var leftOnce = false
        var won = false
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> f.screen = BattleScreen.READY
                BattleScreen.READY -> { f.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> {
                    won = true
                    if (autoAdvance) f.stageTitleId = 2
                    if (leaves && !leftOnce) {
                        leftOnce = true
                        f.screen = BattleScreen.COVERED
                    } else {
                        f.screen = BattleScreen.STAGE
                    }
                }
                else -> {}
            }
        }
        f.onTick = {
            if (f.screen == null && ++ticks >= 2) f.screen = BattleScreen.CLEAR
            if (won && f.screen == BattleScreen.COVERED && ticks++ >= 5) f.screen = BattleScreen.STAGE
        }
        val reason = BattleBot(f.io, BattleSettings(runs = 2, story = true), vision = f.vision).run()
        return f to reason
    }

    @Test
    fun story_autoAdvancesAndStopsWhenTitleUnchanged() {
        val (f1, reason1) = storyAutoAdvance(autoAdvance = true)
        assertEquals(StopReason.BATTLE_DONE, reason1)
        assertEquals(2, f1.taps.count { it.state == BattleScreen.READY })
        assertEquals(1, f1.logs.count { it.key == "log_battle_next_stage" })

        val (f2, reason2) = storyAutoAdvance(autoAdvance = false)
        assertEquals(StopReason.BATTLE_DONE, reason2)
        assertEquals(2, f2.taps.count { it.state == BattleScreen.READY })
        assertEquals(0, f2.logs.count { it.key == "log_battle_next_stage" })
        assertTrue(f2.traces().any { "chapter_end=yes" in it })
    }

    @Test
    fun story_clearedMidChapterAndDelayedAdvanceAndDefeat() {
        val fMid = FakeBattle(BattleScreen.STAGE)
        fMid.stageBelowScore = 45.0
        var ticks = 0
        fMid.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> fMid.screen = BattleScreen.READY
                BattleScreen.READY -> { fMid.screen = null; ticks = 0 }
                BattleScreen.CLEAR -> fMid.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> fMid.screen = BattleScreen.STAGE
                else -> {}
            }
        }
        fMid.onTick = { if (fMid.screen == null && ++ticks >= 2) fMid.screen = BattleScreen.CLEAR }
        assertEquals(StopReason.BATTLE_DONE, BattleBot(fMid.io, BattleSettings(runs = 2, story = true), vision = fMid.vision).run())
        assertTrue(fMid.traces().any { "below=yes" in it && "chapter_end=no" in it })

        val fDelay = FakeBattle(BattleScreen.STAGE)
        var dTicks = 0
        var dWonAt: Long? = null
        fDelay.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> fDelay.screen = BattleScreen.READY
                BattleScreen.READY -> { fDelay.screen = null; dTicks = 0 }
                BattleScreen.CLEAR -> fDelay.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> { dWonAt = fDelay.clock.t; fDelay.screen = BattleScreen.STAGE }
                else -> {}
            }
        }
        fDelay.onTick = {
            if (fDelay.screen == null && ++dTicks >= 2) fDelay.screen = BattleScreen.CLEAR
            if (dWonAt != null && fDelay.stageTitleId == 1 && fDelay.clock.t - dWonAt!! >= 750L) fDelay.stageTitleId = 2
        }
        assertEquals(StopReason.BATTLE_DONE, BattleBot(fDelay.io, BattleSettings(runs = 2, story = true), vision = fDelay.vision).run())
        assertEquals(1, fDelay.logs.count { it.key == "log_battle_next_stage" })
        assertTrue(fDelay.traces().any { "changed=yes" in it && "chapter_end=no" in it })

        val fLose = FakeBattle(BattleScreen.STAGE)
        var lTicks = 0
        fLose.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> fLose.screen = BattleScreen.READY
                BattleScreen.READY -> { fLose.screen = null; lTicks = 0 }
                else -> {}
            }
        }
        fLose.onTick = { if (fLose.screen == null && ++lTicks >= 2) fLose.screen = BattleScreen.TRY_AGAIN }
        val bot = BattleBot(fLose.io, BattleSettings(runs = 2, story = true), vision = fLose.vision)
        assertEquals(StopReason.BATTLE_FAILED, bot.run())
        assertTrue("defeat" in fLose.diagTags)
        assertEquals(0, fLose.taps.count { it.state == BattleScreen.TRY_AGAIN })
    }

    @Test
    fun story_newStageCoveredBeforeReturn_stillPlaysNewStage() {
        val (f, reason) = storyAutoAdvance(autoAdvance = true, leaves = true)
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(1, f.logs.count { it.key == "log_battle_next_stage" })
        assertEquals(2, f.taps.count { it.state == BattleScreen.READY })
    }

    @Test
    fun skip_timingUsesFastSettleAndGoneHold() {
        assertEquals(BattleBot.SETTLE_DEFAULT, BattleBot.SETTLE_MS[BattleScreen.SKIP])
        assertEquals(BattleBot.SETTLE_DEFAULT, BattleBot.SETTLE_MS[BattleScreen.STORY_SKIP])
        assertEquals(300L, BattleBot.GONE_HOLD_MS[BattleScreen.SKIP])
        assertEquals(300L, BattleBot.GONE_HOLD_MS[BattleScreen.STORY_SKIP])
    }

    private fun FakeBattle.cutsceneTaps() = taps.count { it.state == null }

    /** A video after Ready on the stage screen: the hint shows after the second touch, the ring while the finger is down. */
    private fun FakeBattle.playsCutscene(next: BattleScreen) {
        hint = 0.0
        ring = 0.0
        screen = null
        val before = cutsceneTaps()
        val onOther = onTap
        onTap = { tap ->
            if (tap.state == null) {
                if (cutsceneTaps() - before == 2) hint = 0.95
            } else onOther?.invoke(tap)
        }
        onHold = { down ->
            ring = 0.95
            if (down >= 2_900L) { screen = next; hint = 0.0; ring = 0.0 }
        }
    }

    @Test
    fun cutscene_isSkippedAfterTwoTapsAndOneHold() {
        for (width in listOf(BattleLayout.PC_W, 1200)) {
            val f = FakeBattle(BattleScreen.SUPPORTER, width)
            lateinit var bot: BattleBot
            var since = 0L
            f.onTap = { tap ->
                if (tap.state == BattleScreen.SUPPORTER) { since = f.clock.t; f.playsCutscene(BattleScreen.READY) } else bot.stopNow()
            }
            bot = BattleBot(f.io, BattleSettings(runs = 1, tapOffset = true), vision = f.vision, random = Random(3))
            assertEquals(StopReason.USER, bot.run())
            val taps = f.taps.filter { it.state == null }
            assertEquals(2, taps.size)
            val (x, y) = f.layout.ptC(BattleLayout.CUTSCENE_TAP)
            assertTrue("$taps", taps.all { abs(it.x - x) <= BattleLayout.CUTSCENE_TAP_SPREAD.first && abs(it.y - y) <= BattleLayout.CUTSCENE_TAP_SPREAD.second })
            assertEquals(1, f.holds.size)
            assertTrue("${f.holds}", f.holds[0] in 2_900L until BattleBot.CUTSCENE_HOLD)
            assertFalse(f.isFingerDown)
            assertEquals(1, f.logs.count { it.key == "log_battle_cutscene" })
            assertTrue("${f.clock.t - since}", f.clock.t - since in BattleBot.CUTSCENE_AFTER..12_000L)
        }
    }

    @Test
    fun cutscene_pictureGoneWhileTheRingShowsIsASkip() {
        val f = FakeBattle(BattleScreen.SUPPORTER)
        var heldAt = Long.MAX_VALUE
        f.onTap = { tap -> if (tap.state == BattleScreen.SUPPORTER) f.screen = null else f.hint = 0.95 }
        f.onHold = { down ->
            f.ring = 0.95
            if (down >= 2_900L) { f.isBlack = true; heldAt = f.clock.t }
        }
        f.onTick = {
            if (f.clock.t - heldAt >= 1_500L) { f.isBlack = false; f.hint = 0.0; f.ring = 0.0 }
            if (f.clock.t - heldAt >= 5_000L) f.screen = BattleScreen.INVENTORY_FULL
        }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.holds.size)
        assertEquals(1, f.logs.count { it.key == "log_battle_cutscene" })
    }

    @Test
    fun cutscene_thatStaysIsHeldThreeTimesAtMost() {
        val f = FakeBattle(BattleScreen.SUPPORTER)
        f.onTap = { tap -> if (tap.state == BattleScreen.SUPPORTER) f.screen = null else f.hint = 0.95 }
        assertEquals(StopReason.BATTLE_UNKNOWN, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.cutsceneTaps())
        assertEquals(RunWaits.TAPS, f.holds.size)
        assertTrue("${f.holds}", f.holds.all { it in BattleBot.CUTSCENE_HOLD..BattleBot.CUTSCENE_HOLD + LongPress.LIFT_MS })
        assertEquals(0, f.logs.count { it.key == "log_battle_cutscene" })
    }

    @Test
    fun unknownPicture_isTappedOnlyWhileItMoves() {
        for ((step, taps) in listOf(1 to RunWaits.TAPS, 0 to 0)) {
            val f = FakeBattle(BattleScreen.SUPPORTER)
            f.battleStep = step
            var since = 0L
            f.onTap = { tap -> if (tap.state == BattleScreen.SUPPORTER) { f.screen = null; since = f.clock.t } }
            assertEquals(StopReason.BATTLE_UNKNOWN, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("step $step", taps, f.cutsceneTaps())
            assertTrue("step $step", f.holds.isEmpty())
            assertTrue("unknown_screen" in f.diagTags)
            assertTrue("step $step ${f.clock.t - since}", f.clock.t - since in 59_000L..62_000L)
        }
    }

    @Test
    fun cutscene_isNeverTriedInAFightOrWithoutConnection() {
        val f = FakeBattle(BattleScreen.READY)
        var startedAt = Long.MAX_VALUE
        f.onTap = { tap -> if (tap.state == BattleScreen.READY) { f.screen = null; startedAt = f.clock.t } }
        f.onTick = { if (f.clock.t - startedAt >= 30_000L) f.screen = BattleScreen.INVENTORY_FULL }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(0, f.cutsceneTaps())

        val lost = FakeBattle(BattleScreen.SUPPORTER)
        lost.onTap = { tap ->
            if (tap.state == BattleScreen.SUPPORTER) lost.screen = BattleScreen.CONNECTION
            else if (tap.state == BattleScreen.CONNECTION) { lost.screen = null; startedAt = lost.clock.t }
        }
        startedAt = Long.MAX_VALUE
        lost.onTick = { if (lost.clock.t - startedAt >= 12_000L) lost.screen = BattleScreen.INVENTORY_FULL }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(lost.io, BattleSettings(runs = 1), vision = lost.vision).run())
        assertEquals(0, lost.cutsceneTaps())
    }

    /** From the last look that shows [from] to the first touch. */
    private fun firstTouchInBattle(from: String): Pair<FakeBattle, Long> {
        val f = FakeBattle(BattleScreen.READY)
        lateinit var bot: BattleBot
        var bareAt = 0L
        var touchedAt: Long? = null
        var fightEnds = Long.MAX_VALUE
        fun film() {
            f.playsCutscene(BattleScreen.INVENTORY_FULL)
            f.hud = false
            bareAt = f.clock.t
            val onVideo = f.onTap
            f.onTap = { tap ->
                if (tap.state == null && touchedAt == null) touchedAt = f.clock.t
                onVideo?.invoke(tap)
            }
        }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> when (from) {
                    "start" -> film()
                    "fight" -> { f.screen = null; fightEnds = f.clock.t + 20_000L }
                    else -> f.screen = BattleScreen.SKIP
                }
                BattleScreen.SKIP -> f.screen = BattleScreen.STORY_SKIP
                BattleScreen.STORY_SKIP -> film()
                else -> {}
            }
        }
        f.onTick = { if (f.clock.t >= fightEnds) { fightEnds = Long.MAX_VALUE; film() } }
        bot = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision)
        assertEquals(from, StopReason.BATTLE_FAILED, bot.run())
        return f to touchedAt!! - bareAt
    }

    @Test
    fun cutscene_inABattleIsSkippedAfterTheWaitOfItsPlace() {
        for ((from, wait) in listOf("skip" to 4_000L, "fight" to 6_000L, "start" to 15_000L)) {
            val (f, after) = firstTouchInBattle(from)
            assertTrue("$from $after", after in wait - BattleBot.BATTLE_SLEEP..wait + 2 * BattleBot.BATTLE_SLEEP)
            assertEquals(from, 2, f.cutsceneTaps())
            assertEquals(from, 1, f.holds.size)
            assertEquals(from, 1, f.logs.count { it.key == "log_battle_cutscene" })
        }
    }

    @Test
    fun cutscene_inABattleStillPictureOrShortSkillIsNotTouched() {
        for (isStill in listOf(true, false)) {
            val f = FakeBattle(BattleScreen.READY)
            var startedAt = Long.MAX_VALUE
            if (isStill) f.battleStep = 0
            f.onTap = { tap -> if (tap.state == BattleScreen.READY) { f.screen = null; startedAt = f.clock.t } }
            f.onTick = {
                val at = f.clock.t - startedAt
                f.hud = if (isStill) at < 2_000L else at % 7_000L >= 5_000L
                if (at >= 40_000L) f.screen = BattleScreen.INVENTORY_FULL
            }
            assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("$isStill", 0, f.cutsceneTaps())
            assertTrue("$isStill", f.holds.isEmpty())
        }
    }

    @Test
    fun cutscene_theFightComesBack_liftsTheFinger() {
        val f = FakeBattle(BattleScreen.READY)
        var startedAt = Long.MAX_VALUE
        f.onTap = { tap ->
            if (tap.state == BattleScreen.READY) { f.screen = null; f.hud = false; startedAt = f.clock.t } else f.hint = 0.95
        }
        f.onHold = { down -> if (down >= 1_000L) { f.hud = true; f.hint = 0.0 } }
        f.onTick = { if (f.clock.t - startedAt >= 40_000L) f.screen = BattleScreen.INVENTORY_FULL }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.cutsceneTaps())
        assertEquals(1, f.holds.size)
        assertTrue("${f.holds}", f.holds[0] in 1_000L..1_000L + LongPress.PIECE_MS)
        assertFalse(f.isFingerDown)
    }

    private fun FakeBattle.isNpc(tap: TapRecord) = layout.ptC(NPC).let { (x, y) ->
        abs(tap.x - x) <= BattleLayout.NPC_SPREAD.first && abs(tap.y - y) <= BattleLayout.NPC_SPREAD.second
    }

    @Test
    fun friendly_talksToTheNpcBeforeTakingADirection() {
        for (width in listOf(BattleLayout.PC_W, 1200)) {
            val f = FakeBattle(BattleScreen.FRIENDLY_DIR, width)
            f.isNpcLit = true
            val since = f.clock.t
            val at = ArrayList<Long>()
            f.onTap = { tap ->
                at.add(f.clock.t)
                f.screen = when {
                    tap.state == BattleScreen.RANK_UP -> BattleScreen.FRIENDLY_DIR
                    f.isNpc(tap) -> { f.isNpcLit = false; BattleScreen.RANK_UP }
                    else -> BattleScreen.INVENTORY_FULL
                }
            }
            assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1, tapOffset = true), vision = f.vision, random = Random(5)).run())
            assertEquals("${f.taps}", 3, f.taps.size)
            assertTrue("${f.taps}", f.isNpc(f.taps[0]) && !f.isNpc(f.taps[2]))
            assertEquals(listOf("log_battle_npc_talk", "log_battle_rank_up", "log_battle_friendly_dir"),
                f.logs.filter { it.level == Level.STEP }.map { it.key })
            assertTrue("$at", at[0] - since >= 1_500L && at[2] - at[1] >= 1_500L)
        }
    }

    @Test
    fun friendly_bubbleThatStaysLitIsTappedOncePerJunction() {
        val f = FakeBattle(BattleScreen.FRIENDLY_DIR)
        f.isNpcLit = true
        f.onTap = { tap ->
            f.screen = when {
                f.taps.size >= 6 -> BattleScreen.INVENTORY_FULL
                tap.state == BattleScreen.RANK_UP -> BattleScreen.FRIENDLY_DIR
                else -> BattleScreen.RANK_UP
            }
        }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        val junction = f.taps.filter { it.state == BattleScreen.FRIENDLY_DIR }.map { f.isNpc(it) }
        assertEquals(listOf(true, false, true), junction)
    }

    @Test
    fun friendly_bubbleThatLightsUpLateHoldsTheDirectionBack() {
        val f = FakeBattle(BattleScreen.FRIENDLY_DIR)
        val since = f.clock.t
        f.onTick = { if (f.clock.t - since >= 800L && f.taps.isEmpty()) f.isNpcLit = true }
        f.onTap = { tap -> f.isNpcLit = false; f.screen = if (f.isNpc(tap)) BattleScreen.INVENTORY_FULL else BattleScreen.RANK_UP }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.taps.size)
        assertTrue("${f.taps}", f.isNpc(f.taps[0]))
        assertEquals(0, f.logs.count { it.key == "log_battle_friendly_dir" })
    }

    /** A line of talk after Rank Up: [onTalk] answers a touch on it. */
    private fun talkAfterRankUp(width: Int = BattleLayout.PC_W, isStill: Boolean = false, onTalk: (FakeBattle) -> Unit): Pair<FakeBattle, StopReason> {
        val f = FakeBattle(BattleScreen.TAP_CLOSE, width)
        f.arrow = { if (f.screen != null) null else if (isStill) 519 else 517 + f.pictures % 4 }
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.TAP_CLOSE -> f.screen = BattleScreen.RANK_UP
                BattleScreen.RANK_UP -> f.screen = null
                null -> onTalk(f)
                BattleScreen.NEW_ALLY -> f.screen = BattleScreen.INVENTORY_FULL
                else -> {}
            }
        }
        f.battleStep = 0
        return f to BattleBot(f.io, BattleSettings(runs = 1, tapOffset = true), vision = f.vision, random = Random(9)).run()
    }

    @Test
    fun talk_twoLinesThenTheNewAllyIsConfirmed() {
        for (width in listOf(BattleLayout.PC_W, 1200)) {
            val (f, reason) = talkAfterRankUp(width) { if (++it.lineOfTalk == 2) it.screen = BattleScreen.NEW_ALLY }
            assertEquals(StopReason.BATTLE_FAILED, reason)
            assertEquals(listOf(BattleScreen.TAP_CLOSE, BattleScreen.RANK_UP, null, null, BattleScreen.NEW_ALLY), f.taps.map { it.state })
            val (x, y) = f.layout.ptC(BattleLayout.TALK_TAP)
            val talk = f.taps.filter { it.state == null }
            assertTrue("$talk", talk.all { abs(it.x - x) <= BattleLayout.TALK_SPREAD.first && abs(it.y - y) <= BattleLayout.TALK_SPREAD.second })
            val (allyX, allyY) = f.layout.ptR(BattleLayout.NEW_ALLY_CONFIRM)
            assertTrue(abs(f.taps.last().x - allyX) <= BattleLayout.TAP_OFFSET.first && abs(f.taps.last().y - allyY) <= BattleLayout.TAP_OFFSET.second)
            assertEquals(2, f.logs.count { it.key == "log_battle_talk_next" })
            assertEquals(1, f.logs.count { it.key == "log_battle_new_ally" })
        }
    }

    @Test
    fun talk_markThatDoesNotMoveIsNotTapped() {
        val (f, reason) = talkAfterRankUp(isStill = true) {}
        assertEquals(StopReason.BATTLE_UNKNOWN, reason)
        assertEquals(0, f.cutsceneTaps())
        assertEquals(0, f.logs.count { it.key == "log_battle_talk_next" })
    }

    @Test
    fun talk_withoutAnswerStopsAfterThreeTaps() {
        val (f, reason) = talkAfterRankUp {}
        assertEquals(StopReason.BATTLE_FAILED, reason)
        assertEquals(RunWaits.TAPS, f.cutsceneTaps())
        assertTrue("${f.diagTags}", "stuck_talk" in f.diagTags)
    }

    @Test
    fun newAlly_isAStartScreen() {
        val f = FakeBattle(BattleScreen.NEW_ALLY)
        f.onTap = { f.screen = BattleScreen.INVENTORY_FULL }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.taps.size)
        assertEquals(1, f.logs.count { it.key == "log_battle_new_ally" })
    }

    @Test
    fun cutscene_theFingerGoesUpAtOnce() {
        val reasons = listOf<Pair<String, (FakeBattle, BattleBot) -> Unit>>(
            "stop now" to { _, bot -> bot.stopNow() },
            "another window" to { f, _ -> f.gameOnTop = false; f.awayPackage = ForegroundGate.NO_SERVICE },
            "a touch" to { f, bot -> f.isTouched = true; f.onSleep = { bot.stopNow() } },
            "an error" to { f, _ -> f.onTick = { f.onTick = null; throw BotError(StopReason.CAPTURE_STOPPED) } },
        )
        for ((why, happens) in reasons) {
            val f = FakeBattle(BattleScreen.SUPPORTER)
            f.onTap = { tap -> if (tap.state == BattleScreen.SUPPORTER) f.screen = null else f.hint = 0.95 }
            val bot = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision)
            var isDone = false
            f.onHold = { down ->
                f.ring = 0.95
                if (down >= 1_000L && !isDone) { isDone = true; happens(f, bot) }
            }
            val reason = bot.run()
            assertTrue(why, isDone)
            assertFalse(why, f.isFingerDown)
            assertEquals(why, 1, f.holds.size)
            assertTrue("$why ${f.holds}", f.holds[0] in 1_000L..1_000L + LongPress.PIECE_MS)
            assertEquals(why, 0, f.logs.count { it.key == "log_battle_cutscene" })
            val expected = when (why) {
                "another window" -> StopReason.A11Y_DISCONNECTED
                "an error" -> StopReason.CAPTURE_STOPPED
                else -> StopReason.USER
            }
            assertEquals(why, expected, reason)
        }
    }

    /** After a touch the player may hold the screen as well: a second press would cut that off. */
    @Test
    fun cutscene_afterATouchThePlayerCanFinishAHold() {
        for (playerSkips in listOf(true, false)) {
            val f = FakeBattle(BattleScreen.SUPPORTER)
            f.onTap = { tap -> if (tap.state == BattleScreen.SUPPORTER) f.screen = null else f.hint = 0.95 }
            var touchedAt: Long? = null
            var againAt: Long? = null
            f.onHold = { down ->
                val at = touchedAt
                when {
                    at == null -> if (down >= 1_000L) { touchedAt = f.clock.t; f.isTouched = true }
                    againAt == null -> againAt = f.clock.t
                    down >= 2_900L -> f.screen = BattleScreen.INVENTORY_FULL
                }
            }
            f.onTick = { touchedAt?.let { if (playerSkips && f.clock.t - it >= 3_700L) f.screen = BattleScreen.INVENTORY_FULL } }
            assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("$playerSkips", if (playerSkips) 1 else 2, f.holds.size)
            againAt?.let { assertTrue("${it - touchedAt!!}", it - touchedAt!! >= BattleBot.CUTSCENE_HOLD + RunWaits.ANSWER_WAIT) }
            assertEquals("$playerSkips", 1, f.logs.count { it.key == "log_battle_cutscene" })
        }
    }

    @Test
    fun cutscene_waitStartsAtTheFirstUnknownPicture() {
        val slow = FakeBattle(BattleScreen.STAGE)
        var unknownAt = 0L
        slow.onTap = { tap ->
            if (tap.state == BattleScreen.STAGE && slow.taps.size == 2) { slow.screen = null; unknownAt = slow.clock.t }
        }
        val covered = FakeBattle(BattleScreen.SUPPORTER)
        var coveredAt = Long.MAX_VALUE
        covered.onTap = { tap ->
            if (tap.state == BattleScreen.SUPPORTER) { covered.screen = BattleScreen.COVERED; coveredAt = covered.clock.t }
        }
        covered.onTick = {
            if (covered.screen == BattleScreen.COVERED && covered.clock.t - coveredAt >= 10_000L) {
                covered.screen = null
                unknownAt = covered.clock.t
            }
        }
        for ((name, f) in listOf("second tap" to slow, "covered" to covered)) {
            val onOther = f.onTap
            var firstAfter: Long? = null
            f.onTap = { tap ->
                onOther?.invoke(tap)
                if (tap.state == null && firstAfter == null) firstAfter = f.clock.t - unknownAt
            }
            assertEquals(name, StopReason.BATTLE_UNKNOWN, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals(name, RunWaits.TAPS, f.cutsceneTaps())
            assertTrue("$name $firstAfter", firstAfter!! >= BattleBot.CUTSCENE_AFTER)
        }
    }

    @Test
    fun story_stageThatIsOnlyACutscene_goesOnToTheNextStage() {
        val f = FakeBattle(BattleScreen.STAGE)
        var stageTaps = 0
        fun onOther(tap: TapRecord) {
            when (tap.state) {
                BattleScreen.STAGE -> if (++stageTaps == 1) {
                    f.playsCutscene(BattleScreen.STAGE)
                    val skip = f.onHold
                    f.onHold = { down -> skip?.invoke(down); if (f.screen == BattleScreen.STAGE) f.stageTitleId++ }
                } else f.screen = BattleScreen.READY
                BattleScreen.READY -> f.screen = BattleScreen.CLEAR
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                else -> {}
            }
        }
        f.onTap = ::onOther
        assertEquals(StopReason.BATTLE_DONE, BattleBot(f.io, BattleSettings(runs = 1, story = true), vision = f.vision).run())
        assertEquals(2, stageTaps)
        assertEquals(1, f.logs.count { it.key == "log_battle_cutscene" })
        assertEquals(1, f.logs.count { it.key == "log_battle_next_stage" })
    }

    @Test
    fun cancelConfirm_isConfirmedOnlyAsTheAnswerToSkip() {
        for (first in listOf(BattleScreen.SUPPORTER, BattleScreen.SKIP, BattleScreen.SKIP_TUTORIAL)) {
            val f = FakeBattle(BattleScreen.SUPPORTER)
            f.asksToSkip = false
            f.onTap = { tap ->
                f.screen = when {
                    tap.state == BattleScreen.SUPPORTER && first != BattleScreen.SUPPORTER -> first
                    tap.state == BattleScreen.STORY_SKIP -> BattleScreen.INVENTORY_FULL
                    else -> BattleScreen.STORY_SKIP
                }
            }
            val reason = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
            val isAnswer = first != BattleScreen.SUPPORTER
            assertEquals("$first", if (isAnswer) 1 else 0, f.taps.count { it.state == BattleScreen.STORY_SKIP })
            assertEquals("$first", if (isAnswer) StopReason.BATTLE_FAILED else StopReason.BATTLE_UNKNOWN, reason)
            assertTrue("$first", (if (isAnswer) "inventory_full" else "unknown_popup") in f.diagTags)
        }
        // A known screen in between, or the answer itself, closes the question.
        for (between in listOf(BattleScreen.STAGE, BattleScreen.STORY_SKIP)) {
            val f = FakeBattle(BattleScreen.SUPPORTER)
            f.asksToSkip = false
            f.onTap = { tap ->
                f.screen = when (tap.state) {
                    BattleScreen.SUPPORTER -> BattleScreen.SKIP
                    BattleScreen.SKIP -> between
                    BattleScreen.STORY_SKIP -> BattleScreen.QUICK
                    else -> BattleScreen.STORY_SKIP
                }
            }
            assertEquals("$between", StopReason.BATTLE_UNKNOWN, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
            assertEquals("$between", if (between == BattleScreen.STORY_SKIP) 1 else 0, f.taps.count { it.state == BattleScreen.STORY_SKIP })
        }
    }

    @Test
    fun okPopup_isClosedAndLogged() {
        val f = FakeBattle(BattleScreen.OK_POPUP)
        val since = f.clock.t
        f.onTap = { tap ->
            assertTrue("${f.clock.t - since}", f.clock.t - since >= 1_000L)
            if (tap.state == BattleScreen.OK_POPUP) {
                assertEquals(BattleLayout.OK_POPUP_BTN, Pair(tap.x.toInt(), tap.y.toInt()))
                f.screen = BattleScreen.INVENTORY_FULL
            }
        }
        assertEquals(StopReason.BATTLE_FAILED, BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run())
        assertEquals(1, f.taps.size)
        assertEquals(1, f.logs.count { it.key == "log_battle_ok_popup" })
    }

    @Test
    fun wantedPoster_isConfirmedAfterTheResultAndAtStart() {
        for ((first, width) in listOf(BattleScreen.READY to 960, BattleScreen.WANTED_POSTER to 960, BattleScreen.READY to 1200)) {
            val f = FakeBattle(first, width)
            val steps = mapOf(
                BattleScreen.READY to null,
                BattleScreen.CLEAR to BattleScreen.RESULT,
                BattleScreen.RESULT to BattleScreen.WANTED_POSTER,
                BattleScreen.WANTED_POSTER to BattleScreen.TRY_AGAIN,
                BattleScreen.TRY_AGAIN to BattleScreen.READY,
            )
            var ticks = 0
            f.onTap = { tap -> if (tap.state in steps) f.screen = steps[tap.state] }
            f.onTick = { if (f.screen == null && ++ticks % 3 == 0) f.screen = BattleScreen.CLEAR }
            assertEquals("$first", StopReason.BATTLE_DONE, BattleBot(f.io, BattleSettings(runs = 2), vision = f.vision).run())
            val confirms = f.taps.filter { it.state == BattleScreen.WANTED_POSTER }
            assertEquals("$first", if (first == BattleScreen.WANTED_POSTER) 3 else 2, confirms.size)
            assertTrue("$confirms", confirms.all { Pair(it.x.toInt(), it.y.toInt()) == f.layout.ptC(BattleLayout.WANTED_CONFIRM) })
            assertEquals("$first", confirms.size, f.logs.count { it.key == "log_battle_wanted_poster" })
            assertEquals("$first", 2, f.taps.count { it.state == BattleScreen.RESULT })
        }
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

    @Test
    fun rankUp_dismissesWithOffset_andLogs() {
        val f = FakeBattle(BattleScreen.READY)
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> f.screen = BattleScreen.RANK_UP
                BattleScreen.RANK_UP -> f.screen = BattleScreen.CLEAR
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.TRY_AGAIN
                BattleScreen.TRY_AGAIN -> f.screen = BattleScreen.READY
                else -> {}
            }
        }
        val bot = BattleBot(f.io, BattleSettings(runs = 1, tapOffset = true), vision = f.vision, random = Random(7))
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        val ruTaps = f.taps.filter { it.state == BattleScreen.RANK_UP }
        assertEquals(1, ruTaps.size)
        val dx = ruTaps[0].x - BattleLayout.RANK_UP_TAP.first
        val dy = ruTaps[0].y - BattleLayout.RANK_UP_TAP.second
        assertTrue(kotlin.math.abs(dx) <= BattleLayout.RANK_UP_SPREAD.first)
        assertTrue(kotlin.math.abs(dy) <= BattleLayout.RANK_UP_SPREAD.second)
        assertEquals(1, f.logs.count { it.key == "log_battle_rank_up" })
    }

    @Test
    fun rankUp_stuckAfterThreeTaps_fails() {
        val f = FakeBattle(BattleScreen.READY)
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.READY -> f.screen = BattleScreen.RANK_UP
                else -> {}
            }
        }
        val reason = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
        assertEquals(StopReason.BATTLE_FAILED, reason)
        assertEquals(3, f.taps.count { it.state == BattleScreen.RANK_UP })
    }

    @Test
    fun rankUp_notAStartScreen() {
        val f = FakeBattle(BattleScreen.RANK_UP)
        val reason = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
        assertEquals(StopReason.BATTLE_UNKNOWN, reason)
        assertEquals(0, f.taps.size)
    }

    @Test
    fun skipTutorialThenQuickMenu_inStory_dismissesBothAndLogs() {
        val f = FakeBattle(BattleScreen.STAGE)
        f.onTap = { tap ->
            when (tap.state) {
                BattleScreen.STAGE -> f.screen = BattleScreen.READY
                BattleScreen.READY -> f.screen = BattleScreen.CLEAR
                BattleScreen.CLEAR -> f.screen = BattleScreen.RESULT
                BattleScreen.RESULT -> f.screen = BattleScreen.SKIP_TUTORIAL
                BattleScreen.SKIP_TUTORIAL -> f.screen = BattleScreen.QUICK_MENU
                BattleScreen.QUICK_MENU -> f.screen = BattleScreen.STAGE
                else -> {}
            }
        }
        val bot = BattleBot(f.io, BattleSettings(runs = 1, story = true), vision = f.vision)
        val reason = bot.run()
        assertEquals(StopReason.BATTLE_DONE, reason)
        assertEquals(1, f.taps.count { it.state == BattleScreen.SKIP_TUTORIAL })
        assertEquals(1, f.taps.count { it.state == BattleScreen.QUICK_MENU })
        assertEquals(1, f.logs.count { it.key == "log_battle_skip_tutorial" })
        assertEquals(1, f.logs.count { it.key == "log_battle_quick_menu_close" })
    }

    @Test
    fun skipTutorialAndQuickMenu_stuckAfterThreeTaps_fail() {
        for (stuck in listOf(BattleScreen.SKIP_TUTORIAL, BattleScreen.QUICK_MENU)) {
            val f = FakeBattle(BattleScreen.READY)
            f.onTap = { tap ->
                if (tap.state == BattleScreen.READY) f.screen = stuck
            }
            val reason = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
            assertEquals(stuck.id, StopReason.BATTLE_FAILED, reason)
            assertEquals(stuck.id, 3, f.taps.count { it.state == stuck })
        }
    }

    @Test
    fun skipTutorialAndQuickMenu_notStartScreens() {
        for (start in listOf(BattleScreen.SKIP_TUTORIAL, BattleScreen.QUICK_MENU)) {
            val f = FakeBattle(start)
            val reason = BattleBot(f.io, BattleSettings(runs = 1), vision = f.vision).run()
            assertEquals(start.id, StopReason.BATTLE_UNKNOWN, reason)
            assertEquals(start.id, 0, f.taps.size)
        }
    }

    private companion object {
        val NPC = Pair(435, 210)
    }
}
