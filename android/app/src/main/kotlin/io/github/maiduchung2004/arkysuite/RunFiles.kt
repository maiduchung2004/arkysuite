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

object RunFiles {
    const val DIAG_KEEP_RUNS = 5
    const val LOG_KEEP_RUNS = 20
    const val HISTORY_MAX_ROWS = 500
    const val HISTORY_HEADER_V1 =
        "started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified"
    const val HISTORY_HEADER = HISTORY_HEADER_V1 + ",tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests,battle_runs,battle_leif"

    fun newRunId(): String = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())

    fun diagRoot(ctx: Context) = File(ctx.filesDir, "diag")
    fun diagDir(ctx: Context, runId: String) = File(diagRoot(ctx), "run_$runId")
    fun logsDir(ctx: Context) = File(ctx.filesDir, "logs")
    fun logFile(ctx: Context, runId: String) = File(logsDir(ctx), "run_$runId.log")
    fun historyFile(ctx: Context) = File(logsDir(ctx), "history.csv")

    fun pruneRuns(ctx: Context) {
        val runs = diagRoot(ctx).listFiles { f -> f.isDirectory }?.map { it.name } ?: emptyList()
        for (old in RunLogs.toDelete(runs, DIAG_KEEP_RUNS)) File(diagRoot(ctx), old).deleteRecursively()
        val logs = logsDir(ctx).listFiles { f -> f.isFile }?.map { it.name } ?: emptyList()
        for (old in RunLogs.toDelete(logs, LOG_KEEP_RUNS)) File(logsDir(ctx), old).delete()
    }

    fun hasLog(ctx: Context, runId: String?): Boolean = RunLogs.isRunId(runId) && logFile(ctx, runId!!).isFile

    fun latestRunId(ctx: Context, tool: Tool): String? =
        RunLogs.latestFor(readHistory(ctx, HISTORY_MAX_ROWS, tool).map { it["started"] }, Prefs.lastRunId(ctx, tool))

    private var historyRows: List<Map<String, String>> = emptyList()
    private var historyKey: Pair<Long, Long>? = null

    fun appendHistory(ctx: Context, runId: String, s: Stats, reasonKey: String, clockNow: Long) {
        val minutes = String.format(Locale.US, "%.1f", ((s.endMs ?: clockNow) - s.startMs).coerceAtLeast(0) / 60000.0)
        val row = listOf(runId, minutes, s.refreshes, s.skystoneSpent, s.goldSpent, s.bought[Item.COVENANT] ?: 0,
            s.bought[Item.MYSTIC] ?: 0, s.bought[Item.FRIENDSHIP] ?: 0, reasonKey, s.unverified).joinToString(",") +
            "," + Tool.SECRET_SHOP.key + ",,,,,,,,,"
        appendRow(ctx, row)
    }

    fun appendForgeHistory(ctx: Context, runId: String, s: ForgeStats, reasonKey: String) {
        val minutes = String.format(Locale.US, "%.1f", s.elapsedMs(MonotonicClock) / 60000.0)
        val row = listOf(runId, minutes, "", "", "", "", "", "", reasonKey, "", Tool.IDLE_FORGE.key, s.sold, s.upgrades,
            s.fevers, s.challenges, s.challengeFails, s.missions, s.requests, "", "").joinToString(",")
        appendRow(ctx, row)
    }

    fun appendBattleHistory(ctx: Context, runId: String, s: BattleStats, reasonKey: String, elapsedMs: Long) {
        val minutes = String.format(Locale.US, "%.1f", elapsedMs.coerceAtLeast(0L) / 60000.0)
        val row = listOf(runId, minutes, "", "", "", "", "", "", reasonKey, "", Tool.REPEAT_BATTLE.key,
            "", "", "", "", "", "", "", s.runs, s.leif).joinToString(",")
        appendRow(ctx, row)
    }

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

    fun readLog(ctx: Context, runId: String?, maxLines: Int = 200): List<String> {
        if (!RunLogs.isRunId(runId)) return emptyList()
        val f = logFile(ctx, runId!!)
        if (!f.exists()) return emptyList()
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

    override fun dumpRecent(tag: String) {
        runCatching { encoder.submit(Runnable {}).get(DUMP_WAIT_MS, TimeUnit.MILLISECONDS) }
        val frames = synchronized(this) { ring.toList() }
        if (frames.isEmpty()) return
        val now = MonotonicClock.nowMs()
        runCatching { dir.mkdirs() }
        for (f in frames) {
            val name = f.tag ?: safeTag(String.format(Locale.US, "%s_%+.2fs", tag, (f.monoMs - now) / 1000.0))
            runCatching { File(dir, fileName(f.seq, f.time, name)).writeBytes(f.jpeg) }
        }
    }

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

class AndroidBotLog(
    private val ctx: Context,
    runId: String,
    private val onLine: (LogEvent, String) -> Unit,
) : BotLog {
    private val file = RunFiles.logFile(ctx, runId)
    private val fileFmt = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)
    private val uiFmt = SimpleDateFormat("HH:mm:ss", Locale.US)
    private var writer: java.io.Writer? = null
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

    @Synchronized
    fun close() {
        closed = true
        runCatching { writer?.close() }
        writer = null
    }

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
