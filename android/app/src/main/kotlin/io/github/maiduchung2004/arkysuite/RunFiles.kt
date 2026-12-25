package io.github.maiduchung2004.arkysuite

import android.app.ActivityManager
import android.content.Context
import android.graphics.Bitmap
import android.os.Build
import android.util.Log
import androidx.core.graphics.createBitmap
import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.HistoryCsv
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.Stats
import io.github.maiduchung2004.arkysuite.core.bot.trace
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.feedback.ReportDetails
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.text.RunLogFile
import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.time.ZoneId
import java.util.Date
import java.util.Locale
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

object RunFiles {
    const val DIAG_KEEP_RUNS = 5
    const val LOG_KEEP_RUNS = 20
    const val BUILD = "${BuildConfig.VERSION_CODE}, ${BuildConfig.BUILD_TYPE}"
    private const val EXITS_MAX = 5
    private const val EXIT_SLACK_MS = 2_000L
    private const val EXIT_DESCRIPTION_MAX = 120
    const val HISTORY_MAX_ROWS = HistoryCsv.MAX_ROWS
    const val HISTORY_HEADER_V1 = HistoryCsv.HEADER_V1
    const val HISTORY_HEADER = HistoryCsv.HEADER

    fun newRunId(): String = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())

    fun diagRoot(ctx: Context) = File(ctx.filesDir, "diag")
    fun diagDir(ctx: Context, runId: String) = File(diagRoot(ctx), "run_$runId")
    fun logsDir(ctx: Context) = File(ctx.filesDir, "logs")
    fun logFile(ctx: Context, runId: String) = File(logsDir(ctx), "run_$runId.log")
    fun historyFile(ctx: Context) = File(logsDir(ctx), "history.csv")
    fun crashFile(ctx: Context) = File(logsDir(ctx), "crash.log")

    fun pruneRuns(ctx: Context) {
        val runs = diagRoot(ctx).listFiles { f -> f.isDirectory }?.map { it.name } ?: emptyList()
        val logs = logsDir(ctx).listFiles { f -> f.isFile }?.map { it.name } ?: emptyList()
        val lastLines = HashMap<String, String?>()
        fun lastLine(runId: String) = lastLines.getOrPut(runId) { RunLogFile.lastLine(logFile(ctx, runId)) }
        fun pictureGroup(runId: String) = RunLogs.pictureGroup(pictures(ctx, runId).map { it.name }, RunLogLines.endsFailed(lastLine(runId)))
        for (old in RunLogs.toDelete(runs, DIAG_KEEP_RUNS, ::pictureGroup)) File(diagRoot(ctx), old).deleteRecursively()
        for (old in RunLogs.toDelete(logs, LOG_KEEP_RUNS) { RunLogLines.endsFailed(lastLine(it)) }) File(logsDir(ctx), old).delete()
    }

    /** At app start, while no run can be going on: the newest run ended with the process when its log has no last line. */
    fun endDeadRun(ctx: Context) {
        val newest = logsDir(ctx).listFiles { f -> f.name.startsWith("run_") }?.maxByOrNull { it.name } ?: return
        RunLogFile.endDead(newest, exitAfter(ctx, newest.lastModified()))
    }

    private fun exitAfter(ctx: Context, lastSeenMs: Long): String {
        if (Build.VERSION.SDK_INT < 30) return "exit=unknown"
        val exits = ctx.getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, EXITS_MAX)
        val exit = exits.filter { it.timestamp >= lastSeenMs - EXIT_SLACK_MS }.minByOrNull { it.timestamp } ?: return "exit=unknown"
        val time = SimpleDateFormat("yyyy-MM-dd_HH:mm:ss", Locale.US).format(Date(exit.timestamp))
        val description = FeedbackCore.cut(FeedbackCore.withoutFolders(exit.description.orEmpty()), EXIT_DESCRIPTION_MAX)
        return "exit=${ReportDetails.exitName(exit.reason)} status=${exit.status} exited=$time $description"
    }

    fun hasLog(ctx: Context, runId: String?): Boolean = RunLogs.isRunId(runId) && logFile(ctx, runId!!).isFile

    fun latestRunId(ctx: Context, tool: Tool): String? =
        RunLogs.latestFor(readHistory(ctx, HISTORY_MAX_ROWS, tool).map { it["started"] }, Prefs.lastRunId(ctx, tool))

    private var historyRows: List<Map<String, String>> = emptyList()
    private var historyKey: Pair<Long, Long>? = null

    fun appendHistory(ctx: Context, runId: String, s: Stats, reasonKey: String, clockNow: Long) {
        val minutes = String.format(Locale.US, "%.1f", ((s.endMs ?: clockNow) - s.startMs).coerceAtLeast(0) / 60000.0)
        appendRow(ctx, HistoryCsv.formatShopRow(runId, minutes, s, reasonKey, Tool.SECRET_SHOP.key))
    }

    fun appendForgeHistory(ctx: Context, runId: String, s: ForgeStats, reasonKey: String) {
        val minutes = String.format(Locale.US, "%.1f", s.elapsedMs(MonotonicClock) / 60000.0)
        appendRow(ctx, HistoryCsv.formatForgeRow(runId, minutes, s, reasonKey, Tool.IDLE_FORGE.key))
    }

    fun appendBattleHistory(ctx: Context, runId: String, s: BattleStats, reasonKey: String, elapsedMs: Long) {
        val minutes = String.format(Locale.US, "%.1f", elapsedMs.coerceAtLeast(0L) / 60000.0)
        appendRow(ctx, HistoryCsv.formatBattleRow(runId, minutes, s, reasonKey, Tool.REPEAT_BATTLE.key))
    }

    fun appendLabyrinthHistory(ctx: Context, runId: String, s: LabyrinthStats, reasonKey: String) =
        appendRow(ctx, HistoryCsv.formatLabyrinthRow(runId, s, reasonKey, Tool.LABYRINTH.key))

    @Synchronized
    private fun appendRow(ctx: Context, row: String) {
        val f = historyFile(ctx)
        f.parentFile?.mkdirs()
        historyKey = null
        val lines = if (f.exists()) f.readLines(Charsets.UTF_8).filter { it.isNotBlank() } else emptyList()
        val plan = HistoryCsv.planAppend(lines, row, HISTORY_MAX_ROWS)
        if (plan.rewrite) f.writeText(plan.content, Charsets.UTF_8) else f.appendText(plan.content, Charsets.UTF_8)
    }

    @Synchronized
    fun readHistory(ctx: Context, n: Int = 20, tool: Tool = Tool.SECRET_SHOP): List<Map<String, String>> {
        val f = historyFile(ctx)
        if (!f.exists()) return emptyList()
        val key = f.length() to f.lastModified()
        if (key != historyKey) {
            val lines = f.readLines(Charsets.UTF_8).filter { it.isNotBlank() }
            historyRows = HistoryCsv.parseRows(lines)
            historyKey = key
        }
        return HistoryCsv.filterForTool(historyRows, tool.key, { Tool.of(it).key }, n)
    }

    fun pictures(ctx: Context, runId: String): List<File> =
        diagDir(ctx, runId).listFiles { f -> f.isFile }?.sortedByDescending { it.name }.orEmpty()

    fun zipRuns(ctx: Context, runIds: List<String>, pictures: List<File>): File? {
        val texts = (runIds.map { logFile(ctx, it) } + historyFile(ctx) + crashFile(ctx)).filter { it.isFile }
        if (texts.isEmpty() && pictures.isEmpty()) return null
        val outDir = File(diagRoot(ctx), "share")
        outDir.deleteRecursively()
        outDir.mkdirs()
        val out = File(outDir, "arkysuite_diag_${runIds.firstOrNull() ?: newRunId()}.zip")
        ZipOutputStream(BufferedOutputStream(FileOutputStream(out), 32 * 1024)).use { zip ->
            for (file in texts) {
                zip.putNextEntry(ZipEntry("logs/${file.name}"))
                file.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
            }
            for (file in pictures) {
                if (!file.isFile) continue
                val bytes = file.readBytes()
                zip.putNextEntry(ZipEntry("diag/${file.parentFile?.name}/${file.name}").apply {
                    method = ZipEntry.STORED
                    size = bytes.size.toLong()
                    compressedSize = bytes.size.toLong()
                    crc = CRC32().apply { update(bytes) }.value
                })
                zip.write(bytes)
                zip.closeEntry()
            }
        }
        return out
    }

    fun deleteDiagnostics(ctx: Context) {
        Prefs.setDiagnosticsDeletedAt(ctx, System.currentTimeMillis())
        diagRoot(ctx).deleteRecursively()
        File(ctx.filesDir, "look").deleteRecursively()
        logsDir(ctx).listFiles { f -> f.name.startsWith("run_") }?.forEach { it.delete() }
        crashFile(ctx).delete()
        LiveLog.clear()
    }

    @Synchronized
    fun clearHistory(ctx: Context, tool: Tool) {
        val f = historyFile(ctx)
        historyKey = null
        historyRows = emptyList()
        Prefs.clearLastRun(ctx, tool)
        if (!f.exists()) return
        val lines = f.readLines(Charsets.UTF_8).filter { it.isNotBlank() }
        val keep = HistoryCsv.clearToolLines(lines, tool.key) { Tool.of(it).key }
        if (keep == null) f.delete()
        else f.writeText(keep.joinToString("\n") + "\n", Charsets.UTF_8)
    }

    fun readLog(ctx: Context, runId: String?, maxLines: Int = 200): List<String> {
        if (!RunLogs.isRunId(runId)) return emptyList()
        val f = logFile(ctx, runId!!)
        if (!f.exists()) return emptyList()
        return runCatching {
            val last = ArrayDeque<String>(maxLines)
            f.useLines(Charsets.UTF_8) { seq ->
                for (line in seq) {
                    if (!RunLogLines.isShown(line)) continue
                    if (last.size == maxLines) last.removeFirst()
                    last.addLast(line)
                }
            }
            last.toList()
        }.getOrDefault(emptyList())
    }

    fun toBitmap(img: Img): Bitmap {
        val w = img.width; val h = img.height; val d = img.data
        val px = IntArray(w * h)
        if (img.channels >= 3) {
            var i = 0
            for (p in 0 until w * h) {
                val b = d[i].toInt() and 0xFF; val g = d[i + 1].toInt() and 0xFF; val r = d[i + 2].toInt() and 0xFF
                px[p] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                i += img.channels
            }
        } else {
            for (p in 0 until w * h) {
                val v = d[p].toInt() and 0xFF
                px[p] = (0xFF shl 24) or (v shl 16) or (v shl 8) or v
            }
        }
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
    }
}

