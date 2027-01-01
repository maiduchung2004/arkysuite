package io.github.maiduchung2004.arkysuite

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Context
import android.graphics.Path
import android.os.Handler
import android.os.Looper
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.LongPress
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

object A11yForegroundGate : ForegroundGate {
    @Volatile private var patterns: List<String> = emptyList()
    @Volatile private var userGamePatterns: List<String> = emptyList()

    fun reload(ctx: Context) {
        val s = Prefs.load(ctx)
        userGamePatterns = s.gamePackages
        val extra = if (BuildConfig.DEBUG) Prefs.debugTestPackages(ctx) + Prefs.DEBUG_GAME_PACKAGE else emptyList()
        patterns = s.gamePackages + extra
    }

    fun matchesGamePackage(pkg: String): Boolean = GamePackages.matches(pkg, userGamePatterns)

    override fun gameOnTop(): Boolean =
        TapService.current() != null && (GamePackages.matches(TapService.topPackage, patterns) || TapService.gameConfirmed())

    override fun topPackage(): String? {
        if (TapService.current() == null) return ForegroundGate.NO_SERVICE
        val pkg = TapService.topPackage ?: return ForegroundGate.NO_SIGNAL
        val cls = TapService.topClass
        val seen = if (TapService.gameConfirmed()) ", the game seen in the frames" else ""
        return if (cls.isNullOrBlank()) "$pkg$seen" else "$pkg ($cls$seen)"
    }

    override fun staleToken(): Long? = TapService.staleToken()

    override fun confirmGame(token: Long): Boolean = TapService.confirmGame(token)

    override fun recentEvents(): List<String> = TapService.recentEvents()
}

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

class AccessibilityTapper(private val gate: ForegroundGate, private val connectionId: Long) : Tapper {
    private fun sendIfConnected(svc: AccessibilityService, gesture: GestureDescription,
                                cb: AccessibilityService.GestureResultCallback): Boolean = synchronized(TapService) {
        TapService.connected(connectionId) && svc === TapService.current() && gate.gameOnTop() &&
            runCatching { svc.dispatchGesture(gesture, cb, main) }.getOrDefault(false)
    }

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
            return TapResult.NOT_SENT
        }
        val start = MonotonicClock.nowMs()
        GestureWindows.begin(start)
        val result = dispatch(d) { cb -> sendIfConnected(svc, gesture, cb) }
        GestureWindows.end(start, MonotonicClock.nowMs() + if (result == TapResult.NOT_SENT) 0L else AFTER_MS)
        return result
    }

    /** The system cancels the press when the player touches the screen; a stroke that continues a cancelled one is refused and
     *  puts no finger down. */
    override fun hold(x: Float, y: Float, durationMs: Long, over: () -> Boolean): TapResult {
        val svc = TapService.current() ?: return TapResult.NOT_SENT
        if (!gate.gameOnTop()) return TapResult.NOT_SENT
        val point = Path().apply { moveTo(x, y) }
        var down: GestureDescription.StrokeDescription? = null

        fun piece(ms: Long, stays: Boolean): TapResult {
            val before = down
            if (before == null && !stays) return TapResult.NOT_SENT
            val stroke: GestureDescription.StrokeDescription
            val gesture = try {
                stroke = before?.continueStroke(point, 0L, ms, stays) ?: GestureDescription.StrokeDescription(point, 0L, ms, stays)
                GestureDescription.Builder().addStroke(stroke).build()
            } catch (e: IllegalArgumentException) {
                return TapResult.NOT_SENT
            }
            return dispatch(ms) { cb ->
                // The finger must go up even when the game is no longer in front.
                val sent = if (stays) sendIfConnected(svc, gesture, cb)
                else runCatching { svc.dispatchGesture(gesture, cb, main) }.getOrDefault(false)
                sent.also { if (it) down = stroke }
            }
        }

        val start = MonotonicClock.nowMs()
        GestureWindows.begin(start)
        try {
            return LongPress.run(MonotonicClock, durationMs, over, ::piece)
        } finally {
            GestureWindows.end(start, MonotonicClock.nowMs() + AFTER_MS)
        }
    }

    private fun dispatch(durationMs: Long, send: (AccessibilityService.GestureResultCallback) -> Boolean): TapResult {
        val latch = CountDownLatch(1)
        val result = AtomicReference(TapResult.CANCELLED)
        val cb = object : AccessibilityService.GestureResultCallback() {
            override fun onCompleted(g: GestureDescription?) { result.set(TapResult.COMPLETED); latch.countDown() }
            override fun onCancelled(g: GestureDescription?) { result.set(TapResult.CANCELLED); latch.countDown() }
        }
        if (!send(cb)) return TapResult.NOT_SENT
        return if (latch.await(durationMs + 1500L, TimeUnit.MILLISECONDS)) result.get() else TapResult.CANCELLED
    }

    private companion object {
        const val AFTER_MS = 80L
    }
}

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
