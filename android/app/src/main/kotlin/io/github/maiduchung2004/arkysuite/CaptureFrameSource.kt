package io.github.maiduchung2004.arkysuite

import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import java.nio.ByteBuffer
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * MediaProjection -> VirtualDisplay -> ImageReader -> base frame (SPEC 5.3).
 *
 * - One VirtualDisplay per projection; rotation / size changes call [resize] (VirtualDisplay.resize + a new
 *   ImageReader surface), never a second createVirtualDisplay.
 * - The capture is the display scaled so its short side is at most 1080 px (3200 x 1440 -> 2400 x 1080).
 * - The geometry (content rect of the 16:9 game picture) is detected on the full frame until [lockGeometry];
 *   after that only the content rect is copied and normalized to the base frame.
 * - The newest ImageReader image is kept open (not copied) until a newer one arrives; each grab reads the rect it
 *   needs from it into a reused BGR buffer.
 * - [grab] throws BotError(CAPTURE_STOPPED / SCREEN_OFF) once [stopReason] is set, TOO_SMALL for a game picture
 *   narrower than 966 capture px, and SCREEN_CHANGED when the screen size changes under a locked geometry.
 */
class CaptureFrameSource : FrameSource {
    private val lock = Any()

    private var projection: MediaProjection? = null
    private var vd: VirtualDisplay? = null
    private var reader: ImageReader? = null

    @Volatile var displayW = 0; private set
    @Volatile var displayH = 0; private set
    @Volatile var capW = 0; private set
    @Volatile var capH = 0; private set
    private var dpi = 0
    private var rotation = 0

    /** The display changed (size, density or rotation) while a geometry was locked: the next grab stops. */
    @Volatile private var changedUnderLock = false

    /** Current real display size (device px) from the Display itself, checked on every grab. */
    @Volatile var realSize: (() -> Pair<Int, Int>?)? = null

    /** Called (from the capture or bot thread) when the capture no longer matches the display; the owner resizes. */
    @Volatile var onMismatch: (() -> Unit)? = null

    /** Set by the owner when the panel overlaps a region the bot reads or taps: the next grab stops. */
    @Volatile var panelBlocked = false

    // Side bars (capture px) of the frame the geometry was locked on; their inner columns must stay black.
    private var lockedLeftBar = 0
    private var lockedRightBar = 0

    // Last good frame: the newest image, held open (its RGBA plane is [buf]). Reused when acquireLatestImage returns
    // null (the screen did not change); closed when a newer image arrives, on resize and on release.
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

    // Reused per grab (never handed out: normalize() always returns a new image).
    private var bgr = ByteArray(0)
    private var row = ByteArray(0)

    @Volatile private var geo: Geometry? = null
    @Volatile private var lockedKey: String? = null
    @Volatile var stopReason: StopReason? = null
    @Volatile override var panelRect: IntRect? = null

    /** Last problem seen while no geometry could be found (for the panel). */
    @Volatile var lastProblem: StopReason? = null; private set

    private val normalizer = FrameNormalizer()

    override val geometry: Geometry? get() = geo

    /** Create the one VirtualDisplay of [p]. Call after projection.registerCallback (API 34 requires that order). */
    fun start(p: MediaProjection, dispW: Int, dispH: Int, densityDpi: Int, rot: Int) {
        synchronized(lock) {
            projection = p
            dpi = densityDpi
            rotation = rot
            setSize(dispW, dispH)
            val r = ImageReader.newInstance(capW, capH, PixelFormat.RGBA_8888, 3)
            reader = r
            vd = p.createVirtualDisplay("arkysuite-capture", capW, capH, dpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, r.surface, null, null)
        }
    }

    /**
     * Rotation or display size change: resize the same VirtualDisplay onto a new ImageReader. A rotation alone
     * (landscape <-> reverse landscape keeps the size) still counts as a change: a one-sided cutout bar moves to
     * the other side, so a locked geometry would crop and tap at the wrong offset.
     */
    fun resize(dispW: Int, dispH: Int, densityDpi: Int, rot: Int): Boolean {
        synchronized(lock) {
            val v = vd ?: return false
            val sameSize = dispW == displayW && dispH == displayH && densityDpi == dpi
            if (sameSize && rot == rotation) return false
            rotation = rot
            if (lockedKey != null) changedUnderLock = true
            if (sameSize) {
                dropFrame()
                geo = null
                return true
            }
            dpi = densityDpi
            setSize(dispW, dispH)
            dropFrame()
            val old = reader
            val r = ImageReader.newInstance(capW, capH, PixelFormat.RGBA_8888, 3)
            reader = r
            v.resize(capW, capH, dpi)
            v.surface = r.surface
            old?.close()
            geo = null
            return true
        }
    }

    private fun setSize(dispW: Int, dispH: Int) {
        displayW = dispW; displayH = dispH
        val s = min(1.0, 1080.0 / min(dispW, dispH))
        capW = even((dispW * s).roundToInt())
        capH = even((dispH * s).roundToInt())
    }

    private fun even(v: Int) = maxOf(2, v - (v and 1))

    fun release() {
        synchronized(lock) {
            runCatching { vd?.release() }
            vd = null
            dropFrame()
            runCatching { reader?.close() }
            reader = null
            val p = projection
            projection = null
            runCatching { p?.stop() }
            bgr = ByteArray(0)
            row = ByteArray(0)
        }
    }

    /** Close the held image (before its reader closes). Caller holds [lock]. */
    private fun dropFrame() {
        runCatching { image?.close() }
        image = null
        buf = null
        hasFrame = false
        frameFresh = false
        cachedImg = null
        cachedKey = null
    }

