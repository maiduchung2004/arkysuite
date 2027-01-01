package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.bot.Item.COVENANT
import io.github.maiduchung2004.arkysuite.core.bot.Item.MYSTIC
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShopWaitsTest {
    private enum class Place(val tap: String, val stuck: StopReason, val spends: Boolean = false) {
        BUY("buy_row", StopReason.NO_BUY_POPUP),
        REFRESH("refresh", StopReason.NO_REFRESH_POPUP),
        BUY_CONFIRM("buy_confirm", StopReason.BUY_POPUP_STUCK, true),
        REFRESH_CONFIRM("refresh_confirm", StopReason.REFRESH_POPUP_STUCK, true),
        BUY_CANCEL("buy_cancel", StopReason.WRONG_ITEM_OPEN),
        REFRESH_CANCEL("refresh_cancel", StopReason.USER),
    }

    private class Run(val place: Place, ignored: Int, onFirstTap: (Run) -> Unit = {}, prepare: (Run) -> Unit = {}) {
        val g = FakeGame(if (place.tap.startsWith("buy")) listOf(COVENANT, null, null, null, null, null) else List(6) { null })
        val bot = g.bot(Limits(maxRefreshes = 1, maxMinutes = 30), listOf(COVENANT))
        val blindTaps = mutableListOf<String>()

        init {
            if (place == Place.BUY_CANCEL) g.popupItemOverride = MYSTIC
            g.ignores = { name, nth -> name == place.tap && nth <= ignored }
            g.onTap = { t ->
                if (place == Place.REFRESH_CANCEL && t.name == "refresh") bot.stop()
                if (t.name != "connection" && (g.covered || g.notShop || g.connErr)) blindTaps.add(t.name)
                if (t.name == place.tap && g.count(place.tap) == 1) onFirstTap(this)
            }
            prepare(this)
        }

        val reason = bot.run()
        val at = g.taps.filter { it.name == place.tap }.map { it.at }
        val gaps = at.zipWithNext { a, b -> b - a }
        val waited = g.clock.t - at.first()
        val connection = g.taps.filter { it.name == "connection" }.map { it.at }

        override fun toString() = "$place $reason taps=${g.taps.map { "${it.name}@${it.at - at.first()}" }} waited=$waited " +
            "stats=${bot.stats} args=${bot.stopArgs} logs=${g.logKeys().filter { it != "trace" }}"

        fun assertDone(taps: Int) {
            val m = toString()
            assertEquals(m, taps, at.size)
            val wanted = when (place) {
                Place.BUY_CANCEL -> StopReason.WRONG_ITEM
                Place.REFRESH_CANCEL -> StopReason.USER
                else -> StopReason.MAX_REFRESHES
            }
            assertEquals(m, wanted, reason)
            assertEquals(m, if (place == Place.BUY || place == Place.BUY_CONFIRM) 1 else 0, bot.stats.bought[COVENANT])
            assertEquals(m, if (wanted == StopReason.MAX_REFRESHES) 1 else 0, bot.stats.refreshes)
            assertEquals(m, 0, bot.stats.unverified)
            assertEquals(m, emptyList<String>(), blindTaps)
            assertFalse(m, g.taps.any { it.name == "miss" })
        }

        fun assertStopped(taps: Int, from: Long, because: StopReason = place.stuck) {
            val m = toString()
            assertEquals(m, taps, at.size)
            assertEquals(m, because, reason)
            assertEquals(m, 0, bot.stats.bought[COVENANT])
            assertEquals(m, 0, bot.stats.refreshes)
            assertEquals(m, emptyList<String>(), blindTaps)
            assertTrue(m, waited in from until from + 1_500)
        }

        fun assertInTime() = assertTrue(toString(), gaps.all { it in RunWaits.ANSWER_WAIT until RunWaits.ANSWER_WAIT + 600 })
    }

    private fun cover(r: Run, screen: String, on: Boolean) {
        when (screen) {
            "covered" -> r.g.covered = on
            "spinner" -> { r.g.spinner = on; r.g.covered = on }
            "lost" -> { r.g.connTapsToClear = Int.MAX_VALUE; r.g.connErr = on }
            "still" -> r.g.notShop = on
            "moving" -> { r.g.notShop = on; r.g.moving = on }
        }
        r.g.version++
    }

    private fun coverAgain(screen: String, ms: Long, every: Long): (Run) -> Unit = { r ->
        for (from in 1_000L..120_000L step every) {
            r.g.after(from) { cover(r, screen, true) }
            r.g.after(from + ms) { cover(r, screen, false) }
        }
    }

    private fun coverFor(screen: String, ms: Long, from: Long = 500): (Run) -> Unit = { r ->
        r.g.after(from) { cover(r, screen, true) }
        r.g.after(from + ms) { cover(r, screen, false) }
    }

    @Test fun ignoredTapsAreRepeated() {
        for (place in Place.entries) for (ignored in 0..2) {
            val r = Run(place, ignored)
            r.assertDone(ignored + 1)
            r.assertInTime()
        }
    }

    @Test fun confirmWaitsForThePopupToFinishOpening() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val opening: (Run) -> Unit = { r ->
                val before = r.g.onTap
                r.g.onTap = { t ->
                    before(t)
                    if (t.name == "buy_row" || t.name == "refresh") {
                        cover(r, "covered", true)
                        r.g.after(250) { cover(r, "covered", false) }
                    }
                }
            }
            val r = Run(place, 1, prepare = opening)
            val opened = r.g.taps.first { it.name == "buy_row" || it.name == "refresh" }.at
            assertEquals(r.toString(), 2, r.at.size)
            assertTrue(r.toString(), r.at.first() - opened >= ShopBot.CONFIRM_AFTER_SEEN)
            assertFalse(r.toString(), "confirm_reference" in r.g.diagTags)
        }
    }

    @Test fun theReferenceIsKeptWhenTheButtonStopsMatching() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val r = Run(place, 99, { run -> run.g.after(400) { cover(run, "covered", true) } })
            assertEquals(r.toString(), place.stuck, r.reason)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), "confirm_reference" in r.g.diagTags)
        }
    }

    @Test fun everyTapIgnoredStopsAfterThree() {
        for (place in Place.entries) {
            val r = Run(place, 99)
            r.assertStopped(RunWaits.TAPS, if (place.spends) ShopBot.SERVER_TIMEOUT else RunWaits.TAPS * RunWaits.ANSWER_WAIT)
            r.assertInTime()
            assertEquals(r.toString(), if (place.spends) 1 else 0, r.bot.stats.unverified)
        }
    }

    @Test fun lateAnswerAfterTheLastTapIsASuccess() {
        for (place in Place.entries) {
            val late = if (place.spends) 6_000L else 2_200L
            val r = Run(place, 99, prepare = { run ->
                val before = run.g.onTap
                run.g.onTap = { t ->
                    before(t)
                    if (t.name == place.tap && run.g.count(place.tap) == RunWaits.TAPS) run.g.after(late) { run.g.answer(place.tap, t) }
                }
            })
            r.assertDone(RunWaits.TAPS)
        }
    }

    @Test fun noTapWhileCoveredThenTheRunGoesOn() {
        for (place in Place.entries) {
            val r = Run(place, 1, coverFor("covered", RunWaits.UNKNOWN_WAIT - 1_000))
            r.assertDone(2)
            assertTrue(r.toString(), r.gaps[0] >= RunWaits.UNKNOWN_WAIT - 1_000 + RunWaits.ANSWER_WAIT)
        }
    }

    @Test fun coveredTooLongStops() {
        for (place in Place.entries) Run(place, 1, coverFor("covered", RunWaits.UNKNOWN_WAIT + 5_000)).assertStopped(1, RunWaits.UNKNOWN_WAIT)
    }

    @Test fun otherScreensAfterBuyOrRefresh() {
        for (place in listOf(Place.BUY, Place.REFRESH)) {
            for ((screen, limit) in listOf("lost" to RunWaits.CONNECTION_WAIT, "still" to RunWaits.UNKNOWN_WAIT, "moving" to RunWaits.UNKNOWN_WAIT)) {
                val back = Run(place, 1, coverFor(screen, limit - 2_000))
                back.assertDone(2)
                val gone = Run(place, 1, coverFor(screen, limit + 5_000))
                gone.assertStopped(1, limit, if (screen == "lost") StopReason.CONNECTION else place.stuck)
                if (screen == "lost") assertEquals(gone.toString(), place.stuck.key, gone.bot.stopArgs[0])
                for (r in listOf(back, gone)) {
                    if (screen != "lost") {
                        assertEquals(r.toString(), emptyList<Long>(), r.connection)
                        continue
                    }
                    assertTrue(r.toString(), r.connection[0] - r.at[0] < 1_500)
                    assertTrue(r.toString(), r.connection.zipWithNext { a, b -> b - a }.all {
                        it in RunWaits.CONNECTION_TAP_EVERY until RunWaits.CONNECTION_TAP_EVERY + 600
                    })
                }
            }
        }
    }

    @Test fun confirmIsRepeatedWhenThePopupIsBackAfterALostConnection() {
        for (place in Place.entries.filter { it.name.endsWith("CONFIRM") || it.name.endsWith("CANCEL") }) {
            val r = Run(place, 1, coverFor("lost", RunWaits.CONNECTION_WAIT - 2_000))
            r.assertDone(2)
            assertTrue(r.toString(), r.connection.size > 5)
        }
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val r = Run(place, 1, coverFor("lost", RunWaits.CONNECTION_WAIT + 5_000))
            val unverified = if (place == Place.BUY_CONFIRM) StopReason.BUY_UNVERIFIED else StopReason.REFRESH_UNVERIFIED
            assertEquals(r.toString(), StopReason.CONNECTION, r.reason)
            assertEquals(r.toString(), unverified.key, r.bot.stopArgs[0])
            assertEquals(r.toString(), 1, r.at.size)
            assertEquals(r.toString(), 1, r.bot.stats.unverified)
            assertEquals(r.toString(), 1, r.bot.stats.bought[COVENANT]!! + r.bot.stats.refreshes)
            assertTrue(r.toString(), r.waited in RunWaits.CONNECTION_WAIT until RunWaits.CONNECTION_WAIT + 1_500)
        }
    }

    @Test fun listMovedByALostConnectionIsScannedAgain() {
        val r = Run(Place.BUY, 1, { run ->
            coverFor("lost", 20_000)(run)
            run.g.after(10_000) { run.g.pos = ListPos.BOTTOM }
        })
        r.assertDone(2)
        assertTrue(r.toString(), r.g.taps.dropWhile { it.name != "connection" }.any { it.name == "swipe_top" })
    }

    private fun looksSold(from: Long, until: Long): (Run) -> Unit = { r ->
        r.g.after(from) { r.g.flashRows = setOf(0); r.g.flashUntil = r.g.clock.t + until - from }
    }

    @Test fun rowThatLooksSoldForAMomentIsLookedAtAgain() {
        for ((from, until) in listOf(2_400L to 2_750L, 2_450L to 2_600L, 2_500L to 2_900L, 2_500L to 6_000L)) {
            val r = Run(Place.BUY, 1, looksSold(from, until))
            r.assertDone(2)
            assertTrue(r.toString(), r.gaps[0] in until until until + 700)
        }
        Run(Place.BUY, 99, looksSold(2_000, 1_000_000)).assertStopped(1, RunWaits.TAPS * RunWaits.ANSWER_WAIT)
        val stopped = Run(Place.BUY, 99, { run -> looksSold(2_000, 1_000_000)(run); run.bot.stop() })
        stopped.assertStopped(1, RunWaits.ANSWER_WAIT, StopReason.USER)
    }

    @Test fun oneDarkPictureDoesNotStartTheWaitAgain() {
        for (place in Place.entries) {
            val r = Run(place, 1, { run -> for (from in listOf(1_000L, 2_000L)) coverFor("covered", 50, from)(run) })
            r.assertDone(2)
            assertTrue(r.toString(), r.gaps[0] < RunWaits.ANSWER_WAIT + 1_000)
        }
    }

    @Test fun noWaitAfterOneTapIsLongerThanAMinute() {
        for (place in Place.entries) {
            val r = Run(place, 99, coverAgain("covered", 1_000, 3_000))
            assertEquals(r.toString(), place.stuck, r.reason)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), r.waited < RunWaits.UNKNOWN_WAIT + 4_000)
        }
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val r = Run(place, 99, { run ->
                run.g.popup = null
                cover(run, "covered", true)
                for (k in 1..60) {
                    run.g.after(k * 9_000L) { cover(run, "covered", false) }
                    run.g.after(k * 9_000L + 100) { cover(run, "covered", true) }
                }
            })
            assertEquals(r.toString(), if (place == Place.BUY_CONFIRM) StopReason.BUY_UNVERIFIED else StopReason.REFRESH_UNVERIFIED, r.reason)
            assertEquals(r.toString(), 1, r.bot.stats.unverified)
            assertTrue(r.toString(), r.waited in RunWaits.UNKNOWN_WAIT until RunWaits.UNKNOWN_WAIT + 1_500)
        }
    }

    private class LongRun(minutes: Int, val deadAfter: String? = null, val sight: Long = 0, val spinner: Long = 0,
                          start: (FakeGame) -> Unit = {}) {
        val g = FakeGame(listOf(COVENANT.takeIf { deadAfter?.startsWith("buy") == true }, null, null, null, null, null), stone = 100_000)
        val bot = g.bot(Limits(maxMinutes = minutes), listOf(COVENANT), noLimitConfirmed = true)
        var deadFrom: Long? = null
        private var messageAtGrab = -1

        init {
            g.connTapsToClear = Int.MAX_VALUE
            g.ignores = { name, _ -> name != "connection" && (name == deadAfter || deadFrom != null) }
            g.onDrag = { if (deadAfter == "swipe") die() }
            g.onTap = { t ->
                if (t.name == deadAfter && spinner > 0) askTheServer()
                if (t.name == deadAfter) die()
                if (t.name == "connection" && deadFrom != null) showTheShop()
            }
            g.onGrab = { n -> if (n == messageAtGrab) message(true) }
            start(g)
        }

        val began = g.clock.t
        val reason = bot.run()
        val connection = g.taps.filter { it.name == "connection" }.map { it.at }

        override fun toString() = "$deadAfter $sight $reason after ${g.clock.t - (deadFrom ?: began)}ms " +
            "message=${connection.map { it - (deadFrom ?: began) }} stats=${bot.stats} args=${bot.stopArgs}"

        private fun message(on: Boolean) {
            g.connErr = on
            g.version++
        }

        private fun die() {
            if (deadFrom != null) return
            deadFrom = g.clock.t + 300
            g.after(300) { g.popup = null; message(true) }
        }

        private fun askTheServer() {
            deadFrom = deadFrom ?: g.clock.t
            g.after(300) { g.spinner = true; g.covered = true; g.version++ }
            g.after(300 + spinner) { g.covered = false; message(true) }
        }

        private fun showTheShop() {
            message(false)
            if (spinner > 0) return
            if (sight == ONE_PICTURE) messageAtGrab = g.grabs + 2 else g.after(sight) { message(true) }
        }
    }

    @Test fun deadConnectionEndsTheRunEvenWhenTheShopIsSeenInBetween() {
        for (place in listOf("swipe", "buy_row", "buy_confirm", "refresh", "refresh_confirm")) {
            for (sight in listOf(ONE_PICTURE, 300L, 1_000L, 5_000L)) {
                val r = LongRun(30, place, sight)
                val m = r.toString()
                val confirms = r.g.count("buy_confirm") + r.g.count("refresh_confirm")
                assertEquals(m, StopReason.CONNECTION, r.reason)
                assertTrue(m, r.g.clock.t - r.deadFrom!! in RunWaits.CONNECTION_WAIT..RunWaits.CONNECTION_WAIT + 15_000)
                assertTrue(m, r.connection.size >= 6)
                assertTrue(m, r.connection.zipWithNext { a, b -> b - a }.all { it >= RunWaits.CONNECTION_TAP_EVERY })
                assertEquals(m, if (place.endsWith("confirm")) 1 else 0, confirms)
                assertEquals(m, confirms, r.bot.stats.unverified)
            }
        }
    }

    @Test fun deadConnectionBehindALongSpinnerEndsTheRun() {
        for (place in listOf("refresh", "buy_row")) for (spinner in listOf(8_000L, 10_000L, 14_000L)) {
            val r = LongRun(10, place, spinner = spinner)
            val m = "spinner=$spinner $r"
            assertEquals(m, StopReason.CONNECTION, r.reason)
            assertTrue(m, r.g.clock.t - r.connection[0] in RunWaits.CONNECTION_WAIT..RunWaits.CONNECTION_WAIT + 10_000)
            assertTrue(m, r.connection.size >= 4)
            assertTrue(m, r.connection.zipWithNext { a, b -> b - a }.all { it >= RunWaits.CONNECTION_TAP_EVERY })
            assertEquals(m, 0, r.bot.stats.refreshes + r.bot.stats.bought[COVENANT]!!)
        }
    }

    private fun lostFor(vararg times: Pair<Long, Long>, spinner: Pair<Long, Long>? = null): (FakeGame) -> Unit = { g ->
        if (spinner != null) {
            g.after(spinner.first) { g.spinner = true; g.covered = true; g.version++ }
            g.after(spinner.second) { g.covered = false; g.version++ }
        }
        for ((from, until) in times) {
            g.after(from) { g.connErr = true; g.version++ }
            g.after(until) { g.connErr = false; g.version++ }
        }
    }

    @Test fun messageThatComesBackSoonIsTheSameLoss() {
        val two = LongRun(3, start = lostFor(5_000L to 45_000L, 65_000L to 105_000L))
        assertEquals(two.toString(), StopReason.SHOP_TIME_UP, two.reason)
        assertTrue(two.toString(), two.bot.stats.refreshes > 10)
        val one = LongRun(3, start = lostFor(5_000L to 45_000L, 55_000L to 95_000L))
        assertEquals(one.toString(), StopReason.CONNECTION, one.reason)
        assertTrue(one.toString(), one.g.clock.t - one.began in 65_000L..67_000L)
    }

    @Test fun timeUnderTheSpinnerDoesNotEndALoss() {
        for ((again, reason) in listOf(65_000L to StopReason.CONNECTION, 74_000L to StopReason.SHOP_TIME_UP)) {
            val r = LongRun(3, start = lostFor(5_000L to 45_000L, again to again + 40_000, spinner = 50_000L to 60_000L))
            assertEquals("$again $r", reason, r.reason)
        }
    }

    @Test fun spinnerSharesTheMinuteOfTheOpenLoss() {
        for ((from, end) in listOf(45_000L to 65_000L, 62_000L to 122_000L)) {
            val r = LongRun(3, start = lostFor(5_000L to 40_000L, spinner = from to Long.MAX_VALUE / 2))
            assertEquals(r.toString(), StopReason.CONNECTION, r.reason)
            assertTrue(r.toString(), r.g.clock.t - r.began in end..end + 1_500)
        }
    }

    @Test fun spinnerHoldsTheTimeOfAnUnknownScreen() {
        val (_, bot, reason) = scan("still", 50_000) { g ->
            g.after(50_000) { g.spinner = true; g.covered = true }
            g.after(62_000) { g.covered = false }
        }
        assertEquals("$reason", StopReason.MAX_REFRESHES, reason)
        assertEquals(1, bot.stats.bought[MYSTIC])
    }

    @Test fun messageGoneBeforeItsTapIsNotALoss() {
        val r = LongRun(3, start = lostFor(5_000L to 7_000L, 9_000L to 9_800L, 23_500L to 74_000L))
        val again = r.connection[1] - r.began
        assertEquals(r.toString(), StopReason.SHOP_TIME_UP, r.reason)
        assertTrue(r.toString(), again >= 23_500 && r.connection.size > 5)
    }

    @Test fun oneLossWhileOnePurchaseIsProved() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val r = Run(place, 99, { run ->
                val first = run.g.taps.last()
                val popup = run.g.popup
                run.g.popup = null
                cover(run, "lost", true)
                run.g.after(40_000) { cover(run, "lost", false) }
                run.g.after(42_000) { cover(run, "covered", true) }
                run.g.after(56_000) { cover(run, "covered", false); cover(run, "lost", true) }
                run.g.after(95_000) { cover(run, "lost", false); run.g.popup = popup; run.g.answer(place.tap, first) }
            })
            assertEquals(r.toString(), StopReason.CONNECTION, r.reason)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), r.g.clock.t - r.connection[0] in RunWaits.CONNECTION_WAIT until RunWaits.CONNECTION_WAIT + 1_500)
        }
        val again = Run(Place.REFRESH_CONFIRM, 99, { run ->
            run.g.popup = null
            for (from in 0L..600_000L step 40_000) {
                run.g.after(from) { cover(run, "covered", false); cover(run, "lost", true) }
                run.g.after(from + 20_000) { cover(run, "lost", false) }
                run.g.after(from + 25_000) { cover(run, "covered", true) }
            }
        })
        assertEquals(again.toString(), StopReason.CONNECTION, again.reason)
        assertTrue(again.toString(), again.waited < 6 * RunWaits.CONNECTION_WAIT)
    }

    @Test fun onePictureOfTheMessageIsNotALoss() {
        val r = LongRun(3, start = { g ->
            var last = g.clock.t
            g.onGrab = { _ ->
                g.connErr = g.clock.t - last >= 10_000
                if (g.connErr) last = g.clock.t
            }
        })
        assertEquals(r.toString(), StopReason.SHOP_TIME_UP, r.reason)
        assertEquals(r.toString(), emptyList<Long>(), r.connection)
        assertTrue(r.toString(), r.bot.stats.refreshes > 10)
    }

    @Test fun startingOverAgainAndAgainComesToAnEnd() {
        val flicker = LongRun(30, start = { g ->
            var since = g.clock.t + 5_000
            g.onGrab = { _ ->
                val t = g.clock.t
                g.covered = t >= since && t - since < 9_000
                if (t - since >= 9_000) since = t
                g.version++
            }
        })
        assertEquals(flicker.toString(), StopReason.SCREEN_CHANGED, flicker.reason)
        assertTrue(flicker.toString(), flicker.g.clock.t - flicker.began in RunWaits.UNKNOWN_WAIT..RunWaits.UNKNOWN_WAIT + 20_000)

        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        val bot = g.bot(Limits(maxRefreshes = 1, maxMinutes = 30), listOf(COVENANT))
        g.onTap = { t -> if (t.name == "buy_row") g.after(150) { g.popup = null; g.version++ } }
        val reason = bot.run()
        val m = "$reason ${g.taps.map { "${it.name}@${it.at}" }}"
        assertEquals(m, StopReason.SCREEN_CHANGED, reason)
        assertEquals(m, 0, g.count("buy_confirm"))
        assertTrue(m, g.clock.t - g.taps.first { it.name == "buy_row" }.at in RunWaits.UNKNOWN_WAIT..RunWaits.UNKNOWN_WAIT + 10_000)
    }

    @Test fun shortCoversWithWorkInBetweenDoNotEndTheRun() {
        val r = LongRun(3, start = { g ->
            for (k in 0L..9L) {
                g.after(5_000 + k * 20_000) { g.covered = true; g.version++ }
                g.after(8_000 + k * 20_000) { g.covered = false; g.version++ }
            }
        })
        assertEquals(r.toString(), StopReason.SHOP_TIME_UP, r.reason)
        assertTrue(r.toString(), r.bot.stats.refreshes > 10)
    }

    @Test fun confirmIsNotRepeatedWhenMoneyOrLimitsChanged() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val changes = mapOf<String, (Run) -> Unit>(
                "gold" to { r -> r.g.gold -= 1 },
                "skystone" to { r -> r.g.stone -= 1 },
                "stop" to { r -> r.bot.stop() },
                "time" to { r -> r.g.clock.t += 0; r.bot.stats.startMs -= 31 * 60_000L },
            )
            for ((name, change) in changes) {
                val r = Run(place, 99, { run -> run.g.after(1_000) { change(run) } })
                assertEquals("$name $r", 1, r.at.size)
                assertEquals("$name $r", place.stuck, r.reason)
                assertEquals("$name $r", 1, r.bot.stats.unverified)
                assertTrue("$name $r", r.waited in ShopBot.SERVER_TIMEOUT until ShopBot.SERVER_TIMEOUT + 1_500)
            }
        }
        val other = Run(Place.BUY_CONFIRM, 99, { run -> run.g.after(1_000) { run.g.popupItemOverride = MYSTIC } })
        assertEquals(other.toString(), 1, other.at.size)
        assertEquals(other.toString(), StopReason.BUY_POPUP_STUCK, other.reason)
    }

    private fun unknownPicture(from: Long, ms: Long, then: (Run) -> Unit = {}): (Run) -> Unit = { r ->
        val popup = r.g.popup
        r.g.after(from) { r.g.popup = null; cover(r, "still", true) }
        r.g.after(from + ms) { r.g.popup = popup; cover(r, "still", false); then(r) }
    }

    @Test fun popupOpenAgainAfterAnUnknownPictureIsConfirmedAgain() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            for ((from, ms) in listOf(300L to 100L, 1_000L to 400L, 1_000L to 3_000L, 2_400L to 200L)) for (ignored in 1..2) {
                val r = Run(place, ignored, unknownPicture(from, ms))
                r.assertDone(ignored + 1)
                val due = RunWaits.ANSWER_WAIT + if (ms >= ShopBot.BUTTON_GONE) from + ms else 0
                assertTrue(r.toString(), r.gaps[0] in due until maxOf(due, from + ms) + 600)
                assertTrue(r.toString(), r.gaps.drop(1).all { it in RunWaits.ANSWER_WAIT until RunWaits.ANSWER_WAIT + 600 })
            }
            val never = Run(place, 99, unknownPicture(1_000, 200))
            never.assertStopped(RunWaits.TAPS, ShopBot.SERVER_TIMEOUT)
            never.assertInTime()
            assertEquals(never.toString(), 1, never.bot.stats.unverified)
            val lost = Run(place, 1, unknownPicture(1_000, 300) { r -> coverFor("lost", 20_000, 0)(r) })
            lost.assertDone(2)
            assertTrue(lost.toString(), lost.gaps[0] >= 20_000 + RunWaits.ANSWER_WAIT && lost.connection.size == 4)
            val again = Run(place, 99, { r -> for (k in 1L..40L) unknownPicture(k * 3_000, 1_000)(r) })
            assertTrue(again.toString(), again.reason.isError && again.waited < RunWaits.UNKNOWN_WAIT + 4_000)
            assertTrue(again.toString(), again.gaps.all { it >= RunWaits.ANSWER_WAIT })
            val changes = mapOf<String, (Run) -> Unit>(
                "money" to { r -> r.g.gold -= 1; r.g.stone -= 1 },
                "stop" to { r -> r.bot.stop() },
                "time" to { r -> r.bot.stats.startMs -= 31 * 60_000L },
            )
            for ((name, change) in changes) {
                val r = Run(place, 99, unknownPicture(1_000, 200, change))
                r.assertStopped(1, ShopBot.SERVER_TIMEOUT)
                assertEquals("$name $r", 1, r.bot.stats.unverified)
            }
        }
    }

    @Test fun popupGoneJustBeforeTheSecondTapIsASuccess() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) for (ms in 2_300L..3_000L step 20) {
            val r = Run(place, 99, { run ->
                val first = run.g.taps.last()
                run.g.after(ms) { if (run.g.popup != null) run.g.answer(place.tap, first) }
            })
            r.assertDone(r.at.size)
            assertTrue(r.toString(), r.at.size <= 2)
        }
    }

    @Test fun secondConfirmCancelledIsCountedOnce() {
        for ((place, reason) in listOf(Place.BUY_CONFIRM to StopReason.UNCERTAIN_BUY, Place.REFRESH_CONFIRM to StopReason.UNCERTAIN_REFRESH)) {
            val r = Run(place, 1, prepare = { run ->
                run.g.tapResult = { name -> if (name == place.tap && run.g.count(name) == 2) TapResult.CANCELLED else TapResult.COMPLETED }
            })
            assertEquals(r.toString(), reason, r.reason)
            assertEquals(r.toString(), 2, r.at.size)
            assertEquals(r.toString(), 1, r.bot.stats.unverified)
            assertEquals(r.toString(), 1, if (place == Place.BUY_CONFIRM) r.bot.stats.bought[COVENANT] else r.bot.stats.refreshes)
        }
    }

    @Test fun secondConfirmNotSentIsATry() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            Run(place, 1, prepare = { run ->
                run.g.tapResult = { name -> if (name == place.tap && run.g.count(name) == 2) TapResult.NOT_SENT else TapResult.COMPLETED }
            }).assertDone(3)
        }
    }

    @Test fun resultWaitCoversTheSpinnerAndALostConnection() {
        val cases = listOf("covered" to RunWaits.UNKNOWN_WAIT, "spinner" to RunWaits.CONNECTION_WAIT, "lost" to RunWaits.CONNECTION_WAIT)
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) for ((screen, limit) in cases) {
            fun run(ms: Long) = Run(place, 0, { r ->
                r.g.after(0) { cover(r, screen, true) }
                r.g.after(ms) { cover(r, screen, false) }
            })
            run(limit - 1_000).assertDone(1)
            val r = run(limit + 5_000)
            val unverified = if (place == Place.BUY_CONFIRM) StopReason.BUY_UNVERIFIED else StopReason.REFRESH_UNVERIFIED
            assertEquals(r.toString(), if (screen == "covered") unverified else StopReason.CONNECTION, r.reason)
            if (screen == "spinner") assertEquals(r.toString(), emptyList<Long>(), r.connection)
            assertEquals(r.toString(), 1, r.at.size)
            assertEquals(r.toString(), 1, r.bot.stats.unverified)
            assertTrue(r.toString(), r.waited in limit until limit + 1_500)
        }
    }

    @Test fun resultBehindACoverThenTheSpinnerIsCounted() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) {
            val r = Run(place, 0, { run ->
                cover(run, "covered", true)
                run.g.after(45_000) { cover(run, "spinner", true) }
                run.g.after(61_000) { cover(run, "covered", false) }
            })
            r.assertDone(1)
            assertTrue(r.toString(), r.bot.stats.elapsedMs(r.g.clock) > 61_000)
        }
    }

    @Test fun unknownPictureInAnOpenLossDoesNotEndIt() {
        for (place in listOf(Place.BUY, Place.REFRESH)) {
            val r = Run(place, 99, { run ->
                run.g.after(300) { cover(run, "lost", true) }
                run.g.after(3_000) { cover(run, "lost", false); cover(run, "still", true) }
                run.g.after(50_000) { cover(run, "spinner", true) }
            })
            assertEquals(r.toString(), StopReason.CONNECTION, r.reason)
            assertTrue(r.toString(), r.waited in 60_000L..63_000L)
        }
    }

    @Test fun confirmIsNotRepeatedRightAfterTheSpinner() {
        for (place in listOf(Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) for (gap in listOf(0L, 100L)) for (from in 100L..2_900L step 50) {
            val r = Run(place, 1, { run ->
                if (gap > 0) run.g.after(from - gap) {
                    val popup = run.g.popup
                    run.g.popup = null
                    run.g.after(gap) { run.g.popup = popup }
                }
                coverFor("spinner", 20_000, from)(run)
            })
            r.assertDone(2)
            assertTrue(r.toString(), r.gaps[0] < from + 100 || r.gaps[0] >= from + 20_000 + RunWaits.ANSWER_WAIT)
        }
    }

    @Test fun spinnersOneAfterAnotherDoNotKeepAButtonForEver() {
        for (place in Place.entries - Place.REFRESH_CANCEL) {
            val r = Run(place, 99, coverAgain("spinner", 1_000, 3_000))
            assertEquals(r.toString(), place.stuck, r.reason)
            assertEquals(r.toString(), emptyList<String>(), r.blindTaps)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), r.waited in 85_000L..110_000L)
        }
    }

    @Test fun firstStopUnderTheSpinnerWaitsOnlyForAConfirmedTap() {
        for (place in listOf(Place.BUY, Place.REFRESH, Place.BUY_CONFIRM, Place.REFRESH_CONFIRM)) for (ms in listOf(30_000L, Long.MAX_VALUE / 2)) {
            val r = Run(place, 0, { run ->
                coverFor("spinner", ms, 0)(run)
                run.g.after(5_000) { run.bot.stop() }
            })
            val m = "$ms $r"
            val spent = r.bot.stats.bought[COVENANT]!! + r.bot.stats.refreshes
            assertEquals(m, 1, r.at.size)
            assertEquals(m, emptyList<String>(), r.blindTaps)
            assertEquals(m, if (place.spends) 1 else 0, spent)
            assertEquals(m, if (place.spends && ms > 30_000) 1 else 0, r.bot.stats.unverified)
            assertEquals(m, if (place.spends && ms > 30_000) StopReason.CONNECTION else StopReason.USER, r.reason)
            assertTrue(m, r.waited in if (!place.spends) 5_000L..5_500L else if (ms > 30_000) 60_000L..61_000L else 30_000L..40_000L)
        }
    }

    @Test fun fingerOnTheScreenWhenTheSpinnerGoesIsWaitedFor() {
        val g = FakeGame()
        var from = 0L
        g.onSleep = { ms ->
            if (from == 0L && ms in TapPlan.TAP_DELAY_MS && g.popup != null) {
                from = g.clock.t
                g.spinner = true
                g.covered = true
                g.after(20_000) { g.covered = false }
                g.touchFrom = from + 19_000
                g.touchUntil = from + 24_000
            }
        }
        assertEquals(StopReason.MAX_REFRESHES, g.bot(Limits(maxRefreshes = 1), listOf(COVENANT)).run())
        assertTrue("$from ${g.taps}", from > 0 && g.taps.none { it.at in from until from + 25_000 })
    }

    private fun scan(screen: String, ms: Long, then: (FakeGame) -> Unit = {}): Triple<FakeGame, ShopBot, StopReason> {
        val g = FakeGame(listOf(null, null, null, null, null, MYSTIC))
        val bot = g.bot(Limits(maxRefreshes = 1), listOf(MYSTIC))
        var covered = false
        fun set(on: Boolean) {
            when (screen) {
                "covered" -> g.covered = on
                "spinner" -> { g.spinner = on; g.covered = on }
                "lost" -> { g.connTapsToClear = Int.MAX_VALUE; g.connErr = on }
                else -> { g.notShop = on; g.moving = on && screen == "moving" }
            }
            g.version++
        }
        g.onDrag = { toTop ->
            if (!toTop && !covered) {
                covered = true
                set(true)
                g.after(ms) { set(false) }
                then(g)
            }
        }
        g.onTap = { t -> if (t.name != "connection") assertFalse("${t.name} while $screen", g.covered || g.connErr || g.notShop) }
        return Triple(g, bot, bot.run())
    }

    @Test fun shopAwayDuringTheScanIsScannedAgainFromTheTop() {
        val cases = listOf("covered" to RunWaits.UNKNOWN_WAIT, "still" to RunWaits.UNKNOWN_WAIT, "moving" to RunWaits.UNKNOWN_WAIT,
            "spinner" to RunWaits.CONNECTION_WAIT, "lost" to RunWaits.CONNECTION_WAIT)
        for ((screen, limit) in cases) {
            val lost = screen == "lost" || screen == "spinner"
            val (g, bot, reason) = scan(screen, limit - 2_000)
            val names = g.taps.map { it.name }.filter { it != "connection" }
            val m = "$screen $reason $names ${bot.stats}"
            assertEquals(m, StopReason.MAX_REFRESHES, reason)
            assertEquals(m, 1, bot.stats.bought[MYSTIC])
            assertEquals(m, listOf("swipe_top", "swipe_bottom", "swipe_top", "swipe_bottom", "buy_row"), names.take(5))
            val (g2, bot2, reason2) = scan(screen, limit + 5_000)
            val m2 = "$screen $reason2 ${g2.taps.map { it.name }} ${bot2.stopArgs}"
            assertEquals(m2, if (lost) StopReason.CONNECTION else StopReason.SCREEN_CHANGED, reason2)
            if (lost) assertEquals(m2, StopReason.SCREEN_CHANGED.key, bot2.stopArgs[0])
            assertEquals(m2, 0, g2.count("buy_row"))
        }
    }

    @Test fun windowBeforeTheFirstTapIsWaitedFor() {
        val g = FakeGame(listOf(COVENANT, null, null, null, null, null))
        var shown = false
        g.onSleep = { ms ->
            if (!shown && ms in TapPlan.TAP_DELAY_MS && g.taps.isNotEmpty()) {
                shown = true
                g.popup = FakeGame.Popup.Unknown
                g.after(RunWaits.UNKNOWN_WAIT - 2_000) { g.popup = null; g.version++ }
            }
        }
        val bot = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT))
        val reason = bot.run()
        val m = "$reason ${g.taps.map { it.name }}"
        assertEquals(m, StopReason.MAX_REFRESHES, reason)
        assertEquals(m, 1, bot.stats.bought[COVENANT])
        assertFalse(m, "miss" in g.taps.map { it.name })
    }

    @Test fun stopNowWhileCoveredEndsAtOnce() {
        for (place in listOf(Place.BUY, Place.REFRESH)) for (screen in listOf("covered", "spinner")) {
            val r = Run(place, 1, { run -> cover(run, screen, true); run.g.after(1_000) { run.bot.stopNow() } })
            assertEquals(r.toString(), StopReason.USER, r.reason)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), r.waited < 1_500)
        }
    }

    @Test fun stopNowDuringConfirmOrCancelDoesNotWaitForTheConnection() {
        for (place in Place.entries.filter { it.name.endsWith("CONFIRM") || it.name.endsWith("CANCEL") }) for (screen in listOf("lost", "covered", "spinner")) {
            val r = Run(place, 1, { run -> cover(run, screen, true); run.g.after(1_000) { run.bot.stopNow() } })
            assertEquals(r.toString(), if (place == Place.BUY_CANCEL) StopReason.WRONG_ITEM_OPEN else StopReason.USER, r.reason)
            assertEquals(r.toString(), 1, r.at.size)
            assertTrue(r.toString(), r.waited < 2_000)
            assertEquals(r.toString(), if (place.spends) 1 else 0, r.bot.stats.unverified)
            assertEquals(r.toString(), if (place.spends) 1 else 0, r.bot.stats.bought[COVENANT]!! + r.bot.stats.refreshes)
        }
    }

    @Test fun shopAwayWhileTheNumbersAreReadAtStart() {
        val g = FakeGame()
        g.onGrab = { n -> if (n == 4) { g.covered = true; g.after(10_000) { g.covered = false } } }
        val bot = g.bot(Limits(maxRefreshes = 1), listOf(COVENANT))
        assertEquals(StopReason.MAX_REFRESHES, bot.run())
        assertEquals(1, bot.stats.refreshes)
    }

    private companion object {
        const val ONE_PICTURE = 0L
    }
}
