package io.github.maiduchung2004.arkysuite.core.stats

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong

/** Pure JVM core for opt-in usage statistics (SPEC_ANALYTICS.md). Disabled by default. */
object UsageStatsCore {
    val ANDROID_TOOLS = setOf("secret-shop", "auto-repeat-battle", "idle-forge")
    const val PLATFORM_ANDROID = "android"
    const val RETRY_COOLDOWN_MS = 15L * 60L * 1000L

    private val VN_OFFSET = ZoneOffset.ofHours(7)
    private val DAY_FMT = DateTimeFormatter.ISO_LOCAL_DATE
    private val UUID4_REGEX = Regex(
        "^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$",
        RegexOption.IGNORE_CASE,
    )

    fun dayVn(nowMs: Long): String =
        Instant.ofEpochMilli(nowMs).atOffset(VN_OFFSET).toLocalDate().format(DAY_FMT)

    fun isUuidV4(value: String?): Boolean = value != null && UUID4_REGEX.matches(value)

    /** The ingest Worker answers 204 to a new or duplicate record; any other status (redirects included) is a failure. */
    fun isAccepted(httpStatus: Int): Boolean = httpStatus == 204

    private fun jsonEscape(value: String): String = buildString {
        for (ch in value) {
            when (ch) {
                '\\' -> append("\\\\")
                '"' -> append("\\\"")
                '\b' -> append("\\b")
                '\u000C' -> append("\\f")
                '\n' -> append("\\n")
                '\r' -> append("\\r")
                '\t' -> append("\\t")
                else -> append(ch)
            }
        }
    }

    /** Exact 5-field JSON payload accepted by POST /v1/activity. */
    fun payloadJson(installId: String, day: String, tool: String, platform: String, version: String): String =
        "{\"install_id\":\"${jsonEscape(installId)}\"," +
            "\"day\":\"${jsonEscape(day)}\"," +
            "\"tool\":\"${jsonEscape(tool)}\"," +
            "\"platform\":\"${jsonEscape(platform)}\"," +
            "\"version\":\"${jsonEscape(version)}\"}"
}

interface UsageStore {
    val enabled: Boolean
    val installId: String?
    val sentDay: String?
    val sentKeys: Set<String>
    val failedDay: String?
    val failedTimes: Map<String, Long>

    fun enable(newInstallId: String)
    fun disableAndClear()
    fun saveSent(day: String, keys: Set<String>)
    fun saveFailed(day: String, times: Map<String, Long>)
}

fun interface UsageTransport {
    fun post(url: String, jsonBody: String): Boolean
}

class UsageStatsClient(
    private val store: UsageStore,
    private val transport: UsageTransport,
    private val version: String,
    private val endpointProvider: () -> String,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private val lock = Any()
    private val generation = AtomicLong(0L)
    private val inflight = mutableSetOf<String>()

    fun isEnabled(): Boolean = synchronized(lock) {
        store.enabled && UsageStatsCore.isUuidV4(store.installId)
    }

    /** Taken by the caller when it queues a [record], so that a task queued before an off -> on switch is dropped. */
    fun generation(): Long = generation.get()

    fun setEnabled(enabled: Boolean): Boolean = synchronized(lock) {
        if (enabled) {
            generation.incrementAndGet()
            inflight.clear()
            store.enable(UUID.randomUUID().toString())
            true
        } else {
            generation.incrementAndGet()
            inflight.clear()
            store.disableAndClear()
            false
        }
    }

    /**
     * Sends one activity event if enabled and eligible. Never throws. [atMs]: when the milestone was reached (the day
     * and the retry cooldown use it, not the time the queued task runs); [expectedGen]: the [generation] when the task
     * was queued: a switch off or on since then drops it.
     */
    fun record(tool: String, atMs: Long = nowMs(), expectedGen: Long = generation()): Boolean = runCatching {
        if (tool !in UsageStatsCore.ANDROID_TOOLS) return@runCatching false
        val url = endpointProvider().trim()
        if (url.isEmpty()) return@runCatching false

        val now = atMs
        val day = UsageStatsCore.dayVn(now)
        val key = "$tool|${UsageStatsCore.PLATFORM_ANDROID}"

        val uid: String
        val gen: Long
        val flightKey: String
        synchronized(lock) {
            if (generation.get() != expectedGen || !store.enabled) return@runCatching false
            val currentId = store.installId
            if (!UsageStatsCore.isUuidV4(currentId)) return@runCatching false
            uid = currentId!!
            if (store.sentDay == day && key in store.sentKeys) return@runCatching false
            if (store.failedDay == day) {
                val lastFail = store.failedTimes[key]
                if (lastFail != null && now - lastFail < UsageStatsCore.RETRY_COOLDOWN_MS) {
                    return@runCatching false
                }
            }
            flightKey = "$uid|$day|$key"
            if (!inflight.add(flightKey)) return@runCatching false
            gen = expectedGen
        }

        try {
            synchronized(lock) {
                if (generation.get() != gen || !store.enabled || store.installId != uid) {
                    return@runCatching false
                }
                if (store.sentDay == day && key in store.sentKeys) return@runCatching false
            }
            val body = UsageStatsCore.payloadJson(uid, day, tool, UsageStatsCore.PLATFORM_ANDROID, version)
            val ok = runCatching { transport.post(url, body) }.getOrDefault(false)
            synchronized(lock) {
                if (generation.get() != gen || !store.enabled || store.installId != uid) {
                    return@runCatching false
                }
                val sent = if (store.sentDay == day) store.sentKeys.toMutableSet() else mutableSetOf()
                val failed = if (store.failedDay == day) store.failedTimes.toMutableMap() else mutableMapOf()
                if (ok) {
                    sent.add(key)
                    failed.remove(key)
                } else {
                    failed[key] = now
                }
                store.saveSent(day, sent)
                store.saveFailed(day, failed)
            }
            ok
        } finally {
            synchronized(lock) { inflight.remove(flightKey) }
        }
    }.getOrDefault(false)
}