class AndroidDiagSink(ctx: Context, private val runId: String) : DiagSink {
    private class Frame(val seq: Int, val monoMs: Long, val time: String, val tag: String?, val jpeg: ByteArray)

    private val dir = RunFiles.diagDir(ctx, runId)
    private val ring = ArrayDeque<Frame>()
    private var lastRemember = Long.MIN_VALUE
    private var lastRememberedImg: Img? = null
    private var seq = 0
    private val timeFmt = SimpleDateFormat("HHmmss", Locale.US)
    private var encPx = IntArray(0)
    private var encBmp: Bitmap? = null
    private val encOut = ByteArrayOutputStream(256 * 1024)
    private val encoder = ThreadPoolExecutor(1, 1, 5, TimeUnit.SECONDS, LinkedBlockingQueue<Runnable>()) { r ->
        Thread(r, "arkysuite-diag").apply { isDaemon = true }
    }.apply { allowCoreThreadTimeOut(true) }

    @Synchronized
    override fun remember(img: Img) {
        if (img === lastRememberedImg) return
        val now = MonotonicClock.nowMs()
        if (lastRemember != Long.MIN_VALUE && now - lastRemember < RECENT_EVERY_MS) return
        if (encoder.queue.size >= MAX_PENDING) return
        lastRemember = now
        lastRememberedImg = img
        enqueue(++seq, now, null, img)
    }

