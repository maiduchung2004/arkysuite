package io.github.maiduchung2004.arkysuite

import android.accessibilityservice.AccessibilityService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.text.TextUtils
import android.view.accessibility.AccessibilityEvent
import io.github.maiduchung2004.arkysuite.core.bot.AccessibilityState
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundTracker
import java.lang.ref.WeakReference
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.concurrent.CopyOnWriteArrayList

class TapService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        val previousService = current()
        if (previousService === this) return
        previousService?.lost(by = null)
        tracker.setHomePackages(findHomePackages())
        A11yForegroundGate.reload(this)
        cachedLastGamePkg = Prefs.lastGamePackage(this)
        synchronized(Companion) {
            connectionId = android.os.SystemClock.elapsedRealtimeNanos()
            instance = WeakReference(this)
        }
        notifyChanged()
    }

    private fun findHomePackages(): Set<String> = runCatching {
        val home = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
        packageManager.queryIntentActivities(home, 0).mapNotNull { it.activityInfo?.packageName }.toSet()
    }.getOrDefault(emptySet())

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (current() !== this || event == null || event.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        val raw = event.packageName?.toString() ?: return
        val res = tracker.onWindowEvent(
            rawPkg = raw,
            cls = event.className?.toString(),
            fullScreen = event.isFullScreen,
            ownPackage = packageName,
            debugMode = BuildConfig.DEBUG,
            debugGamePackage = Prefs.DEBUG_GAME_PACKAGE,
            clockLabel = clockLabel(),
        )
        if (!res.tracked) return
        val pkg = res.trackedPackage ?: return
        if (pkg != packageName && pkg != Prefs.DEBUG_GAME_PACKAGE && pkg != cachedLastGamePkg &&
            A11yForegroundGate.matchesGamePackage(pkg)) {
            Prefs.setLastGamePackage(this, pkg)
            cachedLastGamePkg = pkg
        }
    }

    override fun onInterrupt() {}

    override fun onUnbind(intent: Intent?): Boolean {
        lost("onUnbind")
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        lost("onDestroy")
        super.onDestroy()
    }

    private fun lost(by: String?) {
        val lostAt = System.currentTimeMillis()
        synchronized(Companion) {
            if (current() !== this) return
            instance = null
            connectionId = 0L
            tracker.reset()
        }
        for (l in lostListeners) ignoreErrors { l.run() }
        notifyChanged()
        if (by != null) ignoreErrors { Prefs.setAccessibilityLost(this, lostAt, by) }
    }

    companion object {
        @Volatile private var instance: WeakReference<TapService>? = null
        @Volatile private var cachedLastGamePkg: String? = null

        private val tracker = ForegroundTracker()
        private val clockFmt = DateTimeFormatter.ofPattern("HH:mm:ss.SSS", Locale.US)

        private fun clockLabel(): String = LocalTime.now().format(clockFmt)

        fun shouldTrackWindow(fullScreen: Boolean, cls: String?): Boolean =
            ForegroundTracker.shouldTrackWindow(fullScreen, cls)

        fun isOwnScreen(cls: String): Boolean = ForegroundTracker.isOwnScreen(cls)

        val topPackage: String?
            get() = tracker.topPackage

        val topClass: String?
            get() = tracker.topClass

        fun recentEvents(): List<String> = tracker.recentEvents()

        fun staleToken(): Long? = synchronized(Companion) {
            val svc = instance?.get() ?: return null
            tracker.staleToken(true, svc.packageName)
        }

        fun confirmGame(token: Long): Boolean {
            val svc = instance?.get() ?: return false
            return synchronized(Companion) {
                if (instance?.get() !== svc) return false
                tracker.confirmGame(token, true, clockLabel())
            }
        }

        fun gameConfirmed(): Boolean = tracker.gameConfirmed(instance?.get() != null)

        val lostListeners = CopyOnWriteArrayList<Runnable>()

        fun current(): TapService? = instance?.get()

        @Volatile var connectionId = 0L
            private set

        fun connected(id: Long) = current() != null && id != 0L && id == connectionId

        val changeListeners = CopyOnWriteArrayList<Runnable>()

        private fun notifyChanged() = changeListeners.forEach { it.run() }

        fun state(ctx: Context) = AccessibilityState.resolve(current() != null) {
            runCatching { isEnabled(ctx) }.getOrNull()
        }

        fun isEnabled(ctx: Context): Boolean {
            val enabled = Settings.Secure.getString(ctx.contentResolver,
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
            val me = ComponentName(ctx, TapService::class.java)
            val splitter = TextUtils.SimpleStringSplitter(':')
            splitter.setString(enabled)
            for (s in splitter) {
                val c = ComponentName.unflattenFromString(s) ?: continue
                if (c == me) return true
            }
            return false
        }
    }
}
