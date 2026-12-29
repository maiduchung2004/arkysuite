package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Locale

object FeedbackCore {
    const val LIVE_BASE = "https://arkysuite-feedback.maiduchung2004.workers.dev"
    const val PLATFORM = "android"
    const val SUMMARY_MAX = 120
    const val TEXT_MAX = 4000
    const val CONTACT_MAX = 200
    const val NICKNAME_MAX = 40
    const val DETAILS_MAX = 4000
    const val BODY_MAX = 32768
    const val FILE_MAX = 9_000_000L
    const val NO_FILE_LINE = "\nFile: none (no run yet)"
    private const val FILE_ERROR_MAX = 100

    private val TOOLS = mapOf(
        "secret_shop" to "secret-shop",
        "idle_forge" to "idle-forge",
        "repeat_battle" to "auto-repeat-battle",
        "labyrinth" to "auto-labyrinth",
        "draft_helper" to "draft-helper",
    )
    private val NOT_REPORTABLE = setOf(
        StopReason.A11Y_DISCONNECTED, StopReason.GAME_NOT_ON_TOP, StopReason.SCREEN_OFF,
        StopReason.LABY_LOST_TWICE, StopReason.LABY_LOST_NO_RETRY,
    )
    val REPORT_ID = Regex("^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
    private val TOKEN = Regex("^[0-9a-f]{64}$")
    private val FOLDERS = Regex("/(?:[^/\\s:]+/)+")

    enum class Kind(val wire: String) { BUG("bug"), IDEA("idea") }

    enum class Missing { SUMMARY, IDEA }

    data class Report(
        val kind: Kind,
        val summary: String,
        val text: String,
        val contact: String,
        val tool: String,
        val version: String,
        val details: String,
        val nickname: String = "",
    )

    sealed class Failure {
        object NoConnection : Failure()
        object TooMany : Failure()
        object Paused : Failure()
        data class TooBig(val bytes: Long) : Failure()
        data class FileNotMade(val error: String) : Failure()
        data class Other(val code: Int) : Failure()
        object TestBuild : Failure()
    }

    fun base(debug: Boolean): String? = if (debug) null else LIVE_BASE

    fun toolName(key: String): String = TOOLS[key] ?: "hub"

    fun missing(kind: Kind, summary: String, text: String): Missing? = when (kind) {
        Kind.BUG -> if (summary.isBlank()) Missing.SUMMARY else null
        Kind.IDEA -> if (text.isBlank()) Missing.IDEA else null
    }

    fun sizeMb(bytes: Long): String = String.format(Locale.US, "%.1f", bytes / 1_000_000.0)

    fun cut(s: String, max: Int): String =
        if (s.codePointCount(0, s.length) <= max) s else s.substring(0, s.offsetByCodePoints(0, max))

    fun cleanNickname(s: String): String =
        cut(s.replace(Regex("[\\u0000-\\u0008\\u000b\\u000c\\u000e-\\u001f\\u007f]+"), "").replace(Regex("\\s+"), " ").trim(), NICKNAME_MAX)

    fun cleanEmail(s: String): String =
        cut(s.replace(Regex("[\\u0000-\\u001f\\u007f]+"), "").trim(), CONTACT_MAX)

    fun withoutFolders(s: String): String = s.replace(FOLDERS, "")

    fun fileErrorText(e: Throwable): String =
        cut(listOfNotNull(e.javaClass.simpleName, e.message?.let(::withoutFolders)).joinToString(": "), FILE_ERROR_MAX)

    private fun codePoints(s: String) = s.codePointCount(0, s.length)

    private fun esc(s: String): String = buildString {
        for (ch in s) when {
            ch == '"' -> append("\\\"")
            ch == '\\' -> append("\\\\")
            ch == '\n' -> append("\\n")
            ch == '\r' -> append("\\r")
            ch == '\t' -> append("\\t")
            ch < ' ' || ch == '\u2028' || ch == '\u2029' -> append(String.format(Locale.US, "\\u%04x", ch.code))
            else -> append(ch)
        }
    }

    private fun json(r: Report, summary: String, text: String, contact: String, nickname: String, details: String, hasFile: Boolean) =
        "{\"kind\":\"${r.kind.wire}\",\"summary\":\"${esc(summary)}\",\"text\":\"${esc(text)}\"," +
            "\"contact\":\"${esc(contact)}\",\"nickname\":\"${esc(nickname)}\",\"tool\":\"${esc(r.tool)}\",\"platform\":\"$PLATFORM\"," +
            "\"version\":\"${esc(r.version)}\",\"details\":\"${esc(details)}\",\"has_file\":$hasFile}"

    fun payload(r: Report, hasFile: Boolean): String {
        val bug = r.kind == Kind.BUG
        val summary = if (bug) cut(r.summary.trim(), SUMMARY_MAX) else ""
        val contact = cut(r.contact.trim(), CONTACT_MAX)
        val nickname = cleanNickname(r.nickname)
        var text = cut(r.text.trimEnd(), TEXT_MAX)
        var details = cut(r.details, DETAILS_MAX)
        val file = bug && hasFile
        fun body() = json(r, summary, text, contact, nickname, details, file)
        fun fits(t: String, d: String) = json(r, summary, t, contact, nickname, d, file).toByteArray(Charsets.UTF_8).size <= BODY_MAX
        fun shrink(s: String, fitsWith: (String) -> Boolean): String {
            var lo = 0
            var hi = codePoints(s)
            while (lo < hi) {
                val mid = (lo + hi + 1) / 2
                if (fitsWith(cut(s, mid))) lo = mid else hi = mid - 1
            }
            return cut(s, lo)
        }
        if (!fits(text, details)) details = shrink(details) { fits(text, it) }
        if (!fits(text, details)) text = shrink(text) { fits(it, details) }
        return body()
    }

    data class Created(val id: String, val upload: String?)

    fun parseCreated(body: String, hasFile: Boolean): Created? {
        val obj = runCatching { MiniJson.parse(body) }.getOrNull() as? Map<*, *> ?: return null
        val id = obj["id"] as? String ?: return null
        if (!REPORT_ID.matches(id)) return null
        val upload = obj["upload"] as? String
        if (hasFile && (upload == null || !TOKEN.matches(upload))) return null
        return Created(id, if (hasFile) upload else null)
    }

    fun failureFor(status: Int): Failure = when (status) {
        429 -> Failure.TooMany
        503 -> Failure.Paused
        else -> Failure.Other(status)
    }

    fun isReportableStop(reason: StopReason): Boolean =
        reason.isError && reason !in NOT_REPORTABLE

    fun shouldPromptError(mutedDay: String?, today: String): Boolean = mutedDay != today
}

class FeedbackSender(
    private val base: String,
    private val userAgent: String,
    private val connectTimeoutMs: Int = 15_000,
    private val readTimeoutMs: Int = 30_000,
) {
    sealed class Result {
        data class Sent(val id: String, val withoutFile: Boolean = false) : Result()
        data class Failed(val failure: FeedbackCore.Failure) : Result()
        object Cancelled : Result()
    }

    private class ReportFile(val path: String, val bytes: ByteArray) {
        val sha256: String =
            MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(Locale.US, it) }
    }

