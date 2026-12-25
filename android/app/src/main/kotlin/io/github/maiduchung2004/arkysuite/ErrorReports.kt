package io.github.maiduchung2004.arkysuite

import android.app.Application
import android.content.Context
import androidx.core.content.edit
import io.github.maiduchung2004.arkysuite.core.errors.CrashHandler
import io.github.maiduchung2004.arkysuite.core.errors.CrashLog
import io.github.maiduchung2004.arkysuite.core.errors.ErrorReportsClient
import io.github.maiduchung2004.arkysuite.core.errors.SavedErrorStore
import io.github.maiduchung2004.arkysuite.core.errors.SavedValues
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.net.JsonPost
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors

object ErrorReports {
    private const val ENDPOINT = "https://arkysuite-activity.maiduchung2004.workers.dev/v1/error"

    private val executor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "arkysuite-errors").apply { isDaemon = true }
    }

    @Volatile private var cachedClient: ErrorReportsClient? = null

    private fun client(ctx: Context): ErrorReportsClient = cachedClient ?: synchronized(this) {
        cachedClient ?: ErrorReportsClient(
            store = SavedErrorStore(PrefsValues(ctx.applicationContext)),
            transport = { url, body -> JsonPost.send(url, body, "Arkysuite-Android/${BuildConfig.VERSION_NAME}") },
            version = BuildConfig.VERSION_NAME,
            endpointProvider = { if (BuildConfig.DEBUG) "" else ENDPOINT },
        ).also { cachedClient = it }
    }

    fun isEnabled(ctx: Context): Boolean = client(ctx).isEnabled()

    fun setEnabled(ctx: Context, enabled: Boolean) = client(ctx).setEnabled(enabled)

    fun installCrashHandler(app: Application) {
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler(CrashHandler(previous) { thread, error ->
            val tool = (thread as? BotThread)?.tool
            ignoreErrors { writeCrash(app, tool, thread, error) }
            record(app, tool, error)
        })
    }

    private fun writeCrash(ctx: Context, tool: Tool?, thread: Thread, error: Throwable) = CrashLog(RunFiles.crashFile(ctx)).add(
        time = SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS", Locale.US).format(Date()),
        version = BuildConfig.VERSION_NAME,
        build = RunFiles.BUILD,
        tool = tool?.key ?: "none",
        thread = thread.name,
        error = error,
    )

    fun report(ctx: Context, tool: Tool, error: Throwable) {
        ignoreErrors { if (record(ctx, tool, error)) sendQueued(ctx) }
    }

    fun sendQueued(ctx: Context) {
        ignoreErrors { executor.execute { client(ctx).sendQueued() } }
    }

    private fun record(ctx: Context, tool: Tool?, error: Throwable): Boolean =
        client(ctx).record(FeedbackCore.toolName(tool?.key.orEmpty()), error)

    internal class PrefsValues(private val ctx: Context) : SavedValues {
        override fun read(key: String): Any? = Prefs.sp(ctx).all[key]

        override fun write(changes: Map<String, Any?>) = Prefs.sp(ctx).edit(commit = true) {
            for ((key, value) in changes) when (value) {
                null -> remove(key)
                is Boolean -> putBoolean(key, value)
                is Set<*> -> putStringSet(key, value.filterIsInstance<String>().toSet())
                else -> putString(key, value.toString())
            }
        }
    }
}
