package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Test
import kotlin.test.assertEquals

class RunResultTest {
    @Test fun userStopAndUnknownReasonReadStopped() {
        assertEquals(RunResult.STOPPED, RunResult.of(StopReason.USER))
        assertEquals(RunResult.STOPPED, RunResult.of(null))
    }

    @Test fun everyErrorReadsFailedAndEveryOtherEndReadsDone() {
        for (r in StopReason.entries - StopReason.USER) {
            assertEquals(if (r.isError) RunResult.FAILED else RunResult.DONE, RunResult.of(r), r.name)
        }
    }
}