    data class Accepted(val id: String, val upload: String, val path: String, val sha256: String)

    @Volatile private var pending: FeedbackCore.Created? = null
    @Volatile private var fixedFile: ReportFile? = null
    @Volatile private var cancelled = false
    @Volatile private var conn: HttpURLConnection? = null

    val fileFixed: Boolean get() = fixedFile != null

    val accepted: Accepted? get() {
        val file = fixedFile ?: return null
        val created = pending ?: return null
        return Accepted(created.id, created.upload ?: return null, file.path, file.sha256)
    }

    fun resume(accepted: Accepted): Boolean {
        val file = runCatching { read(File(accepted.path)) }.getOrNull()?.takeIf { it.sha256 == accepted.sha256 } ?: return false
        fixedFile = file
        pending = FeedbackCore.Created(accepted.id, accepted.upload)
        return true
    }

    private fun read(file: File) = ReportFile(file.path, file.readBytes())

    fun cancel() {
        cancelled = true
        try { conn?.disconnect() } catch (_: Exception) {}
    }

    fun send(report: FeedbackCore.Report, makeFile: (() -> File?)? = null, onUpload: (Int) -> Unit = {}): Result {
        var offered: ReportFile? = null
        var withoutFile = false
        if (report.kind == FeedbackCore.Kind.BUG && makeFile != null && !fileFixed) {
            offered = runCatching {
                val made = makeFile()
                if (made != null && made.length() > FeedbackCore.FILE_MAX) {
                    return Result.Failed(FeedbackCore.Failure.TooBig(made.length()))
                }
                made?.let(::read)
            }.getOrElse { return Result.Failed(FeedbackCore.Failure.FileNotMade(FeedbackCore.fileErrorText(it))) }
            withoutFile = offered == null
        }
        val sent = if (withoutFile) report.copy(details = report.details + FeedbackCore.NO_FILE_LINE) else report
        return try {
            val result = sendOnce(sent, offered, onUpload, mayRestart = true)
            if (withoutFile && result is Result.Sent) result.copy(withoutFile = true) else result
        } catch (_: Exception) {
            if (cancelled) Result.Cancelled else Result.Failed(FeedbackCore.Failure.NoConnection)
        } finally {
            conn = null
        }
    }

