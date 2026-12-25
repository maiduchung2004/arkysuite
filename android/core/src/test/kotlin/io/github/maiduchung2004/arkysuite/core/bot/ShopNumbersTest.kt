package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.Item.COVENANT
import io.github.maiduchung2004.arkysuite.core.bot.Item.MYSTIC
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShopNumbersTest {
    private val fullList = listOf(COVENANT, null, null, null, null, MYSTIC)

    private class Run(items: List<Item?>, limits: Limits = Limits(maxRefreshes = 3), prepare: (FakeGame) -> Unit = {}) {
        val g = FakeGame(items).also(prepare)
        val bot = g.defaultBot(limits, listOf(COVENANT, MYSTIC))
        val reason = bot.run()
        val tapNames = g.taps.map { it.name }
        val errors = g.logs.filter { it.level == Level.WARN && it.key.startsWith("log_number_") }

        fun traces(start: String) = g.logs.filter { it.key == "trace" && it.args.first().startsWith(start) }

        override fun toString() = "$reason taps=$tapNames ${bot.stats} args=${bot.stopArgs} " +
            "logs=${g.logs.filter { it.key != "trace" }.map { it.key to it.args }} diag=${g.diagTags}"
    }

    private fun assertWholeRun(r: Run) {
        val m = r.toString()
        assertEquals(m, StopReason.MAX_REFRESHES, r.reason)
        assertFalse(m, r.bot.failed)
        assertEquals(m, 3, r.bot.stats.refreshes)
        assertEquals(m, 9, r.bot.stats.skystoneSpent)
        assertEquals(m, 1, r.bot.stats.bought[COVENANT])
        assertEquals(m, 1, r.bot.stats.bought[MYSTIC])
        assertEquals(m, COVENANT.price + MYSTIC.price, r.bot.stats.goldSpent)
        assertEquals(m, 0, r.bot.stats.unverified)
    }

    @Test fun badNumbersChangeNoTap() {
        val clean = Run(fullList)
        assertWholeRun(clean)
        assertEquals(clean.toString(), 0, clean.bot.stats.numberErrors)
        val cases = mapOf<String, (FakeGame) -> Unit>(
            "gold unread" to { it.goldUnreadable = true },
            "skystone unread" to { it.stoneUnreadable = true },
            "both unread" to { it.goldUnreadable = true; it.stoneUnreadable = true },
            "unread later" to { g -> g.onTap = { t -> if (t.name == "buy_confirm") { g.goldUnreadable = true; g.stoneUnreadable = true } } },
            "lower later" to { g -> g.onTap = { t -> if (t.name.endsWith("_confirm")) { g.gold -= 7_000; g.stone -= 4 } } },
            "higher later" to { g -> g.onTap = { t -> if (t.name.endsWith("_confirm")) g.gold += 9_000_000 } },
        )
        for ((name, prepare) in cases) {
            val r = Run(fullList, prepare = prepare)
            assertWholeRun(r)
            assertEquals("$name $r", clean.tapNames, r.tapNames)
            assertTrue("$name $r", r.bot.stats.numberErrors > 0)
        }
    }

    @Test fun aListThatMovedProvesNoPurchase() {
        for ((unread, fromTheStart) in listOf(false to false, true to false, true to true)) {
            val r = Run(listOf(null, null, null, null, null, MYSTIC)) { g ->
                g.goldUnreadable = fromTheStart
                g.buyConfirmEffect = { gg, _ ->
                    gg.popup = null
                    gg.pos = ListPos.TOP
                    gg.goldUnreadable = unread
                }
            }
            assertEquals(r.toString(), StopReason.BUY_UNVERIFIED, r.reason)
            assertEquals(r.toString(), 1, r.tapNames.count { it == "buy_confirm" })
        }
        val paid = Run(listOf(null, null, null, null, null, MYSTIC), Limits(maxRefreshes = 1)) { g ->
            g.buyConfirmEffect = { gg, _ ->
                gg.popup = null
                gg.rows.filter { it.item == MYSTIC }.forEach { it.sold = true }
                gg.gold -= MYSTIC.price
                gg.pos = ListPos.TOP
            }
        }
        assertEquals(paid.toString(), StopReason.MAX_REFRESHES, paid.reason)
        assertEquals(paid.toString(), 0, paid.bot.stats.numberErrors)
    }

    @Test fun eachKindOfErrorIsLoggedAndPicturedOnce() {
        val r = Run(fullList) { it.goldUnreadable = true; it.stoneUnreadable = true }
        val m = r.toString()
        assertEquals(m, listOf("log_number_unknown" to listOf("gold"), "log_number_unknown" to listOf("skystone")),
            r.errors.map { it.key to it.args })
        assertEquals(m, 2, r.g.diagTags.count { it == "number_unread" })
        assertEquals(m, r.bot.stats.numberErrors, r.traces("number-error ").size)
        assertTrue(m, r.bot.stats.numberErrors > 2)
        assertEquals(m, null, r.bot.stats.gold)
        assertEquals(m, null, r.bot.stats.skystone)
        assertEquals(m, r.bot.stats.numberErrors, r.bot.stats.snapshot().numberErrors)
        assertFalse(m, "dump_error" in r.g.diagTags)

        val both = Run(fullList) { g ->
            g.onTap = { t ->
                if (t.name == "buy_confirm") { if (g.count("buy_confirm") == 1) g.gold -= 1_000 else g.goldUnreadable = true }
            }
        }
        assertWholeRun(both)
        assertEquals(both.toString(), listOf("log_number_differs", "log_number_unread"), both.errors.map { it.key })
        assertEquals(both.toString(), listOf("number_differs", "number_unread"), both.g.diagTags.filter { it.startsWith("number_") })
    }

    @Test fun aNumberUnreadOnceIsWaitedForOneSecondLater() {
        val r = Run(List(6) { null }) { it.stoneUnreadable = true }
        val waits = r.traces("read skystone failed after ").map {
            it.args.first().removePrefix("read skystone failed after ").substringBefore(" ms").toLong()
        }
        val m = "$waits $r"
        assertEquals(m, StopReason.MAX_REFRESHES, r.reason)
        assertTrue(m, waits.size > 2 && waits.first() in ShopBot.READ_WAIT until ShopBot.READ_WAIT + 200)
        assertTrue(m, waits.drop(1).all { it in ShopBot.READ_WAIT_AGAIN until ShopBot.READ_WAIT_AGAIN + 200 })
    }

    @Test fun anUnknownNumberIsTakenAsSoonAsItCanBeRead() {
        val r = Run(fullList) { g ->
            g.goldUnreadable = true
            g.onTap = { t -> if (t.name == "buy_confirm") g.goldUnreadable = false }
        }
        assertWholeRun(r)
        assertEquals(r.toString(), 10_000_000 - COVENANT.price - MYSTIC.price, r.bot.stats.gold)
    }

    @Test fun withoutTheSoldRowOrANewListTheRunStillStops() {
        for (unreadable in listOf(false, true)) {
            val buy = Run(fullList) { g ->
                g.goldUnreadable = unreadable
                g.buyConfirmEffect = { gg, p -> gg.popup = null; gg.gold -= p.item.price }
            }
            assertEquals(buy.toString(), StopReason.BUY_UNVERIFIED, buy.reason)
            assertEquals(buy.toString(), 1, buy.g.count("buy_confirm"))
            assertEquals(buy.toString(), "buy_confirm", buy.tapNames.last())
            assertEquals(buy.toString(), 1, buy.bot.stats.unverified)
            assertEquals(buy.toString(), 1, buy.bot.stats.bought[COVENANT])
            val refresh = Run(List(6) { null }) { g ->
                g.stoneUnreadable = unreadable
                g.refreshConfirmEffect = { gg -> gg.popup = null; gg.stone -= REFRESH_COST }
            }
            assertEquals(refresh.toString(), StopReason.REFRESH_UNVERIFIED, refresh.reason)
            assertEquals(refresh.toString(), 1, refresh.g.count("refresh_confirm"))
            assertEquals(refresh.toString(), "refresh_confirm", refresh.tapNames.last())
            assertEquals(refresh.toString(), 1, refresh.bot.stats.unverified)
        }
    }

    @Test fun anOldNumberThatNeverMovesCountsAtTheTimeOut() {
        val r = Run(List(6) { null }, Limits(maxRefreshes = 1)) { g ->
            g.refreshConfirmEffect = { gg -> gg.popup = null; gg.newList() }
        }
        val m = r.toString()
        assertEquals(m, StopReason.MAX_REFRESHES, r.reason)
        assertEquals(m, REFRESH_COST, r.bot.stats.skystoneSpent)
        assertEquals(m, 0, r.bot.stats.unverified)
        assertEquals(m, 1, r.bot.stats.numberErrors)
        assertEquals(m, listOf("skystone", "1,000", "997"), r.errors.single().args)
        val waited = r.traces("refresh mismatch in ").single().args.first()
        assertTrue("$waited $m", waited.endsWith(" ms: skystone before=1000 after=1000 expected=997, proven by=new list") &&
            waited.removePrefix("refresh mismatch in ").substringBefore(" ms").toLong() >= ShopBot.SERVER_TIMEOUT - 100)
    }

    @Test fun lateProofAtTheTimeOutIsNoProof() {
        val r = Run(List(6) { null }) { g ->
            g.stoneUnreadable = true
            g.refreshConfirmEffect = { gg -> gg.popup = null; gg.after(ShopBot.SERVER_TIMEOUT + 1_000) { gg.newList() } }
        }
        assertEquals(r.toString(), StopReason.REFRESH_UNVERIFIED, r.reason)
        assertEquals(r.toString(), 1, r.g.count("refresh_confirm"))
    }
}
