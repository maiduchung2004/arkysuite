package io.github.maiduchung2004.arkysuite.core.feedback

object ReportStatusPage {
    fun url(reportId: String? = null): String {
        val page = FeedbackCore.LIVE_BASE + "/status"
        return if (reportId != null && FeedbackCore.REPORT_ID.matches(reportId)) "$page#$reportId" else page
    }
}
