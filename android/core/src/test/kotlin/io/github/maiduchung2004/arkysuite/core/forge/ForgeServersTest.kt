package io.github.maiduchung2004.arkysuite.core.forge

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.Instant

/** ForgeServers.period = shared/checklist.py period(server, 'daily', now): the in-game date and the next reset. */
class ForgeServersTest {
    private fun ms(iso: String) = Instant.parse(iso).toEpochMilli()

    private fun check(server: String, at: String, date: String, reset: String) =
        assertEquals("$server at $at", Pair(date, ms(reset)), ForgeServers.period(server, ms(at)))

    @Test
    fun asia_resetsAt18Utc_theDayBefore() {
        check("Asia", "2025-12-06T17:59:59.999Z", "2025-12-06", "2025-12-06T18:00:00Z")
        check("Asia", "2025-12-06T18:00:00Z", "2025-12-07", "2025-12-07T18:00:00Z")
        check("Korea", "2025-12-06T18:00:00Z", "2025-12-07", "2025-12-07T18:00:00Z")
        check("Japan", "2025-12-06T00:00:00Z", "2025-12-06", "2025-12-06T18:00:00Z")
    }

    @Test
    fun europe_resetsAt03Utc() {
        check("Europe", "2025-12-06T02:59:59.999Z", "2025-12-05", "2025-12-06T03:00:00Z")
        check("Europe", "2025-12-06T03:00:00Z", "2025-12-06", "2025-12-07T03:00:00Z")
    }

    @Test
    fun globalAndFoundry_resetAt10Utc() {
        check("Global", "2025-12-06T09:59:59.999Z", "2025-12-05", "2025-12-06T10:00:00Z")
        check("Global", "2025-12-06T10:00:00Z", "2025-12-06", "2025-12-07T10:00:00Z")
        check("Foundry", "2025-12-31T10:00:00Z", "2025-12-31", "2026-01-01T10:00:00Z")
    }

    @Test
    fun unknownServer_isGlobal() {
        assertEquals("Global", ForgeServers.normalize("Mars"))
        assertEquals("Global", ForgeServers.normalize(null))
        assertEquals("Europe", ForgeServers.normalize("Europe"))
        assertEquals(ForgeServers.period("Global", ms("2025-12-06T12:00:00Z")),
            ForgeServers.period("Mars", ms("2025-12-06T12:00:00Z")))
        assertEquals("Global", ForgeSettings().server)
        assertEquals(listOf("Asia", "Korea", "Japan", "Europe", "Global", "Foundry"), ForgeServers.RESET_HOURS.keys.toList())
    }
}
