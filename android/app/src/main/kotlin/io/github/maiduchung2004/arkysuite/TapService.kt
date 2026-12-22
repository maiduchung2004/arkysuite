package io.github.maiduchung2004.arkysuite

import android.accessibilityservice.AccessibilityService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.text.TextUtils
import android.view.accessibility.AccessibilityEvent
import io.github.maiduchung2004.arkysuite.core.bot.AccessibilityState
import java.lang.ref.WeakReference
import java.util.concurrent.CopyOnWriteArrayList

class TapService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        val previousService = current()
        if (previousService === this) return
        previousService?.lost()
        homePackages = findHomePackages()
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
        var pkg = event.packageName?.toString() ?: return
        val cls = event.className?.toString()
        val raw = pkg
        if (pkg == packageName) {
            pkg = when {
                cls == null -> null
                BuildConfig.DEBUG && cls.endsWith(".DebugShopActivity") -> Prefs.DEBUG_GAME_PACKAGE
                isOwnScreen(cls) -> packageName
                else -> null
            } ?: return note(raw, cls, event.isFullScreen, false)
        } else if (!shouldTrackWindow(event.isFullScreen, cls)) {
            return note(raw, cls, event.isFullScreen, false)
        }
        note(raw, cls, event.isFullScreen, true)
        synchronized(Companion) {
            topPackage = pkg
            topClass = cls
            eventSeq++
        }
        if (pkg != packageName && pkg != Prefs.DEBUG_GAME_PACKAGE && pkg != cachedLastGamePkg &&
            A11yForegroundGate.matchesGamePackage(pkg)) {
            Prefs.setLastGamePackage(this, pkg)
            cachedLastGamePkg = pkg
        }
    }

    override fun onInterrupt() {}

    override fun onUnbind(intent: Intent?): Boolean {
        lost()
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        lost()
        super.onDestroy()
    }

    private fun lost() {
        synchronized(Companion) {
            if (current() !== this) return
            instance = null
            connectionId = 0L
            topPackage = null
            topClass = null
            eventSeq++
        }
        for (l in lostListeners) runCatching { l.run() }
        notifyChanged()
    }

    companion object {
        @Volatile private var instance: WeakReference<TapService>? = null
        @Volatile private var cachedLastGamePkg: String? = null

        private val BLOCKING_WINDOW_HINTS = listOf(
            "Activity", "Dialog", "Alert", "Notification", "Shade",
            "StatusBar", "Keyguard", "Recents", "Launcher", "InCall", "Permission",
        )

        private val TRANSIENT_WINDOW_HINTS = listOf("VolumePanel", "VolumeDialog", "AlertDialogWithDelegate")

        fun shouldTrackWindow(fullScreen: Boolean, cls: String?): Boolean {
            if (!cls.isNullOrBlank() && TRANSIENT_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }) return false
            if (fullScreen) return true
            if (cls.isNullOrBlank()) return false
            return BLOCKING_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }
        }

        fun isOwnScreen(cls: String): Boolean = cls.endsWith("Activity") || cls.contains("Dialog")

        @Volatile var topPackage: String? = null
            private set

        @Volatile var topClass: String? = null
            private set

        private var eventSeq = 0L

        @Volatile private var homePackages: Set<String> = emptySet()

        private const val RECENT_MAX = 8
        private val recent = ArrayDeque<String>()
        private val clockFmt = java.text.SimpleDateFormat("HH:mm:ss.SSS", java.util.Locale.US)

        private fun note(pkg: String, cls: String?, fullScreen: Boolean, tracked: Boolean) {
            synchronized(recent) {
                recent.addLast("${clockFmt.format(java.util.Date())} $pkg ($cls) full=$fullScreen " +
                    if (tracked) "tracked" else "ignored")
                while (recent.size > RECENT_MAX) recent.removeFirst()
            }
        }

        fun recentEvents(): List<String> = synchronized(recent) { recent.toList() }

        fun staleToken(): Long? = synchronized(Companion) {
            val svc = instance?.get() ?: return null
            val pkg = topPackage ?: return null
            if (pkg == svc.packageName || pkg in homePackages) eventSeq else null
        }

        private var confirmedSeq = -1L

        fun confirmGame(token: Long): Boolean {
            val svc = instance?.get() ?: return false
            val top: String?
            synchronized(Companion) {
                if (eventSeq != token || instance?.get() !== svc) return false
                confirmedSeq = eventSeq
                top = topPackage
            }
            note(top ?: "-", "(game seen in the frames)", true, true)
            return true
        }

        fun gameConfirmed(): Boolean = synchronized(Companion) { confirmedSeq == eventSeq && instance?.get() != null }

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

        private fun isEnabled(ctx: Context): Boolean {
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
