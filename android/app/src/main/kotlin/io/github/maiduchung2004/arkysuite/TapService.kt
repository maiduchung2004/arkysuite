package io.github.maiduchung2004.arkysuite

import android.accessibilityservice.AccessibilityService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.text.TextUtils
import android.view.accessibility.AccessibilityEvent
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
        instance = WeakReference(this)
        A11yForegroundGate.reload(this)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event == null || event.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        var pkg = event.packageName?.toString() ?: return
        val cls = event.className?.toString()
        if (pkg == packageName) {
            // Only the floating panel (an overlay window, not a full-screen app) keeps the gate as it is. Our own
            // activities (MainActivity, OnboardingActivity, their dialogs) are full-screen and
            // close the gate, so no tap planned on an older game frame can land on them; the game's own
            // window-state event reopens it when it comes back. The debug build's fake shop (DebugShopActivity)
            // counts as the "game" under a pseudo package for the AVD smoke test.
            if (cls == null) return
            pkg = when {
                BuildConfig.DEBUG && cls.endsWith(".DebugShopActivity") -> Prefs.DEBUG_GAME_PACKAGE
                isOwnScreen(cls) -> packageName
                else -> return
            }
        } else if (!shouldTrackWindow(event.isFullScreen, cls)) {
            // Ignore small non-fullscreen system/vendor overlays (e.g. Xiaomi Game Turbo, gesture bars, screen
            // recording pills, toasts) so they do not overwrite the game package while the game stays in front.
            return
        }
        topPackage = pkg
        topClass = cls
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
        if (instance?.get() === this) instance = null
        topPackage = null
        topClass = null
        for (l in lostListeners) runCatching { l.run() }
    }

    companion object {
        @Volatile private var instance: WeakReference<TapService>? = null

        private val BLOCKING_WINDOW_HINTS = listOf(
            "Activity", "Dialog", "Alert", "Notification", "Shade",
            "StatusBar", "Keyguard", "Recents", "Launcher", "InCall", "Permission",
        )

        /**
         * Whether a window-state event from another package should update [topPackage]. Full-screen windows always
         * do; non-fullscreen ones only do when their class name looks like a blocking screen/panel/dialog, ignoring
         * small system overlays (Game Turbo handles, gesture bars, recording pills, toasts).
         */
        fun shouldTrackWindow(fullScreen: Boolean, cls: String?): Boolean {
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

        /** Called (on the main thread) when the service is turned off or unbound. */
        val lostListeners = CopyOnWriteArrayList<Runnable>()

        fun current(): TapService? = instance?.get()

        /** Running now, or at least switched on in the system settings (it may still be binding). */
        fun isEnabled(ctx: Context): Boolean {
            if (current() != null) return true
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
