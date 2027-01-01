package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class LongPressTest {
    private val clock = FakeClock()
    private val pieces = ArrayList<Pair<Long, Boolean>>()

    private fun run(durationMs: Long, over: () -> Boolean = { false }, answer: (Int) -> TapResult = { TapResult.COMPLETED }): TapResult =
        LongPress.run(clock, durationMs, over) { ms, stays ->
            pieces.add(ms to stays)
            clock.t += ms
            answer(pieces.size)
        }

    /** Every piece but the last one keeps the finger down. */
    private fun assertLifted(staying: Int) =
        assertEquals(List(staying) { true } + false, pieces.map { it.second })

    @Test fun lastsAsLongAsAsked() {
        assertEquals(TapResult.COMPLETED, run(500L))
        assertEquals(listOf(200L to true, 200L to true, 100L to true, LongPress.LIFT_MS to false), pieces)
    }

    @Test fun looksBetweenThePiecesCountAsTimeDown() {
        assertEquals(TapResult.COMPLETED, run(500L, over = { clock.t += 200L; false }))
        assertLifted(2)
    }

    @Test fun liftsWhenOver() {
        assertEquals(TapResult.COMPLETED, run(3_500L, over = { pieces.size == 2 }))
        assertLifted(2)
    }

    @Test fun liftsWhenTheLookThrows() {
        assertThrows(BotError::class.java) { run(3_500L, over = { throw BotError(StopReason.CAPTURE_STOPPED) }) }
        assertLifted(1)
    }

    @Test fun liftsWhenSendingThrows() {
        assertThrows(InterruptedException::class.java) {
            run(3_500L) { if (it == 2) throw InterruptedException() else TapResult.COMPLETED }
        }
        assertLifted(2)
    }

    @Test fun liftsAfterAPieceThatFailed() {
        for (failed in listOf(TapResult.CANCELLED, TapResult.NOT_SENT)) {
            pieces.clear()
            assertEquals(TapResult.CANCELLED, run(3_500L) { if (it == 3) failed else TapResult.COMPLETED })
            assertLifted(3)
            pieces.clear()
            assertEquals(failed, run(3_500L) { failed })
            assertLifted(1)
        }
    }
}
