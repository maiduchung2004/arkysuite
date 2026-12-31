package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot.UpgradeVerdict
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.text.Level
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.time.ZoneId
import java.time.ZoneOffset
import kotlin.math.abs
import kotlin.random.Random

class IdleForgeBotTest {
    @Test fun lossBeforeOrDuringGameWaitStopsWithoutImages() {
        for (immediate in listOf(true, false)) {
            val g = FakeForge()
            g.onTop = false
            if (immediate) g.offTopPackage = ForegroundGate.NO_SERVICE
            g.onSleep = { g.offTopPackage = ForegroundGate.NO_SERVICE }
            val r = run(g, 3000)
            assertEquals(StopReason.A11Y_DISCONNECTED, r.reason)
            assertEquals(!immediate, g.hasLog("wait_forge_game"))
            assertTrue(r.acts.isEmpty())
            assertFalse("dump_error" in g.diagTags)
        }
    }

    @get:Rule
    val timeout: Timeout = Timeout.seconds(60)

    private class Run(val g: FakeForge, val bot: IdleForgeBot, val reason: StopReason) {
        val acts get() = g.acts()
        override fun toString() = "acts=$acts reason=$reason args=${bot.stopArgs} violations=${g.violations} stats=${bot.stats}"
    }

    private fun run(g: FakeForge, timeoutMs: Long = 15_000, stopTwice: Boolean = false,
                    settings: ForgeSettings = ForgeSettings(checkEverySec = 0.3), randomDelay: Boolean = false,
                    randomOffset: Boolean = false, seed: Int = 7, store: ForgeDayStore = MemoryDayStore(),
                    zone: ZoneId = ZoneOffset.UTC, setup: (IdleForgeBot) -> Unit = {}, onStats: (ForgeStats) -> Unit = {},
                    until: ((FakeForge, IdleForgeBot) -> Boolean)? = null): Run {
        lateinit var bot: IdleForgeBot
        val deadline = g.clock.t + timeoutMs
        var stopped = false
        val prev = g.onTime
        g.onTime = {
            prev()
            if (!stopped && (g.clock.t > deadline || until?.invoke(g, bot) == true)) {
                stopped = true
                bot.stop()
                if (stopTwice) bot.stopNow()
            }
            if (g.clock.t > deadline + 600_000) throw AssertionError("the bot did not stop")
        }
        bot = IdleForgeBot(g.io, g.vision, settings, Random(seed), onStats = onStats, randomDelay = randomDelay,
            randomOffset = randomOffset, dayStore = store, zone = zone)
        setup(bot)
        val reason = bot.run()
        noRetryTaps(g)
        return Run(g, bot, reason)
    }

    private fun noRetryTaps(g: FakeForge) {
        val retry = listOf(g.mainForbidden.getValue("retry_popup"), g.mainForbidden.getValue("retry_run"))
        for (t in g.taps) {
            if (g.retryAllowed.any { it === t }) continue
            assertFalse("Retry tapped: $t", retry.any { it.contains(t.x, t.y) })
        }
        assertTrue("allowed Retry off the lost popup: ${g.retryAllowed}", g.retryAllowed.all { it.state == "challenge_failed" })
        assertTrue("tap during a Challenge: ${g.taps}", g.taps.none { it.state in setOf("intro", "run", "countdown") })
    }

    private fun clean(r: Run) = assertTrue("violations ${r.g.violations}", r.g.violations.isEmpty())

    @Test
    fun t01_sellOnce() = both { wide ->
        val r = run(FakeForge(full = true, wide = wide), 10_000, settings = s(upgrade = false)) { g, b -> b.stats.sold == 1 && g.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, r.bot.stats.sold)
        assertEquals(StopReason.USER, r.reason)
        assertTrue(r.g.hasLog("log_forge_sold", "1"))
        clean(r)
    }

