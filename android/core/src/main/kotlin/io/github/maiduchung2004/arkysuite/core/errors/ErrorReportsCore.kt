package io.github.maiduchung2004.arkysuite.core.errors

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import java.io.FileNotFoundException
import java.io.IOException
import java.io.InterruptedIOException
import java.net.SocketException
import java.net.UnknownHostException
import java.util.concurrent.atomic.AtomicLong
import javax.net.ssl.SSLException

data class ErrorRecord(
    val atMs: Long,
    val tool: String,
    val version: String,
    val type: String,
    val place: String,
    val line: Int,
) {
    val key: String get() = "$type|$place|$line|$version"
}

object ErrorReportsCore {
    const val PLATFORM = "android"
    const val UNKNOWN_PLACE = "outside:unknown"
    const val QUEUE_MAX = 5
    const val DAILY_MAX = 5
    const val KEEP_MS = 7L * 24L * 60L * 60L * 1000L

    private const val LINE_MAX = 999_999
    private const val CLASS_NAME_MAX = 100
    private const val METHOD_NAME_MAX = 60
    private const val FIELD_COUNT = 6
    private val TOOLS = UsageStatsCore.ANDROID_TOOLS + "hub"
    private val VERSION = Regex("^\\d{1,5}\\.\\d{1,5}\\.\\d{1,5}$")
    private val TYPE = Regex("^[A-Za-z_][A-Za-z0-9_$]{0,79}$")
    private val PLACE = Regex("^[A-Za-z0-9_][A-Za-z0-9_$<>-]{0,99}:[A-Za-z0-9_$<>-]{1,60}$")
    internal val PLATFORM_PACKAGES = listOf(
        "java.", "javax.", "android.", "androidx.", "kotlin.", "kotlinx.", "dalvik.", "libcore.", "com.android.",
        "com.google.", "sun.", "jdk.", "org.json.", "org.xmlpull.",
    )
    private val LIBRARIES_IN_THE_APK = listOf("androidx.", "kotlin.", "kotlinx.", "com.google.")
    private const val SYSTEM_CALL_ERROR = "android.system.ErrnoException"

    fun isProgramError(error: Throwable): Boolean =
        !(error is BotError || error is StopRequested || error is InterruptedException ||
            error is IOException && isExpected(error))

    private fun isExpected(error: IOException): Boolean =
        error is SocketException || error is UnknownHostException || error is InterruptedIOException ||
            error is SSLException || error is FileNotFoundException || error.cause?.javaClass?.name == SYSTEM_CALL_ERROR

    fun recordOf(tool: String, version: String, error: Throwable, atMs: Long): ErrorRecord? {
        val trace = error.stackTrace
        val at = trace.indexOfFirst { f -> PLATFORM_PACKAGES.none { f.className.startsWith(it) } }
        val frame = trace.getOrNull(at)
        val place = frame?.let {
            val own = shortName(it.className).take(CLASS_NAME_MAX) + ":" + it.methodName.take(METHOD_NAME_MAX)
            (own + callerSuffix(trace.getOrNull(at + 1), METHOD_NAME_MAX - it.methodName.length)).takeIf(PLACE::matches)
                ?: own.takeIf(PLACE::matches)
        }
        val line = frame?.lineNumber?.takeIf { place != null && it in 1..LINE_MAX } ?: 0
        return ErrorRecord(atMs, tool, version, shortName(error.javaClass.name), place ?: UNKNOWN_PLACE, line)
            .takeIf(::isValid)
    }

    /**
     * `<-class-method-line` of the next frame: R8 moves the same `throw` of many methods into one shared method, which alone
     * says nothing. Android's own frames are left out: their names and lines differ per Android version and would split one error.
     */
    private fun callerSuffix(caller: StackTraceElement?, room: Int): String {
        val inApk = caller != null && (LIBRARIES_IN_THE_APK.any { caller.className.startsWith(it) } ||
            PLATFORM_PACKAGES.none { caller.className.startsWith(it) })
        if (!inApk) return ""
        val method = "-${caller.methodName}-${caller.lineNumber.takeIf { it in 1..LINE_MAX } ?: 0}"
        val classRoom = room - "<-".length - method.length
        return if (classRoom < 1) "" else "<-" + shortName(caller.className).take(classRoom) + method
    }

    private fun shortName(className: String): String = className.substringAfterLast('.')

