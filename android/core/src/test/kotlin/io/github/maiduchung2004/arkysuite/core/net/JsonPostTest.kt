package io.github.maiduchung2004.arkysuite.core.net

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

class JsonPostTest {
    private class Request(val path: String, val method: String, val type: String?, val agent: String?, val body: String)

    private val requests = Collections.synchronizedList(mutableListOf<Request>())
    private val servers = mutableListOf<HttpServer>()

    private fun server(answer: (HttpExchange) -> Unit): String {
        val s = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0).apply {
            createContext("/") { ex ->
                requests.add(Request(ex.requestURI.path, ex.requestMethod, ex.requestHeaders.getFirst("Content-Type"),
                    ex.requestHeaders.getFirst("User-Agent"), ex.requestBody.readBytes().decodeToString()))
                answer(ex)
                ex.close()
            }
            start()
        }
        servers.add(s)
        return "http://127.0.0.1:${s.address.port}/v1/error"
    }

    @AfterTest
    fun stopServers() = servers.forEach { it.stop(0) }

    @Test
    fun postsTheJsonAndReturnsTheStatus() {
        val url = server { it.sendResponseHeaders(204, -1) }
        assertEquals(204, JsonPost.send(url, "{\"a\":1}", "Arkysuite-Android/test"))
        val r = requests.single()
        assertEquals(listOf("/v1/error", "POST", "application/json", "Arkysuite-Android/test", "{\"a\":1}"),
            listOf(r.path, r.method, r.type, r.agent, r.body))
    }

    @Test
    fun redirectsAreNotFollowed() {
        assertFalse(JsonPost.open("http://127.0.0.1:1/v1/error", "Arkysuite-Android/test").instanceFollowRedirects)
        for (status in listOf(301, 302, 303)) {
            requests.clear()
            val url = server {
                it.responseHeaders.add("Location", "/elsewhere")
                it.sendResponseHeaders(if (it.requestURI.path == "/elsewhere") 204 else status, -1)
            }
            assertEquals(status, JsonPost.send(url, "{}", "Arkysuite-Android/test"))
            assertEquals(listOf("/v1/error"), requests.map { it.path })
        }
    }

    @Test
    fun waitsFiveSecondsAtMostPerStep() {
        val conn = JsonPost.open("http://127.0.0.1:1/v1/error", "Arkysuite-Android/test")
        assertEquals(listOf(5_000, 5_000), listOf(conn.connectTimeout, conn.readTimeout))
    }

    @Test
    fun noServerOrASlowOneGivesNoAnswer() {
        val release = CountDownLatch(1)
        val slow = server { release.await(3, TimeUnit.SECONDS) }
        assertEquals(JsonPost.NO_ANSWER, JsonPost.send(slow, "{}", "Arkysuite-Android/test", timeoutMs = 200))
        release.countDown()
        val gone = server { }
        servers.last().stop(0)
        assertEquals(JsonPost.NO_ANSWER, JsonPost.send(gone, "{}", "Arkysuite-Android/test", timeoutMs = 200))
    }
}
