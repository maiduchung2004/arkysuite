package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.Item.COVENANT
import io.github.maiduchung2004.arkysuite.core.bot.Item.FRIENDSHIP
import io.github.maiduchung2004.arkysuite.core.bot.Item.MYSTIC
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** SPEC 6.2: the ShopBot state machine on a scripted shop (no images, no device). */
class ShopBotTest {
    private val confirmNames = setOf("buy_confirm", "refresh_confirm")

    private fun msg(g: FakeGame, bot: ShopBot) =
        "taps=${g.taps.map { it.name }} stats=${bot.stats} args=${bot.stopArgs} logs=${g.logKeys()} diag=${g.diagTags}"

    private fun runBot(g: FakeGame, limits: Limits, targets: List<Item> = listOf(COVENANT, MYSTIC)): Pair<ShopBot, StopReason> {
        val bot = g.bot(limits, targets)
        return bot to bot.run()
    }

    /** Every tap the bot sent was dispatched with a hold inside TAP_HOLD_MS (random delay on) or of exactly
     *  FIXED_HOLD_MS (random delay off, the default); no tap hit nothing. */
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

    /** Stop after runs out just after the Buy Confirm tap and the popup closes 2 s later: the time is not checked
     *  again once Confirm was tapped, so the buy finishes and counts (no Cancel, no BUY_POPUP_STUCK), then the run
     *  stops with SHOP_TIME_UP (e7bot close_popup checks before_tap only before its first tap the same way). */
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

