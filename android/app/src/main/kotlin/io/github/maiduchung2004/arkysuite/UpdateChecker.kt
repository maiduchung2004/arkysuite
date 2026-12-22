package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import androidx.core.net.toUri
import io.github.maiduchung2004.arkysuite.core.bot.ReleaseEntry
import io.github.maiduchung2004.arkysuite.core.bot.ReleaseMatcher
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL

object UpdateChecker {
    const val REPO_URL = "https://github.com/maiduchung2004/arkysuite"
    const val RELEASES_URL = "$REPO_URL/releases"
    const val ISSUES_URL = "$REPO_URL/issues"
    private const val RELEASES_API = "https://api.github.com/repos/maiduchung2004/arkysuite/releases?per_page=10"
    private const val CHECK_EVERY_MS = 24L * 3600L * 1000L

    enum class Outcome { FOUND, NO_APK, ERROR }

    data class CheckResult(val outcome: Outcome, val tag: String? = null, val url: String? = null)

    private val main = Handler(Looper.getMainLooper())

    fun versionTuple(tag: String?): List<Int>? = ReleaseMatcher.versionTuple(tag)

    fun isNewer(remoteTag: String?, currentVersion: String = BuildConfig.VERSION_NAME): Boolean =
        ReleaseMatcher.isNewer(remoteTag, currentVersion)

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
            val entries = buildList {
                for (i in 0 until arr.length()) {
                    val rel = arr.optJSONObject(i) ?: continue
                    val assets = rel.optJSONArray("assets")
                    val names = buildList {
                        if (assets != null) {
                            for (j in 0 until assets.length()) {
                                assets.optJSONObject(j)?.optString("name", "")?.let { add(it) }
                            }
                        }
                    }
                    add(ReleaseEntry(
                        tag = rel.optString("tag_name", ""),
                        url = rel.optString("html_url", RELEASES_URL),
                        draft = rel.optBoolean("draft", false),
                        prerelease = rel.optBoolean("prerelease", false),
                        assetNames = names,
                    ))
                }
            }
            val found = ReleaseMatcher.pickLatestApk(entries, RELEASES_URL)
            if (found != null) CheckResult(Outcome.FOUND, found.first, found.second)
            else CheckResult(Outcome.NO_APK)
        } finally {
            conn.disconnect()
        }
    } catch (_: Exception) {
        CheckResult(Outcome.ERROR)
    }

    fun openUrl(ctx: Context, url: String) {
        ignoreErrors {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, url.toUri()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}
