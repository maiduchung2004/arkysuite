package io.github.maiduchung2004.arkysuite

import android.app.ActivityManager
import android.content.ComponentCallbacks2
import android.content.Context
import android.content.res.Configuration
import android.os.Build
import android.os.PowerManager

/** Writes heat and low memory into the run log when they change. Android 14 and newer no longer tell a running app about low memory. */
class PhoneWatch(ctx: Context, private val log: AndroidBotLog) : ComponentCallbacks2 {
    private val app = ctx.applicationContext
    private val power = app.getSystemService(PowerManager::class.java)
    private var heatListener: PowerManager.OnThermalStatusChangedListener? = null
    private var heat = -1
    private var trimLevel = 0

    fun start() {
        log.trace(::memory)
        ignoreErrors { app.registerComponentCallbacks(this) }
        if (Build.VERSION.SDK_INT < 29) return
        val listener = PowerManager.OnThermalStatusChangedListener(::noteHeat)
        ignoreErrors {
            power.addThermalStatusListener(listener)
            heatListener = listener
        }
    }

    fun stop() {
        ignoreErrors { app.unregisterComponentCallbacks(this) }
        if (Build.VERSION.SDK_INT >= 29) ignoreErrors { heatListener?.let(power::removeThermalStatusListener) }
        heatListener = null
        log.trace(::memory)
    }

    private fun noteHeat(status: Int) {
        if (status == heat) return
        heat = status
        log.trace { "heat status=$status ${HEAT.getOrNull(status).orEmpty()}" }
    }

    private fun memory(): String {
        val now = ActivityManager.MemoryInfo().also { app.getSystemService(ActivityManager::class.java).getMemoryInfo(it) }
        return "memory free=${now.availMem / MB} MB of ${now.totalMem / MB}, low=${now.lowMemory}"
    }

    override fun onTrimMemory(level: Int) {
        if (level < TRIM_RUNNING_LOW || level == ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN || level == trimLevel) return
        trimLevel = level
        log.trace { "low memory: trim level=$level, ${memory()}" }
    }

    @Deprecated("Deprecated in Java")
    override fun onLowMemory() = log.trace { "low memory: ${memory()}" }

    override fun onConfigurationChanged(newConfig: Configuration) = Unit

    private companion object {
        const val MB = 1024 * 1024
        const val TRIM_RUNNING_LOW = 10
        val HEAT = listOf("none", "light", "moderate", "severe", "critical", "emergency", "shutdown")
    }
}
