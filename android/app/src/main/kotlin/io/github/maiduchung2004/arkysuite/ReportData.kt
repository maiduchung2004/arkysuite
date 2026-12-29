package io.github.maiduchung2004.arkysuite

import android.app.ActivityManager
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.os.PowerManager
import io.github.maiduchung2004.arkysuite.core.bot.AccessibilityState
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.feedback.ReportDetails
import io.github.maiduchung2004.arkysuite.core.feedback.ReportPictures
import io.github.maiduchung2004.arkysuite.core.feedback.ReportRuns
import io.github.maiduchung2004.arkysuite.core.feedback.RunLogFacts
import java.io.File
import java.time.ZoneId

internal class ReportData(
    val runIds: List<String>,
    val pictures: List<File>,
    val preview: Bitmap?,
    val details: String,
    val reportedId: String? = null,
) {
    companion object {
        private const val LAST_EXITS = 3

        fun runs(ctx: Context, tool: Tool, selectedRunId: String? = null): ReportRuns = ReportRuns.choose(
            history = RunFiles.readHistory(ctx, RunFiles.HISTORY_MAX_ROWS, tool),
            lastError = Prefs.lastErrorStop(ctx, tool),
            lastNumberErrors = Prefs.lastNumberErrors(ctx, tool),
            startedId = Prefs.lastRunId(ctx, tool),
            nowMs = System.currentTimeMillis(),
            zone = ZoneId.systemDefault(),
            selectedId = selectedRunId,
        )

        fun choices(ctx: Context, tool: Tool, includeId: String? = null): List<Pair<String, Map<String, String>?>> {
            val rows = RunFiles.readHistory(ctx, RunFiles.HISTORY_MAX_ROWS, tool)
            val byId = rows.mapNotNull { row -> row["started"]?.takeIf(RunLogs::isRunId)?.let { it to row } }.toMap()
            val out: MutableList<Pair<String, Map<String, String>?>> =
                rows.take(20).mapNotNull { row -> row["started"]?.takeIf(RunLogs::isRunId)?.let { it to row } }.toMutableList()
            val seen = out.map { it.first }.toMutableSet()
            val started = Prefs.lastRunId(ctx, tool)
            if (started != null && RunLogs.isRunId(started) && seen.add(started)) {
                out.add(0, started to byId[started])
            }
            if (includeId != null && RunLogs.isRunId(includeId) && includeId in byId && seen.add(includeId)) {
                out.add(includeId to byId[includeId])
            }
            return out
        }

        fun load(ctx: Context, tool: Tool, extraLines: List<String>, previewWidth: Int, selectedRunId: String? = null): ReportData {
            val runs = runs(ctx, tool, selectedRunId)
            val files = runs.sent.flatMap { id -> RunFiles.pictures(ctx, id).map { id to it } }
            val pictures = ReportPictures.choose(runs, files.map { (id, file) -> ReportPictures.Picture(id, file.name, file.length()) })
                .map { File(RunFiles.diagDir(ctx, it.runId), it.name) }
            val preview = pictures.firstOrNull()?.let { picture(it, previewWidth) }
            return ReportData(
                runIds = runs.sent,
                pictures = if (preview == null) emptyList() else pictures,
                preview = preview,
                details = details(ctx, tool, runs, extraLines),
                reportedId = runs.reported,
            )
        }

        private fun picture(file: File, minWidth: Int): Bitmap? = runCatching {
            val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(file.path, size)
            var sample = 1
            while (size.outWidth / (sample * 2) >= minWidth) sample *= 2
            BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
        }.getOrNull()

        private fun details(ctx: Context, tool: Tool, runs: ReportRuns, extraLines: List<String>): String {
            val words = ReportDetails(ZoneId.systemDefault())
            val log = runs.reported?.let { RunFiles.logFile(ctx, it) }?.takeIf { it.isFile }
            return words.of(ReportDetails.Facts(
                runs = runs,
                log = log?.let { file -> runCatching { file.useLines { RunLogFacts.of(it) } }.getOrNull() },
                isRunning = OverlayService.runningTool == tool,
                logsDeletedMs = Prefs.diagnosticsDeletedAt(ctx),
                version = BuildConfig.VERSION_NAME,
                device = "${Build.MANUFACTURER} ${Build.MODEL} · Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})",
                screenNow = ctx.resources.displayMetrics.let { "${it.widthPixels}x${it.heightPixels}, ${it.densityDpi} dpi" },
                platform = platformLines(ctx, tool, words) + extraLines,
                app = "language ${language(ctx)}, theme ${theme(ctx)}",
            ))
        }

        private fun platformLines(ctx: Context, tool: Tool, words: ReportDetails): List<String> {
            val lines = listOfNotNull(gameLine(ctx, words), Prefs.lastStartFailure(ctx)?.let(words::startFailure)).toMutableList()
            if (tool.needsAccessibility) {
                val (lostAt, lostBy) = Prefs.accessibilityLost(ctx)
                lines += words.accessibility(
                    isOn = runCatching { TapService.isEnabled(ctx) }.getOrNull(),
                    isConnected = TapService.state(ctx) == AccessibilityState.CONNECTED,
                    lostMs = lostAt,
                    lostBy = lostBy,
                )
            }
            lines += words.battery(runCatching {
                ctx.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(ctx.packageName)
            }.getOrNull())
            if (Build.VERSION.SDK_INT >= 30) runCatching {
                ctx.getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, LAST_EXITS)
                    .map { words.appExit(it.timestamp, it.reason, it.description) }
            }.onSuccess { lines += it }
            return lines
        }

        private fun gameLine(ctx: Context, words: ReportDetails): String? = runCatching {
            Prefs.lastGamePackage(ctx)?.let { name -> ctx.packageManager.getPackageInfo(name, 0).versionName?.let { words.game(name, it) } }
        }.getOrNull()

        private fun language(ctx: Context): String = Strings.appLang(ctx).let {
            if (it == "system") "${ctx.resources.configuration.locales[0].language} (system)" else it
        }

        private fun theme(ctx: Context): String = Prefs.load(ctx).theme.let {
            if (it == "system") "${if (Ui.isDark(ctx)) "dark" else "light"} (system)" else it
        }
    }
}
