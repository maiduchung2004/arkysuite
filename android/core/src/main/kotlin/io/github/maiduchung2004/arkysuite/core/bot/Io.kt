package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent

/** Base frames (normalized ShopLayout.PC_W x PC_H, or WIDE baseW' x PC_H), or null when there is no frame right now.
 *  May throw [BotError] with TOO_SMALL / UNSUPPORTED_SCREEN / CAPTURE_STOPPED / SCREEN_OFF. */
interface FrameSource {
    fun grab(): Img?

    /** A frame for a look while the gate is shut (IdleForgeBot.waitForGame): null, with nothing counted or thrown,
     *  while the display is portrait (the game is surely not in front; a grab would count towards the relock
     *  timeout and stop the run). Otherwise [grab]. */
    fun peek(): Img? = grab()
    val geometry: Geometry?
    /** The floating panel's rect in device px while it is attached (null = none). The bot never taps inside it. */
    val panelRect: IntRect? get() = null
}

/** Device px; blocks until the gesture callback (or a timeout). */
interface Tapper {
    fun tap(x: Float, y: Float, durationMs: Long): TapResult
    fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult

    /** A straight 2-D drag from (x0, y0) to (x1, y1) lasting [durationMs] (Idle Forge scrolls its Upgrade cards
     *  sideways). Implementations should end with the finger still for the last part of the gesture, so the list
     *  does not fling (forge.py drag_h holds 0.15 s before release). The default body keeps older implementers
     *  compiling: a vertical swipe goes through [drag], anything else is [TapResult.NOT_SENT] (never delivered). */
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

/** Whether Epic Seven is the foreground app (accessibility window events). */
interface ForegroundGate {
    fun gameOnTop(): Boolean

    /** What is in front, for the log; [NO_SIGNAL] when the service runs but has seen no window yet. */
    fun topPackage(): String?

    fun requireService(): String? {
        val top = topPackage()
        if (top == NO_SERVICE) throw BotError(StopReason.A11Y_DISCONNECTED)
        return top
    }

    /**
     * While the gate is shut by a window that covers the whole screen and is known to send a late window-state event
     * after the game came back (the home screen, one of our own screens): a token for that last event, else null.
     * Only then may the frames reopen the gate ([confirmGame]): if that window really were in front, the game could
     * not be in the frame.
     */
    fun staleToken(): Long? = null

    /** The frames showed the game while [staleToken] stayed [token]: open the gate until the next window event.
     *  False when a newer window event came meanwhile; nothing changes then. */
    fun confirmGame(token: Long): Boolean = false

    /** The last window-state events (time, package, class, tracked or ignored), for the run log. */
    fun recentEvents(): List<String> = emptyList()

    companion object {
        const val NO_SERVICE = "@hint_a11y_disconnected"
        /** topPackage() while the accessibility service is connected but no window-state event came yet (e.g. just
         *  after the app was reinstalled): the gate stays shut until the game window opens again. It is a string
         *  resource name that :app resolves (Strings.byKey), so the log tells the user what to do. */
        const val NO_SIGNAL = "@hint_no_signal_from_game"
    }
}

/** The user's own touches on the screen (replaces the PC real-mouse watch). Times in the [Clock.nowMs] timebase. */
interface TouchWatch {
    fun active(): Boolean
    fun lastUserTouchMs(): Long?
}

/** nowMs = monotonic, wallMs = wall clock (log timestamps). */
interface Clock {
    fun nowMs(): Long
    fun wallMs(): Long
}

/** The fake in tests advances the fake clock. */
interface Sleeper {
    fun sleep(ms: Long)
}

interface BotLog {
    fun log(e: LogEvent)
}

/** Diagnostic frames, kept only near an error (SPEC 5.7). Nothing is written to disk during a normal run: :app keeps
 *  the recent frames as compressed JPEG bytes in an in-memory ring and writes them under filesDir/diag/run_<id>/ only
 *  when [dumpRecent] is called. Old run folders are pruned. */
interface DiagSink {
    /** Adds the frame to the in-memory ring (at most one every RECENT_EVERY ms, ring of RECENT_FRAMES). */
    fun remember(img: Img)
    /** Adds a tagged frame to the ring and returns the path it will have once the ring is dumped (shown in
     *  messages; the bot calls [dumpRecent] before such a message is shown, so the path exists by then). */
    fun save(img: Img?, tag: String): String?
    /** Writes the ring, tagged frames included, to diag/run_<id>/. The bot calls it when a run stops on an error. */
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

/** Real clock for :app (monotonic nowMs from System.nanoTime). */
object MonotonicClock : Clock {
    override fun nowMs(): Long = System.nanoTime() / 1_000_000
    override fun wallMs(): Long = System.currentTimeMillis()
}
