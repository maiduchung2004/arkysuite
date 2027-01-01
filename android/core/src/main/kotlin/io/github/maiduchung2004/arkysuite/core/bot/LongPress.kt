package io.github.maiduchung2004.arkysuite.core.bot

import kotlin.math.min

/** A long press sent in short pieces, so that it can end early. */
object LongPress {
    const val PIECE_MS = 200L
    const val LIFT_MS = 1L

    /** [send] puts the finger down or keeps it down for a time, and lifts it at the end of a piece that does not [stays]. The
     *  lifting piece goes out on every way out, also when [over] or [send] throws. */
    fun run(clock: Clock, durationMs: Long, over: () -> Boolean, send: (ms: Long, stays: Boolean) -> TapResult): TapResult {
        val until = clock.nowMs() + durationMs
        try {
            val first = send(min(durationMs, PIECE_MS), true)
            if (first != TapResult.COMPLETED) return first
            while (!over()) {
                val left = until - clock.nowMs()
                if (left <= 0L) break
                if (send(min(left, PIECE_MS), true) != TapResult.COMPLETED) return TapResult.CANCELLED
            }
            return TapResult.COMPLETED
        } finally {
            send(LIFT_MS, false)
        }
    }
}
