package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent

interface FrameSource {
    fun grab(): Img?

    fun peek(): Img? = grab()
    val geometry: Geometry?
    val panelRect: IntRect? get() = null
}

interface Tapper {
    fun tap(x: Float, y: Float, durationMs: Long): TapResult
    fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult

    fun swipe(x0: Float, y0: Float, x1: Float, y1: Float, durationMs: Long): TapResult =
        if (x0 == x1) drag(x0, y0, y1, durationMs) else TapResult.NOT_SENT
}

enum class AccessibilityState {
    CONNECTED, OFF, DISCONNECTED, UNKNOWN;

    companion object {
        fun resolve(connected: Boolean, enabled: () -> Boolean?): AccessibilityState {
            if (connected) return CONNECTED
            return when (enabled()) {
                true -> DISCONNECTED
                false -> OFF
                null -> UNKNOWN
            }
        }
    }
}

interface ForegroundGate {
    fun gameOnTop(): Boolean

    fun topPackage(): String?

    fun requireService(): String? {
        val top = topPackage()
        if (top == NO_SERVICE) throw BotError(StopReason.A11Y_DISCONNECTED)
        return top
    }

    fun staleToken(): Long? = null

    fun confirmGame(token: Long): Boolean = false

    fun recentEvents(): List<String> = emptyList()

    companion object {
        const val NO_SERVICE = "@hint_a11y_disconnected"
        const val NO_SIGNAL = "@hint_no_signal_from_game"
    }
}

interface TouchWatch {
    fun active(): Boolean
    fun lastUserTouchMs(): Long?
}

interface Clock {
    fun nowMs(): Long
    fun wallMs(): Long
}

interface Sleeper {
    fun sleep(ms: Long)
}

interface BotLog {
    fun log(e: LogEvent)
}

interface DiagSink {
    fun remember(img: Img)
    fun save(img: Img?, tag: String): String?
    fun dumpRecent(tag: String)
}

class BotIO(
    val frames: FrameSource,
    val tapper: Tapper,
    val gate: ForegroundGate,
    val touch: TouchWatch,
    val clock: Clock,
    val sleeper: Sleeper,
    val log: BotLog,
    val diag: DiagSink,
)

object MonotonicClock : Clock {
    override fun nowMs(): Long = System.nanoTime() / 1_000_000
    override fun wallMs(): Long = System.currentTimeMillis()
}
