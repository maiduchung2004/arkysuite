package io.github.maiduchung2004.arkysuite.core.stats

import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.forge.FakeForge
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class UsageStatsTest {
    private class MemoryStore : UsageStore {
        override var enabled: Boolean = false
        override var installId: String? = null
        override var sentDay: String? = null
        override var sentKeys: Set<String> = emptySet()
        override var failedDay: String? = null
        override var failedTimes: Map<String, Long> = emptyMap()

        override fun enable(newInstallId: String) {
            enabled = true
            installId = newInstallId
            sentDay = null
            sentKeys = emptySet()
            failedDay = null
            failedTimes = emptyMap()
        }

        override fun disableAndClear() {
            enabled = false
            installId = null
            sentDay = null
            sentKeys = emptySet()
            failedDay = null
            failedTimes = emptyMap()
        }

        override fun saveSent(day: String, keys: Set<String>) {
            sentDay = day
            sentKeys = keys.toSet()
        }

        override fun saveFailed(day: String, times: Map<String, Long>) {
            failedDay = day
            failedTimes = times.toMap()
        }
    }

    @Test
    fun defaultOffAndNoUuidUntilConsent() {
        val store = MemoryStore()
        var calls = 0
        val client = UsageStatsClient(
            store = store,
            transport = { _, _ -> calls++; true },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
        )
        assertFalse(client.isEnabled())
        assertNull(store.installId)
        assertFalse(client.record("secret-shop"))
        assertEquals(0, calls)
    }

    @Test
    fun enableGeneratesUuidV4AndExactFiveFieldJson() {
        val store = MemoryStore()
        val captured = mutableListOf<String>()
        // 2026-12-19 17:30:00 UTC == 2026-12-20 00:30:00 UTC+7
        val now = 1797701400_000L
        assertEquals("2026-12-20", UsageStatsCore.dayVn(now))

        val client = UsageStatsClient(
            store = store,
            transport = { _, body -> captured.add(body); true },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
            nowMs = { now },
        )
        assertTrue(client.setEnabled(true))
        val id = store.installId
        assertNotNull(id)
        assertTrue(UsageStatsCore.isUuidV4(id))

        assertTrue(client.record("secret-shop"))
        assertEquals(1, captured.size)
        assertEquals(
            "{\"install_id\":\"$id\",\"day\":\"2026-12-20\",\"tool\":\"secret-shop\",\"platform\":\"android\",\"version\":\"1.9.0\"}",
            captured[0],
        )
    }

    @Test
    fun dedupCooldownInvalidToolAndBlankEndpoint() {
        val store = MemoryStore()
        var now = 1797701400_000L
        var shouldSucceed = false
        var calls = 0
        var endpoint = ""
        val client = UsageStatsClient(
            store = store,
            transport = { _, _ -> calls++; shouldSucceed },
            version = "1.9.0",
            endpointProvider = { endpoint },
            nowMs = { now },
        )
        client.setEnabled(true)
        assertFalse(client.record("secret-shop"))
        assertEquals(0, calls)

        endpoint = "https://example.test/v1/activity"
        assertFalse(client.record("draft-helper"))
        assertEquals(0, calls)

        assertFalse(client.record("idle-forge"))
        assertEquals(1, calls)
        now += 300_000L
        assertFalse(client.record("idle-forge"))
        assertEquals(1, calls)

        shouldSucceed = true
        now += 601_000L
        assertTrue(client.record("idle-forge"))
        assertEquals(2, calls)
        assertFalse(client.record("idle-forge"))
        assertEquals(2, calls)

        now += 86_400_000L
        assertTrue(client.record("idle-forge"))
        assertEquals(3, calls)
    }

    @Test
    fun disableMidFlightClearsStateWithoutWritingBack() {
        val store = MemoryStore()
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val client = UsageStatsClient(
            store = store,
            transport = { _, _ ->
                started.countDown()
                release.await(2, TimeUnit.SECONDS)
                true
            },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
        )
        client.setEnabled(true)
        val worker = Thread { client.record("secret-shop") }.apply { start() }
        assertTrue(started.await(1, TimeUnit.SECONDS))
        client.setEnabled(false)
        release.countDown()
        worker.join(2000)

        assertFalse(store.enabled)
        assertNull(store.installId)
        assertTrue(store.sentKeys.isEmpty())
        assertTrue(store.failedTimes.isEmpty())
    }

    @Test
    fun taskQueuedBeforeOffThenOnIsDropped() {
        val store = MemoryStore()
        var calls = 0
        val client = UsageStatsClient(
            store = store,
            transport = { _, _ -> calls++; true },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
        )
        client.setEnabled(true)
        val queuedGen = client.generation()
        val queuedAt = System.currentTimeMillis()
        client.setEnabled(false)
        client.setEnabled(true)

        assertFalse(client.record("secret-shop", queuedAt, queuedGen))
        assertEquals(0, calls)
        assertTrue(store.sentKeys.isEmpty())
        // a task queued after the switch came back on is sent
        assertTrue(client.record("secret-shop", queuedAt, client.generation()))
        assertEquals(1, calls)
    }

    @Test
    fun offThenOnMidFlightDoesNotMarkTheNewIdSent() {
        val store = MemoryStore()
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val client = UsageStatsClient(
            store = store,
            transport = { _, _ ->
                started.countDown()
                release.await(2, TimeUnit.SECONDS)
                true
            },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
        )
        client.setEnabled(true)
        val worker = Thread { client.record("secret-shop") }.apply { start() }
        assertTrue(started.await(1, TimeUnit.SECONDS))
        client.setEnabled(false)
        client.setEnabled(true)
        release.countDown()
        worker.join(2000)

        assertTrue(store.enabled)
        assertTrue(UsageStatsCore.isUuidV4(store.installId))
        assertTrue(store.sentKeys.isEmpty())
        assertTrue(store.failedTimes.isEmpty())
    }

    @Test
    fun dayAndCooldownComeFromTheQueueTime() {
        val store = MemoryStore()
        val bodies = mutableListOf<String>()
        var ok = false
        // 2026-12-19 23:59:30 UTC+7; the task runs one minute later, on 2026-12-20 (UTC+7)
        val queuedAt = 1797699570_000L
        var runAt = queuedAt + 60_000L
        assertEquals("2026-12-19", UsageStatsCore.dayVn(queuedAt))
        assertEquals("2026-12-20", UsageStatsCore.dayVn(runAt))
        val client = UsageStatsClient(
            store = store,
            transport = { _, body -> bodies.add(body); ok },
            version = "1.9.0",
            endpointProvider = { "https://example.test/v1/activity" },
            nowMs = { runAt },
        )
        client.setEnabled(true)
        assertFalse(client.record("auto-repeat-battle", queuedAt, client.generation()))
        assertEquals(1, bodies.size)
        assertTrue(bodies[0].contains("\"day\":\"2026-12-19\""), bodies[0])
        assertEquals("2026-12-19", store.failedDay)
        assertEquals(queuedAt, store.failedTimes["auto-repeat-battle|android"])

        // the next day's first milestone is not held back by the failure of the day before
        ok = true
        runAt += 1_000L
        assertTrue(client.record("auto-repeat-battle", runAt, client.generation()))
        assertTrue(bodies[1].contains("\"day\":\"2026-12-20\""), bodies[1])
        assertEquals("2026-12-20", store.sentDay)
    }

    @Test
    fun onlyHttp204IsAccepted() {
        assertTrue(UsageStatsCore.isAccepted(204))
        for (code in listOf(200, 201, 202, 301, 302, 307, 308, 400, 413, 429, 500, 503, -1)) {
            assertFalse(UsageStatsCore.isAccepted(code), "status $code")
        }
    }

    /** Idle Forge looks at the milestone at most once per 15 min and reports each time it holds (the client dedups
     *  per day), so a send that failed is tried again later in the same run. */
    @Test
    fun idleForgeReportsAtMostOncePer15Min() {
        fun runForge(countFrom: Long): Pair<List<Long>, StopReason> {
            val g = FakeForge(count = null)
            val t0 = g.clock.t
            g.onTime = { g.count = if (g.clock.t - t0 >= countFrom) 5 else null }
            val at = mutableListOf<Long>()
            val settings = ForgeSettings(
                sell = false, upgrade = false, challenge = false, fever = false, missions = false, requests = false,
                checkEverySec = 60.0, maxMinutes = 40.0,
            )
            val bot = IdleForgeBot(g.io, g.vision, settings, onActivity = { at.add(g.clock.t - t0) })
            val reason = bot.run()
            return at to reason
        }
        val every = IdleForgeBot.ACTIVITY_EVERY
        assertEquals(UsageStatsCore.RETRY_COOLDOWN_MS, every)

        // storage readable from the start: at 0, 15 and 30 min
        val (steady, r1) = runForge(0L)
        assertEquals(StopReason.FORGE_TIME_UP, r1)
        assertEquals(3, steady.size, steady.toString())
        for (i in 1 until steady.size) assertTrue(steady[i] - steady[i - 1] >= every, steady.toString())

        // storage unreadable for the first minute: reported as soon as it is readable (like forge.py), then every 15 min
        val (late, r2) = runForge(60_000L)
        assertEquals(StopReason.FORGE_TIME_UP, r2)
        assertTrue(late.isNotEmpty() && late[0] >= 60_000L && late[0] < every, late.toString())
        for (i in 1 until late.size) assertTrue(late[i] - late[i - 1] >= every, late.toString())
    }
}
