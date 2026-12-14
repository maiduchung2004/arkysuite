package io.github.maiduchung2004.arkysuite

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.ComponentCallbacks
import android.content.IntentFilter
import android.content.res.Configuration
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.graphics.Point
import android.hardware.display.DisplayManager
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.util.DisplayMetrics
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import io.github.maiduchung2004.arkysuite.core.battle.BattleBot
import io.github.maiduchung2004.arkysuite.core.battle.BattleSettings
import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.REFRESH_COST
import io.github.maiduchung2004.arkysuite.core.bot.RunEstimate
import io.github.maiduchung2004.arkysuite.core.bot.ShopBot
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.Stats
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.forge.ForgeAssets
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLayout
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.forge.RealForgeVision
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.battle.BattleLayout
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.ceil
import kotlin.math.floor

/**
 * Foreground service of type mediaProjection (SPEC 5.3): screen capture, the floating panel, and the one bot thread
 * ("arkysuite-bot") that runs the selected tool's bot (Secret Shop: ShopBot; Idle Forge: IdleForgeBot, SPEC 11).
 */
class OverlayService : Service(), PanelView.Listener {

    private enum class State { IDLE, RUNNING, STOPPING, DONE, FAILED }

    private val main = Handler(Looper.getMainLooper())
    private lateinit var ui: Context                 // context in the app language
    private var uiLang = ""                           // the app language [ui] and the panel were built in
    /** What the panel shows after a run ended, kept so it can be shown again in a new app language or when the main
     *  screen switches back to [tool] (the tool of that run). */
    private class EndView(val tool: Tool, val reason: StopReason, val args: List<String>, val st: Stats?,
                          val limits: Limits?, val forgeStats: ForgeStats?, val battleStats: BattleStats? = null)
    private var lastEnd: EndView? = null
    /** The tool the panel shows now (title, counters, plan); null before the first panel. */
    private var panelTool: Tool? = null
    private var wm: WindowManager? = null
    private var windowCtx: Context? = null
    private var panel: PanelView? = null
    private var lp: WindowManager.LayoutParams? = null
    private var capture: CaptureFrameSource? = null
    private var projection: MediaProjection? = null
    private val touchWatch = PanelTouchWatch()

    @Volatile private var state = State.IDLE
    @Volatile private var sessionThread: Thread? = null
    @Volatile private var bot: ShopBot? = null
    @Volatile private var forgeBot: IdleForgeBot? = null
    @Volatile private var battleBot: BattleBot? = null
    /** Tool of the running (or last) session, read once at Start (Prefs "tool"). */
    @Volatile private var sessionTool = Tool.SECRET_SHOP
    @Volatile private var externalReason: StopReason? = null
    /** Stop pressed a second time, or the service is going away: the bot stops at once (ShopBot.stopNow). */
    @Volatile private var stopNowRequested = false
    /** Uptime of the first (graceful) Stop: a second Stop sooner than [STOP_DOUBLE_TAP_MS] is a double tap, ignored. */
    private var firstStopAt = 0L
    /** Uptime of the Start tap that showed msg_no_limit_panel (0 = not asked): a second Start within
     *  [NO_LIMIT_CONFIRM_MS] confirms running with no refresh / Skystone limit. */
    private var noLimitAskedAt = 0L
    /** The user pressed Stop in this session: its end plays no sound and posts no result notification. */
    @Volatile private var userStopped = false
    /** Text of the ongoing notification: the run state the panel shows (running / finishing the round or step). */
    private var notifTextId = R.string.notif_running
    /** Friendship is a target of the running session (settings are read once per run). */
    private var showFp = false
    @Volatile private var shuttingDown = false

    /** Area the panel may sit in while a session runs (device px); null = anywhere on screen. */
    private var allowed: IntRect? = null

