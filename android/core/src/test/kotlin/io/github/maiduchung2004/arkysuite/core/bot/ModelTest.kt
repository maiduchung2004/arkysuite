package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class ModelTest {
    @Test fun accessibilityNeedsLiveService() {
        assertEquals(AccessibilityState.CONNECTED, AccessibilityState.resolve(true) { error("unexpected settings read") })
        assertEquals(AccessibilityState.DISCONNECTED, AccessibilityState.resolve(false) { true })
        assertEquals(AccessibilityState.OFF, AccessibilityState.resolve(false) { false })
        assertEquals(AccessibilityState.UNKNOWN, AccessibilityState.resolve(false) { null })
    }

    @Test fun overlayStartTrackerDeliversMatchingOutcomeOnce() {
        val tracker = OverlayStartTracker()
        val seen = mutableListOf<Pair<Long, OverlayStartOutcome>>()
        val r1 = tracker.nextRequest()
        val r2 = tracker.nextRequest()
        assertTrue(r1 > 0L && r2 > r1)

        tracker.report(0L, OverlayStartOutcome.OPENED)
        assertNull(tracker.takeOutcome(0L))

        tracker.setListener { id, out -> seen.add(id to out) }
        tracker.report(r1, OverlayStartOutcome.OPENED)
        tracker.report(r2, OverlayStartOutcome.FAILED)
        assertEquals(listOf(r1 to OverlayStartOutcome.OPENED, r2 to OverlayStartOutcome.FAILED), seen)

        tracker.setListener(null)
        val r3 = tracker.nextRequest()
        tracker.report(r3, OverlayStartOutcome.OPENED)
        assertNull(tracker.takeOutcome(r2))
        assertEquals(OverlayStartOutcome.OPENED, tracker.takeOutcome(r3))
        assertNull(tracker.takeOutcome(r3))
    }

    private fun stats(clock: FakeClock, refreshes: Int = 0, elapsedMs: Long = 0, skystone: Long? = null) = Stats().also {
        it.refreshes = refreshes
        it.skystone = skystone
        it.startMs = clock.nowMs() - elapsedMs
    }

    private fun close(a: Double?, b: Double) = a != null && abs(a - b) < 0.5

    @Test fun runEstimate() {
        val c = FakeClock()
        var (f, eta, total) = RunEstimate.of(stats(c, 4, 40_000), Limits(maxRefreshes = 10), c)
        assertTrue(close(f!! * 100, 40.0) && close(eta!! / 1000.0, 60.0) && total == 10)
        RunEstimate.of(stats(c, 0, 5_000, skystone = 9), Limits(maxRefreshes = 10), c).let { (f2, e2, t2) ->
            assertEquals(3, t2); assertEquals(0.0, f2!!, 0.0); assertNull(e2)
        }
        RunEstimate.of(stats(c, 2, 20_000, skystone = 15), Limits(), c).let { (_, e2, t2) ->
            assertEquals(7, t2); assertTrue(close(e2!! / 1000.0, 50.0))
        }
        RunEstimate.of(stats(c, 3, 30_000), Limits(), c).let { assertEquals(Triple(null, null, null), it) }
        RunEstimate.of(stats(c, 0, 1_000, skystone = 2), Limits(), c).let { (f2, _, t2) ->
            assertEquals(0, t2); assertEquals(1.0, f2!!, 0.0)
        }
        RunEstimate.of(stats(c, 1, 10_000), Limits(skystoneBudget = 9), c).let { (_, _, t2) -> assertEquals(3, t2) }
    }

    @Test fun runEstimateTimeCap() {
        val c = FakeClock()
        RunEstimate.of(stats(c, 50, 300_000), Limits(maxRefreshes = 1000, maxMinutes = 10), c).let { (f, e, t) ->
            assertTrue(close(f!! * 100, 50.0)); assertTrue(close(e!! / 1000.0, 300.0)); assertEquals(1000, t)
        }
        RunEstimate.of(stats(c, 8, 80_000), Limits(maxRefreshes = 10, maxMinutes = 10), c).let { (f, e, t) ->
            assertTrue(close(f!! * 100, 80.0)); assertTrue(close(e!! / 1000.0, 20.0)); assertEquals(10, t)
        }
        RunEstimate.of(stats(c, 0, 120_000), Limits(maxMinutes = 10), c).let { (f, e, t) ->
            assertTrue(close(f!! * 100, 20.0)); assertTrue(close(e!! / 1000.0, 480.0)); assertNull(t)
        }
        RunEstimate.of(stats(c, 3, 700_000), Limits(maxMinutes = 10), c).let { (f, e, _) ->
            assertEquals(1.0, f!!, 0.0); assertEquals(0L, e)
        }
        RunEstimate.of(stats(c, 0, 400_000).also { it.endMs = it.startMs + 120_000 }, Limits(maxMinutes = 10), c)
            .let { (f, e, _) -> assertTrue(close(f!! * 100, 20.0)); assertTrue(close(e!! / 1000.0, 480.0)) }
        RunEstimate.of(stats(c, 3, 30_000), Limits(maxMinutes = 0), c).let { assertEquals(Triple(null, null, null), it) }
    }

    @Test fun refreshCap() {
        assertEquals(0, Limits().refreshCap); assertFalse(Limits().hasRefreshLimit)
        assertEquals(50, Limits(maxRefreshes = 50).refreshCap)
        assertEquals(3, Limits(skystoneBudget = 9).refreshCap)
        assertEquals(3, Limits(maxRefreshes = 50, skystoneBudget = 10).refreshCap)
        assertEquals(5, Limits(maxRefreshes = 5, skystoneBudget = 300).refreshCap)
        assertEquals(0, Limits(skystoneBudget = 2).refreshCap); assertTrue(Limits(skystoneBudget = 2).hasRefreshLimit)
        assertEquals(50, Settings().limits.refreshCap)
        assertEquals(Item.entries.toSet(), Settings().targets)
    }

    @Test fun gamePackages() {
        val d = DEFAULT_GAME_PACKAGES
        assertTrue(GamePackages.matches("com.stove.epic7.google", d))
        assertTrue(GamePackages.matches("com.stove.epic7.onestore", d))
        assertTrue(GamePackages.matches("com.smilegate.epicseven.stove", d))
        assertFalse(GamePackages.matches("com.android.systemui", d))
        assertFalse(GamePackages.matches("com.miui.home", d))
        assertFalse(GamePackages.matches(null, d))
        assertFalse(GamePackages.matches("com.stove.EPIC7.google", d))
        assertTrue(GamePackages.matches("a.b", listOf("a.b")))
        assertFalse(GamePackages.matches("a.bc", listOf("a.b")))
        assertTrue(GamePackages.matches("a.bc", listOf("", "a.b*")))
        assertFalse(GamePackages.matches("x", listOf("", "  ")))
        assertEquals(listOf("*epic7*", "x.y"), GamePackages.parse(" *epic7*\n\n x.y \n"))
    }

    @Test fun statsSnapshotAndNumbers() {
        val s = Stats()
        s.bought[Item.MYSTIC] = 2; s.gold = 5; s.refreshes = 3
        val c = s.snapshot()
        s.bought[Item.MYSTIC] = 9
        assertEquals(2, c.bought[Item.MYSTIC]); assertEquals(3, c.refreshes); assertEquals(5L, c.gold)
        assertEquals("35,382", ShopBot.num(35_382)); assertEquals("?", ShopBot.num(null))
        assertEquals("138,191,818", ShopBot.num(138_191_818))
        assertEquals(Item.FRIENDSHIP, Item.ofKey("friendship"))
        assertEquals(listOf(Item.COVENANT, Item.MYSTIC, Item.FRIENDSHIP), Item.entries.toList())
    }
}
