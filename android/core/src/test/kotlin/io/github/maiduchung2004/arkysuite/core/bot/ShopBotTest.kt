package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.Item.COVENANT
import io.github.maiduchung2004.arkysuite.core.bot.Item.FRIENDSHIP
import io.github.maiduchung2004.arkysuite.core.bot.Item.MYSTIC
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShopBotTest {
    private val confirmNames = setOf("buy_confirm", "refresh_confirm")

    private fun msg(g: FakeGame, bot: ShopBot) =
        "taps=${g.taps.map { it.name }} stats=${bot.stats} args=${bot.stopArgs} logs=${g.logKeys()} diag=${g.diagTags}"

    private fun runBot(g: FakeGame, limits: Limits, targets: List<Item> = listOf(COVENANT, MYSTIC)): Pair<ShopBot, StopReason> {
        val bot = g.bot(limits, targets)
        return bot to bot.run()
    }

    private fun assertSaneTaps(g: FakeGame, randomDelay: Boolean = true) {
        for (t in g.taps) {
            if (!t.name.startsWith("swipe")) {
                if (randomDelay) assertTrue("hold ${t.ms}", t.ms in TapPlan.TAP_HOLD_MS)
                else assertEquals("hold", TapPlan.FIXED_HOLD_MS, t.ms)
                assertTrue("tap ${t.name} at ${t.x},${t.y} missed", t.name != "miss")
                assertTrue("tap above LIST_TOP_Y", t.y >= 55f)
            } else {
                assertEquals(TapPlan.SWIPE_MS, t.ms)
            }
        }
    }

    @Test fun timeLimitCancelsUnconfirmedPurchase() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null), gold = 10_000_000, stone = 1_000)
        g.onTap = { if (it.name == "buy_row") g.clock.t += 60_000 }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 2, maxMinutes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.SHOP_TIME_UP, reason)
        assertEquals(m, 1, g.count("buy_cancel"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertEquals(m, 0, g.count("refresh_confirm"))
        assertFalse(m, bot.failed)
    }

    @Test fun timeLimitAfterConfirmTapCountsPurchase() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null), gold = 10_000_000, stone = 1_000)
        var tapped: FakeGame.Popup.Buy? = null
        var closeAt = Long.MAX_VALUE
        g.buyConfirmEffect = { gg, p -> gg.clock.t += 60_000; tapped = p; closeAt = gg.clock.t + 2_000 }
        g.onGrab = {
            val p = tapped
            if (p != null && g.clock.t >= closeAt) {
                g.popup = null; g.gold -= p.item.price; g.rows[p.row].sold = true; g.version++; tapped = null
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 2, maxMinutes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.SHOP_TIME_UP, reason)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(m, 0, g.count("buy_cancel"))
        assertEquals(m, 1, bot.stats.bought[COVENANT])
        assertEquals(m, COVENANT.price, bot.stats.goldSpent)
        assertEquals(m, 0, g.count("refresh_confirm"))
        assertFalse(m, bot.failed)
    }

    @Test fun happyPath() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC), gold = 10_000_000, stone = 1_000)
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 2, g.count("buy_confirm"))
        assertEquals(m, 2, g.count("refresh_confirm"))
        assertEquals(m, 2, g.count("buy_row"))
        assertEquals(m, 2, g.count("refresh"))
        assertEquals(1, bot.stats.bought[COVENANT]); assertEquals(1, bot.stats.bought[MYSTIC])
        assertEquals(0, bot.stats.bought[FRIENDSHIP])
        assertEquals(2, bot.stats.refreshes); assertEquals(6, bot.stats.skystoneSpent)
        assertEquals(464_000L, bot.stats.goldSpent)
        assertEquals(10_000_000L - 464_000, bot.stats.gold); assertEquals(994L, bot.stats.skystone)
        assertEquals(0, bot.stats.unverified)
        assertFalse(bot.failed)
        assertEquals(listOf("2"), bot.stopArgs)
        assertTrue(m, "log_started" in g.logKeys() && "stop_max_refreshes" in g.logKeys())
        assertEquals(2, g.logs.count { it.key == "log_bought" })
        assertSaneTaps(g)
        val names = g.taps.map { it.name }
        for (i in 1 until names.size) assertFalse(m, names[i] in confirmNames && names[i] == names[i - 1])
    }

    @Test fun happyPathUserDefaults() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC), gold = 10_000_000, stone = 1_000)
        var randomSleeps = 0
        g.onSleep = { ms -> if (ms in TapPlan.TAP_DELAY_MS && ms != ShopBot.STABLE_POLL_MS) randomSleeps++ }
        val bot = g.defaultBot(Limits(maxRefreshes = 2), listOf(COVENANT, MYSTIC))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 2, g.count("buy_confirm")); assertEquals(m, 2, g.count("refresh_confirm"))
        assertEquals(1, bot.stats.bought[COVENANT]); assertEquals(1, bot.stats.bought[MYSTIC])
        assertEquals(0, bot.stats.unverified)
        assertSaneTaps(g, randomDelay = false)
        val plan = TapPlan(ShopLayout.PC, kotlin.random.Random(0))
        for ((name, b) in listOf("buy_confirm" to Button.BUY_CONFIRM, "refresh_confirm" to Button.REFRESH_CONFIRM,
                "refresh" to Button.REFRESH_BTN)) {
            val (x, y) = plan.tapPoint(b)
            for (t in g.taps.filter { it.name == name }) {
                assertEquals("$name x", x, t.x.toDouble(), 1e-3); assertEquals("$name y", y, t.y.toDouble(), 1e-3)
            }
        }
        for (t in g.taps.filter { it.name.startsWith("swipe") }) {
            assertEquals(plan.listPoint.first.toDouble(), t.x.toDouble(), 1e-3)
        }
        assertEquals(m, 0, randomSleeps)
    }

    @Test fun firstSwipeMissesEndpointThenRetriesSlowly() {
        val g = FakeGame(listOf(null, null, null, null, null, MYSTIC))
        var downSwipes = 0
        g.onDrag = { toTop ->
            if (!toTop && ++downSwipes == 1) g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        assertEquals(StopReason.MAX_REFRESHES, reason)
        assertEquals(listOf(TapPlan.SWIPE_MS, TapPlan.SWIPE_RETRY_MS),
            g.taps.filter { it.name == "swipe_bottom" }.take(2).map { it.ms })
        assertEquals(1, bot.stats.bought[MYSTIC])
        assertEquals(1, g.count("refresh_confirm"))
    }

    @Test fun buyWithAnotherNumberGoesOnWithTheWorkedOutOne() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { gg, p -> gg.popup = null; gg.gold -= p.item.price + 1_000; gg.rows[p.row].sold = true }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 9_816_000L, bot.stats.gold)
        assertEquals(m, 1, bot.stats.bought[COVENANT])
        assertEquals(m, 0, bot.stats.unverified)
        assertEquals(m, 1, bot.stats.numberErrors)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertFalse(m, bot.failed)
        assertEquals(m, listOf("gold", "9,815,000", "9,816,000"), g.logs.single { it.key == "log_number_differs" }.args)
    }

    @Test fun goldUnreadableAfterConfirmGoesOn() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.goldUnreadable = true
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 9_816_000L, bot.stats.gold)
        assertEquals(m, 0, bot.stats.unverified)
        assertEquals(m, 1, bot.stats.bought[COVENANT])
        assertEquals(m, 1, bot.stats.numberErrors)
        assertEquals(m, 2, bot.stats.refreshes)
    }

    @Test fun refreshTakingSixSkystoneGoesOn() {
        val g = FakeGame(stone = 500)
        g.refreshConfirmEffect = { gg -> gg.popup = null; gg.stone -= 6; gg.newList() }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 2, g.count("refresh_confirm"))
        assertEquals(m, 2, bot.stats.refreshes)
        assertEquals(m, 0, bot.stats.unverified)
        assertEquals(m, 494L, bot.stats.skystone)
        assertEquals(m, 4, bot.stats.numberErrors)
        assertEquals(m, listOf("skystone", "494", "497"), g.logs.single { it.key == "log_number_differs" }.args)
    }

    @Test fun iconsOfEachViewAreReadWhenItsScanEnds() {
        val g = FakeGame()
        val reads = mutableListOf<Triple<ListPos, Int, Int>>()
        g.onRowIcons = { im -> reads.add(Triple(g.snap(im).pos, g.count("swipe_bottom"), g.count("refresh"))) }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        assertEquals(msg(g, bot), StopReason.MAX_REFRESHES, r)
        assertEquals(listOf(Triple(ListPos.TOP, 0, 0), Triple(ListPos.BOTTOM, 1, 0)), reads.filter { it.third == 0 })
    }

    @Test fun refreshWaitsForNewIconsInTheViewItShows() {
        for (end in listOf(ListPos.TOP, ListPos.BOTTOM)) {
            val g = FakeGame()
            var changeAt = Long.MAX_VALUE
            var changedAt = 0L
            g.refreshConfirmEffect = { gg ->
                gg.popup = null
                gg.stone -= REFRESH_COST
                gg.pos = end
                changeAt = gg.clock.t + 1_500
            }
            g.onGrab = {
                if (g.clock.t >= changeAt) {
                    changeAt = Long.MAX_VALUE
                    changedAt = g.clock.t
                    g.newList()
                    g.pos = end
                }
            }
            val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
            val m = "$end " + msg(g, bot)
            assertEquals(m, StopReason.MAX_REFRESHES, r)
            assertEquals(m, 0, bot.stats.unverified)
            val next = g.taps[g.taps.indexOfFirst { it.name == "refresh_confirm" } + 1]
            assertTrue(m, changedAt > 0 && next.at >= changedAt)
        }
    }

    @Test fun skystoneCountsDownThenOk() {
        val g = FakeGame(stone = 24_447)
        g.refreshConfirmEffect = { gg ->
            gg.popup = null; gg.stone -= 3; gg.newList()
            repeat(12) { gg.stoneShow.addLast(24_445) }
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(1, bot.stats.refreshes)
        assertEquals(24_444L, bot.stats.skystone)
        assertEquals(0, bot.stats.unverified)
    }

    @Test fun notShopAtStartMakesNoTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.notShop = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        assertEquals(msg(g, bot), StopReason.NOT_SHOP, r)
        assertEquals(0, g.tapperCalls)
        assertEquals(0, bot.gestures)
        assertTrue("not_shop" in g.diagTags)
        assertEquals(listOf("diag/not_shop.jpg"), bot.stopArgs)
    }

    @Test fun unknownPopupBeforeBuyTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms -> if (ms in TapPlan.TAP_DELAY_MS && g.popup == null && g.taps.isNotEmpty()) g.popup = FakeGame.Popup.Unknown }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.SCREEN_CHANGED, r)
        assertEquals(m, 0, g.count("buy_row"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertTrue("screen_changed" in g.diagTags)
        assertTrue(m, g.clock.t - g.taps.last().at >= RunWaits.UNKNOWN_WAIT)
    }

    @Test fun refreshPopupStaysAfterConfirm() {
        val g = FakeGame()
        g.refreshConfirmEffect = { }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.REFRESH_POPUP_STUCK, r)
        assertEquals(m, RunWaits.TAPS, g.count("refresh_confirm"))
        assertEquals(0, bot.stats.refreshes)
        assertEquals(1, bot.stats.unverified)
        assertEquals("3", bot.stopArgs[0])
    }

    @Test fun buyPopupStaysAfterConfirm() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { _, _ -> }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.BUY_POPUP_STUCK, r)
        assertEquals(m, RunWaits.TAPS, g.count("buy_confirm"))
        assertEquals(0, bot.stats.bought[COVENANT])
        assertEquals(1, bot.stats.unverified)
        assertEquals("3", bot.stopArgs[0])
    }

    @Test fun fadingBuyPopupIsRechecked() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onTap = { t -> if (t.name == "buy_row") repeat(3) { g.popupScores.addLast(0.76) } }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(0, g.count("buy_cancel"))
    }

    @Test fun wrongItemInBuyPopupIsCancelled() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.popupItemOverride = MYSTIC
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.WRONG_ITEM, r)
        assertEquals(m, 1, g.count("buy_cancel"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertEquals("Covenant Bookmarks", bot.stopArgs[0])
        assertEquals("0.30", bot.stopArgs[1])
    }

    private fun confirmOf(opens: String) = if (opens == "buy_row") "buy_confirm" else "refresh_confirm"

    private fun coveredPopup(opens: String, coverAt: Long, coverMs: Long?, ignored: Int = 0, limits: Limits = Limits(maxRefreshes = 1),
                             onCover: (FakeGame) -> Unit = {}): Pair<FakeGame, ShopBot> {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.ignores = { name, n -> name in confirmNames && n <= ignored }
        g.onTap = { t ->
            if (t.name == opens && g.count(opens) == 1) {
                g.after(coverAt) { g.covered = true; onCover(g) }
                if (coverMs != null) g.after(coverAt + coverMs) { g.covered = false }
            }
            if (t.name in confirmNames) assertFalse("${t.name} on a dimmed popup, cover at $coverAt for $coverMs: ${g.taps.map { it.name }}", g.covered)
        }
        return g to g.bot(limits, listOf(COVENANT), randomDelay = false)
    }

    @Test fun dimmedPopupIsConfirmedOnlyOnceClear() {
        for (opens in listOf("buy_row", "refresh")) for (coverAt in 0L..500L step 50L) for (coverMs in listOf(200L, 1_000L, 5_000L)) {
            val (g, bot) = coveredPopup(opens, coverAt, coverMs)
            val r = bot.run()
            val m = "$opens cover at $coverAt for $coverMs: ${msg(g, bot)}"
            assertEquals(m, StopReason.MAX_REFRESHES, r)
            assertEquals(m, 1, g.count("buy_confirm")); assertEquals(m, 1, g.count("refresh_confirm"))
            assertEquals(m, 0, g.count("buy_cancel") + g.count("refresh_cancel"))
            assertEquals(m, 0, bot.stats.unverified)
        }
    }

    @Test fun dimmedPopupGetsNoRepeatedConfirm() {
        for (opens in listOf("buy_row", "refresh")) for (coverAt in 0L..3_500L step 100L) {
            val (g, bot) = coveredPopup(opens, coverAt, 3_000L, ignored = 1)
            val r = bot.run()
            val m = "$opens cover at $coverAt: ${msg(g, bot)}"
            assertEquals(m, StopReason.MAX_REFRESHES, r)
            assertEquals(m, 2, g.count("buy_confirm")); assertEquals(m, 2, g.count("refresh_confirm"))
            assertEquals(m, 0, bot.stats.unverified)
        }
    }

    @Test fun buttonSettledUnderTheCoverIsComparedWithTheClearPicture() {
        for (opens in listOf("buy_row", "refresh")) {
            val (g, bot) = coveredPopup(opens, 0L, 1_000L, ignored = 1)
            val tapped = g.onTap
            g.onTap = { t -> tapped(t); if (t.name == confirmOf(opens)) g.after(500) { g.covered = true } }
            val r = bot.run()
            val m = "$opens: ${msg(g, bot)}"
            assertEquals(m, if (opens == "buy_row") StopReason.BUY_POPUP_STUCK else StopReason.REFRESH_POPUP_STUCK, r)
            assertEquals(m, 1, g.count(confirmOf(opens)))
            assertFalse(m, g.snap(g.saved.getValue("confirm_reference")).covered)
        }
    }

    @Test fun stopDuringTheCheckBeforeARepeatSendsNoConfirm() {
        for (opens in listOf("buy_row", "refresh")) for (sent in 1 until RunWaits.TAPS) for (stop in listOf(ShopBot::stop, ShopBot::stopNow)) {
            val confirm = confirmOf(opens)
            val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
            g.ignores = { name, _ -> name == confirm }
            val bot = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT), randomDelay = false)
            var pressed = false
            g.onClearCheck = {
                val last = g.taps.last()
                if (last.name == confirm && g.count(confirm) == sent && g.clock.t - last.at >= RunWaits.ANSWER_WAIT) {
                    pressed = true
                    stop(bot)
                }
            }
            bot.run()
            val m = "$confirm, ${stop.name} before try ${sent + 1}: ${msg(g, bot)}"
            assertTrue(m, pressed)
            assertEquals(m, sent, g.count(confirm))
        }
    }

    @Test fun popupThatStaysDimmedStopsWithoutATap() {
        for (opens in listOf("buy_row", "refresh")) {
            val (g, bot) = coveredPopup(opens, 0L, null)
            val r = bot.run()
            val m = "$opens: ${msg(g, bot)}"
            assertEquals(m, StopReason.SCREEN_CHANGED, r)
            assertEquals(m, opens, g.taps.last().name)
            assertTrue(m, g.clock.t - g.taps.last().at in RunWaits.UNKNOWN_WAIT..RunWaits.UNKNOWN_WAIT + 3_000L)
            assertEquals(m, 0, bot.stats.unverified)
        }
    }

    @Test fun stopOrTimeUpOverADimmedPopupSpendsNothing() {
        for (opens in listOf("buy_row", "refresh")) for (coverAt in 0L..250L step 50L) {
            for (end in listOf<Pair<StopReason, (FakeGame, ShopBot) -> Unit>>(
                StopReason.USER to { _, bot -> bot.stop() },
                StopReason.USER to { _, bot -> bot.stopNow() },
                StopReason.SHOP_TIME_UP to { g, _ -> g.clock.t += 60_000; g.after(2_000) { g.covered = false } },
            )) {
                lateinit var bot: ShopBot
                val (g, made) = coveredPopup(opens, coverAt, null, limits = Limits(maxRefreshes = 1, maxMinutes = 1)) { end.second(it, bot) }
                bot = made
                val r = bot.run()
                val m = "$opens cover at $coverAt: ${msg(g, bot)}"
                assertEquals(m, end.first, r)
                assertEquals(m, 0, g.count("refresh_confirm")); assertEquals(m, 1_000L, g.stone)
                assertEquals(m, if (opens == "refresh") 1 else 0, g.count("buy_confirm"))
                if (r == StopReason.SHOP_TIME_UP) assertEquals(m, 1, g.count("buy_cancel") + g.count("refresh_cancel"))
            }
        }
    }

    @Test fun timeUpInsideTheDimmedWaitCancelsOnlyOnceClear() {
        for (opens in listOf("buy_row", "refresh")) for (coverAt in 0L..250L step 50L) for (coverMs in listOf(3_000L, 5_000L, null)) {
            val (g, bot) = coveredPopup(opens, coverAt, coverMs, limits = Limits(maxRefreshes = 1, maxMinutes = 1))
            val tapped = g.onTap
            g.onTap = { t ->
                if (t.name == opens) g.clock.t = bot.stats.startMs + 58_000
                tapped(t)
                if (t.name.endsWith("_cancel")) assertFalse("$opens: Cancel under the cover", g.covered)
            }
            val r = bot.run()
            val m = "$opens cover at $coverAt for $coverMs: ${msg(g, bot)}"
            assertEquals(m, if (coverMs == null) StopReason.SCREEN_CHANGED else StopReason.SHOP_TIME_UP, r)
            assertEquals(m, 0, g.count(confirmOf(opens))); assertEquals(m, 1_000L, g.stone)
            assertEquals(m, if (coverMs == null) 0 else 1, g.count("buy_cancel") + g.count("refresh_cancel"))
            assertTrue(m, coverMs == null || g.taps.last().at >= bot.stats.startMs + 58_000 + coverAt + coverMs)
        }
    }

    @Test fun itemHiddenUnderTheLoadingOverlayIsNotAWrongItem() {
        val (g, bot) = coveredPopup("buy_row", 0L, 3_000L) { it.popupItemOverride = MYSTIC }
        g.onGrab = { if (!g.covered) g.popupItemOverride = null }
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 0, g.count("buy_cancel"))
        assertEquals(m, 1, bot.stats.bought[COVENANT])
    }

    private fun assertWrongItem(m: String, g: FakeGame, bot: ShopBot, r: StopReason, closes: Boolean = true) {
        assertEquals(m, if (closes) StopReason.WRONG_ITEM else StopReason.WRONG_ITEM_OPEN, r)
        assertEquals(m, if (closes) 1 else RunWaits.TAPS, g.count("buy_cancel"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertEquals(m, 0, bot.stats.bought[COVENANT]); assertEquals(m, 0, bot.stats.unverified)
        assertEquals(m, listOf("Covenant Bookmarks", "0.30"), bot.stopArgs.take(2))
    }

    @Test fun wrongItemFirstSeenDimmedIsCancelledOnceClear() {
        for (coverMs in listOf(300L, 900L, 1_100L, 3_000L)) for (closes in listOf(true, false)) {
            val (g, bot) = coveredPopup("buy_row", 0L, coverMs) { it.popupItemOverride = MYSTIC }
            if (!closes) g.ignores = { name, _ -> name == "buy_cancel" }
            val r = bot.run()
            val m = "cover for $coverMs, Cancel closes=$closes: ${msg(g, bot)}"
            assertWrongItem(m, g, bot, r, closes)
            val waited = g.taps.first { it.name == "buy_cancel" }.at - g.taps.first { it.name == "buy_row" }.at
            assertTrue("$waited ms, $m", waited >= ShopBot.POPUP_RECHECK + if (coverMs > ShopBot.POPUP_RECHECK) coverMs else 0L)
        }
    }

    @Test fun wrongItemDimmedAgainIsCancelledOnlyOnceClear() {
        for (again in 2_800L..3_400L step 20L) {
            val (g, bot) = coveredPopup("buy_row", 0L, 2_000L) {
                it.popupItemOverride = MYSTIC
                it.after(again) { it.covered = true }
                it.after(again + 1_500) { it.covered = false }
            }
            val tapped = g.onTap
            g.onTap = { t -> tapped(t); if (t.name == "buy_cancel") assertFalse("dimmed again at $again: Cancel under the cover", g.covered) }
            val r = bot.run()
            assertWrongItem("dimmed again at $again: ${msg(g, bot)}", g, bot, r)
        }
    }

    @Test fun wrongItemUnderACoverThatStaysIsLeftAlone() {
        val (g, bot) = coveredPopup("buy_row", 0L, null) { it.popupItemOverride = MYSTIC }
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.SCREEN_CHANGED, r)
        assertEquals(m, "buy_row", g.taps.last().name)
        assertEquals(m, 0, bot.stats.bought[COVENANT]); assertEquals(m, 0, bot.stats.unverified)
    }

    @Test fun anotherItemForLessThanTheRecheckIsNotCancelled() {
        val (g, bot) = coveredPopup("buy_row", 0L, 1_500L) {
            it.popupItemOverride = MYSTIC
            it.after(2_200) { it.covered = true }
            it.after(2_900) { it.covered = false }
            it.after(3_600) { it.popupItemOverride = null }
        }
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 0, g.count("buy_cancel"))
        assertEquals(m, 1, bot.stats.bought[COVENANT])
    }

    @Test fun connectionErrorClearsAfterTwoTaps() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.connErr = true
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        val conn = g.taps.filter { it.name == "connection" }
        assertEquals(m, 2, conn.size)
        assertTrue(m, conn[1].at - conn[0].at >= RunWaits.CONNECTION_TAP_EVERY)
        assertEquals(1, g.count("buy_confirm"))
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(0, bot.stats.unverified)
        assertTrue(m, "log_connection_lost" in g.logKeys() && "log_reconnected" in g.logKeys())
        for (t in conn) assertTrue(t.x in 159f..239f && t.y in 259f..279f)
    }

    @Test fun connectionErrorNeverClears() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.connTapsToClear = Int.MAX_VALUE
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.connErr = true
        }
        val start = g.clock.t
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.CONNECTION, r)
        assertEquals(1, g.count("buy_confirm"))
        assertEquals("err_buy_unverified", bot.stopArgs[0])
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(1, bot.stats.unverified)
        val conn = g.taps.filter { it.name == "connection" }
        for (i in 1 until conn.size) assertTrue(conn[i].at - conn[i - 1].at >= RunWaits.CONNECTION_TAP_EVERY)
        assertTrue(g.clock.t - start >= RunWaits.CONNECTION_WAIT)
    }

    @Test fun gateClosesBeforeTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms -> if (ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty()) g.onTop = false }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GAME_NOT_ON_TOP, r)
        assertEquals(m, 0, g.count("buy_row"))
        assertEquals(m, 1, g.tapperCalls)
        assertFalse("no frame dump of another app", "dump_error" in g.diagTags)
    }

    @Test fun gateLateEvent_shopSeen_reopened_runGoesOn() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        var shut = false
        g.onSleep = { ms ->
            if (!shut && ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty()) { shut = true; g.onTop = false; g.staleAway = true }
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertTrue(m, shut)
        assertEquals(m, 1, g.confirmCalls)
        assertTrue(m, g.count("buy_confirm") >= 1)
        assertFalse(m, g.logs.any { it.key == "log_gate_blocked" })
    }

    @Test fun gateLateEvent_notShop_stops() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms ->
            if (ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty() && g.onTop) { g.onTop = false; g.staleAway = true; g.notShop = true }
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GAME_NOT_ON_TOP, r)
        assertEquals(m, 0, g.confirmCalls)
        assertEquals(m, 0, g.count("buy_row"))
        assertEquals(m, 1, g.tapperCalls)
    }

    @Test fun gateLateEvent_newerEvent_stops() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms ->
            if (ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty() && g.onTop) { g.onTop = false; g.staleAway = true }
            else if (ms == RunWaits.GAME_SEEN_EVERY && g.staleAway) g.staleSeq++
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GAME_NOT_ON_TOP, r)
        assertEquals(m, 0, g.confirmCalls)
        assertEquals(m, 1, g.tapperCalls)
    }

    @Test fun missingServiceBeforeFirstSwipeBlocksEvenStaleWindowRecovery() {
        val g = FakeGame()
        g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.BOTTOM
        g.onTop = false
        g.staleAway = true
        g.topPkg = ForegroundGate.NO_SERVICE
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 2))
        assertEquals(StopReason.A11Y_DISCONNECTED, reason)
        assertEquals(g.gold, bot.stats.gold)
        assertEquals(g.stone, bot.stats.skystone)
        assertEquals(0, g.tapperCalls)
        assertEquals(0, bot.stats.refreshes)
        assertEquals(0L, bot.stats.goldSpent)
        assertEquals(0, bot.stats.skystoneSpent)
        assertFalse("dump_error" in g.diagTags)
        assertEquals(1, g.logKeys().count { it == reason.key })
    }

    @Test fun lostServiceAtConfirmDoesNotRetryOrDoubleCount() {
        for (name in confirmNames) for (result in TapResult.entries) {
            val g = if (name == "buy_confirm") FakeGame(listOf(COVENANT, null, null, null, null, null)) else FakeGame()
            g.tapResult = {
                if (it != name) TapResult.COMPLETED else {
                    g.onTop = false
                    g.topPkg = ForegroundGate.NO_SERVICE
                    g.onGrab = { throw BotError(StopReason.A11Y_DISCONNECTED) }
                    result
                }
            }
            val (bot, reason) = runBot(g, Limits(maxRefreshes = 2))
            val expected = when {
                result != TapResult.CANCELLED -> StopReason.A11Y_DISCONNECTED
                name == "buy_confirm" -> StopReason.UNCERTAIN_BUY
                else -> StopReason.UNCERTAIN_REFRESH
            }
            assertEquals(expected, reason)
            assertEquals(1, g.count(name))
            assertEquals(if (result == TapResult.NOT_SENT) 0 else 1, bot.stats.unverified)
            assertEquals(bot.stats.unverified, if (name == "buy_confirm") bot.stats.bought[COVENANT] else bot.stats.refreshes)
            assertEquals(result == TapResult.CANCELLED, "dump_error" in g.diagTags)
        }
    }

    @Test fun gateNoSignalFromGame() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onTop = false
        g.topPkg = ForegroundGate.NO_SIGNAL
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GAME_NO_SIGNAL, r)
        assertEquals(m, 0, g.tapperCalls)
        assertTrue(m, g.logs.any { it.key == "log_gate_blocked" && it.args == listOf(ForegroundGate.NO_SIGNAL) })
        assertFalse("no frame dump of another app", "dump_error" in g.diagTags)
    }

    @Test fun refreshConfirmNotSent() {
        val g = FakeGame()
        g.tapResult = { n -> if (n == "refresh_confirm") TapResult.NOT_SENT else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.TAP_FAILED, r)
        assertEquals(m, 1, g.count("refresh_confirm"))
        assertEquals(0, bot.stats.refreshes); assertEquals(0, bot.stats.skystoneSpent)
        assertEquals(0, bot.stats.unverified)
    }

    @Test fun buyConfirmCancelled() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.tapResult = { n -> if (n == "buy_confirm") TapResult.CANCELLED else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.UNCERTAIN_BUY, r)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(1, bot.stats.unverified)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(COVENANT.price.toLong(), bot.stats.goldSpent)
        assertEquals(1, g.logs.count { it.key == "log_bought" })
    }

    @Test fun refreshConfirmCancelled() {
        val g = FakeGame()
        g.tapResult = { n -> if (n == "refresh_confirm") TapResult.CANCELLED else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.UNCERTAIN_REFRESH, r)
        assertEquals(m, 1, g.count("refresh_confirm"))
        assertEquals(1, bot.stats.unverified)
        assertEquals(1, bot.stats.refreshes); assertEquals(REFRESH_COST, bot.stats.skystoneSpent)
        assertEquals(listOf("diag/refresh_unverified.jpg"), bot.stopArgs)
    }

    @Test fun retryableTapNotSentOnceIsRetried() {
        val g = FakeGame()
        var first = true
        g.tapResult = { n -> if (n == "refresh" && first) { first = false; TapResult.NOT_SENT } else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        assertEquals(msg(g, bot), StopReason.MAX_REFRESHES, r)
        assertEquals(2, g.count("refresh"))
        assertEquals(1, bot.stats.refreshes)
    }

    @Test fun stopWhileRefreshPopupOpen() {
        val g = FakeGame()
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "refresh") bot.stop() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, g.count("refresh_cancel"))
        assertEquals(m, 0, g.count("refresh_confirm"))
        assertEquals(0, bot.stats.refreshes); assertEquals(0, bot.stats.skystoneSpent)
        assertTrue("log_refresh_cancelled" in g.logKeys())
        assertEquals(m, 1, g.logs.count { it.key == "log_stop_after_round" })
        assertEquals(1_000L, g.stone)
        assertFalse(bot.failed)
    }

    @Test fun gracefulStopWhileWaitingForServerFinishesTheNewRound() {
        val g = FakeGame()
        g.nextLists.addLast(listOf(null, null, null, null, null, MYSTIC))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "refresh_confirm") bot.stop() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT, MYSTIC))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, g.count("refresh_confirm")); assertEquals(m, 1, g.count("refresh"))
        assertEquals(1, bot.stats.refreshes); assertEquals(3, bot.stats.skystoneSpent)
        assertEquals(m, 1, bot.stats.bought[MYSTIC])
        assertEquals(0, bot.stats.unverified)
        assertFalse("log_stop_unconfirmed" in g.logKeys())
        assertEquals(m, 1, g.logs.count { it.key == "log_stop_after_round" })
        assertFalse(bot.failed)
    }

    @Test fun stopNowWhileWaitingForServer() {
        val g = FakeGame()
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "refresh_confirm") bot.stopNow() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(1, bot.stats.refreshes); assertEquals(3, bot.stats.skystoneSpent)
        assertEquals(1, bot.stats.unverified)
        assertTrue("log_stop_unconfirmed" in g.logKeys())
        assertFalse("log_stop_after_round" in g.logKeys())
    }

    @Test fun stopNowWhileBuyPopupOpen() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "buy_row") bot.stopNow() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, g.count("buy_cancel"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertEquals(0, bot.stats.bought[COVENANT])
        assertEquals(1_000L, g.stone); assertEquals(m, 0, g.count("refresh"))
    }

    @Test fun gracefulStopWhileBuyPopupOpenStillBuys() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "buy_row") bot.stop() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 0, g.count("buy_cancel"))
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(1, bot.stats.bought[COVENANT]); assertEquals(0, bot.stats.unverified)
        assertEquals(m, 0, g.count("refresh"))
    }

    @Test fun gracefulStopMidScanFinishesTheRound() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "buy_confirm") bot.stop() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT, MYSTIC))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, bot.stats.bought[COVENANT]); assertEquals(m, 1, bot.stats.bought[MYSTIC])
        assertEquals(m, 0, g.count("refresh")); assertEquals(0, bot.stats.refreshes)
        assertEquals(1_000L, g.stone)
        assertTrue(m, g.count("swipe_bottom") >= 1)
        assertEquals(m, 1, g.logs.count { it.key == "log_stop_after_round" })
        assertEquals(StopReason.USER.key, g.logs.last().key)
        assertTrue(bot.stopRequested); assertFalse(bot.stoppingNow)
        assertFalse(bot.failed)
    }

    @Test fun stopNowWithNoFrameAfterBuyConfirmCounts() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "buy_confirm") { g.frameNull = true; bot.stopNow() } }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(m, 1, bot.stats.bought[COVENANT]); assertEquals(COVENANT.price.toLong(), bot.stats.goldSpent)
        assertEquals(1, bot.stats.unverified)
        assertTrue("log_stop_unconfirmed" in g.logKeys())
    }

    @Test fun captureLostAfterRefreshConfirmCounts() {
        val g = FakeGame()
        g.onTap = { t -> if (t.name == "refresh_confirm") g.frameNull = true }
        val bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.NO_CAPTURE, r)
        assertEquals(m, 1, g.count("refresh_confirm"))
        assertEquals(1, bot.stats.refreshes); assertEquals(3, bot.stats.skystoneSpent)
        assertEquals(1, bot.stats.unverified)
    }

    @Test fun secondStopIsImmediate() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        lateinit var bot: ShopBot
        g.onTap = { t -> if (t.name == "buy_confirm") bot.stop() }
        g.onDrag = { toTop -> if (!toTop) bot.stopNow() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT, MYSTIC))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, bot.stats.bought[COVENANT]); assertEquals(m, 0, bot.stats.bought[MYSTIC])
        assertEquals(m, 1, g.count("swipe_bottom"))
        assertEquals(m, 0, g.count("buy_row") - 1)
        assertEquals(m, 0, g.count("refresh"))
        assertTrue(bot.stopRequested); assertTrue(bot.stoppingNow)
        assertFalse(bot.failed)
    }

    @Test fun gracefulStopDuringStartup() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        lateinit var bot: ShopBot
        g.onGrab = { n -> if (n == 2) bot.stop() }
        bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT, MYSTIC))
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 0, g.tapperCalls); assertEquals(0, bot.gestures)
        assertEquals(0, bot.stats.bought[COVENANT]); assertEquals(0, bot.stats.bought[MYSTIC])
        assertFalse(m, "log_started" in g.logKeys())
        assertFalse(m, "log_stop_after_round" in g.logKeys())
        assertFalse("dump_error" in g.diagTags)
        assertFalse(bot.failed)
    }

    @Test fun stopBeforeRun() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        val bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        bot.stop()
        assertEquals(StopReason.USER, bot.run())
        assertEquals(0, g.tapperCalls)
    }

    @Test fun unreadableAtStartGoesOnWithoutTheNumber() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.goldUnreadable = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 1, bot.stats.bought[COVENANT])
        assertEquals(m, 2, bot.stats.refreshes)
        assertEquals(m, null, bot.stats.gold)
        assertEquals(m, 994L, bot.stats.skystone)
        assertEquals(m, 0, bot.stats.unverified)
    }

    @Test fun goldBelowExpectedLaterKeepsTheWorkedOutNumber() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        g.onDrag = { toTop -> if (!toTop && g.rows[0].sold) g.gold -= 5_000 }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, listOf("gold", "9,811,000", "9,816,000"), g.logs.single { it.key == "log_number_differs" }.args)
        assertEquals(m, 9_536_000L, bot.stats.gold)
        assertEquals(m, 2, bot.stats.numberErrors)
        assertEquals(m, 2, g.count("buy_confirm"))
    }

    @Test fun twoTargetsSecondLooksSoldForAMoment() {
        val g = FakeGame(listOf(COVENANT, MYSTIC, null, null, null, null))
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.version++
            if (p.item == COVENANT) {
                gg.flashRows = setOf(1); gg.flashUntil = gg.clock.t + 2_600
            }
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 1, bot.stats.bought[COVENANT]); assertEquals(m, 1, bot.stats.bought[MYSTIC])
        assertTrue(m, "mystic_available_again" in g.diagTags)
    }

    @Test fun shortUserTouchWaitsThenContinues() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.touchFrom = g.clock.t + 1_000; g.touchUntil = g.clock.t + 1_500
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertTrue(m, "wait_touch" in g.logKeys() && "log_touch_back" in g.logKeys())
        assertEquals(1, bot.stats.bought[COVENANT])
    }

    @Test fun longUserTouchStops() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.touchFrom = g.clock.t + 1_000; g.touchUntil = g.clock.t + 13_000
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.TOUCH_BUSY, r)
        assertEquals(listOf("10"), bot.stopArgs)
    }

    @Test fun perItemCapsReached() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        g.nextLists.addLast(listOf(COVENANT, null, null, null, null, MYSTIC))
        val (bot, r) = runBot(g, Limits(maxCovenant = 1, maxMystic = 1, maxRefreshes = 5))
        val m = msg(g, bot)
        assertEquals(m, StopReason.ALL_BOUGHT, r)
        assertEquals(1, bot.stats.bought[COVENANT]); assertEquals(1, bot.stats.bought[MYSTIC])
        assertEquals(0, bot.stats.refreshes)
    }

    @Test fun skystoneShort() {
        val g = FakeGame(stone = 2)
        val (bot, r) = runBot(g, Limits(maxRefreshes = 5))
        assertEquals(msg(g, bot), StopReason.SKYSTONE_SHORT, r)
        assertEquals(0, g.count("refresh"))
    }

    @Test fun skystoneBudgetNineIsThreeRefreshes() {
        val g = FakeGame(stone = 1_000)
        val (bot, r) = runBot(g, Limits(skystoneBudget = 9))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(3, bot.stats.refreshes)
        assertEquals(3, g.count("refresh_confirm"))
        assertEquals(listOf("3"), bot.stopArgs)
    }

    @Test fun goldShort() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null), gold = 100_000)
        val (bot, r) = runBot(g, Limits(maxRefreshes = 5))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GOLD_SHORT, r)
        assertEquals(listOf("Covenant Bookmarks"), bot.stopArgs)
        assertEquals(0, g.count("buy_row"))
        assertFalse(bot.failed)
    }

    @Test fun noTargets() {
        val g = FakeGame()
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2), targets = emptyList())
        assertEquals(StopReason.NO_TARGETS, r)
        assertEquals(0, g.tapperCalls); assertTrue(bot.failed)
    }

    @Test fun noLimitNeedsConfirmation() {
        val g = FakeGame()
        val bot = g.bot(Limits(), listOf(COVENANT))
        assertEquals(StopReason.UNEXPECTED, bot.run())
        assertEquals(0, g.tapperCalls)
        val g2 = FakeGame(stone = 9)
        val bot2 = g2.bot(Limits(), listOf(COVENANT), noLimitConfirmed = true)
        assertEquals(StopReason.SKYSTONE_SHORT, bot2.run())
        assertEquals(3, bot2.stats.refreshes)
    }

    @Test fun noCaptureAfterFifteenSeconds() {
        val g = FakeGame()
        g.frameNull = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        assertEquals(StopReason.NO_CAPTURE, r)
        assertEquals(0, g.tapperCalls)
        assertTrue(bot.failed)
    }

    @Test fun tapInsidePanelIsRefused() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        val panelled = object : FrameSource by g.frames {
            override val panelRect = io.github.maiduchung2004.arkysuite.core.geometry.IntRect(790, 0, ShopLayout.PC_W - 790, ShopLayout.PC_H)
        }
        val io2 = BotIO(panelled, g.tapper, g.gate, g.touch, g.clock, g.sleeper, g.log, g.diag)
        val bot = ShopBot(io2, g.vision, Limits(maxRefreshes = 1), listOf(COVENANT), kotlin.random.Random(1))
        assertEquals(StopReason.TAP_FAILED, bot.run())
        assertEquals(1, g.tapperCalls)
    }

    private fun traces(g: FakeGame) = g.logs.filter { it.key == "trace" }.map { it.args.first() }

    @Test fun skystoneBeforeRefreshIsOneReadWhenItMatches() {
        val g = FakeGame()
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 2, bot.stats.refreshes)
        assertEquals(m, 2, traces(g).count { it.startsWith("read skystone=") })
        assertEquals(994L, bot.stats.skystone)
    }

    @Test fun skystoneBelowExpectedAfterShortcutGoesOn() {
        val g = FakeGame()
        g.onDrag = { toTop -> if (!toTop && g.count("refresh_confirm") == 1) g.stone -= 10 }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 3))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, listOf("skystone", "987", "997"), g.logs.single { it.key == "log_number_differs" }.args)
        assertEquals(m, 991L, bot.stats.skystone)
        assertEquals(m, 3, g.count("refresh_confirm"))
        assertTrue(m, traces(g).count { it.startsWith("read skystone=") } > 2)
    }

    @Test fun itemBoughtInRoundIsNotRecheckedAtTheOtherEnd() {
        val g = FakeGame(listOf(null, null, FRIENDSHIP, null, null, null))
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(FRIENDSHIP))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 1, bot.stats.bought[FRIENDSHIP])
        val bottom = g.logs.first { it.key == "trace" && it.args.first().startsWith("list at the bottom") }.wallMs
        val refresh = g.logs.first { it.key == "trace" && it.args.first().startsWith("tap REFRESH_BTN") }.wallMs
        assertTrue("$m ${refresh - bottom}", refresh - bottom < ShopBot.SOLD_RECHECK)
        assertFalse(m, "friendship_available_again" in g.diagTags)
    }

    @Test fun bannerAutoWaitRecoversAfter6s() {
        val g = FakeGame(gold = 10_000_000, stone = 1_000)
        g.topBarCovered = true
        val clearAt = g.clock.t + 6_000L
        g.onGrab = { if (g.clock.t >= clearAt) g.topBarCovered = false }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertTrue(m, "wait_banner" in g.logKeys())
        assertEquals(1, g.logs.count { it.key == "wait_banner" })
        assertEquals(null, bot.stats.status)
    }

    @Test fun aBannerThatIsGoneIsNotBlamedForAnUnreadNumber() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.topBarCovered = true
        g.goldUnreadable = true
        val clearAt = g.clock.t + 6_000
        g.onGrab = { if (g.clock.t >= clearAt) g.topBarCovered = false }
        runBot(g, Limits(maxRefreshes = 1))
        val failed = traces(g).first { it.startsWith("read gold failed") }
        assertTrue(failed, "looks, in (" in failed)
    }

    @Test fun unreadableDigitsWithIconsDoNotWaitForBanner() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.goldUnreadable = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertFalse(m, "wait_banner" in g.logKeys())
        val read = traces(g).first { it.startsWith("read gold failed after ") }
        val ms = read.removePrefix("read gold failed after ").substringBefore(" ms").toLong()
        assertTrue("$m $read", ms < 4_000 + ShopBot.BANNER_EXTEND_MS / 2)
    }

    @Test fun stopDuringBannerWaitStopsPromptly() {
        val g = FakeGame(gold = 10_000_000, stone = 1_000)
        g.topBarCovered = true
        val bot = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT, MYSTIC))
        val start = g.clock.t
        var stoppedAt = 0L
        g.onGrab = { if (stoppedAt == 0L && g.clock.t >= start + 6_000) { stoppedAt = g.clock.t; bot.stopNow() } }
        val r = bot.run()
        val m = msg(g, bot)
        assertEquals(m, StopReason.USER, r)
        assertEquals(m, 1, g.logs.count { it.key == "wait_banner" })
        assertTrue("$m stop at $stoppedAt end ${g.clock.t}", stoppedAt > 0 && g.clock.t - stoppedAt < 1_000)
        assertEquals(m, 0, g.tapperCalls)
        assertEquals(null, bot.stats.status)
    }

    @Test fun cachedDuplicateFramesDoNotSettleScrollEarly() {
        val g = FakeGame(listOf(null, null, null, null, null, MYSTIC))
        var downSwipes = 0
        g.onDrag = { toTop ->
            if (!toTop && ++downSwipes == 1) {
                g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
                g.reuseFrameUntil = g.clock.t + 150L
                g.after(250L) { g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.BOTTOM }
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertEquals(m, 1, g.taps.takeWhile { it.name != "refresh" }.count { it.name == "swipe_bottom" })
        assertEquals(m, 1, bot.stats.bought[MYSTIC])
    }

    @Test fun staticCachedFramesExitWaitStableAtStaticFrameLimit() {
        val g = FakeGame(listOf(null, null, null, null, null, null))
        var start = 0L
        g.onDrag = { toTop ->
            if (toTop) {
                start = g.clock.t
                g.reuseFrameUntil = Long.MAX_VALUE
            } else {
                g.reuseFrameUntil = 0L
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        val line = traces(g).first { it.startsWith("list at the top ") }
        val ms = line.removePrefix("list at the top ").substringBefore(" ms").toLong()
        assertTrue("$m $line start=$start", ms >= ShopBot.STATIC_FRAME_MS && ms < 1_000L)
    }

    @Test fun slowElasticBounceBackSucceedsWithoutRetrySwipe() {
        val g = FakeGame(listOf(null, null, null, null, null, MYSTIC))
        var downSwipes = 0
        g.onDrag = { toTop ->
            if (!toTop && ++downSwipes == 1) {
                g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
                g.after(850L) { g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.BOTTOM }
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertEquals(m, 1, g.taps.takeWhile { it.name != "refresh" }.count { it.name == "swipe_bottom" })
        assertEquals(m, 1, bot.stats.bought[MYSTIC])
    }

    @Test fun stuckMiddleScrollRetriesAndLogsDiagnostics() {
        val g = FakeGame(listOf(null, null, null, null, null, null))
        g.onDrag = { toTop ->
            if (!toTop) g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.SCROLL_BOTTOM, reason)
        assertEquals(m, ShopBot.SCROLL_TRIES, g.count("swipe_bottom"))
        val diagLine = traces(g).first { it.startsWith("list at the middle ") && it.contains("after the swipe to the bottom") }
        assertTrue(diagLine, diagLine.contains("fresh=") && diagLine.contains("cached=") && diagLine.contains("coins=["))
    }

    @Test fun coveredShopExitsBounceWaitEarly() {
        val g = FakeGame(listOf(null, null, null, null, null, null))
        var coverSetAt = 0L
        g.onDrag = { toTop ->
            if (!toTop) {
                g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
                g.after(150L) {
                    coverSetAt = g.clock.t
                    g.covered = true
                }
                g.after(400L) {
                    g.covered = false
                    g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.BOTTOM
                }
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertTrue("$m coverSetAt=$coverSetAt", coverSetAt > 0)
        val firstLine = traces(g).first { it.startsWith("list at the ") && it.contains("after the swipe to the bottom") }
        val ms = firstLine.substringAfter("list at the ").substringAfter(" ").substringBefore(" ms").toLong()
        assertTrue("$m $firstLine", ms < ShopBot.SCROLL_BOUNCE_WAIT)
    }

    @Test fun retryPreCheckSkipsSwipeWhenListAlreadyAtTarget() {
        val g = FakeGame(listOf(null, null, null, null, null, MYSTIC))
        var downSwipes = 0
        g.onDrag = { toTop ->
            if (!toTop && ++downSwipes == 1) {
                g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.MIDDLE
                g.after(ShopBot.SCROLL_BOUNCE_WAIT + 50L) {
                    g.pos = io.github.maiduchung2004.arkysuite.core.vision.ListPos.BOTTOM
                }
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertEquals(m, 1, g.taps.takeWhile { it.name != "refresh" }.count { it.name == "swipe_bottom" })
        assertEquals(m, 1, bot.stats.bought[MYSTIC])
    }

    @Test fun waitSettledDoesNotPassEarlyOnCachedDuplicateFrames() {
        val g = FakeGame(listOf(null, null, null, null, null, null))
        var popupAt = 0L
        var confirmAt = 0L
        g.onTap = { rec ->
            if (rec.name == "refresh") {
                popupAt = g.clock.t
                g.reuseFrameUntil = g.clock.t + 1_000L
            } else if (rec.name == "refresh_confirm") {
                confirmAt = g.clock.t
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertTrue("$m popupAt=$popupAt confirmAt=$confirmAt", confirmAt - popupAt >= ShopBot.STATIC_FRAME_MS)
    }

    @Test fun transientConnectionFlashDuringRefreshFadeInIsIgnored() {
        val g = FakeGame(listOf(null, null, null, null, null, null))
        g.onTap = { rec ->
            if (rec.name == "refresh") {
                g.connErr = true
                g.after(80L) {
                    g.connErr = false
                    g.popup = FakeGame.Popup.Refresh
                }
            }
        }
        val (bot, reason) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertEquals(m, 0, g.count("connection"))
        assertTrue(m, traces(g).none { it.startsWith("screen connection") })
        assertTrue(m, traces(g).none { it.contains("CONNECTION_TAP held back") })
    }
}
