package io.github.maiduchung2004.arkysuite.core.draft

import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

sealed class PictureAnswer {
    class Body(val bytes: ByteArray) : PictureAnswer()
    class Refused(val status: Int, val retryAfter: String?) : PictureAnswer()
    object None : PictureAnswer()
}

class DownloadStop {
    private var abort: (() -> Unit)? = null

    @Volatile
    var requested = false
        private set

    fun request() {
        val running = synchronized(this) {
            requested = true
            abort
        } ?: return
        thread(isDaemon = true, name = "stop-hero-pictures") {
            try {
                running()
            } catch (_: Exception) {
                return@thread
            }
        }
    }

    fun <T> watch(abort: () -> Unit, work: () -> T): T {
        synchronized(this) {
            throwIfRequested()
            this.abort = abort
        }
        try {
            return work()
        } finally {
            synchronized(this) { this.abort = null }
        }
    }

    fun throwIfRequested() {
        if (requested) throw IOException("stopped")
    }
}

fun interface HeroPictureTransport {
    fun get(path: String, maxBytes: Int, stop: DownloadStop): PictureAnswer

    /** Why the last answer was [PictureAnswer.None]. */
    val problem: String? get() = null
}

class HttpHeroPictureTransport internal constructor(
    private val base: String,
    private val connectTimeoutMs: Int = CONNECT_TIMEOUT_MS,
    private val readTimeoutMs: Int = READ_TIMEOUT_MS,
) : HeroPictureTransport {
    constructor() : this(BASE)

    @Volatile
    override var problem: String? = null
        private set

    override fun get(path: String, maxBytes: Int, stop: DownloadStop): PictureAnswer {
        problem = null
        val connection = open(path)
        return try {
            stop.watch(connection::disconnect) {
                connection.connect()
                stop.throwIfRequested()
                when (val status = connection.responseCode) {
                    HttpURLConnection.HTTP_OK -> body(connection, maxBytes)
                    NOT_HTTP -> throw IOException("not an HTTP answer")
                    else -> {
                        connection.errorStream?.let { readAtMost(it, connection, REFUSAL_MAX_BYTES) }
                        PictureAnswer.Refused(status, connection.getHeaderField("Retry-After"))
                    }
                }
            }
        } catch (e: Exception) {
            connection.disconnect()
            problem = "${e.javaClass.simpleName}: ${e.message}"
            PictureAnswer.None
        }
    }

    internal fun open(path: String): HttpURLConnection = (URL(base + path).openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        instanceFollowRedirects = false
        useCaches = false
        connectTimeout = connectTimeoutMs
        readTimeout = readTimeoutMs
        setRequestProperty("User-Agent", USER_AGENT)
        setRequestProperty("Accept", "image/png")
        setRequestProperty("Accept-Encoding", "identity")
    }

    private fun body(connection: HttpURLConnection, maxBytes: Int): PictureAnswer {
        val bytes = readAtMost(connection.inputStream, connection, maxBytes)
        if (bytes.size < maxBytes && bytes.size < connection.contentLengthLong) throw IOException("the connection was lost")
        return PictureAnswer.Body(bytes)
    }

    private fun readAtMost(stream: InputStream, connection: HttpURLConnection, maxBytes: Int): ByteArray {
        val buffer = ByteArray(maxBytes)
        var size = 0
        while (size < maxBytes) {
            val count = stream.read(buffer, size, maxBytes - size)
            if (count < 0) {
                stream.close()
                return buffer.copyOf(size)
            }
            size += count
        }
        connection.disconnect()
        return buffer
    }

    companion object {
        const val BASE = "https://raw.githubusercontent.com"
        const val USER_AGENT = "Arkysuite"
        const val CONNECT_TIMEOUT_MS = 15_000
        const val READ_TIMEOUT_MS = 30_000
        private const val NOT_HTTP = -1
        private const val REFUSAL_MAX_BYTES = 64 * 1024
    }
}
