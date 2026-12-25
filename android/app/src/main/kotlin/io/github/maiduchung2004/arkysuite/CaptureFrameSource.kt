package io.github.maiduchung2004.arkysuite

import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.Looper
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.geometry.Lasting
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import java.nio.ByteBuffer
import kotlin.math.min
import kotlin.math.roundToInt

class CaptureFrameSource : FrameSource {
    private val lock = Any()

    private var projection: MediaProjection? = null
    private var vd: VirtualDisplay? = null
    private var reader: ImageReader? = null
    private var active = false

    @Volatile var displayW = 0; private set
    @Volatile var displayH = 0; private set
    @Volatile var gameW = 0; private set
    @Volatile var gameH = 0; private set
    @Volatile var capW = 0; private set
    @Volatile var capH = 0; private set
    private var dpi = 0
    private var landRot = -1

    @Volatile private var changedUnderLock = false

    @Volatile var realSize: (() -> Pair<Int, Int>?)? = null

    @Volatile var onMismatch: (() -> Unit)? = null

    @Volatile var panelBlocked = false

    @Volatile var wideAnchors: Map<String, Anchor> = emptyMap()

    @Volatile var relockOnChange = false
    private val relockWait = Lasting(RELOCK_MS, RELOCK_GAP_MS)
    private val tooSmallWait = Lasting(TOO_SMALL_MS, TOO_SMALL_GAP_MS)

    private var lockedLeftBar = 0
    private var lockedRightBar = 0

    private var image: Image? = null
    private var buf: ByteBuffer? = null
    private var bufW = 0
    private var bufH = 0
    private var bufRowStride = 0
    private var bufPixelStride = 4
    private var hasFrame = false
    private var frameFresh = false
    private var cachedImg: Img? = null
    private var cachedKey: String? = null

    private var bgr = ByteArray(0)
    private var row = ByteArray(0)

    @Volatile private var geo: Geometry? = null
    @Volatile private var lockedKey: String? = null
    private var lockedGeo: Geometry? = null
    @Volatile var stopReason: StopReason? = null
    @Volatile override var panelRect: IntRect? = null

    @Volatile var lastProblem: StopReason? = null; private set
    override val problem: String get() = "${lastProblem?.key ?: "black or no new picture"} $lastProblemArgs capture ${capW}x$capH"
    @Volatile var lastProblemArgs: List<String> = emptyList(); private set

    @Volatile var needHudAlt: Boolean = true
    @Volatile var onSlowGrab: ((Long) -> Unit)? = null
    @Volatile private var lastSlowLogMs = 0L
    @Volatile var onFirstPicture: ((Long) -> Unit)? = null
    @Volatile private var firstPictureMs: Long? = null
    private val normalizer = FrameNormalizer()

    override val geometry: Geometry? get() = geo

    fun start(p: MediaProjection, dispW: Int, dispH: Int, densityDpi: Int, rot: Int) {
        synchronized(lock) {
            projection = p
            dpi = densityDpi
            displayW = dispW; displayH = dispH
            landRot = if (dispW > dispH) rot else -1
            setSize(dispW, dispH)
            val r = ImageReader.newInstance(capW, capH, PixelFormat.RGBA_8888, 3)
            reader = r
            val display = p.createVirtualDisplay("arkysuite-capture", capW, capH, dpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, null, null, null)
                ?: throw IllegalStateException("createVirtualDisplay returned null")
            vd = display
            active = false
        }
    }

    fun resize(dispW: Int, dispH: Int, densityDpi: Int, rot: Int): Boolean {
        synchronized(lock) {
            val v = vd ?: return false
            val sizeChanged = maxOf(dispW, dispH) != gameW || min(dispW, dispH) != gameH || densityDpi != dpi
            val turned = dispW != displayW || dispH != displayH
            val landscape = dispW > dispH
            val flip = landscape && landRot >= 0 && rot != landRot
            displayW = dispW; displayH = dispH
            if (landscape) landRot = rot
            if (!sizeChanged) {
                if (flip) {
                    if (lockedKey != null) changedUnderLock = true
                    dropFrame()
                    geo = null
                }
                return turned || flip
            }
            if (lockedKey != null) changedUnderLock = true
            dpi = densityDpi
            setSize(dispW, dispH)
            dropFrame()
            val old = reader
            val r = ImageReader.newInstance(capW, capH, PixelFormat.RGBA_8888, 3)
            reader = r
            v.resize(capW, capH, dpi)
            if (active) attach(v, r) else v.surface = null
            old?.close()
            geo = null
            return true
        }
    }

