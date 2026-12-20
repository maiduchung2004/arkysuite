package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.graphics.Bitmap
import android.util.Log
import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.Stats
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** App-private files (SPEC 5.7). Nothing here touches the network; sharing goes through the share sheet only. */
object RunFiles {
    const val DIAG_KEEP_RUNS = 5
    /** Run logs kept, so the History tab can open the log of a recent run (both tools together). */
    const val LOG_KEEP_RUNS = 20
    /** history.csv keeps the newest rows only. */
    const val HISTORY_MAX_ROWS = 500
    /** history.csv before Idle Forge: still read (a row without "tool" is Secret Shop) and upgraded on append. */
    const val HISTORY_HEADER_V1 =
        "started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified"
    /** One file for all tools: the Secret Shop columns, then "tool" ([Tool.key]), Idle Forge, and Repeat Battle counters. */
    const val HISTORY_HEADER = HISTORY_HEADER_V1 + ",tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests,battle_runs,battle_leif"

    fun newRunId(): String = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())

    fun diagRoot(ctx: Context) = File(ctx.filesDir, "diag")
    fun diagDir(ctx: Context, runId: String) = File(diagRoot(ctx), "run_$runId")
    fun logsDir(ctx: Context) = File(ctx.filesDir, "logs")
    fun logFile(ctx: Context, runId: String) = File(logsDir(ctx), "run_$runId.log")
    fun historyFile(ctx: Context) = File(logsDir(ctx), "history.csv")

    /** Keep the last [DIAG_KEEP_RUNS] diag run folders and the last [LOG_KEEP_RUNS] run logs. */
    fun pruneRuns(ctx: Context) {
        val runs = diagRoot(ctx).listFiles { f -> f.isDirectory }?.map { it.name } ?: emptyList()
        for (old in RunLogs.toDelete(runs, DIAG_KEEP_RUNS)) File(diagRoot(ctx), old).deleteRecursively()
        val logs = logsDir(ctx).listFiles { f -> f.isFile }?.map { it.name } ?: emptyList()
        for (old in RunLogs.toDelete(logs, LOG_KEEP_RUNS)) File(logsDir(ctx), old).delete()
    }

    /** The log of [runId] exists (false for a malformed id). */
    fun hasLog(ctx: Context, runId: String?): Boolean = RunLogs.isRunId(runId) && logFile(ctx, runId!!).isFile

    /** The newest run of [tool] (SPEC 8.5 Log tab): its history rows and its last started session (a run with no
     *  history row, or the one running now). The other tool's runs never count. */
    fun latestRunId(ctx: Context, tool: Tool): String? =
        RunLogs.latestFor(readHistory(ctx, HISTORY_MAX_ROWS, tool).map { it["started"] }, Prefs.lastRunId(ctx, tool))

    // Parsed history.csv (oldest first) and the file state it was read from, so drawing a tab does not re-read it.
    private var historyRows: List<Map<String, String>> = emptyList()
    private var historyKey: Pair<Long, Long>? = null

    /** Append one Secret Shop run to history.csv. */
    fun appendHistory(ctx: Context, runId: String, s: Stats, reasonKey: String, clockNow: Long) {
        val minutes = String.format(Locale.US, "%.1f", ((s.endMs ?: clockNow) - s.startMs).coerceAtLeast(0) / 60000.0)
        val row = listOf(runId, minutes, s.refreshes, s.skystoneSpent, s.goldSpent, s.bought[Item.COVENANT] ?: 0,
            s.bought[Item.MYSTIC] ?: 0, s.bought[Item.FRIENDSHIP] ?: 0, reasonKey, s.unverified).joinToString(",") +
            "," + Tool.SECRET_SHOP.key + ",,,,,,,,,"
        appendRow(ctx, row)
    }

    /** Append one Idle Forge run to history.csv ("minutes" = running time without the waits for the game). */
    fun appendForgeHistory(ctx: Context, runId: String, s: ForgeStats, reasonKey: String) {
        val minutes = String.format(Locale.US, "%.1f", s.elapsedMs(MonotonicClock) / 60000.0)
        val row = listOf(runId, minutes, "", "", "", "", "", "", reasonKey, "", Tool.IDLE_FORGE.key, s.sold, s.upgrades,
            s.fevers, s.challenges, s.challengeFails, s.missions, s.requests, "", "").joinToString(",")
        appendRow(ctx, row)
    }

    /** Append one Repeat Battle run to history.csv. */
    fun appendBattleHistory(ctx: Context, runId: String, s: BattleStats, reasonKey: String, elapsedMs: Long) {
        val minutes = String.format(Locale.US, "%.1f", elapsedMs.coerceAtLeast(0L) / 60000.0)
        val row = listOf(runId, minutes, "", "", "", "", "", "", reasonKey, "", Tool.REPEAT_BATTLE.key,
            "", "", "", "", "", "", "", s.runs, s.leif).joinToString(",")
        appendRow(ctx, row)
    }

    /** Append [row]; an old header is replaced by [HISTORY_HEADER] (old rows stay as they are: missing columns read
     *  as ""); past [HISTORY_MAX_ROWS] rows the oldest ones are dropped. */
    @Synchronized
    private fun appendRow(ctx: Context, row: String) {
        val f = historyFile(ctx)
        f.parentFile?.mkdirs()
        historyKey = null
        val lines = if (f.exists()) f.readLines(Charsets.UTF_8).filter { it.isNotBlank() } else emptyList()
        if (lines.isEmpty()) {
            f.writeText(HISTORY_HEADER + "\n" + row + "\n", Charsets.UTF_8)
        } else if (lines.size - 1 >= HISTORY_MAX_ROWS || lines[0] != HISTORY_HEADER) {
            val keep = lines.drop(1).takeLast(HISTORY_MAX_ROWS - 1)
            f.writeText((listOf(HISTORY_HEADER) + keep + row).joinToString("\n") + "\n", Charsets.UTF_8)
        } else {
            f.appendText(row + "\n", Charsets.UTF_8)
        }
    }

    /** Last [n] history rows of [tool], newest first, as column maps (English header keys). */
    @Synchronized
    fun readHistory(ctx: Context, n: Int = 20, tool: Tool = Tool.SECRET_SHOP): List<Map<String, String>> {
        val f = historyFile(ctx)
        if (!f.exists()) return emptyList()
        val key = f.length() to f.lastModified()
        if (key != historyKey) {
            val lines = f.readLines(Charsets.UTF_8).filter { it.isNotBlank() }
            val head = lines.firstOrNull()?.split(',') ?: emptyList()
            historyRows = lines.drop(1).map { line ->
                val cols = line.split(',')
                head.indices.associate { head[it] to cols.getOrElse(it) { "" } }
            }
            historyKey = key
        }
        return historyRows.filter { Tool.of(it["tool"]) == tool }.takeLast(n).reversed()
    }

    /** Zip one run (log + history.csv, plus newest diag JPEGs when [includePictures] is true, capped at [maxBytes]). */
    fun zipRun(ctx: Context, runId: String?, includePictures: Boolean = true, maxBytes: Long = Long.MAX_VALUE): File? {
        val id = runId
        val textSources = mutableListOf<Pair<File, String>>()
        val shotSources = mutableListOf<Pair<File, String>>()
        if (id != null) {
            val log = logFile(ctx, id)
            if (log.exists()) textSources.add(log to "logs/${log.name}")
            if (includePictures) {
                diagDir(ctx, id).listFiles { f -> f.isFile }
                    ?.sortedByDescending { it.name }
                    ?.forEach { shotSources.add(it to "diag/run_$id/${it.name}") }
            }
        }
        val hist = historyFile(ctx)
        if (hist.exists()) textSources.add(hist to "logs/history.csv")
        if (textSources.isEmpty() && shotSources.isEmpty()) return null
        val outDir = File(diagRoot(ctx), "share")
        outDir.deleteRecursively()
        outDir.mkdirs()
        val out = File(outDir, "arkysuite_diag_${id ?: newRunId()}.zip")
        var approxBytes = 22L
        ZipOutputStream(BufferedOutputStream(FileOutputStream(out), 32 * 1024)).use { zip ->
            val crc32 = CRC32()
            for ((file, name) in textSources) {
                if (!file.isFile) continue
                zip.putNextEntry(ZipEntry(name))
                file.inputStream().use { it.copyTo(zip) }
                zip.closeEntry()
                zip.flush()
                approxBytes = out.length() + 46L + name.toByteArray(Charsets.UTF_8).size + 22L
            }
            for ((file, name) in shotSources) {
                if (!file.isFile) continue
                val size = file.length()
                val overhead = 76L + 2L * name.toByteArray(Charsets.UTF_8).size
                if (approxBytes + overhead + size > maxBytes) break
                val bytes = file.readBytes()
                crc32.reset()
                crc32.update(bytes)
                val entry = ZipEntry(name).apply {
                    method = ZipEntry.STORED
                    this.size = bytes.size.toLong()
                    compressedSize = bytes.size.toLong()
                    crc = crc32.value
                }
                zip.putNextEntry(entry)
                zip.write(bytes)
                zip.closeEntry()
                approxBytes += overhead + bytes.size
            }
        }
        return out
    }

    fun deleteDiagnostics(ctx: Context) {
        diagRoot(ctx).deleteRecursively()
        File(ctx.filesDir, "look").deleteRecursively()
        logsDir(ctx).listFiles { f -> f.name.startsWith("run_") }?.forEach { it.delete() }
        LiveLog.clear()
    }

    /** Delete the history rows of [tool] (the other tool's rows stay). */
    @Synchronized
    fun clearHistory(ctx: Context, tool: Tool) {
        val f = historyFile(ctx)
        historyKey = null
        historyRows = emptyList()
        Prefs.clearLastRun(ctx, tool)
        if (!f.exists()) return
        val lines = f.readLines(Charsets.UTF_8).filter { it.isNotBlank() }
        val head = lines.firstOrNull()?.split(',') ?: emptyList()
        val toolCol = head.indexOf("tool")
        val keep = lines.drop(1).filter { line -> Tool.of(line.split(',').getOrNull(toolCol)) != tool }
        if (keep.isEmpty()) f.delete()
        else f.writeText((listOf(lines[0]) + keep).joinToString("\n") + "\n", Charsets.UTF_8)
    }

    /** Read the log of [runId] (null or malformed = nothing), excluding TRACE lines, newest lines at the bottom. */
    fun readLog(ctx: Context, runId: String?, maxLines: Int = 200): List<String> {
        if (!RunLogs.isRunId(runId)) return emptyList()
        val f = logFile(ctx, runId!!)
        if (!f.exists()) return emptyList()
        // streamed, keeping only the last maxLines (a long run's log is mostly TRACE lines; never all in memory)
        return runCatching {
            val last = ArrayDeque<String>(maxLines)
            f.useLines(Charsets.UTF_8) { seq ->
                for (line in seq) {
                    if (line.isBlank() || line.contains("[TRACE]")) continue
                    if (last.size == maxLines) last.removeFirst()
                    last.addLast(line)
                }
            }
            last.toList()
        }.getOrDefault(emptyList())
    }

    /** BGR or gray Img to an ARGB bitmap. */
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