    /** Use [g] for the rest of the session (the panel is placed for it). Call right after the grab that found it. */
    fun lockGeometry(g: Geometry) {
        synchronized(lock) {
            geo = g
            lockedKey = g.key
            changedUnderLock = false
            panelBlocked = false
            cachedImg = null
            cachedKey = null
            lockedLeftBar = 0
            lockedRightBar = 0
            if (hasFrame && bufW == g.captureW && bufH == g.captureH) {
                // Same rule as GeometryDetector (all rows), so the bars equal the ones the geometry came from.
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
            changedUnderLock = false
            panelBlocked = false
            cachedImg = null
            cachedKey = null
        }
    }

    /** Forget the geometry so the next grab detects it again (session start, panel hidden). */
    fun resetGeometry() {
        synchronized(lock) {
            lockedKey = null
            geo = null
            changedUnderLock = false
            panelBlocked = false
            cachedImg = null
            cachedKey = null
        }
    }

    /**
     * Column [x] of [buf] is black (every channel <= GeometryDetector.BLACK), sampled on every 4th row over all rows
     * ([full]) or the middle 80 % (heads-up notifications and gesture hints stay out), skipping rows the panel covers
     * at that column ([skip], capture px). Caller holds [lock].
     */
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

    /** The panel rect in capture px with a small margin (its stroke), or null. */
    private fun panelInCapture(scale: Double): IntRect? {
        val p = panelRect ?: return null
        val m = 4
        return IntRect((p.x * scale).toInt() - m, (p.y * scale).toInt() - m,
            (p.w * scale).toInt() + 2 * m, (p.h * scale).toInt() + 2 * m)
    }

    /** Hold the newest image as [buf] (closing the previous one); false when there is no frame at all yet.
     *  Caller holds [lock]. */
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
                runCatching { next.close() }
                buf = null
            }
        }
        return hasFrame
    }

    /** Read row [y], columns [cx] until [cx] + [cw], of [b] into [row]; returns its length. Caller holds [lock]. */
    private fun readRow(b: ByteBuffer, y: Int, cx: Int, cw: Int): Int {
        val n = (cw - 1) * bufPixelStride + 3
        if (row.size < n) row = ByteArray(n)
        b.position(y * bufRowStride + cx * bufPixelStride)
        b.get(row, 0, n)
        return n
    }

    /** True when any R, G or B value in the rect is >= [v] (stops at the first one). Caller holds [lock]. */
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

    /**
     * The rect (cx, cy, cw, ch) of the RGBA plane [b] as a BGR Img backed by the reused [bgr] buffer (only passed to
     * the detector and the normalizer, never handed out). Caller holds [lock].
     */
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
                out[o] = row[i + 2]       // B
                out[o + 1] = row[i + 1]   // G
                out[o + 2] = row[i]       // R
                o += 3
                i += bufPixelStride
            }
        }
        return Img(cw, ch, 3, out)
    }

    override fun grab(): Img? {
        stopReason?.let { throw BotError(it) }
        // The display itself must still have the size the capture was made for (a missed or late rotation callback
        // would otherwise mirror a landscape game into a portrait capture). Asked outside the lock (a binder call).
        val real = realSize?.invoke()
        synchronized(lock) {
            if (changedUnderLock && lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
            if (panelBlocked && lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
            if (real != null && (real.first != displayW || real.second != displayH)) {
                if (lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                onMismatch?.invoke()
                return null
            }
            if (!pull()) return null
            val b = buf ?: return null
            val scale = bufW.toDouble() / maxOf(1, displayW)
            val scaleY = bufH.toDouble() / maxOf(1, displayH)
            if (kotlin.math.abs(scale - scaleY) > 0.01 * scale) {
                if (lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                onMismatch?.invoke()
                return null
            }
            var g = geo
            if (g != null && (g.captureW != bufW || g.captureH != bufH)) {
                if (lockedKey != null) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                g = null
            }
            if (g == null || lockedKey == null) {
                // A black frame (no picture yet) is not converted at all; GeometryDetector repeats this test on
                // the BGR frame, where it stops at the first bright pixel.
                if (!anyAtLeast(b, 0, 0, bufW, bufH, ShopLayout.BLACK_MAX)) return null
                val full = toBgr(b, 0, 0, bufW, bufH)
                val d = GeometryDetector.detect(full, scale)
                if (d == null) {
                    lastProblem = StopReason.UNSUPPORTED_SCREEN
                    return null
                }
                if (d.tooSmall) {
                    lastProblem = StopReason.TOO_SMALL
                    throw BotError(StopReason.TOO_SMALL, listOf(d.content.w.toString()))
                }
                if (lockedKey != null && d.key != lockedKey) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                lastProblem = null
                geo = d
                return normalizer.normalize(full, d)
            }
            // Under a locked geometry the bars must still be where they were: the column just inside each bar
            // that was there at lock time must stay black (a flip to reverse landscape moves a one-sided bar).
            val skip = panelInCapture(scale)
            if ((lockedLeftBar > 0 && !columnBlack(lockedLeftBar - 1, skip)) ||
                (lockedRightBar > 0 && !columnBlack(bufW - lockedRightBar, skip))) {
                throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
            }
            if (!frameFresh && cachedImg != null && cachedKey == lockedKey) return cachedImg
            val c = g.content
            if (!anyAtLeast(b, c.x, c.y, c.w, c.h, ShopLayout.BLACK_MAX)) return null
            val content = toBgr(b, c.x, c.y, c.w, c.h)
            val norm = normalizer.normalize(content, g.copy(content = IntRect(0, 0, c.w, c.h)))
            cachedImg = norm
            cachedKey = lockedKey
            return norm
        }
    }
}
