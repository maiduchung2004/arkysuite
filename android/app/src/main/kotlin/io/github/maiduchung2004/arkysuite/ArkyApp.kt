package io.github.maiduchung2004.arkysuite

import android.app.Application

/** Process start: load allowed game packages and apply saved light/dark theme. */
class ArkyApp : Application() {
    override fun onCreate() {
        super.onCreate()
        A11yForegroundGate.reload(this)
        Prefs.applyTheme(Prefs.load(this).theme)
    }
}
