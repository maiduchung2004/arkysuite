package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class DraftEndsTest {
    private val crash = IllegalStateException("broken")

    @Test fun whoAskedForTheEndDecides() {
        for (asked in listOf(StopReason.USER, StopReason.SCREEN_OFF, StopReason.CAPTURE_STOPPED)) {
            for (failure in listOf(null, crash, StopRequested(), BotError(StopReason.TOO_SMALL))) {
                assertEquals(DraftEnd(asked, false), DraftEnds.of(asked, failure, DraftEnd(StopReason.UNEXPECTED, true, crash)))
            }
        }
    }

    @Test fun theScreenEndsTheToolWithoutAnError() {
        for (reason in listOf(StopReason.SCREEN_OFF, StopReason.CAPTURE_STOPPED)) {
            val end = DraftEnds.of(null, BotError(reason), null)
            assertEquals(reason, end.reason)
            assertFalse(end.isError)
        }
    }

    @Test fun aFailureIsAnError() {
        val end = DraftEnds.of(null, crash, DraftEnd(StopReason.USER, false))
        assertEquals(DraftEnd(StopReason.UNEXPECTED, true, crash), end)
        assertEquals(Phrase("err_unexpected", listOf(crash.toString())), end.words)
        assertEquals(DraftEnd(StopReason.USER, false), DraftEnds.of(null, null, null))
        assertEquals(Phrase("stop_user"), DraftEnds.of(null, null, null).words)
        val watched = DraftEnd(StopReason.UNEXPECTED, true, crash)
        assertEquals(watched, DraftEnds.of(null, null, watched))
    }

    @Test fun aScreenBelowTheBaseSizeCannotBeRead() {
        for ((w, h) in listOf(960 to 540, 540 to 960, 2400 to 1080)) DraftEnds.requireReadable(ScreenSize(w, h))
        for ((w, h) in listOf(959 to 540, 960 to 539, 539 to 960, 800 to 480)) {
            val error = assertFailsWith<BotError> { DraftEnds.requireReadable(ScreenSize(w, h)) }
            val end = DraftEnds.of(null, error, null)
            assertTrue(end.isError)
            assertEquals(Phrase("err_too_small", listOf("${maxOf(w, h)}")), end.words)
        }
    }
}
