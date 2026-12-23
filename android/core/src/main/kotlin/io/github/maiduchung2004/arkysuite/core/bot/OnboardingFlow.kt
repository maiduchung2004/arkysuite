package io.github.maiduchung2004.arkysuite.core.bot

enum class OnboardingStep { RISK, OVERLAY, A11Y, NOTIF, CAPTURE, DONE }

data class OnboardingProgress(
    val riskAccepted: Boolean,
    val overlayGranted: Boolean,
    val a11yConnected: Boolean,
    val notifDone: Boolean,
)

object OnboardingFlow {
    fun stepsForApi(sdkInt: Int, needsAccessibility: Boolean): List<OnboardingStep> = OnboardingStep.entries.filter {
        (it != OnboardingStep.NOTIF || sdkInt >= 33) && (it != OnboardingStep.A11Y || needsAccessibility)
    }

    fun isDone(step: OnboardingStep, p: OnboardingProgress): Boolean = when (step) {
        OnboardingStep.RISK -> p.riskAccepted
        OnboardingStep.OVERLAY -> p.overlayGranted
        OnboardingStep.A11Y -> p.a11yConnected
        OnboardingStep.NOTIF -> p.notifDone
        OnboardingStep.CAPTURE, OnboardingStep.DONE -> false
    }

    fun initialIndex(steps: List<OnboardingStep>, requestedStepName: String?, p: OnboardingProgress): Int {
        if (requestedStepName != null) {
            val req = steps.indexOfFirst { it.name == requestedStepName }
            if (req >= 0 && !isDone(steps[req], p)) return req
        }
        val missing = steps.indexOfFirst {
            it != OnboardingStep.CAPTURE && it != OnboardingStep.DONE && !isDone(it, p)
        }
        return if (missing < 0) steps.indexOf(OnboardingStep.CAPTURE) else missing
    }

    fun nextIndex(steps: List<OnboardingStep>, currentIndex: Int, p: OnboardingProgress): Int {
        var i = currentIndex + 1
        while (i < steps.size && steps[i] != OnboardingStep.CAPTURE && steps[i] != OnboardingStep.DONE &&
            isDone(steps[i], p)) {
            i++
        }
        return minOf(i, steps.size - 1)
    }
}
