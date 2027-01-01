package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.forge.FakeForge
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.labyrinth.FakeLabyrinth
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthBot
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthScreen
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthSettings
import io.github.maiduchung2004.arkysuite.core.labyrinth.Scene
import io.github.maiduchung2004.arkysuite.core.labyrinth.SentTap
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

/** The spinner of the server over the screen of a tool, as [RunWaits] sees it: no tap, and a limit of its own. */
class SpinnerWaitTest {
    @Test fun thePictureIsReadAsTheSpinner() {
        assertTrue(ColorChecks.connectionLoading(SPINNER))
        assertFalse(ColorChecks.connectionLoading(Img(960, 540, 3, ByteArray(960 * 540 * 3))))
    }

    @Test fun labyrinthWaitsUnderTheSpinnerAndGoesOn() {
        val usual = FakeLabyrinth().let { it to LabyrinthBot(it.io, LabyrinthSettings(camp = false), vision = it.vision, random = Random(7)).run() }
        for (seconds in listOf(3L, 20L, 59L)) {
            val f = FakeLabyrinth()
            val from = f.clock.t + 8_000
            val until = from + seconds * 1_000
            val bot = LabyrinthBot(f.io.spinning(from, until), LabyrinthSettings(camp = false), vision = f.vision, random = Random(7))
            assertEquals(usual.second, bot.run())
            assertEquals("$seconds", emptyList<Long>(), f.taps.map { it.at }.filter { it in from + 500 until until })
            assertEquals("$seconds", usual.first.taps.size, f.taps.size)
        }
    }

    @Test fun labyrinthStopsWhenTheSpinnerStays() {
        val f = FakeLabyrinth()
        val from = f.clock.t + 8_000
        val bot = LabyrinthBot(f.io.spinning(from, Long.MAX_VALUE), LabyrinthSettings(camp = false), vision = f.vision, random = Random(7))
        assertEquals(StopReason.LABY_CONNECTION, bot.run())
        assertTrue("${f.clock.t - from}", f.clock.t - from in 60_000..62_000)
        assertTrue(f.taps.all { it.at < from + 500 })
    }

    @Test fun labyrinthSpinnerSharesTheMinuteOfTheOpenLoss() {
        val f = FakeLabyrinth(LabyrinthScreen.TEAM)
        f.entry = listOf(1_000L to Scene(LabyrinthScreen.EXPLORE, morale = 40), 2_000L to Scene(LabyrinthScreen.CONNECTION),
            20_000L to Scene(LabyrinthScreen.EXPLORE, morale = 40))
        val from = f.clock.t + 35_000
        val bot = LabyrinthBot(f.io.spinning(from, Long.MAX_VALUE), LabyrinthSettings(camp = false), vision = f.vision, random = Random(7))
        assertEquals(StopReason.LABY_CONNECTION, bot.run())
        val lostAt = f.taps.map { it.at }.zipWithNext().first { (a, b) -> b - a in 4_900..6_000 }.first
        assertTrue("${f.clock.t - lostAt}", f.clock.t - lostAt in 59_000..62_000)
        assertTrue(f.taps.all { it.at < from + 500 })
    }

    @Test fun labyrinthEndsSoonAfterTheFirstStopUnderTheSpinner() {
        val usual = FakeLabyrinth(LabyrinthScreen.TEAM)
        LabyrinthBot(usual.io, LabyrinthSettings(camp = false), vision = usual.vision, random = Random(7)).run()
        assertTrue(usual.taps.take(8).any { it.scene.compass.isNotEmpty() })
        for (tap in usual.taps.take(8)) {
            val f = FakeLabyrinth(LabyrinthScreen.TEAM)
            val from = tap.at + 200
            val bot = LabyrinthBot(f.io.spinning(from, Long.MAX_VALUE), LabyrinthSettings(camp = false), vision = f.vision, random = Random(7))
            f.onSleep = { if (f.clock.t > from + 1_000) bot.stop() }
            val m = "${tap.scene} ${f.logs.lastOrNull()}"
            assertEquals(m, StopReason.USER, bot.run())
            assertTrue("$m ${f.clock.t - from}", f.clock.t - from in 1_000..17_000)
            assertTrue(m, f.taps.last().at == tap.at)
        }
    }

