package io.github.maiduchung2004.arkysuite.core.bot

data class ForegroundEventResult(val tracked: Boolean, val trackedPackage: String?, val logEntry: String)

class ForegroundTracker(private val maxRecent: Int = 8) {
    @Volatile var topPackage: String? = null
        private set

    @Volatile var topClass: String? = null
        private set

    @Volatile private var homePackages: Set<String> = emptySet()
    private var eventSeq = 0L
    private var confirmedSeq = -1L
    private val recent = ArrayDeque<String>()

    fun setHomePackages(pkgs: Set<String>) {
        homePackages = pkgs
    }

    fun onWindowEvent(
        rawPkg: String,
        cls: String?,
        fullScreen: Boolean,
        ownPackage: String,
        debugMode: Boolean,
        debugGamePackage: String,
        clockLabel: String,
    ): ForegroundEventResult {
        val mappedPkg = if (rawPkg == ownPackage) {
            when {
                cls == null -> null
                debugMode && cls.endsWith(".DebugShopActivity") -> debugGamePackage
                isOwnScreen(cls) -> ownPackage
                else -> null
            }
        } else if (shouldTrackWindow(fullScreen, cls)) {
            rawPkg
        } else {
            null
        }
        val tracked = mappedPkg != null
        val entry = "$clockLabel $rawPkg ($cls) full=$fullScreen ${if (tracked) "tracked" else "ignored"}"
        note(entry)
        if (!tracked) return ForegroundEventResult(false, null, entry)
        synchronized(this) {
            topPackage = mappedPkg
            topClass = cls
            eventSeq++
        }
        return ForegroundEventResult(true, mappedPkg, entry)
    }

    @Synchronized fun staleToken(serviceConnected: Boolean, ownPackage: String): Long? {
        if (!serviceConnected) return null
        val pkg = topPackage ?: return null
        return if (pkg == ownPackage || pkg in homePackages) eventSeq else null
    }

    fun confirmGame(token: Long, serviceConnected: Boolean, clockLabel: String): Boolean {
        val top: String?
        synchronized(this) {
            if (!serviceConnected || eventSeq != token) return false
            confirmedSeq = eventSeq
            top = topPackage
        }
        note("$clockLabel ${top ?: "-"} ((game seen in the frames)) full=true tracked")
        return true
    }

    @Synchronized fun gameConfirmed(serviceConnected: Boolean): Boolean =
        serviceConnected && confirmedSeq == eventSeq

    @Synchronized fun recentEvents(): List<String> = recent.toList()

    @Synchronized fun reset() {
        topPackage = null
        topClass = null
        eventSeq++
    }

    @Synchronized private fun note(entry: String) {
        recent.addLast(entry)
        while (recent.size > maxRecent) recent.removeFirst()
    }

    companion object {
        val BLOCKING_WINDOW_HINTS = listOf(
            "Activity", "Dialog", "Alert", "Notification", "Shade",
            "StatusBar", "Keyguard", "Recents", "Launcher", "InCall", "Permission",
        )

        val TRANSIENT_WINDOW_HINTS = listOf("VolumePanel", "VolumeDialog", "AlertDialogWithDelegate")

        fun shouldTrackWindow(fullScreen: Boolean, cls: String?): Boolean {
            if (!cls.isNullOrBlank() && TRANSIENT_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }) return false
            if (fullScreen) return true
            if (cls.isNullOrBlank()) return false
            return BLOCKING_WINDOW_HINTS.any { cls.contains(it, ignoreCase = true) }
        }

        fun isOwnScreen(cls: String): Boolean = cls.endsWith("Activity") || cls.contains("Dialog")
    }
}
