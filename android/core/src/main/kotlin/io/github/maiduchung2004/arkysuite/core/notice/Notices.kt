package io.github.maiduchung2004.arkysuite.core.notice

import io.github.maiduchung2004.arkysuite.core.bot.ReleaseMatcher
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant

data class Notice(
    val id: String,
    val rev: Long,
    val warning: Boolean,
    val tools: List<String>,
    val versions: VersionRange?,
    val title: Words,
    val text: Words,
    val updatedAt: Long,
    val endsAt: Long,
) {
    data class VersionRange(val from: String, val fixedIn: String)

    data class Words(val vi: String, val en: String) {
        fun inLanguage(lang: String) = if (lang == "vi") vi else en
    }

    val key get() = "$id:$rev"
}

object Notices {
    const val PATH = "/v1/notices"
    const val BODY_MAX = 64 * 1024
    const val COUNT_MAX = 5
    const val TITLE_MAX = 60
    const val TEXT_MAX = 400
    const val RETRY_AFTER_MS = 3_600_000L
    const val REPEAT_MS = 6 * 3_600_000L
    private const val FORMAT = 1L
    private const val TIMEOUT_MS = 10_000
    private const val WHOLE_APP = "hub"

    private val VERSION = Regex("[0-9]{1,5}(\\.[0-9]{1,5}){2}")
    private val TIME = Regex("[0-9]{4}(-[0-9]{2}){2}T[0-9]{2}(:[0-9]{2}){2}(\\.[0-9]{1,9})?Z")
    private val SHOWN_FIRST = compareByDescending<Notice> { it.warning }.thenByDescending { it.updatedAt }.thenBy { it.id }

    fun parse(body: String): List<Notice>? {
        val root = runCatching { MiniJson.parse(body) }.getOrNull() as? Map<*, *> ?: return null
        if (root["v"] != FORMAT) return null
        val entries = root["notices"] as? List<*> ?: return null
        return entries.asSequence().mapNotNull(::notice).take(COUNT_MAX).toList()
    }

    private fun notice(entry: Any?): Notice? {
        val fields = entry as? Map<*, *> ?: return null
        val targets = (fields["targets"] as? Map<*, *>)?.takeIf { it.isNotEmpty() } ?: return null
        val own = targets[FeedbackCore.PLATFORM]
        return Notice(
            id = (fields["id"] as? String)?.takeIf(FeedbackCore.REPORT_ID::matches) ?: return null,
            rev = (fields["rev"] as? Long)?.takeIf { it > 0 } ?: return null,
            warning = when (fields["level"]) {
                "warning" -> true
                "info" -> false
                else -> return null
            },
            tools = (fields["tools"] as? List<*>)?.filterIsInstance<String>()?.takeIf { it.isNotEmpty() } ?: return null,
            versions = if (own == null) null else versionRange(own) ?: return null,
            title = words(fields["title"], TITLE_MAX)?.takeIf { '\n' !in it.vi + it.en } ?: return null,
            text = words(fields["text"], TEXT_MAX) ?: return null,
            updatedAt = time(fields["updated_at"]) ?: return null,
            endsAt = time(fields["ends_at"]) ?: return null,
        )
    }

    private fun versionRange(value: Any): Notice.VersionRange? {
        val range = value as? Map<*, *> ?: return null
        return Notice.VersionRange(versionOrEmpty(range["from"]) ?: return null, versionOrEmpty(range["fixed_in"]) ?: return null)
    }

    private fun versionOrEmpty(value: Any?) = (value as? String)?.takeIf { it.isEmpty() || VERSION.matches(it) }

    private fun words(value: Any?, max: Int): Notice.Words? {
        val both = value as? Map<*, *> ?: return null
        fun word(lang: String) = (both[lang] as? String)?.trim()?.takeIf { it.isNotEmpty() && it.codePointCount(0, it.length) <= max }
        return Notice.Words(word("vi") ?: return null, word("en") ?: return null)
    }

    private fun time(value: Any?): Long? = (value as? String)?.takeIf(TIME::matches)
        ?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() }

    fun pick(notices: List<Notice>, tool: String, version: String, hidden: Set<String>, now: Long): Notice? = notices
        .filter { it.key !in hidden && now < it.endsAt && (tool in it.tools || WHOLE_APP in it.tools) && covers(it.versions, version) }
        .minWithOrNull(SHOWN_FIRST)

    private fun covers(range: Notice.VersionRange?, version: String): Boolean = range != null && VERSION.matches(version) &&
        !ReleaseMatcher.isNewer(range.from, version) &&
        (range.fixedIn.isEmpty() || ReleaseMatcher.isNewer(range.fixedIn, version))

    fun stillListed(hidden: Set<String>, notices: List<Notice>): Set<String> {
        val ids = notices.map { it.id }.toSet()
        return hidden.filter { it.substringBefore(':') in ids }.toSet()
    }

    fun isFetchDue(lastTry: Long, now: Long): Boolean = lastTry > now || now - lastTry >= RETRY_AFTER_MS

    fun nextFetchIn(lastTry: Long, succeeded: Boolean, now: Long): Long =
        if (lastTry > now) 0 else (lastTry + (if (succeeded) REPEAT_MS else RETRY_AFTER_MS) - now).coerceAtLeast(0)

    fun fetch(base: String, userAgent: String, timeoutMs: Int = TIMEOUT_MS): String? = try {
        val deadline = System.nanoTime() + timeoutMs * 1_000_000L
        fun left() = ((deadline - System.nanoTime()) / 1_000_000L).toInt()
        val conn = URL(base.trimEnd('/') + PATH).openConnection() as HttpURLConnection
        try {
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.connectTimeout = timeoutMs
            conn.readTimeout = timeoutMs
            conn.setRequestProperty("User-Agent", userAgent)
            conn.setRequestProperty("Accept", "application/json")
            if (conn.responseCode == 200) readCapped(conn) { left() > 0 } else null
        } finally {
            conn.disconnect()
        }
    } catch (_: Exception) {
        null
    }

    private fun readCapped(conn: HttpURLConnection, inTime: () -> Boolean): String? = conn.inputStream.use { input ->
        val buf = ByteArray(BODY_MAX + 1)
        var size = 0
        while (size < buf.size) {
            if (!inTime()) return null
            val n = input.read(buf, size, buf.size - size)
            if (n < 0) return String(buf, 0, size, Charsets.UTF_8)
            size += n
        }
        null
    }
}
