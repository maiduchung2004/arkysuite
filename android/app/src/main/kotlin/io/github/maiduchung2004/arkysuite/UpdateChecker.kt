package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL

/**
 * Checks GitHub public releases for a newer Android APK release (ignores PC-only releases without .apk assets).
 * Supports both `android-vX.Y.Z` and `vX.Y.Z` tags as long as the release attaches an `.apk`. Optional usage stats are handled separately in `UsageStats.kt` (off by default).
 */
object UpdateChecker {
    const val REPO_URL = "https://github.com/maiduchung2004/arkysuite"
    const val RELEASES_URL = "$REPO_URL/releases"
    const val ISSUES_URL = "$REPO_URL/issues"
    private const val RELEASES_API = "https://api.github.com/repos/maiduchung2004/arkysuite/releases?per_page=10"
    private const val CHECK_EVERY_MS = 24L * 3600L * 1000L

    /** FOUND: an APK release ([tag], [url]); NO_APK: the page holds no APK release, so the state is unknown
     *  (not "up to date"); ERROR: network or HTTP failure. */
    enum class Outcome { FOUND, NO_APK, ERROR }

    data class CheckResult(val outcome: Outcome, val tag: String? = null, val url: String? = null)

    private val main = Handler(Looper.getMainLooper())

    fun versionTuple(tag: String?): List<Int>? {
        if (tag.isNullOrBlank()) return null
        val s = tag.trim()
            .removePrefix("android-").removePrefix("ANDROID-")
            .removePrefix("v").removePrefix("V")
            .substringBefore('-')
        val parts = s.split('.')
        if (parts.isEmpty()) return null
        return parts.map { it.toIntOrNull() ?: return null }
    }

    fun isNewer(remoteTag: String?, currentVersion: String = BuildConfig.VERSION_NAME): Boolean {
        val r = versionTuple(remoteTag) ?: return false
        val c = versionTuple(currentVersion) ?: return false
        val len = maxOf(r.size, c.size)
        for (i in 0 until len) {
            val rv = r.getOrElse(i) { 0 }
            val cv = c.getOrElse(i) { 0 }
            if (rv != cv) return rv > cv
        }
        return false
    }

    /** Fetch latest Android APK release on a background thread. When [manual] is false, respects 24h cooldown.
     *  A newer release is stored in Prefs (Prefs.foundUpdate) so the banner survives recreation; a release that is
     *  not newer clears it. */
    fun checkAsync(ctx: Context, manual: Boolean, onResult: (CheckResult) -> Unit) {
        val app = ctx.applicationContext
        if (!manual) {
            val s = Prefs.load(app)
            if (!s.checkUpdates) return
            val last = Prefs.lastUpdateCheck(app)
            if (System.currentTimeMillis() - last < CHECK_EVERY_MS) return
        }
        Thread({
            val res = fetchLatestApkRelease()
            if (res.outcome != Outcome.ERROR) Prefs.setLastUpdateCheck(app, System.currentTimeMillis())
            if (res.outcome == Outcome.FOUND) {
                Prefs.setFoundUpdate(app, res.tag.takeIf { isNewer(it) }, res.url)
            }
            main.post { onResult(res) }
        }, "arkysuite-update").apply { isDaemon = true }.start()
    }

    private fun fetchLatestApkRelease(): CheckResult = try {
        val conn = (URL(RELEASES_API).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 8_000
            readTimeout = 8_000
            setRequestProperty("User-Agent", "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
            setRequestProperty("Accept", "application/vnd.github+json")
        }
        try {
            if (conn.responseCode != 200) return CheckResult(Outcome.ERROR)
            val body = conn.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            val arr = JSONArray(body)
            for (i in 0 until arr.length()) {
                val rel = arr.optJSONObject(i) ?: continue
                if (rel.optBoolean("draft", false) || rel.optBoolean("prerelease", false)) continue
                val assets = rel.optJSONArray("assets") ?: continue
                var hasApk = false
                for (j in 0 until assets.length()) {
                    val name = assets.optJSONObject(j)?.optString("name", "") ?: ""
                    if (name.endsWith(".apk", ignoreCase = true)) { hasApk = true; break }
                }
                if (!hasApk) continue
                val tag = rel.optString("tag_name", "")
                if (versionTuple(tag) != null) {
                    val url = rel.optString("html_url", RELEASES_URL).ifBlank { RELEASES_URL }
                    return CheckResult(Outcome.FOUND, tag, url)
                }
            }
            // No Android APK release among the latest releases: unknown, not "up to date".
            CheckResult(Outcome.NO_APK)
        } finally {
            conn.disconnect()
        }
    } catch (_: Exception) {
        CheckResult(Outcome.ERROR)
    }

    fun openUrl(ctx: Context, url: String) {
        runCatching {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}
