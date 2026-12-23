package io.github.maiduchung2004.arkysuite.core.bot

const val STOP_DOUBLE_TAP_MS = 700L
const val NO_LIMIT_CONFIRM_MS = 10_000L

enum class StopAction { NONE, GRACEFUL, STOP_NOW }

enum class NoLimitAction { ASK_AGAIN, IGNORED, CONFIRMED }

data class FinalStop(val reason: StopReason, val args: List<String>, val overriddenByExternal: Boolean)

class SessionStopController {
    @Volatile var userStopped = false
        private set

    @Volatile var stopNowRequested = false
        private set

    private var firstStopAt = 0L
    @Volatile private var active = false
    @Volatile private var stopping = false

    fun onSessionStart() {
        userStopped = false
        stopNowRequested = false
        firstStopAt = 0L
        active = true
        stopping = false
    }

    fun onUserStop(nowMs: Long): StopAction {
        if (!active) return StopAction.NONE
        if (!stopping) {
            stopping = true
            userStopped = true
            firstStopAt = nowMs
            return StopAction.GRACEFUL
        }
        if (!stopNowRequested && nowMs - firstStopAt >= STOP_DOUBLE_TAP_MS) {
            stopNowRequested = true
            return StopAction.STOP_NOW
        }
        return StopAction.NONE
    }

    fun onImmediateStop() {
        if (!active) return
        stopping = true
        stopNowRequested = true
    }

    fun onSessionEnd(): Boolean {
        val wasUserStopped = userStopped
        active = false
        stopping = false
        stopNowRequested = false
        userStopped = false
        firstStopAt = 0L
        return wasUserStopped
    }

    companion object {
        fun resolveFinalStop(botReason: StopReason, botArgs: List<String>, externalReason: StopReason?): FinalStop =
            if (externalReason != null && botReason == StopReason.USER) {
                FinalStop(externalReason, emptyList(), true)
            } else {
                FinalStop(botReason, botArgs, false)
            }

        fun shouldAnnounceEnd(reason: StopReason, userStopped: Boolean): Boolean =
            reason != StopReason.USER && reason != StopReason.LABY_LOST_LEFT && (reason.isError || !userStopped)
    }
}

class NoLimitConfirmGate {
    private var askedAt = 0L

    fun reset() {
        askedAt = 0L
    }

    fun onTap(nowMs: Long): NoLimitAction {
        val since = nowMs - askedAt
        if (askedAt == 0L || since > NO_LIMIT_CONFIRM_MS) {
            askedAt = nowMs
            return NoLimitAction.ASK_AGAIN
        }
        if (since < STOP_DOUBLE_TAP_MS) return NoLimitAction.IGNORED
        askedAt = 0L
        return NoLimitAction.CONFIRMED
    }
}
