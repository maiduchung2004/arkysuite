package io.github.maiduchung2004.arkysuite.core.stats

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
}