    // 1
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
        // each confirm tapped exactly once in a row (never repeated)
        val names = g.taps.map { it.name }
        for (i in 1 until names.size) assertFalse(m, names[i] in confirmNames && names[i] == names[i - 1])
    }

    /** The same run with the settings a new user gets: no random delay or offset, 45 ms holds, exact centres. */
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

    // 2
    @Test fun buyMismatchStopsUnverified() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { gg, p -> gg.popup = null; gg.gold -= p.item.price + 1_000; gg.rows[p.row].sold = true }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.BUY_UNVERIFIED, r)
        assertTrue(m, "buy_unverified" in g.diagTags)
        assertTrue(m, "dump_error" in g.diagTags)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(1, bot.stats.unverified)
        assertEquals(1, g.count("buy_confirm"))
        assertTrue(bot.failed)
        // args: name, before, after, expected, path
        assertEquals(listOf("Covenant Bookmarks", "10,000,000", "9,815,000", "9,816,000", "diag/buy_unverified.jpg"),
            bot.stopArgs)
    }

    // 3
    @Test fun goldUnreadableAfterConfirmIsUncertain() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.goldUnreadable = true
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.UNCERTAIN_BUY, r)
        assertEquals(1, bot.stats.unverified)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(m, "buy_confirm", g.taps.last().name)   // no further tap
        assertTrue(m, "buy_unverified" in g.diagTags)
    }

    // 4
    @Test fun refreshTakesSixSkystone() {
        val g = FakeGame(stone = 500)
        g.refreshConfirmEffect = { gg -> gg.popup = null; gg.stone -= 6; gg.newList() }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 5))
        val m = msg(g, bot)
        assertEquals(m, StopReason.REFRESH_UNVERIFIED, r)
        assertEquals(1, g.count("refresh_confirm"))
        assertEquals(1, bot.stats.refreshes)
        assertEquals(1, bot.stats.unverified)
        assertEquals(listOf("500", "494", "497", "diag/refresh_unverified.jpg"), bot.stopArgs)
    }

    // 5
    @Test fun skystoneCountsDownThenOk() {
        val g = FakeGame(stone = 24_447)
        g.refreshConfirmEffect = { gg ->
            gg.popup = null; gg.stone -= 3; gg.newList()
            repeat(12) { gg.stoneShow.addLast(24_445) }     // lingers about 0.5 s on an in-between number
        }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(1, bot.stats.refreshes)
        assertEquals(24_444L, bot.stats.skystone)
        assertEquals(0, bot.stats.unverified)
    }

    // 6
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

    // 7
    @Test fun unknownPopupBeforeBuyTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms -> if (ms in TapPlan.TAP_DELAY_MS && g.popup == null && g.taps.isNotEmpty()) g.popup = FakeGame.Popup.Unknown }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.SCREEN_CHANGED, r)
        assertEquals(m, 0, g.count("buy_row"))
        assertEquals(m, 0, g.count("buy_confirm"))
        assertTrue("screen_changed" in g.diagTags)
    }

    // 8
    @Test fun refreshPopupStaysAfterConfirm() {
        val g = FakeGame()
        g.refreshConfirmEffect = { }        // server never answers, popup stays
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.REFRESH_POPUP_STUCK, r)
        assertEquals(m, 1, g.count("refresh_confirm"))
        assertEquals(0, bot.stats.refreshes)
        assertEquals(1, bot.stats.unverified)
        assertEquals("12", bot.stopArgs[0])
    }

    // 9
    @Test fun buyPopupStaysAfterConfirm() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.buyConfirmEffect = { _, _ -> }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.BUY_POPUP_STUCK, r)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(0, bot.stats.bought[COVENANT])
        assertEquals(1, bot.stats.unverified)
    }

    // 10a
    @Test fun fadingBuyPopupIsRechecked() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onTap = { t -> if (t.name == "buy_row") repeat(3) { g.popupScores.addLast(0.76) } }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(0, g.count("buy_cancel"))
    }

    // 10b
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

    // 11a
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
        assertTrue(m, conn[1].at - conn[0].at >= 3_000)
        assertEquals(1, g.count("buy_confirm"))
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(0, bot.stats.unverified)
        assertTrue(m, "log_connection_lost" in g.logKeys() && "log_reconnected" in g.logKeys())
        // connection taps jitter +-40 x, +-10 y around (199, 269)
        for (t in conn) assertTrue(t.x in 159f..239f && t.y in 259f..279f)
    }

    // 11b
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
        for (i in 1 until conn.size) assertTrue(conn[i].at - conn[i - 1].at >= 3_000)
        assertTrue(g.clock.t - start >= 60_000)
    }

    // 12
    @Test fun gateClosesBeforeTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms -> if (ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty()) g.onTop = false }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.GAME_NOT_ON_TOP, r)
        assertEquals(m, 0, g.count("buy_row"))
        assertEquals(m, 1, g.tapperCalls)      // only the first swipe, before the gate closed
        assertFalse("no frame dump of another app", "dump_error" in g.diagTags)
    }

    // 12c: a late window event (MIUI's home screen as it stops behind the game) shuts the gate while the shop is in
    // front: three shop frames reopen it and the run goes on (SPEC 5.5)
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

    // 12d: the same late event, but the frames do not show the shop: no tap, GAME_NOT_ON_TOP as before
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

    // 12e: a newer window event during the looks (the user moves on): no reopening, GAME_NOT_ON_TOP
    @Test fun gateLateEvent_newerEvent_stops() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.onSleep = { ms ->
            if (ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty() && g.onTop) { g.onTop = false; g.staleAway = true }
            else if (ms == ShopBot.GAME_SEEN_EVERY && g.staleAway) g.staleSeq++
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

    // 12b: the accessibility service runs but has seen no window yet (after a reinstall)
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

    // 13a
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

    // 13b
    @Test fun buyConfirmCancelled() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.tapResult = { n -> if (n == "buy_confirm") TapResult.CANCELLED else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.UNCERTAIN_BUY, r)
        assertEquals(m, 1, g.count("buy_confirm"))
        assertEquals(1, bot.stats.unverified)
        // the tap may have reached the game: counted like any confirmed buy (SPEC 1.7.3)
        assertEquals(1, bot.stats.bought[COVENANT])
        assertEquals(COVENANT.price.toLong(), bot.stats.goldSpent)
        assertEquals(1, g.logs.count { it.key == "log_bought" })
    }

    // 13b': a cancelled refresh Confirm is counted too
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

    // 13c: a retryable tap that is not sent is retried once after a fresh screen check
    @Test fun retryableTapNotSentOnceIsRetried() {
        val g = FakeGame()
        var first = true
        g.tapResult = { n -> if (n == "refresh" && first) { first = false; TapResult.NOT_SENT } else TapResult.COMPLETED }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1))
        assertEquals(msg(g, bot), StopReason.MAX_REFRESHES, r)
        assertEquals(2, g.count("refresh"))
        assertEquals(1, bot.stats.refreshes)
    }

    // 14a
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

    // 14b: a graceful stop after the refresh Confirm: the new round is scanned and bought, then no refresh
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

    // 14b': an immediate stop while waiting for the server: the refresh is counted as done but unverified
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

    // 14c: an immediate stop while the buy popup is open -> Cancel, nothing bought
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

    // 14d: a graceful stop never cancels a buy: the open popup is confirmed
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

    // 14e: a graceful stop mid-scan: the rest of this round (the bottom of the list) is still bought, no refresh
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

    // 14g: stopNow with no frame right after a completed buy Confirm: the buy is still counted (unverified)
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

    // 14h: the capture is lost right after a completed refresh Confirm: the refresh is still counted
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

    // 14f: a second Stop (stopNow) while finishing the round stops at once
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
        assertEquals(m, 1, g.count("swipe_bottom"))      // no further swipe once stopNow was seen
        assertEquals(m, 0, g.count("buy_row") - 1)
        assertEquals(m, 0, g.count("refresh"))
        assertTrue(bot.stopRequested); assertTrue(bot.stoppingNow)
        assertFalse(bot.failed)
    }

    // 14g: a graceful stop during startup (before the first scan) ends the run with nothing tapped or bought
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

    // 14h: Stop pressed before run() even starts
    @Test fun stopBeforeRun() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        val bot = g.bot(Limits(maxRefreshes = 3), listOf(COVENANT))
        bot.stop()
        assertEquals(StopReason.USER, bot.run())
        assertEquals(0, g.tapperCalls)
    }

    // 15
    @Test fun baselineUnreadableAtStart() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.goldUnreadable = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        assertEquals(msg(g, bot), StopReason.UNREADABLE_BALANCE, r)
        assertEquals(0, g.tapperCalls)
        assertTrue("hint_unreadable" in g.logKeys())
    }

    // 16
    @Test fun goldBelowExpectedLater() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        g.onDrag = { toTop -> if (!toTop && g.rows[0].sold) g.gold -= 5_000 }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.RESOURCE_LOW, r)
        assertEquals(listOf("gold", "9,811,000", "9,816,000", "diag/resource_mismatch.jpg"), bot.stopArgs)
        assertEquals(0, g.count("refresh"))
        assertEquals(1, g.count("buy_confirm"))
    }

    // 17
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

    // 18a
    @Test fun shortUserTouchWaitsThenContinues() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.touchFrom = g.clock.t + 1_000; g.touchUntil = g.clock.t + 1_500
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertTrue(m, "wait_touch" in g.logKeys() && "log_touch_back" in g.logKeys())
        assertEquals(1, bot.stats.bought[COVENANT])
    }

    // 18b
    @Test fun longUserTouchStops() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.touchFrom = g.clock.t + 1_000; g.touchUntil = g.clock.t + 13_000
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(COVENANT))
        val m = msg(g, bot)
        assertEquals(m, StopReason.TOUCH_BUSY, r)
        assertEquals(listOf("10"), bot.stopArgs)
    }

    // 19a
    @Test fun perItemCapsReached() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, MYSTIC))
        g.nextLists.addLast(listOf(COVENANT, null, null, null, null, MYSTIC))
        val (bot, r) = runBot(g, Limits(maxCovenant = 1, maxMystic = 1, maxRefreshes = 5))
        val m = msg(g, bot)
        assertEquals(m, StopReason.ALL_BOUGHT, r)
        assertEquals(1, bot.stats.bought[COVENANT]); assertEquals(1, bot.stats.bought[MYSTIC])
        assertEquals(0, bot.stats.refreshes)
    }

    // 19b
    @Test fun skystoneShort() {
        val g = FakeGame(stone = 2)
        val (bot, r) = runBot(g, Limits(maxRefreshes = 5))
        assertEquals(msg(g, bot), StopReason.SKYSTONE_SHORT, r)
        assertEquals(0, g.count("refresh"))
    }

    // 19c
    @Test fun skystoneBudgetNineIsThreeRefreshes() {
        val g = FakeGame(stone = 1_000)
        val (bot, r) = runBot(g, Limits(skystoneBudget = 9))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(3, bot.stats.refreshes)
        assertEquals(3, g.count("refresh_confirm"))
        assertEquals(listOf("3"), bot.stopArgs)
    }

    // 19d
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
        assertEquals(1, g.tapperCalls)          // the swipe at x 611-661 is outside the panel, the Buy row is not
    }

    private fun traces(g: FakeGame) = g.logs.filter { it.key == "trace" }.map { it.args.first() }

    /** Speed-up: after a proved refresh the Skystone before the next refresh is one read of the expected value. */
    @Test fun skystoneBeforeRefreshIsOneReadWhenItMatches() {
        val g = FakeGame()
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 2, bot.stats.refreshes)
        assertTrue(m, traces(g).any { it.startsWith("baseline quick which=1") })
        assertEquals(994L, bot.stats.skystone)
    }

    /** The one-read shortcut never hides a change: a lower Skystone than expected still stops with RESOURCE_LOW. */
    @Test fun skystoneBelowExpectedStillStopsAfterShortcut() {
        val g = FakeGame()
        g.onDrag = { toTop -> if (!toTop && g.count("refresh_confirm") == 1) g.stone -= 10 }
        val (bot, r) = runBot(g, Limits(maxRefreshes = 3))
        val m = msg(g, bot)
        assertEquals(m, StopReason.RESOURCE_LOW, r)
        assertEquals(m, listOf("Skystone", "987", "997", "diag/resource_mismatch.jpg"), bot.stopArgs)
        assertEquals(m, 1, g.count("refresh_confirm"))
        assertFalse(m, traces(g).any { it.startsWith("baseline quick which=1") })
    }

    /** Speed-up: a row of an item bought earlier in the round that looks sold at the other end of the list is not
     *  re-checked for SOLD_RECHECK (each item appears at most once per list). */
    @Test fun itemBoughtInRoundIsNotRecheckedAtTheOtherEnd() {
        // row 2 is visible at the top (Buy y 340) and at the bottom (Buy y 177)
        val g = FakeGame(listOf(null, null, FRIENDSHIP, null, null, null))
        val (bot, r) = runBot(g, Limits(maxRefreshes = 1), listOf(FRIENDSHIP))
        val m = msg(g, bot)
        assertEquals(m, StopReason.MAX_REFRESHES, r)
        assertEquals(m, 1, bot.stats.bought[FRIENDSHIP])
        val scans = traces(g).filter { it.startsWith("scanAndBuy ") }
        // round 1: top (buys), bottom (sold row seen); the bottom scan must not wait for the re-check
        val bottomMs = scans[1].removePrefix("scanAndBuy ").substringBefore("ms").toLong()
        assertTrue("$m scans=$scans", bottomMs < ShopBot.SOLD_RECHECK)
        assertFalse(m, "friendship_available_again" in g.diagTags)
    }

    /** A heads-up notification banner covers the top bar (icons not found) at startup for 6 s while the shop stays
     *  visible: readSteady extends past 4 s, logs wait_banner once, and succeeds once the banner clears. */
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

    /** Icons found but the Gold digits never read (not a banner): no extra wait and no wait_banner; the start read
     *  gives up after its 4 s and the run stops with UNREADABLE_BALANCE. */
    @Test fun unreadableDigitsWithIconsDoNotWaitForBanner() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.goldUnreadable = true
        val (bot, r) = runBot(g, Limits(maxRefreshes = 2))
        val m = msg(g, bot)
        assertEquals(m, StopReason.UNREADABLE_BALANCE, r)
        assertFalse(m, "wait_banner" in g.logKeys())
        val read = traces(g).first { it.startsWith("readSteady timeout which=0 ") }
        val ms = read.removePrefix("readSteady timeout which=0 ").substringBefore("ms").toLong()
        assertTrue("$m $read", ms < 4_000 + ShopBot.BANNER_EXTEND_MS / 2)
    }

    /** An immediate Stop during the banner wait ends the read at once (no 8 s wait to the end); status cleared. */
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
}
