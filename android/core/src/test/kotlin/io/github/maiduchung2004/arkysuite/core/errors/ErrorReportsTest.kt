package io.github.maiduchung2004.arkysuite.core.errors

import android.system.ErrnoException
import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.ocr.KnnSamples
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLHandshakeException
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

class ErrorReportsTest {
    private class MemoryValues : SavedValues {
        val values = HashMap<String, Any>()
        var writes = 0

        override fun read(key: String): Any? = values[key]

        override fun write(changes: Map<String, Any?>) {
            writes++
            for ((key, value) in changes) if (value == null) values.remove(key) else values[key] = value
        }
    }

    private class Rig(var status: Int = 204, on: Boolean = true) {
        val saved = MemoryValues()
        val store = SavedErrorStore(saved)
        val bodies = mutableListOf<String>()
        var endpoint = "https://example.test/v1/error"
        var now = NOON
        var version = "1.9.0"
        var client = newClient()

        init {
            if (on) client.setEnabled(true)
            saved.writes = 0
        }

        fun newClient() = ErrorReportsClient(
            store = store,
            transport = { _, body -> bodies.add(body); status },
            version = version,
            endpointProvider = { endpoint },
            nowMs = { now },
        )

        fun fail(line: Int) = client.record("secret-shop", errorAt(frame("ShopBot", "step$line", line)))
    }

    @Test
    fun placeIsTheFirstFrameOutsideThePlatform() {
        val e = errorAt(
            StackTraceElement("java.util.ArrayList", "get", "ArrayList.java", 437),
            StackTraceElement("kotlin.collections.CollectionsKt", "a0", "r8-map-id-00", 20),
            StackTraceElement("com.google.android.material.button.MaterialButton", "x", "r8-map-id-00", 8),
            StackTraceElement("io.github.maiduchung2004.arkysuite.core.bot.ShopBot", "scanAndBuy", "ShopBot.kt", 656),
            StackTraceElement("io.github.maiduchung2004.arkysuite.OverlayService", "run", "OverlayService.kt", 1),
        )
        val r = record(e)
        assertEquals("ShopBot:scanAndBuy<-OverlayService-run-1", r.place)
        assertEquals(656, r.line)
        assertEquals("IllegalStateException", r.type)
    }

    @Test
    fun theReleaseBuildKeepsEveryPlatformNameThePlaceSkips() {
        val rules = File("../app/proguard-rules.pro").readLines().filter { it.isNotBlank() }
        val names = rules.single().removePrefix("-keepnames class ").split(',')
        assertEquals(ErrorReportsCore.PLATFORM_PACKAGES.map { "$it**" }.sorted(), names.sorted())
    }

    @Test
    fun twoErrorsInTheSameHelperAreTwoErrors() {
        val rig = Rig()
        val helper = StackTraceElement("kotlin.collections.CollectionsKt", "a0", "r8-map-id-00", 20)
        for (caller in listOf("b", "c")) {
            assertTrue(rig.client.record("secret-shop", errorAt(helper, StackTraceElement("fx", caller, "r8-map-id-00", 2))))
        }
        assertEquals(listOf("fx:b", "fx:c"), rig.store.queue.map { it.place })
    }

    @Test
    fun aThrowSharedByManyMethodsNamesItsCaller() {
        val shared = StackTraceElement("a3", "i", "r8-map-id-00", 3)
        fun placeUnder(cls: String, method: String, line: Int) =
            record(errorAt(shared, StackTraceElement(cls, method, "r8-map-id-00", line))).let { it.place to it.line }
        assertEquals("a3:i<-n0-x-118" to 3, placeUnder("n0", "x", 118))
        assertEquals("a3:i<-sq-<init>-0" to 3, placeUnder("sq", "<init>", -1))
        assertEquals("a3:i<-DrawerLayout-onMeasure-40" to 3, placeUnder("androidx.drawerlayout.widget.DrawerLayout", "onMeasure", 40))
        assertEquals("a3:i" to 3, placeUnder("android.app.Activity", "performCreate", 8000))
        assertEquals("a3:i" to 3, placeUnder("n0", "odd name", 1))
        assertEquals("a3:i<-" + "C".repeat(50) + "-run-12", placeUnder("x." + "C".repeat(90), "run", 12).first)
        assertEquals("a3:i", placeUnder("n0", "m".repeat(60), 12).first)
        val rig = Rig()
        for (caller in listOf("x", "y")) {
            assertTrue(rig.client.record("hub", errorAt(shared, StackTraceElement("n0", caller, "r8-map-id-00", 1))))
        }
        assertEquals(listOf("a3:i<-n0-x-1", "a3:i<-n0-y-1"), rig.newClient().let { rig.store.queue.map { q -> q.place } })
    }

