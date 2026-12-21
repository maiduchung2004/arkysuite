package io.github.maiduchung2004.arkysuite

import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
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

/**
 * MediaProjection -> VirtualDisplay -> ImageReader -> base frame (SPEC 5.3).
 *
 * - One VirtualDisplay per projection; a display size or density change calls [resize] (VirtualDisplay.resize + a
 *   new ImageReader surface), never a second createVirtualDisplay.
 * - The capture is always landscape (Epic Seven only runs in landscape): long side x short side of the display,
 *   scaled so the short side is at most 1080 px (3200 x 1440 -> 2400 x 1080), whatever the rotation was when the
 *   projection started. A rotation alone never rebuilds it. While the display is portrait the mirrored picture is a
 *   portrait screen pillarboxed in the landscape frame: that is not the game, and [grab] returns null for it (under
 *   a locked geometry: SCREEN_CHANGED, or a wait with [relockOnChange]).
 * - The geometry (content rect of the 16:9 game picture) is detected on the full frame until [lockGeometry];
 *   after that only the content rect (and one column on its right and one row under it, when there is one: the
 *   second HUD band of FrameNormalizer) is copied and normalized to the base frame.
 * - The newest ImageReader image is kept open (not copied) until a newer one arrives; each grab reads the rect it
 *   needs from it into a reused BGR buffer.
 * - [grab] throws BotError(CAPTURE_STOPPED / SCREEN_OFF) once [stopReason] is set, TOO_SMALL for a game picture
 *   narrower than the base frame (ShopLayout.PC_W capture px) for longer than [TOO_SMALL_MS] (a single dark frame returns null), and
 *   SCREEN_CHANGED when the screen size changes under a locked geometry.
 */
class CaptureFrameSource : FrameSource {
    private val lock = Any()

    private var projection: MediaProjection? = null
    private var vd: VirtualDisplay? = null
    private var reader: ImageReader? = null
    /** True only during an active bot session: while idle the VirtualDisplay surface stays null so GPU stops mirroring. */
    private var active = false

    /** The display as last reported (device px, current orientation): the idle panel stays inside it. */
    @Volatile var displayW = 0; private set
    @Volatile var displayH = 0; private set
    /** The display in landscape (long side x short side, device px): the game's screen, used for the capture scale
     *  and the session panel placement. */
    @Volatile var gameW = 0; private set
    @Volatile var gameH = 0; private set
    @Volatile var capW = 0; private set
    @Volatile var capH = 0; private set
    private var dpi = 0
    /** Rotation of the last landscape report (-1 = no landscape report yet): a different one is a landscape flip. */
    private var landRot = -1

    /** The display changed (size, density or a landscape flip) while a geometry was locked: the next grab stops. */
    @Volatile private var changedUnderLock = false

    /** Current real display size (device px, current orientation) from the Display itself, checked on every grab. */
    @Volatile var realSize: (() -> Pair<Int, Int>?)? = null

    /** Called (from the capture or bot thread) when the display size no longer matches the capture (a resolution or
     *  display size change, never a rotation alone); the owner resizes. */
    @Volatile var onMismatch: (() -> Unit)? = null

    /** Set by the owner when the panel overlaps a region the bot reads or taps: the next grab stops. */
    @Volatile var panelBlocked = false

    /** Anchors passed to GeometryDetector.detect for the running tool: empty (Secret Shop) keeps the centre 16:9 crop
     *  of a wide screen; Idle Forge passes ForgeLayout.WIDE_ANCHORS for the full width (SPEC 2.3). Set before
     *  [resetGeometry]. */
    @Volatile var wideAnchors: Map<String, Anchor> = emptyMap()

    /**
     * Idle Forge (SPEC 11.4): a display change under the locked geometry (a portrait launcher or app while the game is
     * away) does not stop the run by itself. Once the capture has the locked size again, the locked geometry is used
     * again (with the usual side-bar check) and the run goes on; another capture size for longer than [RELOCK_MS]
     * stops with SCREEN_CHANGED. Meanwhile grab returns null. Secret Shop leaves it off (any change stops at once).
     */
    @Volatile var relockOnChange = false
    /** Since when (MonotonicClock) the frames keep showing another capture size than the locked one; 0 = not now. */
    private val relockWait = Lasting(RELOCK_MS, RELOCK_GAP_MS)
    /** A too small game picture stops the run only when it lasts (a dark transition frame reads as a tiny picture). */
    private val tooSmallWait = Lasting(TOO_SMALL_MS, TOO_SMALL_GAP_MS)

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
    /** The geometry [lockGeometry] locked (kept while a display change clears [geo]). */
    private var lockedGeo: Geometry? = null
    @Volatile var stopReason: StopReason? = null
    @Volatile override var panelRect: IntRect? = null