    @Synchronized
    override fun save(img: Img?, tag: String): String? {
        if (img == null) return null
        val safe = safeTag(tag)
        val n = ++seq
        val time = enqueue(n, MonotonicClock.nowMs(), safe, img)
        return "diag/run_$runId/${fileName(n, time, safe)}"
    }

    @Synchronized
    override fun keep(img: Img, tag: String) {
        val name = fileName(++seq, timeFmt.format(Date()), safeTag(tag))
        inBackground { write(name, encode(img)) }
    }

    override fun dumpRecent(tag: String) {
        runCatching { encoder.submit(Runnable {}).get(DUMP_WAIT_MS, TimeUnit.MILLISECONDS) }.getOrNull()
        write(synchronized(this) { ring.toList() }, tag)
    }

    fun keepLast(count: Int, tag: String) = inBackground { write(synchronized(this) { ring.takeLast(count) }, tag) }

    private fun write(frames: List<Frame>, tag: String) {
        val now = MonotonicClock.nowMs()
        for (f in frames) {
            val name = f.tag ?: safeTag(String.format(Locale.US, "%s_%+.2fs", tag, (f.monoMs - now) / 1000.0))
            ignoreErrors { write(fileName(f.seq, f.time, name), f.jpeg) }
        }
    }

    private fun write(name: String, jpeg: ByteArray) {
        dir.mkdirs()
        File(dir, name).writeBytes(jpeg)
    }

