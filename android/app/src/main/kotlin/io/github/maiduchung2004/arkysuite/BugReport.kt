package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.widget.Toast
import androidx.annotation.RequiresApi
import androidx.appcompat.app.AlertDialog
import androidx.core.net.toUri
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import java.io.File

object BugReport {
    internal fun show(
        a: Activity,
        saveAs: (File) -> Unit,
        prefillError: String? = null,
        initialState: ReportDialog.State? = null,
        onClosed: () -> Unit = {},
    ): ReportDialog = ReportDialog(a, saveAs, prefillError, initialState, onClosed).show()

    private fun toolName(a: Activity): String = a.getString(Prefs.tool(a).nameRes)

    internal fun runId(a: Activity): String? = RunFiles.latestRunId(a, Prefs.tool(a))

    internal fun deviceInfo(a: Activity): String = buildString {
        append("App: Arkysuite Android ").append(BuildConfig.VERSION_NAME).append('\n')
        append("Tool: ").append(toolName(a)).append('\n')
        append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n')
        append("Android: ").append(Build.VERSION.RELEASE).append(" (API ").append(Build.VERSION.SDK_INT).append(')')
        if (Prefs.tool(a) == Tool.DRAFT_HELPER) append('\n').append(DraftData.reportDetails(a))
    }

    internal fun github(a: Activity, saveAs: (File) -> Unit, includePictures: Boolean = false) {
        val app = a.applicationContext
        val runId = runId(a)
        Thread({
            val made = Screens.zipRunBlocking(app, runId, includePictures, FeedbackCore.FILE_MAX)
            val zip = made.getOrNull()
            val saved = if (zip != null && Build.VERSION.SDK_INT >= 29 && !closed(a)) saveToDownloads(app, zip) else null
            a.runOnUiThread {
                val error = made.exceptionOrNull()
                when {
                    error != null -> openIssueWith(a, null, a.getString(R.string.err_file_could_not_be_created, FeedbackCore.fileErrorText(error)))
                    saved != null -> attachHint(a, "${Environment.DIRECTORY_DOWNLOADS}/$saved")
                    closed(a) -> {}
                    zip == null -> openIssue(a)
                    else -> saveAs(zip)
                }
            }
        }, "arkysuite-save").apply { isDaemon = true }.start()
    }

    private fun closed(a: Activity) = a.isFinishing || a.isDestroyed

    fun saveTo(a: Activity, zip: File, uri: Uri) {
        val app = a.applicationContext
        Thread({
            val name = runCatching {
                app.contentResolver.openOutputStream(uri)!!.use { out -> zip.inputStream().use { it.copyTo(out) } }
                displayName(app, uri) ?: zip.name
            }.getOrNull()
            a.runOnUiThread {
                if (closed(a)) return@runOnUiThread
                if (name != null) attachHint(a, name)
                else {
                    Toast.makeText(a, R.string.msg_save_failed, Toast.LENGTH_LONG).show()
                    openIssue(a)
                }
            }
        }, "arkysuite-save").apply { isDaemon = true }.start()
    }

    private fun attachHint(a: Activity, where: String) =
        openIssueWith(a, R.string.title_file_saved, a.getString(R.string.msg_attach_saved_file, where))

    private fun openIssueWith(a: Activity, title: Int?, message: String) {
        if (closed(a)) {
            Toast.makeText(a.applicationContext, message, Toast.LENGTH_LONG).show()
            return
        }
        AlertDialog.Builder(a)
            .apply { title?.let(::setTitle) }
            .setMessage(message)
            .setPositiveButton(R.string.btn_open_github_issue) { _, _ -> openIssue(a) }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    fun openIssue(a: Activity) {
        val url = (UpdateChecker.ISSUES_URL + "/new").toUri().buildUpon()
            .appendQueryParameter("template", "bug.yml")
            .appendQueryParameter("title", "[${toolName(a)}] ")
            .appendQueryParameter("tool", toolName(a))
            .appendQueryParameter("version", "Android ${BuildConfig.VERSION_NAME}")
            .appendQueryParameter("env", deviceInfo(a))
            .build()
        UpdateChecker.openUrl(a, url.toString())
    }

    internal fun openIdea(a: Activity) {
        val url = (UpdateChecker.ISSUES_URL + "/new").toUri().buildUpon()
            .appendQueryParameter("template", "idea.yml")
            .appendQueryParameter("title", "[Feedback] ")
            .appendQueryParameter("tool", toolName(a))
            .appendQueryParameter("version", "Android ${BuildConfig.VERSION_NAME}")
            .build()
        UpdateChecker.openUrl(a, url.toString())
    }

    @RequiresApi(29)
    private fun saveToDownloads(ctx: Context, zip: File): String? {
        val cr = ctx.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, zip.name)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/zip")
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = runCatching { cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) }.getOrNull() ?: return null
        return runCatching {
            cr.openOutputStream(uri)!!.use { out -> zip.inputStream().use { it.copyTo(out) } }
            cr.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            displayName(ctx, uri) ?: zip.name
        }.getOrElse {
            try { cr.delete(uri, null, null) } catch (_: Exception) {}
            null
        }
    }

    fun deleteSavedCopies(ctx: Context) {
        if (Build.VERSION.SDK_INT < 29) return
        runCatching {
            ctx.contentResolver.delete(MediaStore.Downloads.EXTERNAL_CONTENT_URI,
                "${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ?", arrayOf("arkysuite_diag_%"))
        }
    }

    private fun displayName(ctx: Context, uri: Uri): String? = runCatching {
        ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        }
    }.getOrNull()
}