    private var screenReceiverOn = false
    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context?, i: Intent?) {
            if (i?.action == Intent.ACTION_SCREEN_OFF) {
                capture?.stopReason = StopReason.SCREEN_OFF
                shutdown(Strings.stop(ui, StopReason.SCREEN_OFF), StopReason.SCREEN_OFF)
            }
        }
    }

    private val a11yLost = Runnable {
        main.post { if (!shuttingDown) shutdown(ui.getString(R.string.a11y_lost), StopReason.TAP_FAILED) }
    }

    private val projectionCallback = object : MediaProjection.Callback() {
        // API 34+: the captured content changed size (rotation); check the display again.
        override fun onCapturedContentResize(width: Int, height: Int) {
            main.post { checkResize() }
        }

        override fun onStop() {
            main.post {
                if (!shuttingDown) {
                    capture?.stopReason = StopReason.CAPTURE_STOPPED
                    shutdown(Strings.stop(ui, StopReason.CAPTURE_STOPPED), StopReason.CAPTURE_STOPPED)
                }
            }
        }
    }

    private val displayListener = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(displayId: Int) {}
        override fun onDisplayRemoved(displayId: Int) {}
        override fun onDisplayChanged(displayId: Int) {
            if (displayId != Display.DEFAULT_DISPLAY) return
            checkResize()
        }
    }

    /** The window context's configuration can arrive after the display callback: check again then. */
    private val configCallbacks = object : ComponentCallbacks {
        override fun onConfigurationChanged(newConfig: Configuration) { checkResize() }
        @Deprecated("Deprecated in Java")
        override fun onLowMemory() {}
    }
    private var configCallbacksOn = false
    private var resizePosted = false

    /** Read the display (size, density, rotation) from the Display itself and pass it to the capture, which stays
     *  landscape and is rebuilt only for another display size or density. */
    private fun checkResize() {
        resizePosted = false
        val cap = capture ?: return
        val d = displayInfo()
        if (cap.resize(d.w, d.h, d.dpi, d.rotation)) {
            // A running Secret Shop session sees SCREEN_CHANGED at its next grab (a portrait screen, a landscape flip or
            // a new size under the locked geometry); Idle Forge waits for the landscape game and goes on with the same
            // geometry (relockOnChange).
            clampPanel(save = state == State.IDLE || state == State.DONE || state == State.FAILED)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ui = Strings.localized(this)
        uiLang = Prefs.sp(this).getString(Prefs.LANGUAGE, "system") ?: "system"
        settingsVisibility = { visible ->
            if (sessionThread == null && !shuttingDown) {
                if (!visible) applyLanguageIfChanged()
                panel?.visibility = if (visible) View.INVISIBLE else View.VISIBLE
                if (!visible) panel?.let { refreshIdlePanel(it) }
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                if (!running) { stopSelf(); return START_NOT_STICKY }
                // During a session the notification's Stop is the panel's Stop; otherwise it closes the overlay.
                if (sessionThread != null) requestStop() else shutdown(null, null)
            }
            ACTION_START -> {
                // 1. Foreground first (within 5 s, before getMediaProjection).
                startInForeground()
                if (running) {
                    // A second consent while the overlay runs: keep the running one; the new token is never used.
                    return START_NOT_STICKY
                }
                val code = intent.getIntExtra(EXTRA_CODE, 0)
                val data = IntentCompat.getParcelableExtra(intent, EXTRA_DATA, Intent::class.java)
                val mpm = getSystemService(MediaProjectionManager::class.java)
                val p = try { if (data != null) mpm.getMediaProjection(code, data) else null } catch (e: Exception) { null }
                if (p == null) {
                    Toast.makeText(ui, R.string.capture_denied, Toast.LENGTH_LONG).show()
                    finishService()
                    return START_NOT_STICKY
                }
                running = true
                projection = p
                // 2. The callback before createVirtualDisplay (API 34 requires it).
                p.registerCallback(projectionCallback, main)
                setUpWindowContext()
                val cap = CaptureFrameSource()
                capture = cap
                cap.realSize = { displayInfo().let { Pair(it.w, it.h) } }
                cap.onMismatch = {
                    main.post { if (!resizePosted) { resizePosted = true; main.post { checkResize() } } }
                }
                // Listen before the VirtualDisplay exists, so a rotation in between is not missed.
                getSystemService(DisplayManager::class.java).registerDisplayListener(displayListener, main)
                windowCtx?.let { if (it !== this) { it.registerComponentCallbacks(configCallbacks); configCallbacksOn = true } }
                val d = displayInfo()
                try {
                    cap.start(p, d.w, d.h, d.dpi, d.rotation)
                } catch (e: Exception) {
                    shutdown(Strings.stop(ui, StopReason.NO_CAPTURE), StopReason.NO_CAPTURE)
                    return START_NOT_STICKY
                }
                addPanel()
                // A change between displayInfo() and start() is caught here.
                main.post { checkResize() }
                ContextCompat.registerReceiver(this, screenReceiver, IntentFilter(Intent.ACTION_SCREEN_OFF),
                    ContextCompat.RECEIVER_NOT_EXPORTED)
                screenReceiverOn = true
                TapService.lostListeners.add(a11yLost)
                A11yForegroundGate.reload(this)
                when (Prefs.tool(this)) {
                    Tool.IDLE_FORGE -> ForgeAssetsCache.preload()
                    Tool.SECRET_SHOP -> AssetsCache.preload()
                    Tool.REPEAT_BATTLE -> Unit
                }
            }
            else -> if (!running) stopSelf()
        }
        return START_NOT_STICKY
    }

    // ------------------------------------------------------------------ notification
    private fun startInForeground() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(CHANNEL,
                ui.getString(R.string.notif_channel), NotificationManager.IMPORTANCE_LOW))
            // Result channels are silent: SoundAlert (which follows the app's sound switch) is the only sound.
            for ((id, name, importance) in listOf(
                Triple(CHANNEL_DONE, R.string.notif_channel_done, NotificationManager.IMPORTANCE_DEFAULT),
                Triple(CHANNEL_ERROR, R.string.notif_channel_error, NotificationManager.IMPORTANCE_HIGH))) {
                nm.createNotificationChannel(NotificationChannel(id, ui.getString(name), importance).apply {
                    setSound(null, null)
                    enableVibration(false)
                })
            }
        }
        ServiceCompat.startForeground(this, NOTIF_ID, notification(stopNow = false),
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION else 0)
    }

    /** Post the notification again so its Stop action reads "Stop now" ([stopNow]) or "Stop" and its text is
     *  [notifTextId]. */
    private fun updateNotification(stopNow: Boolean) {
        if (!running || shuttingDown) return
        runCatching { getSystemService(NotificationManager::class.java).notify(NOTIF_ID, notification(stopNow)) }
    }

    private fun notification(stopNow: Boolean): Notification {
        val stop = PendingIntent.getService(this, 1, Intent(this, OverlayService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val open = PendingIntent.getActivity(this, 2, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_arky)
            .setContentTitle(ui.getString(R.string.app_name))
            .setContentText(ui.getString(notifTextId))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, ui.getString(if (stopNow) R.string.btn_stop_now else R.string.btn_stop), stop)
            .build()
    }

    /**
     * One notification when a run ends by itself (not after the user's Stop): finished (CHANNEL_DONE) or stopped by an
     * error (CHANNEL_ERROR), with [text] (the final message the panel shows) as its body. Opens the main screen.
     * Skipped silently without the notification permission.
     */
    private fun postResult(isError: Boolean, text: String) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && ContextCompat.checkSelfPermission(this,
                Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val open = PendingIntent.getActivity(this, 3, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(this, if (isError) CHANNEL_ERROR else CHANNEL_DONE)
            .setSmallIcon(R.drawable.ic_stat_arky)
            .setContentTitle(ui.getString(if (isError) R.string.notif_error_title else R.string.notif_done_title))
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        runCatching { getSystemService(NotificationManager::class.java).notify(NOTIF_RESULT_ID, n) }
    }

    // ------------------------------------------------------------------ display + window
    private fun setUpWindowContext() {
        val ctx: Context = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val d = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
            createDisplayContext(d).createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null)
        } else this
        windowCtx = ctx
        wm = ctx.getSystemService(WindowManager::class.java)
    }

    private data class DisplayInfo(val w: Int, val h: Int, val dpi: Int, val rotation: Int)

    /**
     * Full display size in device px (the coordinates dispatchGesture uses), density and rotation, read from the
     * Display itself: it matches the display state that fired onDisplayChanged, unlike a window context's
     * configuration, which arrives through a separate callback and can still be the old one.
     */
    private fun displayInfo(): DisplayInfo {
        val d = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
        val p = Point()
        val m = DisplayMetrics()
        @Suppress("DEPRECATION")
        d.getRealSize(p)
        @Suppress("DEPRECATION")
        d.getRealMetrics(m)
        return DisplayInfo(p.x, p.y, m.densityDpi, d.rotation)
    }

    private fun dp(v: Float) = (v * resources.displayMetrics.density).toInt()

    private fun addPanel() {
        val ctx = windowCtx ?: return
        val v = PanelView(Strings.localized(ctx), this)
        val s = Prefs.load(this)
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT)
        params.gravity = Gravity.TOP or Gravity.START
        params.x = if (s.panelX >= 0) s.panelX else dp(16f)
        params.y = if (s.panelY >= 0) s.panelY else dp(72f)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        params.title = getString(R.string.app_name)
        panel = v
        lp = params
        wm?.addView(v, params)
        touchWatch.attached = true
        showIdle(null, null)
        main.post { clampPanel(save = false) }
    }

    private fun removePanel() {
        touchWatch.attached = false
        val v = panel ?: return
        panel = null
        runCatching { wm?.removeViewImmediate(v) }
    }

    private fun clampPanel(save: Boolean) {
        val v = panel ?: return
        val p = lp ?: return
        val cap = capture ?: return
        val (pw, ph) = v.measureForm(v.form)
        val a = allowed ?: IntRect(0, 0, cap.displayW, cap.displayH)
        p.x = p.x.coerceIn(a.x, maxOf(a.x, a.x + a.w - pw))
        p.y = p.y.coerceIn(a.y, maxOf(a.y, a.y + a.h - ph))
        runCatching { wm?.updateViewLayout(v, p) }
        if (save) Prefs.savePanelPos(this, p.x, p.y)
        main.postDelayed({ updatePanelRect() }, 120)
    }

    /** Record the panel rect for the bot; [check] = also stop the session if it now covers a shop region (not while
     *  the user is still dragging: the drag end clamps it back into its zone first). */
    private fun updatePanelRect(check: Boolean = true) {
        val v = panel ?: return
        val cap = capture ?: return
        if (state != State.RUNNING && state != State.STOPPING) return
        if (!v.isAttachedToWindow || v.width == 0 || v.visibility != View.VISIBLE) return
        val loc = IntArray(2)
        v.getLocationOnScreen(loc)
        val r = IntRect(loc[0], loc[1], v.width, v.height)
        cap.panelRect = r
        val g = cap.geometry ?: return
        val covers = when (sessionTool) {
            Tool.IDLE_FORGE -> panelCoversForge(r, g)
            Tool.REPEAT_BATTLE -> false
            Tool.SECRET_SHOP -> panelCoversShop(r, g)
        }
        if (check && covers) cap.panelBlocked = true
    }

    /**
     * Idle Forge: true when the panel rect (device px) is inside the game picture but not inside the forge panel safe
     * zone (ForgeLayout.panelSafeZone, proven by ForgeLayoutSafetyTest to miss every region read, compared or tapped
     * on every forge screen). Half a base px of rounding is allowed.
     */
    private fun panelCoversForge(r: IntRect, g: Geometry): Boolean {
        val s = g.captureScale
        val c = g.content
        fun bx(dx: Int) = (dx * s - c.x) * g.baseW / c.w
        fun by(dy: Int) = (dy * s - c.y) * g.baseH / c.h
        val x0 = bx(r.x); val x1 = bx(r.x + r.w); val y0 = by(r.y); val y1 = by(r.y + r.h)
        if (x1 <= 0 || y1 <= 0 || x0 >= g.baseW || y0 >= g.baseH) return false
        val z = ForgeLayout.panelSafeZone(g.baseW)
        val tol = 0.5
        return x0 < z.x0 - tol || y0 < z.y0 - tol || x1 > z.x1 + tol || y1 > z.y1 + tol
    }

    /**
     * True when the panel rect (device px) overlaps a region the bot reads or taps (base frame): the top bar, the
     * item icon and coin columns, the row Buy buttons, the popups and every fixed button. The next grab then stops
     * with SCREEN_CHANGED instead of missing an item behind the panel.
     */
    private fun panelCoversShop(r: IntRect, g: Geometry): Boolean {
        val s = g.captureScale
        val c = g.content
        fun bx(dx: Int) = (dx * s - c.x) * g.baseW / c.w
        fun by(dy: Int) = (dy * s - c.y) * g.baseH / c.h
        val x0 = bx(r.x); val x1 = bx(r.x + r.w); val y0 = by(r.y); val y1 = by(r.y + r.h)
        if (x1 <= 0 || y1 <= 0 || x0 >= g.baseW || y0 >= g.baseH) return false
        fun hits(a0: Number, b0: Number, a1: Number, b1: Number) =
            x0 < a1.toDouble() && x1 > a0.toDouble() && y0 < b1.toDouble() && y1 > b0.toDouble()
        val l = g.layout()
        val regions = listOf(l.TOPBAR_REGION, l.ICON_REGION, l.COIN_REGION, l.POPUP_ICON_REGION, l.SHOP_MARK_REGION,
            l.BUY_POPUP_REGION, l.REFRESH_POPUP_REGION, l.CONN_RETRY_REGION)
        if (regions.any { hits(it.x0, it.y0, it.x1, it.y1) }) return true
        val buy = l.BUY_ROW_BOX
        if (hits(buy.cx - buy.w / 2, 0, buy.cx + buy.w / 2, g.baseH)) return true
        for (b in l.BUTTON_BOXES.values) if (hits(b.cx - b.w / 2, b.cy - b.h / 2, b.cx + b.w / 2, b.cy + b.h / 2)) return true
        val ct = l.CONNECTION_TAP
        val (ox, oy) = ShopLayout.TAP_OFFSET_WIDE
        return hits(ct.first - ox, ct.second - oy, ct.first + ox, ct.second + oy)
    }

    /**
     * Placement for a session (SPEC 5.4): dock the full panel in a side bar that is at least as wide as the panel;
     * otherwise the compact row (or the Stop bubble) inside PANEL_SAFE_ZONE mapped to device px (Idle Forge: the
     * forge safe zone, rounded inwards, with a bubble no larger than the zone).
     */
    private fun placeForSession(g: Geometry) {
        val v = panel ?: return
        val p = lp ?: return
        val cap = capture ?: return
        val s = g.captureScale
        val left = (g.content.x / s).toInt()
        val right = ((g.content.x + g.content.w) / s).toInt()
        v.setForm(PanelView.Form.FULL)
        val (fw, fh) = v.measureForm(PanelView.Form.FULL)
        val margin = dp(4f)
        when {
            left >= fw + margin -> {
                allowed = IntRect(0, 0, left, cap.gameH)
                p.x = (left - fw) / 2
                p.y = dp(24f)
            }
            cap.gameW - right >= fw + margin -> {
                allowed = IntRect(right, 0, cap.gameW - right, cap.gameH)
                p.x = right + (cap.gameW - right - fw) / 2
                p.y = dp(24f)
            }
            sessionTool == Tool.IDLE_FORGE -> {
                val z = ForgeLayout.panelSafeZone(g.baseW)
                val a = g.toDevice(z.x0.toDouble(), z.y0.toDouble())
                val b = g.toDevice(z.x1.toDouble(), z.y1.toDouble())
                val zx = ceil(a.first).toInt(); val zy = ceil(a.second).toInt()
                val zw = floor(b.first).toInt() - zx; val zh = floor(b.second).toInt() - zy
                allowed = IntRect(zx, zy, zw, zh)
                v.fitCompact(zw, zh)
                v.fitBubble(minOf(zw, zh))
                val (cw, ch) = v.measureForm(PanelView.Form.COMPACT)
                v.setForm(if (cw <= zw && ch <= zh) PanelView.Form.COMPACT else PanelView.Form.BUBBLE)
                p.x = zx
                p.y = zy
            }
            sessionTool == Tool.REPEAT_BATTLE -> {
                val x0 = 180.0
                val x1 = g.baseW * 0.6
                val y0 = 6.0
                val y1 = 62.0
                val a = g.toDevice(x0, y0)
                val b = g.toDevice(x1, y1)
                val zx = ceil(a.first).toInt(); val zy = ceil(a.second).toInt()
                val zw = floor(b.first).toInt() - zx; val zh = floor(b.second).toInt() - zy
                allowed = IntRect(zx, zy, zw, zh)
                v.fitCompact(zw, zh)
                v.fitBubble(minOf(zw, zh))
                val (cw, ch) = v.measureForm(PanelView.Form.COMPACT)
                v.setForm(if (cw <= zw && ch <= zh) PanelView.Form.COMPACT else PanelView.Form.BUBBLE)
                p.x = zx
                p.y = zy
            }
            else -> {
                val z = ShopLayout.PANEL_SAFE_ZONE
                val a = g.toDevice(z.x0.toDouble(), z.y0.toDouble())
                val b = g.toDevice(z.x1.toDouble(), z.y1.toDouble())
                val zx = a.first.toInt(); val zy = a.second.toInt()
                val zw = (b.first - a.first).toInt(); val zh = (b.second - a.second).toInt()
                allowed = IntRect(zx, zy, zw, zh)
                v.fitCompact(zw, zh)          // fit both width and height inside PANEL_SAFE_ZONE
                val (cw, ch) = v.measureForm(PanelView.Form.COMPACT)
                v.setForm(if (cw <= zw && ch <= zh) PanelView.Form.COMPACT else PanelView.Form.BUBBLE)
                p.x = zx
                p.y = zy
            }
        }
        if (fh > cap.gameH) p.y = 0
        runCatching { wm?.updateViewLayout(v, p) }
    }

    // ------------------------------------------------------------------ panel callbacks
    override fun onOutsideTouch() = touchWatch.onOutsideTouch()

    override fun onDrag(dx: Int, dy: Int, done: Boolean) {
        val v = panel ?: return
        val p = lp ?: return
        if (!done) {
            p.x += dx; p.y += dy
            runCatching { wm?.updateViewLayout(v, p) }
            main.post { updatePanelRect(check = false) }
        } else {
            val idle = state == State.IDLE || state == State.DONE || state == State.FAILED
            clampPanel(save = idle)
        }
    }

    override fun onPanelLayout() {
        main.post {
            // A message grows the idle panel: pull it back on screen so Start stays reachable (not saved, so the
            // spot the user chose is kept). While running, only record the rect for the bot.
            if (state == State.IDLE || state == State.DONE || state == State.FAILED) clampPanel(save = false)
            else updatePanelRect()
        }
    }

    override fun onSettings() {
        if (sessionThread != null) return
        startActivity(Intent(this, MainActivity::class.java).setAction(MainActivity.ACTION_SETTINGS)
            // CLEAR_TOP + singleTop: reuse the existing main screen (onNewIntent), never stack a second one.
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
    }

    override fun onStart() {
        if (sessionThread != null) return
        if (Prefs.tool(this) == Tool.IDLE_FORGE) {
            // Idle Forge has no purchase settings to check: only the risk notice.
            if (!Prefs.riskAccepted(this)) {
                panel?.setMessage(ui.getString(R.string.risk_short) + "\n" + ui.getString(R.string.forge_locked_hint))
                return
            }
            startSession()
            return
        }
        if (Prefs.tool(this) == Tool.REPEAT_BATTLE) {
            if (!Prefs.riskAccepted(this)) {
                panel?.setMessage(ui.getString(R.string.risk_short) + "\n" + ui.getString(R.string.battle_locked_hint))
                return
            }
            startSession()
            return
        }
        val s = Prefs.load(this)
        val problem = when {
            s.riskAcceptedVersion < io.github.maiduchung2004.arkysuite.core.bot.Settings.RISK_VERSION ->
                ui.getString(R.string.risk_short)
            s.targets.isEmpty() -> ui.getString(R.string.err_no_targets)
            else -> null
        }
        if (problem != null) {
            noLimitAskedAt = 0L
            panel?.setMessage(problem + "\n" + ui.getString(R.string.buy_locked_hint))
            return
        }
        if (!s.limits.hasRefreshLimit && !Prefs.noLimitConfirmed(this)) {
            // No refresh / Skystone limit: the first Start asks on the panel, a second Start within
            // NO_LIMIT_CONFIRM_MS confirms (a tap sooner than STOP_DOUBLE_TAP_MS is an accidental double tap).
            val now = SystemClock.uptimeMillis()
            val since = now - noLimitAskedAt
            if (noLimitAskedAt == 0L || since > NO_LIMIT_CONFIRM_MS) {
                noLimitAskedAt = now
                panel?.setMessage(ui.getString(R.string.msg_no_limit_panel))
                return
            }
            if (since < STOP_DOUBLE_TAP_MS) return
            Prefs.setNoLimitConfirmed(this, true)
        }
        noLimitAskedAt = 0L
        startSession()
    }

    override fun onStop() = requestStop()

    override fun onClose() {
        if (sessionThread == null) shutdown(null, null) else requestStop()
    }

    /**
     * The user's Stop (panel, compact row, bubble, notification). First press = graceful: the bot finishes the round
     * in progress (scroll and buy) and stops instead of refreshing; before the bot exists the session ends at its next
     * check with nothing bought. Second press = stop now; a second press within [STOP_DOUBLE_TAP_MS] of the first is
     * an accidental double tap and is ignored. The status dot turns amber while the session stops.
     */
    private fun requestStop() {
        when (state) {
            State.RUNNING -> {
                state = State.STOPPING
                userStopped = true
                firstStopAt = SystemClock.uptimeMillis()
                bot?.stop()
                forgeBot?.stop()
                battleBot?.stop()
                notifTextId = when (sessionTool) {
                    Tool.IDLE_FORGE -> R.string.status_stopping_step
                    Tool.REPEAT_BATTLE -> R.string.status_stopping_battle
                    Tool.SECRET_SHOP -> R.string.status_stopping_round
                }
                panel?.setStatus(ui.getString(notifTextId))
                panel?.setDot(PanelView.Dot.STOPPING)
                panel?.setStopNow(true)
                updateNotification(stopNow = true)
            }
            State.STOPPING -> if (!stopNowRequested && SystemClock.uptimeMillis() - firstStopAt >= STOP_DOUBLE_TAP_MS) {
                stopNowRequested = true
                bot?.stopNow()
                forgeBot?.stopNow()
                battleBot?.stopNow()
                notifTextId = R.string.status_stopping
                panel?.setStatus(ui.getString(notifTextId))
                updateNotification(stopNow = true)
            }
            else -> {}
        }
    }

    /** Immediate stop of a session (service going away, capture or permission lost, screen off). */
    private fun stopSessionNow() {
        if (state == State.RUNNING || state == State.STOPPING) {
            state = State.STOPPING
            stopNowRequested = true
            bot?.stopNow()
            forgeBot?.stopNow()
            battleBot?.stopNow()
        }
    }

    // ------------------------------------------------------------------ sessions
    private fun startSession() {
        val cap = capture ?: return
        sessionActive = true
        sessionTool = Prefs.tool(this)
        panelTool = sessionTool
        if (sessionTool == Tool.IDLE_FORGE) { startForgeSession(cap); return }
        if (sessionTool == Tool.REPEAT_BATTLE) { startBattleSession(cap); return }
        val settings = Prefs.load(this)
        externalReason = null
        stopNowRequested = false
        userStopped = false
        showFp = Item.FRIENDSHIP in settings.targets
        state = State.RUNNING
        val v = panel
        v?.setTool(Tool.SECRET_SHOP)
        v?.setDot(PanelView.Dot.RUN)
        v?.setStatus(ui.getString(R.string.status_running))
        v?.setMessage(ui.getString(R.string.msg_starting))
        v?.clearCounters()
        v?.setCompact("0", "0", "0", "0", if (showFp) "0" else null)
        v?.setButtons(running = true, startOk = false)
        v?.setStopNow(false)
        val runId = beginRun(Tool.SECRET_SHOP)
        val t = Thread({ runSession(cap, settings, runId) }, "arkysuite-bot")
        sessionThread = t
        t.start()
    }

    /** Idle Forge: same steps as [startSession] with the forge counters. */
    private fun startForgeSession(cap: CaptureFrameSource) {
        val fs = Prefs.loadForge(this)
        externalReason = null
        stopNowRequested = false
        userStopped = false
        state = State.RUNNING
        val v = panel
        v?.setTool(Tool.IDLE_FORGE)
        v?.setDot(PanelView.Dot.RUN)
        v?.setStatus(ui.getString(R.string.status_running))
        v?.setMessage(ui.getString(R.string.msg_starting))
        v?.clearCounters()
        v?.setForgeCounters("0", "0", "0", "0", "0", "0")
        v?.setButtons(running = true, startOk = false)
        v?.setStopNow(false)
        val runId = beginRun(Tool.IDLE_FORGE)
        val t = Thread({ runForgeSession(cap, fs, runId) }, "arkysuite-bot")
        sessionThread = t
        t.start()
    }

    private fun startBattleSession(cap: CaptureFrameSource) {
        val bs = Prefs.loadBattle(this)
        externalReason = null
        stopNowRequested = false
        userStopped = false
        state = State.RUNNING
        val v = panel
        v?.setTool(Tool.REPEAT_BATTLE)
        v?.setDot(PanelView.Dot.RUN)
        v?.setStatus(ui.getString(R.string.status_running))
        v?.setMessage(ui.getString(R.string.msg_starting))
        v?.clearCounters()
        v?.setBattleCounters("0", "0")
        v?.setButtons(running = true, startOk = false)
        v?.setStopNow(false)
        val runId = beginRun(Tool.REPEAT_BATTLE)
        val t = Thread({ runBattleSession(cap, bs, runId) }, "arkysuite-bot")
        sessionThread = t
        t.start()
    }

    /** A new run id for [tool]'s session: stored as that tool's last started run (the Log tab of that tool finds
     *  its log even without a history row) and given to the live log. */
    private fun beginRun(tool: Tool): String {
        val runId = RunFiles.newRunId()
        Prefs.setLastRunId(this, tool, runId)
        LiveLog.startRun(runId)
        return runId
    }

    /** Run [block] on the main thread and wait for it (bot thread only). */
    private fun onMain(block: () -> Unit) {
        val latch = CountDownLatch(1)
        main.post { try { block() } finally { latch.countDown() } }
        latch.await(3, TimeUnit.SECONDS)
    }

    private fun runSession(cap: CaptureFrameSource, st: io.github.maiduchung2004.arkysuite.core.bot.Settings,
                           runId: String) {
        val log = AndroidBotLog(ui, runId) { e, text -> main.post { onLogLine(e, text) } }
        val diag = AndroidDiagSink(this, runId)
        var reason: StopReason
        var args: List<String> = emptyList()
        var stats: Stats? = null
        var limits: Limits? = null
        var ranBot = false
        try {
            // 1. Hide the panel so it cannot hide a bar or game pixels, then find the geometry.
            cap.resetGeometry()
            cap.panelRect = null
            onMain { panel?.visibility = View.INVISIBLE }
            Thread.sleep(HIDE_SETTLE_MS)
            traceCapture(log, cap)
            val g = waitGeometry(cap) ?: throw BotError(cap.lastProblem ?: StopReason.NO_CAPTURE, cap.lastProblemArgs)
            cap.lockGeometry(g)
            log.line(MonotonicClock.wallMs(), "TRACE", "(trace) geometry ${g.key} display ${cap.displayW}x${cap.displayH}")
            // 2. Place the panel for this geometry and record its rect (the bot never taps inside it).
            onMain { placeForSession(g); panel?.visibility = View.VISIBLE }
            Thread.sleep(PLACE_SETTLE_MS)
            onMain { updatePanelRect() }
            if (state == State.STOPPING) throw StopEarly()
            // 3. Vision for this geometry (WIDE: the WIDE balance rules, SPEC 2.3).
            val vision = RealShopVision.forGeometry(AssetsCache.get(), g)
            val io = BotIO(cap, AccessibilityTapper(A11yForegroundGate), A11yForegroundGate, touchWatch,
                MonotonicClock, ThreadSleeper, log, diag)
            limits = st.limits
            if (state == State.STOPPING) throw StopEarly()
            val b = ShopBot(io, vision, st.limits, Item.entries.filter { it in st.targets },
                onStats = { s -> val snap = s.snapshot(); main.post { onStats(snap, st.limits) } },
                noLimitConfirmed = Prefs.noLimitConfirmed(this),
                randomDelay = st.randomDelay,
                randomOffset = st.randomOffset)
            bot = b
            // A Stop between the check above and `bot = b` saw no bot to stop: never start it then.
            if (state == State.STOPPING) throw StopEarly()
            ranBot = true
            reason = b.run()
            args = b.stopArgs
            stats = b.stats.snapshot()
        } catch (e: StopEarly) {
            reason = StopReason.USER
            log.log(LogEvent(reason.key, emptyList(), Level.DONE, MonotonicClock.wallMs()))
        } catch (e: BotError) {
            reason = e.reason; args = e.args
            log.log(LogEvent(e.reason.key, e.args, Level.ERROR, MonotonicClock.wallMs()))
        } catch (e: InterruptedException) {
            reason = StopReason.USER
        } catch (e: Throwable) {
            reason = StopReason.UNEXPECTED; args = listOf(e.toString())
            log.log(LogEvent(reason.key, args, Level.ERROR, MonotonicClock.wallMs()))
        } finally {
            cap.unlockGeometry()
            cap.panelRect = null
        }
        externalReason?.let { if (it != reason && reason == StopReason.USER) reason = it }
        val st = stats
        var summary: String? = null
        if (ranBot && st != null) {
            summary = ui.getString(R.string.log_summary, Fmt.number(st.refreshes.toLong()),
                Fmt.number(st.skystoneSpent.toLong()), Fmt.number(st.goldSpent),
                Fmt.number((st.bought[Item.COVENANT] ?: 0).toLong()), Fmt.number((st.bought[Item.MYSTIC] ?: 0).toLong()),
                Fmt.number((st.bought[Item.FRIENDSHIP] ?: 0).toLong()),
                Strings.duration(ui, st.elapsedMs(MonotonicClock)))
            log.line(MonotonicClock.wallMs(), "DONE", summary)
            runCatching { RunFiles.appendHistory(this, runId, st, reason.key, MonotonicClock.nowMs()) }
        }
        log.close()                                 // flush the buffered trace lines of this run
        val reasonText = Strings.stop(ui, reason, args)
        Prefs.setLastRun(this, Tool.SECRET_SHOP, listOfNotNull(summary, reasonText).joinToString("\n"))
        runCatching { RunFiles.pruneRuns(this) }
        val end = EndView(Tool.SECRET_SHOP, reason, args, st, limits, null)
        main.post { onSessionEnd(end) }
    }

    /**
     * The Idle Forge session (SPEC 11): the geometry is found with ForgeLayout.WIDE_ANCHORS (full width on wide
     * screens), the panel goes to the forge safe zone, and IdleForgeBot locks its layout offsets itself.
     */
    private fun runForgeSession(cap: CaptureFrameSource, fs: Prefs.Forge, runId: String) {
        val log = AndroidBotLog(ui, runId) { e, text -> main.post { onLogLine(e, text) } }
        val diag = AndroidDiagSink(this, runId)
        var reason: StopReason
        var args: List<String> = emptyList()
        var stats: ForgeStats? = null
        var ranBot = false
        try {
            cap.wideAnchors = ForgeLayout.WIDE_ANCHORS
            cap.relockOnChange = true               // a portrait launcher / app while the game is away: go on after
            cap.resetGeometry()
            cap.panelRect = null
            onMain { panel?.visibility = View.INVISIBLE }
            Thread.sleep(HIDE_SETTLE_MS)
            traceCapture(log, cap)
            val g = waitGeometry(cap) ?: throw BotError(cap.lastProblem ?: StopReason.NO_CAPTURE, cap.lastProblemArgs)
            cap.lockGeometry(g)
            log.line(MonotonicClock.wallMs(), "TRACE", "(trace) geometry ${g.key} display ${cap.displayW}x${cap.displayH}")
            onMain { placeForSession(g); panel?.visibility = View.VISIBLE }
            Thread.sleep(PLACE_SETTLE_MS)
            onMain { updatePanelRect() }
            if (state == State.STOPPING) throw StopEarly()
            val vision = RealForgeVision(ForgeAssetsCache.get())
            val io = BotIO(cap, AccessibilityTapper(A11yForegroundGate), A11yForegroundGate, touchWatch,
                MonotonicClock, ThreadSleeper, log, diag)
            if (state == State.STOPPING) throw StopEarly()
            val b = IdleForgeBot(io, vision, fs.settings,
                onStats = { s -> val snap = s.snapshot(); main.post { onForgeStats(snap) } },
                randomDelay = fs.randomDelay,
                randomOffset = fs.randomOffset,
                dayStore = Prefs.forgeDayStore(this))
            forgeBot = b
            // A Stop between the check above and `forgeBot = b` saw no bot to stop: never start it then.
            if (state == State.STOPPING) throw StopEarly()
            ranBot = true
            reason = b.run()
            args = b.stopArgs
            stats = b.stats.snapshot()
        } catch (e: StopEarly) {
            reason = StopReason.USER
            log.log(LogEvent(reason.key, emptyList(), Level.DONE, MonotonicClock.wallMs()))
        } catch (e: BotError) {
            reason = e.reason; args = e.args
            log.log(LogEvent(e.reason.key, e.args, Level.ERROR, MonotonicClock.wallMs()))
        } catch (e: InterruptedException) {
            reason = StopReason.USER
        } catch (e: Throwable) {
            reason = StopReason.UNEXPECTED; args = listOf(e.toString())
            log.log(LogEvent(reason.key, args, Level.ERROR, MonotonicClock.wallMs()))
        } finally {
            cap.unlockGeometry()
            cap.panelRect = null
            cap.wideAnchors = emptyMap()
            cap.relockOnChange = false
        }
        externalReason?.let { if (it != reason && reason == StopReason.USER) reason = it }
        val st = stats
        var summary: String? = null
        if (ranBot && st != null) {
            summary = ui.getString(R.string.log_forge_summary, Fmt.number(st.sold.toLong()),
                Fmt.number(st.upgrades.toLong()), Fmt.number(st.fevers.toLong()), Fmt.number(st.challenges.toLong()),
                Fmt.number(st.challengeFails.toLong()), Fmt.number(st.missions.toLong()), Fmt.number(st.requests.toLong()),
                Strings.duration(ui, st.elapsedMs(MonotonicClock)))
            log.line(MonotonicClock.wallMs(), "DONE", summary)
            runCatching { RunFiles.appendForgeHistory(this, runId, st, reason.key) }
        }
        log.close()
        val reasonText = Strings.stop(ui, reason, args)
        Prefs.setLastRun(this, Tool.IDLE_FORGE, listOfNotNull(summary, reasonText).joinToString("\n"))
        runCatching { RunFiles.pruneRuns(this) }
        val end = EndView(Tool.IDLE_FORGE, reason, args, null, null, st)
        main.post { onSessionEnd(end) }
    }

    private fun runBattleSession(cap: CaptureFrameSource, bs: BattleSettings, runId: String) {
        val log = AndroidBotLog(ui, runId) { e, text -> main.post { onLogLine(e, text) } }
        val diag = AndroidDiagSink(this, runId)
        var reason: StopReason
        var args: List<String> = emptyList()
        var stats = BattleStats()
        var ranBot = false
        val startMs = MonotonicClock.nowMs()
        try {
            cap.wideAnchors = BattleLayout.WIDE_ANCHORS
            cap.relockOnChange = true
            cap.resetGeometry()
            cap.panelRect = null
            onMain { panel?.visibility = View.INVISIBLE }
            Thread.sleep(HIDE_SETTLE_MS)
            traceCapture(log, cap)
            val g = waitGeometry(cap) ?: throw BotError(cap.lastProblem ?: StopReason.NO_CAPTURE, cap.lastProblemArgs)
            cap.lockGeometry(g)
            log.line(MonotonicClock.wallMs(), "TRACE", "(trace) geometry ${g.key} display ${cap.displayW}x${cap.displayH}")
            onMain { placeForSession(g); panel?.visibility = View.VISIBLE }
            Thread.sleep(PLACE_SETTLE_MS)
            onMain { updatePanelRect() }
            if (state == State.STOPPING) throw StopEarly()
            val io = BotIO(cap, AccessibilityTapper(A11yForegroundGate), A11yForegroundGate, touchWatch,
                MonotonicClock, ThreadSleeper, log, diag)
            if (state == State.STOPPING) throw StopEarly()
            val b = BattleBot(io, bs, onStats = { s ->
                stats = s
                main.post { onBattleStats(s) }
            })
            battleBot = b
            if (state == State.STOPPING) throw StopEarly()
            ranBot = true
            reason = b.run()
            args = b.stopArgs
        } catch (e: StopEarly) {
            reason = StopReason.USER
            log.log(LogEvent(reason.key, emptyList(), Level.DONE, MonotonicClock.wallMs()))
        } catch (e: BotError) {
            reason = e.reason; args = e.args
            log.log(LogEvent(e.reason.key, e.args, Level.ERROR, MonotonicClock.wallMs()))
        } catch (e: InterruptedException) {
            reason = StopReason.USER
        } catch (e: Throwable) {
            reason = StopReason.UNEXPECTED; args = listOf(e.toString())
            log.log(LogEvent(reason.key, args, Level.ERROR, MonotonicClock.wallMs()))
        } finally {
            cap.unlockGeometry()
            cap.panelRect = null
            cap.wideAnchors = emptyMap()
            cap.relockOnChange = false
        }
        externalReason?.let { if (it != reason && reason == StopReason.USER) reason = it }
        val elapsedMs = (MonotonicClock.nowMs() - startMs).coerceAtLeast(0L)
        var summary: String? = null
        if (ranBot) {
            summary = ui.getString(R.string.log_battle_summary, Fmt.number(stats.runs.toLong()),
                Fmt.number(stats.leif.toLong()), Strings.duration(ui, elapsedMs))
            log.line(MonotonicClock.wallMs(), "DONE", summary)
            runCatching { RunFiles.appendBattleHistory(this, runId, stats, reason.key, elapsedMs) }
        }
        log.close()
        val reasonText = Strings.stop(ui, reason, args)
        Prefs.setLastRun(this, Tool.REPEAT_BATTLE, listOfNotNull(summary, reasonText).joinToString("\n"))
        runCatching { RunFiles.pruneRuns(this) }
        val end = EndView(Tool.REPEAT_BATTLE, reason, args, null, null, null, stats)
        main.post { onSessionEnd(end) }
    }

    private class StopEarly : Exception()

    /** Session start trace (before the geometry search, so a failed search still has it): the capture size, the
     *  display as reported now, its mode (physical px) and density, and the phone make, model and Android version (no
     *  personal data). */
    private fun traceCapture(log: AndroidBotLog, cap: CaptureFrameSource) {
        val d = displayInfo()
        val mode = runCatching {
            getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).mode
                .let { "${it.physicalWidth}x${it.physicalHeight}" }
        }.getOrDefault("?")
        log.line(MonotonicClock.wallMs(), "TRACE",
            "(trace) capture ${cap.capW}x${cap.capH} display ${d.w}x${d.h} rot ${d.rotation} mode $mode " +
                "dpi ${d.dpi} device ${Build.MANUFACTURER} ${Build.MODEL} Android ${Build.VERSION.RELEASE} " +
                "(SDK ${Build.VERSION.SDK_INT})")
    }

    /** Grab until the frame source finds a geometry (5 s). BotErrors (TOO_SMALL...) pass through. */
    private fun waitGeometry(cap: CaptureFrameSource): Geometry? {
        val end = MonotonicClock.nowMs() + GEOMETRY_WAIT_MS
        while (MonotonicClock.nowMs() < end) {
            if (state == State.STOPPING) throw StopEarly()
            cap.grab()
            cap.geometry?.let { return it }
            Thread.sleep(200)
        }
        return null
    }

    private fun onSessionEnd(end: EndView) {
        val reason = end.reason
        sessionThread = null
        sessionActive = false
        bot = null
        forgeBot = null
        battleBot = null
        allowed = null
        state = if (reason.isError) State.FAILED else State.DONE
        lastEnd = end
        stopNowRequested = false
        applyLanguageIfChanged()                     // language changed during the run: panel + texts in the new one
        val reasonText = Strings.stop(ui, reason, end.args)
        notifTextId = R.string.notif_running
        updateNotification(stopNow = false)
        // Sound and result notification only when the run ended by itself (done or error), never after the user's
        // Stop, unless that run still ended with an error.
        val announce = reason != StopReason.USER && (reason.isError || !userStopped)
        userStopped = false
        if (announce) postResult(reason.isError, reasonText)
        if (!showEnd(end)) return
        if (announce && Prefs.load(this).soundEnabled) SoundAlert.play(this, reason.isError)
    }

    /** Show a finished run on the full panel (result, counters, red dot on an error); false without a panel. */
    private fun showEnd(end: EndView): Boolean {
        val v = panel ?: return false
        v.visibility = View.VISIBLE
        v.setForm(PanelView.Form.FULL)
        v.setStopNow(false)
        val s = Prefs.load(this)
        lp?.let { it.x = if (s.panelX >= 0) s.panelX else dp(16f); it.y = if (s.panelY >= 0) s.panelY else dp(72f) }
        clampPanel(save = false)
        showEndTexts(v, end)
        return true
    }

    /** The result part of [showEnd]: counters, status line and dot of the finished run [end]. */
    private fun showEndTexts(v: PanelView, end: EndView) {
        val reason = end.reason
        if (end.st != null && end.limits != null) onStats(end.st, end.limits)
        end.forgeStats?.let { onForgeStats(it) }
        end.battleStats?.let { onBattleStats(it) }
        showIdle(ui.getString(if (reason.isError) R.string.status_failed else R.string.status_done),
            Strings.stop(ui, reason, end.args))
        v.setDot(if (reason.isError) PanelView.Dot.ERROR else PanelView.Dot.IDLE)
    }

    /** The kept result of the last run, only while it belongs to the tool picked now (Prefs "tool"). */
    private fun lastEndForTool(): EndView? =
        lastEnd?.takeIf { (state == State.DONE || state == State.FAILED) && it.tool == Prefs.tool(this) }

    /** The main screen closed (no run): re-read its settings. If it switched the tool, the panel shows that tool's
     *  last result when the kept one is of that tool, else its idle state, never the other tool's result. */
    private fun refreshIdlePanel(v: PanelView) {
        if (Prefs.tool(this) == panelTool) { updateIdlePlan(v, Prefs.load(this)); return }
        val end = lastEndForTool()
        if (end != null) { showEndTexts(v, end); return }
        v.clearCounters()
        showIdle(null, null)
    }

    /** The app language changed while the panel was open (the main screen's menu): rebuild the panel and the
     *  notification in the new language, keeping the last result. Never during a run: applied when it ends. */
    private fun applyLanguageIfChanged() {
        val lang = Prefs.sp(this).getString(Prefs.LANGUAGE, "system") ?: "system"
        if (lang == uiLang || sessionThread != null) return
        uiLang = lang
        ui = Strings.localized(this)
        updateNotification(stopNow = false)
        if (panel == null) return
        removePanel()
        addPanel()
        lastEndForTool()?.let { showEnd(it) }
    }

    private fun showIdle(status: String?, message: String?) {
        val v = panel ?: return
        val startOk = updateIdlePlan(v, Prefs.load(this))
        val locked = when (Prefs.tool(this)) {
            Tool.IDLE_FORGE -> R.string.forge_locked_hint
            Tool.REPEAT_BATTLE -> R.string.battle_locked_hint
            Tool.SECRET_SHOP -> R.string.onb_done
        }
        v.setStatusAndMessage(status ?: ui.getString(R.string.status_idle),
            message ?: if (startOk) null else ui.getString(locked))
        if (status == null) v.setDot(PanelView.Dot.IDLE)
    }

    private fun updateIdlePlan(v: PanelView, s: io.github.maiduchung2004.arkysuite.core.bot.Settings): Boolean {
        val tool = Prefs.tool(this)
        v.setTool(tool)
        panelTool = tool
        if (tool == Tool.IDLE_FORGE) {
            val startOk = Prefs.riskAccepted(this)
            v.setButtons(running = false, startOk = startOk)
            v.setPlanText(ui.getString(R.string.forge_plan, forgeJobsText(Prefs.loadForge(this).settings)))
            return startOk
        }
        if (tool == Tool.REPEAT_BATTLE) {
            val startOk = Prefs.riskAccepted(this)
            v.setButtons(running = false, startOk = startOk)
            val bs = Prefs.loadBattle(this)
            val runsText = if (bs.runs > 0) Fmt.number(bs.runs.toLong()) else ui.getString(R.string.ph_no_limit)
            val modeText = ui.getString(if (bs.story) R.string.battle_mode_story else R.string.battle_mode_repeat)
            v.setPlanText(ui.getString(R.string.battle_plan, runsText, modeText))
            return startOk
        }
        val startOk = s.riskAcceptedVersion >= io.github.maiduchung2004.arkysuite.core.bot.Settings.RISK_VERSION &&
            s.targets.isNotEmpty()
        v.setButtons(running = false, startOk = startOk)
        val items = Item.entries.filter { it in s.targets }
        val l = s.limits
        val cap = if (l.hasRefreshLimit) ui.getString(R.string.sky_equiv,
            Fmt.number(l.refreshCap.toLong() * REFRESH_COST)) else ui.getString(R.string.sky_equiv, "∞")
        v.setPlan(items, cap)
        return startOk
    }

    private fun onLogLine(e: LogEvent, text: String) {
        if (e.level == Level.TRACE || e.key == "trace") return
        val v = panel ?: return
        v.setMessage(text)
    }

    /** The Idle Forge tasks that are on, in the app language (log_forge_job_*), for the idle plan line. */
    private fun forgeJobsText(c: io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings): String {
        val ids = buildList {
            if (c.sell) add(R.string.log_forge_job_sell)
            if (c.upgrade) add(R.string.log_forge_job_upgrade)
            if (c.challenge) add(R.string.log_forge_job_challenge)
            if (c.fever) add(R.string.log_forge_job_fever)
            if (c.missions) add(R.string.log_forge_job_missions)
            if (c.requests) add(R.string.log_forge_job_requests)
        }
        return if (ids.isEmpty()) ui.getString(R.string.log_forge_job_none) else ids.joinToString(", ") { ui.getString(it) }
    }

    private fun onForgeStats(s: ForgeStats) {
        val v = panel ?: return
        v.setForgeCounters(Fmt.number(s.sold.toLong()), Fmt.number(s.upgrades.toLong()), Fmt.number(s.fevers.toLong()),
            Fmt.number(s.challenges.toLong()), Fmt.number(s.missions.toLong()), Fmt.number(s.requests.toLong()))
    }

    private fun onBattleStats(s: BattleStats) {
        val v = panel ?: return
        v.setBattleCounters(Fmt.number(s.runs.toLong()), Fmt.number(s.leif.toLong()))
    }

    private fun fmt(n: Long?): String = if (n == null) ui.getString(R.string.unknown_value) else Fmt.number(n)

    private fun onStats(s: Stats, limits: Limits) {
        val v = panel ?: return
        val (_, _, total) = RunEstimate.of(s, limits, MonotonicClock)
        val capText = "${s.refreshes}/${total ?: "∞"}"
        val skySpent = Fmt.number(s.skystoneSpent.toLong())
        val skyDelta = if (s.skystoneSpent > 0) "−$skySpent" else "0"
        val c = Fmt.number((s.bought[Item.COVENANT] ?: 0).toLong())
        val m = Fmt.number((s.bought[Item.MYSTIC] ?: 0).toLong())
        val f = if (showFp) Fmt.number((s.bought[Item.FRIENDSHIP] ?: 0).toLong()) else null
        v.setCounters(capText, skyDelta, c, m, f, fmt(s.gold), fmt(s.skystone))
        v.setCompact(capText, skySpent, c, m, f)
    }

    // ------------------------------------------------------------------ shutdown
    /** Stop everything (SPEC 5.3 step 6): stop the session, join it (15 s), release capture and panel, stop. */
    private fun shutdown(userMessage: String?, reason: StopReason?) {
        if (shuttingDown) return
        shuttingDown = true
        externalReason = reason
        stopSessionNow()
        if (userMessage != null) {
            Prefs.setLastRun(this, if (sessionThread != null) sessionTool else Prefs.tool(this), userMessage)
            Toast.makeText(ui, ui.getString(R.string.app_name) + ": " + userMessage, Toast.LENGTH_LONG).show()
        }
        val t = sessionThread
        Thread {
            runCatching { t?.join(JOIN_MS) }
            main.post { finishService() }
        }.start()
    }

    private fun finishService() {
        TapService.lostListeners.remove(a11yLost)
        if (screenReceiverOn) { runCatching { unregisterReceiver(screenReceiver) }; screenReceiverOn = false }
        runCatching { getSystemService(DisplayManager::class.java).unregisterDisplayListener(displayListener) }
        if (configCallbacksOn) { runCatching { windowCtx?.unregisterComponentCallbacks(configCallbacks) }; configCallbacksOn = false }
        removePanel()
        shuttingDown = true
        runCatching { projection?.unregisterCallback(projectionCallback) }
        capture?.release()          // releases VirtualDisplay, ImageReader and stops the projection
        capture = null
        projection = null
        running = false
        sessionActive = false
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        settingsVisibility = null
        if (running) {
            stopSessionNow()
            finishService()
        }
        super.onDestroy()
    }

    /** Plain sleeps on the bot thread. */
    private object ThreadSleeper : Sleeper {
        override fun sleep(ms: Long) { if (ms > 0) Thread.sleep(ms) }
    }

    companion object {
        internal var settingsVisibility: ((Boolean) -> Unit)? = null
        const val ACTION_START = "io.github.maiduchung2004.arkysuite.START"
        const val ACTION_STOP = "io.github.maiduchung2004.arkysuite.STOP"
        const val EXTRA_CODE = "result_code"
        const val EXTRA_DATA = "result_data"
        private const val CHANNEL = "run"
        private const val CHANNEL_DONE = "run_done"
        private const val CHANNEL_ERROR = "run_error"
        private const val NOTIF_ID = 1
        private const val NOTIF_RESULT_ID = 2
        /** A second Stop (or no-limit Start) sooner than this after the first is an accidental double tap (ignored). */
        private const val STOP_DOUBLE_TAP_MS = 700L
        /** A second panel Start within this time after msg_no_limit_panel confirms running with no limit. */
        private const val NO_LIMIT_CONFIRM_MS = 10_000L
        private const val HIDE_SETTLE_MS = 400L
        private const val PLACE_SETTLE_MS = 300L
        private const val GEOMETRY_WAIT_MS = 5_000L
        private const val JOIN_MS = 15_000L

        /** True while the overlay (capture + panel) is up. */
        @Volatile var running = false
            private set

        /** True from Start until the session ended (the main screen does not switch tools meanwhile). */
        @Volatile var sessionActive = false
            private set
    }
}

/** Idle Forge templates, loaded once per process on a background thread (like [AssetsCache]). */
object ForgeAssetsCache {
    @Volatile private var assets: ForgeAssets? = null

    fun get(): ForgeAssets = assets ?: synchronized(this) { assets ?: ForgeAssets.load().also { assets = it } }

    fun preload() {
        if (assets == null) Thread({ runCatching { get() } }, "arkysuite-assets").start()
    }
}

/** ShopAssets are loaded once per process (digits.bin is about 1.5 MB) on a background thread. */
object AssetsCache {
    @Volatile private var assets: ShopAssets? = null

    fun get(): ShopAssets = assets ?: synchronized(this) { assets ?: ShopAssets.load().also { assets = it } }

    fun preload() {
        if (assets == null) Thread({ runCatching { get() } }, "arkysuite-assets").start()
    }
}
