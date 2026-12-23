package io.github.maiduchung2004.arkysuite.core.notice

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.time.Instant
import java.util.Collections
import java.util.concurrent.Executors
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class NoticesTest {
    private val now = Instant.parse("2026-12-23T12:00:00Z").toEpochMilli()

    private fun json(
        id: String = "\"K7P2-9QXD\"",
        rev: String = "1",
        level: String = "\"warning\"",
        tools: String = "[\"secret-shop\"]",
        targets: String = "{\"android\":{\"from\":\"\",\"fixed_in\":\"\"}}",
        title: String = "{\"vi\":\"Tiêu đề\",\"en\":\"Title\"}",
        text: String = "{\"vi\":\"Nội dung\",\"en\":\"Text\"}",
        updated: String = "\"2026-12-23T03:00:00.000Z\"",
        ends: String = "\"2027-01-06T03:00:00.000Z\"",
        extra: String = "",
    ) = "{\"id\":$id,\"rev\":$rev,\"level\":$level,\"tools\":$tools,\"targets\":$targets,\"title\":$title,\"text\":$text," +
        "\"updated_at\":$updated,\"ends_at\":$ends$extra}"

    private fun body(vararg notices: String, v: String = "1") = "{\"v\":$v,\"notices\":[${notices.joinToString(",")}]}"

    private fun range(from: String, fixedIn: String) = "{\"android\":{\"from\":\"$from\",\"fixed_in\":\"$fixedIn\"}}"

    private fun shown(vararg notices: String, tool: String = "secret-shop", version: String = "1.9.0",
                      hidden: Set<String> = emptySet(), at: Long = now) =
        Notices.pick(assertNotNull(Notices.parse(body(*notices))), tool, version, hidden, at)

    @Test
    fun readsEveryFieldOfTheContract() {
        val n = Notices.parse(body(json(rev = "3", targets = range("1.8.0", "1.9.2"))))!!.single()
        assertEquals("K7P2-9QXD:3", n.key)
        assertTrue(n.warning)
        assertEquals(listOf("secret-shop"), n.tools)
        assertEquals(Notice.VersionRange("1.8.0", "1.9.2"), n.versions)
        assertEquals("Tiêu đề", n.title.inLanguage("vi"))
        assertEquals("Title", n.title.inLanguage("en"))
        assertEquals("Text", n.text.inLanguage("ja"))
        assertEquals(Instant.parse("2027-01-06T03:00:00Z").toEpochMilli(), n.endsAt)
    }

    @Test
    fun emptyListIsValidAndAWrongEnvelopeIsNot() {
        assertEquals(emptyList(), Notices.parse(body()))
        val deep = "[".repeat(60_000)
        for (bad in listOf("", "null", "[]", "<html>", "{\"v\":1", "{\"v\":1}", "{\"notices\":[]}", body(v = "2"), body(v = "1.0"),
                           body(v = "\"1\""), "{\"v\":1,\"notices\":{}}", deep, body(deep), "{\"v\":1,\"notices\":[{\"id\":\"\\u12")) {
            assertNull(Notices.parse(bad), bad.take(60))
        }
    }

    @Test
    fun oneMalformedNoticeIsSkippedAndTheOthersStay() {
        val good = json(id = "\"GGGG-0001\"")
        val broken = listOf(
            "null", "7", "\"text\"", "[]", "{}",
            json(id = "null"), json(id = "7"), json(id = "\"K7P2-9QXD:1\""), json(id = "\"k7p2-9qxd\""),
            json(rev = "0"), json(rev = "-1"), json(rev = "1.5"), json(rev = "\"1\""), json(rev = "99999999999999999999"),
            json(level = "\"urgent\""), json(level = "1"),
            json(tools = "[]"), json(tools = "\"hub\""), json(tools = "[1,null]"),
            json(targets = "{}"), json(targets = "[]"), json(targets = "{\"android\":7}"), json(targets = "{\"android\":{}}"),
            json(targets = "{\"android\":{\"from\":\"\"}}"), json(targets = "{\"android\":{\"from\":1,\"fixed_in\":\"\"}}"),
            json(targets = range("1.9", "")), json(targets = range("v1.9.0", "")), json(targets = range("", "1.9.0-beta")),
            json(targets = range("", "999999.0.0")), json(targets = range("", "١.٢.٣")),
            json(title = "\"Title\""), json(title = "{\"en\":\"Title\"}"), json(title = "{\"vi\":\" \",\"en\":\"Title\"}"),
            json(title = "{\"vi\":\"${"a".repeat(61)}\",\"en\":\"Title\"}"), json(title = "{\"vi\":\"a\\nb\",\"en\":\"Title\"}"),
            json(text = "{\"vi\":\"Nội dung\",\"en\":7}"), json(text = "{\"vi\":\"Nội dung\",\"en\":\"${"a".repeat(401)}\"}"),
            json(updated = "null"), json(updated = "1766458800000"), json(updated = "\"yesterday\""),
            json(ends = "null"), json(ends = "\"2027-01-06\""), json(ends = "\"2027-02-31T03:00:00.000Z\""),
            json(ends = "\"+999999999-01-01T00:00:00Z\""),
        )
        for (bad in broken) assertEquals(listOf("GGGG-0001"), Notices.parse(body(bad, good))?.map { it.id }, bad)
    }

    @Test
    fun lengthsCountCharactersNotUtf16Units() {
        assertNotNull(shown(json(title = "{\"vi\":\"${"😀".repeat(60)}\",\"en\":\"T\"}", text = "{\"vi\":\"${"😀".repeat(400)}\",\"en\":\"T\"}")))
        assertNull(shown(json(title = "{\"vi\":\"${"😀".repeat(61)}\",\"en\":\"T\"}")))
    }

    @Test
    fun unknownFieldsToolsAndPlatformsDoNotBreakAnOldApp() {
        val n = shown(json(extra = ",\"link\":{\"url\":\"https://x.y\"}", tools = "[\"new-tool\",\"secret-shop\"]",
            targets = "{\"web\":{\"beta\":true},\"pc\":7,\"android\":{\"from\":\"\",\"fixed_in\":\"\",\"abi\":\"x\"}}"))
        assertEquals("K7P2-9QXD", n?.id)
    }

    @Test
    fun atMostFiveNoticesAreKept() {
        val many = Array(9) { json(id = "\"AAAA-000$it\"") }
        assertEquals(5, Notices.parse(body(*many))?.size)
    }

    @Test
    fun onlyAndroidNoticesForTheOpenToolOrTheWholeAppAreShown() {
        assertNull(shown(json(targets = "{\"pc\":{\"from\":\"\",\"fixed_in\":\"\"},\"ios\":{\"from\":\"\",\"fixed_in\":\"\"}}")))
        assertNull(shown(json(), tool = "idle-forge"))
        assertNotNull(shown(json(tools = "[\"hub\"]"), tool = "idle-forge"))
        assertNotNull(shown(json(tools = "[\"auto-repeat-battle\",\"idle-forge\"]"), tool = "idle-forge"))
    }

    @Test
    fun versionMustBeFromTheFirstAndBeforeTheFixedOne() {
        fun fits(from: String, fixedIn: String, version: String) = shown(json(targets = range(from, fixedIn)), version = version) != null
        assertTrue(fits("", "", "1.9.0"))
        assertTrue(fits("1.9.0", "", "1.9.0"))
        assertFalse(fits("1.9.1", "", "1.9.0"))
        assertFalse(fits("", "1.9.0", "1.9.0"))
        assertTrue(fits("", "1.10.0", "1.9.9"))
        assertTrue(fits("1.9.0", "1.10.0", "1.9.12"))
        assertFalse(fits("1.10.0", "", "1.9.12"))
        assertFalse(fits("", "", "unknown"))
    }

    @Test
    fun warningThenNewestThenIdDecideWhichOneIsShown() {
        val oldWarning = json(id = "\"AAAA-0003\"", updated = "\"2026-12-01T00:00:00.000Z\"")
        val info = json(id = "\"AAAA-0001\"", level = "\"info\"")
        val laterInfo = json(id = "\"AAAA-0002\"", level = "\"info\"", updated = "\"2026-12-23T04:00:00.000Z\"")
        val sameTimeInfo = json(id = "\"AAAA-0000\"", level = "\"info\"")
        assertEquals("AAAA-0003", shown(info, laterInfo, oldWarning)?.id)
        assertEquals("AAAA-0002", shown(info, laterInfo, sameTimeInfo)?.id)
        assertEquals("AAAA-0000", shown(info, sameTimeInfo)?.id)
        assertEquals("AAAA-0002", shown(info, laterInfo, oldWarning, hidden = setOf("AAAA-0003:1"))?.id)
    }

    @Test
    fun endedNoticeDisappearsAtItsTime() {
        val ends = Instant.parse("2027-01-06T03:00:00Z").toEpochMilli()
        assertNotNull(shown(json(), at = ends - 1))
        assertNull(shown(json(), at = ends))
    }

    @Test
    fun hiddenNoticeComesBackWhenItsTextChanges() {
        val hidden = setOf("K7P2-9QXD:1")
        assertNull(shown(json(), hidden = hidden))
        assertEquals("K7P2-9QXD:2", shown(json(rev = "2"), hidden = hidden)?.key)
    }

    @Test
    fun hiddenPairsAreForgottenOnceTheNoticeIsGone() {
        val list = Notices.parse(body(json(rev = "2")))!!
        assertEquals(setOf("K7P2-9QXD:1"), Notices.stillListed(setOf("K7P2-9QXD:1", "AAAA-0001:1", "broken"), list))
        assertEquals(emptySet(), Notices.stillListed(setOf("K7P2-9QXD:1"), emptyList()))
    }

    @Test
    fun fetchWaitsAnHourAndIgnoresATimeInTheFuture() {
        assertTrue(Notices.isFetchDue(0, now))
        assertFalse(Notices.isFetchDue(now, now))
        assertFalse(Notices.isFetchDue(now - 3_599_999, now))
        assertTrue(Notices.isFetchDue(now - 3_600_000, now))
        assertTrue(Notices.isFetchDue(now + 1, now))
    }

    @Test
    fun nextFetchComesAnHourAfterAFailureAndSixHoursAfterASuccess() {
        val hour = 3_600_000L
        assertEquals(hour, Notices.nextFetchIn(now, succeeded = false, now = now))
        assertEquals(6 * hour, Notices.nextFetchIn(now, succeeded = true, now = now))
        assertEquals(hour / 6, Notices.nextFetchIn(now - hour * 5 / 6, succeeded = false, now = now))
        assertEquals(5 * hour, Notices.nextFetchIn(now - hour, succeeded = true, now = now))
        for (succeeded in listOf(false, true)) {
            assertEquals(0, Notices.nextFetchIn(0, succeeded, now))
            assertEquals(0, Notices.nextFetchIn(now + 1, succeeded, now))
            assertTrue(Notices.isFetchDue(now, now + Notices.nextFetchIn(now, succeeded, now)))
        }
    }

    private val threads = Executors.newCachedThreadPool()
    private val requests: MutableList<HttpExchange> = Collections.synchronizedList(mutableListOf())
    private val servers = mutableListOf<HttpServer>()

    private fun server(answer: (HttpExchange) -> Unit): String {
        val s = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0).apply {
            executor = threads
            createContext("/") { ex ->
                requests.add(ex)
                runCatching { answer(ex) }
                ex.close()
            }
            start()
        }
        servers.add(s)
        return "http://127.0.0.1:${s.address.port}"
    }

    private fun HttpExchange.reply(status: Int, bytes: ByteArray) {
        sendResponseHeaders(status, if (bytes.isEmpty()) -1 else bytes.size.toLong())
        if (bytes.isNotEmpty()) responseBody.write(bytes)
    }

    @AfterTest
    fun stopServers() {
        servers.forEach { it.stop(0) }
        threads.shutdownNow()
    }

    @Test
    fun fetchAsksForTheListWithNothingAboutTheUser() {
        val text = body(json())
        val base = server { it.reply(200, text.toByteArray()) }
        assertEquals(text, Notices.fetch(base, "Arkysuite-Android/1.9.0"))
        val r = requests.single()
        assertEquals("GET", r.requestMethod)
        assertEquals("/v1/notices", r.requestURI.toString())
        val expected = setOf("user-agent", "accept", "host", "connection", "cache-control", "pragma")
        assertEquals(emptySet(), r.requestHeaders.keys.map { it.lowercase() }.toSet() - expected)
        assertEquals("Arkysuite-Android/1.9.0", r.requestHeaders.getFirst("User-Agent"))
    }

    @Test
    fun otherAnswersKeepTheOldList() {
        for (status in listOf(204, 304, 404, 429, 500, 503)) {
            val base = server { it.reply(status, ByteArray(0)) }
            assertNull(Notices.fetch(base, "test"), "HTTP $status")
        }
    }

    @Test
    fun redirectIsNotFollowed() {
        for (status in listOf(301, 302, 307, 308)) {
            requests.clear()
            val base = server { ex ->
                if (ex.requestURI.path == "/other") ex.reply(200, body().toByteArray())
                else {
                    ex.responseHeaders.add("Location", "/other")
                    ex.reply(status, ByteArray(0))
                }
            }
            assertNull(Notices.fetch(base, "test"), "HTTP $status")
            assertEquals(listOf("/v1/notices"), requests.map { it.requestURI.path }, "HTTP $status")
        }
    }

    @Test
    fun answerOver64KbIsRefusedWhole() {
        fun padded(size: Int) = body().let { it + " ".repeat(size - it.length) }.toByteArray()
        val full = server { it.reply(200, padded(64 * 1024)) }
        assertEquals(emptyList(), Notices.parse(assertNotNull(Notices.fetch(full, "test"))))
        val over = server { it.reply(200, padded(64 * 1024 + 1)) }
        assertNull(Notices.fetch(over, "test"))
        val endless = server { ex ->
            ex.sendResponseHeaders(200, 0)
            repeat(10_000) { ex.responseBody.write(ByteArray(8192)) }
        }
        assertNull(Notices.fetch(endless, "test"))
    }

    @Test
    fun slowAnswerAndNoServerEndQuietly() {
        val drip = server { ex ->
            ex.sendResponseHeaders(200, 0)
            repeat(200) {
                ex.responseBody.write(' '.code)
                ex.responseBody.flush()
                Thread.sleep(50)
            }
        }
        val start = System.nanoTime()
        assertNull(Notices.fetch(drip, "test", timeoutMs = 400))
        assertTrue((System.nanoTime() - start) / 1_000_000 < 4_000, "the time limit does not cover the whole answer")
        val free = ServerSocket(0).use { it.localPort }
        assertNull(Notices.fetch("http://127.0.0.1:$free", "test", timeoutMs = 400))
    }
}
