package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent

interface FrameSource {
    fun grab(): Img?

    fun peek(): Img? = grab()
    val geometry: Geometry?

    /** Why there is no picture, for the log. */
    val problem: String? get() = null
    val panelRect: IntRect? get() = null
}

interface Tapper {
    fun tap(x: Float, y: Float, durationMs: Long): TapResult
    fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult

    /** One finger down for [durationMs] or until [over], see [LongPress]. A tapper that cannot do it sends nothing. */
    fun hold(x: Float, y: Float, durationMs: Long, over: () -> Boolean): TapResult = TapResult.NOT_SENT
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

enum class OverlayStartOutcome { OPENED, FAILED }

class OverlayStartTracker {
    private var nextId = 1L
    private var lastReq = 0L
    private var lastOutcome: OverlayStartOutcome? = null
    private var listener: ((Long, OverlayStartOutcome) -> Unit)? = null

    @Synchronized fun nextRequest(): Long = nextId++

    @Synchronized fun setListener(cb: ((Long, OverlayStartOutcome) -> Unit)?) {
        listener = cb
    }

    fun report(reqId: Long, outcome: OverlayStartOutcome) {
        if (reqId == 0L) return
        val cb = synchronized(this) {
            val current = listener
            if (current == null) {
                lastReq = reqId
                lastOutcome = outcome
                null
            } else {
                if (lastReq == reqId) {
                    lastReq = 0L
                    lastOutcome = null
                }
                current
            }
        }
        cb?.invoke(reqId, outcome)
    }

    @Synchronized fun takeOutcome(reqId: Long): OverlayStartOutcome? {
        if (reqId == 0L || reqId != lastReq) return null
        val out = lastOutcome
        lastReq = 0L
        lastOutcome = null
        return out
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

/** Nothing that goes wrong while the text is made may reach the run; a stop does. Never takes a picture or reads a screen anew. */
fun BotLog.trace(clock: Clock, text: () -> String) {
    val line = try {
        text()
    } catch (e: Throwable) {
        if (e is StopRequested || e is BotError || e is InterruptedException) throw e
        "trace failed: ${e.javaClass.simpleName}"
    }
    log(LogEvent("trace", listOf(line), Level.TRACE, clock.wallMs()))
}

interface DiagSink {
    fun remember(img: Img)
    fun save(img: Img?, tag: String): String?
    fun keep(img: Img, tag: String) { save(img, tag) }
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