    private fun inBackground(work: () -> Unit) = ignoreErrors { encoder.execute { ignoreErrors(work) } }

    fun saveNow(img: Img?, tag: String) {
        if (img == null) return
        val safe = safeTag(tag)
        val (n, time) = synchronized(this) { ++seq to timeFmt.format(Date()) }
        ignoreErrors {
            write(fileName(n, time, safe), encodeDirect(img))
        }
    }

    private fun encodeDirect(img: Img): ByteArray {
        val bmp = RunFiles.toBitmap(img)
        return try {
            val out = ByteArrayOutputStream(256 * 1024)
            bmp.compress(Bitmap.CompressFormat.JPEG, 85, out)
            out.toByteArray()
        } finally {
            bmp.recycle()
        }
    }

    private fun enqueue(n: Int, monoMs: Long, tag: String?, img: Img): String {
        val time = timeFmt.format(Date())
        ignoreErrors {
            encoder.execute {
                val jpeg = runCatching { encode(img) }.getOrNull() ?: return@execute
                synchronized(this) {
                    ring.addLast(Frame(n, monoMs, time, tag, jpeg))
                    trim()
                }
            }
        }
        return time
    }

    private fun trim() {
        fun dropOldest(saved: Boolean) {
            val i = ring.indexOfFirst { (it.tag != null) == saved }
            if (i >= 0) ring.removeAt(i)
        }
        while (ring.count { it.tag == null } > RECENT_FRAMES) dropOldest(saved = false)
        while (ring.count { it.tag != null } > SAVED_FRAMES) dropOldest(saved = true)
        while (ring.size > 1 && ring.sumOf { it.jpeg.size.toLong() } > RING_MAX_BYTES) ring.removeFirst()
    }

    private fun encode(img: Img): ByteArray {
        val w = img.width
        val h = img.height
        val d = img.data
        val needed = w * h
        if (encPx.size != needed) encPx = IntArray(needed)
        val px = encPx
        if (img.channels >= 3) {
            var i = 0
            for (p in 0 until needed) {
                val b = d[i].toInt() and 0xFF
                val g = d[i + 1].toInt() and 0xFF
                val r = d[i + 2].toInt() and 0xFF
                px[p] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                i += img.channels
            }
        } else {
            for (p in 0 until needed) {
                val v = d[p].toInt() and 0xFF
                px[p] = (0xFF shl 24) or (v shl 16) or (v shl 8) or v
            }
        }
        var bmp = encBmp
        if (bmp == null || bmp.width != w || bmp.height != h || bmp.isRecycled) {
            bmp?.recycle()
            bmp = createBitmap(w, h)
            encBmp = bmp
        }
        bmp.setPixels(px, 0, w, 0, 0, w, h)
        encOut.reset()
        bmp.compress(Bitmap.CompressFormat.JPEG, 85, encOut)
        return encOut.toByteArray()
    }

