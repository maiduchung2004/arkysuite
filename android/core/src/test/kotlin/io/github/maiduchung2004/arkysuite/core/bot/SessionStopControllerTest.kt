package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionStopControllerTest {
    @Test fun stopDoubleTapGuardAndTwoStepStop() {
        val c = SessionStopController()
        assertEquals(StopAction.NONE, c.onUserStop(1000L))

        c.onSessionStart()
        assertEquals(StopAction.GRACEFUL, c.onUserStop(1000L))
        assertTrue(c.userStopped)
        assertEquals(StopAction.NONE, c.onUserStop(1000L + STOP_DOUBLE_TAP_MS - 1L))
        assertEquals(StopAction.STOP_NOW, c.onUserStop(1000L + STOP_DOUBLE_TAP_MS))
        assertTrue(c.stopNowRequested)
        assertEquals(StopAction.NONE, c.onUserStop(5000L))

        assertTrue(c.onSessionEnd())
        assertFalse(c.userStopped)
        assertEquals(StopAction.NONE, c.onUserStop(6000L))
    }

    @Test fun resolveFinalStopOverridesOnlyGenericUserStop() {
        val overridden = SessionStopController.resolveFinalStop(
            StopReason.USER, listOf("ignored"), StopReason.A11Y_DISCONNECTED
        )
        assertEquals(StopReason.A11Y_DISCONNECTED, overridden.reason)
        assertEquals(emptyList<String>(), overridden.args)
        assertTrue(overridden.overriddenByExternal)

        val preserved = SessionStopController.resolveFinalStop(
            StopReason.BUY_UNVERIFIED, listOf("Covenant"), StopReason.A11Y_DISCONNECTED
        )
        assertEquals(StopReason.BUY_UNVERIFIED, preserved.reason)
        assertEquals(listOf("Covenant"), preserved.args)
        assertFalse(preserved.overriddenByExternal)
    }

    @Test fun shouldAnnounceEndMatchesUserStopRules() {
        assertFalse(SessionStopController.shouldAnnounceEnd(StopReason.USER, userStopped = true))
        assertFalse(SessionStopController.shouldAnnounceEnd(StopReason.MAX_REFRESHES, userStopped = true))
        assertTrue(SessionStopController.shouldAnnounceEnd(StopReason.MAX_REFRESHES, userStopped = false))
        assertTrue(SessionStopController.shouldAnnounceEnd(StopReason.BUY_UNVERIFIED, userStopped = true))
        assertTrue(SessionStopController.shouldAnnounceEnd(StopReason.A11Y_DISCONNECTED, userStopped = false))
        assertFalse(SessionStopController.shouldAnnounceEnd(StopReason.LABY_LOST_LEFT, userStopped = false))
        assertTrue(SessionStopController.shouldAnnounceEnd(StopReason.LABY_LOST_TWICE, userStopped = false))
        assertTrue(SessionStopController.shouldAnnounceEnd(StopReason.LABY_DONE, userStopped = false))
    }

    @Test fun noLimitConfirmGateEnforcesWindowAndReset() {
        val g = NoLimitConfirmGate()
        assertEquals(NoLimitAction.ASK_AGAIN, g.onTap(1000L))
        assertEquals(NoLimitAction.IGNORED, g.onTap(1000L + STOP_DOUBLE_TAP_MS - 1L))
        assertEquals(NoLimitAction.CONFIRMED, g.onTap(1000L + STOP_DOUBLE_TAP_MS))

        assertEquals(NoLimitAction.ASK_AGAIN, g.onTap(2000L))
        assertEquals(NoLimitAction.ASK_AGAIN, g.onTap(2000L + NO_LIMIT_CONFIRM_MS + 1L))
        g.reset()
        assertEquals(NoLimitAction.ASK_AGAIN, g.onTap(2000L + NO_LIMIT_CONFIRM_MS + 1000L))
    }
}