    private fun setSize(dispW: Int, dispH: Int) {
        gameW = maxOf(dispW, dispH); gameH = min(dispW, dispH)
        val s = min(1.0, 1080.0 / gameH)
        capW = even((gameW * s).roundToInt())
        capH = even((gameH * s).roundToInt())
    }

    private fun even(v: Int) = maxOf(2, v - (v and 1))

    fun resume() {
        synchronized(lock) {
            val v = vd ?: return
            val r = reader ?: return
            if (active) return
            drainReader(r)
            dropFrame()
            attach(v, r)
            active = true
        }
    }

    private fun attach(v: VirtualDisplay, r: ImageReader) {
        val attachedAtMs = MonotonicClock.nowMs()
        r.setOnImageAvailableListener({
            it.setOnImageAvailableListener(null, null)
            firstPictureMs = MonotonicClock.nowMs() - attachedAtMs
        }, Handler(Looper.getMainLooper()))
        v.surface = r.surface
    }

    fun pause() {
        synchronized(lock) {
            active = false
            reader?.setOnImageAvailableListener(null, null)
            firstPictureMs = null
            ignoreErrors { vd?.surface = null }
            dropFrame()
            reader?.let { drainReader(it) }
            bgr = ByteArray(0)
            row = ByteArray(0)
        }
    }

    private fun drainReader(r: ImageReader) {
        while (true) {
            val img = try { r.acquireNextImage() } catch (_: Exception) { null } ?: break
            ignoreErrors { img.close() }
        }
    }

    fun release() {
        synchronized(lock) {
            active = false
            ignoreErrors { vd?.release() }
            vd = null
            dropFrame()
            ignoreErrors { reader?.close() }
            reader = null
            val p = projection
            projection = null
            ignoreErrors { p?.stop() }
            bgr = ByteArray(0)
            row = ByteArray(0)
        }
    }

    private fun dropFrame() {
        ignoreErrors { image?.close() }
        image = null
        buf = null
        hasFrame = false
        frameFresh = false
        cachedImg = null
        cachedKey = null
    }

    fun lockGeometry(g: Geometry, isGuess: Boolean = false) {
        synchronized(lock) {
            geo = g
            lockedGeo = g
            lockedKey = g.key
            changedUnderLock = false
            panelBlocked = false
            relockWait.reset()
            tooSmallWait.reset()
            cachedImg = null
            cachedKey = null
            if (!isGuess) bgr = ByteArray(0)
            lockedLeftBar = 0
            lockedRightBar = 0
            if (hasFrame && bufW == g.captureW && bufH == g.captureH) {
                while (lockedLeftBar < bufW / 2 && columnBlack(lockedLeftBar, null, full = true)) lockedLeftBar++
                while (lockedRightBar < bufW / 2 && columnBlack(bufW - 1 - lockedRightBar, null, full = true)) {
                    lockedRightBar++
                }
                lockedLeftBar = minOf(lockedLeftBar, g.content.x)
                lockedRightBar = minOf(lockedRightBar, maxOf(0, bufW - g.content.right))
            }
        }
    }

    fun unlockGeometry() {
        synchronized(lock) {
            lockedKey = null
            lockedGeo = null
            changedUnderLock = false
            relockWait.reset()
            tooSmallWait.reset()
            panelBlocked = false
            dropFrame()
            bgr = ByteArray(0)
            row = ByteArray(0)
        }
    }

    fun resetGeometry() {
        synchronized(lock) {
            lockedKey = null
            lockedGeo = null
            geo = null
            lastProblem = null
            lastProblemArgs = emptyList()
            changedUnderLock = false
            relockWait.reset()
            tooSmallWait.reset()
            panelBlocked = false
            dropFrame()
            if (!active) {
                bgr = ByteArray(0)
                row = ByteArray(0)
            }
        }
    }

    private fun columnBlack(x: Int, skip: IntRect?, full: Boolean = false): Boolean {
        val buf = buf ?: return true
        if (x < 0 || x >= bufW) return true
        val y0 = if (full) 0 else bufH / 10
        val y1 = if (full) bufH else bufH - bufH / 10
        val px = x * bufPixelStride
        var y = y0
        while (y < y1) {
            if (skip == null || y < skip.y || y >= skip.y + skip.h || x < skip.x || x >= skip.x + skip.w) {
                val i = y * bufRowStride + px
                for (c in 0 until 3) if ((buf.get(i + c).toInt() and 0xFF) > GeometryDetector.BLACK) return false
            }
            y += GeometryDetector.STEP
        }
        return true
    }

