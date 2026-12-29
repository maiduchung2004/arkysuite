package io.github.maiduchung2004.arkysuite.core.feedback

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Failure
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Kind
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackSender.Result
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.io.RandomAccessFile
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class FeedbackCoreTest {
    private val id = "K7P2-9QXD"
    private val token = "ab".repeat(32)
    private val fields = setOf("kind", "summary", "text", "contact", "nickname", "tool", "platform", "version", "details", "has_file")

    private fun report(kind: Kind = Kind.BUG, summary: String = "Stops at the shop", text: String = "It stopped.",
                       contact: String = "", details: String = "App: Arkysuite Android 1.9.0", nickname: String = "") =
        FeedbackCore.Report(kind, summary, text, contact, "secret-shop", "1.9.0", details, nickname)

    private fun parse(json: String) = MiniJson.parse(json) as Map<*, *>

    @Test
    fun bugPayloadHasExactlyTheContractFields() {
        val p = parse(FeedbackCore.payload(report(summary = "  Stops  ", contact = " me@x.y "), hasFile = true))
        assertEquals(fields, p.keys)
        assertEquals("bug", p["kind"])
        assertEquals("Stops", p["summary"])
        assertEquals("me@x.y", p["contact"])
        assertEquals("", p["nickname"])
        assertEquals("secret-shop", p["tool"])
        assertEquals("android", p["platform"])
        assertEquals("1.9.0", p["version"])
        assertEquals(true, p["has_file"])
    }

    @Test
    fun ideaHasNoSummaryAndNoFile() {
        val p = parse(FeedbackCore.payload(report(kind = Kind.IDEA, summary = "left over", text = "More tools"), true))
        assertEquals(fields, p.keys)
        assertEquals("idea", p["kind"])
        assertEquals("", p["summary"])
        assertEquals("More tools", p["text"])
        assertEquals(false, p["has_file"])
    }

    @Test
    fun controlCharactersAndQuotesRoundTrip() {
        val text = "line 1\nline \"2\"\t\\ end\u0001\u2028 Tiếng Việt 🐞"
        val p = parse(FeedbackCore.payload(report(text = text), false))
        assertEquals(text, p["text"])
        assertFalse(FeedbackCore.payload(report(text = "ệ"), false).contains("\\u"), "letters stay raw UTF-8")
    }

    @Test
    fun fieldsAreCutByCodePoints() {
        val p = parse(FeedbackCore.payload(report(summary = "🐞".repeat(130), text = "a".repeat(4100),
            contact = "c".repeat(250), details = "d".repeat(4100)), false))
        val s = p["summary"] as String
        assertEquals(120, s.codePointCount(0, s.length))
        assertEquals(4000, (p["text"] as String).length)
        assertEquals(200, (p["contact"] as String).length)
        assertTrue(FeedbackCore.payload(report(text = "x"), false).toByteArray().size < FeedbackCore.BODY_MAX)
    }

    @Test
    fun bodyFitsIn32KbAndDetailsShortenedFirst() {
        val viText = "ệ".repeat(4000)
        val viDetails = "đ".repeat(4000)
        val fullJson = FeedbackCore.payload(
            report(summary = "t".repeat(120), text = viText, contact = "c".repeat(200), details = viDetails),
            hasFile = true,
        )
        assertTrue(fullJson.toByteArray(Charsets.UTF_8).size <= FeedbackCore.BODY_MAX)
        val full = parse(fullJson)
        assertEquals(viText, full["text"], "4000 Vietnamese chars are sent uncut")
        assertEquals(viDetails, full["details"], "full details are sent uncut")
        val ctrlJson = FeedbackCore.payload(report(text = "\u0001".repeat(4000), details = "\u0001".repeat(4000)), false)
        assertTrue(ctrlJson.toByteArray(Charsets.UTF_8).size <= FeedbackCore.BODY_MAX)
        val p = parse(ctrlJson)
        assertEquals(4000, (p["text"] as String).length, "text stays intact while details are shortened")
        assertTrue((p["details"] as String).length in 1000 until 4000)
    }

    @Test
    fun requiredFields() {
        assertEquals(FeedbackCore.Missing.SUMMARY, FeedbackCore.missing(Kind.BUG, "  ", "text"))
        assertNull(FeedbackCore.missing(Kind.BUG, "x", ""))
        assertEquals(FeedbackCore.Missing.IDEA, FeedbackCore.missing(Kind.IDEA, "x", " \n"))
        assertNull(FeedbackCore.missing(Kind.IDEA, "", "idea"))
    }

    @Test
    fun toolNamesAndDebug() {
        assertEquals("secret-shop", FeedbackCore.toolName("secret_shop"))
        assertEquals("idle-forge", FeedbackCore.toolName("idle_forge"))
        assertEquals("auto-repeat-battle", FeedbackCore.toolName("repeat_battle"))
        assertEquals("draft-helper", FeedbackCore.toolName("draft_helper"))
        assertNull(FeedbackCore.base(debug = true), "debug builds never send")
        assertEquals("https://arkysuite-feedback.maiduchung2004.workers.dev", FeedbackCore.base(debug = false))
        assertEquals("9.4", FeedbackCore.sizeMb(9_400_000))
    }

    @Test
    fun createdAnswer() {
        assertEquals(FeedbackCore.Created(id, token), FeedbackCore.parseCreated("""{"id":"$id","upload":"$token"}""", true))
        assertEquals(FeedbackCore.Created(id, null), FeedbackCore.parseCreated("""{"id":"$id"}""", false))
        assertNull(FeedbackCore.parseCreated("""{"id":"$id"}""", true), "a file follows but no token")
        assertNull(FeedbackCore.parseCreated("""{"id":"K7P2-9QXU"}""", false), "U is not Crockford")
        assertNull(FeedbackCore.parseCreated("""{"id":"$id","upload":"short"}""", true))
        assertNull(FeedbackCore.parseCreated("<html>", false))
    }

    @Test
    fun answersMapToTheErrorTable() {
        assertEquals(Failure.TooMany, FeedbackCore.failureFor(429))
        assertEquals(Failure.Paused, FeedbackCore.failureFor(503))
        assertEquals(Failure.Other(413), FeedbackCore.failureFor(413), "the server's 413 never asks to untick")
        assertEquals(Failure.Other(400), FeedbackCore.failureFor(400))
        assertEquals(Failure.Other(302), FeedbackCore.failureFor(302))
    }

    @Test
    fun errorPromptEligibilityAndDailyMute() {
        val sr = io.github.maiduchung2004.arkysuite.core.bot.StopReason::class
        assertTrue(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.NOT_SHOP))
        assertTrue(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.UNEXPECTED))
        assertFalse(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.USER))
        assertFalse(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.MAX_REFRESHES))
        assertFalse(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.GAME_NOT_ON_TOP))
        assertFalse(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.SCREEN_OFF))
        assertFalse(FeedbackCore.isReportableStop(io.github.maiduchung2004.arkysuite.core.bot.StopReason.A11Y_DISCONNECTED))
        assertTrue(FeedbackCore.shouldPromptError(null, "2026-12-20"))
        assertFalse(FeedbackCore.shouldPromptError("2026-12-20", "2026-12-20"))
        assertTrue(FeedbackCore.shouldPromptError("2026-12-19", "2026-12-20"))
        assertNotNull(sr)
    }

    @Test
    fun labyrinthIsSentUnderItsServiceNameAndALossIsNotAFault() {
        val reason = io.github.maiduchung2004.arkysuite.core.bot.StopReason::valueOf
        assertEquals("auto-labyrinth", FeedbackCore.toolName("labyrinth"))
        for (name in listOf("LABY_DONE", "LABY_LOST_LEFT", "LABY_LOST_TWICE", "LABY_LOST_NO_RETRY")) {
            assertFalse(FeedbackCore.isReportableStop(reason(name)), name)
        }
        for (name in listOf("LABY_NOT_FINISHED", "LABY_ROUTE", "LABY_STUCK", "LABY_NAME", "LABY_ENTRY_TIMEOUT")) {
            assertTrue(FeedbackCore.isReportableStop(reason(name)), name)
        }
    }

    private class Req(val method: String, val path: String, val headers: Map<String, String>, val body: ByteArray)

    private inner class Fake {
        val requests: MutableList<Req> = Collections.synchronizedList(mutableListOf())
        val posts = ArrayDeque<Pair<Int, String>>()
        val puts = ArrayDeque<Int>()
        val lostAnswer = -1
        var hold: CountDownLatch? = null
        val arrived = CountDownLatch(1)
        val server: HttpServer = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0).apply {
            createContext("/") { ex -> handle(ex) }
            start()
        }
        val base get() = "http://127.0.0.1:${server.address.port}"

        private fun handle(ex: HttpExchange) {
            val body = ex.requestBody.readBytes()
            requests.add(Req(ex.requestMethod, ex.requestURI.path,
                ex.requestHeaders.entries.associate { it.key.lowercase() to it.value.first() }, body))
            arrived.countDown()
            hold?.await(10, TimeUnit.SECONDS)
            val (status, text) = synchronized(this) {
                if (ex.requestMethod == "POST") posts.removeFirstOrNull() ?: (500 to "")
                else (puts.removeFirstOrNull() ?: 500) to ""
            }
            if (status == lostAnswer) { ex.close(); return }
            if (status == 302) ex.responseHeaders.add("Location", "$base/elsewhere")
            val bytes = text.toByteArray()
            ex.sendResponseHeaders(status, if (bytes.isEmpty()) -1 else bytes.size.toLong())
            if (bytes.isNotEmpty()) ex.responseBody.use { it.write(bytes) } else ex.close()
        }

        fun stop() = server.stop(0)
    }

    private val fakes = mutableListOf<Fake>()
    private val tmp = mutableListOf<File>()

    private fun fake() = Fake().also { fakes.add(it) }
    private fun sender(f: Fake) = FeedbackSender(f.base, "Arkysuite-Android/test", 2_000, 5_000)
    private fun zip(size: Int = 200_000): File = File.createTempFile("arky-feedback", ".zip").also { f ->
        tmp.add(f)
        f.writeBytes(byteArrayOf(0x50, 0x4b, 3, 4) + ByteArray(size - 4) { (it % 251).toByte() })
    }
    private fun created(file: Boolean) = 201 to (if (file) """{"id":"$id","upload":"$token"}""" else """{"id":"$id"}""")

    @AfterTest
    fun cleanup() {
        fakes.forEach { it.stop() }
        tmp.forEach { it.delete() }
    }

    @Test
    fun textOnlyIsOnePost() {
        val f = fake()
        f.posts.add(created(false))
        assertEquals(Result.Sent(id), sender(f).send(report(), null))
        val r = f.requests.single()
        assertEquals("POST", r.method)
        assertEquals("/v1/feedback", r.path)
        assertEquals("application/json", r.headers["content-type"])
        assertEquals(false, parse(String(r.body, Charsets.UTF_8))["has_file"])
    }

    @Test
    fun fileGoesUpWithTokenAndProgress() {
        val f = fake()
        f.posts.add(created(true))
        f.puts.add(204)
        val z = zip()
        val pcts = mutableListOf<Int>()
        assertEquals(Result.Sent(id), sender(f).send(report(), { z }) { pcts.add(it) })
        assertEquals(listOf("POST", "PUT"), f.requests.map { it.method })
        assertEquals(true, parse(String(f.requests[0].body, Charsets.UTF_8))["has_file"])
        val put = f.requests[1]
        assertEquals("/v1/feedback/$id/file", put.path)
        assertEquals("application/zip", put.headers["content-type"])
        assertEquals("Bearer $token", put.headers["authorization"])
        assertEquals(z.length().toString(), put.headers["content-length"])
        assertTrue(put.body.contentEquals(z.readBytes()))
        assertEquals(0, pcts.first())
        assertEquals(100, pcts.last())
    }

    @Test
    fun ideaNeverSendsTheFile() {
        val f = fake()
        f.posts.add(created(false))
        assertEquals(Result.Sent(id), sender(f).send(report(kind = Kind.IDEA, text = "idea"), { zip() }))
        assertEquals(listOf("POST"), f.requests.map { it.method })
    }

    @Test
    fun postErrors() {
        for ((status, want) in listOf(429 to Failure.TooMany, 503 to Failure.Paused, 413 to Failure.Other(413),
                                      400 to Failure.Other(400), 500 to Failure.Other(500))) {
            val f = fake()
            f.posts.add(status to "")
            assertEquals(Result.Failed(want), sender(f).send(report(), { zip() }), "POST $status")
            assertEquals(1, f.requests.size)
        }
    }

    @Test
    fun redirectIsNotFollowed() {
        val f = fake()
        f.posts.add(302 to "")
        assertEquals(Result.Failed(Failure.Other(302)), sender(f).send(report(), null))
        assertEquals(1, f.requests.size)
    }

    @Test
    fun broken201IsAnError() {
        val f = fake()
        f.posts.add(201 to """{"id":"nope"}""")
        assertEquals(Result.Failed(Failure.Other(201)), sender(f).send(report(), null))
    }

    @Test
    fun retryUploadsOnlyTheFile() {
        val f = fake()
        f.posts.add(created(true))
        f.puts.add(500)
        f.puts.add(204)
        val s = sender(f)
        val z = zip()
        assertEquals(Result.Failed(Failure.Other(500)), s.send(report(), { z }))
        assertTrue(s.fileFixed)
        assertEquals(Result.Sent(id), s.send(report(summary = "changed"), { z }))
        assertEquals(listOf("POST", "PUT", "PUT"), f.requests.map { it.method })
        assertFalse(s.fileFixed)
    }

    @Test
    fun expiredIdStartsAgain() {
        val f = fake()
        f.posts.add(created(true))
        f.posts.add(created(true))
        f.puts.add(500)
        f.puts.add(401)
        f.puts.add(204)
        val s = sender(f)
        val z = zip()
        val first = z.readBytes()
        assertIs<Result.Failed>(s.send(report(), { z }))
        assertEquals(Result.Sent(id), s.send(report(), { zip(1_000) }))
        assertEquals(listOf("POST", "PUT", "PUT", "POST", "PUT"), f.requests.map { it.method })
        assertTrue(f.requests.last().body.contentEquals(first))
    }

    private fun failedUpload(f: Fake, answer: Int, file: File): FeedbackSender {
        f.posts.add(created(true))
        f.puts.add(answer)
        return sender(f).also { assertIs<Result.Failed>(it.send(report(), { file })) }
    }

    @Test
    fun lostAnswerThenOtherChoiceSendsTheSameBytes() {
        for (secondFile in listOf(null, { zip(1_000) }, { error("no space left") })) {
            for (answer in listOf(204, 409)) {
                val f = fake()
                val z = zip()
                val first = z.readBytes()
                val s = failedUpload(f, f.lostAnswer, z)
                f.puts.add(answer)
                assertEquals(Result.Sent(id), s.send(report(), secondFile))
                assertEquals(listOf("POST", "PUT", "PUT"), f.requests.map { it.method })
                assertTrue(f.requests.last().body.contentEquals(first))
            }
        }
    }

    @Test
    fun fileDeletedOrChangedOnDiskStillSendsTheSameBytes() {
        for (change in listOf<(File) -> Unit>({ it.delete() }, { it.writeBytes(ByteArray(10)) })) {
            val f = fake()
            val z = zip()
            val first = z.readBytes()
            val s = failedUpload(f, 500, z)
            change(z)
            f.puts.add(204)
            assertEquals(Result.Sent(id), s.send(report(), { z }))
            assertTrue(f.requests.last().body.contentEquals(first))
        }
    }

    @Test
    fun serverRefusalKeepsTheChoiceFixed() {
        for (status in listOf(413, 415, 429, 500, 503)) {
            val f = fake()
            val s = failedUpload(f, status, zip())
            assertTrue(s.fileFixed, "PUT $status")
            f.puts.add(413)
            assertEquals(Result.Failed(Failure.Other(413)), s.send(report(), null))
            assertEquals(listOf("POST", "PUT", "PUT"), f.requests.map { it.method })
        }
    }

    @Test
    fun expiredIdTwiceKeepsTheSameBytes() {
        val f = fake()
        val z = zip()
        val first = z.readBytes()
        val s = failedUpload(f, 401, z)
        assertTrue(s.fileFixed)
        assertNull(s.accepted)
        f.posts.add(created(true))
        f.puts.add(204)
        assertEquals(Result.Sent(id), s.send(report(), null))
        assertTrue(f.requests.last().body.contentEquals(first))
        assertEquals(true, parse(String(f.requests[2].body, Charsets.UTF_8))["has_file"])
    }

    @Test
    fun ideaDoesNotFinishOrForgetTheAcceptedReport() {
        val f = fake()
        val s = failedUpload(f, 500, zip())
        f.posts.add(201 to """{"id":"AAAA-BBBB"}""")
        assertEquals(Result.Sent("AAAA-BBBB"), s.send(report(kind = Kind.IDEA, text = "idea"), null))
        assertTrue(s.fileFixed)
        f.puts.add(204)
        assertEquals(Result.Sent(id), s.send(report(), null))
        assertEquals(listOf("POST", "PUT", "POST", "PUT"), f.requests.map { it.method })
    }

    @Test
    fun fileErrorStopsBeforeAnythingIsSent() {
        val f = fake()
        val s = sender(f)
        val failed = s.send(report(), { throw IOException("write failed: ENOSPC (No space left on device)") })
        assertEquals(Result.Failed(Failure.FileNotMade("IOException: write failed: ENOSPC (No space left on device)")), failed)
        val gone = zip().also { it.delete() }
        assertIs<Failure.FileNotMade>(assertIs<Result.Failed>(s.send(report(), { gone })).failure)
        assertTrue(f.requests.isEmpty())
        assertFalse(s.fileFixed)
        f.posts.add(created(false))
        assertEquals(Result.Sent(id), s.send(report(), null))
        assertEquals(false, parse(String(f.requests.single().body, Charsets.UTF_8))["has_file"])
    }

    @Test
    fun noRunYetSaysNoFileWentAlong() {
        val f = fake()
        f.posts.add(created(false))
        assertEquals(Result.Sent(id, withoutFile = true), sender(f).send(report(), { null }))
        val sent = parse(String(f.requests.single().body, Charsets.UTF_8))
        assertEquals(false, sent["has_file"])
        assertTrue((sent["details"] as String).endsWith("\nFile: none (no run yet)"))
    }

    @Test
    fun fileErrorTextIsShortAndHasNoFolders() {
        assertEquals("FileNotFoundException: arkysuite_diag_1.zip: open failed: ENOTDIR (Not a directory)",
            FeedbackCore.fileErrorText(FileNotFoundException(
                "/data/user/0/io.github.maiduchung2004.arkysuite/files/diag/share/arkysuite_diag_1.zip: open failed: " +
                    "ENOTDIR (Not a directory)")))
        assertEquals("IOException", FeedbackCore.fileErrorText(IOException()))
        assertEquals(100, FeedbackCore.fileErrorText(IOException("x".repeat(300))).length)
    }

    @Test
    fun acceptedReportResumesOnlyWithTheSameFile() {
        val f = fake()
        val z = zip()
        val first = z.readBytes()
        val accepted = assertNotNull(failedUpload(f, f.lostAnswer, z).accepted)
        val resumed = sender(f)
        assertTrue(resumed.resume(accepted))
        assertTrue(resumed.fileFixed)
        f.puts.add(409)
        assertEquals(Result.Sent(id), resumed.send(report(), null))
        assertTrue(f.requests.last().body.contentEquals(first))
        z.writeBytes(first.copyOf().also { it[100] = 0; it[101] = 0 })
        assertFalse(sender(f).also { assertFalse(it.resume(accepted)) }.fileFixed)
        z.delete()
        assertFalse(sender(f).resume(accepted))
    }

    @Test
    fun zipOverTheLimitIsNotSent() {
        val f = fake()
        val big = File.createTempFile("arky-feedback-big", ".zip").also { tmp.add(it) }
        RandomAccessFile(big, "rw").use { it.setLength(FeedbackCore.FILE_MAX + 1) }
        assertEquals(Result.Failed(Failure.TooBig(FeedbackCore.FILE_MAX + 1)), sender(f).send(report(), { big }))
        assertTrue(f.requests.isEmpty())
    }

    @Test
    fun noServerIsNoConnection() {
        val port = ServerSocket(0).use { it.localPort }
        val s = FeedbackSender("http://127.0.0.1:$port", "Arkysuite-Android/test", 2_000, 2_000)
        assertEquals(Result.Failed(Failure.NoConnection), s.send(report(), null))
    }

    @Test
    fun cancelStopsAWaitingSend() {
        val f = fake()
        f.hold = CountDownLatch(1)
        f.posts.add(created(false))
        val s = sender(f)
        var result: Result? = null
        val t = Thread { result = s.send(report(), null) }.apply { start() }
        assertTrue(f.arrived.await(5, TimeUnit.SECONDS))
        s.cancel()
        t.join(5_000)
        f.hold?.countDown()
        assertFalse(t.isAlive)
        assertNotNull(result)
        assertEquals(Result.Cancelled, result)
    }
}
