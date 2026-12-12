package io.github.maiduchung2004.arkysuite.core.geometry

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LastingTest {
    @Test
    fun oneBadFrameDoesNotCount() {
        val l = Lasting(3_000, 1_000)
        assertFalse(l.seen(0))
        assertFalse(l.seen(200))
    }

    @Test
    fun lastingProblemCountsAfterTheTime() {
        val l = Lasting(3_000, 1_000)
        var t = 0L
        while (t <= 3_000) { assertFalse(l.seen(t)); t += 200 }
        assertTrue(l.seen(3_200))
    }

    @Test
    fun gapStartsTheCountAgain() {
        val l = Lasting(3_000, 1_000)
        assertFalse(l.seen(0))
        assertFalse(l.seen(800))
        assertFalse(l.seen(2_500))      // more than 1 s after the last bad frame: counts from here
        assertFalse(l.seen(3_400))
        assertFalse(l.seen(4_300))
        assertFalse(l.seen(5_200))
        assertTrue(l.seen(5_600))
    }

    @Test
    fun resetForgetsTheProblem() {
        val l = Lasting(3_000, 1_000)
        assertFalse(l.seen(0))
        assertFalse(l.seen(900))
        assertFalse(l.seen(1_800))
        l.reset()
        assertFalse(l.seen(2_700))
        assertFalse(l.seen(3_600))
        assertFalse(l.seen(4_500))
        assertFalse(l.seen(5_400))
        assertTrue(l.seen(5_800))
    }
}