    @Test
    fun sellAt_countReachesLimit_sellsOnce() = both { wide ->
        val r = run(FakeForge(count = 120, wide = wide), 10_000, settings = s(upgrade = false, sellAt = 100)) { g, b ->
            b.stats.sold == 1 && g.state == "main"
        }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, r.g.sells)
        assertEquals(StopReason.USER, r.reason)
        assertTrue(r.g.logKeys().toString(), r.g.hasLog("log_forge_storage_at", "120", "100"))
        assertFalse(r.g.hasLog("log_forge_storage_full"))
        assertTrue(r.g.hasLog("log_forge_sold", "1"))
        clean(r)
    }

    @Test
    fun sellAt_exactlyAtLimit_sells() {
        val r = run(FakeForge(count = 100), 10_000, settings = s(upgrade = false, sellAt = 100)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
    }

    @Test
    fun sellAt_belowLimit_noSell() = both { wide ->
        val r = run(FakeForge(count = 99, wide = wide), 5_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.USER, r.reason)
    }

    @Test
    fun sellAt_limitAboveCapacity_onlyFullSells() {
        val r = run(FakeForge(count = 300, cap = 300), 5_000, settings = s(upgrade = false, sellAt = 500))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        val r2 = run(FakeForge(full = true, count = 300, cap = 300), 10_000, settings = s(upgrade = false, sellAt = 500)) { _, b ->
            b.stats.sold == 1
        }
        assertEquals(r2.toString(), listOf("storage", "sell_all"), r2.acts)
        assertTrue(r2.g.hasLog("log_forge_storage_full"))
    }

    @Test
    fun sellAt_unreadableLine_noSell() {
        val g = FakeForge(count = 250)
        g.countHidden = { true }
        val r = run(g, 5_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.USER, r.reason)
    }

    @Test
    fun sellAt_zero_keepsOldBehaviour() {
        val r = run(FakeForge(count = 299), 5_000, settings = s(upgrade = false, sellAt = 0))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        val r2 = run(FakeForge(full = true, count = 299), 10_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r2.toString(), listOf("storage", "sell_all"), r2.acts)
        assertTrue(r2.g.hasLog("log_forge_storage_full"))
        assertFalse(r2.g.hasLog("log_forge_storage_at"))
    }

    @Test
    fun sellAt_defaultIs30() {
        assertEquals(30, ForgeSettings().sellAt)
    }

    @Test
    fun sellAt_sellOff_noSell() {
        val r = run(FakeForge(count = 200, full = true), 5_000, settings = s(sell = false, upgrade = false, sellAt = 100))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
    }

    @Test
    fun sellAt_fullWins_fullLogAndCheck() {
        val r = run(FakeForge(full = true, count = 300, sellKeepsCount = true), 10_000, settings = s(upgrade = false, sellAt = 100)) { _, b ->
            b.stats.sold == 1
        }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertTrue(r.g.hasLog("log_forge_storage_full"))
        assertEquals(StopReason.USER, r.reason)
    }

    @Test
    fun sellAt_countNotLower_stopsWithoutSecondSellAll() = both { wide ->
        val r = run(FakeForge(count = 150, sellKeepsCount = true, wide = wide), 10_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), StopReason.FORGE_SELL_NOT_LESS, r.reason)
        assertEquals(listOf("150"), r.bot.stopArgs)
        assertEquals(1, r.g.sells)
        assertEquals(0, r.bot.stats.sold)
        assertTrue(r.g.diagTags.toString(), "sell_not_less" in r.g.diagTags)
    }

    @Test
    fun sellAt_lineUnreadableAfterSell_counts() {
        val g = FakeForge(count = 150)
        var sold = false
        g.countHidden = { sold }
        val prev = g.onTime
        g.onTime = { prev(); if (g.sells > 0) sold = true }
        val r = run(g, 10_000, settings = s(upgrade = false, sellAt = 100)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(1, r.bot.stats.sold)
    }

    @Test
    fun sellAt_lineCoveredAtRecheck_looksAgainThenTaps() {
        val g = FakeForge(count = 120)
        g.countHidden = { it % 2 == 1 }
        val r = run(g, 10_000, settings = s(upgrade = false, sellAt = 100)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun sellAt_lineStaysCoveredAtRecheck_noTapNoStop() {
        val g = FakeForge(count = 120)
        g.countHidden = { it > 0 }
        val r = run(g, 8_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
    }

    @Test
    fun sellAt_lineDropsBelowAtRecheck_noTapNoStop() {
        val g = FakeForge(count = 120)
        g.onGrab = { if (g.countReads >= 1) g.count = 3 }
        val r = run(g, 5_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
    }

    @Test
    fun full_goneAtRecheck_lookAgain_noTapNoStop() {
        val g = FakeForge(full = true, count = 50)
        var n = 0
        g.onGrab = { if (++n == 3) g.full = false }
        val r = run(g, 5_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(1, traced(g, "tap storage held back: main on screen, doing it later"))
    }

    private fun traces(g: FakeForge) = g.logs.filter { it.key == "trace" }.map { it.args.single() }

    @Test
    fun aStorageNumberItCannotReadIsSaidOnce() {
        val g = FakeForge(count = 212)
        g.countHidden = { true }
        val r = run(g, 20_000, settings = s(upgrade = false, sellAt = 30))
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(traces(g).toString(), 1, traces(g).count { it.startsWith("storage number not read for ") })
    }

    @Test
    fun firstTapAfterASale_waitsFromTheMomentTheForgeShows() {
        for (delay in listOf(0L, 2_000L)) {
            val g = FakeForge(full = true, cards = listOf(1 to 1), sellDelay = delay)
            val r = run(g, 30_000) { _, b -> b.stats.upgrades == 1 }
            assertEquals(r.toString(), listOf("storage", "sell_all", "upgrade_btn", "buy 1"), r.acts.take(4))
            val afterShown = g.times[2] - g.times[1] - delay
            assertTrue("$delay: $afterShown", afterShown in IdleForgeBot.SALE_SETTLE..IdleForgeBot.SALE_SETTLE + 400)
        }
    }

    @Test
    fun theSaleLineSaysWhatProvedIt() {
        val byNumber = FakeForge(count = 212)
        run(byNumber, 20_000, settings = s(upgrade = false, sellAt = 30)) { _, b -> b.stats.sold == 1 }
        assertTrue(traces(byNumber).toString(), traces(byNumber).any { it.startsWith("sale before=212 after=") && it.endsWith("proven by=number, taps=1") })
        val byMark = FakeForge(full = true)
        run(byMark, 20_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertTrue(traces(byMark).toString(), traces(byMark).any { it.startsWith("sale before=full after=not full ") && "proven by=the full mark is gone" in it })
    }

    @Test
    fun aFailureStopSaysWhatWasTappedAndWhy() {
        val g = FakeForge(full = true, dropStorageTaps = 9)
        val r = run(g, 60_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.FORGE_NO_EFFECT, r.reason)
        for (n in 1..IdleForgeBot.TAPS) assertEquals(traces(g).toString(), 1, unanswered(g, "storage", n))
        val stop = traces(g).single { it.startsWith("stop ") }
        assertTrue(stop, stop.startsWith("stop code=${StopReason.FORGE_NO_EFFECT.key} screen=main last tap=storage ") && "cause=storage_not_open" in stop)
    }

    @Test
    fun nothingToDoIsOnlySaidAgainAsAStep() {
        val g = FakeForge()
        val began = g.clock.t
        var popped = false
        g.onGrab = {
            if (g.clock.t - began > 3_000 && !popped) {
                popped = true
                g.state = "levelup"
            }
        }
        run(g, 8_000, settings = s(upgrade = false)) { f, _ -> f.logs.count { it.key == "log_forge_idle" } == 2 }
        assertEquals(listOf(Level.INFO, Level.STEP), g.logs.filter { it.key == "log_forge_idle" }.map { it.level })
    }

    @Test
    fun aLaterScreenIsNoAnswerToATapThatChangedNoScreen() {
        val g = FakeForge(fever = "100")
        val began = g.clock.t
        g.onGrab = { if (g.clock.t - began > 5_000) g.state = "levelup" }
        run(g, 8_000, settings = s(upgrade = false))
        assertEquals(traces(g).toString(), 1, traces(g).count { it.startsWith("FEVER took effect after ") && it.endsWith(" ms, try 1/3") })
        assertTrue(traces(g).toString(), traces(g).any { it.startsWith("screen levelup after ") })
    }

    @Test
    fun full_goneAtRecheck_lineCovered_noTapNoStop() {
        val g = FakeForge(full = true, count = 150)
        g.countHidden = { true }
        var n = 0
        g.onGrab = { if (++n == 3) g.full = false }
        val r = run(g, 5_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
    }

    @Test
    fun t02_storageStaysOpen_tapToClose() {
        val r = run(FakeForge(full = true, sellStays = true), 20_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all", "tap_close"), r.acts)
        assertEquals(1, r.g.sells)
        clean(r)
    }

    @Test
    fun t03_slowServer_noSecondSellAll() {
        val r = run(FakeForge(full = true, sellDelay = 1_500), 10_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(1, r.g.sells)
        assertEquals(1, r.bot.stats.sold)
        assertFalse(r.toString(), "tap_close" in r.acts)
        clean(r)
    }

    private fun traced(g: FakeForge, msg: String) = g.logs.count { it.key == "trace" && it.args == listOf(msg) }

    private fun unanswered(g: FakeForge, button: String, tries: Int) = g.logs.count {
        it.key == "trace" && it.args.single().run { startsWith("no answer to $button in ") && endsWith(" s, try $tries/${IdleForgeBot.TAPS}, picture still for 0.0 s") }
    }

    @Test
    fun storageTapIgnored_tapAgain_sells() = both { wide ->
        val g = FakeForge(full = true, dropStorageTaps = 1, wide = wide)
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "storage", "sell_all"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(1, r.bot.stats.sold)
        assertEquals(1, unanswered(g, "storage", 1))
        assertEquals(1, g.logs.count { it.key == "log_forge_storage_full" })
        val (t1, t2) = g.taps.filter { it.state == "main" }.map { it.at }
        assertTrue("taps at $t1, $t2", t2 - t1 >= IdleForgeBot.ANSWER_WAIT)
        clean(r)
    }

    @Test
    fun storageTapIgnored_sellAt_tapAgain_sells() {
        val g = FakeForge(count = 120, dropStorageTaps = 1)
        val r = run(g, 15_000, settings = s(upgrade = false, sellAt = 100)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "storage", "sell_all"), r.acts)
        assertEquals(1, g.logs.count { it.key == "log_forge_storage_at" })
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun storageTapIgnoredThreeTimes_noEffect() = both { wide ->
        val g = FakeForge(full = true, dropStorageTaps = 99, wide = wide)
        val r = run(g, 30_000, settings = s(upgrade = false))
        assertEquals(r.toString(), List(IdleForgeBot.TAPS) { "storage" }, r.acts)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf(IdleForgeBot.W_STORAGE, "3"), r.bot.stopArgs)
        val at = g.taps.map { it.at }
        for (i in 1 until at.size) assertTrue("taps at $at", at[i] - at[i - 1] >= IdleForgeBot.ANSWER_WAIT)
        assertTrue(g.clock.t - at.last() in IdleForgeBot.ANSWER_WAIT..IdleForgeBot.ANSWER_WAIT + 1_000)
        clean(r)
    }

    @Test
    fun storageTapIgnored_countLower_noSecondTapNoError() {
        val g = FakeForge(count = 120, dropStorageTaps = 1)
        g.tapResult = { name -> if (name == "storage") g.count = 3; TapResult.COMPLETED }
        val r = run(g, 8_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), listOf("storage"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(1, traced(g, "storage no longer due after the ignored tap: not selling now"))
        assertEquals(0, unanswered(g, "storage", 1))
    }

    @Test
    fun storageTapIgnored_levelUpInstead_noSecondTap() {
        val g = FakeForge(full = true, dropStorageTaps = 1)
        var shown = false
        g.onGrab = { if (!shown && g.acts() == listOf("storage")) { shown = true; g.state = "levelup" } }
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "tap_close", "storage", "sell_all"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(0, unanswered(g, "storage", 1))
        clean(r)
    }

    @Test
    fun storageTapIgnored_stopPressed_noSecondTap() {
        val g = FakeForge(full = true, dropStorageTaps = 1)
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, _ -> f.acts() == listOf("storage") }
        assertEquals(r.toString(), listOf("storage"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(1, traced(g, "storage did not open and Stop was pressed: not tapping again"))
    }

    @Test
    fun storageTapIgnored_lineCovered_noSecondTapNoError() {
        val g = FakeForge(count = 120, dropStorageTaps = 1)
        var tapped = false
        g.tapResult = { name -> if (name == "storage") tapped = true; TapResult.COMPLETED }
        g.countHidden = { tapped }
        val r = run(g, 8_000, settings = s(upgrade = false, sellAt = 100))
        assertEquals(r.toString(), listOf("storage"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
    }

    @Test
    fun storageTapIgnored_fullGone_noSecondTapNoError() {
        val g = FakeForge(full = true, dropStorageTaps = 1)
        g.tapResult = { name -> if (name == "storage") g.full = false; TapResult.COMPLETED }
        val r = run(g, 8_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("storage"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
    }

    @Test
    fun storageOpensLate_noSecondTap() {
        val g = FakeForge(full = true, dropStorageTaps = 1)
        var opened = false
        g.onGrab = {
            if (!opened && unanswered(g, "storage", 1) == 1) { opened = true; g.state = "storage" }
        }
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        clean(r)
    }

    @Test
    fun sellAllIgnored_pressAgain_sells() = both { wide ->
        val g = FakeForge(full = true, dropSellTaps = 1, wide = wide)
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all", "sell_all"), r.acts)
        assertEquals(1, r.bot.stats.sold)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(1, unanswered(g, "Sell All", 1))
        val (t1, t2) = g.taps.filter { it.state == "storage" }.map { it.at }
        assertTrue("presses at $t1, $t2", t2 - t1 >= IdleForgeBot.ANSWER_WAIT)
        clean(r)
    }

    @Test
    fun sellAllRetryThatIsNotSent_saysWhy() {
        for ((stop, reason) in listOf(true to "stop asked or time is up", false to "the last picture does not allow it")) {
            val g = FakeForge(full = true, dropSellTaps = 1)
            lateinit var bot: IdleForgeBot
            var sinceUnanswered = 0
            g.onGrab = {
                if (unanswered(g, "Sell All", 1) == 1 && ++sinceUnanswered == 1) {
                    if (stop) bot.stop() else { g.sells = 1; g.full = false; g.state = "main" }
                }
            }
            run(g, 20_000, settings = s(upgrade = false), setup = { bot = it }) { f, b -> b.stats.sold == 1 && f.state == "main" }
            assertEquals(traces(g).toString(), 1, g.acts().count { it == "sell_all" })
            assertEquals(traces(g).toString(), 1, traced(g, "tap Sell All held back: $reason"))
        }
    }

    @Test
    fun sellAllIgnored_storageStaysOpen_pressAgainThenTapToClose() {
        val g = FakeForge(full = true, sellStays = true, dropSellTaps = 1)
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all", "sell_all", "tap_close"), r.acts)
        assertEquals(1, g.sells)
        clean(r)
    }

    @Test
    fun sellAllTookEffect_popupStaysLong_noSecondPress() {
        val g = FakeForge(full = true, sellDelay = 3_000)
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, g.sellPresses)
        assertEquals(0, unanswered(g, "Sell All", 1))
        clean(r)
    }

    @Test
    fun sellAllAckSlowerThanFrames_shorterThanWait_noSecondPress() {
        val g = FakeForge(full = true, sellAckDelay = IdleForgeBot.ANSWER_WAIT - 1_000)
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, g.sellPresses)
        assertEquals(0, unanswered(g, "Sell All", 1))
        clean(r)
    }

    @Test
    fun sellAllAckSlowerThanWait_knownLimit_secondPressOnSale() {
        val g = FakeForge(full = true, sellAckDelay = IdleForgeBot.ANSWER_WAIT + 1_000)
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all", "sell_all"), r.acts)
        assertEquals(2, g.sellPresses)
        assertEquals(1, g.sells)
        assertEquals(1, r.bot.stats.sold)
        assertEquals(listOf("Sell All pressed again after the sale"), g.violations)
    }

    private fun closeAfterLastPress(g: FakeForge): Long {
        val acts = g.acts()
        return g.times[acts.lastIndexOf("tap_close")] - g.times[acts.lastIndexOf("sell_all")]
    }

    @Test
    fun sellAllWait_countsFromLastPress() {
        val g = FakeForge(full = true, sellStays = true, dropSellTaps = 2)
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all", "sell_all", "sell_all", "tap_close"), r.acts)
        val gap = closeAfterLastPress(g)
        assertTrue("gap $gap", gap >= IdleForgeBot.ANSWER_WAIT && gap < IdleForgeBot.ANSWER_WAIT + 1_500)
        val h = FakeForge(full = true, sellStays = true, dropSellTaps = 1)
        h.onGrab = {
            if (h.sells == 0 && unanswered(h, "Sell All", 1) == 1) { h.sells = 1; h.full = false }
        }
        val r2 = run(h, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r2.toString(), listOf("storage", "sell_all", "tap_close"), r2.acts)
        val gap2 = closeAfterLastPress(h)
        assertTrue("gap $gap2", gap2 >= IdleForgeBot.ANSWER_WAIT && gap2 < IdleForgeBot.ANSWER_WAIT * 2 + 1_500)
    }

    @Test
    fun sellAllDialog_noSecondPress() {
        val g = FakeForge(full = true, sellDialog = true)
        val r = run(g, 20_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, g.sellPresses)
    }

    @Test
    fun sellAllIgnoredThreeTimes_noEffect_neverFourthPress() = both { wide ->
        val g = FakeForge(full = true, dropSellTaps = 99, wide = wide)
        val r = run(g, 40_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("storage") + List(IdleForgeBot.TAPS) { "sell_all" }, r.acts)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf("Sell All", "3"), r.bot.stopArgs)
        assertEquals(IdleForgeBot.TAPS, g.sellPresses)
        assertEquals(0, g.sells)
        clean(r)
    }

    @Test
    fun sellAllIgnored_storageChangesBeforeSecondPress_noSecondPress() {
        val g = FakeForge(full = true, sellStays = true, dropSellTaps = 1)
        g.onGrab = {
            if (g.sells == 0 && unanswered(g, "Sell All", 1) == 1) {
                g.sells = 1; g.full = false
            }
        }
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all", "tap_close"), r.acts)
        assertEquals(1, g.sellPresses)
        clean(r)
    }

    @Test
    fun t04b_edgeArrowSkipped() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 2, 2 to 1, 3 to 0, 4 to 1, 5 to 0, 6 to 0, 7 to 1), wide = wide, edgeArrow = true)
        val r = run(g, 60_000) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 5 }
        assertEquals(r.toString(), 5, r.bot.stats.upgrades)
        assertTrue(r.toString(), r.reason == StopReason.USER)
        assertTrue("tap near the edge: ${g.taps}", g.taps.none { it.x < 20 })
        clean(r)
    }

    @Test
    fun t04_upgradeAll_resort_close() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 2, 2 to 1, 3 to 0, 4 to 1, 5 to 0, 6 to 0, 7 to 1), wide = wide)
        val r = run(g, 60_000) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 5 }
        val buys = r.acts.filter { it.startsWith("buy") }
        assertEquals(r.toString(), 5, r.bot.stats.upgrades)
        assertEquals(listOf("buy 1", "buy 1", "buy 2", "buy 4", "buy 7"), buys.sorted())
        assertEquals(List(5) { Level.BUY }, g.logs.filter { it.key == "log_forge_upgraded" }.map { it.level })
        assertEquals("upgrade_btn", r.acts.first())
        assertEquals("close_upgrade", r.acts.last())
        assertFalse(g.badge)
        clean(r)
    }

    @Test
    fun t05_buyWithoutEffect_threeTaps_stops() {
        val r = run(FakeForge(cards = listOf(1 to 3, 2 to 1), ignorePrice = true), 60_000)
        assertEquals(r.toString(), StopReason.FORGE_UPGRADE_NO_CHANGE, r.reason)
        assertEquals(listOf("3"), r.bot.stopArgs)
        assertTrue(r.bot.failed)
        assertEquals(List(IdleForgeBot.TAPS) { "buy 1" }, r.acts.filter { it.startsWith("buy") })
        assertTrue(r.g.diagTags.contains("dump_error"))
        clean(r)
    }

    @Test
    fun t06_nothingBuyable_openOnce_close_coolDown() {
        val g = FakeForge(cards = listOf(1 to 0, 2 to 0), forceBadge = true)
        val r = run(g, 60_000)
        assertEquals(r.toString(), listOf("upgrade_btn", "close_upgrade"), r.acts)
        assertTrue(g.hasLog("log_forge_upgrade_none", "2"))
        clean(r)
    }

    @Test
    fun t06b_firstUpgradeTapIgnored_tapAgain() {
        val r = run(FakeForge(cards = listOf(1 to 1), dropUpgradeTaps = 1), 30_000) { g, b -> g.state == "main" && b.stats.upgrades >= 1 }
        assertEquals(r.toString(), listOf("upgrade_btn", "upgrade_btn", "buy 1"), r.acts.take(3))
        assertEquals(1, r.bot.stats.upgrades)
        clean(r)
    }

    @Test
    fun t06c_upgradeIgnoredThreeTimes_stops() {
        val r = run(FakeForge(cards = listOf(1 to 1), dropUpgradeTaps = 99), 30_000)
        assertEquals(r.toString(), List(IdleForgeBot.TAPS) { "upgrade_btn" }, r.acts)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf("Upgrade", "3"), r.bot.stopArgs)
    }

    @Test
    fun t06d_blinkingArrows_stillBuyAll() {
        val g = FakeForge(cards = listOf(1 to 2, 2 to 1, 3 to 0), blink = true)
        val r = run(g, 80_000) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 3 }
        assertEquals(r.toString(), 3, r.bot.stats.upgrades)
        assertEquals("close_upgrade", r.acts.last())
        assertFalse(g.badge)
        clean(r)
    }

    private fun shiftingRow(g: FakeForge, moves: Int, sticky: Boolean = false): () -> Int {
        val extra = FakeForge.Card(9, 0)
        var armed = false
        var done = 0
        g.onPriceArrows = { if (done < moves) armed = true }
        g.onGrab = {
            if (armed) {
                armed = false
                done++
                when {
                    sticky -> { g.cards.forEach { it.level++ }; g.arrowsHidden = true }
                    g.cards.firstOrNull() === extra -> g.cards.removeAt(0)
                    else -> g.cards.add(0, extra)
                }
            } else g.arrowsHidden = false
        }
        return { done }
    }

    private fun movedTraces(g: FakeForge) =
        g.logs.count { it.key == "trace" && it.args == listOf("upgrade cards moved before the tap: looking again") }

    @Test
    fun upgradeCardsMovedBeforeTap_noTapNoStop_buysNext() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 1, 2 to 0, 3 to 1), wide = wide)
        val moves = shiftingRow(g, 1)
        val r = run(g, 60_000) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 2 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(1, moves())
        assertEquals(1, movedTraces(g))
        assertFalse(r.bot.failed)
        val buys = r.acts.filter { it.startsWith("buy") }
        assertEquals(r.toString(), listOf("buy 1", "buy 3"), buys)
        val firstBuy = g.taps.first { it.state == "upgrade" }
        assertTrue("tapped the old point: $firstBuy", firstBuy.x > g.cardX(1))
        assertEquals(2, r.bot.stats.upgrades)
        clean(r)
    }

    @Test
    fun upgradeCardsKeepMoving_lookAgain_noStop() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 1, 2 to 0, 3 to 1), wide = wide)
        shiftingRow(g, 99)
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertTrue(r.toString(), movedTraces(g) >= IdleForgeBot.UPGRADE_MOVED_RETRIES)
        assertTrue(g.diagTags.toString(), "screen_changed" !in g.diagTags)
        clean(r)
    }

    @Test
    fun upgradeCardsKeepMoving_stopsScreenChanged() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 1, 2 to 0, 3 to 1), wide = wide)
        shiftingRow(g, 9_999, sticky = true)
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.FORGE_SCREEN_CHANGED, r.reason)
        assertEquals(listOf(IdleForgeBot.W_UPGRADE_CARD), r.bot.stopArgs)
        assertTrue(r.bot.failed)
        assertEquals(IdleForgeBot.UPGRADE_MOVED_RETRIES, movedTraces(g))
        assertEquals(r.toString(), emptyList<String>(), r.acts.filter { it.startsWith("buy") })
        assertTrue(g.diagTags.toString(), "screen_changed" in g.diagTags)
        clean(r)
    }

    @Test
    fun t07_fever100_tapOnce() = both { wide ->
        val g = FakeForge(fever = "100", wide = wide)
        val r = run(g, 10_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertEquals("active", g.fever)
        clean(r)
    }

    @Test
    fun t08_feverNotReady_noTap() {
        for (fever in listOf("0", "active")) {
            val r = run(FakeForge(fever = fever), 1_200, settings = s(upgrade = false))
            assertEquals(r.toString(), emptyList<String>(), r.acts)
            assertEquals(StopReason.USER, r.reason)
        }
    }

    @Test
    fun t09_feverNoEffect_threeTaps_thenStop() {
        val r = run(FakeForge(fever = "100", ignoreFever = true), 30_000, settings = s(upgrade = false))
        assertEquals(r.toString(), List(IdleForgeBot.TAPS) { "fever" }, r.acts)
        assertEquals(StopReason.FORGE_FEVER_NO_EFFECT, r.reason)
        assertEquals(listOf("3"), r.bot.stopArgs)
        assertEquals(0, r.bot.stats.fevers)
    }

    @Test
    fun t09b_firstFeverTapIgnored_countedOnce() {
        val g = FakeForge(fever = "100", dropFeverTaps = 1)
        val r = run(g, 12_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever", "fever"), r.acts)
        assertEquals(1, r.bot.stats.fevers)
        assertEquals("active", g.fever)
        clean(r)
    }

    @Test
    fun t09c_tired_waitThenTapOnce() {
        val g = FakeForge(fever = "100", tiredFor = 2_000)
        val t0 = g.clock.t
        val r = run(g, 12_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertTrue(g.times[0] - t0 >= 2_000)
        assertTrue(g.clock.t - t0 < 6_000)
        clean(r)
    }

    @Test
    fun t09d_ringDrainsAsTapLands_noStop_tapAgainWhenRested() {
        val g = FakeForge(fever = "100", drainOnFeverTap = 2, drainFor = 1_500)
        val r = run(g, 20_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("fever", "fever", "fever"), r.acts)
        for (i in 1..2) assertTrue(r.toString(), g.times[i] - g.times[i - 1] >= IdleForgeBot.ANSWER_WAIT)
        assertEquals(1, r.bot.stats.fevers)
        assertEquals("active", g.fever)
        assertTrue(r.bot.toString(), g.logs.any { "Artena is tired, trying again" in it.args.joinToString() })
        clean(r)
    }

    @Test
    fun t09e_ignoredWhileTiredThreeTimes_stop() {
        for (drain in listOf(1_500L, 3_000L)) {
            val g = FakeForge(fever = "100", drainOnFeverTap = 9, drainFor = drain)
            val r = run(g, 30_000, settings = s(upgrade = false))
            assertEquals(r.toString(), StopReason.FORGE_FEVER_IGNORED_TIRED, r.reason)
            assertEquals(r.toString(), listOf(IdleForgeBot.FEVER_TIRED_MISSES.toString()), r.bot.stopArgs)
            assertEquals(r.toString(), listOf("fever", "fever", "fever"), r.acts)
            for (i in 1..2) assertTrue(r.toString(), g.times[i] - g.times[i - 1] >= drain)
            assertEquals(0, r.bot.stats.fevers)
            clean(r)
        }
    }

    @Test
    fun t09f_ignoredWhileRested_thenTiredBeforeSecondTap_countsAsTiredMiss() {
        val g = FakeForge(fever = "100", dropFeverTaps = 9)
        var handled = 0
        g.onGrab = {
            val n = g.logs.count { it.key == "trace" && it.args.single().startsWith("no answer to FEVER in ") }
            if (n > handled) {
                handled = n
                g.tiredUntil = g.clock.t + 1_500
            }
        }
        val r = run(g, 30_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.FORGE_FEVER_IGNORED_TIRED, r.reason)
        assertEquals(r.toString(), listOf(IdleForgeBot.FEVER_TIRED_MISSES.toString()), r.bot.stopArgs)
        assertEquals(r.toString(), listOf("fever", "fever", "fever"), r.acts)
        assertEquals(0, r.bot.stats.fevers)
        clean(r)
    }

    @Test
    fun t17e_lowStamina_noTap_thenTapOnce() {
        val g = FakeForge(fever = "100", lowStaminaFor = 1_500)
        val t0 = g.clock.t
        val r = run(g, 10_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertTrue(g.times[0] - t0 >= 1_500)
        clean(r)
    }

    private fun feverPause(g: FakeForge, pause: () -> Unit) {
        var done = false
        g.onSleep = {
            if (!done) {
                done = true
                pause()
            }
        }
    }

    private fun tracesWith(g: FakeForge, text: String) = g.logs.count { it.key == "trace" && text in it.args.joinToString() }

    @Test
    fun fever_theCheckedPictureIsTheOneTapped() = both { wide ->
        val g = FakeForge(fever = "100", wide = wide)
        var checked = 0
        var tapped = 0
        g.onGrab = { n -> if (tracesWith(g, "FEVER check") == 0) checked = n }
        g.tapResult = { tapped = g.grabs; TapResult.COMPLETED }
        val r = run(g, 10_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertEquals(checked, tapped)
        assertEquals(1, tracesWith(g, "FEVER check: stamina 620"))
        clean(r)
    }

    @Test
    fun fever_tiredInTheFirstPicture_leavesWithoutATapOrAMiss() = both { wide ->
        for (state in listOf("main", "countdown")) {
            val g = FakeForge(fever = "100", wide = wide)
            feverPause(g) { g.tiredUntil = g.clock.t + 1_000; g.state = state }
            g.onGrab = { if (tracesWith(g, "FEVER check") > 0) g.state = "main" }
            val r = run(g, 12_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
            assertEquals("$state $r", listOf("fever"), r.acts)
            assertEquals(state, 1, tracesWith(g, "FEVER check: stamina 0"))
            assertEquals(state, 1, traced(g, "tap FEVER held back: no longer needed"))
            assertEquals(state, 0, tracesWith(g, "looking again"))
            assertEquals(state, 0, tracesWith(g, "Artena is tired, trying again"))
            assertTrue(g.times[0] >= g.tiredUntil)
            clean(r)
        }
    }

    @Test
    fun fever_screenChangedBeforeTheTap_looksAgainThenTapsOnce() = both { wide ->
        val g = FakeForge(fever = "100", wide = wide)
        var back = Long.MAX_VALUE
        feverPause(g) { g.state = "countdown"; back = g.clock.t + 1_000 }
        g.onGrab = { if (g.clock.t >= back) g.state = "main" }
        val r = run(g, 12_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertEquals(1, tracesWith(g, "FEVER check"))
        assertEquals(1, tracesWith(g, "FEVER: the screen changed before the tap"))
        assertTrue(g.times[0] >= back)
        clean(r)
    }

    @Test
    fun fever_unknownScreenBeforeTheTap_noTap_evenWhenItReadsTired() = both { wide ->
        val g = FakeForge(fever = "100", wide = wide)
        feverPause(g) { g.state = "countdown" }
        g.onGrab = { if (tracesWith(g, "FEVER check") > 0) g.tiredUntil = Long.MAX_VALUE }
        val r = run(g, 40_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.FORGE_UNKNOWN_SCREEN, r.reason)
        assertEquals(r.toString(), listOf("30"), r.bot.stopArgs)
        assertEquals(0, g.tapperCalls)
    }

    @Test
    fun fever_tiredWhileLookingAgain_noTapUntilRested() = both { wide ->
        val g = FakeForge(fever = "100", wide = wide)
        var back = Long.MAX_VALUE
        feverPause(g) { g.state = "countdown"; back = g.clock.t + 500 }
        g.onGrab = {
            if (g.state == "countdown" && g.clock.t >= back) {
                g.state = "main"
                g.tiredUntil = g.clock.t + 1_500
            }
        }
        val r = run(g, 12_000, settings = s(upgrade = false)) { _, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), listOf("fever"), r.acts)
        assertEquals(1, traced(g, "tap FEVER held back: no longer needed"))
        assertTrue(g.times[0] >= g.tiredUntil)
        clean(r)
    }

    @Test
    fun t10_challengeLit_win_confirm_closeNextTier() = both { wide ->
        val g = FakeForge(dots = 4, lit = true, countdown = 600, runFor = 1_500, wide = wide)
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "confirm", "tap_close"), r.acts)
        assertEquals(1, r.bot.stats.challenges)
        assertEquals(0, r.bot.stats.challengeFails)
        assertEquals(StopReason.USER, r.reason)
        assertTrue(g.hasLog("log_forge_challenge_won", "1"))
        assertEquals(listOf("challenge"), g.clicks.filter { it.second == "tap_close" }.map { it.first })
        assertEquals(0, g.dots)
        clean(r)
    }

    @Test
    fun t10b_lost_back_retryAfterChallengeRetry_win() {
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "success"))
        val r = run(g, 200_000, settings = s(upgrade = false)) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        val a = r.acts
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back", "challenge_label", "challenge_btn", "confirm", "tap_close"), a)
        val gap = g.times[a.indexOf("challenge_label").let { a.subList(it + 1, a.size).indexOf("challenge_label") + it + 1 }] - g.times[a.indexOf("back")]
        assertTrue("gap $gap", gap >= IdleForgeBot.CHALLENGE_RETRY)
        assertEquals(1, r.bot.stats.challengeFails)
        assertTrue(g.hasLog("log_forge_challenge_lost", "1", "1", "60"))
        clean(r)
    }

    @Test
    fun backIgnoredOnce_tappedAgain_runGoesOn() = both { wide ->
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed"), dropResultTaps = 1, wide = wide)
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.challengeFails == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back", "back"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(1, r.bot.stats.challengeFails)
        val (t1, t2) = g.taps.filter { it.state == "challenge_failed" }.map { it.at }
        assertTrue("taps at $t1, $t2", t2 - t1 >= IdleForgeBot.ANSWER_WAIT)
        assertEquals(1, unanswered(g, "Back", 1))
        clean(r)
    }

    @Test
    fun confirmIgnoredThreeTimes_noEffect_count() {
        val g = FakeForge(dots = 4, lit = true, dropResultTaps = 99)
        val r = run(g, 60_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn") + List(IdleForgeBot.TAPS) { "confirm" }, r.acts)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf("Confirm", "3"), r.bot.stopArgs)
        assertEquals(0, r.bot.stats.challenges)
        clean(r)
    }

    @Test
    fun resultPopup_firstTapOnlyOnceStill() {
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed"), resultOpening = 1_000)
        var shownAt = -1L
        g.onGrab = {
            val end = g.until["run"]
            if (shownAt < 0 && g.state == "run" && g.afterResult == "failed" && end != null && g.clock.t + 40 >= end) {
                shownAt = g.clock.t + 40
            }
        }
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.challengeFails == 1 }
        val back = g.taps.first { it.state == "challenge_failed" }.at
        assertTrue("Back ${back - shownAt} ms after the popup", back - shownAt >= g.resultOpening + IdleForgeBot.POPUP_SETTLE)
        clean(r)
    }

    @Test
    fun challengeButtonIgnoredOnce_pressedAgain() {
        val g = FakeForge(dots = 4, lit = true, dropChallengeTaps = 1)
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "challenge_btn", "confirm", "tap_close"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun tapToCloseIgnoredOnce_tappedAgain() {
        val g = FakeForge(state = "levelup", dropCloseTaps = 1)
        val r = run(g, 10_000, settings = s(upgrade = false)) { f, _ -> f.state == "main" }
        assertEquals(r.toString(), listOf("tap_close", "tap_close"), r.acts)
        assertEquals(1, r.bot.stats.popupsClosed)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun feverRightAfterChallengePress_noTapUntilResult() {
        val g = FakeForge(dots = 4, lit = true, mainAfterPress = 1_000, introFor = 500)
        g.tapResult = { name -> if (name == "challenge_btn") g.fever = "100"; TapResult.COMPLETED }
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.challenges == 1 }
        val a = r.acts
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "confirm"), a.take(3))
        assertTrue(r.toString(), g.taps.none { it.state == "intro" })
        assertFalse(r.bot.failed)
        clean(r)
    }

    @Test
    fun challengeIntroRightBeforeTheTap_noTap_waitsForResult() {
        val g = FakeForge(dots = 4, lit = true)
        var n = 0
        g.onGrab = {
            if (g.state == "challenge" && ++n == 8) {
                g.state = "intro"
                g.until["intro"] = g.clock.t + 800
                g.afterResult = "success"
            }
        }
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "confirm", "tap_close"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(1, traced(g, "tap Challenge held back: no longer needed"))
        assertTrue(g.hasLog("log_forge_challenge_started"))
        clean(r)
    }

    @Test
    fun challengePopupClosedRightBeforeTheTap_noTapNoStop() {
        val g = FakeForge(dots = 4, lit = true)
        var n = 0
        g.onGrab = { if (g.state == "challenge" && ++n == 8) g.state = "main" }
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, _ ->
            traced(f, "tap Challenge held back: main on screen, doing it later") == 1
        }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(r.toString(), listOf("challenge_label"), r.acts.take(1))
        assertTrue(r.toString(), "challenge_btn" !in r.acts)
        clean(r)
    }

    @Test
    fun t10c_lost_upgradesOff_retryOnceEvenWithArrow() {
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "failed"), forceBadge = true)
        val r = run(g, 300_000, settings = s(upgrade = false)) { f, b -> b.stats.challengeFails == 2 && f.state == "main" }
        val a = r.acts
        assertEquals(r.toString(), 2, a.count { it == "back" })
        assertEquals(2, a.count { it == "challenge_label" })
        val labels = g.times.filterIndexed { i, _ -> a[i] == "challenge_label" }
        assertTrue(labels[1] - g.times[a.indexOf("back")] >= IdleForgeBot.CHALLENGE_RETRY)
        assertEquals(0, r.bot.stats.challenges)
        clean(r)
    }

    @Test
    fun t10cPrime_nextJob_upgradesBeforeChallenge() {
        val g = FakeForge(dots = 4, cards = listOf(1 to 1))
        val bot = IdleForgeBot(g.io, g.vision, ForgeSettings())
        val frame = g.frames.grab()!!
        assertEquals(IdleForgeBot.Job.UPGRADE, bot.nextJob(frame))
        bot.cool["challenge"] = g.clock.t + IdleForgeBot.CHALLENGE_RETRY
        assertEquals(IdleForgeBot.Job.UPGRADE, bot.nextJob(frame))
        bot.cool.remove("challenge")
        bot.cool["upgrade"] = g.clock.t + 60_000
        assertEquals(IdleForgeBot.Job.CHALLENGE, bot.nextJob(frame))
        g.cards.clear()
        assertEquals(IdleForgeBot.Job.CHALLENGE, bot.nextJob(g.frames.grab()!!))
        val noArrow = g.frames.grab()!!
        bot.afterLoss = true
        bot.verdict = UpgradeVerdict.DUE
        assertEquals(IdleForgeBot.Job.UPGRADE, bot.nextJob(noArrow))
        bot.verdict = UpgradeVerdict.PRICED
        assertEquals(null, bot.nextJob(noArrow))
        bot.verdict = UpgradeVerdict.BOUGHT
        assertEquals(IdleForgeBot.Job.CHALLENGE, bot.nextJob(noArrow))
        val g3 = FakeForge(dots = 4, cards = listOf(1 to 1))
        val bot3 = IdleForgeBot(g3.io, g3.vision, ForgeSettings(upgrade = false))
        assertEquals(IdleForgeBot.Job.CHALLENGE, bot3.nextJob(g3.frames.grab()!!))
        val g2 = FakeForge(fever = "100", tiredFor = 60_000, cards = listOf(1 to 1))
        val bot2 = IdleForgeBot(g2.io, g2.vision, ForgeSettings())
        assertEquals(IdleForgeBot.Job.UPGRADE, bot2.nextJob(g2.frames.grab()!!))
        g2.cards.clear()
        assertEquals(IdleForgeBot.Job.WAIT_RESTED, bot2.nextJob(g2.frames.grab()!!))
    }

    @Test
    fun t10cSecond_run_upgradesFirst_thenChallenge() {
        val g = FakeForge(dots = 4, lit = true, cards = listOf(1 to 1, 2 to 1))
        val r = run(g, 60_000) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        val a = r.acts
        assertEquals(r.toString(), 2, r.bot.stats.upgrades)
        assertEquals(r.toString(), "upgrade_btn", a.first())
        assertTrue(r.toString(), a.indexOf("close_upgrade") < a.indexOf("challenge_label"))
        assertTrue(r.toString(), a.lastIndexOf("buy 2").coerceAtLeast(a.lastIndexOf("buy 1")) < a.indexOf("challenge_label"))
        assertEquals(1, r.bot.stats.challenges)
        clean(r)
    }

    @Test
    fun t10d_challengeRunTooLong_stop_noTap() {
        val g = FakeForge(dots = 4, lit = true, runFor = 600_000, temptOnRun = true)
        val t0 = g.clock.t
        val r = run(g, 120_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn"), r.acts)
        assertEquals(StopReason.FORGE_CHALLENGE_STUCK, r.reason)
        assertEquals(listOf("40"), r.bot.stopArgs)
        assertTrue(g.clock.t - t0 < 60_000)
        clean(r)
    }

    @Test
    fun t10e_startDuringChallenge_waitThenBackOrConfirm() {
        for ((result, tap) in listOf("failed" to "back", "success" to "confirm")) {
            val g = FakeForge(state = "run", dots = 4, runFor = 1_000)
            g.afterResult = result
            g.until["run"] = g.clock.t + 1_000
            val r = run(g, 20_000, settings = s(upgrade = false, challenge = false)) { f, _ -> tap in f.acts() && f.state == "main" }
            assertEquals(r.toString(), tap, r.acts.first())
            assertEquals(1, r.acts.count { it == tap })
            clean(r)
        }
    }

    @Test
    fun t11_challengeNotLit_neverPressed_popupOnce() {
        for (lit in listOf<Any>(false, "mid")) {
            val g = FakeForge(dots = 4, lit = lit)
            val r = run(g, 20_000, settings = s(upgrade = false))
            assertEquals(r.toString(), listOf("challenge_label", "tap_close"), r.acts)
            assertEquals(0, r.bot.stats.challenges)
            assertTrue(g.hasLog("log_forge_challenge_not_lit", "5"))
            clean(r)
        }
    }

    @Test
    fun t12_threeDots_nothing() {
        val r = run(FakeForge(dots = 3, lit = true), 1_200, settings = s(upgrade = false))
        assertEquals(emptyList<String>(), r.acts)
    }

    @Test
    fun t13_unknownPopupAtStart_notForge() {
        val g = FakeForge(full = true)
        g.state = "unknown"
        val r = run(g, 10_000)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.FORGE_NOT_FORGE, r.reason)
    }

    @Test
    fun untitledPopup_closedByItsCloseWords_atTheStartAndWhileRunning() = both { wide ->
        for (atStart in listOf(true, false)) {
            val g = FakeForge(full = true, wide = wide)
            val t0 = g.clock.t
            if (atStart) g.state = "unknown_tc"
            else g.onGrab = { if (g.clock.t >= t0 + 600 && g.state == "main" && g.acts().lastOrNull() == "sell_all") g.state = "unknown_tc" }
            val r = run(g, 20_000, settings = s(upgrade = false)) { f, _ -> f.state == "main" && f.acts().containsAll(listOf("sell_all", "tap_close")) }
            assertEquals(r.toString(), if (atStart) "tap_close" else "sell_all", r.acts[if (atStart) 0 else 1])
            assertTrue(r.toString(), "tap_close" in r.acts && r.reason == StopReason.USER)
            assertTrue(g.diagTags.contains("untitled_popup") && g.violations.isEmpty())
        }
    }

    @Test
    fun untitledPopup_thatIgnoresTaps_stopsAfterThree() {
        val g = FakeForge(state = "unknown_tc", dropCloseTaps = 99)
        val r = run(g, 60_000)
        assertEquals(r.toString(), listOf("tap_close", "tap_close", "tap_close"), r.acts)
        assertEquals(StopReason.FORGE_POPUP_STUCK, r.reason)
    }

    @Test
    fun closeWordsForAMoment_noTap() {
        val g = FakeForge(state = "unknown_tc")
        val t0 = g.clock.t
        g.onGrab = { if (g.clock.t >= t0 + 700 && g.state == "unknown_tc") g.state = "main" }
        val r = run(g, 5_000, settings = s(upgrade = false)) { f, _ -> f.clock.t > t0 + 4_000 }
        assertEquals(r.toString(), emptyList<String>(), r.acts)
    }

    @Test
    fun t13b_unknownPopupWhileRunning_stopNoTap_diagSaved() {
        val g = FakeForge()
        val t0 = g.clock.t
        g.onGrab = { if (g.clock.t >= t0 + 600 && g.state == "main") g.state = "unknown" }
        val r = run(g, 20_000)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        assertTrue(g.clock.t - t0 < IdleForgeBot.COVERED_WAIT + 2_000)
        assertTrue(g.diagTags.contains("unknown_popup") && g.diagTags.contains("dump_error"))
        assertEquals("diag/unknown_popup.jpg", r.bot.stopDiagPath)
    }

    @Test
    fun t14_connectionError_beforeTheForgeIsFound_stopsAtOnce() {
        val g = FakeForge(wide = true)
        g.hide("connection", 100_000)
        val r = run(g, 10_000)
        assertEquals(emptyList<String>(), r.acts)
        assertEquals(StopReason.FORGE_CONNECTION, r.reason)
    }

    @Test
    fun t15_knownPopupAtStart_tapToClose() {
        for (state in listOf("crafting", "levelup", "request")) {
            val g = FakeForge(state = state)
            val r = run(g, 5_000) { f, _ -> f.state == "main" }
            assertEquals(r.toString(), listOf("tap_close"), r.acts)
            assertEquals(1, r.bot.stats.popupsClosed)
            assertTrue(g.hasLog("log_forge_popup_closed", "@log_forge_scr_$state"))
            clean(r)
        }
    }

    @Test
    fun t16_everyTaskOff_noTap() {
        val g = FakeForge(full = true, fever = "100", dots = 4, lit = true, cards = listOf(1 to 2), reqDone = 2)
        val r = run(g, 1_500, settings = ForgeSettings(false, false, false, false, false, false, checkEverySec = 0.3))
        assertEquals(emptyList<String>(), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertTrue(g.hasLog("log_forge_begin", "@log_forge_job_none", "0.3"))
    }

    @Test
    fun t17_missionNotGlowing_noTap() {
        val r = run(FakeForge(missions = listOf(30_000)), 1_500)
        assertEquals(emptyList<String>(), r.acts)
        assertTrue(ForgeSettings().missions)
        assertTrue(r.g.hasLog("log_forge_begin",
            "@log_forge_job_sell, @log_forge_job_upgrade, @log_forge_job_challenge, @log_forge_job_fever, @log_forge_job_missions, " +
                "@log_forge_job_requests", "0.3"))
    }

    @Test
    fun t17b_missionGlowing_oneTapPerClaim_chained() = both { wide ->
        val g = FakeForge(missions = listOf(0, 1_000, 60_000), wide = wide)
        val r = run(g, 30_000) { _, b -> b.stats.missions == 2 }
        assertEquals(r.toString(), listOf("mission", "mission"), r.acts)
        assertEquals(2, g.missionIdx)
        assertTrue(g.times[1] - g.times[0] >= 1_000)
        assertTrue(g.hasLog("log_forge_mission", "2"))
        clean(r)
    }

    @Test
    fun t17c_missionOff_noTap() {
        val r = run(FakeForge(missions = listOf(0)), 1_200, settings = s(missions = false))
        assertEquals(emptyList<String>(), r.acts)
    }

    @Test
    fun t17d_missionNoEffect_threeTaps_stop() {
        val g = FakeForge(missions = listOf(0), ignoreMission = true)
        val r = run(g, 30_000)
        assertEquals(r.toString(), List(IdleForgeBot.TAPS) { "mission" }, r.acts)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf("@log_forge_what_mission", "3"), r.bot.stopArgs)
        assertEquals(0, r.bot.stats.missions)
        for (i in 1 until g.times.size) assertTrue(r.toString(), g.times[i] - g.times[i - 1] >= IdleForgeBot.ANSWER_WAIT)
    }

    @Test
    fun missionGlowPulses_claimedOnALaterPulse() {
        val g = FakeForge(missions = listOf(0))
        val began = g.clock.t
        g.onTime = { g.missionAt = if (g.missionIdx == 0 && (g.clock.t - began) % 1_600 < 200) began else null }
        val r = run(g, 15_000) { _, b -> b.stats.missions == 1 }
        assertEquals(r.toString(), listOf("mission"), r.acts)
        assertTrue("${g.times}", g.times[0] - began < 3_000)
    }

    @Test
    fun afterAClaim_otherWorkGoesOn_theNextMissionWaits() {
        val g = FakeForge(missions = listOf(0, 0, 60_000))
        g.onTime = { if (g.missionIdx == 1 && "storage" !in g.acts()) g.full = true }
        val r = run(g, 30_000) { _, b -> b.stats.missions == 2 }
        assertEquals(r.toString(), listOf("mission", "storage", "sell_all", "mission"), r.acts)
        assertTrue("${g.times}", g.times[1] - g.times[0] < 2_000 && g.times[3] - g.times[0] >= IdleForgeBot.MISSION_SETTLE)
    }

    @Test
    fun missionTapIgnoredOnce_tapAgain_counted() {
        val g = FakeForge(missions = listOf(0), dropMissionTaps = 1)
        val r = run(g, 15_000) { _, b -> b.stats.missions == 1 }
        assertEquals(r.toString(), listOf("mission", "mission"), r.acts)
        assertEquals(StopReason.USER, r.reason)
        assertEquals(1, r.bot.stats.missions)
        assertEquals(1, unanswered(g, "mission", 1))
        clean(r)
    }

    @Test
    fun request_dot_openTapLeftmostClose_countedOnce() = both { wide ->
        val g = FakeForge(reqDone = 3, wide = wide)
        val r = run(g, 30_000) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        val tap = g.taps[1]
        assertEquals("request", tap.state)
        assertEquals((g.reqDotX(0) + 22).toDouble(), tap.x, 0.01)
        assertEquals(ForgeLayout.REQUEST_CARD_Y.toDouble(), tap.y, 0.01)
        assertEquals(1, r.bot.stats.requests)
        assertTrue(g.hasLog("log_forge_request", "1"))
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun request_scrolledList_randomOffset_tapsLeftmostCardSafely() = both { wide ->
        val g = FakeForge(reqDone = 4, reqShift = 34, wide = wide)
        val r = run(g, 30_000, randomDelay = true, randomOffset = true) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertTrue(abs(g.taps[1].x - (g.reqDotX(0) + 22)) <= 20)
        clean(r)
    }

    @Test
    fun request_nothingToClaim_closeAndLookAgainIn5Min() {
        val g = FakeForge(reqDot = true)
        val r = run(g, 320_000)
        assertEquals(r.toString(), listOf("request_btn", "tap_close", "request_btn", "tap_close"), r.acts)
        assertTrue(g.times[2] - g.times[0] >= IdleForgeBot.REQUEST_COOLDOWN)
        assertTrue(g.hasLog("log_forge_request_none"))
        assertEquals(0, r.bot.stats.requests)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun request_claimed_doneForTheDay_noReopenWithDotVisible() {
        val g = FakeForge(reqDone = 2, reqDotStays = true, completeAfter = listOf(true))
        val store = MemoryDayStore()
        val r = run(g, 2 * IdleForgeBot.REQUEST_COOLDOWN, store = store)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(1, r.bot.stats.requests)
        assertEquals("Global|2025-12-05", store.value)
        assertEquals(1, g.logs.count { it.key == "log_forge_request_done_today" })
        assertTrue(g.hasLog("log_forge_request_done_today", "10:00"))
        assertFalse(g.hasLog("log_forge_request_none"))
        clean(r)
    }

    @Test
    fun request_doneForTheDay_reopenedAfterTheNextReset() {
        val g = FakeForge(reqDone = 2, reqDotStays = true, completeAfter = listOf(true, true))
        val reset = ForgeServers.period("Global", g.clock.wallMs()).second
        g.clock.wallBase = reset - 120_000 - g.clock.t
        var refilled = false
        g.onTime = {
            if (!refilled && g.clock.wallMs() >= reset) { refilled = true; g.reqDone = 2; g.reqComplete = false }
        }
        val store = MemoryDayStore()
        val r = run(g, 2 * IdleForgeBot.REQUEST_COOLDOWN, store = store, zone = ZoneId.of("Asia/Ho_Chi_Minh"))
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close", "request_btn", "request_card",
            "tap_close"), r.acts)
        assertEquals(2, r.bot.stats.requests)
        assertTrue(g.times[3] >= g.times[0] + 120_000 - 1_000)
        assertTrue(g.hasLog("log_forge_request_done_today", "17:00"))
        assertEquals("Global|2025-12-06", store.value)
        clean(r)
    }

    @Test
    fun request_doneForTheDay_restartSameDay_notReopened_serverChange_reopened() {
        val g = FakeForge(reqDone = 2, reqDotStays = true, completeAfter = listOf(true))
        val store = MemoryDayStore()
        run(g, 60_000, store = store) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(listOf("request_btn", "request_card", "tap_close"), g.acts())
        g.onTime = {}
        g.reqDone = 2
        val again = run(g, 60_000, store = store)
        assertEquals(again.toString(), listOf("request_btn", "request_card", "tap_close"), g.acts())
        g.onTime = {}
        run(g, 30_000, settings = ForgeSettings(checkEverySec = 0.3, server = "Mars"), store = store)
        assertEquals(3, g.acts().size)
        g.onTime = {}
        val other = run(g, 60_000, settings = ForgeSettings(checkEverySec = 0.3, server = "Asia"), store = store) { f, b ->
            b.stats.requests == 1 && f.state == "main"
        }
        assertEquals(other.toString(), listOf("request_btn", "request_card", "tap_close"), g.acts().drop(3))
        assertEquals("Asia|" + ForgeServers.period("Asia", g.clock.wallMs()).first, store.value)
        clean(other)
    }

    @Test
    fun request_claimed_leftmostNotComplete_noDayMark_cooldown() {
        val g = FakeForge(reqDone = 2, reqDotStays = true)
        val store = MemoryDayStore()
        val r = run(g, IdleForgeBot.REQUEST_COOLDOWN - 30_000, store = store)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(1, r.bot.stats.requests)
        assertEquals(null, store.value)
        assertFalse(g.hasLog("log_forge_request_done_today"))
        assertFalse(g.hasLog("log_forge_request_none"))
        clean(r)
    }

    @Test
    fun request_dotBackLaterSameDay_claimedAgain_dayMarkOnlyOnceLeftmostComplete() {
        val g = FakeForge(reqDone = 2, reqDotStays = true, completeAfter = listOf(false, true),
            reqAgain = Pair(60_000L, 1))
        val store = MemoryDayStore()
        val r = run(g, 3 * IdleForgeBot.REQUEST_COOLDOWN, store = store)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close") + listOf("request_btn",
            "request_card", "tap_close"), r.acts)
        assertTrue(g.times[3] - g.times[0] >= IdleForgeBot.REQUEST_COOLDOWN)
        assertEquals(2, r.bot.stats.requests)
        assertEquals("Global|2025-12-05", store.value)
        assertEquals(1, g.logs.count { it.key == "log_forge_request_done_today" })
        clean(r)
    }

    @Test
    fun request_nothingToClaim_leftmostComplete_dayMark_noReopen() {
        val g = FakeForge(reqDot = true, reqComplete = true)
        val store = MemoryDayStore()
        val r = run(g, 2 * IdleForgeBot.REQUEST_COOLDOWN, store = store)
        assertEquals(r.toString(), listOf("request_btn", "tap_close"), r.acts)
        assertEquals(0, r.bot.stats.requests)
        assertEquals("Global|2025-12-05", store.value)
        assertFalse(g.hasLog("log_forge_request_none"))
        assertEquals(1, g.logs.count { it.key == "log_forge_request_done_today" })
        clean(r)
    }

    @Test
    fun request_completeReadNotSteady_noDayMark() {
        val claimed = MemoryDayStore()
        val g = FakeForge(reqDone = 2, completeAfter = listOf("flicker"))
        val r = run(g, 30_000, store = claimed)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(null, claimed.value)
        val none = MemoryDayStore()
        val g2 = FakeForge(reqDot = true, reqComplete = "flicker")
        val r2 = run(g2, 30_000, store = none)
        assertEquals(r2.toString(), listOf("request_btn", "tap_close"), r2.acts)
        assertEquals(null, none.value)
        assertTrue(g2.hasLog("log_forge_request_none"))
    }

    @Test
    fun request_dotStays_nothingToClaim_waitDoubles_cappedAt30Min() {
        val g = FakeForge(reqDot = true)
        val store = MemoryDayStore()
        val r = run(g, 4_000_000, store = store)
        val opens = g.times.filterIndexed { i, _ -> r.acts.getOrNull(i) == "request_btn" }
        assertEquals(r.toString(), 5, opens.size)
        val gaps = opens.zipWithNext { a, b -> b - a }
        val want = listOf(300_000L, 600_000L, 1_200_000L, 1_800_000L)
        for ((gap, w) in gaps.zip(want)) assertTrue("$gaps", gap >= w && gap < w + 30_000)
        assertEquals(5, r.bot.requestIdle)
        assertEquals(null, store.value)
        assertEquals(5, g.logs.count { it.key == "log_forge_request_none" })
        clean(r)
    }

    @Test
    fun request_dotOffAfterNothingToClaim_waitStartsOver_never5MinBetweenOpenings() {
        val g = FakeForge(reqDot = true)
        val t0 = g.clock.t
        g.onTime = {
            val at = g.clock.t - t0
            if (at in 400_000 until 420_000) g.reqDot = false else if (at >= 420_000) g.reqDot = true
        }
        val r = run(g, 1_000_000)
        val opens = g.times.filterIndexed { i, _ -> r.acts.getOrNull(i) == "request_btn" }.map { it - t0 }
        assertEquals(r.toString(), 4, opens.size)
        assertTrue("$opens", opens[1] in 300_000 until 330_000)
        assertTrue("$opens", opens[2] - opens[1] in 300_000 until 330_000)
        assertTrue("$opens", opens[3] - opens[2] in 300_000 until 330_000)
        assertEquals(0, r.bot.stats.requests)
        clean(r)
    }

    @Test
    fun request_dailyResetWhilePopupOpen_noDayMark() {
        val g = FakeForge(reqDot = true, reqComplete = true)
        val reset = ForgeServers.period("Global", g.clock.wallMs()).second
        var jumped = false
        g.onGrab = {
            if (!jumped && g.state == "request") {
                jumped = true
                g.clock.wallBase = reset + 1_000 - g.clock.t
            }
        }
        val store = MemoryDayStore()
        val r = run(g, 30_000, store = store)
        assertTrue(jumped)
        assertEquals(r.toString(), listOf("request_btn", "tap_close"), r.acts)
        assertEquals(null, store.value)
        assertFalse(g.hasLog("log_forge_request_done_today"))
        assertFalse(g.hasLog("log_forge_request_none"))
        clean(r)
    }

    @Test
    fun request_nothingToClaim_or_unchanged_noDayMark() {
        val none = MemoryDayStore()
        run(FakeForge(reqDot = true), 30_000, store = none)
        assertEquals(null, none.value)
        val unchanged = MemoryDayStore()
        run(FakeForge(reqDone = 2, ignoreRequest = true), 30_000, store = unchanged)
        assertEquals(null, unchanged.value)
    }

    @Test
    fun request_dotsSlideWhileOpening_claimedOnceTheyStop() = both { wide ->
        val g = FakeForge(reqDone = 3, reqShift = 60, wide = wide)
        var opened = false
        g.tapResult = { name -> if (name == "request_btn") opened = true; TapResult.COMPLETED }
        g.onGrab = { if (opened && g.reqShift > 0) g.reqShift -= 12 }
        val r = run(g, 30_000) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(0, g.reqShift)
        assertEquals((g.reqDotX(0) + 22).toDouble(), g.taps[1].x, 0.01)
        assertFalse(g.logs.any { it.key == "trace" && it.args.first().startsWith("request dots moved") })
        clean(r)
    }

    @Test
    fun request_unchanged_tappedThreeTimes_noEffect() {
        val g = FakeForge(reqDone = 2, ignoreRequest = true)
        val r = run(g, 120_000)
        assertEquals(r.toString(), listOf("request_btn") + List(IdleForgeBot.TAPS) { "request_card" }, r.acts)
        assertEquals(IdleForgeBot.TAPS, g.reqClaims)
        assertEquals(0, r.bot.stats.requests)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        assertEquals(listOf(IdleForgeBot.W_REQUEST_CARD, "3"), r.bot.stopArgs)
        clean(r)
    }

    @Test
    fun request_dotsHiddenForOneFrameAfterTap_notAClaim_noDayMark() {
        val store = MemoryDayStore()
        val g = FakeForge(reqDone = 2, ignoreRequest = true, reqHideFrames = 2)
        val r = run(g, 120_000, store = store)
        assertEquals(r.toString(), listOf("request_btn") + List(IdleForgeBot.TAPS) { "request_card" }, r.acts)
        assertEquals(0, r.bot.stats.requests)
        assertEquals(null, store.value)
        assertEquals(StopReason.FORGE_NO_EFFECT, r.reason)
        clean(r)
    }

    @Test
    fun request_levelUpAfterIgnoredClaimTap_cardNeverTappedTwice() {
        val g = FakeForge(reqDone = 2, ignoreRequest = true)
        popupAfterTap(g, "request_card", after = 2)
        val r = run(g, 120_000)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals("levelup", g.clicks.last().first)
        assertEquals(1, g.reqClaims)
        assertEquals(0, r.bot.stats.requests)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun request_popupGoneAfterSettle_stops() {
        val g = FakeForge(reqDone = 2)
        popupAfterTap(g, "request_btn", after = 2, popup = "main")
        val r = run(g, 30_000)
        assertEquals(r.toString(), listOf("request_btn"), r.acts)
        assertEquals(StopReason.FORGE_UNEXPECTED, r.reason)
        assertTrue(r.bot.failed)
        assertEquals(0, g.reqClaims)
    }

    @Test
    fun request_levelUpInsteadOfPopup_closed_thenClaimed() {
        val g = FakeForge(reqDone = 2)
        popupAfterTap(g, "request_btn")
        val r = run(g, 30_000) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "tap_close", "request_btn", "request_card", "tap_close"), r.acts)
        assertEquals("levelup", g.clicks[1].first)
        tracedInstead(g, "the Request popup")
        clean(r)
    }

    @Test
    fun request_rewardBannerAfterClaim_popupClosedUnderIt_countedOnce_dayNotStored() = both { wide ->
        val g = FakeForge(reqDone = 3, completeAfter = listOf(true), bannerFor = 6_000, wide = wide)
        val store = MemoryDayStore()
        val r = run(g, 60_000, store = store) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(1, r.bot.stats.requests)
        assertTrue("${store.value}", store.value != "Global|2025-12-05")
        assertTrue("${g.bannerTaps}", g.bannerTaps.isEmpty())
        assertTrue("the close tap came late", g.times[2] - g.times[1] < 2_500)
        assertEquals("main", g.state)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        clean(r)
    }

    @Test
    fun request_cardsShimmer_tappedOnceTheDotsStand() = both { wide ->
        val g = FakeForge(reqDone = 2, completeAfter = listOf(true), wide = wide)
        g.shimmer = true
        val r = run(g, 60_000) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertTrue("${g.times}", g.times[1] - g.times[0] < IdleForgeBot.PANEL_HOLD + 1_000)
        clean(r)
    }

    @Test
    fun request_rewardBannerWhenPopupOpens_waitsForTab_thenClaims() = both { wide ->
        val g = FakeForge(reqDone = 2, completeAfter = listOf(true), wide = wide)
        var shown = false
        g.onTime = {
            if (!shown && g.state == "request") { shown = true; g.bannerUntil = g.clock.t + 6_000 }
        }
        val r = run(g, 60_000) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertTrue("${g.bannerTaps}", g.bannerTaps.isEmpty())
        assertTrue("the card tap came after the banner", g.times[1] >= g.bannerUntil)
        assertEquals(StopReason.USER, r.reason)
        clean(r)
    }

    @Test
    fun request_popupOpenAtStartUnderBanner_waitsNoTap_thenTapToClose() = both { wide ->
        val g = FakeForge(state = "request", bannerNow = 6_000, reqComplete = true, wide = wide)
        val r = run(g, 60_000) { f, _ -> f.state == "main" }
        assertEquals(r.toString(), listOf("tap_close"), r.acts)
        assertTrue("${g.bannerTaps}", g.bannerTaps.isEmpty())
        assertTrue("the close tap came after the banner", g.times[0] >= g.bannerUntil)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        clean(r)
    }

    @Test
    fun request_bannerLongerThanTheWait_afterClaim_oneCloseTapIgnored_stopsUnknownPopup() {
        val g = FakeForge(reqDone = 2, completeAfter = listOf(true), bannerFor = IdleForgeBot.COVERED_WAIT + 30_000)
        g.ignores = { it == "tap_close" }
        val r = run(g, 120_000)
        assertEquals(r.toString(), listOf("request_btn", "request_card", "tap_close"), r.acts)
        assertEquals(StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        assertTrue(r.bot.failed)
        assertTrue("${g.diagTags}", "request_banner" in g.diagTags)
        assertTrue("${g.bannerTaps}", g.bannerTaps.isEmpty())
        assertEquals(1, r.bot.stats.requests)
    }

    @Test
    fun request_popupOpenAtStartUnderBannerThatStays_stopsUnknownPopup_noTap() = both { wide ->
        val g = FakeForge(state = "request", bannerNow = IdleForgeBot.COVERED_WAIT + 30_000, wide = wide)
        val r = run(g, 120_000)
        assertTrue("${g.taps}", g.taps.isEmpty())
        assertEquals(r.toString(), StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        assertTrue("${g.diagTags}", "request_banner" in g.diagTags)
    }

    @Test
    fun request_switchOff_neverTapsRequest() {
        val g = FakeForge(reqDone = 3)
        val r = run(g, 20_000, settings = s(requests = false))
        assertEquals(emptyList<String>(), r.acts)
        assertTrue(g.taps.isEmpty())
    }

    @Test
    fun request_afterSell_beforeUpgradeAndChallenge() {
        val g = FakeForge(full = true, reqDone = 1)
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.requests == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all", "request_btn", "request_card", "tap_close"), r.acts)
        clean(r)
        val g2 = FakeForge(dots = 4, reqDone = 1, cards = listOf(1 to 1))
        val bot = IdleForgeBot(g2.io, g2.vision, ForgeSettings())
        val frame = g2.frames.grab()!!
        assertEquals(IdleForgeBot.Job.REQUEST, bot.nextJob(frame))
        bot.cool["request"] = g2.clock.t + 60_000
        assertEquals(IdleForgeBot.Job.UPGRADE, bot.nextJob(frame))
        val g3 = FakeForge(reqDone = 1, cards = listOf(1 to 1) + LOCKED)
        val r3 = run(g3, 60_000, settings = s(challenge = false)) { f, b -> b.stats.requests == 1 && b.stats.upgrades == 1 && f.state == "main" }
        val a = r3.acts
        assertTrue(r3.toString(), "request_btn" in a && "upgrade_btn" in a && a.indexOf("request_btn") < a.indexOf("upgrade_btn"))
        clean(r3)
    }

    @Test
    fun t18_allTasks_randomPositionAndDelay() = both { wide ->
        val g = FakeForge(full = true, fever = "100", dots = 4, lit = true, cards = listOf(1 to 1, 2 to 1, 3 to 0), wide = wide)
        g.missionQueue.clear(); g.missionQueue.addAll(listOf(0L, 60_000L)); g.missionAt = g.clock.t
        val r = run(g, 120_000, randomDelay = true, randomOffset = true) { f, b ->
            b.stats.sold > 0 && b.stats.fevers > 0 && b.stats.challenges > 0 && b.stats.missions > 0 && b.stats.upgrades == 2 && f.state == "main"
        }
        val st = r.bot.stats
        assertEquals(r.toString(), listOf(1, 1, 1, 1, 2), listOf(st.sold, st.fevers, st.challenges, st.missions, st.upgrades))
        val l = g.layout
        val fixed = setOf(l.STORAGE_TAP, l.SELL_ALL, l.FEVER_TAP, l.CHALLENGE_LABEL, l.CHALLENGE_BTN, l.UPGRADE_BTN,
            l.UPGRADE_CLOSE, l.CONFIRM_BTN, l.MISSION_TAP)
        val sent = g.taps.filter { it.state != "upgrade" || true }
        val moved = sent.count { Pair(Math.round(it.x).toInt(), Math.round(it.y).toInt()) !in fixed }
        assertTrue("moved $moved/${sent.size}", moved >= sent.size / 2)
        clean(r)
    }

    @Test
    fun t19_clickRefusesForbiddenAreas() {
        for ((pz, scr) in listOf(
            Triple(87, 492, "exchange") to ForgeScreen.MAIN, Triple(20, 25, "back") to ForgeScreen.MAIN,
            Triple(233, 25, "help") to ForgeScreen.MAIN, Triple(845, 99, "mission") to ForgeScreen.MAIN,
            Triple(47, 418, "request") to ForgeScreen.MAIN, Triple(529, 390, "retry_popup") to ForgeScreen.CHALLENGE_FAILED,
            Triple(91, 491, "exchange") to ForgeScreen.CHALLENGE_RUN,
        )) {
            val g = FakeForge()
            val bot = IdleForgeBot(g.io, g.vision, ForgeSettings())
            try {
                bot.click(Pair(pz.first, pz.second), { true }, "test", scr, Pair(0, 0))
                fail("${pz.third} tap was sent")
            } catch (e: BotError) {
                assertEquals(StopReason.FORGE_FORBIDDEN_TAP, e.reason)
                assertEquals(listOf("test", "@log_forge_zone_${pz.third}"), e.args)
            }
            assertEquals(0, g.tapperCalls)
        }
    }

    @Test
    fun t20_stopOnceDuringUpgrades_finishPurchase_closePanel() {
        val g = FakeForge(cards = listOf(1 to 5, 2 to 5, 3 to 5))
        val r = run(g, 30_000) { _, b -> b.stats.upgrades >= 1 }
        val buys = r.acts.count { it.startsWith("buy") }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(r.toString(), buys in 1..2)
        assertEquals("close_upgrade", r.acts.last())
        assertEquals("main", g.state)
        assertTrue(g.hasLog("log_forge_stop_requested"))
        clean(r)
    }

    @Test
    fun t21_stopTwice_stopAtOnce() {
        val g = FakeForge(cards = listOf(1 to 5, 2 to 5, 3 to 5))
        val r = run(g, 30_000, stopTwice = true) { _, b -> b.stats.upgrades >= 1 }
        assertEquals(StopReason.USER, r.reason)
        assertTrue(r.toString(), r.acts.count { it.startsWith("buy") } <= 2)
        assertFalse(r.toString(), "close_upgrade" in r.acts)
    }

    private fun lateEventAfterSell(g: FakeForge, visible: Boolean = true): () -> Long? {
        var awayAt: Long? = null
        g.forgeVisibleWhileAway = visible
        val prev = g.onTime
        g.onTime = {
            prev()
            if (awayAt == null && g.sells == 1 && g.state == "main") {
                awayAt = g.clock.t
                g.onTop = false
                g.staleAway = true
            }
        }
        return { awayAt }
    }

    @Test
    fun t24c_lateHomeEvent_framesShowForge_gateReopened_runGoesOn() {
        val g = FakeForge(full = true, fever = "100")
        val awayAt = lateEventAfterSell(g)
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        val t0 = awayAt()!!
        assertTrue(g.hasLog("wait_forge_game", "com.android.launcher"))
        assertTrue(g.hasLog("log_forge_game_back"))
        assertEquals(1, g.confirmCalls)
        assertEquals(IdleForgeBot.GAME_SEEN_FRAMES, g.visibleChecks.size)
        val next = g.taps.first { it.at >= t0 }
        assertTrue("tapped ${next.at - t0} ms after the late event",
            next.at - t0 >= IdleForgeBot.GAME_SEEN_FRAMES * IdleForgeBot.GAME_SEEN_EVERY)
        assertEquals(1, r.bot.stats.fevers)
        clean(r)
    }

    @Test
    fun t24d_lateEvent_framesShowOtherApp_keepsWaiting_noTap() {
        val g = FakeForge(full = true, fever = "100")
        val awayAt = lateEventAfterSell(g, visible = false)
        val r = run(g, 12_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.USER, r.reason)
        val t0 = awayAt()!!
        assertEquals(0, g.confirmCalls)
        assertTrue(g.visibleChecks.size >= 5)
        assertTrue(g.taps.none { it.at >= t0 })
        assertFalse(g.hasLog("log_forge_game_back"))
    }

    @Test
    fun t24e_newerWindowEvents_countStartsAgain_neverReopened() {
        val g = FakeForge(full = true, fever = "100")
        val awayAt = lateEventAfterSell(g)
        val prev = g.onTime
        var lastBump = 0L
        g.onTime = {
            prev()
            if (g.staleAway && g.clock.t - lastBump >= 1_000) { lastBump = g.clock.t; g.staleSeq++ }
        }
        val r = run(g, 12_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(0, g.confirmCalls)
        assertTrue(g.taps.none { it.at >= awayAt()!! })
    }

    @Test
    fun t24f_realLeave_noStaleToken_framesNotRead() {
        val g = FakeForge(full = true, offTopAfterSell = 3_000)
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.offTopUntil in 1 until f.clock.t - 800 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("log_forge_game_back"))
        assertEquals(emptyList<String>(), g.visibleChecks)
        assertEquals(0, g.confirmCalls)
    }

    @Test
    fun t24g_realHomeScreen_portrait_longWait_noStop() {
        val g = FakeForge(full = true, fever = "100")
        g.portraitWhileAway = true
        val awayAt = lateEventAfterSell(g, visible = false)
        val prev = g.onTime
        g.onTime = {
            prev()
            val t0 = awayAt()
            if (t0 != null && g.staleAway && g.clock.t >= t0 + 8_000) { g.staleAway = false; g.onTop = true }
        }
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("log_forge_game_back"))
        assertEquals(0, g.confirmCalls)
        assertEquals(emptyList<String>(), g.visibleChecks)
        assertEquals(1, r.bot.stats.fevers)
    }

    @Test
    fun t24h_lookRefusedByFrameSource_noStop() {
        val g = FakeForge(full = true, fever = "100")
        g.refuseWhileAway = true
        val awayAt = lateEventAfterSell(g, visible = false)
        val prev = g.onTime
        g.onTime = {
            prev()
            val t0 = awayAt()
            if (t0 != null && g.staleAway && g.clock.t >= t0 + 5_000) { g.staleAway = false; g.onTop = true }
        }
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.fevers == 1 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("log_forge_game_back"))
        assertEquals(0, g.confirmCalls)
        assertEquals(1, r.bot.stats.fevers)
    }

    @Test
    fun wide_lateOwnScreenEvent_atStart_levelUpClosed() {
        val g = FakeForge(state = "levelup", full = true, wide = true)
        g.onTop = false
        g.staleAway = true
        g.offTopPackage = "io.github.maiduchung2004.arkysuite"
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("tap_close", "storage", "sell_all"), r.acts)
        assertEquals(1, g.confirmCalls)
        assertTrue(g.visibleChecks.all { it == "levelup" })
        assertTrue(g.hasLog("log_forge_popup_closed", "@log_forge_scr_levelup"))
        assertEquals(g.layout, g.vision.layout)
        clean(r)
    }

    @Test
    fun t22_timeLimit_done() {
        val r = run(FakeForge(), 10_000, settings = s(maxMinutes = 0.01))
        assertEquals(StopReason.FORGE_TIME_UP, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(listOf("0.01"), r.bot.stopArgs)
        assertTrue(r.g.hasLog("log_forge_time_limit", "0.01"))
    }

    @Test
    fun t24_gameLeavesFront_wait_thenContinue() {
        val g = FakeForge(full = true, offTopAfterSell = 1_500)
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.offTopUntil in 1 until f.clock.t - 800 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("wait_forge_game", "com.android.launcher"))
        assertTrue(g.hasLog("log_forge_game_back"))
        assertTrue("waited ${r.bot.stats.waitedMs}", r.bot.stats.waitedMs >= 1_400)
    }

    @Test
    fun t24b_noSignalFromGame_waitTellsWhatToDo() {
        val g = FakeForge(full = true, offTopAfterSell = 1_500)
        g.offTopPackage = ForegroundGate.NO_SIGNAL
        val r = run(g, 15_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.offTopUntil in 1 until f.clock.t - 800 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("wait_forge_game", ForegroundGate.NO_SIGNAL))
        assertTrue(g.hasLog("log_forge_game_back"))
    }

    @Test
    fun t25_knownPopupUnderUnknownDialog_stopNoTap() {
        val g = FakeForge()
        val t0 = g.clock.t
        g.onGrab = { if (g.clock.t >= t0 + 600 && g.state == "main") g.state = "covered_levelup" }
        val r = run(g, 20_000)
        assertEquals(r.toString(), emptyList<String>(), r.acts)
        assertEquals(StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        val g2 = FakeForge(full = true, sellDialog = true)
        val r2 = run(g2, 30_000, settings = s(upgrade = false))
        assertEquals(r2.toString(), listOf("storage", "sell_all"), r2.acts)
        assertTrue(r2.bot.failed)
        assertEquals(0, r2.bot.stats.sold)
    }

    @Test
    fun t26_unknownPopupAfterChallenge_stopBeforeGraceEnds() {
        val g = FakeForge(dots = 4, lit = true, challengeResult = "unknown", afterChallenge = 60_000)
        val t0 = g.clock.t
        val r = run(g, 60_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn"), r.acts)
        assertEquals(StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        assertTrue(g.clock.t - t0 < IdleForgeBot.CHALLENGE_WAIT + 1_500)
    }

    @Test
    fun t27_stopWithPopupOpen() {
        for (twice in listOf(false, true)) {
            val g = FakeForge(state = "crafting")
            val bot = IdleForgeBot(g.io, g.vision, ForgeSettings(checkEverySec = 0.3))
            bot.stop()
            if (twice) bot.stopNow()
            val reason = bot.run()
            assertEquals(if (twice) emptyList() else listOf("tap_close"), g.acts())
            assertEquals(StopReason.USER, reason)
            assertTrue(g.violations.isEmpty())
        }
    }

    @Test
    fun stopNowDuringAPicture_noTapFollows() {
        val games = listOf<Pair<String, () -> FakeForge>>(
            "sell and upgrade" to { FakeForge(full = true, cards = listOf(1 to 2, 2 to 1)) },
            "price button without an answer" to { FakeForge(cards = listOf(1 to 3), ignorePrice = true) },
            "challenge" to { FakeForge(dots = 4, lit = true) },
            "crafting" to { FakeForge(state = "crafting") },
            "connection" to { FakeForge().apply { onGrab = { if (it == 6) hide("connection", 8_000) } } },
        )
        val late = ArrayList<String>()
        for ((name, game) in games) for (randomDelay in listOf(false, true)) {
            var stopAt = 0
            while (true) {
                stopAt++
                val g = game()
                val startedAt = g.clock.t
                val bot = IdleForgeBot(g.io, g.vision, ForgeSettings(checkEverySec = 0.3), Random(7), randomDelay = randomDelay)
                var tapsBefore = -1
                val played = g.onGrab
                g.onGrab = { n ->
                    played(n)
                    if (n == stopAt) {
                        tapsBefore = g.taps.size
                        bot.stopNow()
                    }
                }
                bot.run()
                val hasEnded = tapsBefore < 0
                if (!hasEnded && g.taps.size != tapsBefore) late += "$name, stop at picture $stopAt: ${g.acts()}"
                if (hasEnded || g.clock.t - startedAt > 12_000L) {
                    assertTrue(name, g.taps.isNotEmpty())
                    break
                }
            }
        }
        assertTrue(late.joinToString("\n"), late.isEmpty())
    }

    @Test
    fun t31_retryDetectorFlagsTaps() {
        for ((state, p) in listOf("run" to Pair(91.0, 491.0), "challenge_failed" to Pair(529.0, 390.0))) {
            val g = FakeForge(state = state)
            try {
                g.tapper.tap(p.first.toFloat(), p.second.toFloat(), 45)
            } catch (_: AssertionError) {
            }
            var flagged = false
            try { noRetryTaps(g) } catch (_: AssertionError) { flagged = true }
            assertTrue("$state tap not flagged", flagged)
        }
    }

    @Test
    fun gateClosed_framesNeverClassified_noUnknownScreenStop() {
        val g = FakeForge()
        val t0 = g.clock.t
        g.onTime = {
            if (g.clock.t in t0 + 600..t0 + 10_600) { g.onTop = false; g.state = "countdown" }
            else if (!g.onTop) { g.onTop = true; g.state = "main" }
        }
        val r = run(g, 15_000) { f, _ -> f.clock.t > t0 + 12_000 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("wait_forge_game"))
        assertTrue(g.hasLog("log_forge_game_back"))
        assertTrue(r.bot.stats.waitedMs >= 9_000)
    }

    @Test
    fun gateClosed_timeNotCountedInMaxMinutes() {
        val g = FakeForge()
        val t0 = g.clock.t
        g.onTime = { g.onTop = g.clock.t !in t0 + 300..t0 + 30_300 }
        val r = run(g, 120_000, settings = s(maxMinutes = 0.1))
        assertEquals(StopReason.FORGE_TIME_UP, r.reason)
        assertTrue("ended at ${g.clock.t - t0}", g.clock.t - t0 >= 36_000)
    }

    @Test
    fun gateClosed_stopEndsTheWaitAtOnce() {
        val g = FakeForge()
        val t0 = g.clock.t
        g.onTime = { if (g.clock.t >= t0 + 600) g.onTop = false }
        val r = run(g, 2_000)
        assertEquals(StopReason.USER, r.reason)
        assertTrue(g.clock.t - t0 < 3_000)
    }

    @Test
    fun notSentOnce_recheckAndSendAgain_countedOnce() {
        val g = FakeForge(full = true)
        var first = true
        g.tapResult = { name -> if (name == "sell_all" && first) { first = false; TapResult.NOT_SENT } else TapResult.COMPLETED }
        val r = run(g, 20_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, g.sells)
        assertEquals(3, g.tapperCalls)
        assertEquals(1, r.bot.stats.sold)
    }

    @Test
    fun notSentTwice_tapFailed() {
        val g = FakeForge(full = true)
        g.tapResult = { name -> if (name == "sell_all") TapResult.NOT_SENT else TapResult.COMPLETED }
        val r = run(g, 20_000, settings = s(upgrade = false))
        assertEquals(StopReason.TAP_FAILED, r.reason)
        assertEquals(0, g.sells)
    }

    @Test
    fun cancelledTap_neverResent() {
        val g = FakeForge(full = true)
        g.tapResult = { name -> if (name == "sell_all") TapResult.CANCELLED else TapResult.COMPLETED }
        val r = run(g, 20_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), 1, g.taps.count { it.state == "storage" })
    }

    @Test
    fun gateClosesAtTheTap_notSent_waitRecheckThenTap() {
        val g = FakeForge(full = true)
        var closed = false
        g.tapResult = { name ->
            if (name == "sell_all" && !closed) {
                closed = true
                g.offTopUntil = g.clock.t + 3_000
                TapResult.NOT_SENT
            } else TapResult.COMPLETED
        }
        val r = run(g, 30_000, settings = s(upgrade = false)) { _, b -> b.stats.sold == 1 }
        assertEquals(r.toString(), 1, r.bot.stats.sold)
        assertEquals(1, g.sells)
        assertTrue(g.hasLog("wait_forge_game"))
    }

    @Test
    fun tapInsideThePanel_refused() {
        val g = FakeForge(full = true)
        g.panelRect = IntRect(650, 450, 60, 60)
        val r = run(g, 10_000, settings = s(upgrade = false))
        assertEquals(StopReason.TAP_FAILED, r.reason)
        assertEquals(0, g.tapperCalls)
    }

    @Test
    fun userTouches_waitThenTouchBusy() {
        val g = FakeForge(full = true)
        g.touchFrom = g.clock.t
        g.touchUntil = Long.MAX_VALUE
        val r = run(g, 30_000, settings = s(upgrade = false))
        assertEquals(StopReason.TOUCH_BUSY, r.reason)
        assertEquals(listOf("10"), r.bot.stopArgs)
        assertEquals(0, g.tapperCalls)
    }

    @Test
    fun wide_startOnUnknownScreen_waitsForMainThenLocks() {
        val g = FakeForge(state = "unknown", wide = true)
        val t0 = g.clock.t
        g.onGrab = { if (g.clock.t >= t0 + 3_000 && g.state == "unknown") g.state = "main" }
        val r = run(g, 6_000)
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue(g.hasLog("wait_forge_main"))
        assertEquals(g.layout, g.vision.layout)
    }

    @Test
    fun wide_noMainWithin10s_notForge() {
        val g = FakeForge(state = "unknown", wide = true)
        val t0 = g.clock.t
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.FORGE_NOT_FORGE, r.reason)
        assertEquals(emptyList<String>(), r.acts)
        assertTrue(g.clock.t - t0 in 10_000..12_000)
    }

    @Test
    fun wide_stopWhileWaitingForMain_userStop() {
        val g = FakeForge(state = "unknown", wide = true)
        val t0 = g.clock.t
        val r = run(g, 60_000) { f, _ -> f.clock.t > t0 + 2_000 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(emptyList<String>(), r.acts)
        assertTrue("stopped late: ${g.clock.t - t0}", g.clock.t - t0 < 4_000)
    }

    @Test
    fun wide_levelUpAtStart_closedThenLocks_runGoesOn() {
        for (randomOffset in listOf(false, true)) {
            val g = FakeForge(state = "levelup", full = true, wide = true)
            val r = run(g, 20_000, settings = s(upgrade = false), randomOffset = randomOffset) { f, b ->
                b.stats.sold == 1 && f.state == "main"
            }
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), listOf("tap_close", "storage", "sell_all"), r.acts)
            val tap = g.taps.first()
            assertEquals("levelup", tap.state)
            if (!randomOffset) {
                assertEquals(g.tapClose.first.toDouble(), tap.x, 0.01)
                assertEquals(g.tapClose.second.toDouble(), tap.y, 0.01)
            }
            assertFalse("the bot handles the popup itself: no 'open the main screen' warning", g.hasLog("wait_forge_main"))
            assertTrue(g.hasLog("log_forge_popup_closed", "@log_forge_scr_levelup"))
            assertEquals(1, r.bot.stats.popupsClosed)
            assertEquals(g.layout, g.vision.layout)
            clean(r)
        }
    }

    @Test
    fun wide_storageAtStart_closedThenLocks() {
        val g = FakeForge(state = "storage", wide = true)
        val r = run(g, 20_000) { f, _ -> f.vision.layout == f.layout && f.state == "main" }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("tap_close"), r.acts)
        assertTrue(g.hasLog("log_forge_popup_closed", "@log_forge_scr_storage"))
        assertEquals(g.layout, g.vision.layout)
        clean(r)
    }

    @Test
    fun wide_popupClosed_lockWaitStartsAgain() {
        val g = FakeForge(state = "unknown", wide = true)
        val t0 = g.clock.t
        g.onGrab = {
            val closedAt = g.times.lastOrNull()
            if (closedAt == null) { if (g.clock.t >= t0 + 6_000) g.state = "levelup" }
            else g.state = if (g.clock.t < closedAt + 8_000) "unknown" else "main"
        }
        val r = run(g, 30_000) { f, _ -> f.vision.layout == f.layout }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("tap_close"), r.acts)
        assertEquals(g.layout, g.vision.layout)
        assertTrue("locked at ${g.clock.t - t0}", g.clock.t - t0 > 14_000)
    }

    private fun lockedWithoutWarning(r: Run) {
        assertEquals(r.toString(), r.g.layout, r.g.vision.layout)
        assertFalse(r.toString(), r.g.hasLog("wait_forge_main"))
    }

    @Test
    fun startOnUpgradePanel_handledThenRuns() = both { wide ->
        for (randomOffset in listOf(false, true)) {
            val g = FakeForge(state = "upgrade", cards = listOf(1 to 1, 2 to 0), wide = wide)
            val r = run(g, 30_000, randomOffset = randomOffset) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 1 }
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), 1, r.bot.stats.upgrades)
            if (wide) {
                assertEquals(r.toString(), listOf("close_upgrade", "upgrade_btn", "buy 1", "close_upgrade"), r.acts)
                val tap = g.taps.first()
                assertEquals("upgrade", tap.state)
                if (!randomOffset) {
                    assertEquals(g.layout.UPGRADE_CLOSE.first.toDouble(), tap.x, 0.01)
                    assertEquals(g.layout.UPGRADE_CLOSE.second.toDouble(), tap.y, 0.01)
                }
                lockedWithoutWarning(r)
            } else {
                assertEquals(r.toString(), listOf("buy 1", "close_upgrade"), r.acts)
            }
            clean(r)
        }
    }

    @Test
    fun startOnUpgradePanel_upgradesOff_closedOnly() = both { wide ->
        val g = FakeForge(state = "upgrade", cards = listOf(1 to 1), wide = wide)
        val r = run(g, 5_000, settings = s(upgrade = false)) { f, _ -> f.state == "main" && "close_upgrade" in f.acts() }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("close_upgrade"), r.acts)
        assertEquals(0, r.bot.stats.upgrades)
        if (wide) lockedWithoutWarning(r)
        clean(r)
    }

    @Test
    fun startOnChallengeWinPopup_confirmOnce() = both { wide ->
        for (randomOffset in listOf(false, true)) {
            val g = FakeForge(state = "challenge_success", dots = 4, wide = wide)
            val r = run(g, 20_000, settings = s(upgrade = false), randomOffset = randomOffset) { f, _ ->
                "confirm" in f.acts() && f.state == "main"
            }
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), listOf("confirm", "tap_close"), r.acts)
            assertEquals(1, r.bot.stats.challenges)
            assertTrue(g.hasLog("log_forge_challenge_won", "1"))
            if (wide) lockedWithoutWarning(r)
            clean(r)
        }
    }

    @Test
    fun startOnChallengeLosePopup_backOnce_neverRetry() = both { wide ->
        for (randomOffset in listOf(false, true)) {
            val g = FakeForge(state = "challenge_failed", dots = 4, wide = wide)
            val r = run(g, 20_000, settings = s(upgrade = false), randomOffset = randomOffset) { f, _ ->
                "back" in f.acts() && f.state == "main"
            }
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), listOf("back"), r.acts)
            assertEquals(1, r.bot.stats.challengeFails)
            assertTrue("the Challenge waits CHALLENGE_RETRY", r.bot.cool.containsKey("challenge"))
            if (wide) lockedWithoutWarning(r)
            clean(r)
        }
    }

    @Test
    fun wide_resultPopupAtStart_slowWayBack_waitsLikeTheRun() {
        val g = FakeForge(state = "challenge_failed", wide = true)
        g.onGrab = {
            g.times.lastOrNull()?.let { at ->
                g.until.remove("run")
                g.state = if (g.clock.t < at + 15_000) "countdown" else "main"
            }
        }
        val r = run(g, 40_000, settings = s(upgrade = false)) { f, _ -> f.vision.layout == f.layout }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertEquals(r.toString(), listOf("back"), r.acts)
        assertEquals(g.layout, g.vision.layout)
        assertTrue("locked at ${g.clock.t - g.times[0]}", g.clock.t - g.times[0] >= 15_000)
    }

    @Test
    fun startOnResultPopupAwayFromItsPlace_noTap_unsupported() = both { wide ->
        val g = FakeForge(state = "challenge_failed", wide = wide)
        g.popupShift = 60
        val r = run(g, 30_000)
        assertEquals(r.toString(), StopReason.UNSUPPORTED_SCREEN, r.reason)
        assertEquals(0, g.tapperCalls)
        assertTrue(g.diagTags.contains("result_popup_place"))
    }

    @Test
    fun startDuringChallenge_noTapUntilResult() = both { wide ->
        for ((result, tap) in listOf("failed" to "back", "success" to "confirm")) {
            val g = FakeForge(state = "run", dots = 4, wide = wide)
            val t0 = g.clock.t
            g.afterResult = result
            g.until["run"] = t0 + 15_000
            val r = run(g, 40_000, settings = s(upgrade = false, challenge = false)) { f, _ -> tap in f.acts() && f.state == "main" }
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), tap, r.acts.first())
            assertEquals(1, r.acts.count { it == tap })
            assertTrue("tap before the Challenge ended", g.taps.all { it.at >= t0 + 15_000 })
            if (wide) lockedWithoutWarning(r)
            clean(r)
        }
    }

    @Test
    fun wide_startDuringChallenge_oneLayoutSearchUntilTheResult() {
        for ((result, tap) in listOf("failed" to "back", "success" to "confirm")) {
            val g = FakeForge(state = "run", dots = 4, wide = true)
            g.afterResult = result
            g.until["run"] = g.clock.t + 15_000
            var fightLooks = 0
            var fightLocks = 0
            g.onGrab = { if (g.state == "run" && g.tapperCalls == 0) { fightLooks++; fightLocks = g.locks } }
            val r = run(g, 40_000, settings = s(upgrade = false, challenge = false)) { f, _ -> tap in f.acts() && f.state == "main" }
            assertEquals(r.toString(), tap, r.acts.first())
            assertTrue("$fightLooks looks", fightLooks > 20)
            assertEquals("layout searches in $fightLooks looks", 1, fightLocks)
            lockedWithoutWarning(r)
            clean(r)
        }
    }

    @Test
    fun wide_unknownScreenBeforeTheLock_isSearchedOnEveryLook() {
        val g = FakeForge(state = "countdown", wide = true)
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.FORGE_NOT_FORGE, r.reason)
        assertEquals(g.grabs, g.locks)
    }

    @Test
    fun startDuringChallenge_tooLong_challengeStuck_noTap() = both { wide ->
        val g = FakeForge(state = "run", wide = wide)
        val t0 = g.clock.t
        g.until["run"] = t0 + 600_000
        val r = run(g, 120_000)
        assertEquals(r.toString(), StopReason.FORGE_CHALLENGE_STUCK, r.reason)
        assertEquals(listOf("40"), r.bot.stopArgs)
        assertEquals(0, g.tapperCalls)
        assertTrue("stopped at ${g.clock.t - t0}", g.clock.t - t0 in 40_000..45_000)
    }

    @Test
    fun startDuringChallenge_stop_userStopNoTap() = both { wide ->
        val g = FakeForge(state = "run", wide = wide)
        val t0 = g.clock.t
        g.until["run"] = t0 + 600_000
        val r = run(g, 60_000) { f, _ -> f.clock.t > t0 + 2_000 }
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(0, g.tapperCalls)
        assertTrue("stopped late: ${g.clock.t - t0}", g.clock.t - t0 < 4_000)
    }

    @Test
    fun startOnUnknownScreen_noTap_stillStops() = both { wide ->
        for (state in listOf("unknown", "countdown")) {
            val g = FakeForge(state = state, wide = wide)
            val t0 = g.clock.t
            val r = run(g, 60_000)
            assertEquals("$state $r", StopReason.FORGE_NOT_FORGE, r.reason)
            assertEquals(0, g.tapperCalls)
            if (wide) {
                assertTrue(g.hasLog("wait_forge_main"))
                assertTrue("$state stopped at ${g.clock.t - t0}", g.clock.t - t0 in 10_000..12_000)
            } else {
                assertTrue("$state stopped at ${g.clock.t - t0}", g.clock.t - t0 < 2_000)
            }
        }
    }

    @Test
    fun wide_mainScreenThatDoesNotLock_noTap_notForge() {
        val g = FakeForge(full = true, fever = "100", wide = true)
        g.lockFails = true
        val t0 = g.clock.t
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.FORGE_NOT_FORGE, r.reason)
        assertEquals(0, g.tapperCalls)
        assertTrue(g.hasLog("wait_forge_main"))
        assertTrue(g.clock.t - t0 in 10_000..12_000)
    }

    @Test
    fun wide_connectionErrorBeforeLock_stopAtOnce() {
        val g = FakeForge(state = "connection", wide = true)
        val t0 = g.clock.t
        val r = run(g, 60_000)
        assertEquals(r.toString(), StopReason.FORGE_CONNECTION, r.reason)
        assertEquals(0, g.tapperCalls)
        assertTrue(g.clock.t - t0 < 2_000)
    }

    @Test
    fun resultPopupShifted_noBack_unsupported() = both { wide ->
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed"), wide = wide)
        g.popupShift = 60
        val r = run(g, 30_000, settings = s(upgrade = false))
        assertEquals(r.toString(), StopReason.UNSUPPORTED_SCREEN, r.reason)
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn"), r.acts)
        assertTrue(g.taps.none { it.state == "challenge_failed" })
        assertTrue(g.diagTags.contains("result_popup_place"))
    }

    @Test
    fun resultPopupInPlace_backTapped() {
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed"), wide = true)
        g.popupShift = 4
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, _ -> "back" in f.acts() && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back"), r.acts)
        clean(r)
    }

    @Test
    fun wide_arrowOutsideUpgradePanel_neverTapped() {
        val g = FakeForge(cards = listOf(1 to 1, 2 to 1, 3 to 0), wide = true)
        g.strayArrowX = 1188
        val r = run(g, 60_000) { f, b -> f.state == "main" && !f.badge && b.stats.upgrades >= 2 }
        assertEquals(r.toString(), 2, r.bot.stats.upgrades)
        assertEquals(r.toString(), StopReason.USER, r.reason)
        assertTrue("tap outside the panel: ${g.taps}", g.taps.none { it.x >= 1170 })
        clean(r)
    }

    @Test
    fun pcFrame_startOnPopup_noLockWait() {
        val r = run(FakeForge(state = "crafting"), 5_000) { f, _ -> f.state == "main" }
        assertFalse(r.g.hasLog("wait_forge_main"))
        assertEquals(listOf("tap_close"), r.acts)
    }

    @Test
    fun gFormat() {
        assertEquals("5", IdleForgeBot.g(5.0))
        assertEquals("0.01", IdleForgeBot.g(0.01))
        assertEquals("0.3", IdleForgeBot.g(0.3))
        assertEquals("1.5", IdleForgeBot.g(1.5))
        assertEquals("60", IdleForgeBot.g(60.0))
    }

    private fun popupAfterTap(g: FakeForge, tap: String, after: Int = 1, popup: String = "levelup", then: () -> Unit = {}) {
        var grabs = -1
        g.tapResult = { name ->
            if (name == tap && grabs < 0) { grabs = 0; then() }
            TapResult.COMPLETED
        }
        g.onGrab = { if (grabs >= 0 && ++grabs == after) g.state = popup }
    }

    private fun tracedInstead(g: FakeForge, what: String) =
        assertTrue(g.logs.filter { it.key == "trace" }.toString(),
            g.logs.any { it.key == "trace" && it.args == listOf("levelup popup appeared instead of $what: closing it first") })

    @Test
    fun levelUpInsteadOfUpgradePanel_closed_upgradeAgain() = both { wide ->
        val g = FakeForge(cards = listOf(1 to 1), wide = wide)
        popupAfterTap(g, "upgrade_btn") { g.dropUpgradeTaps = 1 }
        val r = run(g, 30_000) { f, b -> f.state == "main" && b.stats.upgrades >= 1 }
        assertEquals(r.toString(), listOf("upgrade_btn", "tap_close", "upgrade_btn", "buy 1"), r.acts.take(4))
        assertEquals(listOf("levelup"), g.clicks.filter { it.second == "tap_close" }.map { it.first }.take(1))
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(1, r.bot.stats.upgrades)
        tracedInstead(g, "the Upgrade panel")
        clean(r)
    }

    @Test
    fun levelUp1700msAfterUpgradeTap_closed_upgradeAgain() {
        val g = FakeForge(cards = listOf(1 to 1), dropUpgradeTaps = 2)
        var tappedAt = -1L
        g.tapResult = { name ->
            if (name == "upgrade_btn" && tappedAt < 0) tappedAt = g.clock.t
            TapResult.COMPLETED
        }
        g.onGrab = { if (tappedAt >= 0 && g.clock.t >= tappedAt + 1_700) { g.state = "levelup"; tappedAt = Long.MAX_VALUE / 2 } }
        val r = run(g, 30_000) { f, b -> f.state == "main" && b.stats.upgrades >= 1 }
        assertEquals(r.toString(), listOf("upgrade_btn", "tap_close", "upgrade_btn", "upgrade_btn", "buy 1"), r.acts.take(5))
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        assertEquals(1, r.bot.stats.upgrades)
        tracedInstead(g, "the Upgrade panel")
        clean(r)
    }

    @Test
    fun unknownInsteadOfUpgradePanel_stillStops() {
        val g = FakeForge(cards = listOf(1 to 1))
        popupAfterTap(g, "upgrade_btn", popup = "unknown") { g.dropUpgradeTaps = 1 }
        val r = run(g, 30_000)
        assertEquals(r.toString(), listOf("upgrade_btn"), r.acts)
        assertEquals(StopReason.FORGE_UNKNOWN_POPUP, r.reason)
        assertTrue(r.toString(), g.clock.t - g.times.last() >= IdleForgeBot.COVERED_WAIT)
    }

    @Test
    fun levelUpInsteadOfStorage_closed_sellOnce() = both { wide ->
        val g = FakeForge(full = true, wide = wide)
        popupAfterTap(g, "storage")
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "tap_close", "storage", "sell_all"), r.acts)
        assertEquals("levelup", g.clicks[1].first)
        assertEquals(1, g.sells)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        tracedInstead(g, "the storage")
        clean(r)
    }

    @Test
    fun levelUpCoversStorageBeforeSellAll_closed_sellOnce() {
        val g = FakeForge(full = true)
        popupAfterTap(g, "storage", after = 2)
        val r = run(g, 20_000, settings = s(upgrade = false)) { f, b -> b.stats.sold == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("storage", "tap_close", "storage", "sell_all"), r.acts)
        assertEquals(1, g.sells)
        assertEquals(StopReason.USER, r.reason)
        tracedInstead(g, "the storage")
        clean(r)
    }

    @Test
    fun levelUpAfterSellAll_closed_noSecondSellAll() {
        val g = FakeForge(full = true)
        popupAfterTap(g, "sell_all")
        val r = run(g, 8_000, settings = s(upgrade = false))
        assertEquals(r.toString(), listOf("storage", "sell_all", "tap_close"), r.acts)
        assertEquals("levelup", g.clicks[2].first)
        assertEquals(1, g.sells)
        assertEquals(0, r.bot.stats.sold)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        tracedInstead(g, "the forge after Sell All")
        clean(r)
    }

    @Test
    fun levelUpInsteadOfPromotionRewards_closed_challengeAgain() {
        val g = FakeForge(dots = 4, lit = true)
        popupAfterTap(g, "challenge_label")
        val r = run(g, 30_000, settings = s(upgrade = false)) { f, b -> b.stats.challenges == 1 && f.state == "main" }
        assertEquals(r.toString(), listOf("challenge_label", "tap_close", "challenge_label", "challenge_btn", "confirm"),
            r.acts.take(5))
        assertEquals("levelup", g.clicks[1].first)
        assertEquals(StopReason.USER, r.reason)
        assertFalse(r.bot.failed)
        tracedInstead(g, "Promotion Rewards")
        clean(r)
    }


    private fun preset(verdict: UpgradeVerdict = UpgradeVerdict.BOUGHT, unsure: Int = 0,
                       afterLoss: Boolean = true, then: (IdleForgeBot) -> Unit = {}): (IdleForgeBot) -> Unit = { b ->
        b.afterLoss = afterLoss
        b.verdict = verdict
        b.unsureChecks = unsure
        then(b)
    }

    private fun logCount(g: FakeForge, key: String, vararg args: String) =
        g.logs.count { it.key == key && (args.isEmpty() || it.args == args.toList()) }

    private fun failPopup(wide: Boolean = false) = FakeForge(state = "challenge_failed", dots = 4, cards = LOCKED, wide = wide).also {
        it.lostSinceWin = true
        it.checkedSinceBack = true
    }

    private fun lost2(wide: Boolean = false, retryDialog: String? = null, dialogFade: Long = 0, dropRetryTaps: Int = 0,
                      retryTo: String = "battle") =
        FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "failed", "success"), cards = LOCKED, wide = wide,
            retryDialog = retryDialog, dialogFade = dialogFade, dropRetryTaps = dropRetryTaps, retryTo = retryTo)

    private val won: (FakeForge, IdleForgeBot) -> Boolean = { f, b -> b.stats.challenges == 1 && f.state == "main" }

    @Test
    fun afterLoss_L2_redPrices_noChallengeUntilBought() = both { wide ->
        val moneyAt = 300_000L
        val g = FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "success"), cards = listOf(1 to 1, 2 to 1) + LOCKED.take(5),
            left = setOf(1, 2), moneyAt = moneyAt, wide = wide)
        val t0 = g.clock.t
        val r = run(g, 900_000, until = won)
        val a = r.acts
        val firstBuy = a.indexOfFirst { it.startsWith("buy") }
        val labels = a.withIndex().filter { it.value == "challenge_label" }.map { it.index }
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back", "upgrade_btn"), a.take(4))
        assertTrue(r.toString(), g.times[3] < t0 + moneyAt && firstBuy > 0 && a.take(firstBuy).count { it == "upgrade_btn" } >= 2)
        assertEquals(r.toString(), 2, labels.size)
        assertTrue(r.toString(), labels[1] > a.indexOfLast { it.startsWith("buy") } && g.times[labels[1]] >= t0 + moneyAt)
        assertEquals(r.toString(), listOf("buy 1", "buy 2"), a.filter { it.startsWith("buy") }.sorted())
        assertEquals(listOf(2, 1, 1), listOf(r.bot.stats.upgrades, r.bot.stats.challengeFails, r.bot.stats.challenges))
        assertTrue(r.toString(), "retry" !in a)
        assertEquals(r.g.logKeys().toString(), 1, logCount(g, "log_forge_upgrades_left"))
        assertEquals(1, logCount(g, "log_forge_upgrades_all_bought"))
        assertEquals(0, logCount(g, "log_forge_upgrade_none"))
        clean(r)
    }

    @Test
    fun afterLoss_L3_allBought_secondLossRetry_win() = both { wide ->
        val g = lost2(wide)
        val r = run(g, 300_000, until = won)
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back", "upgrade_btn", "close_upgrade",
            "challenge_label", "challenge_btn", "retry", "confirm", "tap_close"), r.acts)
        assertEquals(listOf(2, 1, 0), listOf(r.bot.stats.challengeFails, r.bot.stats.challenges, r.bot.lossStreak))
        assertEquals(1, g.retryAllowed.size)
        assertTrue(g.hasLog("log_forge_upgrades_all_bought"))
        assertTrue(g.logKeys().toString(), g.hasLog("log_forge_challenge_lost_retry", "2", "2"))
        assertTrue(g.hasLog("log_forge_challenge_lost", "1", "1", "60"))
        clean(r)
    }

    @Test
    fun afterLoss_L4_confirmDialog() {
        both { wide ->
            val g = lost2(wide, retryDialog = "lit")
            val r = run(g, 300_000, until = won)
            assertEquals(r.toString(), listOf("challenge_btn", "retry", "retry_confirm", "confirm", "tap_close"), r.acts.takeLast(5))
            assertEquals(1, r.bot.stats.challenges)
            assertTrue(g.hasLog("log_forge_retry_confirm"))
            assertEquals("Confirm of the dialog is not a new Challenge", 2, logCount(g, "log_forge_challenge_started"))
            clean(r)
        }
        val g = lost2(retryDialog = "fade", dialogFade = 1_000)
        val r = run(g, 300_000, until = won)
        val a = r.acts
        assertEquals(r.toString(), 1, a.count { it == "retry_confirm" })
        assertTrue(r.toString(), g.times[a.indexOf("retry_confirm")] - g.dialogAt >= 1_000)
        assertEquals(1, r.bot.stats.challenges)
        clean(r)
        val g2 = FakeForge(retryDialog = "lit")
        val t0 = g2.clock.t
        g2.onTime = { if (g2.clock.t >= t0 + 600 && g2.state == "main") g2.state = "retry_confirm" }
        val r2 = run(g2, 20_000)
        assertEquals(r2.toString(), StopReason.FORGE_UNKNOWN_POPUP, r2.reason)
        assertTrue(r2.toString(), g2.taps.isEmpty())
        val g3 = lost2(retryDialog = "vanish")
        val r3 = run(g3, 300_000, until = won)
        assertTrue(r3.toString(), "retry" in r3.acts && "retry_confirm" !in r3.acts)
        assertEquals(r3.toString(), StopReason.USER, r3.reason)
        assertEquals(1, r3.bot.stats.challenges)
        clean(r3)
    }

    @Test
    fun afterLoss_L5_retryIgnored_orNoFight() = both { wide ->
        val g = lost2(wide, dropRetryTaps = 2)
        val r = run(g, 300_000, until = won)
        assertEquals(r.toString(), 3, r.acts.count { it == "retry" })
        assertEquals(listOf(1, 2), listOf(r.bot.stats.challenges, r.bot.stats.challengeFails))
        assertEquals(1, unanswered(g, "Retry", 2))
        clean(r)
        val g2 = lost2(wide, dropRetryTaps = 99)
        val r2 = run(g2, 300_000)
        assertEquals(r2.toString(), IdleForgeBot.TAPS, r2.acts.count { it == "retry" })
        assertEquals(StopReason.FORGE_NO_EFFECT, r2.reason)
        assertEquals(listOf("Retry", IdleForgeBot.TAPS.toString()), r2.bot.stopArgs)
        assertEquals(1, r2.bot.stats.challengeFails)
        for (to in listOf("run_main", "main")) {
            val g3 = lost2(wide, retryTo = to)
            val r3 = run(g3, 300_000)
            val a = r3.acts
            assertEquals(r3.toString(), listOf("retry"), a.takeLast(1))
            assertEquals(r3.toString(), StopReason.FORGE_UNEXPECTED, r3.reason)
            assertEquals(listOf("Retry", "@log_forge_scr_main"), r3.bot.stopArgs)
            if (to == "main") assertTrue(r3.toString(), g3.clock.t - g3.times[a.lastIndexOf("retry")] >= IdleForgeBot.CHALLENGE_WAIT)
        }
    }

    @Test
    fun afterLoss_L6_stopOnLostPopup_back_stopDuringDialog() {
        val g = failPopup()
        val r = run(g, 10_000, setup = preset()) { f, _ -> "retry" in f.acts() }
        assertEquals(r.toString(), listOf("retry"), r.acts.take(1))
        clean(r)
        val gw = failPopup(wide = true)
        val rw = run(gw, 10_000, setup = preset()) { f, _ -> f.acts().isNotEmpty() }
        assertEquals(rw.toString(), listOf("back"), rw.acts.take(1))
        val g2 = failPopup()
        val r2 = run(g2, 10_000, setup = preset { it.stop() })
        assertEquals(r2.toString(), listOf("back"), r2.acts)
        assertEquals(StopReason.USER, r2.reason)
        clean(r2)
        val g3 = lost2(retryDialog = "fade", dialogFade = 300_000)
        val r3 = run(g3, 300_000) { f, _ -> f.state == "retry_confirm" }
        assertEquals(r3.toString(), listOf("retry"), r3.acts.takeLast(1))
        assertEquals(StopReason.USER, r3.reason)
        clean(r3)
    }

    @Test
    fun afterLoss_L7_timeUpOnLostPopup_back() {
        val g = failPopup()
        val r = run(g, 10_000, settings = s(maxMinutes = 0.0001), setup = preset())
        assertEquals(r.toString(), listOf("back"), r.acts)
        assertEquals(StopReason.FORGE_TIME_UP, r.reason)
        clean(r)
    }

    @Test
    fun afterLoss_L8_tenLossesInARow_stop() {
        val shown = mutableListOf<Int>()
        val max = IdleForgeBot.LOSS_STREAK_MAX
        val g = FakeForge(dots = 4, lit = true, outcomes = List(max) { "failed" } + "success", cards = LOCKED, countdown = 200, runFor = 300)
        val r = run(g, 900_000, onStats = { shown.add(it.challengeFails) })
        val a = r.acts
        assertEquals(r.toString(), StopReason.FORGE_CHALLENGE_LOST_STREAK, r.reason)
        assertEquals(listOf(max.toString()), r.bot.stopArgs)
        assertTrue(r.bot.failed)
        assertTrue(g.diagTags.toString(), "challenge_lost_streak" in g.diagTags && "dump_error" in g.diagTags)
        assertEquals(max, r.bot.stats.challengeFails)
        assertTrue("the counter showed $max before the stop", max in shown)
        assertEquals(r.toString(), listOf(2, max - 2, 2), listOf(a.count { it == "back" }, a.count { it == "retry" }, a.count { it == "challenge_label" }))
        assertEquals("back", a.last())
        assertEquals("no 11th Challenge", listOf("success"), g.outcomes.toList())
        assertTrue(g.hasLog("log_forge_challenge_lost", max.toString(), max.toString(), "60"))
        clean(r)
        val nine = List(max - 1) { "failed" }
        val g2 = FakeForge(dots = 4, lit = true, outcomes = nine + "success" + nine + "success", cards = LOCKED, countdown = 200,
            runFor = 300, winRearm = true)
        val r2 = run(g2, 1_800_000) { f, b -> b.stats.challenges == 2 && f.state == "main" }
        val a2 = r2.acts
        assertEquals(r2.toString(), StopReason.USER, r2.reason)
        assertEquals(listOf(2 * (max - 1), 2), listOf(r2.bot.stats.challengeFails, r2.bot.stats.challenges))
        assertEquals(r2.toString(), listOf(2, 2 * (max - 2)), listOf(a2.count { it == "back" }, a2.count { it == "retry" }))
        clean(r2)
    }

    @Test
    fun afterLoss_L9_noDeadlock_checkWhileUpgradeCools() {
        val g = FakeForge(dots = 4)
        val bot = IdleForgeBot(g.io, g.vision, ForgeSettings())
        val frame = g.frames.grab()!!
        bot.afterLoss = true
        val jobs = listOf(Triple(UpgradeVerdict.DUE, 0, true), Triple(UpgradeVerdict.PRICED, 0, true),
            Triple(UpgradeVerdict.PRICED, 0, false), Triple(UpgradeVerdict.UNSURE, 1, true), Triple(UpgradeVerdict.UNSURE, 1, false),
            Triple(UpgradeVerdict.UNSURE, 2, false), Triple(UpgradeVerdict.BOUGHT, 0, true)).map { (v, unsure, cool) ->
            bot.verdict = v
            bot.unsureChecks = unsure
            if (cool) bot.cool["upgrade"] = g.clock.t + 60_000 else bot.cool.remove("upgrade")
            bot.nextJob(frame)
        }
        val up = IdleForgeBot.Job.UPGRADE
        val ch = IdleForgeBot.Job.CHALLENGE
        assertEquals(listOf(up, null, up, null, up, ch, ch), jobs)
        val g2 = FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "success"), cards = listOf(1 to 1) + LOCKED.take(6), badgeOff = true)
        val r = run(g2, 300_000, setup = { it.cool["upgrade"] = g2.clock.t + 600_000 }, until = won)
        assertEquals(r.toString(), listOf("challenge_label", "challenge_btn", "back", "upgrade_btn", "buy 1", "close_upgrade", "upgrade_btn",
            "close_upgrade", "challenge_label", "challenge_btn", "confirm", "tap_close"), r.acts)
        clean(r)
    }

    @Test
    fun afterLoss_L10_challengeOff_back_noForcedUpgrade() {
        val g = FakeForge(state = "challenge_failed", dots = 4, cards = LOCKED)
        val r = run(g, 3_000, settings = s(challenge = false))
        assertEquals(r.toString(), listOf("back"), r.acts)
        assertTrue(r.bot.afterLoss)
        clean(r)
    }

    @Test
    fun afterLoss_L11_interruptedLook_keepsVerdict_purchaseSetsDue() {
        val g = FakeForge(state = "upgrade", cards = LOCKED)
        val r = run(g, 10_000, setup = preset(UpgradeVerdict.UNSURE, 1) { it.stop() })
        assertEquals(r.toString(), listOf("close_upgrade"), r.acts)
        assertEquals(UpgradeVerdict.UNSURE to 1, r.bot.verdict to r.bot.unsureChecks)
        assertTrue("upgrade" !in r.bot.cool || r.bot.cool.getValue("upgrade") <= g.clock.t)
        val g2 = FakeForge(state = "upgrade", cards = LOCKED)
        val t0 = g2.clock.t
        g2.onTime = { if (g2.clock.t >= t0 + 200 && g2.state == "upgrade" && "tap_close" !in g2.acts()) g2.state = "crafting" }
        val atClose = mutableListOf<Pair<UpgradeVerdict, Int>>()
        run(g2, 10_000, setup = preset(UpgradeVerdict.UNSURE, 1)) { f, b ->
            if ("tap_close" in f.acts() && atClose.isEmpty()) atClose.add(b.verdict to b.unsureChecks)
            atClose.isNotEmpty()
        }
        assertEquals(listOf(UpgradeVerdict.UNSURE to 1), atClose)
        val g3 = FakeForge(state = "upgrade", cards = listOf(1 to 1) + LOCKED.take(6))
        g3.onTime = { if ("buy 1" in g3.acts() && g3.state == "upgrade" && "tap_close" !in g3.acts()) g3.state = "crafting" }
        val atClose3 = mutableListOf<Pair<UpgradeVerdict, Int>>()
        val r3 = run(g3, 10_000, setup = preset(UpgradeVerdict.PRICED)) { f, b ->
            if ("tap_close" in f.acts() && atClose3.isEmpty()) atClose3.add(b.verdict to b.unsureChecks)
            atClose3.isNotEmpty()
        }
        assertEquals(r3.toString(), listOf("buy 1", "tap_close"), r3.acts.take(2))
        assertEquals(listOf(UpgradeVerdict.DUE to 0), atClose3)
    }

    @Test
    fun afterLoss_L12_levelUp_looksAgain() {
        val g = FakeForge(state = "levelup", cards = LOCKED)
        val r = run(g, 15_000, setup = preset()) { f, _ -> "close_upgrade" in f.acts() }
        assertEquals(r.toString(), listOf("tap_close", "upgrade_btn", "close_upgrade"), r.acts)
        assertEquals(UpgradeVerdict.BOUGHT, r.bot.verdict)
        clean(r)
        val r2 = run(FakeForge(state = "levelup", cards = LOCKED), 2_000)
        assertEquals(r2.toString(), listOf("tap_close"), r2.acts)
    }

    @Test
    fun afterLoss_L14_neverSure_twoLooksThenFight_backNeverRetry() = both { wide ->
        val g = lost2(wide)
        g.upgradesLeftOverride = { null }
        val r = run(g, 900_000, until = won)
        val a = r.acts
        assertEquals(r.toString(), 2, a.count { it == "back" })
        assertTrue(r.toString(), "retry" !in a)
        assertEquals(r.toString(), 4, a.count { it == "upgrade_btn" })
        assertEquals(1, r.bot.stats.challenges)
        assertEquals(g.logKeys().toString(), 2, logCount(g, "log_forge_upgrades_unsure", "2"))
        assertEquals(2, logCount(g, "log_forge_upgrades_unsure_fight"))
        clean(r)
        if (wide) return@both
        val g2 = FakeForge(state = "upgrade", cards = LOCKED, cardMarks = mapOf(12 to null))
        val r2 = run(g2, 10_000, setup = preset(UpgradeVerdict.DUE)) { f, _ -> "close_upgrade" in f.acts() }
        assertEquals(r2.toString(), UpgradeVerdict.UNSURE to 1, r2.bot.verdict to r2.bot.unsureChecks)
        assertTrue(g2.hasLog("log_forge_upgrades_unsure", "2"))
    }

    @Test
    fun challengeRunning_usesChallengeSleepInWaitSlices_andStopNowInterrupts() {
        val g = FakeForge(state = "run")
        val sleeps = ArrayList<Long>()
        g.onSleep = { sleeps.add(it) }
        val r = run(g, 5_000, stopTwice = true) { _, _ -> sleeps.size >= 16 }
        val expectedSlices = (IdleForgeBot.CHALLENGE_SLEEP / IdleForgeBot.WAIT_SLICE).toInt()
        assertEquals(800L, IdleForgeBot.CHALLENGE_SLEEP)
        assertEquals(8, expectedSlices)
        assertTrue(sleeps.toString(), sleeps.count { it == IdleForgeBot.WAIT_SLICE } >= expectedSlices)
        clean(r)

        val g2 = FakeForge(state = "run")
        val sleeps2 = ArrayList<Long>()
        g2.onSleep = { ms -> sleeps2.add(ms) }
        val r2 = run(g2, 5_000, stopTwice = true) { _, _ -> sleeps2.size >= 2 }
        assertEquals(StopReason.USER, r2.reason)
        assertTrue(sleeps2.toString(), sleeps2.size <= 3)
        assertTrue(sleeps2.toString(), sleeps2.all { it == IdleForgeBot.WAIT_SLICE })
        clean(r2)
    }

    @Test
    fun waitFor_napSubtractsGrabTime() {
        val g = FakeForge(full = true, sellDelay = 1_500)
        val sleeps = ArrayList<Long>()
        g.onSleep = { sleeps.add(it) }
        val r = run(g, 10_000, settings = s(upgrade = false)) { gg, b -> b.stats.sold == 1 && gg.state == "main" }
        assertEquals(r.toString(), listOf("storage", "sell_all"), r.acts)
        assertEquals(1, r.g.sells)
        assertTrue(sleeps.toString(), sleeps.count { it == IdleForgeBot.POLL_MS - 40 } >= 3)
        clean(r)
    }

    private fun s(sell: Boolean = true, upgrade: Boolean = true, challenge: Boolean = true, fever: Boolean = true,
                  missions: Boolean = true, requests: Boolean = true, maxMinutes: Double = 0.0, sellAt: Int = 0) =
        ForgeSettings(sell, upgrade, challenge, fever, missions, requests, checkEverySec = 0.3, maxMinutes = maxMinutes,
            sellAt = sellAt)

    private fun both(body: (Boolean) -> Unit) {
        body(false)
        body(true)
    }

    init {
        assertNotNull(ForgeLayout.PC)
    }

    companion object {
        val LOCKED: List<Pair<Int, Int>> = List(7) { 10 + it to 0 }
    }
}
