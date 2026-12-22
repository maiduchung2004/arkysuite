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

/**
 * The accessibility service (SPEC.md 5.2). It does two things only:
 * - sends the bot's taps with dispatchGesture (AccessibilityTapper);
 * - tracks which app is in front from TYPE_WINDOW_STATE_CHANGED events (A11yForegroundGate).
 * It never reads window content (canRetrieveWindowContent = false).
 */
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

    /** The home-screen apps (MAIN/HOME, the manifest's <queries> entry): they cover the whole screen and MIUI's
     *  sends a late window event as it stops behind the game ([staleToken]). */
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
            // Only the floating panel (an overlay window, not a full-screen app) keeps the gate as it is. Our own
            // activities (MainActivity, OnboardingActivity, their dialogs) are full-screen and
            // close the gate, so no tap planned on an older game frame can land on them; the game's own
            // window-state event reopens it when it comes back. The debug build's fake shop (DebugShopActivity)
            // counts as the "game" under a pseudo package for the AVD smoke test.
            pkg = when {
                cls == null -> null
                BuildConfig.DEBUG && cls.endsWith(".DebugShopActivity") -> Prefs.DEBUG_GAME_PACKAGE
                isOwnScreen(cls) -> packageName
                else -> null
            } ?: return note(raw, cls, event.isFullScreen, false)
        } else if (!shouldTrackWindow(event.isFullScreen, cls)) {
            // Ignore small non-fullscreen system/vendor overlays (e.g. Xiaomi Game Turbo, gesture bars, screen
            // recording pills, toasts) so they do not overwrite the game package while the game stays in front.
            return note(raw, cls, event.isFullScreen, false)
        }
        note(raw, cls, event.isFullScreen, true)
        synchronized(Companion) {
            topPackage = pkg
            topClass = cls
            eventSeq++
        }
        // Remember the game's real package so the main screen can bring the game back after the capture consent
        // (moveTaskToBack alone shows it without any window event: SPEC 5.1).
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

        /** Small panels that close by themselves and send no event when they go (the game window then sends none
         *  either), so tracking them would keep the gate shut until the game is reopened. MIUI names its volume
         *  panel "VolumePanelDialog". "AlertDialogWithDelegate" is SystemUI's screen-capture consent dialog (asked
         *  only when "Open overlay" is tapped, never during a run): MIUI reports it again after it closed and the
         *  game came back, which kept the gate on the dialog (live 12/12). */
        private val TRANSIENT_WINDOW_HINTS = listOf("VolumePanel", "VolumeDialog", "AlertDialogWithDelegate")

        /**
         * Whether a window-state event from another package should update [topPackage]. The volume panel never does
         * (MIUI reports it as full-screen); other full-screen windows always do; non-fullscreen ones only do when their
         * class name looks like a blocking screen/panel/dialog, ignoring small system overlays (Game Turbo handles,
         * gesture bars, recording pills, toasts).
         */
        fun shouldTrackWindow(fullScreen: Boolean, cls: String?): Boolean {
            // MIUI reports its volume panel as a full-screen window: the transient check comes first
            if (!cls.isNullOrBlank() && TRANSIENT_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }) return false
            if (fullScreen) return true
            if (cls.isNullOrBlank()) return false
            return BLOCKING_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }
        }

        /**
         * A window-state class name of ours that is a full-screen screen: any Activity of this app (MainActivity,
         * OnboardingActivity) or a dialog shown over one. The panel window reports a View class
         * (PanelView / FrameLayout), which is not one.
         */
        fun isOwnScreen(cls: String): Boolean = cls.endsWith("Activity") || cls.contains("Dialog")

        /** Last foreground package seen (null = none yet, or the service is off). */
        @Volatile var topPackage: String? = null
            private set

        /** Class name of the last tracked window event (for diagnostics). */
        @Volatile var topClass: String? = null
            private set

        /** Counts every change of [topPackage] (window event, service lost, [confirmGame]). Guarded by Companion. */
        private var eventSeq = 0L

        @Volatile private var homePackages: Set<String> = emptySet()

        private const val RECENT_MAX = 8
        private val recent = ArrayDeque<String>()
        private val clockFmt = java.text.SimpleDateFormat("HH:mm:ss.SSS", java.util.Locale.US)

        /** Keep the window event for the run log ([recentEvents]). */
        private fun note(pkg: String, cls: String?, fullScreen: Boolean, tracked: Boolean) {
            synchronized(recent) {          // SimpleDateFormat is not thread-safe: formatted under the lock
                recent.addLast("${clockFmt.format(java.util.Date())} $pkg ($cls) full=$fullScreen " +
                    if (tracked) "tracked" else "ignored")
                while (recent.size > RECENT_MAX) recent.removeFirst()
            }
        }

        fun recentEvents(): List<String> = synchronized(recent) { recent.toList() }

        /**
         * A token while the gate is shut by a window known to send a late event after the game came back: a home-screen
         * app (MIUI's launcher as it stops behind the game) or one of our own full-screen screens (after it launched
         * the game). Both cover the whole screen, so the game cannot be in the frame while one of them really is in
         * front. Null for anything else (another app, a dialog, the shade, no event yet).
         */
        fun staleToken(): Long? = synchronized(Companion) {
            val svc = instance?.get() ?: return null
            val pkg = topPackage ?: return null
            if (pkg == svc.packageName || pkg in homePackages) eventSeq else null
        }

        /** [eventSeq] when the frames last showed the game under a late event ([confirmGame]); -1 = never. */
        private var confirmedSeq = -1L

        /** The frames showed the game while [staleToken] stayed [token]: the game counts as in front until the next
         *  window event (any tracked event moves [eventSeq]). Needs no stored game package. False when another event came
         *  meanwhile; nothing changes then. */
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

        /** The frames showed the game after the last window event ([confirmGame]). */
        fun gameConfirmed(): Boolean = synchronized(Companion) { confirmedSeq == eventSeq && instance?.get() != null }

        /** Called (on the main thread) when the service is turned off or unbound. */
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
