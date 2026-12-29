package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import java.time.DateTimeException
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

data class RunEnd(val id: String, val reasonKey: String, val endedMs: Long) {
    val isError: Boolean
        get() = StopReason.entries.firstOrNull { it.key == reasonKey }?.isError ?: reasonKey.startsWith("err_")

    fun toText(): String = "$id|$reasonKey|$endedMs"

    companion object {
        fun fromText(text: String?): RunEnd? {
            val parts = text?.split('|')?.takeIf { it.size == 3 && RunLogs.isRunId(it[0]) } ?: return null
            return RunEnd(parts[0], parts[1], parts[2].toLongOrNull() ?: return null)
        }
    }
}

class ReportRuns(
    val reported: String?,
    val newest: String?,
    val sent: List<String>,
    private val ends: Map<String, RunEnd>,
    val explicit: Boolean = false,
) {
    fun endOf(id: String?): RunEnd? = ends[id]

    companion object {
        const val NEWEST_RUNS = 3
        const val ERROR_RUN_MAX_AGE_MS = 7L * 24 * 60 * 60 * 1000
        private val RUN_ID_TIME = DateTimeFormatter.ofPattern("uuuuMMdd_HHmmss", Locale.US)

        fun startMs(id: String?, zone: ZoneId): Long? = try {
            if (RunLogs.isRunId(id)) LocalDateTime.parse(id, RUN_ID_TIME).atZone(zone).toInstant().toEpochMilli() else null
        } catch (_: DateTimeException) {
            null
        }

        fun choose(
            history: List<Map<String, String>>,
            lastError: RunEnd?,
            lastNumberErrors: RunEnd?,
            startedId: String?,
            nowMs: Long,
            zone: ZoneId,
            selectedId: String? = null,
        ): ReportRuns {
            val ends = HashMap<String, RunEnd>()
            for (row in history) {
                val id = row["started"] ?: continue
                val started = startMs(id, zone) ?: continue
                val minutes = row["minutes"]?.toDoubleOrNull() ?: 0.0
                ends[id] = RunEnd(id, row["stop_reason"].orEmpty(), started + (minutes * 60_000).toLong())
            }
            for (end in listOfNotNull(lastNumberErrors, lastError)) if (startMs(end.id, zone) != null) ends[end.id] = end
            val ids = (ends.keys + listOfNotNull(startedId?.takeIf { startMs(it, zone) != null })).sortedDescending()
            val explicit = selectedId != null && RunLogs.isRunId(selectedId) && selectedId in ids
            val reported = if (explicit) {
                selectedId
            } else {
                val error = ends.values.filter { (it.isError || it.id == lastNumberErrors?.id) && nowMs - it.endedMs <= ERROR_RUN_MAX_AGE_MS }.maxByOrNull { it.id }
                error?.id ?: ids.firstOrNull()
            }
            return ReportRuns(reported, ids.firstOrNull(), (ids.take(NEWEST_RUNS) + listOfNotNull(reported)).distinct(), ends, explicit)
        }
    }
}
