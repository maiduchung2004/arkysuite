package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent

/** Base frames (normalized 966 x 543, or WIDE baseW' x 543), or null when there is no frame right now.
 *  May throw [BotError] with TOO_SMALL / UNSUPPORTED_SCREEN / CAPTURE_STOPPED / SCREEN_OFF. */
interface FrameSource {
    fun grab(): Img?
    val geometry: Geometry?
    /** The floating panel's rect in device px while it is attached (null = none). The bot never taps inside it. */
    val panelRect: IntRect? get() = null
}

/** Device px; blocks until the gesture callback (or a timeout). */
interface Tapper {
    fun tap(x: Float, y: Float, durationMs: Long): TapResult
    fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult
}

/** Whether Epic Seven is the foreground app (accessibility window events). */
interface ForegroundGate {
    fun gameOnTop(): Boolean
    fun topPackage(): String?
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