    @Test
    fun obfuscatedAndNestedNamesKeepTheirShape() {
        assertEquals("fx:b" to 2, record(errorAt(StackTraceElement("fx", "b", "r8-map-id-00", 2))).let { it.place to it.line })
        val lambda = frame("OverlayService\$\$ExternalSyntheticLambda0", "invoke\$lambda-1", -1)
        assertEquals("OverlayService\$\$ExternalSyntheticLambda0:invoke\$lambda-1" to 0, record(errorAt(lambda)).let { it.place to it.line })
        assertEquals("fx:<init>", record(errorAt(StackTraceElement("fx", "<init>", null, -2))).place)
    }

    @Test
    fun noOwnFrameOrAnOddNameGivesTheUnknownPlace() {
        val platformOnly = errorAt(
            StackTraceElement("android.os.Handler", "dispatchMessage", "Handler.java", 107),
            StackTraceElement("com.android.internal.os.ZygoteInit", "main", "ZygoteInit.java", 936),
        )
        for (e in listOf(platformOnly, errorAt(), errorAt(StackTraceElement("C:/Users/Lan/app", "run", null, 5)),
            errorAt(StackTraceElement("\$x", "run", null, 5)))) {
            assertEquals("outside:unknown" to 0, record(e).let { it.place to it.line })
        }
        val long = record(errorAt(StackTraceElement("A".repeat(300), "b".repeat(300), null, 5))).place
        assertEquals("A".repeat(100) + ":" + "b".repeat(60), long)
    }

    @Test
    fun outermostErrorIsUsedAndNoTextLeaves() {
        val secret = "/data/user/0/app/files/Nguyen Van A \"quote\""
        val inner = errorAt(frame("Inner", "read", 1))
        val outer = RuntimeException(secret, inner).apply { stackTrace = arrayOf(frame("Outer", "load", 9)) }
        val rig = Rig()
        assertTrue(rig.client.record("idle-forge", outer))
        rig.client.sendQueued()
        assertEquals(
            listOf("{\"tool\":\"idle-forge\",\"platform\":\"android\",\"version\":\"1.9.0\"," +
                "\"type\":\"RuntimeException\",\"place\":\"Outer:load\",\"line\":9}"),
            rig.bodies,
        )
    }

    @Test
    fun intendedStopsAndExpectedNetworkOrFileErrorsAreNotRecorded() {
        val rig = Rig()
        for (e in listOf(BotError(StopReason.UNEXPECTED), StopRequested(), InterruptedException(),
            SocketTimeoutException(), UnknownHostException(), ConnectException(), SSLHandshakeException(""),
            FileNotFoundException(), IOException("write failed: ENOSPC", ErrnoException()))) {
            assertFalse(rig.client.record("secret-shop", e), e.toString())
        }
        assertTrue(rig.client.record("hub", OutOfMemoryError()))
        assertFalse(rig.client.record("some-other-tool", IllegalStateException()))
        assertEquals(1, rig.store.queue.size)
    }

    @Test
    fun damagedAppAssetsAreRecorded() {
        fun failure(load: () -> Unit) = assertFailsWith<IOException> { load() }
        val rig = Rig()
        val wrongFile = failure { E7Im.read(ByteArray(12).inputStream()) }
        val cutFile = failure { E7Im.read(ByteArray(3).inputStream()) }
        val wrongDigits = failure { KnnSamples.read(ByteArray(3).inputStream()) }
        for (e in listOf(wrongFile, cutFile, wrongDigits)) assertTrue(rig.client.record("secret-shop", e), e.toString())
        assertEquals(
            listOf("IOException" to "E7Im:read", "EOFException" to "E7Im:read", "IOException" to "KnnSamples\$Companion:read"),
            rig.store.queue.map { it.type to it.place.substringBefore("<-") },
        )
    }

    @Test
    fun theSwitchStartsOffAndTurningItOffErasesTheQueueAndTheCounters() {
        val rig = Rig(on = false)
        assertFalse(rig.client.isEnabled())
        rig.client.setEnabled(true)
        assertEquals(mapOf<String, Any>("send_errors_enabled" to true), rig.saved.values)
        assertTrue(rig.fail(1))
        assertEquals(setOf("send_errors_enabled", "error_queue", "error_counted_day", "error_counted_keys"), rig.saved.values.keys)
        rig.client.setEnabled(false)
        assertEquals(mapOf<String, Any>("send_errors_enabled" to false), rig.saved.values)
    }

    @Test
    fun everySaveIsOneWriteAndASentQueueLeavesNoText() {
        val rig = Rig()
        rig.fail(1)
        assertEquals(1, rig.saved.writes)
        rig.client.sendQueued()
        assertEquals(2, rig.saved.writes)
        assertFalse("error_queue" in rig.saved.values)
        rig.client.setEnabled(false)
        assertEquals(3, rig.saved.writes)
    }