    @Test fun forgeEndsAtTheFirstStopUnderTheSpinner() {
        val g = FakeForge(full = true)
        g.coverFrame = SPINNER
        val from = g.clock.t + 3_000
        val bot = IdleForgeBot(g.io.spinning(from, Long.MAX_VALUE), g.vision, ForgeSettings())
        g.onTime = { if (g.clock.t > from + 5_000) bot.stop() }
        assertEquals(StopReason.USER, bot.run())
        assertTrue("${g.clock.t - from}", g.clock.t - from in 5_000..8_000)
        assertTrue(g.times.all { it < from + 500 })
    }

    @Test fun forgeWaitsUnderTheSpinnerThenActs() {
        for (seconds in listOf(20L, 59L)) {
            val g = FakeForge(full = true)
            val until = g.clock.t + seconds * 1_000
            val bot = IdleForgeBot(g.io.spinning(0, until), g.vision, ForgeSettings())
            g.onTime = { if (g.clock.t > until + 15_000) bot.stop() }
            assertEquals(StopReason.USER, bot.run())
            assertTrue("$seconds ${g.times}", g.times.first() >= until)
            assertEquals(1, bot.stats.sold)
        }
    }

    @Test fun forgeStopsWhenTheSpinnerStays() {
        val g = FakeForge(full = true)
        val began = g.clock.t
        val bot = IdleForgeBot(g.io.spinning(0, Long.MAX_VALUE), g.vision, ForgeSettings())
        assertEquals(StopReason.FORGE_CONNECTION, bot.run())
        assertTrue("${g.clock.t - began}", g.clock.t - began in 60_000..62_000)
        assertEquals(emptyList<Long>(), g.times.toList())
    }

    /** What a game whose button never answers does wrong under a spinner that [run] is given by the time since the first tap.
     *  [run] hands out the end, the times of the taps and the time of the end. */
    private fun faults(name: String, stuck: StopReason, run: ((Long) -> Boolean, Boolean) -> Triple<StopReason, List<Long>, Long>): List<String> {
        val faults = ArrayList<String>()
        for (delay in listOf(false, true)) for (after in 100L..2_900L step 200) {
            val at = run({ it in after until after + 10_000 }, delay).second.let { at -> at.map { it - at.first() } }
            val isEarly = at.any { it in after + 200 until after + 10_000 + RunWaits.ANSWER_WAIT }
            if (isEarly || at.size != RunWaits.TAPS) faults.add("$name delay=$delay after=$after $at")
        }
        val (reason, at, end) = run({ it >= 1_000 && (it - 1_000) % 3_000 < 1_000 }, false)
        val ms = end - at.first()
        if (reason != stuck || at.size != 1 || ms !in 85_000L..110_000L) faults.add("$name one after another: $reason ${at.size} taps, $ms ms")
        return faults
    }

    @Test fun labyrinthRepeatsNoTapRightAfterTheSpinner() {
        val faults = ArrayList<String>()
        fun check(screen: LabyrinthScreen, stuck: StopReason = StopReason.LABY_STUCK, isButton: FakeLabyrinth.(SentTap) -> Boolean = { true },
                  set: FakeLabyrinth.() -> Unit = {}) =
            faults.addAll(faults(screen.id, stuck) { turns, delay ->
                val f = FakeLabyrinth().apply { frozen = setOf(screen) }.apply(set)
                fun at() = f.tapsOn(screen).filter { f.isButton(it) }.map { it.at }
                val io = f.io.spinning { t -> at().firstOrNull()?.let { turns(t - it) } == true }
                val reason = LabyrinthBot(io, LabyrinthSettings(camp = false, tapDelay = delay), vision = f.vision, random = Random(7)).run()
                Triple(reason, at(), f.clock.t)
            })
        check(LabyrinthScreen.TEAM, StopReason.LABY_ENTRY_TIMEOUT)
        check(LabyrinthScreen.AREA_SELECT)
        check(LabyrinthScreen.TUTORIAL, StopReason.LABY_STATIC) { tutorial = true }
        check(LabyrinthScreen.STORY_SKIP)
        check(LabyrinthScreen.POPUP)
        check(LabyrinthScreen.CLEAR, StopReason.LABY_CLEAR_STUCK)
        check(LabyrinthScreen.DEFEAT, StopReason.LABY_STATIC) { losses.add("free") }
        check(LabyrinthScreen.RETRY_POPUP, StopReason.LABY_STATIC) { losses.add("free") }
        check(LabyrinthScreen.TAP_CLOSE, StopReason.LABY_POPUP_STUCK) { entry = listOf(1_000L to Scene(LabyrinthScreen.TAP_CLOSE)) }
        check(LabyrinthScreen.EXPLORE, isButton = { compassTap(it) != null })
        assertEquals(emptyList<String>(), faults)
    }

