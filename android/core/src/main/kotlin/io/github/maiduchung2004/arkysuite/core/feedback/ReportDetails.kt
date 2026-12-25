package io.github.maiduchung2004.arkysuite.core.feedback

import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale

class ReportDetails(private val zone: ZoneId) {
    data class Facts(
        val runs: ReportRuns,
        val log: RunLogFacts?,
        val isRunning: Boolean,
        val logsDeletedMs: Long,
        val version: String,
        val device: String,
        val screenNow: String?,
        val platform: List<String>,
        val app: String,
    )

    fun of(facts: Facts): String {
        val runs = facts.runs
        val log = facts.log
        return fit(listOfNotNull(
            runs.reported?.let { stopLine(facts, it) },
            runs.newest?.takeIf { it != runs.reported }?.let { "Newest run: ${runTime(it)} · ${reason(facts, it)}" },
            log?.systemError?.let { "System error: ${oneLine(it, SYSTEM_ERROR_MAX)}" },
            log?.version?.takeIf { it != facts.version }?.let { "Version in that run: $it" },
            "Device: ${facts.device}",
            (log?.screen ?: facts.screenNow?.let { "$it (now)" })?.let { "Screen: $it" },
        ) + facts.platform + listOfNotNull(
            log?.settings?.let { "Settings in that run: $it" },
            "App: ${facts.app}",
            if (log == null) "Log: ${whyNoLog(facts)}" else null,
        ))
    }

    fun accessibility(isOn: Boolean?, isConnected: Boolean, lostMs: Long, lostBy: String?): String = listOfNotNull(
        "Accessibility: on in settings ${yesNo(isOn)}",
        "service connected ${yesNo(isConnected)}",
        lostBy?.let { "last disconnected ${time(lostMs)} ($it)" },
    ).joinToString(", ")

    fun battery(isExempt: Boolean?): String = "Battery optimisation exempt: ${yesNo(isExempt)}"

    fun appExit(atMs: Long, reason: Int, description: String?): String = listOfNotNull(
        "App exit: ${time(atMs)}",
        exitName(reason),
        description?.let { oneLine(it, EXIT_DESCRIPTION_MAX) }?.ifEmpty { null },
    ).joinToString(" · ")

    fun startFailure(failure: StartFailure): String =
        "Last start failure: ${time(failure.atMs)} · ${failure.step} · ${failure.error}"

    fun game(packageName: String, version: String): String = "Game: $packageName $version"

    private fun stopLine(facts: Facts, id: String): String {
        val started = ReportRuns.startMs(id, zone) ?: 0L
        val offset = facts.log?.utcOffset ?: utcOffset(zone, started)
        val seconds = facts.runs.endOf(id)?.let { (it.endedMs - started).coerceAtLeast(0) / 1000 }
        return "Stop: ${reason(facts, id)} · run ${runTime(id)} (UTC$offset)" + (seconds?.let { " · after $it s" } ?: "")
    }

    private fun reason(facts: Facts, id: String): String {
        if (facts.isRunning && id == facts.runs.newest) return "still running"
        return facts.runs.endOf(id)?.reasonKey?.ifEmpty { null } ?: "no result saved"
    }

    private fun whyNoLog(facts: Facts): String {
        val started = ReportRuns.startMs(facts.runs.reported, zone) ?: return "none (no run yet)"
        return if (started <= facts.logsDeletedMs) "none (deleted by the user)" else "missing"
    }

    private fun runTime(id: String): String = ReportRuns.startMs(id, zone)?.let(::time) ?: id

    private fun time(ms: Long): String = TIME.format(Instant.ofEpochMilli(ms).atZone(zone))

    companion object {
        private const val SYSTEM_ERROR_MAX = 300
        private const val EXIT_DESCRIPTION_MAX = 120
        private const val SHORTEST_CUT_LINE = 60
        private val TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss", Locale.US)
        private val SPACES = Regex("""\s+""")
        private val EXIT_REASONS = listOf(
            "UNKNOWN", "EXIT_SELF", "SIGNALED", "LOW_MEMORY", "CRASH", "CRASH_NATIVE", "ANR", "INITIALIZATION_FAILURE",
            "PERMISSION_CHANGE", "EXCESSIVE_RESOURCE_USAGE", "USER_REQUESTED", "USER_STOPPED", "DEPENDENCY_DIED", "OTHER",
            "FREEZER", "PACKAGE_STATE_CHANGE", "PACKAGE_UPDATED",
        )
        val MAX = FeedbackCore.DETAILS_MAX - FeedbackCore.NO_FILE_LINE.length

        fun exitName(reason: Int): String = EXIT_REASONS.getOrNull(reason) ?: "reason $reason"

        fun utcOffset(zone: ZoneId, atMs: Long): String =
            zone.rules.getOffset(Instant.ofEpochMilli(atMs)).let { if (it == ZoneOffset.UTC) "+00:00" else it.id }

        private fun yesNo(value: Boolean?): String = when (value) {
            true -> "yes"
            false -> "no"
            null -> "unknown"
        }

        private fun oneLine(text: String, max: Int): String =
            FeedbackCore.cut(FeedbackCore.withoutFolders(text).trim().replace(SPACES, " "), max)

        private fun fit(lines: List<String>): String {
            val shown = lines.toMutableList()
            while (true) {
                val tooMany = shown.sumOf { it.length + 1 } - 1 - MAX
                val longest = shown.indices.maxByOrNull { shown[it].length } ?: return ""
                if (tooMany <= 0 || shown[longest].length <= SHORTEST_CUT_LINE) return FeedbackCore.cut(shown.joinToString("\n"), MAX)
                val keep = (shown[longest].length - tooMany - 1).coerceAtLeast(SHORTEST_CUT_LINE - 1)
                shown[longest] = FeedbackCore.cut(shown[longest], keep) + "…"
            }
        }
    }
}