    @Test
    fun offOrWithoutAnAddressNothingIsRecordedOrSent() {
        val off = Rig(on = false)
        assertFalse(off.client.isEnabled())
        assertFalse(off.fail(1))
        off.client.sendQueued()
        assertEquals(0, off.saved.writes)
        assertTrue(off.bodies.isEmpty())

        val debug = Rig().apply { endpoint = "" }
        assertTrue(debug.client.isEnabled())
        assertFalse(debug.fail(1))
        debug.client.sendQueued()
        assertEquals(0, debug.saved.writes)
        assertTrue(debug.bodies.isEmpty())
    }

    @Test
    fun repeatedErrorIsStoredOnceADayEvenAfterARestart() {
        val rig = Rig()
        assertTrue(rig.fail(1))
        repeat(200) { assertFalse(rig.fail(1)) }
        assertEquals(1, rig.saved.writes)
        rig.client = rig.newClient()
        assertFalse(rig.fail(1))
        assertEquals(1, rig.saved.writes)

        rig.now += DAY_MS
        assertTrue(rig.fail(1))
        rig.version = "1.9.1"
        rig.client = rig.newClient()
        assertTrue(rig.fail(1), "a new version counts as a new error")
    }

    @Test
    fun twoLinesOfOneMethodAreTwoErrors() {
        val rig = Rig()
        fun at(line: Int) = rig.client.record("secret-shop", errorAt(frame("ShopBot", "loop", line)))
        assertTrue(at(1155))
        assertTrue(at(1381))
        assertFalse(at(1155))
        rig.client = rig.newClient()
        assertFalse(at(1381))
        assertEquals(listOf(1155, 1381), rig.store.queue.map { it.line })
    }

    @Test
    fun stateSavedByAnOlderVersionStillLoads() {
        val rig = Rig()
        rig.saved.values["error_queue"] = "$NOON|secret-shop|1.9.0|IllegalStateException|ShopBot:loop|1155"
        rig.saved.values["error_counted_day"] = "2026-12-20"
        rig.saved.values["error_counted_keys"] = (1..4).map { "IllegalStateException|ShopBot:step$it|1.9.0" }.toSet()
        assertTrue(rig.fail(8))
        assertFalse(rig.fail(9), "errors counted by the older version stay in the daily limit")
        rig.client.sendQueued()
        assertEquals(listOf(1155, 8), rig.bodies.map { it.substringAfter("\"line\":").removeSuffix("}").toInt() })
    }

    @Test
    fun theDayChangesAtMidnightInVietnam() {
        val rig = Rig()
        rig.now = NOON + 12 * HOUR_MS - 1
        assertTrue(rig.fail(1))
        assertEquals("2026-12-20", rig.store.countedDay)
        rig.now += 1
        assertTrue(rig.fail(1))
        assertEquals("2026-12-21", rig.store.countedDay)
    }

    @Test
    fun atMostFiveADayAlsoAfterSending() {
        val rig = Rig()
        for (line in 1..5) assertTrue(rig.fail(line))
        rig.client.sendQueued()
        assertEquals(5, rig.bodies.size)
        assertTrue(rig.store.queue.isEmpty())
        assertFalse(rig.fail(6))
        rig.client = rig.newClient()
        assertFalse(rig.fail(7))
    }

    @Test
    fun fullQueueKeepsTheNewestAndOldOnesExpire() {
        val rig = Rig(status = -1)
        for (line in 1..5) rig.fail(line)
        rig.now += DAY_MS
        rig.fail(6)
        assertEquals(listOf(2, 3, 4, 5, 6), rig.store.queue.map { it.line })
        rig.now += 6 * DAY_MS + 1
        rig.client.sendQueued()
        assertEquals(listOf(6), rig.store.queue.map { it.line })
        assertEquals(1, rig.bodies.size)
    }

    @Test
    fun answersDecideWhatStaysInTheQueue() {
        for (gone in listOf(204, 400, 403, 404, 413)) {
            val rig = Rig(status = gone)
            rig.fail(1)
            rig.fail(2)
            rig.client.sendQueued()
            assertEquals(2, rig.bodies.size, "status $gone")
            assertTrue(rig.store.queue.isEmpty(), "status $gone")
        }
        for (kept in listOf(-1, 200, 302, 429, 500, 503)) {
            val rig = Rig(status = kept)
            rig.fail(1)
            rig.fail(2)
            rig.client.sendQueued()
            assertEquals(1, rig.bodies.size, "status $kept")
            assertEquals(2, rig.store.queue.size, "status $kept")
        }
    }

