package io.github.maiduchung2004.arkysuite.core.net

import java.net.HttpURLConnection
import java.net.URL

object JsonPost {
    const val NO_ANSWER = -1
    private const val TIMEOUT_MS = 5_000

    fun send(url: String, jsonBody: String, userAgent: String, timeoutMs: Int = TIMEOUT_MS): Int = try {
        val conn = open(url, userAgent, timeoutMs)
        try {
            val bytes = jsonBody.toByteArray(Charsets.UTF_8)
            conn.setFixedLengthStreamingMode(bytes.size)
            conn.outputStream.use { it.write(bytes) }
            conn.responseCode
        } finally {
            conn.disconnect()
        }
    } catch (_: Exception) {
        NO_ANSWER
    }

    internal fun open(url: String, userAgent: String, timeoutMs: Int = TIMEOUT_MS): HttpURLConnection =
        (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            instanceFollowRedirects = false
            useCaches = false
            connectTimeout = timeoutMs
            readTimeout = timeoutMs
            setRequestProperty("Content-Type", "application/json")
            setRequestProperty("User-Agent", userAgent)
        }
}
