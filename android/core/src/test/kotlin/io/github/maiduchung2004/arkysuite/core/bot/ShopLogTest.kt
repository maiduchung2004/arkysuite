package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.Item.COVENANT
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ShopLogTest {
    private fun lines(g: FakeGame) = g.logs.filter { it.key == "trace" }.map { it.args.single() }

    @Test fun aRunHasOneTapAndOneScreenLinePerTap() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        assertEquals(StopReason.MAX_REFRESHES, g.bot(Limits(maxRefreshes = 1), listOf(COVENANT)).run())
        val taps = lines(g).filter { it.startsWith("tap ") }
        assertEquals("$taps", g.taps.count { !it.name.startsWith("swipe") }, taps.size)
        assertTrue("$taps", taps.all { Regex("""tap [A-Z_]+ \(\d+, \d+\)( device \(\d+, \d+\))? try 1/3 picture=\d+ ms: sent, hold=\d+ ms took \d+ ms""").matches(it) })
        val screens = lines(g).filter { it.startsWith("screen ") }
        assertEquals("$screens", listOf("popup_buy", "popup_closed", "popup_refresh", "popup_closed"), screens.map { it.split(' ')[1] })
        assertEquals("$screens", listOf("BUY_ROW", "BUY_CONFIRM", "REFRESH_BTN", "REFRESH_CONFIRM"), screens.map { it.substringAfterLast(' ') })
        assertTrue("${lines(g)}", lines(g).any { it.startsWith("buy_covenant ok in ") && it.endsWith("gold before=10000000 after=9816000 expected=9816000, proven by=number") })
    }

    @Test fun aButtonThatIsNeverAnsweredLeavesEveryTryAndTheStop() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        g.ignores = { name, _ -> name == "buy_row" }
        val reason = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT)).run()
        assertEquals(StopReason.NO_BUY_POPUP, reason)
        val all = lines(g)
        val unanswered = Regex("""no answer to BUY_ROW in 2\.\d s, try (\d/3), picture still for 0\.0 s""")
        assertEquals("$all", listOf("1/3", "2/3", "3/3"), all.mapNotNull { unanswered.matchEntire(it)?.groupValues?.get(1) })
        assertTrue("$all", all.last().startsWith("stop code=${reason.key} screen=") && " last tap=BUY_ROW 2." in all.last())
        assertEquals("the reason stays the last line", reason.key, g.logs.last().key)
    }

    private fun screensAfterALostConnection(tapsToClear: Int): List<String> {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null)).apply { connTapsToClear = tapsToClear }
        g.buyConfirmEffect = { gg, p ->
            gg.popup = null; gg.gold -= p.item.price; gg.rows[p.row].sold = true; gg.connErr = true
        }
        g.bot(Limits(maxRefreshes = 1), listOf(COVENANT)).run()
        return lines(g).filter { it.startsWith("screen ") }.dropWhile { !it.startsWith("screen connection ") }
    }

    @Test fun aConnectionMessageThatStaysIsNoAnswerToItsTap() {
        val stays = screensAfterALostConnection(Int.MAX_VALUE)
        assertEquals("$stays", 1, stays.size)
        val goes = screensAfterALostConnection(2)
        assertTrue("$goes", Regex("""screen shop_or_popup \d+ ms after CONNECTION_TAP""").matches(goes[1]))
    }

    @Test fun aLostPictureSaysSoOnce() {
        val g = FakeGame().apply { frameNull = true }
        val reason = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT)).run()
        assertEquals(listOf("no picture for 1.0 s: no cause given", "stop code=${reason.key} screen=none last tap=none"), lines(g))
    }
}