    private fun isValid(r: ErrorRecord): Boolean =
        r.tool in TOOLS && VERSION.matches(r.version) && TYPE.matches(r.type) && PLACE.matches(r.place) &&
            r.line in 0..LINE_MAX

    fun payloadJson(r: ErrorRecord): String =
        "{\"tool\":\"${r.tool}\",\"platform\":\"$PLATFORM\",\"version\":\"${r.version}\"," +
            "\"type\":\"${r.type}\",\"place\":\"${r.place}\",\"line\":${r.line}}"

    fun encodeQueue(queue: List<ErrorRecord>): String =
        queue.joinToString("\n") { listOf(it.atMs, it.tool, it.version, it.type, it.place, it.line).joinToString("|") }

    fun decodeQueue(text: String?): List<ErrorRecord> = text.orEmpty().lines().mapNotNull(::decodeRecord)

    private fun decodeRecord(text: String): ErrorRecord? {
        val fields = text.split('|')
        if (fields.size != FIELD_COUNT) return null
        val atMs = fields[0].toLongOrNull() ?: return null
        val line = fields[5].toIntOrNull() ?: return null
        return ErrorRecord(atMs, fields[1], fields[2], fields[3], fields[4], line).takeIf(::isValid)
    }

    fun leavesQueue(httpStatus: Int): Boolean = httpStatus == 204 || (httpStatus in 400..499 && httpStatus != 429)
}

interface ErrorStore {
    val enabled: Boolean
    val queue: List<ErrorRecord>
    val countedDay: String?
    val countedKeys: Set<String>

    fun enable()
    fun disableAndClear()
    fun saveRecorded(queue: List<ErrorRecord>, day: String, keys: Set<String>)
    fun saveQueue(queue: List<ErrorRecord>)
}

fun interface ErrorTransport {
    fun post(url: String, jsonBody: String): Int
}

class ErrorReportsClient(
    private val store: ErrorStore,
    private val transport: ErrorTransport,
    private val version: String,
    private val endpointProvider: () -> String,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private val lock = Any()
    private val generation = AtomicLong(0L)
    private var seenDay = ""
    private val seenKeys = HashSet<String>()

    fun isEnabled(): Boolean = store.enabled

    fun setEnabled(enabled: Boolean) = synchronized(lock) {
        generation.incrementAndGet()
        seenKeys.clear()
        if (enabled) store.enable() else store.disableAndClear()
    }

    fun record(tool: String, error: Throwable): Boolean = runCatching {
        if (!store.enabled || endpointProvider().isEmpty()) return@runCatching false
        if (!ErrorReportsCore.isProgramError(error)) return@runCatching false
        val now = nowMs()
        val record = ErrorReportsCore.recordOf(tool, version, error, now) ?: return@runCatching false
        val day = UsageStatsCore.dayVn(now)
        synchronized(lock) {
            if (!store.enabled) return@runCatching false
            if (day != seenDay) {
                seenDay = day
                seenKeys.clear()
            }
            if (!seenKeys.add(record.key)) return@runCatching false
            val counted = if (store.countedDay == day) store.countedKeys else emptySet()
            if (record.key in counted || counted.size >= ErrorReportsCore.DAILY_MAX) return@runCatching false
            val queue = (unexpired(store.queue, now) + record).takeLast(ErrorReportsCore.QUEUE_MAX)
            store.saveRecorded(queue, day, counted + record.key)
        }
        true
    }.getOrDefault(false)

    fun sendQueued() {
        runCatching {
            val url = endpointProvider()
            if (url.isEmpty()) return
            val startedIn = generation.get()
            while (true) {
                val next = nextToSend(startedIn) ?: return
                val status = transport.post(url, ErrorReportsCore.payloadJson(next))
                if (!ErrorReportsCore.leavesQueue(status)) return
                synchronized(lock) {
                    if (generation.get() != startedIn) return
                    store.saveQueue(store.queue - next)
                }
            }
        }
    }

    private fun nextToSend(startedIn: Long): ErrorRecord? = synchronized(lock) {
        if (generation.get() != startedIn || !store.enabled) return null
        val queue = store.queue
        val fresh = unexpired(queue, nowMs())
        if (fresh.size != queue.size) store.saveQueue(fresh)
        fresh.firstOrNull()
    }

    private fun unexpired(queue: List<ErrorRecord>, now: Long): List<ErrorRecord> =
        queue.filter { now - it.atMs <= ErrorReportsCore.KEEP_MS }
}
