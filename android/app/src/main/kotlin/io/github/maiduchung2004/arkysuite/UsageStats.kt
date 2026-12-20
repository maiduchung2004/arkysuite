package io.github.maiduchung2004.arkysuite

import android.content.Context
import androidx.core.content.edit
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsClient
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import io.github.maiduchung2004.arkysuite.core.stats.UsageStore
import io.github.maiduchung2004.arkysuite.core.stats.UsageTransport
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/** Android opt-in usage statistics wrapper (specs/SPEC_ANALYTICS.md). Default off; release builds only. */
object UsageStats {
    /** The live ingest Worker. Debug builds never send (see [client]). */
    const val DEFAULT_ENDPOINT = "https://arkysuite-activity.maiduchung2004.workers.dev/v1/activity"
    private const val TIMEOUT_MS = 5_000

    private val executor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "arkysuite-usage").apply { isDaemon = true }
    }

    @Volatile private var cachedClient: UsageStatsClient? = null

    private fun client(ctx: Context): UsageStatsClient {
        val existing = cachedClient
        if (existing != null) return existing
        return synchronized(this) {
            cachedClient ?: UsageStatsClient(
                store = PrefsUsageStore(ctx.applicationContext),
                transport = HttpUsageTransport,
                version = BuildConfig.VERSION_NAME,
                endpointProvider = { if (BuildConfig.DEBUG) "" else DEFAULT_ENDPOINT },
            ).also { cachedClient = it }
        }
    }

    fun isEnabled(ctx: Context): Boolean = client(ctx).isEnabled()

    fun setEnabled(ctx: Context, enabled: Boolean): Boolean = client(ctx).setEnabled(enabled)

    /** Queues one event. The time and the switch generation are taken now, so a late task keeps the milestone's day
     *  and a task queued before the switch went off (or off then on) is dropped. */
    fun record(ctx: Context, tool: String) {
        val c = client(ctx.applicationContext)
        val gen = c.generation()
        if (!c.isEnabled()) return
        val atMs = System.currentTimeMillis()
        runCatching {
            executor.execute { c.record(tool, atMs, gen) }
        }
    }

    private class PrefsUsageStore(private val ctx: Context) : UsageStore {
        private val sp get() = Prefs.sp(ctx)

        override val enabled: Boolean
            get() = sp.getBoolean(Prefs.USAGE_STATS_ENABLED, false)

        override val installId: String?
            get() = sp.getString(Prefs.USAGE_INSTALL_ID, null)

        override val sentDay: String?
            get() = sp.getString(Prefs.USAGE_SENT_DAY, null)

        override val sentKeys: Set<String>
            get() = sp.getStringSet(Prefs.USAGE_SENT_KEYS, emptySet())?.toSet() ?: emptySet()

        override val failedDay: String?
            get() = sp.getString(Prefs.USAGE_FAILED_DAY, null)

        override val failedTimes: Map<String, Long>
            get() {
                val raw = sp.getString(Prefs.USAGE_FAILED_MAP, null) ?: return emptyMap()
                return runCatching {
                    val obj = JSONObject(raw)
                    buildMap {
                        for (k in obj.keys()) {
                            put(k, obj.getLong(k))
                        }
                    }
                }.getOrDefault(emptyMap())
            }

        override fun enable(newInstallId: String) {
            sp.edit(commit = true) {
                putBoolean(Prefs.USAGE_STATS_ENABLED, true)
                putString(Prefs.USAGE_INSTALL_ID, newInstallId)
                remove(Prefs.USAGE_SENT_DAY)
                remove(Prefs.USAGE_SENT_KEYS)
                remove(Prefs.USAGE_FAILED_DAY)
                remove(Prefs.USAGE_FAILED_MAP)
            }
        }

        override fun disableAndClear() {
            sp.edit(commit = true) {
                putBoolean(Prefs.USAGE_STATS_ENABLED, false)
                remove(Prefs.USAGE_INSTALL_ID)
                remove(Prefs.USAGE_SENT_DAY)
                remove(Prefs.USAGE_SENT_KEYS)
                remove(Prefs.USAGE_FAILED_DAY)
                remove(Prefs.USAGE_FAILED_MAP)
            }
        }

        override fun saveSent(day: String, keys: Set<String>) {
            sp.edit(commit = true) {
                if (keys.isEmpty()) {
                    remove(Prefs.USAGE_SENT_DAY)
                    remove(Prefs.USAGE_SENT_KEYS)
                } else {
                    putString(Prefs.USAGE_SENT_DAY, day)
                    putStringSet(Prefs.USAGE_SENT_KEYS, keys.toSet())
                }
            }
        }

        override fun saveFailed(day: String, times: Map<String, Long>) {
            sp.edit(commit = true) {
                if (times.isEmpty()) {
                    remove(Prefs.USAGE_FAILED_DAY)
                    remove(Prefs.USAGE_FAILED_MAP)
                } else {
                    val obj = JSONObject()
                    for ((k, v) in times) obj.put(k, v)
                    putString(Prefs.USAGE_FAILED_DAY, day)
                    putString(Prefs.USAGE_FAILED_MAP, obj.toString())
                }
            }
        }
    }

    private object HttpUsageTransport : UsageTransport {
        override fun post(url: String, jsonBody: String): Boolean = try {
            val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                instanceFollowRedirects = false
                useCaches = false
                connectTimeout = TIMEOUT_MS
                readTimeout = TIMEOUT_MS
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("User-Agent", "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
            }
            try {
                val bytes = jsonBody.toByteArray(Charsets.UTF_8)
                conn.setFixedLengthStreamingMode(bytes.size)
                conn.outputStream.use { it.write(bytes) }
                UsageStatsCore.isAccepted(conn.responseCode)
            } finally {
                conn.disconnect()
            }
        } catch (_: Exception) {
            false
        }
    }
}
