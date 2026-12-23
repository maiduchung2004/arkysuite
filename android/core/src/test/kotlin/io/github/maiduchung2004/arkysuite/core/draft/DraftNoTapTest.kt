package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Test

class DraftNoTapTest {
    private val waysToTap = listOf("Tapper", "ForegroundGate", "TouchWatch", "dispatchGesture", "BotIO")

    @Test fun nothingOfTheDraftHelperCanTap() {
        assertTrue(DraftSources.core.map { it.name }.containsAll(listOf("DraftWatch.kt", "DraftPanel.kt", "MatchFollower.kt")))
        assertEquals(emptyList(), DraftSources.naming(DraftSources.core + DraftSources.app, waysToTap))
    }

    @Test fun aWayToTapWouldBeFound() {
        val io = DraftSources.core.first().resolveSibling("../bot/Io.kt")
        assertEquals(setOf("Tapper", "ForegroundGate", "TouchWatch", "BotIO"), DraftSources.naming(listOf(io), waysToTap).map { it.substringAfterLast(' ') }.toSet())
    }
}
