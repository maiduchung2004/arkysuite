package io.github.maiduchung2004.arkysuite

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.core.net.toUri
import io.github.maiduchung2004.arkysuite.core.feedback.ReportStatusPage

internal fun openReportStatus(ctx: Context, reportId: String? = null) {
    val url = ReportStatusPage.url(reportId)
    runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, url.toUri())) }.onFailure {
        ctx.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Arkysuite", url))
        Toast.makeText(ctx, "${ctx.getString(R.string.msg_copied)}: $url", Toast.LENGTH_LONG).show()
    }
}
