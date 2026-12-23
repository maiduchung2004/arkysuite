package io.github.maiduchung2004.arkysuite.core.errors

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.FakeGame
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.ShopBot
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.forge.FakeForge
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class ErrorHooksTest {
    private class Run(val reason: StopReason, val args: List<String>, val logs: List<LogEvent>, val taps: Int, val endedAt: Long)

    private fun shop(error: Exception, onError: ((Throwable, FakeGame) -> Unit)?): Run {
        val g = FakeGame()
        g.onGrab = { if (it == 20) throw error }
        val limits = Limits(maxRefreshes = 2)
        val bot = if (onError == null) ShopBot(g.io, g.vision, limits, listOf(Item.COVENANT), Random(1))
        else ShopBot(g.io, g.vision, limits, listOf(Item.COVENANT), Random(1), onError = { onError(it, g) })
        val reason = bot.run()
        return Run(reason, bot.stopArgs, g.logs.toList(), g.tapperCalls, g.clock.t)
    }

    private fun forge(error: Exception, onError: ((Throwable, FakeForge) -> Unit)?): Run {
        val g = FakeForge()
        val from = g.clock.t + 3_000
        g.onTime = { if (g.clock.t >= from) throw error }
        val bot = if (onError == null) IdleForgeBot(g.io, g.vision, ForgeSettings(), Random(1))
        else IdleForgeBot(g.io, g.vision, ForgeSettings(), Random(1), onError = { onError(it, g) })
        val reason = bot.run()
        return Run(reason, bot.stopArgs, g.logs.toList(), bot.gestures, g.clock.t)
    }

    private fun assertSameRun(a: Run, b: Run) {
        assertEquals(a.reason, b.reason)
        assertEquals(a.args, b.args)
        assertEquals(a.logs.map { it.key to it.args }, b.logs.map { it.key to it.args })
        assertEquals(a.taps, b.taps)
        assertEquals(a.endedAt, b.endedAt)
    }

    @Test
    fun unexpectedErrorIsPassedOnceAfterTheLogAndChangesNothing() {
        val error = IllegalStateException("boom")
        val passed = mutableListOf<Throwable>()

        val shop = shop(error) { e, g ->
            passed.add(e)
            assertEquals(StopReason.UNEXPECTED.key, g.logs.last().key)
            throw OutOfMemoryError()
        }
        assertEquals(StopReason.UNEXPECTED, shop.reason)
        assertSameRun(shop(error, null), shop)

        val forge = forge(error) { e, g ->
            passed.add(e)
            assertEquals(StopReason.UNEXPECTED.key, g.logs.last().key)
            throw OutOfMemoryError()
        }
        assertEquals(StopReason.UNEXPECTED, forge.reason)
        assertSameRun(forge(error, null), forge)

        assertEquals(2, passed.size)
        assertTrue(passed.all { it === error })
    }

    @Test
    fun intendedStopsAreNotPassed() {
        val stop = BotError(StopReason.UNEXPECTED)
        val passed = mutableListOf<Throwable>()
        assertEquals(StopReason.UNEXPECTED, shop(stop) { e, _ -> passed.add(e) }.reason)
        assertEquals(StopReason.UNEXPECTED, forge(stop) { e, _ -> passed.add(e) }.reason)
        assertTrue(passed.isEmpty())
    }
}
