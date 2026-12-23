package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OnboardingFlowTest {
    @Test fun stepsForApiIncludesNotificationsOnlyFromApi33() {
        assertFalse(OnboardingStep.NOTIF in OnboardingFlow.stepsForApi(32, needsAccessibility = true))
        assertTrue(OnboardingStep.NOTIF in OnboardingFlow.stepsForApi(33, needsAccessibility = true))
    }

    @Test fun aToolThatNeverTapsIsNotAskedForAccessibility() {
        val steps = OnboardingFlow.stepsForApi(33, needsAccessibility = false)
        assertEquals(OnboardingStep.entries - OnboardingStep.A11Y, steps)
        val p = OnboardingProgress(riskAccepted = true, overlayGranted = true, a11yConnected = false, notifDone = true)
        assertEquals(steps.indexOf(OnboardingStep.CAPTURE), OnboardingFlow.initialIndex(steps, null, p))
        assertEquals(steps.indexOf(OnboardingStep.CAPTURE), OnboardingFlow.initialIndex(steps, "A11Y", p))
    }

    @Test fun initialIndexHonorsMissingRequestAndNeverSkipsDisconnectedA11y() {
        val steps = OnboardingFlow.stepsForApi(33, needsAccessibility = true)
        val allButA11y = OnboardingProgress(riskAccepted = true, overlayGranted = true, a11yConnected = false, notifDone = true)
        assertEquals(steps.indexOf(OnboardingStep.A11Y), OnboardingFlow.initialIndex(steps, null, allButA11y))
        assertEquals(steps.indexOf(OnboardingStep.A11Y), OnboardingFlow.initialIndex(steps, "RISK", allButA11y))

        val missingOverlay = OnboardingProgress(riskAccepted = true, overlayGranted = false, a11yConnected = false, notifDone = false)
        assertEquals(steps.indexOf(OnboardingStep.A11Y), OnboardingFlow.initialIndex(steps, "A11Y", missingOverlay))

        val allDone = OnboardingProgress(riskAccepted = true, overlayGranted = true, a11yConnected = true, notifDone = true)
        assertEquals(steps.indexOf(OnboardingStep.CAPTURE), OnboardingFlow.initialIndex(steps, "OVERLAY", allDone))
    }

    @Test fun nextIndexSkipsDoneStepsButStopsAtCaptureAndDone() {
        val steps = OnboardingFlow.stepsForApi(33, needsAccessibility = true)
        val p = OnboardingProgress(riskAccepted = true, overlayGranted = true, a11yConnected = true, notifDone = true)
        assertEquals(steps.indexOf(OnboardingStep.CAPTURE), OnboardingFlow.nextIndex(steps, 0, p))
        assertEquals(steps.indexOf(OnboardingStep.DONE), OnboardingFlow.nextIndex(steps, steps.indexOf(OnboardingStep.CAPTURE), p))
        assertEquals(steps.indexOf(OnboardingStep.DONE), OnboardingFlow.nextIndex(steps, steps.indexOf(OnboardingStep.DONE), p))
    }
}