/**
 * Diagnostic frames of one run (SPEC 5.7), kept only near an error. During a run nothing is written: [remember]
 * (every >= [RECENT_EVERY_MS]) and [save] (tagged frames) put the frame, as JPEG 85 bytes, into an in-memory ring
 * (at most [RECENT_FRAMES] remembered + [SAVED_FRAMES] saved frames, [RING_MAX_BYTES] in all). [dumpRecent] (an
 * error stop) writes the ring to diag/run_<id>/NNNN_HHmmss_<tag>.jpg. JPEG encoding runs on one background thread,
 * so the bot thread does not wait for it.
 */
class AndroidDiagSink(ctx: Context, private val runId: String) : DiagSink {
    private class Frame(val seq: Int, val monoMs: Long, val time: String, val tag: String?, val jpeg: ByteArray)

    private val dir = RunFiles.diagDir(ctx, runId)
    private val ring = ArrayDeque<Frame>()           // guarded by this
    private var lastRemember = Long.MIN_VALUE
    private var lastRememberedImg: Img? = null
    private var seq = 0
    private val timeFmt = SimpleDateFormat("HHmmss", Locale.US) // guarded by this
    private var encPx = IntArray(0)                  // encoder thread only
    private var encBmp: Bitmap? = null               // encoder thread only
    private val encOut = ByteArrayOutputStream(256 * 1024) // encoder thread only
    private val encoder = ThreadPoolExecutor(1, 1, 5, TimeUnit.SECONDS, LinkedBlockingQueue<Runnable>()) { r ->
        Thread(r, "arkysuite-diag").apply { isDaemon = true }
    }.apply { allowCoreThreadTimeOut(true) }

