package io.github.maiduchung2004.arkysuite.core.bot

enum class RunResult {
    DONE, STOPPED, FAILED;

    companion object {
        fun of(reason: StopReason?): RunResult = when {
            reason == null || reason == StopReason.USER || reason == StopReason.LABY_LOST_LEFT -> STOPPED
            reason.isError -> FAILED
            else -> DONE
        }
    }
}
