package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

/**
 * In-app bug reports and feedback (specs/SPEC_FEEDBACK.md): the contract with the `arkysuite-feedback` Worker
 * (`POST /v1/feedback`, then `PUT /v1/feedback/{id}/file` for the diagnostics zip). Pure JVM, so the payload, the
 * answer -> message mapping and the sender run in the unit tests against a local fake server.
 */
object FeedbackCore {
    /** The live Worker. Only release builds send ([base]); tests pass a local fake server's address instead. */
    const val LIVE_BASE = "https://arkysuite-feedback.maiduchung2004.workers.dev"
    const val PLATFORM = "android"
    const val SUMMARY_MAX = 120
    const val TEXT_MAX = 4000
    const val CONTACT_MAX = 200
    const val DETAILS_MAX = 4000
    /** The Worker reads at most 32768 bytes of JSON (UTF-8), enough for 4000 Vietnamese letters + 4000 details. */
    const val BODY_MAX = 32768
    const val FILE_MAX = 9_000_000L

    /** Tool.key (prefs, history.csv) -> the Worker's tool name. */
    private val TOOLS = mapOf(
        "secret_shop" to "secret-shop",
        "idle_forge" to "idle-forge",
        "repeat_battle" to "auto-repeat-battle",
    )
    /** 8 Crockford base32 letters with a dash in the middle (the Worker's reportId). */
    val REPORT_ID = Regex("^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
    private val TOKEN = Regex("^[0-9a-f]{64}$")

    enum class Kind(val wire: String) { BUG("bug"), IDEA("idea") }

    /** The required field left empty: "Please write a short summary." / "Please write your feedback." */
    enum class Missing { SUMMARY, IDEA }

    /** What one press of Send carries. [hasFile] is decided by the sender (a zip was made or not). */
    data class Report(
        val kind: Kind,
        val summary: String,
        val text: String,
        val contact: String,
        val tool: String,
        val version: String,
        val details: String,
    )

    /** Why a send failed: one line of the spec's error table each. */
    sealed class Failure {
        /** No connection, a timeout or a dropped connection. */
        object NoConnection : Failure()
        /** 429: too many reports from this network. */
        object TooMany : Failure()
        /** 503: reports are switched off or the day's limit is reached. */
        object Paused : Failure()
        /** The zip is over [FILE_MAX] (checked before sending, or a 413 on the upload). */
        data class TooBig(val bytes: Long) : Failure()
        /** Any other answer (4xx/5xx, a redirect, a broken 201). */
        data class Other(val code: Int) : Failure()
        /** A debug build: never sends. */
        object TestBuild : Failure()
    }

    /** The Worker's address, or null for a debug build (it never sends; the dialog says "Test builds do not send"). */
    fun base(debug: Boolean): String? = if (debug) null else LIVE_BASE

    fun toolName(key: String): String = TOOLS[key] ?: "hub"

    /** The required field of [kind] that is still blank, or null when Send may go on. */
    fun missing(kind: Kind, summary: String, text: String): Missing? = when (kind) {
        Kind.BUG -> if (summary.isBlank()) Missing.SUMMARY else null
        Kind.IDEA -> if (text.isBlank()) Missing.IDEA else null
    }

    /** "9.4" for the "{size} MB" of the too-big message (the limit is 9 000 000 bytes, so MB = 10^6 bytes). */
    fun sizeMb(bytes: Long): String = String.format(Locale.US, "%.1f", bytes / 1_000_000.0)

    /** The first [max] code points of [s] (the Worker counts code points, never cuts a surrogate pair). */
    fun cut(s: String, max: Int): String =
        if (s.codePointCount(0, s.length) <= max) s else s.substring(0, s.offsetByCodePoints(0, max))

    private fun codePoints(s: String) = s.codePointCount(0, s.length)

    /** JSON string body: quotes, backslash and every control character escaped; other letters stay raw UTF-8 (a
     *  \u escape would take 6 bytes of the 32768). */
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

    private fun json(r: Report, summary: String, text: String, contact: String, details: String, hasFile: Boolean) =
        "{\"kind\":\"${r.kind.wire}\",\"summary\":\"${esc(summary)}\",\"text\":\"${esc(text)}\"," +
            "\"contact\":\"${esc(contact)}\",\"tool\":\"${esc(r.tool)}\",\"platform\":\"$PLATFORM\"," +
            "\"version\":\"${esc(r.version)}\",\"details\":\"${esc(details)}\",\"has_file\":$hasFile}"

    /** The exact 9 fields of `POST /v1/feedback`, within every limit: summary trimmed (empty for an idea), each
     *  field cut to its maximum, has_file only for a bug. When the JSON is still over [BODY_MAX] bytes, the
     *  details (ours) are shortened first, then the end of the text. */
    fun payload(r: Report, hasFile: Boolean): String {
        val bug = r.kind == Kind.BUG
        val summary = if (bug) cut(r.summary.trim(), SUMMARY_MAX) else ""
        val contact = cut(r.contact.trim(), CONTACT_MAX)
        var text = cut(r.text.trimEnd(), TEXT_MAX)
        var details = cut(r.details, DETAILS_MAX)
        val file = bug && hasFile
        fun body() = json(r, summary, text, contact, details, file)
        fun fits(t: String, d: String) = json(r, summary, t, contact, d, file).toByteArray(Charsets.UTF_8).size <= BODY_MAX
        /** The most code points of [s] kept (binary search) with [fitsWith] still true. */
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

    /** A 201's `{"id":…,"upload":…}`; null when it is broken (bad id, no 64-hex token while a file follows). */
    data class Created(val id: String, val upload: String?)

    fun parseCreated(body: String, hasFile: Boolean): Created? {
        val obj = runCatching { MiniJson.parse(body) }.getOrNull() as? Map<*, *> ?: return null
        val id = obj["id"] as? String ?: return null
        if (!REPORT_ID.matches(id)) return null
        val upload = obj["upload"] as? String
        if (hasFile && (upload == null || !TOKEN.matches(upload))) return null
        return Created(id, if (hasFile) upload else null)
    }

    /** The error line for an HTTP answer. A 413 is "file too big" only on the upload ([fileBytes] = zip size); on
     *  the text it is the generic line. */
    fun failureFor(status: Int, upload: Boolean, fileBytes: Long = 0): Failure = when {
        status == 429 -> Failure.TooMany
        status == 503 -> Failure.Paused
        status == 413 && upload -> Failure.TooBig(fileBytes)
        else -> Failure.Other(status)
    }

    /** True for abnormal run-stop errors that offer a "Report this problem?" prompt after the run ends. */
    fun isReportableStop(reason: StopReason): Boolean =
        reason.isError && reason != StopReason.A11Y_DISCONNECTED && reason != StopReason.GAME_NOT_ON_TOP && reason != StopReason.SCREEN_OFF

    /** True when the per-tool "Don't ask again today" mute is not active for [today] (`yyyy-MM-dd`). */
    fun shouldPromptError(mutedDay: String?, today: String): Boolean = mutedDay != today
}

/**
 * Sends one report: POST the text, then (when a zip goes with it) PUT the zip with a fixed length and progress.
 * One sender per dialog: when the text was taken (201) but the upload failed, the next [send] only uploads the file
 * with the same id; if that id is no longer valid (401/404) it starts again from the POST. Blocking: run it on a
 * background thread. [cancel] may be called from any thread and drops the connection.
 */
class FeedbackSender(
    private val base: String,
    private val userAgent: String,
    private val connectTimeoutMs: Int = 15_000,
    private val readTimeoutMs: Int = 30_000,
) {
    sealed class Result {
        data class Sent(val id: String) : Result()
        data class Failed(val failure: FeedbackCore.Failure) : Result()
        object Cancelled : Result()
    }

    @Volatile private var pending: FeedbackCore.Created? = null
    @Volatile private var cancelled = false
    @Volatile private var conn: HttpURLConnection? = null

    /** True when the text was taken and only the file is left (the next Send uploads only). */
    val awaitingFile: Boolean get() = pending != null

    fun cancel() {
        cancelled = true
        try { conn?.disconnect() } catch (_: Exception) {}
    }

    /** [zip] null = no file (has_file false). [onUpload] gets 0..100 while the zip goes up. */
    fun send(report: FeedbackCore.Report, zip: File?, onUpload: (Int) -> Unit = {}): Result {
        val file = zip?.takeIf { report.kind == FeedbackCore.Kind.BUG }
        if (file != null && file.length() > FeedbackCore.FILE_MAX) {
            return Result.Failed(FeedbackCore.Failure.TooBig(file.length()))
        }
        return try {
            sendOnce(report, file, onUpload, mayRestart = true)
        } catch (_: Exception) {      // IOException (no network, timeout, dropped), or anything odd on the way
            if (cancelled) Result.Cancelled else Result.Failed(FeedbackCore.Failure.NoConnection)
        } finally {
            conn = null
        }
    }

    private fun sendOnce(report: FeedbackCore.Report, file: File?, onUpload: (Int) -> Unit, mayRestart: Boolean): Result {
        if (cancelled) return Result.Cancelled
        val old = pending
        val created = if (old != null) old else {
            val (status, body) = post(FeedbackCore.payload(report, file != null))
            if (status != 201) return Result.Failed(FeedbackCore.failureFor(status, upload = false))
            val c = FeedbackCore.parseCreated(body, file != null)
                ?: return Result.Failed(FeedbackCore.Failure.Other(status))
            if (file == null) return Result.Sent(c.id)
            pending = c
            c
        }
        // the text is in; the user unticked the file before this retry: nothing more to send
        val token = created.upload
        if (file == null || token == null) {
            pending = null
            return Result.Sent(created.id)
        }
        if (cancelled) return Result.Cancelled
        return when (val status = put(created.id, token, file, onUpload)) {
            204, 409 -> { pending = null; Result.Sent(created.id) }       // 409: the file is already there
            401, 404 -> if (old != null && mayRestart) {
                pending = null                                              // the old id expired: send it all again
                sendOnce(report, file, onUpload, mayRestart = false)
            } else Result.Failed(FeedbackCore.Failure.Other(status))
            else -> Result.Failed(FeedbackCore.failureFor(status, upload = true, fileBytes = file.length()))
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

    /** status and body (at most 4 KB) of the POST. */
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

    /** The PUT's status. A server that answers before the whole file is sent (413, 401…) can break the write: its
     *  status still counts when it can be read. */
    private fun put(id: String, token: String, file: File, onUpload: (Int) -> Unit): Int {
        val c = open("/v1/feedback/$id/file", "PUT")
        try {
            val total = file.length()
            c.setRequestProperty("Content-Type", "application/zip")
            c.setRequestProperty("Authorization", "Bearer $token")
            c.setFixedLengthStreamingMode(total)
            var lastPct = -1
            try {
                c.outputStream.use { out ->
                    file.inputStream().use { input ->
                        val buf = ByteArray(64 * 1024)
                        var sent = 0L
                        onUpload(0)
                        lastPct = 0
                        while (true) {
                            if (cancelled) throw IOException("cancelled")
                            val r = input.read(buf)
                            if (r < 0) break
                            out.write(buf, 0, r)
                            sent += r
                            val pct = if (total > 0) (sent * 100 / total).toInt() else 100
                            if (pct != lastPct) { lastPct = pct; onUpload(pct) }
                        }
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
