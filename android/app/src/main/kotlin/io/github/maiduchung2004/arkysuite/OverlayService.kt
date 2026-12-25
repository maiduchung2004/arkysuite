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
import android.provider.Settings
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
import io.github.maiduchung2004.arkysuite.core.battle.BattleAssets
import io.github.maiduchung2004.arkysuite.core.battle.BattleBot
import io.github.maiduchung2004.arkysuite.core.battle.BattleSettings
import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.NoLimitAction
import io.github.maiduchung2004.arkysuite.core.bot.NoLimitConfirmGate
import io.github.maiduchung2004.arkysuite.core.bot.OverlayStartOutcome
import io.github.maiduchung2004.arkysuite.core.bot.OverlayStartTracker
import io.github.maiduchung2004.arkysuite.core.bot.REFRESH_COST
import io.github.maiduchung2004.arkysuite.core.bot.RunEstimate
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.SessionStopController
import io.github.maiduchung2004.arkysuite.core.bot.ShopBot
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.Stats
import io.github.maiduchung2004.arkysuite.core.bot.StopAction
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.ToolRules
import io.github.maiduchung2004.arkysuite.core.bot.trace
import io.github.maiduchung2004.arkysuite.core.draft.DraftEnd
import io.github.maiduchung2004.arkysuite.core.draft.words
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.feedback.RunEnd
import io.github.maiduchung2004.arkysuite.core.feedback.StartFailure
import io.github.maiduchung2004.arkysuite.core.forge.ForgeAssets
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLayout
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.forge.RealForgeVision
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthAssets
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthBot
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthLayout
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthSettings
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import io.github.maiduchung2004.arkysuite.core.labyrinth.RealLabyrinthVision
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.text.NumFmt
import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import io.github.maiduchung2004.arkysuite.core.battle.BattleLayout
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.ceil
import kotlin.math.floor

internal class BotThread(val tool: Tool, body: () -> Unit) : Thread(body, "arkysuite-bot")

class OverlayService : Service(), PanelView.Listener {

    private enum class State { IDLE, RUNNING, STOPPING, DONE, FAILED }

    private val main = Handler(Looper.getMainLooper())
    private lateinit var ui: Context
    private var uiLang = ""
    private class EndView(val tool: Tool, val reason: StopReason, val args: List<String>, val st: Stats?,
                          val limits: Limits?, val forgeStats: ForgeStats?, val battleStats: BattleStats? = null,
                          val labyrinthStats: LabyrinthStats? = null)
    private var lastEnd: EndView? = null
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
    @Volatile private var labyrinthBot: LabyrinthBot? = null
    @Volatile private var draft: DraftSession? = null
    @Volatile private var sessionTool = Tool.SECRET_SHOP
    @Volatile private var externalReason: StopReason? = null
    private val stopCtrl = SessionStopController()
    private val noLimitGate = NoLimitConfirmGate()
    private var notifTextId = R.string.notif_running
    private var showFp = false
    @Volatile private var shuttingDown = false
    private var dndPrevFilter: Int? = null

    private var allowed: IntRect? = null

