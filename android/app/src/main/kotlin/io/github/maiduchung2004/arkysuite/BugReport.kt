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
import java.io.File

/**
 * Report a problem / Send feedback (top bar). [show] opens [ReportDialog], which sends the report in the app
 * (specs/SPEC_FEEDBACK.md). The public way stays here:
 * - GitHub issue: the bug.yml issue form with tool, version and device info filled in (GitHub cannot take a file by
 *   URL), after the zip is saved where the user can pick it (Downloads on API 29+, else a "save as" screen).
 * - GitHub feedback: the idea.yml form with tool and version, no file.
 */
object BugReport {
    /** The dialog. [saveAs] opens a "save as" screen for the zip (the activity's CreateDocument launcher), used when
     *  Downloads cannot take it on the GitHub way. */
    internal fun show(
        a: Activity,
        saveAs: (File) -> Unit,
        prefillError: String? = null,
        initialState: ReportDialog.State? = null,
        onClosed: () -> Unit = {},
    ): ReportDialog = ReportDialog(a, saveAs, prefillError, initialState, onClosed).show()

    private fun toolName(a: Activity): String = a.getString(Prefs.tool(a).nameRes)

    /** The newest run of the tool picked now (as the Log tab), so the file matches the "Tool:" line. */
    internal fun runId(a: Activity): String? = RunFiles.latestRunId(a, Prefs.tool(a))

    /** "Arkysuite Android 1.7.0", tool, device maker/model and Android version: the report's details and the issue's
     *  env field. No log: it goes in the zip (and a long URL gets "414 URI Too Long" on GitHub). */
    internal fun deviceInfo(a: Activity): String = buildString {
        append("App: Arkysuite Android ").append(BuildConfig.VERSION_NAME).append('\n')
        append("Tool: ").append(toolName(a)).append('\n')
        append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n')
        append("Android: ").append(Build.VERSION.RELEASE).append(" (API ").append(Build.VERSION.SDK_INT).append(')')
    }

    // ------------------------------------------------------------------ GitHub issue
    internal fun github(a: Activity, saveAs: (File) -> Unit, includePictures: Boolean = false) {
        Screens.zipRunAsync(a, runId(a), includePictures = includePictures, maxBytes = io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.FILE_MAX) { zip ->
            when {
                zip == null -> openIssue(a)          // no run yet: the issue without a file
                Build.VERSION.SDK_INT >= 29 -> {
                    val app = a.applicationContext
                    Thread({
                        val name = saveToDownloads(app, zip)
                        a.runOnUiThread {
                            if (a.isFinishing || a.isDestroyed) return@runOnUiThread
                            if (name != null) attachHint(a, "${Environment.DIRECTORY_DOWNLOADS}/$name")
                            else saveAs(zip)
                        }
                    }, "arkysuite-save").apply { isDaemon = true }.start()
                }
                else -> saveAs(zip)
            }
        }
    }

    /** Copies [zip] to [uri] (picked in the "save as" screen) off the UI thread, then says where it is; a failed
     *  copy still opens the issue. */
    fun saveTo(a: Activity, zip: File, uri: Uri) {
        val app = a.applicationContext
        Thread({
            val name = runCatching {
                app.contentResolver.openOutputStream(uri)!!.use { out -> zip.inputStream().use { it.copyTo(out) } }
                displayName(app, uri) ?: zip.name
            }.getOrNull()
            a.runOnUiThread {
                if (a.isFinishing || a.isDestroyed) return@runOnUiThread
                if (name != null) attachHint(a, name)
                else {
                    Toast.makeText(a, R.string.msg_save_failed, Toast.LENGTH_LONG).show()
                    openIssue(a)
                }
            }
        }, "arkysuite-save").apply { isDaemon = true }.start()
    }

    /** Where the file is and how to attach it, then Open GitHub issue. */
    private fun attachHint(a: Activity, where: String) {
        AlertDialog.Builder(a)
            .setTitle(R.string.title_file_saved)
            .setMessage(a.getString(R.string.msg_attach_saved_file, where))
            .setPositiveButton(R.string.btn_open_github_issue) { _, _ -> openIssue(a) }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    /** The repo's "Report a problem" issue form (`.github/ISSUE_TEMPLATE/bug.yml`; blank issues are off, so a plain
     *  `body=` would be dropped) with its fields filled by id, as the PC tools do (shared/report.py github_link):
     *  title "[tool] ", tool, version, env (technical details). The user writes "What happened?" and attaches the zip. */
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

    /** The repo's "Send feedback" issue form (`idea.yml`), title "[Feedback] ", tool and version, as the PC tools do
     *  (shared/report.py github_link). */
    internal fun openIdea(a: Activity) {
        val url = (UpdateChecker.ISSUES_URL + "/new").toUri().buildUpon()
            .appendQueryParameter("template", "idea.yml")
            .appendQueryParameter("title", "[Feedback] ")
            .appendQueryParameter("tool", toolName(a))
            .appendQueryParameter("version", "Android ${BuildConfig.VERSION_NAME}")
            .build()
        UpdateChecker.openUrl(a, url.toString())
    }

    /** Puts [zip] in Downloads (MediaStore, no permission on API 29+); its shown name (Android adds " (1)" to a
     *  name already there), or null when it failed. */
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
            try { cr.delete(uri, null, null) } catch (_: Exception) {}      // drop the half-written file
            null
        }
    }

    /** Delete diagnostics (History tab): also removes the copies Open GitHub issue put in Downloads. An app may
     *  delete the MediaStore rows it added without any permission; other apps' files are not touched. Copies saved
     *  through the "save as" screen (API 26-28) are where the user chose and stay. */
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