    /** Last problem seen while no geometry could be found (for the panel). */
    @Volatile var lastProblem: StopReason? = null; private set
    /** Message arguments of [lastProblem] (the picture width for TOO_SMALL). */
    @Volatile var lastProblemArgs: List<String> = emptyList(); private set

    @Volatile var needHudAlt: Boolean = true
    @Volatile var onSlowGrab: ((Long) -> Unit)? = null
    @Volatile private var lastSlowLogMs = 0L
    private val normalizer = FrameNormalizer()

    override val geometry: Geometry? get() = geo

    /** Create the one VirtualDisplay of [p]. Call after projection.registerCallback (API 34 requires that order). */
    fun start(p: MediaProjection, dispW: Int, dispH: Int, densityDpi: Int, rot: Int) {
        synchronized(lock) {
            projection = p
            dpi = densityDpi
            displayW = dispW; displayH = dispH
            landRot = if (dispW > dispH) rot else -1
            setSize(dispW, dispH)
            val r = ImageReader.newInstance(capW, capH, PixelFormat.RGBA_8888, 3)
            reader = r
            // Surface starts null while idle (attached in resume(), detached in pause()) to avoid mirroring when not running.
            vd = p.createVirtualDisplay("arkysuite-capture", capW, capH, dpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, null, null, null)
            active = false
        }
    }