    private fun sendOnce(report: FeedbackCore.Report, offered: ReportFile?, onUpload: (Int) -> Unit, mayRestart: Boolean): Result {
        if (cancelled) return Result.Cancelled
        val bug = report.kind == FeedbackCore.Kind.BUG
        val file = if (bug) fixedFile ?: offered else null
        val old = if (bug) pending else null
        val created = if (old != null) old else {
            val (status, body) = post(FeedbackCore.payload(report, file != null))
            if (status != 201) return Result.Failed(FeedbackCore.failureFor(status))
            FeedbackCore.parseCreated(body, file != null)
                ?: return Result.Failed(FeedbackCore.Failure.Other(status))
        }
        val token = created.upload
        if (file == null || token == null) return Result.Sent(created.id)
        fixedFile = file
        pending = created
        if (cancelled) return Result.Cancelled
        return when (val status = put(created.id, token, file.bytes, onUpload)) {
            204, 409 -> {
                pending = null
                fixedFile = null
                Result.Sent(created.id)
            }
            401, 404 -> {
                pending = null
                if (old != null && mayRestart) sendOnce(report, file, onUpload, mayRestart = false)
                else Result.Failed(FeedbackCore.Failure.Other(status))
            }
            else -> Result.Failed(FeedbackCore.failureFor(status))
        }
    }

    private fun open(path: String, method: String): HttpURLConnection {
        val c = URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.doOutput = true
        c.instanceFollowRedirects = false
        c.useCaches = false
        c.connectTimeout = connectTimeoutMs
        c.readTimeout = readTimeoutMs
        c.setRequestProperty("User-Agent", userAgent)
        conn = c
        if (cancelled) { c.disconnect(); throw IOException("cancelled") }
        return c
    }

    private fun post(json: String): Pair<Int, String> {
        val c = open("/v1/feedback", "POST")
        try {
            val bytes = json.toByteArray(Charsets.UTF_8)
            c.setRequestProperty("Content-Type", "application/json")
            c.setFixedLengthStreamingMode(bytes.size)
            c.outputStream.use { it.write(bytes) }
            val status = c.responseCode
            val body = if (status == 201) readSmall(c) else ""
            return status to body
        } finally {
            c.disconnect()
        }
    }

    private fun readSmall(c: HttpURLConnection): String = c.inputStream.use { input ->
        val buf = ByteArray(4096)
        var n = 0
        while (n < buf.size) {
            val r = input.read(buf, n, buf.size - n)
            if (r < 0) break
            n += r
        }
        String(buf, 0, n, Charsets.UTF_8)
    }

    private fun put(id: String, token: String, bytes: ByteArray, onUpload: (Int) -> Unit): Int {
        val c = open("/v1/feedback/$id/file", "PUT")
        try {
            c.setRequestProperty("Content-Type", "application/zip")
            c.setRequestProperty("Authorization", "Bearer $token")
            c.setFixedLengthStreamingMode(bytes.size)
            var lastPct = -1
            try {
                c.outputStream.use { out ->
                    var sent = 0
                    onUpload(0)
                    lastPct = 0
                    while (sent < bytes.size) {
                        if (cancelled) throw IOException("cancelled")
                        val n = minOf(64 * 1024, bytes.size - sent)
                        out.write(bytes, sent, n)
                        sent += n
                        val pct = (sent * 100L / bytes.size).toInt()
                        if (pct != lastPct) { lastPct = pct; onUpload(pct) }
                    }
                }
            } catch (e: IOException) {
                if (cancelled) throw e
                return runCatching { c.responseCode }.getOrNull()?.takeIf { it > 0 } ?: throw e
            }
            return c.responseCode
        } finally {
            c.disconnect()
        }
    }
}
