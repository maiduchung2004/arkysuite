package io.github.maiduchung2004.arkysuite.core.draft

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import io.github.maiduchung2004.arkysuite.core.bot.Clock
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.InetSocketAddress
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.imageio.ImageIO
import org.junit.Rule
import org.junit.rules.TemporaryFolder
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class HeroPicturesTest {
    private class Request(val name: String, val path: String, val method: String, val port: Int, val headers: Map<String, String>)

    private class Answer(val status: Int = 200, val body: ByteArray = ByteArray(0), val headers: Map<String, String> = emptyMap())

    private class FakeClock(var now: Long = NOON) : Clock, Sleeper {
        val pauses = mutableListOf<Long>()
        override fun nowMs(): Long = error("only the time of day outlives a restart")
        override fun wallMs(): Long = now
        override fun sleep(ms: Long) {
            pauses += ms
            now += ms
        }
    }

    @get:Rule val temporary = TemporaryFolder()

    private val requests: MutableList<Request> = Collections.synchronizedList(mutableListOf())
    private val source = ConcurrentHashMap<String, ByteArray>()
    private val answers = ConcurrentHashMap<String, (HttpExchange, Int) -> Answer?>()
    private val pool = Executors.newCachedThreadPool()
    private val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0).apply {
        executor = pool
        createContext("/", ::serve)
        start()
    }
    private val base = "http://127.0.0.1:${server.address.port}"
    private val root: File by lazy { File(temporary.root, "draft") }
    private val clock = FakeClock()

    @AfterTest
    fun stopServer() {
        server.stop(0)
        pool.shutdownNow()
    }

    private fun serve(exchange: HttpExchange) {
        val path = exchange.requestURI.toString()
        val name = path.substringAfterLast('/')
        val headers = exchange.requestHeaders.entries.associate { it.key.lowercase() to it.value.joinToString() }
        requests += Request(name, path, exchange.requestMethod, exchange.remoteAddress.port, headers)
        val special = answers[name]
        val answer = if (special == null) source[name]?.let { Answer(body = it) } ?: Answer(404, NOT_FOUND)
            else special(exchange, requests.count { it.name == name })
        if (answer != null) {
            answer.headers.forEach { (key, value) -> exchange.responseHeaders.add(key, value) }
            exchange.sendResponseHeaders(answer.status, if (answer.body.isEmpty()) -1L else answer.body.size.toLong())
            if (answer.body.isNotEmpty()) exchange.responseBody.write(answer.body)
        }
        exchange.close()
    }

    private fun listOfSource(names: Collection<String> = source.keys, commit: String = COMMIT): HeroPictureList {
        val files = names.sorted().map { HeroPicture(it, source.getValue(it).size, HeroPictureList.sha256Of(source.getValue(it))) }
        return HeroPictureList(commit, files, HeroPictureList.sha256Of((commit + files).toByteArray()))
    }

    private fun offer(vararg names: String): HeroPictureList {
        names.forEach { source[it] = png(it.hashCode()) }
        return listOfSource()
    }

    private fun app(
        list: HeroPictureList,
        folder: HeroPictureFolder = DiskHeroPictureFolder(root),
        transport: HeroPictureTransport = HttpHeroPictureTransport(base, 2_000, 2_000),
    ) = HeroPictures(list, folder, transport, clock, clock) { ImageIO.read(it.inputStream()) != null }

    private fun HeroPictures.run(stop: DownloadStop = DownloadStop()) = download(stop)

    private fun asked(): List<String> = synchronized(requests) { requests.map { it.name } }

    private fun stored(): List<String> = File(root, "pictures").list()?.sorted().orEmpty()

    @Test fun downloadsTheListInOrderOverOneConnection() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s01_l.png", "c1002_s.png")
        val pictures = app(list)
        assertEquals(HeroPictureState.NONE, pictures.check().state)
        assertEquals(list.files, pictures.check().toDownload)
        val progress = mutableListOf<Pair<Int, Int>>()

        assertEquals(DownloadEnd.DONE, pictures.download(DownloadStop()) { have, total -> progress += have to total })

        assertEquals(list.files.map { it.name }, asked())
        assertEquals((0..5).map { it to 5 }, progress)
        assertEquals(1, requests.map { it.port }.distinct().size)
        assertEquals(List(4) { HeroPictures.PAUSE_MS }, clock.pauses)
        assertEquals(list.files.map { it.name }.sorted(), stored())
        for (picture in list.files) assertTrue(source.getValue(picture.name).contentEquals(File(root, "pictures/${picture.name}").readBytes()))
        val stock = pictures.stock!!
        assertEquals(HeroPictureState.READY, stock.state)
        assertTrue(stock.canStart)
        assertEquals(list.files to list.bytes, stock.present to stock.presentBytes)
    }

    @Test fun aRequestSaysNothingAboutTheUser() {
        app(offer("c1001_l.png", "c1001_s.png")).run()
        for (request in requests) {
            assertEquals("/CeciliaBot/E7Assets-Temp/$COMMIT/assets/face/${request.name}", request.path)
            assertEquals("GET", request.method)
            assertEquals("Arkysuite", request.headers["user-agent"])
            assertEquals(emptySet(), request.headers.keys - HEADERS)
        }
    }

    @Test fun theAppAsksGitHubOnlyOverHttps() {
        val connection = HttpHeroPictureTransport().open(HeroPictures.pathOf(COMMIT, "c1001_s01_l.png"))
        assertEquals("https://raw.githubusercontent.com/CeciliaBot/E7Assets-Temp/$COMMIT/assets/face/c1001_s01_l.png", connection.url.toString())
        assertEquals(listOf(15_000, 30_000), listOf(connection.connectTimeout, connection.readTimeout))
        assertFalse(connection.instanceFollowRedirects)
    }

    @Test fun continuesAfterAStopAndARestart() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png")
        val stop = DownloadStop()
        val first = app(list)
        assertEquals(DownloadEnd.STOPPED, first.download(stop) { have, _ -> if (have == 2) stop.request() })
        assertEquals(HeroPictureState.PARTIAL, first.stock!!.state)
        assertFalse(first.stock!!.canStart)

        val restarted = app(list)
        assertEquals(listOf("c1002_l.png", "c1002_s.png"), restarted.check().toDownload.map { it.name })
        assertEquals(DownloadEnd.DONE, restarted.run())
        assertEquals(list.files.map { it.name }, asked())
    }

    @Test fun aStopBeforeTheStartSendsNothing() {
        val stop = DownloadStop().apply { request() }
        assertEquals(DownloadEnd.STOPPED, app(offer("c1001_l.png", "c1001_s.png")).run(stop))
        assertEquals(emptyList(), asked())
    }

    @Test fun aStopEndsARequestWithoutAnAnswer() = stopsWhileWaiting(answerStarted = false)

    @Test fun aStopKeepsNothingOfAHalfReadPicture() = stopsWhileWaiting(answerStarted = true)

    private fun stopsWhileWaiting(answerStarted: Boolean) {
        val list = offer("c1001_l.png", "c1001_s.png")
        val waiting = CountDownLatch(1)
        val release = CountDownLatch(1)
        answers["c1001_s.png"] = { exchange, _ ->
            if (answerStarted) {
                exchange.sendResponseHeaders(200, PNG_BYTES.toLong())
                exchange.responseBody.write(ByteArray(PNG_BYTES / 2))
                exchange.responseBody.flush()
            }
            waiting.countDown()
            release.await(60, TimeUnit.SECONDS)
            null
        }
        val readTimeoutMs = if (answerStarted) 1_500 else 15_000
        val pictures = app(list, transport = HttpHeroPictureTransport(base, 15_000, readTimeoutMs))
        val stop = DownloadStop()
        var end: DownloadEnd? = null
        val thread = Thread { end = pictures.run(stop) }.apply { start() }
        assertTrue(waiting.await(20, TimeUnit.SECONDS), "the second picture was never asked for")
        val asked = System.nanoTime()
        stop.request()
        assertTrue(System.nanoTime() - asked < 1_000_000_000L, "Stop must not wait for the network")
        thread.join(if (answerStarted) 20_000 else 5_000)
        release.countDown()
        assertFalse(thread.isAlive, "the download went on after Stop")
        assertEquals(DownloadEnd.STOPPED, end)
        assertEquals(listOf("c1001_l.png"), stored())
    }

    @Test fun aFileThatFailsItsCheckIsTriedAgainAfterAllOthers() {
        val good = offer("c1001_l.png", "c1001_s.png", "c1002_l.png")
        val right = source.getValue("c1001_l.png")
        val wrongContent = right.copyOf().also { it[it.size - 1] = (it.last() + 1).toByte() }
        for (wrong in listOf(right.copyOf(right.size - 1), right + 0, right + ByteArray(300_000), wrongContent)) {
            root.deleteRecursively()
            requests.clear()
            answers["c1001_l.png"] = { _, time -> Answer(body = if (time == 1) wrong else right) }
            val pictures = app(good)
            assertEquals(DownloadEnd.DONE, pictures.run())
            assertEquals(listOf("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1001_l.png"), asked())
            assertEquals(HeroPictureState.READY, pictures.stock!!.state)
            assertEquals(good.files.map { it.name }.sorted(), stored())
        }
    }

    @Test fun aFileThatCanNeverPassDoesNotStopTheTool() {
        val list = offer("c1001_l.png", "c1001_s01_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png", "c1003_l.png", "c1003_s.png")
        val noPicture = "no picture".toByteArray()
        source["c1003_s.png"] = noPicture
        val files = list.files.map { if (it.name == "c1003_s.png") HeroPicture(it.name, noPicture.size, HeroPictureList.sha256Of(noPicture)) else it }
        val withText = HeroPictureList(COMMIT, files, list.sha256)
        answers["c1001_s01_l.png"] = { _, _ -> Answer(404, NOT_FOUND) }
        answers["c1001_s.png"] = { _, _ -> Answer(body = png(5)) }

        val pictures = app(withText)
        assertEquals(DownloadEnd.DONE, pictures.run())
        assertEquals(files.map { it.name } + listOf("c1001_s.png", "c1001_s01_l.png", "c1003_s.png"), asked())
        requests.clear()
        for (seen in listOf(pictures, app(withText))) {
            val stock = seen.check()
            assertEquals(HeroPictureState.READY_WITH_GAPS, stock.state)
            assertTrue(stock.canStart)
            assertEquals(4 to 2, stock.present.size to stock.heroesWithGaps)
            assertEquals(DownloadEnd.DONE, seen.run())
        }
        assertEquals(emptyList(), asked())
    }

    @Test fun otherServerErrorsCanBeTriedAgain() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png")
        answers["c1001_l.png"] = { _, _ -> Answer(500, NOT_FOUND) }
        answers["c1002_l.png"] = { _, time -> Answer(if (time == 1) 503 else 404, NOT_FOUND) }
        val pictures = app(list)
        assertEquals(DownloadEnd.FAILED, pictures.run())
        assertEquals(HeroPictureState.PARTIAL, pictures.stock!!.state)
        assertEquals(listOf("c1001_l.png", "c1002_l.png"), pictures.stock!!.toDownload.map { it.name })
        assertEquals(6, requests.size)
        assertEquals(1, requests.map { it.port }.distinct().size)

        answers.clear()
        assertEquals(DownloadEnd.DONE, pictures.run())
        assertEquals(listOf("c1001_l.png", "c1002_l.png"), asked().drop(6))
        assertEquals(HeroPictureState.READY, pictures.stock!!.state)
    }

    @Test fun redirectsAreNotFollowed() {
        val list = offer("c1001_l.png", "c1001_s.png")
        answers["c1001_l.png"] = { _, _ -> Answer(302, headers = mapOf("Location" to "/elsewhere")) }
        assertEquals(DownloadEnd.FAILED, app(list).run())
        assertEquals(listOf("c1001_l.png", "c1001_s.png", "c1001_l.png"), asked())
    }

    @Test fun aSourceThatIsGoneDoesNotStartTheTool() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png")
        for (name in listOf("c1001_s.png", "c1002_s.png")) answers[name] = { _, _ -> Answer(404, NOT_FOUND) }
        assertEquals(DownloadEnd.DONE, app(list).run())
        val restarted = app(list)
        val gone = restarted.check()
        assertEquals(HeroPictureState.GONE, gone.state)
        assertFalse(gone.canStart)
        assertEquals(listOf("c1001_s.png", "c1002_s.png"), gone.toDownload.map { it.name })

        answers.clear()
        val stop = DownloadStop()
        assertEquals(DownloadEnd.STOPPED, restarted.download(stop) { have, _ -> if (have == 3) stop.request() })
        for (seen in listOf(restarted, app(list))) assertEquals(HeroPictureState.PARTIAL, seen.check().state)
        assertEquals(DownloadEnd.DONE, restarted.run())
        assertEquals(HeroPictureState.READY, restarted.stock!!.state)
    }

    @Test fun aSourceThatRefusesTheFirstTwentyFilesIsNotAskedForTheRest() {
        val names = (1001..1030).flatMap { listOf("c${it}_l.png", "c${it}_s.png") }.toTypedArray()
        val list = offer(*names)
        source.clear()
        val pictures = app(list)
        assertEquals(DownloadEnd.DONE, pictures.run())
        assertEquals(HeroPictures.GONE_AFTER, requests.size)
        assertEquals(HeroPictureState.GONE, app(list).check().state)
    }

    @Test fun aSourceThatVanishesLaterKeepsThePicturesAndStops() {
        val names = (1001..1030).flatMap { listOf("c${it}_l.png", "c${it}_s.png") }.toTypedArray()
        val list = offer(*names)
        val stop = DownloadStop()
        val pictures = app(list)
        assertEquals(DownloadEnd.STOPPED, pictures.download(stop) { have, _ -> if (have == 10) stop.request() })
        source.clear()
        requests.clear()
        assertEquals(DownloadEnd.FAILED, pictures.run())
        assertEquals(HeroPictures.GONE_AFTER, requests.size)
        assertEquals(HeroPictureState.PARTIAL, pictures.check().state)
        assertEquals(50, pictures.check().toDownload.size)
    }

    @Test fun anAppKilledWhileTryingAGoneSourceAgainIsNotReady() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png")
        for (name in source.keys) answers[name] = { _, _ -> Answer(404, NOT_FOUND) }
        app(list).run()
        answers.clear()
        val real = HttpHeroPictureTransport(base)
        val record = File(root, "pictures.txt")
        var recordAtTheKill = ByteArray(0)
        val killed = app(list, transport = { path, maxBytes, stop ->
            if (stored().size == 2) {
                recordAtTheKill = record.readBytes()
                throw KilledApp()
            }
            real.get(path, maxBytes, stop)
        })
        assertFailsWith<KilledApp> { killed.run() }
        record.writeBytes(recordAtTheKill)
        assertEquals(HeroPictureState.PARTIAL, app(list).check().state)
    }

    @Test fun tooManyRequestsStopAtOnceAndWait() {
        val twoMinutesLater = "Wed, 23 Dec 2026 12:02:00 GMT"
        val cases = listOf(
            Triple(429, "90", 90_000L), Triple(403, "90", 90_000L), Triple(429, null, 900_000L), Triple(403, null, 900_000L),
            Triple(429, "soon", 900_000L), Triple(429, twoMinutesLater, 120_000L),
        )
        for ((status, retryAfter, wait) in cases) {
            root.deleteRecursively()
            requests.clear()
            answers.clear()
            clock.now = NOON - HeroPictures.PAUSE_MS
            val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png")
            answers["c1001_s.png"] = { _, _ -> Answer(status, NOT_FOUND, if (retryAfter == null) emptyMap() else mapOf("Retry-After" to retryAfter)) }
            val pictures = app(list)
            assertEquals(DownloadEnd.LIMITED, pictures.run())
            assertEquals(listOf("c1001_l.png", "c1001_s.png"), asked())
            assertEquals(wait, pictures.retryInMs())

            answers.clear()
            clock.now += wait - 1
            for (seen in listOf(pictures, app(list))) {
                assertEquals(1, seen.retryInMs())
                assertEquals(DownloadEnd.LIMITED, seen.run())
                assertEquals(HeroPictureState.PARTIAL, seen.stock!!.state)
            }
            assertEquals(2, requests.size)
            clock.now += 1
            assertEquals(DownloadEnd.DONE, app(list).run())
            assertEquals(4, requests.size)
        }
    }

    @Test fun aWaitNeverLastsForever() {
        assertEquals(HeroPictures.LONGEST_WAIT_MS, HeroPictures.waitMs("999999999999999999", NOON))
        assertEquals(900_000, HeroPictures.waitMs("99999999999999999999", NOON))
        assertEquals(0, HeroPictures.waitMs("Wed, 23 Dec 2026 11:00:00 GMT", NOON))
        assertEquals(900_000, HeroPictures.waitMs("-5", NOON))
        val list = offer("c1001_l.png", "c1001_s.png")
        answers["c1001_l.png"] = { _, _ -> Answer(429, NOT_FOUND) }
        val pictures = app(list)
        pictures.run()
        clock.now -= 3_600_000
        assertEquals(0, pictures.retryInMs())
    }

    @Test fun aLimitHoldsForANewListAndAfterDeleteUntilTheAppCloses() {
        val list = offer("c1001_l.png", "c1001_s.png")
        answers["c1001_s.png"] = { _, _ -> Answer(429, NOT_FOUND) }
        val pictures = app(list)
        pictures.run()
        assertEquals(DownloadEnd.LIMITED, app(listOfSource(commit = OTHER_COMMIT)).run())
        assertTrue(pictures.delete())
        assertEquals(DownloadEnd.LIMITED, pictures.run())
        assertEquals(2, requests.size)
        assertEquals(0, app(list).retryInMs())
    }

    @Test fun noAnswerIsTriedOnceMoreAtOnceThenStops() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png")
        val release = CountDownLatch(1)
        answers["c1001_s.png"] = { _, _ ->
            release.await(20, TimeUnit.SECONDS)
            null
        }
        val impatient = HttpHeroPictureTransport(base, 2_000, 300)
        val pictures = app(list, transport = impatient)
        assertEquals(DownloadEnd.FAILED, pictures.run())
        assertEquals(listOf("c1001_l.png", "c1001_s.png", "c1001_s.png"), asked())
        release.countDown()

        requests.clear()
        val late = CountDownLatch(1)
        answers["c1001_s.png"] = { _, time ->
            if (time == 1) late.await(20, TimeUnit.SECONDS)
            if (time == 1) null else Answer(body = source.getValue("c1001_s.png"))
        }
        assertEquals(DownloadEnd.DONE, pictures.run())
        late.countDown()
        assertEquals(listOf("c1001_s.png", "c1001_s.png", "c1002_l.png"), asked())
        assertEquals(HeroPictureState.READY, pictures.stock!!.state)
    }

    @Test fun aLostConnectionCountsAsNoAnswer() {
        val list = offer("c1001_l.png", "c1001_s.png")
        val picture = source.getValue("c1001_l.png")
        val lost: (HttpExchange, Int) -> Answer? = { exchange, _ ->
            exchange.sendResponseHeaders(200, picture.size.toLong())
            exchange.responseBody.write(picture, 0, picture.size / 2)
            exchange.responseBody.flush()
            null
        }
        answers["c1001_l.png"] = lost
        var gets = 0
        val real = HttpHeroPictureTransport(base, 2_000, 2_000)
        val pictures = app(list, transport = { path, maxBytes, stop -> gets++; real.get(path, maxBytes, stop) })
        assertEquals(DownloadEnd.FAILED, pictures.run())
        assertEquals(2, gets)
        assertEquals(HeroPictureState.NONE, pictures.stock!!.state)
        assertEquals(emptyList(), stored())

        server.stop(0)
        gets = 0
        assertEquals(DownloadEnd.FAILED, pictures.run())
        assertEquals(2, gets)
    }

    @Test fun tooLittleSpaceSendsNothing() {
        val list = offer("c1001_l.png", "c1001_s.png")
        val disk = DiskHeroPictureFolder(root)
        var free = 0L
        val small = object : HeroPictureFolder by disk {
            override fun freeBytes() = free
        }
        val pictures = app(list, small)
        val needed = pictures.check().neededBytes
        assertEquals(list.bytes + 13_058_386, needed)
        free = needed - 1
        assertEquals(DownloadEnd.NO_SPACE, pictures.run())
        assertEquals(emptyList(), asked())
        free = needed
        assertEquals(DownloadEnd.DONE, pictures.run())
    }

    @Test fun aFullDiskKeepsWhatWasSaved() {
        val list = offer("c1001_l.png", "c1001_s.png", "c1002_l.png")
        val disk = DiskHeroPictureFolder(root)
        val full = object : HeroPictureFolder by disk {
            override fun save(name: String, bytes: ByteArray) = if (disk.names().size == 1) throw IOException("full") else disk.save(name, bytes)
        }
        val pictures = app(list, full)
        assertEquals(DownloadEnd.NO_SPACE, pictures.run())
        assertEquals(2, requests.size)
        assertEquals(listOf("c1001_l.png"), pictures.stock!!.present.map { it.name })
        assertTrue(DiskHeroPictureFolder(root).freeBytes() > 0)
        assertTrue(DiskHeroPictureFolder(File(root, "not/there/yet")).freeBytes() > 0)
    }

    @Test fun aNewListLoadsOnlyWhatIsNew() {
        val old = offer("c1001_l.png", "c1001_s.png", "c1002_l.png", "c1002_s.png", "c1003_l.png")
        answers["c1003_l.png"] = { _, _ -> Answer(404, NOT_FOUND) }
        assertEquals(DownloadEnd.DONE, app(old).run())
        assertEquals(HeroPictureState.READY_WITH_GAPS, app(old).check().state)
        requests.clear()
        answers.clear()

        source["c1001_l.png"] = png(77)
        source["c1004_s.png"] = png(78)
        source.remove("c1002_s.png")
        val new = listOfSource(commit = OTHER_COMMIT)
        fun sizeOfChanged(list: HeroPictureList) = list.files.single { it.name == "c1001_l.png" }.size
        assertEquals(sizeOfChanged(old), sizeOfChanged(new))
        val pictures = app(new)
        val stock = pictures.check()
        assertEquals(HeroPictureState.PARTIAL, stock.state)
        assertEquals(listOf("c1001_l.png", "c1003_l.png", "c1004_s.png"), stock.toDownload.map { it.name })
        assertEquals(3L * PNG_BYTES, stock.toDownloadBytes)
        assertEquals(listOf("c1001_s.png", "c1002_l.png"), stored())

        assertEquals(DownloadEnd.DONE, pictures.run())
        assertEquals(listOf("c1001_l.png", "c1003_l.png", "c1004_s.png"), asked())
        assertTrue(requests.all { OTHER_COMMIT in it.path })
        assertEquals(new.files.map { it.name }.sorted(), stored())
    }

    @Test fun leftoversAndDamagedFilesAreNotPictures() {
        val list = offer("c1001_l.png", "c1001_s.png")
        val pictures = app(list)
        pictures.run()
        File(root, "pictures/c1001_l.png").writeBytes(ByteArray(0))
        File(root, "pictures/c1001_s.png.part").writeBytes(ByteArray(3))
        File(root, "pictures/other.txt").writeBytes(ByteArray(3))
        assertEquals(listOf("c1001_l.png"), pictures.check().toDownload.map { it.name })
        assertEquals(listOf("c1001_s.png"), stored())
        File(root, "pictures.txt").writeText("\nnonsense")
        assertEquals(DownloadEnd.DONE, app(list).run())
        assertEquals(3, requests.size)
    }

    @Test fun deleteRemovesTheWholeFolder() {
        val list = offer("c1001_l.png", "c1001_s.png")
        val pictures = app(list)
        pictures.run()
        File(root, "templates.bin").writeBytes(ByteArray(9))
        assertTrue(pictures.delete())
        assertFalse(root.exists())
        assertEquals(HeroPictureState.NONE, pictures.stock!!.state)
        assertEquals(DownloadEnd.DONE, pictures.run())
        assertEquals(4, requests.size)
    }

    @Test fun oneDownloadAtATime() {
        val list = offer("c1001_l.png", "c1001_s.png")
        val pictures = app(list)
        val seen = mutableListOf<Any>()
        pictures.download(DownloadStop()) { have, _ ->
            if (have == 1) seen.addAll(listOf(pictures.run(), pictures.delete(), pictures.check().present.size))
        }
        assertEquals(listOf<Any>(DownloadEnd.ALREADY_RUNNING, false, 1), seen)
        assertEquals(HeroPictureState.READY, pictures.stock!!.state)
        assertTrue(pictures.delete())
    }

    @Test fun everyPictureOfThePcToolPasses() {
        DraftTestData.orSkip()
        DraftTestData.file("pictures").listFiles()!!.forEach { source[it.name] = it.readBytes() }
        val list = listOfSource()
        val pictures = app(list)
        val started = System.nanoTime()
        assertEquals(DownloadEnd.DONE, pictures.run())
        val downloaded = System.nanoTime()
        val stock = app(list).check()
        val checked = System.nanoTime()
        assertEquals(HeroPictureState.READY, stock.state)
        assertEquals(source.size to list.bytes, stock.present.size to stock.presentBytes)
        assertEquals(list.files.map { it.name }, asked())
        assertEquals(1, requests.map { it.port }.distinct().size)
        println("hero pictures: ${source.size} files, ${list.bytes} bytes, download ${(downloaded - started) / 1_000_000} ms, " +
            "check ${(checked - downloaded) / 1_000_000} ms")
    }

    private class KilledApp : RuntimeException()

    private companion object {
        const val COMMIT = "0123456789abcdef0123456789abcdef01234567"
        const val OTHER_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
        const val NOON = 1_798_027_200_000L
        const val PNG_BYTES = 400
        val NOT_FOUND = "404: Not Found".toByteArray()
        val HEADERS = setOf("host", "connection", "user-agent", "accept", "accept-encoding", "cache-control", "pragma")

        fun png(seed: Int): ByteArray {
            val image = BufferedImage(6, 6, BufferedImage.TYPE_INT_ARGB)
            for (y in 0 until 6) for (x in 0 until 6) image.setRGB(x, y, (seed * 31 + x * 7919 + y * 104_729) or (0xFF shl 24))
            return ByteArrayOutputStream().also { ImageIO.write(image, "png", it) }.toByteArray().copyOf(PNG_BYTES)
        }
    }
}