    @Synchronized
    override fun remember(img: Img) {
        if (img === lastRememberedImg) return
        val now = MonotonicClock.nowMs()
        if (lastRemember != Long.MIN_VALUE && now - lastRemember < RECENT_EVERY_MS) return
        // The encoder is behind: skip this routine frame instead of queueing raw frames (tagged frames always go).
        if (encoder.queue.size >= MAX_PENDING) return
        lastRemember = now
        lastRememberedImg = img
        enqueue(++seq, now, null, img)
    }

    /** Keeps [img] in the ring; returns the path it gets when the ring is dumped (an error stop). */
    @Synchronized
    override fun save(img: Img?, tag: String): String? {
        if (img == null) return null
        val safe = safeTag(tag)
        val n = ++seq
        val time = enqueue(n, MonotonicClock.nowMs(), safe, img)
        return "diag/run_$runId/${fileName(n, time, safe)}"
    }

    /** Write every frame still in the ring (remembered and saved) to diag/run_<id>/. */
    override fun dumpRecent(tag: String) {
        runCatching { encoder.submit(Runnable {}).get(DUMP_WAIT_MS, TimeUnit.MILLISECONDS) }   // frames still being encoded
        val frames = synchronized(this) { ring.toList() }
        if (frames.isEmpty()) return
        val now = MonotonicClock.nowMs()
        runCatching { dir.mkdirs() }
        for (f in frames) {
            val name = f.tag ?: safeTag(String.format(Locale.US, "%s_%+.2fs", tag, (f.monoMs - now) / 1000.0))
            runCatching { File(dir, fileName(f.seq, f.time, name)).writeBytes(f.jpeg) }
        }
    }