    private var screenReceiverOn = false
    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context?, i: Intent?) {
            if (!shuttingDown && i?.action == Intent.ACTION_SCREEN_OFF) {
                capture?.stopReason = StopReason.SCREEN_OFF
                shutdown(Strings.stop(ui, StopReason.SCREEN_OFF), StopReason.SCREEN_OFF)
            }
        }
    }

    private var connectionId = 0L
    private var pendingStartReqId = 0L
    private var finished = false
    private val a11yLost = Runnable {
        if (!shuttingDown) {
            val reason = StopReason.A11Y_DISCONNECTED
            externalReason = reason
            capture?.stopReason = reason
            shutdown(null, reason)
        }
    }

    private val projectionCallback = object : MediaProjection.Callback() {
        override fun onCapturedContentResize(width: Int, height: Int) {
            invalidateDisplayInfo()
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
            invalidateDisplayInfo()
            checkResize()
        }
    }

    private val configCallbacks = object : ComponentCallbacks {
        override fun onConfigurationChanged(newConfig: Configuration) {
            invalidateDisplayInfo()
            checkResize()
        }
        @Deprecated("Deprecated in Java")
        override fun onLowMemory() {}
    }
    private var configCallbacksOn = false
    private var resizePosted = false

    private fun checkResize() {
        resizePosted = false
        val cap = capture ?: return
        val d = displayInfo(force = true)
        if (cap.resize(d.w, d.h, d.dpi, d.rotation)) {
            clampPanel(save = state == State.IDLE || state == State.DONE || state == State.FAILED)
        }
        draft?.screenChanged()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ui = Strings.localized(this)
        uiLang = Strings.appLang(this)
        settingsVisibility = { visible ->
            draft?.settingsShown(visible)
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
                if (sessionThread != null) requestStop() else shutdown(null, null)
            }
            ACTION_START -> {
                startInForeground()
                val reqId = intent.getLongExtra(EXTRA_START_REQUEST, 0L)
                if (shuttingDown) {
                    Toast.makeText(ui, R.string.overlay_closing, Toast.LENGTH_SHORT).show()
                    startTracker.report(reqId, OverlayStartOutcome.FAILED)
                    return START_NOT_STICKY
                }
                if (running) {
                    startTracker.report(reqId, if (panelAttached) OverlayStartOutcome.OPENED else OverlayStartOutcome.FAILED)
                    return START_NOT_STICKY
                }
                pendingStartReqId = reqId
                connectionId = intent.getLongExtra(EXTRA_CONNECTION, 0L)
                if (!mayRun()) {
                    Toast.makeText(ui, R.string.msg_a11y_interrupted, Toast.LENGTH_LONG).show()
                    finishService()
                    return START_NOT_STICKY
                }
                if (!Settings.canDrawOverlays(this)) {
                    Toast.makeText(ui, R.string.err_overlay_permission, Toast.LENGTH_LONG).show()
                    finishService()
                    return START_NOT_STICKY
                }
                val code = intent.getIntExtra(EXTRA_CODE, 0)
                val data = IntentCompat.getParcelableExtra(intent, EXTRA_DATA, Intent::class.java)
                val mpm = getSystemService(MediaProjectionManager::class.java)
                val p = try { if (data != null) mpm.getMediaProjection(code, data) else null } catch (e: Exception) {
                    startFailed("getMediaProjection", e)
                    null
                }
                if (p == null) {
                    Toast.makeText(ui, R.string.capture_denied, Toast.LENGTH_LONG).show()
                    finishService()
                    return START_NOT_STICKY
                }
                running = true
                projection = p
                p.registerCallback(projectionCallback, main)
                setUpWindowContext()
                val cap = CaptureFrameSource()
                capture = cap
                cap.realSize = { displayInfo().let { Pair(it.w, it.h) } }
                cap.onMismatch = {
                    main.post { if (!resizePosted) { resizePosted = true; main.post { checkResize() } } }
                }
                getSystemService(DisplayManager::class.java).registerDisplayListener(displayListener, main)
                windowCtx?.let { if (it !== this) { it.registerComponentCallbacks(configCallbacks); configCallbacksOn = true } }
                val d = displayInfo()
                try {
                    cap.start(p, d.w, d.h, d.dpi, d.rotation)
                } catch (e: Exception) {
                    startFailed("capture start", e)
                    shutdown(Strings.stop(ui, StopReason.NO_CAPTURE), StopReason.NO_CAPTURE)
                    return START_NOT_STICKY
                }
                ContextCompat.registerReceiver(this, screenReceiver, IntentFilter(Intent.ACTION_SCREEN_OFF),
                    ContextCompat.RECEIVER_NOT_EXPORTED)
                screenReceiverOn = true
                if (Prefs.tool(this) == Tool.DRAFT_HELPER) {
                    if (!startDraft(cap)) {
                        val msgRes = if (Settings.canDrawOverlays(this)) R.string.err_overlay_open
                            else R.string.err_overlay_permission
                        shutdown(ui.getString(msgRes), null)
                    }
                    return START_NOT_STICKY
                }
                TapService.lostListeners.add(a11yLost)
                if (!mayRun()) {
                    a11yLost.run()
                    return START_NOT_STICKY
                }
                val added = addPanel("add panel") {
                    A11yForegroundGate.reload(this)
                    when (Prefs.tool(this)) {
                        Tool.IDLE_FORGE -> ForgeAssetsCache.preload()
                        Tool.SECRET_SHOP -> AssetsCache.preload()
                        Tool.REPEAT_BATTLE -> Thread({ ignoreErrors { BattleAssets.shared } }, "arkysuite-assets").start()
                        Tool.LABYRINTH -> Thread({ ignoreErrors { LabyrinthAssets.shared } }, "arkysuite-assets").start()
                        Tool.DRAFT_HELPER -> Unit
                    }
                    completeStart(OverlayStartOutcome.OPENED)
                }
                if (!added) {
                    val msgRes = if (Settings.canDrawOverlays(this)) R.string.err_overlay_open
                        else R.string.err_overlay_permission
                    shutdown(ui.getString(msgRes), null)
                    return START_NOT_STICKY
                }
                main.post { checkResize() }
            }
            else -> if (!running) stopSelf()
        }
        return START_NOT_STICKY
    }

    private fun startInForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL,
            ui.getString(R.string.notif_channel), NotificationManager.IMPORTANCE_LOW))
        nm.deleteNotificationChannel(LEGACY_CHANNEL_DONE)
        nm.deleteNotificationChannel(LEGACY_CHANNEL_ERROR)
        for ((id, name) in listOf(
            CHANNEL_DONE to R.string.notif_channel_done,
            CHANNEL_ERROR to R.string.notif_channel_error)) {
            nm.createNotificationChannel(NotificationChannel(id, ui.getString(name),
                NotificationManager.IMPORTANCE_LOW).apply {
                setSound(null, null)
                enableVibration(false)
            })
        }
        ServiceCompat.startForeground(this, NOTIF_ID, notification(stopNow = false),
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION else 0)
    }

    private fun updateNotification(stopNow: Boolean) {
        if (!running || shuttingDown) return
        ignoreErrors { getSystemService(NotificationManager::class.java).notify(NOTIF_ID, notification(stopNow)) }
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
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setSilent(true)
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        ignoreErrors { getSystemService(NotificationManager::class.java).notify(NOTIF_RESULT_ID, n) }
    }

    private fun setUpWindowContext() {
        val ctx: Context = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val d = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
            createDisplayContext(d).createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null)
        } else this
        windowCtx = ctx
        wm = ctx.getSystemService(WindowManager::class.java)
    }

    private data class DisplayInfo(val w: Int, val h: Int, val dpi: Int, val rotation: Int)
    @Volatile private var cachedDisplay: DisplayInfo? = null
    @Volatile private var cachedDisplayAt = 0L

    private fun invalidateDisplayInfo() {
        cachedDisplay = null
        cachedDisplayAt = 0L
    }

    private fun displayInfo(force: Boolean = false): DisplayInfo {
        val now = SystemClock.uptimeMillis()
        if (!force) {
            val cached = cachedDisplay
            if (cached != null && now - cachedDisplayAt < DISPLAY_CACHE_MS) return cached
        }
        val d = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
        val p = Point()
        val m = DisplayMetrics()
        @Suppress("DEPRECATION")
        d.getRealSize(p)
        @Suppress("DEPRECATION")
        d.getRealMetrics(m)
        return DisplayInfo(p.x, p.y, m.densityDpi, d.rotation).also {
            cachedDisplay = it
            cachedDisplayAt = now
        }
    }

    private fun setKeepScreenOn(on: Boolean) {
        val v = panel ?: return
        val p = lp ?: return
        val nextFlags = if (on) p.flags or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        else p.flags and WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON.inv()
        val nextBright = if (on && Prefs.dimScreen(this)) DIM_BRIGHTNESS
        else WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        if (nextFlags == p.flags && nextBright == p.screenBrightness) return
        p.flags = nextFlags
        p.screenBrightness = nextBright
        ignoreErrors { wm?.updateViewLayout(v, p) }
    }

    private fun dp(v: Float) = (v * resources.displayMetrics.density).toInt()

    private fun addPanel(step: String, onAttached: (() -> Unit)? = null): Boolean {
        if (!Settings.canDrawOverlays(this)) return false
        val ctx = windowCtx ?: return false
        val manager = wm ?: return false
        val v = PanelView(Strings.localized(ctx), this)
        val s = Prefs.load(this)
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH or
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
        try {
            manager.addView(v, params)
        } catch (e: Exception) {
            startFailed(step, e)
            return false
        }
        panel = v
        lp = params
        touchWatch.attached = true
        showIdle(null, null)
        main.post { clampPanel(save = false) }
        if (v.isAttachedToWindow) {
            onPanelAttached(v, onAttached)
        } else {
            v.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
                override fun onViewAttachedToWindow(view: View) {
                    view.removeOnAttachStateChangeListener(this)
                    onPanelAttached(view, onAttached)
                }

                override fun onViewDetachedFromWindow(view: View) {
                    view.removeOnAttachStateChangeListener(this)
                }
            })
        }
        return true
    }

    private fun onPanelAttached(view: View, onAttached: (() -> Unit)?) {
        if (shuttingDown || finished || panel !== view) return
        if (!mayRun()) {
            a11yLost.run()
            return
        }
        if (!Settings.canDrawOverlays(this)) {
            shutdown(ui.getString(R.string.err_overlay_permission), null)
            return
        }
        panelAttached = true
        onAttached?.invoke()
    }

    private fun startFailed(step: String, error: Exception) {
        ignoreErrors { Prefs.setLastStartFailure(this, StartFailure.of(MonotonicClock.wallMs(), step, error)) }
        ErrorReports.report(this, Prefs.tool(this), error)
    }

    private fun completeStart(outcome: OverlayStartOutcome) {
        val req = pendingStartReqId
        if (req == 0L) return
        pendingStartReqId = 0L
        startTracker.report(req, outcome)
    }

    private fun removePanel() {
        touchWatch.attached = false
        panelAttached = false
        val v = panel ?: return
        panel = null
        ignoreErrors { wm?.removeViewImmediate(v) }
    }

    private fun clampPanel(save: Boolean) {
        val v = panel ?: return
        val p = lp ?: return
        val cap = capture ?: return
        val (pw, ph) = v.measureForm(v.form)
        val a = allowed ?: IntRect(0, 0, cap.displayW, cap.displayH)
        p.x = p.x.coerceIn(a.x, maxOf(a.x, a.x + a.w - pw))
        p.y = p.y.coerceIn(a.y, maxOf(a.y, a.y + a.h - ph))
        ignoreErrors { wm?.updateViewLayout(v, p) }
        if (save) Prefs.savePanelPos(this, p.x, p.y)
        main.postDelayed({ updatePanelRect() }, 120)
    }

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
            Tool.REPEAT_BATTLE, Tool.LABYRINTH, Tool.DRAFT_HELPER -> false
            Tool.SECRET_SHOP -> panelCoversShop(r, g)
        }
        if (check && covers) cap.panelBlocked = true
    }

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
            sessionTool == Tool.IDLE_FORGE -> placeInZone(v, p, g, ForgeLayout.panelSafeZone(g.baseW), inwardRound = true, fitBubble = true)
            sessionTool == Tool.REPEAT_BATTLE -> placeInZone(v, p, g, BattleLayout.panelSafeZone(g.baseW), inwardRound = true, fitBubble = true)
            sessionTool == Tool.LABYRINTH -> placeInZone(v, p, g, LabyrinthLayout.panelSafeZone(g.baseW), inwardRound = true, fitBubble = true)
            else -> placeInZone(v, p, g, ShopLayout.PANEL_SAFE_ZONE, inwardRound = false, fitBubble = false)
        }
        if (fh > cap.gameH) p.y = 0
        ignoreErrors { wm?.updateViewLayout(v, p) }
    }

    private fun placeInZone(
        v: PanelView, p: WindowManager.LayoutParams, g: Geometry, z: Rect, inwardRound: Boolean, fitBubble: Boolean
    ) {
        val a = g.toDevice(z.x0.toDouble(), z.y0.toDouble())
        val b = g.toDevice(z.x1.toDouble(), z.y1.toDouble())
        val zx = if (inwardRound) ceil(a.first).toInt() else a.first.toInt()
        val zy = if (inwardRound) ceil(a.second).toInt() else a.second.toInt()
        val zw = (if (inwardRound) floor(b.first).toInt() else b.first.toInt()) - zx
        val zh = (if (inwardRound) floor(b.second).toInt() else b.second.toInt()) - zy
        allowed = IntRect(zx, zy, zw, zh)
        v.fitCompact(zw, zh)
        if (fitBubble) v.fitBubble(minOf(zw, zh))
        val (cw, ch) = v.measureForm(PanelView.Form.COMPACT)
        v.setForm(if (cw <= zw && ch <= zh) PanelView.Form.COMPACT else PanelView.Form.BUBBLE)
        p.x = zx
        p.y = zy
    }

    override fun onOutsideTouch() = touchWatch.onOutsideTouch()

    override fun onDrag(dx: Int, dy: Int, done: Boolean) {
        val v = panel ?: return
        val p = lp ?: return
        if (!done) {
            p.x += dx; p.y += dy
            ignoreErrors { wm?.updateViewLayout(v, p) }
            main.post { updatePanelRect(check = false) }
        } else {
            val idle = state == State.IDLE || state == State.DONE || state == State.FAILED
            clampPanel(save = idle)
        }
    }

    override fun onPanelLayout() {
        main.post {
            if (state == State.IDLE || state == State.DONE || state == State.FAILED) clampPanel(save = false)
            else updatePanelRect()
        }
    }

    override fun onSettings() {
        if (sessionThread != null) return
        startActivity(Intent(this, MainActivity::class.java).setAction(MainActivity.ACTION_SETTINGS)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
    }

    private fun mayRun() = ToolRules.mayRun(Prefs.tool(this).needsAccessibility, TapService.connected(connectionId))

    private fun canStart(): Boolean {
        if (shuttingDown || sessionThread != null) return false
        if (mayRun()) return true
        panel?.setMessage(ui.getString(R.string.err_a11y_disconnected))
        return false
    }

    override fun onStart() {
        if (!canStart()) return
        if (Prefs.tool(this) == Tool.IDLE_FORGE) {
            if (!Prefs.riskAccepted(this)) {
                panel?.setMessage(ui.getString(R.string.risk_short) + "\n" + ui.getString(R.string.forge_locked_hint))
                return
            }
            startSession()
            return
        }
        if (Prefs.tool(this) == Tool.REPEAT_BATTLE || Prefs.tool(this) == Tool.LABYRINTH) {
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
            noLimitGate.reset()
            panel?.setMessage(problem + "\n" + ui.getString(R.string.buy_locked_hint))
            return
        }
        if (!s.limits.hasRefreshLimit && !Prefs.noLimitConfirmed(this)) {
            when (noLimitGate.onTap(SystemClock.uptimeMillis())) {
                NoLimitAction.ASK_AGAIN -> {
                    panel?.setMessage(ui.getString(R.string.msg_no_limit_panel))
                    return
                }
                NoLimitAction.IGNORED -> return
                NoLimitAction.CONFIRMED -> Prefs.setNoLimitConfirmed(this, true)
            }
        }
        noLimitGate.reset()
        startSession()
    }

    override fun onStop() = requestStop()

    override fun onClose() {
        if (sessionThread == null) shutdown(null, null) else requestStop()
    }

    private fun requestStop() {
        draft?.let { it.stop(); return }
        when (stopCtrl.onUserStop(SystemClock.uptimeMillis())) {
            StopAction.GRACEFUL -> {
                state = State.STOPPING
                bot?.stop()
                forgeBot?.stop()
                battleBot?.stop()
                labyrinthBot?.stop()
                notifTextId = when (sessionTool) {
                    Tool.IDLE_FORGE, Tool.LABYRINTH -> R.string.status_stopping_step
                    Tool.REPEAT_BATTLE -> R.string.status_stopping_battle
                    Tool.SECRET_SHOP, Tool.DRAFT_HELPER -> R.string.status_stopping_round
                }
                panel?.setStatus(ui.getString(notifTextId))
                panel?.setDot(PanelView.Dot.STOPPING)
                panel?.setStopNow(true)
                updateNotification(stopNow = true)
            }
            StopAction.STOP_NOW -> {
                bot?.stopNow()
                forgeBot?.stopNow()
                battleBot?.stopNow()
                labyrinthBot?.stopNow()
                notifTextId = R.string.status_stopping
                panel?.setStatus(ui.getString(notifTextId))
                updateNotification(stopNow = true)
            }
            StopAction.NONE -> {}
        }
    }

    private fun stopSessionNow() {
        draft?.stop(externalReason ?: StopReason.USER)
        if (state == State.RUNNING || state == State.STOPPING) {
            state = State.STOPPING
            stopCtrl.onImmediateStop()
            bot?.stopNow()
            forgeBot?.stopNow()
            battleBot?.stopNow()
            labyrinthBot?.stopNow()
        }
    }

    private class ToolOutcome(
        val reason: StopReason,
        val args: List<String>,
        val summaryParts: List<String>,
        val duration: String,
        val endView: (StopReason, List<String>) -> EndView,
        val writeHistory: (StopReason) -> Unit = {},
        val numberErrors: Int = 0,
        val totals: String,
    )

    private fun enableDndIfWanted() {
        if (!Prefs.autoDnd(this)) return
        ignoreErrors {
            val nm = getSystemService(NotificationManager::class.java) ?: return
            if (!nm.isNotificationPolicyAccessGranted) return
            val cur = nm.currentInterruptionFilter
            if (cur == NotificationManager.INTERRUPTION_FILTER_ALL) {
                dndPrevFilter = cur
                nm.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_PRIORITY)
            }
        }
    }

    private fun restoreDnd() {
        val prev = dndPrevFilter ?: return
        dndPrevFilter = null
        ignoreErrors {
            val nm = getSystemService(NotificationManager::class.java) ?: return
            if (nm.isNotificationPolicyAccessGranted) nm.setInterruptionFilter(prev)
        }
    }

    private fun startDraft(cap: CaptureFrameSource): Boolean {
        ignoreErrors { getSystemService(NotificationManager::class.java)?.cancel(NOTIF_RESULT_ID) }
        val session = DraftSession(this, windowCtx ?: this, cap, Tool.DRAFT_HELPER, { SoundAlert.play(this, it) },
            ::startFailed, ::onDraftEnd)
        if (!session.start()) return false
        draft = session
        sessionThread = session.thread
        sessionTool = Tool.DRAFT_HELPER
        runningTool = Tool.DRAFT_HELPER
        sessionActive = true
        state = State.RUNNING
        panelAttached = true
        completeStart(OverlayStartOutcome.OPENED)
        main.post { checkResize() }
        return true
    }

    private fun onDraftEnd(end: DraftEnd) {
        draft = null
        sessionThread = null
        runningTool = null
        sessionActive = false
        if (end.isError) {
            applyLanguageIfChanged()
            postResult(true, Strings.byKey(ui, end.words.key, end.words.args))
            if (Prefs.load(this).soundEnabled) SoundAlert.play(this, true)
        }
        shutdown(null, null)
    }

    private fun startSession() {
        val cap = capture ?: return
        if (!canStart()) return
        ignoreErrors { getSystemService(NotificationManager::class.java)?.cancel(NOTIF_RESULT_ID) }
        enableDndIfWanted()
        sessionActive = true
        val tool = Prefs.tool(this)
        sessionTool = tool
        runningTool = tool
        panelTool = tool
        externalReason = null
        stopCtrl.onSessionStart()
        state = State.RUNNING
        setKeepScreenOn(true)
        val v = panel
        v?.setTool(tool)
        v?.setDot(PanelView.Dot.RUN)
        v?.setStatus(ui.getString(R.string.status_running))
        v?.setMessage(ui.getString(R.string.msg_starting))
        v?.clearCounters()
        val settings = if (tool == Tool.SECRET_SHOP) Prefs.load(this) else null
        when (tool) {
            Tool.SECRET_SHOP -> {
                showFp = Item.FRIENDSHIP in settings!!.targets
                v?.setCompact("0", "0", "0", "0", if (showFp) "0" else null)
            }
            Tool.IDLE_FORGE -> v?.setForgeCounters("0", "0", "0", "0", "0", "0")
            Tool.REPEAT_BATTLE -> v?.setBattleCounters("0", "0")
            Tool.LABYRINTH -> v?.setLabyrinthCounters("0", LabyrinthStats.NO_DATA)
            Tool.DRAFT_HELPER -> Unit
        }
        v?.setButtons(running = true, startOk = false)
        v?.setStopNow(false)
        val runId = beginRun(tool)
        val t = BotThread(tool) {
            when (tool) {
                Tool.SECRET_SHOP -> runShopSession(cap, settings!!, runId)
                Tool.IDLE_FORGE -> runForgeSession(cap, Prefs.loadForge(this), runId)
                Tool.REPEAT_BATTLE -> runBattleSession(cap, Prefs.loadBattle(this), runId)
                Tool.LABYRINTH -> runLabyrinthSession(cap, Prefs.loadLabyrinth(this), runId)
                Tool.DRAFT_HELPER -> Unit
            }
        }
        sessionThread = t
        t.start()
    }

    private fun beginRun(tool: Tool): String {
        val runId = RunFiles.newRunId()
        Prefs.setLastRunId(this, tool, runId)
        LiveLog.startRun(runId)
        return runId
    }

    private fun onMain(block: () -> Unit) {
        val latch = CountDownLatch(1)
        main.post { try { if (!shuttingDown) block() } finally { latch.countDown() } }
        latch.await(3, TimeUnit.SECONDS)
    }

    private fun runToolSession(
        cap: CaptureFrameSource,
        tool: Tool,
        runId: String,
        wideAnchors: Map<String, Anchor>,
        relockOnChange: Boolean,
        needHudAlt: Boolean,
        settings: String,
        diagnoseFrame: ((Img) -> String)? = null,
        emptyEnd: (StopReason, List<String>) -> EndView,
        body: (Geometry, BotIO) -> ToolOutcome,
    ) {
        val log = AndroidBotLog(ui, runId) { e, text -> main.post { onLogLine(e, text) } }
        val diag = AndroidDiagSink(this, runId)
        val phone = PhoneWatch(this, log)
        var reason = StopReason.UNEXPECTED
        var args: List<String> = emptyList()
        var outcome: ToolOutcome? = null
        var lastFrame: Img? = null
        var lastRaw: Img? = null
        try {
            try {
                log.begin(tool, screenText(), settings)
                phone.start()
                if (state == State.STOPPING) throw StopEarly()
                cap.needHudAlt = needHudAlt
                cap.wideAnchors = wideAnchors
                cap.relockOnChange = relockOnChange
                cap.onSlowGrab = { ms -> log.trace { "[slow] capture=${ms}ms" } }
                cap.onFirstPicture = { ms -> log.trace { "[attach] first picture=${ms}ms" } }
                cap.resetGeometry()
                cap.panelRect = null
                cap.resume()
                onMain { panel?.visibility = View.INVISIBLE }
                Thread.sleep(HIDE_SETTLE_MS)
                log.trace { "capture ${cap.capW}x${cap.capH} " + displayInfo().let { "display ${it.w}x${it.h} rot ${it.rotation}" } }
                val g = waitGeometry(cap) ?: throw BotError(cap.lastProblem ?: StopReason.NO_CAPTURE, cap.lastProblemArgs)
                if (state == State.STOPPING) throw StopEarly()
                cap.lockGeometry(g)
                log.trace { "geometry ${g.key} display ${cap.displayW}x${cap.displayH}" }
                onMain { placeForSession(g); panel?.visibility = View.VISIBLE }
                Thread.sleep(PLACE_SETTLE_MS)
                onMain { updatePanelRect() }
                if (state == State.STOPPING) throw StopEarly()
                val io = BotIO(cap, AccessibilityTapper(A11yForegroundGate, connectionId), A11yForegroundGate, touchWatch,
                    MonotonicClock, ThreadSleeper, log, diag)
                if (state == State.STOPPING) throw StopEarly()
                outcome = body(g, io)
                reason = outcome.reason
                args = outcome.args
            } catch (e: StopEarly) {
                reason = StopReason.USER
                if (externalReason == null) log.log(LogEvent(reason.key, emptyList(), Level.DONE, MonotonicClock.wallMs()))
            } catch (e: BotError) {
                reason = e.reason; args = e.args
                log.log(LogEvent(e.reason.key, e.args, Level.ERROR, MonotonicClock.wallMs()))
            } catch (e: InterruptedException) {
                reason = StopReason.USER
            } catch (e: Throwable) {
                reason = StopReason.UNEXPECTED; args = listOf(FeedbackCore.withoutFolders(e.toString()))
                log.log(LogEvent(reason.key, args, Level.ERROR, MonotonicClock.wallMs()))
                log.trace { RunLogLines.stack(e) }
                ErrorReports.report(this, tool, e)
            } finally {
                cap.onSlowGrab = null
                cap.onFirstPicture = null
                lastFrame = cap.lastNormFrame()
                if (A11yForegroundGate.gameOnTop()) {
                    lastRaw = runCatching { cap.rawSnapshot() }.getOrNull()?.takeIf { it.width > it.height }
                }
                cap.unlockGeometry()
                cap.panelRect = null
                cap.wideAnchors = emptyMap()
                cap.relockOnChange = false
                cap.needHudAlt = true
            }
            val resolved = SessionStopController.resolveFinalStop(reason, args, externalReason)
            reason = resolved.reason
            args = resolved.args
            if (resolved.overriddenByExternal) {
                log.log(LogEvent(reason.key, args, Level.ERROR, MonotonicClock.wallMs()))
            }
            if (reason.isError) {
                Prefs.setLastErrorStop(this, tool, RunEnd(runId, reason.key, MonotonicClock.wallMs()))
                log.trace { "foreground top=${TapService.topPackage}/${TapService.topClass}" }
                val wins = TapService.recentEvents()
                if (wins.isNotEmpty()) {
                    log.trace { "recent_windows: ${wins.joinToString(" | ")}" }
                }
                if (reason == StopReason.A11Y_DISCONNECTED || externalReason == StopReason.A11Y_DISCONNECTED) {
                    log.trace { "accessibility=disconnected stage=${if (outcome == null) "startup" else "bot"}" }
                }
                if (reason != StopReason.A11Y_DISCONNECTED && diagnoseFrame != null) {
                    lastFrame?.let { im -> log.trace { "[diag] ${reason.key} frame=${im.width}x${im.height} ${diagnoseFrame(im)}".trimEnd() } }
                }
                if (reason.keepsPictures) diag.saveNow(lastRaw, "raw_${reason.key}")
            } else if (tool == Tool.REPEAT_BATTLE && reason == StopReason.USER && lastRaw != null) {
                // No raw picture: something else, such as the notification shade, was in front of the game.
                diag.keepLast(PLAYER_STOP_PICTURES, RunLogs.STOPPED_TAG)
            }
            cap.pause()
            if (outcome != null) {
                log.line(if (reason.isError) Level.INFO else Level.DONE, Strings.summaryLine(outcome.summaryParts, outcome.duration))
                outcome.writeHistory(reason)
            }
        } finally {
            phone.stop()
            try { log.close(RunResult.of(reason), reason.key, outcome?.totals.orEmpty()) } finally { diag.close() }
        }
        val reasonText = Strings.stop(ui, reason, args)
        Prefs.dropPendingNumberErrors(this, tool)
        if (FeedbackCore.isReportableStop(reason)) {
            Prefs.setPendingErrorReport(this, tool, reasonText)
        }
        val numberErrors = outcome?.numberErrors ?: 0
        if (!reason.isError && numberErrors > 0) {
            Prefs.setLastNumberErrors(this, tool, RunEnd(runId, reason.key, MonotonicClock.wallMs()))
            Prefs.setPendingErrorReport(this, tool, ui.getString(R.string.ask_number_errors, NumFmt.number(numberErrors.toLong())), aboutNumbers = true)
        }
        Prefs.setLastRun(this, tool, if (outcome == null) reasonText
            else Strings.lastRunText(outcome.summaryParts, outcome.duration, reasonText))
        if (outcome != null && !reason.isError) AskSending.runEnded(this)
        ignoreErrors { RunFiles.pruneRuns(this) }
        val end = outcome?.endView?.invoke(reason, args) ?: emptyEnd(reason, args)
        main.post { onSessionEnd(end) }
    }

    private fun runShopSession(cap: CaptureFrameSource, st: io.github.maiduchung2004.arkysuite.core.bot.Settings,
                               runId: String) {
        val limits = st.limits
        var lastVision: RealShopVision? = null
        val settings = "targets=${st.targets.joinToString("+") { it.name }}, " +
            "limits=ref:${limits.maxRefreshes}/bud:${limits.skystoneBudget}/" +
            "cap:${if (limits.hasRefreshLimit) limits.refreshCap.toString() else "inf"}/min:${limits.maxMinutes}/" +
            "cov:${limits.maxCovenant}/mys:${limits.maxMystic}/fp:${limits.maxFriendship}, " +
            "delay=${st.randomDelay}, offset=${st.randomOffset}, ${phoneSettings()}, " +
            "dndGranted=${Perms.dnd(this)}, notifGranted=${Perms.notifications(this)}"
        runToolSession(
            cap = cap,
            tool = Tool.SECRET_SHOP,
            runId = runId,
            wideAnchors = emptyMap(),
            relockOnChange = false,
            needHudAlt = true,
            settings = settings,
            diagnoseFrame = { im ->
                lastVision?.let { v ->
                    val (sc, br) = v.shopMark(im)
                    String.format(Locale.US, "shop=%.2f/b%.2f popup_buy=%.2f popup_refresh=%.2f conn_retry=%.2f covered=%s connection=%s",
                        sc, br, v.buyPopupMatch(im).score, v.refreshPopupMatch(im).score, v.connRetryMatch(im).score,
                        v.isShopCovered(im), v.isConnectionError(im))
                } ?: ""
            },
            emptyEnd = { r, a -> EndView(Tool.SECRET_SHOP, r, a, null, limits, null) },
        ) { g, io ->
            val vision = RealShopVision.forGeometry(AssetsCache.get(), g).also { lastVision = it }
            val b = ShopBot(io, vision, limits, Item.entries.filter { it in st.targets },
                onStats = { s -> val snap = s.snapshot(); main.post { onStats(snap, limits) } },
                noLimitConfirmed = Prefs.noLimitConfirmed(this),
                randomDelay = st.randomDelay,
                randomOffset = st.randomOffset,
                onActivity = UsageStats.forRun(this, Tool.SECRET_SHOP),
                onError = { onBotError(Tool.SECRET_SHOP, io.log, it) })
            bot = b
            if (state == State.STOPPING) throw StopEarly()
            val reason = b.run()
            val stats = b.stats.snapshot()
            ToolOutcome(
                reason = reason,
                args = b.stopArgs,
                summaryParts = listOf(
                    ui.getString(R.string.summary_refreshes_skystone_gold, NumFmt.number(stats.refreshes.toLong()),
                        NumFmt.number(stats.skystoneSpent.toLong()), NumFmt.number(stats.goldSpent)),
                    ui.getString(R.string.summary_covenant_mystic_friendship,
                        NumFmt.number((stats.bought[Item.COVENANT] ?: 0).toLong()),
                        NumFmt.number((stats.bought[Item.MYSTIC] ?: 0).toLong()),
                        NumFmt.number((stats.bought[Item.FRIENDSHIP] ?: 0).toLong()))),
                duration = Strings.duration(ui, stats.elapsedMs(MonotonicClock)),
                endView = { r, a -> EndView(Tool.SECRET_SHOP, r, a, stats, limits, null) },
                writeHistory = { r -> ignoreErrors { RunFiles.appendHistory(this, runId, stats, r.key, MonotonicClock.nowMs()) } },
                numberErrors = stats.numberErrors,
                totals = "refreshes=${stats.refreshes} skystone=${stats.skystoneSpent} gold=${stats.goldSpent} " +
                    Item.entries.joinToString(" ") { "${it.name.lowercase()}=${stats.bought[it] ?: 0}" } + " number_errors=${stats.numberErrors}",
            )
        }
    }

    private fun runForgeSession(cap: CaptureFrameSource, fs: Prefs.Forge, runId: String) {
        var lastVision: RealForgeVision? = null
        val s = fs.settings
        val settings = "sell=${s.sell}, sellAt=${s.sellAt}, upg=${s.upgrade}, fev=${s.fever}, " +
            "ch=${s.challenge}, mis=${s.missions}, req=${s.requests}, check=${s.checkEverySec}s, " +
            "maxMin=${s.maxMinutes}, srv=${s.server}, delay=${fs.randomDelay}, offset=${fs.randomOffset}, ${phoneSettings()}"
        runToolSession(
            cap = cap,
            tool = Tool.IDLE_FORGE,
            runId = runId,
            wideAnchors = ForgeLayout.WIDE_ANCHORS,
            relockOnChange = true,
            needHudAlt = false,
            settings = settings,
            diagnoseFrame = { im ->
                lastVision?.let { v ->
                    "screen=${v.screen(im)} ${v.bestScores(im)} full=${v.storageFull(im)} storage=${v.storageCount(im)} " +
                        "upgBadge=${v.upgradeBadge(im)} upgNew=${v.upgradeNew(im)} " +
                        "reqDot=${v.requestDot(im)} reqNew=${v.requestNew(im)}"
                } ?: ""
            },
            emptyEnd = { r, a -> EndView(Tool.IDLE_FORGE, r, a, null, null, null) },
        ) { _, io ->
            val vision = RealForgeVision(ForgeAssetsCache.get()).also { lastVision = it }
            val b = IdleForgeBot(io, vision, fs.settings,
                onStats = { s -> val snap = s.snapshot(); main.post { onForgeStats(snap) } },
                randomDelay = fs.randomDelay,
                randomOffset = fs.randomOffset,
                dayStore = Prefs.forgeDayStore(this),
                onActivity = UsageStats.forRun(this, Tool.IDLE_FORGE),
                onError = { onBotError(Tool.IDLE_FORGE, io.log, it) })
            forgeBot = b
            if (state == State.STOPPING) throw StopEarly()
            val reason = b.run()
            val stats = b.stats.snapshot()
            ToolOutcome(
                reason = reason,
                args = b.stopArgs,
                summaryParts = listOf(
                    ui.getString(R.string.summary_sold_upgrades_fever, NumFmt.number(stats.sold.toLong()),
                        NumFmt.number(stats.upgrades.toLong()), NumFmt.number(stats.fevers.toLong())),
                    ui.getString(R.string.summary_challenge_mission_request, NumFmt.number(stats.challenges.toLong()),
                        NumFmt.number(stats.challengeFails.toLong()), NumFmt.number(stats.missions.toLong()),
                        NumFmt.number(stats.requests.toLong()))),
                duration = Strings.duration(ui, stats.elapsedMs(MonotonicClock)),
                endView = { r, a -> EndView(Tool.IDLE_FORGE, r, a, null, null, stats) },
                writeHistory = { r -> ignoreErrors { RunFiles.appendForgeHistory(this, runId, stats, r.key) } },
                totals = "sold=${stats.sold} upgrades=${stats.upgrades} fevers=${stats.fevers} challenges=${stats.challenges} " +
                    "lost=${stats.challengeFails} missions=${stats.missions} requests=${stats.requests}",
            )
        }
    }

    private fun runBattleSession(cap: CaptureFrameSource, bs: BattleSettings, runId: String) {
        val settings = "runs=${bs.runs}, story=${bs.story}, leif=${bs.buyLeif}(max=${bs.maxLeif}), " +
            "maxMin=${bs.maxMinutes}, batMin=${bs.battleMinutes}, auto=${bs.autoOn}, " +
            "delay=${bs.tapDelay}, offset=${bs.tapOffset}, ${phoneSettings()}"
        runToolSession(
            cap = cap,
            tool = Tool.REPEAT_BATTLE,
            runId = runId,
            wideAnchors = BattleLayout.WIDE_ANCHORS,
            relockOnChange = true,
            needHudAlt = false,
            settings = settings,
            diagnoseFrame = { im ->
                val v = io.github.maiduchung2004.arkysuite.core.battle.RealBattleVision(
                    io.github.maiduchung2004.arkysuite.core.battle.BattleAssets.shared)
                "screen=${v.screen(im)} ${v.bestScores(im)}"
            },
            emptyEnd = { r, a -> EndView(Tool.REPEAT_BATTLE, r, a, null, null, null, BattleStats()) },
        ) { _, io ->
            var stats = BattleStats()
            val b = BattleBot(io, bs, onStats = { s ->
                stats = s
                main.post { onBattleStats(s) }
            }, onActivity = UsageStats.forRun(this, Tool.REPEAT_BATTLE),
                onError = { onBotError(Tool.REPEAT_BATTLE, io.log, it) })
            battleBot = b
            if (state == State.STOPPING) throw StopEarly()
            val reason = b.run()
            val elapsedMs = b.elapsedMs()
            ToolOutcome(
                reason = reason,
                args = b.stopArgs,
                summaryParts = listOf(ui.getString(R.string.summary_runs_leif, NumFmt.number(stats.runs.toLong()),
                    NumFmt.number(stats.leif.toLong()))),
                duration = Strings.duration(ui, elapsedMs),
                endView = { r, a -> EndView(Tool.REPEAT_BATTLE, r, a, null, null, null, stats) },
                writeHistory = { r -> ignoreErrors { RunFiles.appendBattleHistory(this, runId, stats, r.key, elapsedMs) } },
                totals = "runs=${stats.runs} leif=${stats.leif}",
            )
        }
    }

    private fun runLabyrinthSession(cap: CaptureFrameSource, ls: LabyrinthSettings, runId: String) {
        val settings = "camp=${ls.camp}(morale<=${ls.campMorale}), batMin=${ls.battleMinutes}, " +
            "delay=${ls.tapDelay}, offset=${ls.tapOffset}, ${phoneSettings()}"
        runToolSession(
            cap = cap,
            tool = Tool.LABYRINTH,
            runId = runId,
            wideAnchors = LabyrinthLayout.WIDE_ANCHORS,
            relockOnChange = true,
            needHudAlt = false,
            settings = settings,
            diagnoseFrame = { im -> "screen=" + RealLabyrinthVision(LabyrinthAssets.shared).let { "${it.screen(im)} ${it.bestScores(im)}" } },
            emptyEnd = { r, a -> EndView(Tool.LABYRINTH, r, a, null, null, null, labyrinthStats = LabyrinthStats()) },
        ) { _, io ->
            var stats = LabyrinthStats()
            val b = LabyrinthBot(io, ls, onStats = { s ->
                stats = s
                main.post { onLabyrinthStats(s) }
            }, onActivity = UsageStats.forRun(this, Tool.LABYRINTH),
                onError = { onBotError(Tool.LABYRINTH, io.log, it) })
            labyrinthBot = b
            if (state == State.STOPPING) throw StopEarly()
            val reason = b.run()
            ToolOutcome(
                reason = reason,
                args = b.stopArgs,
                summaryParts = listOf(ui.getString(R.string.summary_laby, NumFmt.number(stats.battles.toLong()), stats.moraleText)),
                duration = Strings.duration(ui, b.elapsedMs()),
                endView = { r, a -> EndView(Tool.LABYRINTH, r, a, null, null, null, labyrinthStats = stats) },
                writeHistory = { r -> ignoreErrors { RunFiles.appendLabyrinthHistory(this, runId, stats, r.key) } },
                totals = "battles=${stats.battles} morale=${stats.morale ?: "unread"}",
            )
        }
    }

    private class StopEarly : Exception()

    private fun screenText(): String {
        val d = displayInfo()
        val mode = runCatching {
            getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).mode
                .let { "${it.physicalWidth}x${it.physicalHeight}" }
        }.getOrDefault("?")
        return "display ${d.w}x${d.h} rot ${d.rotation} mode $mode dpi ${d.dpi}"
    }

    private fun phoneSettings() = "autoDnd=${Prefs.autoDnd(this)}, dimScreen=${Prefs.dimScreen(this)}"

    private fun onBotError(tool: Tool, log: BotLog, error: Throwable) {
        log.trace(MonotonicClock) { RunLogLines.stack(error) }
        ErrorReports.report(this, tool, error)
    }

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
        restoreDnd()
        val reason = end.reason
        sessionThread = null
        runningTool = null
        sessionActive = false
        bot = null
        forgeBot = null
        battleBot = null
        labyrinthBot = null
        allowed = null
        if (shuttingDown) {
            if (reason.isError && !finished) {
                val message = Strings.stop(ui, reason, end.args)
                if (externalReason == StopReason.A11Y_DISCONNECTED) {
                    val brief = if (reason == StopReason.A11Y_DISCONNECTED) ui.getString(R.string.msg_a11y_interrupted) else message
                    Toast.makeText(ui, brief, Toast.LENGTH_LONG).show()
                }
                postResult(true, message)
                if (Prefs.load(this).soundEnabled) SoundAlert.play(this, true)
            }
            return
        }
        state = if (reason.isError) State.FAILED else State.DONE
        setKeepScreenOn(false)
        lastEnd = end
        val wasUserStopped = stopCtrl.onSessionEnd()
        applyLanguageIfChanged()
        val reasonText = Strings.stop(ui, reason, end.args)
        notifTextId = R.string.notif_running
        updateNotification(stopNow = false)
        val announce = SessionStopController.shouldAnnounceEnd(reason, wasUserStopped)
        if (announce) postResult(reason.isError, reasonText)
        if (!showEnd(end)) return
        if (announce && Prefs.load(this).soundEnabled) SoundAlert.play(this, reason.isError)
    }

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

    private fun showEndTexts(v: PanelView, end: EndView) {
        val reason = end.reason
        if (end.st != null && end.limits != null) onStats(end.st, end.limits)
        end.forgeStats?.let { onForgeStats(it) }
        end.battleStats?.let { onBattleStats(it) }
        end.labyrinthStats?.let { onLabyrinthStats(it) }
        val status = when (RunResult.of(reason)) {
            RunResult.FAILED -> R.string.status_failed
            RunResult.STOPPED -> R.string.status_stopped
            RunResult.DONE -> R.string.status_done
        }
        showIdle(ui.getString(status), Strings.stop(ui, reason, end.args))
        v.setDot(if (reason.isError) PanelView.Dot.ERROR else PanelView.Dot.IDLE)
    }

    private fun lastEndForTool(): EndView? =
        lastEnd?.takeIf { (state == State.DONE || state == State.FAILED) && it.tool == Prefs.tool(this) }

    private fun refreshIdlePanel(v: PanelView) {
        if (Prefs.tool(this) == panelTool) { updateIdlePlan(v, Prefs.load(this)); return }
        val end = lastEndForTool()
        if (end != null) { showEndTexts(v, end); return }
        v.clearCounters()
        showIdle(null, null)
    }

    private fun applyLanguageIfChanged() {
        val lang = Strings.appLang(this)
        if (lang == uiLang || sessionThread != null) return
        uiLang = lang
        ui = Strings.localized(this)
        updateNotification(stopNow = false)
        if (panel == null) return
        removePanel()
        if (!addPanel("reopen panel")) {
            val msgRes = if (Settings.canDrawOverlays(this)) R.string.err_overlay_open
                else R.string.err_overlay_permission
            shutdown(ui.getString(msgRes), null)
            return
        }
        lastEndForTool()?.let { showEnd(it) }
    }

    private fun showIdle(status: String?, message: String?) {
        val v = panel ?: return
        val startOk = updateIdlePlan(v, Prefs.load(this))
        val locked = when (Prefs.tool(this)) {
            Tool.IDLE_FORGE -> R.string.forge_locked_hint
            Tool.REPEAT_BATTLE, Tool.LABYRINTH -> R.string.battle_locked_hint
            Tool.SECRET_SHOP, Tool.DRAFT_HELPER -> R.string.onb_done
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
            val runsText = if (bs.runs > 0) NumFmt.number(bs.runs.toLong()) else ui.getString(R.string.ph_no_limit)
            val modeText = ui.getString(if (bs.story) R.string.battle_mode_story else R.string.battle_mode_repeat)
            v.setPlanText(ui.getString(R.string.battle_plan, runsText, modeText))
            return startOk
        }
        if (tool == Tool.LABYRINTH) {
            val startOk = Prefs.riskAccepted(this)
            v.setButtons(running = false, startOk = startOk)
            v.setPlanText(ui.getString(R.string.laby_route_scope))
            return startOk
        }
        val startOk = s.riskAcceptedVersion >= io.github.maiduchung2004.arkysuite.core.bot.Settings.RISK_VERSION &&
            s.targets.isNotEmpty()
        v.setButtons(running = false, startOk = startOk)
        val items = Item.entries.filter { it in s.targets }
        val l = s.limits
        val cap = if (l.hasRefreshLimit) ui.getString(R.string.sky_equiv,
            NumFmt.number(l.refreshCap.toLong() * REFRESH_COST)) else ui.getString(R.string.sky_equiv, "∞")
        v.setPlan(items, cap)
        return startOk
    }

    private fun onLogLine(e: LogEvent, text: String) {
        if (e.level == Level.TRACE) return
        if (e.key == "log_battle_story_team_wait" && Prefs.load(this).soundEnabled) SoundAlert.play(this, R.raw.attention)
        val v = panel ?: return
        v.setMessage(text)
    }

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
        v.setForgeCounters(NumFmt.number(s.sold.toLong()), NumFmt.number(s.upgrades.toLong()), NumFmt.number(s.fevers.toLong()),
            NumFmt.number(s.challenges.toLong()), NumFmt.number(s.missions.toLong()), NumFmt.number(s.requests.toLong()))
    }

    private fun onBattleStats(s: BattleStats) {
        val v = panel ?: return
        v.setBattleCounters(NumFmt.number(s.runs.toLong()), NumFmt.number(s.leif.toLong()))
    }

    private fun onLabyrinthStats(s: LabyrinthStats) {
        val v = panel ?: return
        v.setLabyrinthCounters(NumFmt.number(s.battles.toLong()), s.moraleText)
    }

    private fun fmt(n: Long?): String = if (n == null) ui.getString(R.string.unknown_value) else NumFmt.number(n)

    private fun onStats(s: Stats, limits: Limits) {
        val v = panel ?: return
        val (_, _, total) = RunEstimate.of(s, limits, MonotonicClock)
        val capText = "${s.refreshes}/${total ?: "∞"}"
        val skySpent = NumFmt.number(s.skystoneSpent.toLong())
        val skyDelta = if (s.skystoneSpent > 0) "−$skySpent" else "0"
        val c = NumFmt.number((s.bought[Item.COVENANT] ?: 0).toLong())
        val m = NumFmt.number((s.bought[Item.MYSTIC] ?: 0).toLong())
        val f = if (showFp) NumFmt.number((s.bought[Item.FRIENDSHIP] ?: 0).toLong()) else null
        v.setCounters(capText, skyDelta, c, m, f, fmt(s.gold), fmt(s.skystone))
        v.setCompact(capText, skySpent, c, m, f)
    }

    private fun shutdown(userMessage: String?, reason: StopReason?) {
        if (shuttingDown) return
        shuttingDown = true
        closing = true
        externalReason = reason
        stopSessionNow()
        if (reason == StopReason.A11Y_DISCONNECTED) {
            if (sessionThread == null) Toast.makeText(ui, R.string.msg_a11y_interrupted, Toast.LENGTH_LONG).show()
        } else if (userMessage != null) {
            Toast.makeText(ui, ui.getString(R.string.app_name) + ": " + userMessage, Toast.LENGTH_LONG).show()
        }
        val t = sessionThread
        if (t == null && Looper.myLooper() == Looper.getMainLooper()) {
            finishService()
            return
        }
        Thread {
            ignoreErrors { t?.join(JOIN_MS) }
            main.post { finishService() }
        }.start()
    }

    private fun finishService() {
        if (finished) return
        finished = true
        restoreDnd()
        TapService.lostListeners.remove(a11yLost)
        if (screenReceiverOn) { ignoreErrors { unregisterReceiver(screenReceiver) }; screenReceiverOn = false }
        ignoreErrors { getSystemService(DisplayManager::class.java).unregisterDisplayListener(displayListener) }
        if (configCallbacksOn) { ignoreErrors { windowCtx?.unregisterComponentCallbacks(configCallbacks) }; configCallbacksOn = false }
        removePanel()
        shuttingDown = true
        val p = projection
        projection = null
        ignoreErrors { p?.unregisterCallback(projectionCallback) }
        capture?.release()
        capture = null
        ignoreErrors { p?.stop() }
        panelAttached = false
        running = false
        closing = false
        runningTool = null
        sessionActive = false
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
        completeStart(OverlayStartOutcome.FAILED)
    }

    override fun onDestroy() {
        restoreDnd()
        settingsVisibility = null
        if (running) {
            stopSessionNow()
            finishService()
        }
        super.onDestroy()
    }

    private object ThreadSleeper : Sleeper {
        override fun sleep(ms: Long) { if (ms > 0) Thread.sleep(ms) }
    }

    companion object {
        internal var settingsVisibility: ((Boolean) -> Unit)? = null
        const val ACTION_START = "io.github.maiduchung2004.arkysuite.START"
        const val ACTION_STOP = "io.github.maiduchung2004.arkysuite.STOP"
        const val EXTRA_CONNECTION = "connection_id"
        const val EXTRA_START_REQUEST = "start_request"
        const val EXTRA_CODE = "result_code"
        const val EXTRA_DATA = "result_data"
        private const val CHANNEL = "run"
        private const val LEGACY_CHANNEL_DONE = "run_done"
        private const val LEGACY_CHANNEL_ERROR = "run_error"
        private const val CHANNEL_DONE = "run_done_quiet"
        private const val CHANNEL_ERROR = "run_error_quiet"
        private const val NOTIF_ID = 1
        private const val NOTIF_RESULT_ID = 2
        private const val HIDE_SETTLE_MS = 400L
        private const val PLACE_SETTLE_MS = 300L
        private const val GEOMETRY_WAIT_MS = 5_000L
        private const val JOIN_MS = 15_000L
        private const val DISPLAY_CACHE_MS = 250L
        private const val DIM_BRIGHTNESS = 0.01f
        private const val PLAYER_STOP_PICTURES = 3

        @Volatile var closing = false
            private set

        @Volatile var running = false
            private set

        @Volatile var panelAttached = false
            private set

        @Volatile var sessionActive = false
            private set

        @Volatile var runningTool: Tool? = null
            private set

        private val startTracker = OverlayStartTracker()

        fun nextStartRequest(): Long = startTracker.nextRequest()
        fun setStartListener(cb: ((Long, OverlayStartOutcome) -> Unit)?) = startTracker.setListener(cb)
        fun takeStartOutcome(reqId: Long): OverlayStartOutcome? = startTracker.takeOutcome(reqId)
    }
}

private class LazyAssetCache<T : Any>(private val loader: () -> T) {
    @Volatile private var value: T? = null

    fun get(): T = value ?: synchronized(this) { value ?: loader().also { value = it } }

    fun preload() {
        if (value == null) Thread({ ignoreErrors { get() } }, "arkysuite-assets").start()
    }
}

object ForgeAssetsCache {
    private val cache = LazyAssetCache { ForgeAssets.load() }
    fun get(): ForgeAssets = cache.get()
    fun preload() = cache.preload()
}

object AssetsCache {
    private val cache = LazyAssetCache { ShopAssets.load() }
    fun get(): ShopAssets = cache.get()
    fun preload() = cache.preload()
}