    /**
     * A display report ([dispW] x [dispH] in its current orientation). Only a change of the long side, the short side
     * or the density resizes the same VirtualDisplay onto a new ImageReader; the capture stays landscape. Portrait <->
     * landscape changes nothing here ([grab] tells a portrait screen from the game). A landscape flip (landscape <->
     * reverse landscape) drops the frame and counts as a change under a lock: a one-sided cutout bar moves to the
     * other side, so a locked geometry would crop and tap at the wrong offset. Returns true when the report differs
     * from the last one (the owner then clamps the panel).
     */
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
            v.surface = if (active) r.surface else null
            old?.close()
            geo = null
            return true
        }
    }

    /** Landscape capture size for a display of [dispW] x [dispH] in either orientation. Caller holds [lock]. */
    private fun setSize(dispW: Int, dispH: Int) {
        gameW = maxOf(dispW, dispH); gameH = min(dispW, dispH)
        val s = min(1.0, 1080.0 / gameH)
        capW = even((gameW * s).roundToInt())
        capH = even((gameH * s).roundToInt())
    }

    private fun even(v: Int) = maxOf(2, v - (v and 1))

    /** Attach the ImageReader surface to the VirtualDisplay when a session starts. */
    fun resume() {
        synchronized(lock) {
            val v = vd ?: return
            val r = reader ?: return
            if (active) return
            drainReader(r)
            dropFrame()
            v.surface = r.surface
            active = true
        }
    }

    /** Detach the VirtualDisplay surface when a session ends so SurfaceFlinger stops mirroring while idle. */
    fun pause() {
        synchronized(lock) {
            active = false
            runCatching { vd?.surface = null }
            dropFrame()
            reader?.let { drainReader(it) }
            bgr = ByteArray(0)
            row = ByteArray(0)
        }
    }

    private fun drainReader(r: ImageReader) {
        while (true) {
            val img = try { r.acquireNextImage() } catch (_: Exception) { null } ?: break
            runCatching { img.close() }
        }
    }

    fun release() {
        synchronized(lock) {
            active = false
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
            lockedGeo = g
            lockedKey = g.key
            changedUnderLock = false
            panelBlocked = false
            relockWait.reset()
            tooSmallWait.reset()
            cachedImg = null
            cachedKey = null
            // Locked grabs normalize directly from the RGBA ByteBuffer and no longer need the full BGR scratch buffer.
            bgr = ByteArray(0)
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

    /** Forget the geometry so the next grab detects it again (session start, panel hidden). */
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
            bgr = ByteArray(0)
            row = ByteArray(0)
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

    /**
     * The held frame is a portrait screen pillarboxed in the landscape capture (the display is portrait: not the
     * game): the middle column of each side bar such a screen leaves is black over all rows and the portrait screen
     * between the bars has a picture. A landscape game frame fills the capture, so this is false for it even when the
     * reported display size is stale; an all-black frame is false too (no frame, not a change). A display too close
     * to square to leave such bars is judged by [portraitReport] alone. Caller holds [lock] and has a frame.
     */
    private fun portraitFrame(b: ByteBuffer, portraitReport: Boolean): Boolean {
        val bar = (bufW - (bufH.toLong() * gameH / maxOf(1, gameW)).toInt()) / 2
        if (bar < 8) return portraitReport
        return columnBlack(bar / 2, null, full = true) && columnBlack(bufW - 1 - bar / 2, null, full = true) &&
            anyAtLeast(b, bar, 0, bufW - 2 * bar, bufH, ShopLayout.BLACK_MAX)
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

    /** Full capture buffer as a standalone BGR Img copy (for error diagnostics). */
    fun rawSnapshot(): Img? = synchronized(lock) {
        val b = buf ?: return null
        if (bufW <= 0 || bufH <= 0) return null
        val src = toBgr(b, 0, 0, bufW, bufH)
        Img(src.width, src.height, src.channels, src.data.copyOf())
    }

    /** Last normalized frame delivered to the bot (or null before the first locked frame). */
    fun lastNormFrame(): Img? = synchronized(lock) { cachedImg }

    override fun peek(): Img? {
        val real = realSize?.invoke()
        if (real != null && real.first < real.second) return null
        return grab()
    }

    override fun grab(): Img? {
        val t0 = MonotonicClock.nowMs()
        try {
            stopReason?.let { throw BotError(it) }
            // The display itself must still have the sides the capture was made for (a missed or late size callback would
            // otherwise scale taps wrongly); its orientation is not compared (the capture is always landscape). Asked
            // outside the lock (a binder call).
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
                if (bufW != capW || bufH != capH) return null      // an image of a reader being replaced
                val scale = bufW.toDouble() / maxOf(1, gameW)
                // A portrait display (the user left the game): the frame is not the game. Checked on the frame too, so a
                // stale portrait report never hides the landscape game, and (Idle Forge) a stale pillarboxed frame right
                // after the game is back is not read as the game.
                val portraitReport = real != null && real.first < real.second
                if ((portraitReport || (relock && changedUnderLock)) && portraitFrame(b, portraitReport)) {
                    if (lockedKey == null) {
                        lastProblem = StopReason.GAME_NOT_ON_TOP
                        lastProblemArgs = emptyList()
                        return null
                    }
                    if (!relock) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                    // Idle Forge: wait for the landscape game; the locked geometry is used again once it is back. Only a
                    // portrait report counts towards RELOCK_MS (with a landscape report this is a stale frame).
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
                    // The display is back to the size the geometry was locked on: use the locked geometry again (not a
                    // new detection, which the visible panel could change); the bar check below still stops on a flip
                    // that moved a one-sided bar. Only at the same capture scale: a same-aspect resolution switch gives
                    // the same capture size at another scale (taps elsewhere, the panel placed for the old one).
                    val lg = lockedGeo
                    if (lg != null && lg.sameCapture(bufW, bufH, scale)) {
                        geo = lg
                        g = lg
                        changedUnderLock = false
                        relockWait.reset()
                        cachedImg = null
                        cachedKey = null
                    } else {
                        // another capture size or scale than the locked one (a new resolution): no frame; only a lasting one is a
                        // real change
                        if (relockWait.seen(MonotonicClock.nowMs())) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
                        return null
                    }
                }
                if (g == null || lockedKey == null) {
                    // A black frame (no picture yet) is not converted at all; GeometryDetector repeats this test on
                    // the BGR frame, where it stops at the first bright pixel.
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
                    return normalizer.normalize(full, d, needHudAlt)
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
                // Normalize directly from the RGBA ByteBuffer to the BGR base frame (and hudAlt when needed).
                val norm = normalizer.normalizeRgba(b, bufW, bufH, bufRowStride, bufPixelStride, g, needHudAlt)
                cachedImg = norm
                cachedKey = lockedKey
                return norm
            }
        } finally {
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
        /** relockOnChange: another capture size than the locked one for this long (ms) is a real change: stop. */
        const val RELOCK_MS = 3_000L
        const val RELOCK_GAP_MS = 1_000L
        /** A game picture narrower than the base frame for this long (ms) stops with TOO_SMALL. */
        const val TOO_SMALL_MS = 3_000L
        const val TOO_SMALL_GAP_MS = 1_000L
        const val SLOW_GRAB_MS = 500L
        const val SLOW_GRAB_THROTTLE_MS = 5_000L
    }
}
