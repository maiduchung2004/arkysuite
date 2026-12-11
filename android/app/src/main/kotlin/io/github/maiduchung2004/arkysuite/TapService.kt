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
        if (pkg == packageName) {
            // Only the floating panel (an overlay window, not a full-screen app) keeps the gate as it is. Our own
            // activities (MainActivity, OnboardingActivity, their dialogs) are full-screen and
            // close the gate, so no tap planned on an older game frame can land on them; the game's own
            // window-state event reopens it when it comes back. The debug build's fake shop (DebugShopActivity)
            // counts as the "game" under a pseudo package for the AVD smoke test.
            val cls = event.className?.toString() ?: return
            pkg = when {
                BuildConfig.DEBUG && cls.endsWith(".DebugShopActivity") -> Prefs.DEBUG_GAME_PACKAGE
                isOwnScreen(cls) -> packageName
                else -> return
            }
        }
        topPackage = pkg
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
        for (l in lostListeners) runCatching { l.run() }
    }

    companion object {
        @Volatile private var instance: WeakReference<TapService>? = null

        /**
         * A window-state class name of ours that is a full-screen screen: any Activity of this app (MainActivity,
         * OnboardingActivity) or a dialog shown over one. The panel window reports a View class
         * (PanelView / FrameLayout), which is not one.
         */
        fun isOwnScreen(cls: String): Boolean = cls.endsWith("Activity") || cls.contains("Dialog")

        /** Last foreground package seen (null = none yet, or the service is off). */
        @Volatile var topPackage: String? = null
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
