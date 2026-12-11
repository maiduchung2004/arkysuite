package io.github.maiduchung2004.arkysuite

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Context
import android.graphics.Path
import android.os.Handler
import android.os.Looper
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/** The gate is open only while a game package (settings "game_packages", globs with '*') is in front (SPEC 5.2). */
object A11yForegroundGate : ForegroundGate {
    @Volatile private var patterns: List<String> = emptyList()

    fun reload(ctx: Context) {
        val s = Prefs.load(ctx)
        val extra = if (BuildConfig.DEBUG) Prefs.debugTestPackages(ctx) + Prefs.DEBUG_GAME_PACKAGE else emptyList()
        patterns = s.gamePackages + extra
    }

    override fun gameOnTop(): Boolean =
        TapService.current() != null && GamePackages.matches(TapService.topPackage, patterns)

    override fun topPackage(): String? {
        val pkg = TapService.topPackage ?: return "none (service=${TapService.current() != null})"
        val cls = TapService.topClass
        return if (cls.isNullOrBlank()) pkg else "$pkg ($cls)"
    }
}

/** Time windows of our own gestures, so PanelTouchWatch does not count them as the user's touches (SPEC 5.2 step 5).
 *  Times use MonotonicClock.nowMs (the bot's Clock). */
object GestureWindows {
    private const val MAX = 16
    private val starts = LongArray(MAX)
    private val ends = LongArray(MAX)
    private var n = 0
    private var openStart = -1L

    @Synchronized fun begin(now: Long) { openStart = now }

    @Synchronized fun end(start: Long, endInclusive: Long) {
        openStart = -1L
        val i = n % MAX
        starts[i] = start; ends[i] = endInclusive; n++
    }

    @Synchronized fun contains(t: Long): Boolean {
        if (openStart >= 0 && t >= openStart) return true
        for (i in 0 until minOf(n, MAX)) if (t in starts[i]..ends[i]) return true
        return false
    }
}

/** dispatchGesture taps (SPEC 5.2). Blocks the bot thread until the callback, or d + 1500 ms (= CANCELLED). */
class AccessibilityTapper(private val gate: ForegroundGate) : Tapper {
    private val main = Handler(Looper.getMainLooper())

    override fun tap(x: Float, y: Float, durationMs: Long): TapResult =
        send(Path().apply { moveTo(x, y) }, durationMs)

    override fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult =
        send(Path().apply { moveTo(x, y0); lineTo(x, y1) }, durationMs)

    private fun send(path: Path, durationMs: Long): TapResult {
        val svc = TapService.current() ?: return TapResult.NOT_SENT
        if (!gate.gameOnTop()) return TapResult.NOT_SENT
        val d = durationMs.coerceIn(1L, GestureDescription.getMaxGestureDuration())
        val gesture = try {
            GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0L, d)).build()
        } catch (e: IllegalArgumentException) {
            return TapResult.NOT_SENT       // negative coordinates or similar: nothing was sent
        }
        val latch = CountDownLatch(1)
        val result = AtomicReference(TapResult.CANCELLED)
        val cb = object : AccessibilityService.GestureResultCallback() {
            override fun onCompleted(g: GestureDescription?) { result.set(TapResult.COMPLETED); latch.countDown() }
            override fun onCancelled(g: GestureDescription?) { result.set(TapResult.CANCELLED); latch.countDown() }
        }
        val start = MonotonicClock.nowMs()
        GestureWindows.begin(start)
        val sent = try { svc.dispatchGesture(gesture, cb, main) } catch (e: RuntimeException) { false }
        if (!sent) {
            GestureWindows.end(start, MonotonicClock.nowMs())
            return TapResult.NOT_SENT
        }
        val done = latch.await(d + 1500L, TimeUnit.MILLISECONDS)
        GestureWindows.end(start, MonotonicClock.nowMs() + 80L)
        return if (done) result.get() else TapResult.CANCELLED
    }
}

/** The user's own touches (replaces the PC real-mouse watch, SPEC 5.4): every ACTION_OUTSIDE the panel window
 *  receives, except inside our own gesture windows. active() = the panel is attached. */
class PanelTouchWatch : TouchWatch {
    @Volatile var attached = false
    @Volatile private var last: Long? = null

    fun onOutsideTouch() {
        val now = MonotonicClock.nowMs()
        if (!GestureWindows.contains(now)) last = now
    }

    override fun active(): Boolean = attached

    override fun lastUserTouchMs(): Long? = last
}