    private fun panelInCapture(scale: Double): IntRect? {
        val p = panelRect ?: return null
        val m = 4
        return IntRect((p.x * scale).toInt() - m, (p.y * scale).toInt() - m,
            (p.w * scale).toInt() + 2 * m, (p.h * scale).toInt() + 2 * m)
    }

    private fun portraitFrame(b: ByteBuffer, portraitReport: Boolean): Boolean {
        val bar = (bufW - (bufH.toLong() * gameH / maxOf(1, gameW)).toInt()) / 2
        if (bar < 8) return portraitReport
        return columnBlack(bar / 2, null, full = true) && columnBlack(bufW - 1 - bar / 2, null, full = true) &&
            anyAtLeast(b, bar, 0, bufW - 2 * bar, bufH, ShopLayout.BLACK_MAX)
    }

    private fun pull(): Boolean {
        val r = reader ?: return false
        frameFresh = false
        val next = try { r.acquireLatestImage() } catch (e: IllegalStateException) { null }
        if (next != null) {
            dropFrame()
            try {
                val plane = next.planes[0]
                buf = plane.buffer
                bufW = next.width; bufH = next.height
                bufRowStride = plane.rowStride; bufPixelStride = plane.pixelStride
                image = next
                hasFrame = true
                frameFresh = true
            } catch (e: IllegalStateException) {
                ignoreErrors { next.close() }
                buf = null
            }
        }
        return hasFrame
    }

    private fun readRow(b: ByteBuffer, y: Int, cx: Int, cw: Int): Int {
        val n = (cw - 1) * bufPixelStride + 3
        if (row.size < n) row = ByteArray(n)
        b.position(y * bufRowStride + cx * bufPixelStride)
        b.get(row, 0, n)
        return n
    }

    private fun anyAtLeast(b: ByteBuffer, cx: Int, cy: Int, cw: Int, ch: Int, v: Int): Boolean {
        if (cw <= 0) return false
        for (y in cy until cy + ch) {
            val n = readRow(b, y, cx, cw)
            var i = 0
            while (i < n) {
                if ((row[i].toInt() and 0xFF) >= v || (row[i + 1].toInt() and 0xFF) >= v ||
                    (row[i + 2].toInt() and 0xFF) >= v) return true
                i += bufPixelStride
            }
        }
        return false
    }

    private fun toBgr(b: ByteBuffer, cx: Int, cy: Int, cw: Int, ch: Int): Img {
        require(cx >= 0 && cy >= 0 && cw >= 0 && ch >= 0 && cx + cw <= bufW && cy + ch <= bufH) {
            "content rect ($cx,$cy,$cw,$ch) outside ${bufW}x$bufH"
        }
        val size = cw * ch * 3
        if (bgr.size != size) bgr = ByteArray(size)
        val out = bgr
        var o = 0
        for (y in cy until cy + ch) {
            if (cw == 0) break
            readRow(b, y, cx, cw)
            var i = 0
            for (x in 0 until cw) {
                out[o] = row[i + 2]
                out[o + 1] = row[i + 1]
                out[o + 2] = row[i]
                o += 3
                i += bufPixelStride
            }
        }
        return Img(cw, ch, 3, out)
    }

    fun rawSnapshot(): Img? = synchronized(lock) {
        val b = buf ?: return null
        if (bufW <= 0 || bufH <= 0) return null
        val display = realSize?.invoke()
        if (portraitFrame(b, portraitReport = display != null && display.first < display.second)) return null
        val src = toBgr(b, 0, 0, bufW, bufH)
        Img(src.width, src.height, src.channels, src.data.copyOf())
    }

    fun lastNormFrame(): Img? = synchronized(lock) { cachedImg }

    override fun peek(): Img? {
        val real = realSize?.invoke()
        if (real != null && real.first < real.second) return null
        return grab()
    }

    override fun grab(): Img? = look(onlyMeasure = false)

    fun measure(): Boolean {
        resetGeometry()
        look(onlyMeasure = true)
        return geo != null
    }

