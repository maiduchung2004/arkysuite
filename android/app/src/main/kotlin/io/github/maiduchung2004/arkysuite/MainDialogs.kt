package io.github.maiduchung2004.arkysuite

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.drawable.Drawable
import android.text.style.ReplacementSpan
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.graphics.withTranslation
import androidx.core.view.isGone

internal fun MainActivity.showLanguageDialog() {
    val cur = Strings.appLang(this)
    val codes = arrayOf("system", "en", "vi")
    val labels = arrayOf(getString(R.string.lang_system), getString(R.string.lang_en), getString(R.string.lang_vi))
    val idx = codes.indexOf(cur).coerceAtLeast(0)
    val dlg = AlertDialog.Builder(this)
        .setTitle(R.string.menu_language)
        .setSingleChoiceItems(labels, idx) { d, which ->
            d.dismiss()
            Prefs.setLanguage(this, codes[which])
        }
        .setNegativeButton(R.string.btn_cancel, null)
        .create()
    dlg.create()
    dlg.findViewById<View>(androidx.appcompat.R.id.titleDividerNoCustom)?.isGone = true
    dlg.listView?.let {
        it.setPadding(it.paddingLeft, it.paddingTop, it.paddingRight, -Ui.dp(this, 6f))
        it.overScrollMode = View.OVER_SCROLL_NEVER
    }
    dlg.show()
    dlg.listView?.scrollIndicators = 0
}

internal fun MainActivity.showUsageStatsDialog() =
    showConsentDialog(R.string.menu_usage_stats, R.string.usage_stats_desc, R.string.usage_stats_details) {
        UsageStats.setEnabled(this, true)
    }

internal fun MainActivity.showSendErrorsDialog() =
    showConsentDialog(R.string.menu_send_errors, R.string.send_errors_desc, R.string.send_errors_details) {
        ErrorReports.setEnabled(this, true)
    }

private fun MainActivity.showConsentDialog(title: Int, desc: Int, details: Int, turnOn: () -> Unit) {
    val scroll = ScrollView(this)
    val col = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(Ui.dp(this@showConsentDialog, 24f), Ui.dp(this@showConsentDialog, 16f),
            Ui.dp(this@showConsentDialog, 24f), 0)
    }
    col.addView(Ui.body(this, getString(desc)), Ui.matchWrap())
    col.addView(Ui.note(this, getString(details)), Ui.matchWrap(Ui.dp(this, 12f)))
    scroll.addView(col)
    AlertDialog.Builder(this)
        .setTitle(title)
        .setView(scroll)
        .setPositiveButton(R.string.btn_turn_on) { _, _ -> turnOn() }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
}

internal fun MainActivity.showSupportDialog() {
    val col = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        setPadding(Ui.dp(this@showSupportDialog, 24f), Ui.dp(this@showSupportDialog, 14f),
            Ui.dp(this@showSupportDialog, 24f), 0)
    }
    col.addView(ImageView(this).apply {
        setImageResource(R.drawable.donate_qr)
        adjustViewBounds = true
        contentDescription = getString(R.string.menu_support)
    }, LinearLayout.LayoutParams(Ui.dp(this, 240f), ViewGroup.LayoutParams.WRAP_CONTENT))
    col.addView(Ui.note(this, getString(R.string.support_qr_hint)).apply { gravity = Gravity.CENTER_HORIZONTAL },
        Ui.matchWrap(Ui.dp(this, 12f)))
    AlertDialog.Builder(this)
        .setTitle(R.string.menu_support)
        .setView(col)
        .setNegativeButton(R.string.btn_close, null)
        .show()
}

internal fun MainActivity.offerUpdate() {
    val found = Prefs.foundUpdate(this)
    AlertDialog.Builder(this)
        .setTitle(getString(R.string.update_available, found?.first ?: ""))
        .setMessage(R.string.update_install_note)
        .setPositiveButton(R.string.btn_download) { _, _ ->
            UpdateChecker.openUrl(this, found?.second ?: UpdateChecker.RELEASES_URL)
        }
        .setNeutralButton(R.string.btn_install_help) { _, _ ->
            UpdateChecker.openUrl(this, getString(R.string.install_help_url))
        }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
}

internal fun MainActivity.offerDownloadPage(msgRes: Int) {
    AlertDialog.Builder(this)
        .setMessage(msgRes)
        .setPositiveButton(R.string.btn_download) { _, _ -> UpdateChecker.openUrl(this, UpdateChecker.RELEASES_URL) }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
}

internal fun MainActivity.confirmClearHistory(tool: Tool, onCleared: () -> Unit) {
    val dlg = AlertDialog.Builder(this)
        .setMessage(R.string.msg_clear_history)
        .setPositiveButton(R.string.btn_delete) { _, _ ->
            RunFiles.clearHistory(this, tool)
            Toast.makeText(this, R.string.history_cleared, Toast.LENGTH_SHORT).show()
            onCleared()
        }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
    dlg.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(this, R.color.err_red))
}

internal fun MainActivity.confirmDeleteDiagnostics(onDeleted: () -> Unit) {
    val dlg = AlertDialog.Builder(this)
        .setMessage(R.string.msg_delete_diag)
        .setPositiveButton(R.string.btn_delete) { _, _ ->
            RunFiles.deleteDiagnostics(this)
            BugReport.deleteSavedCopies(this)
            Toast.makeText(this, R.string.diag_deleted, Toast.LENGTH_SHORT).show()
            onDeleted()
        }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
    dlg.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(this, R.color.err_red))
}

internal class CenteredIconSpan(
    private val icon: Drawable,
    private val box: Int,
    private val lead: Int,
    private val gap: Int,
) : ReplacementSpan() {
    override fun getSize(paint: Paint, text: CharSequence?, start: Int, end: Int, fm: Paint.FontMetricsInt?): Int {
        if (fm != null) {
            val p = paint.fontMetricsInt
            val extra = (icon.bounds.height() - (p.descent - p.ascent)).coerceAtLeast(0)
            fm.ascent = p.ascent - extra / 2
            fm.descent = p.descent + (extra - extra / 2)
            fm.top = minOf(p.top, fm.ascent)
            fm.bottom = maxOf(p.bottom, fm.descent)
        }
        return lead + box + gap
    }

    override fun draw(
        canvas: Canvas,
        text: CharSequence?,
        start: Int,
        end: Int,
        x: Float,
        top: Int,
        y: Int,
        bottom: Int,
        paint: Paint,
    ) {
        val p = paint.fontMetricsInt
        val centerY = y + (p.ascent + p.descent) / 2f
        canvas.withTranslation(x + lead + (box - icon.bounds.width()) / 2f, centerY - icon.bounds.height() / 2f) {
            icon.draw(this)
        }
    }
}
