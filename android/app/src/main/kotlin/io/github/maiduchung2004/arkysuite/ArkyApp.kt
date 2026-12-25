package io.github.maiduchung2004.arkysuite

import android.app.Application
import io.github.maiduchung2004.arkysuite.core.errors.CrashLog

class ArkyApp : Application() {
    override fun onCreate() {
        super.onCreate()
        ErrorReports.installCrashHandler(this)
        ignoreErrors { RunFiles.endDeadRun(this) }
        ignoreErrors { CrashLog(RunFiles.crashFile(this)).trim() }
        A11yForegroundGate.reload(this)
        Prefs.applyTheme(Prefs.load(this).theme)
    }
}
