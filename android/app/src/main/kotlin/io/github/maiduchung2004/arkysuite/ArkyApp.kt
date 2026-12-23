package io.github.maiduchung2004.arkysuite

import android.app.Application

class ArkyApp : Application() {
    override fun onCreate() {
        super.onCreate()
        ErrorReports.installCrashHandler(this)
        A11yForegroundGate.reload(this)
        Prefs.applyTheme(Prefs.load(this).theme)
    }
}
