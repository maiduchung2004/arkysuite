package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Test
import kotlin.test.assertEquals

class RunResultTest {
    @Test fun userStopAndUnknownReasonReadStopped() {
        assertEquals(RunResult.STOPPED, RunResult.of(StopReason.USER))
        assertEquals(RunResult.STOPPED, RunResult.of(null))
    }

    @Test fun everyErrorReadsFailedAndEveryOtherEndReadsDone() {
        for (r in StopReason.entries - StopReason.USER - StopReason.LABY_LOST_LEFT) {
            assertEquals(if (r.isError) RunResult.FAILED else RunResult.DONE, RunResult.of(r), r.name)
        }
    }

    @Test fun labyrinthLeftAfterTheFreeRetryReadsStopped() {
        assertEquals(RunResult.STOPPED, RunResult.of(StopReason.LABY_LOST_LEFT))
        assertEquals(RunResult.DONE, RunResult.of(StopReason.LABY_DONE))
        assertEquals(RunResult.FAILED, RunResult.of(StopReason.LABY_LOST_TWICE))
    }
}