    /** Encode and write one diagnostic frame directly to diag/run_<id>/ (used on error stop for raw frame). */
    fun saveNow(img: Img?, tag: String) {
        if (img == null) return
        val safe = safeTag(tag)
        val (n, time) = synchronized(this) { ++seq to timeFmt.format(Date()) }
        runCatching {
            val jpeg = encodeDirect(img)
            dir.mkdirs()
            File(dir, fileName(n, time, safe)).writeBytes(jpeg)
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

    /** Queue [img] for encoding into the ring; returns its HHmmss time. Caller holds this. */
    private fun enqueue(n: Int, monoMs: Long, tag: String?, img: Img): String {
        val time = timeFmt.format(Date())
        runCatching {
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

    /** Drop the oldest frames past the limits. Caller holds this. */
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
            bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
            encBmp = bmp
        }
        bmp.setPixels(px, 0, w, 0, 0, w, h)
        encOut.reset()
        bmp.compress(Bitmap.CompressFormat.JPEG, 85, encOut)
        return encOut.toByteArray()
    }

    fun close() {
        runCatching {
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
        const val RECENT_FRAMES = 30
        const val RECENT_EVERY_MS = 500L
        const val SAVED_FRAMES = 30
        const val RING_MAX_BYTES = 16L * 1024 * 1024
        private const val DUMP_WAIT_MS = 5_000L
        private const val MAX_PENDING = 2
    }
}

/** Writes each event as a formatted line (current language) to logs/run_<id>.log and hands it to the UI.
 *  The file stays open for the run: TRACE lines are buffered, every other line flushes them to disk, [close]
 *  flushes the rest (so the bot thread does not open and close the file for every trace line). */
class AndroidBotLog(
    private val ctx: Context,
    runId: String,
    private val onLine: (LogEvent, String) -> Unit,
) : BotLog {
    private val file = RunFiles.logFile(ctx, runId)
    private val fileFmt = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)
    private val uiFmt = SimpleDateFormat("HH:mm:ss", Locale.US)
    private var writer: java.io.Writer? = null      // guarded by this; opened on the first line
    private var closed = false

    init {
        file.parentFile?.mkdirs()
    }

    override fun log(e: LogEvent) {
        val text = Strings.event(ctx, e)
        line(e.wallMs, e.level.name, text)
        onLine(e, text)
    }

    @Synchronized
    fun line(wallMs: Long, level: String, text: String) {
        val date = Date(wallMs)
        val formatted = "${fileFmt.format(date)} [$level] $text"
        write("$formatted\n", flush = level != "TRACE")
        if (BuildConfig.DEBUG) Log.d("Arkysuite", formatted)
        if (level != "TRACE") LiveLog.push("${uiFmt.format(date)} [$level] $text")
    }

    /** Flushes and closes the file; later lines are appended (and flushed) one by one. */
    @Synchronized
    fun close() {
        closed = true
        runCatching { writer?.close() }
        writer = null
    }

    /** Caller holds this. A write error drops the writer; the next line opens it again. */
    private fun write(s: String, flush: Boolean) {
        try {
            val w = writer ?: java.io.BufferedWriter(java.io.OutputStreamWriter(
                FileOutputStream(file, true), Charsets.UTF_8), BUF_CHARS).also { writer = it }
            w.write(s)
            if (flush || closed) w.flush()
            if (closed) { w.close(); writer = null }
        } catch (e: java.io.IOException) {
            runCatching { writer?.close() }
            writer = null
        }
    }

    private companion object {
        const val BUF_CHARS = 16 * 1024
    }
}

/** In-memory log ring for the active/last run so the Log tab refreshes live without re-reading disk on every line. */
object LiveLog {
    private const val MAX = 200
    private val lines = ArrayDeque<String>()
    private var runId: String? = null                   // the run these lines belong to; guarded by this
    @Volatile var onChange: (() -> Unit)? = null
    /** Counts the sessions started, so the Log tab can see that a new run began while it showed an older one. */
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

    /** The lines of run [id] (empty when the lines held belong to another run, e.g. the other tool's). */
    @Synchronized
    fun snapshot(id: String?): List<String> = if (id != null && id == runId) lines.toList() else emptyList()

    @Synchronized
    fun clear() {
        lines.clear()
        onChange?.invoke()
    }
}