    @Test
    fun queuedErrorKeepsTheVersionItHappenedIn() {
        val rig = Rig(status = -1)
        rig.fail(1)
        rig.version = "1.9.1"
        rig.client = rig.newClient()
        rig.status = 204
        rig.client.sendQueued()
        assertTrue("\"version\":\"1.9.0\"" in rig.bodies.single())
    }

    @Test
    fun turningOffWhileSendingStopsAndLeavesNothing() {
        for (onAgain in listOf(false, true)) {
            val store = SavedErrorStore(MemoryValues())
            val started = CountDownLatch(1)
            val release = CountDownLatch(1)
            var posts = 0
            val client = ErrorReportsClient(store, { _, _ ->
                posts++
                started.countDown()
                release.await(2, TimeUnit.SECONDS)
                204
            }, "1.9.0", { "https://example.test/v1/error" }, { NOON })
            client.setEnabled(true)
            client.record("secret-shop", errorAt(frame("A", "a", 1)))
            client.record("secret-shop", errorAt(frame("B", "b", 2)))
            val worker = Thread { client.sendQueued() }.apply { start() }
            assertTrue(started.await(1, TimeUnit.SECONDS))
            client.setEnabled(false)
            if (onAgain) {
                client.setEnabled(true)
                assertTrue(client.record("secret-shop", errorAt(frame("A", "a", 1))))
            }
            release.countDown()
            worker.join(2_000)
            assertEquals(1, posts)
            assertEquals(onAgain, store.enabled)
            assertEquals(if (onAgain) 1 else 0, store.queue.size)
            if (!onAgain) assertNull(store.countedDay)
        }
    }

    @Test
    fun ownFaultsStayInside() {
        val broken = object : ErrorStore {
            override val enabled = true
            override val queue: List<ErrorRecord> get() = throw IllegalStateException("disk")
            override val countedDay: String? = null
            override val countedKeys: Set<String> = emptySet()
            override fun enable() = Unit
            override fun disableAndClear() = Unit
            override fun saveRecorded(queue: List<ErrorRecord>, day: String, keys: Set<String>) = Unit
            override fun saveQueue(queue: List<ErrorRecord>) = Unit
        }
        val client = ErrorReportsClient(broken, { _, _ -> 204 }, "1.9.0", { "https://example.test/v1/error" })
        assertFalse(client.record("hub", IllegalStateException()))
        client.sendQueued()

        val offline = Rig()
        val throwing = ErrorReportsClient(offline.store, { _, _ -> throw IllegalStateException("net") }, "1.9.0",
            { offline.endpoint }, { NOON })
        offline.fail(1)
        throwing.sendQueued()
        assertEquals(1, offline.store.queue.size)
    }

    @Test
    fun damagedQueueTextIsSkipped() {
        val good = record(errorAt(frame("ShopBot", "scan", 4)))
        assertEquals(listOf(good), ErrorReportsCore.decodeQueue(ErrorReportsCore.encodeQueue(listOf(good))))
        val text = "x|y\n\n5|hub|1.9.0|A b|C:d|1\n5|hub|1.9.0|A|/home/lan/x:d|1\n5|hub|1.9.0|A|C:d|-1\n" +
            ErrorReportsCore.encodeQueue(listOf(good))
        assertEquals(listOf(good), ErrorReportsCore.decodeQueue(text))
        assertTrue(ErrorReportsCore.decodeQueue(null).isEmpty())
    }

    @Test
    fun crashHandlerRecordsThenAlwaysCallsThePreviousOne() {
        val error = IllegalStateException()
        for (recording in listOf<(Thread, Throwable) -> Unit>({ _, _ -> }, { _, _ -> throw OutOfMemoryError() })) {
            val order = mutableListOf<String>()
            var passed: Throwable? = null
            CrashHandler({ _, e -> order.add("previous"); passed = e }) { t, e ->
                order.add("record")
                recording(t, e)
            }.uncaughtException(Thread.currentThread(), error)
            assertEquals(listOf("record", "previous"), order)
            assertSame(error, passed)
        }
        CrashHandler(null) { _, _ -> throw IllegalStateException() }.uncaughtException(Thread.currentThread(), error)
    }

    private companion object {
        const val HOUR_MS = 3_600_000L
        const val DAY_MS = 24 * HOUR_MS
        const val NOON = 1797742800_000L

        fun frame(cls: String, method: String, line: Int) =
            StackTraceElement("io.github.maiduchung2004.arkysuite.$cls", method, "$cls.kt", line)

        fun errorAt(vararg frames: StackTraceElement) =
            IllegalStateException("Nguyen Van A /storage/emulated/0/x").apply { stackTrace = arrayOf(*frames) }

        fun record(e: Throwable): ErrorRecord = assertNotNull(ErrorReportsCore.recordOf("hub", "1.9.0", e, NOON))
    }
}
