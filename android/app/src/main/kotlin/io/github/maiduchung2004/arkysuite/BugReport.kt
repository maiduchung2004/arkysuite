package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.widget.LinearLayout
import android.widget.Toast
import androidx.annotation.RequiresApi
import androidx.appcompat.app.AlertDialog
import androidx.core.net.toUri
import java.io.File
import java.util.Locale

/**
 * Report a bug (top bar): two ways to reach the developer, both opened by the user, nothing uploaded by the app
 * (INTERNET stays for the update check only):
 * - Email: the user's email app with the address, a subject, device info and the newest run's diagnostics zip
 *   attached (FileProvider + FLAG_GRANT_READ_URI_PERMISSION). Not public.
 * - GitHub issue: the bug.yml issue form with tool, version and device info filled in (GitHub cannot take a file by
 *   URL), after the zip is saved where the user can pick it (Downloads on API 29+, else a "save as" screen).
 */
object BugReport {
    /** The project's public mailbox for bug reports. */
    const val EMAIL = "arkysuite@gmail.com"

    /** Email apps take about 25 MB, counted after base64 (+33 %), so a bigger zip is not attached. */
    private const val EMAIL_MAX_BYTES = 18L * 1024 * 1024

    /** The dialog: a privacy note, Send email (with the note that only the developer sees it), Open GitHub issue
     *  (public page, the file is saved for you to attach), Cancel. [saveAs] opens a "save as" screen for the zip
     *  (the activity's CreateDocument launcher), used when Downloads cannot take it. */
    fun show(a: Activity, saveAs: (File) -> Unit) {
        val col = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            val p = Ui.dp(a, 24f)
            setPadding(p, Ui.dp(a, 8f), p, 0)
        }
        lateinit var dlg: AlertDialog
        col.addView(Ui.note(a, a.getString(R.string.note_diag_contents)), Ui.matchWrap())
        col.addView(Ui.button(a, a.getString(R.string.btn_send_email)) { dlg.dismiss(); email(a, saveAs) }.apply {
            minHeight = Ui.dp(a, 48f)
        }, Ui.matchWrap(Ui.dp(a, 12f)))
        col.addView(Ui.note(a, a.getString(R.string.note_email_private)), Ui.matchWrap())
        col.addView(Ui.button(a, a.getString(R.string.btn_open_github_issue), outlined = true) {
            dlg.dismiss(); github(a, saveAs)
        }.apply { minHeight = Ui.dp(a, 48f) }, Ui.matchWrap(Ui.dp(a, 12f)))
        col.addView(Ui.note(a, a.getString(R.string.note_github_public)), Ui.matchWrap())
        dlg = AlertDialog.Builder(a)
            .setTitle(R.string.report_title)
            .setView(col)
            .setNegativeButton(R.string.btn_cancel, null)
            .create()
        dlg.show()
    }

    /** "Arkysuite 1.7.0 · Secret Shop: bug report" (email subject, issue title). */
    private fun subject(a: Activity): String =
        a.getString(R.string.report_subject, BuildConfig.VERSION_NAME, toolName(a))

    private fun toolName(a: Activity): String = a.getString(Prefs.tool(a).nameRes)

    /** The newest run of the tool picked now (as the Log tab), so the file matches the "Tool:" line. */
    private fun runId(a: Activity): String? = RunFiles.latestRunId(a, Prefs.tool(a))

    /** "Arkysuite Android 1.7.0", tool, device maker/model and Android version. No log: it goes in the zip (and a
     *  long URL gets "414 URI Too Long" on GitHub). */
    private fun deviceInfo(a: Activity): String = buildString {
        append("App: Arkysuite Android ").append(BuildConfig.VERSION_NAME).append('\n')
        append("Tool: ").append(toolName(a)).append('\n')
        append("Device: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n')
        append("Android: ").append(Build.VERSION.RELEASE).append(" (API ").append(Build.VERSION.SDK_INT).append(')')
    }

    /** The email body: [deviceInfo], then empty headings for the user to fill in. */
    private fun emailBody(a: Activity): String = deviceInfo(a) + "\n\n" +
        a.getString(R.string.report_what_happened) + "\n\n\n" + a.getString(R.string.report_steps) + "\n\n"

    // ------------------------------------------------------------------ Email
    /** The packages of the email apps (they answer mailto:; seen through the manifest's <queries>). */
    private fun emailApps(ctx: Context): List<String> =
        ctx.packageManager.queryIntentActivities(Intent(Intent.ACTION_SENDTO, "mailto:".toUri()), 0)
            .map { it.activityInfo.packageName }.distinct()

    private fun email(a: Activity, saveAs: (File) -> Unit) {
        if (emailApps(a).isEmpty()) {
            AlertDialog.Builder(a)
                .setMessage(R.string.msg_no_email_app)
                .setPositiveButton(R.string.btn_open_github_issue) { _, _ -> github(a, saveAs) }
                .setNegativeButton(R.string.btn_cancel, null)
                .show()
            return
        }
        Screens.zipRunAsync(a, runId(a)) { zip ->
            if (zip != null && zip.length() > EMAIL_MAX_BYTES) {
                // too big to attach: the email without it, or the GitHub path (Downloads takes any size)
                val mb = String.format(Locale.US, "%.1f", zip.length() / (1024.0 * 1024.0))
                AlertDialog.Builder(a)
                    .setMessage(a.getString(R.string.msg_zip_too_big, mb))
                    .setPositiveButton(R.string.btn_send_email) { _, _ -> sendEmail(a, null) }
                    .setNeutralButton(R.string.btn_open_github_issue) { _, _ -> github(a, saveAs) }
                    .setNegativeButton(R.string.btn_cancel, null)
                    .show()
            } else sendEmail(a, zip)
        }
    }

    /** ACTION_SEND (it can carry a file; ACTION_SENDTO cannot) sent to the email apps only: one ACTION_SEND per email
     *  app package. A mailto: selector is not used: Android 14+ refuses it (the SEND intent does not match the
     *  mailto: activity, START_INTENT_NOT_RESOLVED), and the chooser ignores it. Several email apps: a chooser. */
    private fun sendEmail(a: Activity, zip: File?) {
        val send = Intent(Intent.ACTION_SEND)
            .setType(if (zip != null) "application/zip" else "text/plain")
            .putExtra(Intent.EXTRA_EMAIL, arrayOf(EMAIL))
            .putExtra(Intent.EXTRA_SUBJECT, subject(a))
            .putExtra(Intent.EXTRA_TEXT, emailBody(a))
        if (zip != null) {
            send.putExtra(Intent.EXTRA_STREAM, Screens.zipUri(a, zip)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        val targets = emailApps(a).map { Intent(send).setPackage(it) }
            .filter { it.resolveActivity(a.packageManager) != null }
        val ok = when (targets.size) {
            0 -> false
            1 -> runCatching { a.startActivity(targets[0]) }.isSuccess
            else -> runCatching {
                a.startActivity(Intent.createChooser(targets[0], a.getString(R.string.btn_send_email))
                    .putExtra(Intent.EXTRA_INITIAL_INTENTS, targets.drop(1).toTypedArray()))
            }.isSuccess
        }
        if (!ok) Toast.makeText(a, R.string.msg_no_email_app, Toast.LENGTH_LONG).show()
    }

    // ------------------------------------------------------------------ GitHub issue
    private fun github(a: Activity, saveAs: (File) -> Unit) {
        Screens.zipRunAsync(a, runId(a)) { zip ->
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