    @Test fun labyrinthRepeatsNoTapRightAfterTheSpinnerOverAScreenThatGotDark() {
        for (screen in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.STORY_SKIP, LabyrinthScreen.POPUP)) {
            val f = FakeLabyrinth().apply { frozen = setOf(screen) }
            fun sinceTap(t: Long) = f.tapsOn(screen).firstOrNull()?.let { t - it.at } ?: -1
            f.change = { s, _ -> if (sinceTap(f.clock.t) in 500L..1_500L) Scene(null) else s }
            LabyrinthBot(f.io.spinning { sinceTap(it) in 1_500L until 11_500L }, LabyrinthSettings(camp = false), vision = f.vision, random = Random(7)).run()
            val at = f.tapsOn(screen).map { sinceTap(it.at) }
            assertTrue("${screen.id} $at", at.size > 1 && at[1] >= 11_500 + RunWaits.ANSWER_WAIT)
        }
    }

    @Test fun forgeRepeatsNoTapRightAfterTheSpinner() {
        val faults = ArrayList<String>()
        fun check(button: String, stuck: StopReason = StopReason.FORGE_NO_EFFECT, forge: () -> FakeForge) = faults.addAll(faults(button, stuck) { turns, delay ->
            val g = forge()
            g.ignores = { it == button }
            fun at() = g.clicks.zip(g.times).filter { it.first.second == button }.map { it.second }
            val io = g.io.spinning { t -> at().firstOrNull()?.let { turns(t - it) } == true }
            val reason = IdleForgeBot(io, g.vision, ForgeSettings(), randomDelay = delay, random = Random(7)).run()
            Triple(reason, at(), g.clock.t)
        })
        check("storage") { FakeForge(full = true) }
        check("sell_all") { FakeForge(full = true) }
        check("buy", StopReason.FORGE_UPGRADE_NO_CHANGE) { FakeForge(cards = listOf(1 to 5, 2 to 5)) }
        check("upgrade_btn") { FakeForge(cards = listOf(1 to 5)) }
        check("fever") { FakeForge(fever = "100") }
        check("mission") { FakeForge(missions = listOf(0L)) }
        check("request_card") { FakeForge(reqDone = 1) }
        check("tap_close") { FakeForge(state = "levelup") }
        assertEquals(emptyList<String>(), faults)
    }
}

/** Its two bright tips on a dark screen. */
private val SPINNER = Img(960, 540, 3, ByteArray(960 * 540 * 3).also { data ->
    for (top in listOf(233, 291)) for (y in top until top + 13) for (x in 474 until 487) data.fill(-1, (y * 960 + x) * 3, (y * 960 + x) * 3 + 3)
})

private class Spinning(val real: FrameSource, val clock: Clock, val turns: (Long) -> Boolean) : FrameSource by real {
    override fun grab(): Img? = real.grab().let { if (turns(clock.nowMs())) SPINNER else it }
}

internal fun BotIO.spinning(from: Long, until: Long) = spinning { it in from until until }

internal fun BotIO.spinning(turns: (Long) -> Boolean) = BotIO(Spinning(frames, clock, turns), tapper, gate, touch, clock, sleeper, log, diag)