    fun close() {
        ignoreErrors {
            encoder.submit {
                encBmp?.recycle()
                encBmp = null
                encPx = IntArray(0)
            }.get(500, TimeUnit.MILLISECONDS)
        }
        encoder.shutdown()
        synchronized(this) {
            ring.clear()
            lastRememberedImg = null
        }
    }

    private fun safeTag(tag: String) = tag.replace(UNSAFE_TAG, "_")

    private fun fileName(n: Int, time: String, tag: String) = String.format(Locale.US, "%04d_%s_%s.jpg", n, time, tag)

    companion object {
        private val UNSAFE_TAG = Regex("[^A-Za-z0-9_+.-]")
        const val RECENT_FRAMES = 34
        const val RECENT_EVERY_MS = 500L
        const val SAVED_FRAMES = 30
        const val RING_MAX_BYTES = 16L * 1024 * 1024
        private const val DUMP_WAIT_MS = 5_000L
        private const val MAX_PENDING = 2
    }
}

class AndroidBotLog(
    private val ctx: Context,
    runId: String,
    private val onLine: (LogEvent, String) -> Unit,
) : BotLog {
    private val file = RunLogFile(RunFiles.logFile(ctx, runId))
    private val timeFmt = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)
    private val beganMs = MonotonicClock.nowMs()
    private var warnings = 0
    private var errors = 0

    fun begin(tool: Tool, screen: String, settings: String) = line(Level.INFO, RunLogLines.first(
        version = BuildConfig.VERSION_NAME,
        build = RunFiles.BUILD,
        tool = Strings.englishName(ctx, tool),
        device = "${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT}), $screen",
        utcOffset = ReportDetails.utcOffset(ZoneId.systemDefault(), MonotonicClock.wallMs()),
        language = ctx.resources.configuration.locales[0].language,
        settings = settings,
    ))

    override fun log(e: LogEvent) {
        val text = Strings.event(ctx, e)
        line(e.level, text, e.wallMs)
        onLine(e, text)
    }

    fun trace(text: () -> String) = trace(MonotonicClock, text)

    @Synchronized
    fun line(level: Level, text: String, wallMs: Long = MonotonicClock.wallMs()) {
        val line = RunLogLines.line(timeFmt.format(Date(wallMs)), level, text)
        if (!file.write(line)) return
        if (level == Level.WARN) warnings++
        if (level == Level.ERROR) errors++
        if (BuildConfig.DEBUG) Log.d("Arkysuite", line)
        if (RunLogLines.isShown(level)) LiveLog.push(line)
    }

    @Synchronized
    fun close(result: RunResult, code: String, totals: String) {
        val seconds = (MonotonicClock.nowMs() - beganMs) / 1000
        val last = RunLogLines.last(result, code, seconds, warnings, errors, totals)
        file.close(RunLogLines.line(timeFmt.format(Date()), Level.TRACE, last))
    }
}

object LiveLog {
    private const val MAX = 200
    private val lines = ArrayDeque<String>()
    private var runId: String? = null
    @Volatile var onChange: (() -> Unit)? = null
    @Volatile var runCount = 0
        private set

    @Synchronized
    fun startRun(id: String) {
        lines.clear()
        runId = id
        runCount++
        onChange?.invoke()
    }

    @Synchronized
    fun push(line: String) {
        lines.addLast(line)
        if (lines.size > MAX) lines.removeFirst()
        onChange?.invoke()
    }

    @Synchronized
    fun snapshot(id: String?): List<String> = if (id != null && id == runId) lines.toList() else emptyList()

    @Synchronized
    fun clear() {
        lines.clear()
        onChange?.invoke()
    }
}