    private fun look(onlyMeasure: Boolean): Img? {
        val t0 = MonotonicClock.nowMs()
        try {
            stopReason?.let { throw BotError(it) }
            val real = realSize?.invoke()
            synchronized(lock) {
                val relock = relockOnChange && lockedKey != null
                if (changedUnderLock && lockedKey != null && !relock) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                if (panelBlocked && lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                if (real != null && (maxOf(real.first, real.second) != gameW || min(real.first, real.second) != gameH)) {
                    if (lockedKey != null && !relock) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    onMismatch?.invoke()
                    return null
                }
                if (!pull()) return null
                val b = buf ?: return null
                if (bufW != capW || bufH != capH) return null
                val scale = bufW.toDouble() / maxOf(1, gameW)
                val portraitReport = real != null && real.first < real.second
                if ((portraitReport || (relock && changedUnderLock)) && portraitFrame(b, portraitReport)) {
                    if (lockedKey == null) {
                        lastProblem = StopReason.GAME_NOT_ON_TOP
                        lastProblemArgs = emptyList()
                        return null
                    }
                    if (!relock) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    changedUnderLock = true
                    if (portraitReport && relockWait.seen(MonotonicClock.nowMs())) {
                        throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    }
                    return null
                }
                var g = geo
                if (g != null && (g.captureW != bufW || g.captureH != bufH)) {
                    if (lockedKey != null && !relock) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    g = null
                }
                if (relock && changedUnderLock) {
                    val lg = lockedGeo
                    if (lg != null && lg.sameCapture(bufW, bufH, scale)) {
                        geo = lg
                        g = lg
                        changedUnderLock = false
                        relockWait.reset()
                        cachedImg = null
                        cachedKey = null
                    } else {
                        if (relockWait.seen(MonotonicClock.nowMs())) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                        return null
                    }
                }
                if (g == null || lockedKey == null) {
                    if (!anyAtLeast(b, 0, 0, bufW, bufH, ShopLayout.BLACK_MAX)) return null
                    val full = toBgr(b, 0, 0, bufW, bufH)
                    val d = GeometryDetector.detect(full, scale, wideAnchors, panelInCapture(scale))
                    if (d == null) {
                        lastProblem = StopReason.UNSUPPORTED_SCREEN
                        lastProblemArgs = emptyList()
                        return null
                    }
                    if (d.tooSmall) {
                        lastProblem = StopReason.TOO_SMALL
                        lastProblemArgs = listOf(d.content.w.toString())
                        if (tooSmallWait.seen(MonotonicClock.nowMs())) throw BotError(StopReason.TOO_SMALL, lastProblemArgs)
                        return null
                    }
                    tooSmallWait.reset()
                    if (lockedKey != null && d.key != lockedKey) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    lastProblem = null
                    lastProblemArgs = emptyList()
                    geo = d
                    return if (onlyMeasure) null else normalizer.normalize(full, d, needHudAlt)
                }
                val skip = panelInCapture(scale)
                if ((lockedLeftBar > 0 && !columnBlack(lockedLeftBar - 1, skip)) ||
                    (lockedRightBar > 0 && !columnBlack(bufW - lockedRightBar, skip))) {
                    throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                }
                if (!frameFresh && cachedImg != null && cachedKey == lockedKey) return cachedImg
                val c = g.content
                if (!anyAtLeast(b, c.x, c.y, c.w, c.h, ShopLayout.BLACK_MAX)) return null
                val norm = normalizer.normalizeRgba(b, bufW, bufH, bufRowStride, bufPixelStride, g, needHudAlt)
                cachedImg = norm
                cachedKey = lockedKey
                return norm
            }
        } finally {
            firstPictureMs?.let {
                firstPictureMs = null
                onFirstPicture?.invoke(it)
            }
            val dt = MonotonicClock.nowMs() - t0
            if (dt >= SLOW_GRAB_MS) {
                val now = MonotonicClock.nowMs()
                if (now - lastSlowLogMs >= SLOW_GRAB_THROTTLE_MS) {
                    lastSlowLogMs = now
                    onSlowGrab?.invoke(dt)
                }
            }
        }
    }

    private companion object {
        const val RELOCK_MS = 3_000L
        const val RELOCK_GAP_MS = 1_000L
        const val TOO_SMALL_MS = 3_000L
        const val TOO_SMALL_GAP_MS = 1_000L
        const val SLOW_GRAB_MS = 500L
        const val SLOW_GRAB_THROTTLE_MS = 5_000L
    }
}
