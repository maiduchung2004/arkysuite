package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthDir.E
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthDir.N
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthDir.S
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthDir.W
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class LabyrinthRouteTest {
    private val route = LabyrinthRoute.TIREL_AREA1

    @Test fun goMustBeOneOfTheButtons() {
        assertFailsWith<IllegalArgumentException> { RouteStep(setOf(N, W), S) }
    }

    @Test fun tirelArea1Route() {
        assertEquals(
            listOf("NW" to N, "NEWS" to N, "S" to S, "NEWS" to W, "NEW" to W, "E" to E, "NEW" to N),
            route.map { LabyrinthRoute.dirsText(it.ways) to it.go },
        )
        assertEquals(listOf(null, null, "Aither", null, null, null, null), route.map { it.talkTo })
    }

    @Test fun consecutiveStepsNeverShareASet() {
        for ((a, b) in route.zipWithNext()) assertNotEquals(a.ways, b.ways)
    }

    @Test fun movesOnOnlyAfterAdvance() {
        val r = RouteTracker()
        assertEquals(N, r.check(setOf(N, W)).go)
        assertEquals(N, r.check(setOf(W, N)).go)
        assertEquals(0, r.index)
        r.advance()
        assertEquals(1, r.index)
        assertEquals(N, r.check(setOf(N, E, W, S)).go)
    }

    @Test fun unexpectedSetStops() {
        val r = RouteTracker()
        val e = assertFailsWith<RouteUnexpected> { r.check(setOf(N, E)) }
        assertEquals("NE", e.message)
        assertEquals(setOf(N, W), e.expected)
        r.advance()
        assertFailsWith<RouteUnexpected> { r.check(setOf(N, W)) }
    }

    @Test fun talkWithoutBubbleGoesOn() {
        val r = RouteTracker()
        assertFalse(r.wantsTalk(true))
        r.advance()
        r.advance()
        assertEquals("Aither", r.check(setOf(S)).talkTo)
        assertFalse(r.wantsTalk(false))
        assertTrue(r.wantsTalk(true))
    }

    @Test fun talkTriesAreLimited() {
        assertEquals(4, LabyrinthRoute.TALK_TRIES)
        val r = RouteTracker()
        r.advance()
        r.advance()
        repeat(LabyrinthRoute.TALK_TRIES) {
            assertTrue(r.wantsTalk(true))
            r.talked()
        }
        assertFalse(r.wantsTalk(true))
        r.advance()
        assertEquals(0, r.talkTries)
        assertFalse(r.wantsTalk(true))
    }

    @Test fun afterTheLastStepNoJunctionIsExpected() {
        val r = RouteTracker()
        for (step in route) {
            r.check(step.ways)
            r.advance()
        }
        assertTrue(r.done)
        assertNull(r.step)
        assertNull(assertFailsWith<RouteUnexpected> { r.check(setOf(N, S)) }.expected)
        assertFailsWith<RouteUnexpected> { r.advance() }
    }

    @Test fun dirsText() {
        assertEquals("NEWS", LabyrinthRoute.dirsText(setOf(S, N, W, E)))
        assertEquals("-", LabyrinthRoute.dirsText(emptySet()))
    }
}
