package io.github.maiduchung2004.arkysuite.core.draft

import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Test

class DraftReportDetailsTest {
    private val data = DraftInfo(150_039, "2026-07-10", "2026-12-02", "0")

    private fun logged(trace: String) = "12:00:00.000 [TRACE] (trace) $trace"

    @Test fun theDetailsSayWhatWasReadAndWithWhat() {
        val rig = DraftWatchRig()
        rig.feed(2.0, Scene(DraftPcFixtures.board(Stage.MY_TURN, emptyList(), emptyList(), null)))
        rig.feed(2.0, Scene(DraftPcFixtures.board(Stage.OPP_TURN, listOf("c1000"), emptyList(), null)))
        val log = listOf("app=1.9.0(19,debug) tool=draft_helper capture 2400x1080 display 2400x1080 density 420") + rig.traces
        assertEquals(
            "Stages: my_turn 1, opp_turn 1, ban 0, ready 0\nPicture: 2400x1080, read as 1x1\n" +
                "Match data: 2026-07-10 to 2026-12-02\nHero pictures: 875",
            DraftReportDetails.of(log.map(::logged).asSequence(), data, 875),
        )
    }

    @Test fun theDetailsAreThereBeforeTheFirstRun() {
        assertEquals(
            "Stages: my_turn 0, opp_turn 0, ban 0, ready 0\nPicture: unknown, read as unknown\nMatch data: unknown\nHero pictures: unknown",
            DraftReportDetails.of(emptySequence(), null, null),
        )
    }

    @Test fun namesAndUserLinesAreNotTakenOver() {
        val lines = listOf(
            "12:00:00.000 [INFO] stage my_turn", logged("pick opp card 1: c2000"), logged("unread me card 2: empty, closest none"),
        )
        assertTrue("c2000" !in DraftReportDetails.of(lines.asSequence(), data, 0))
        assertTrue("my_turn 0" in DraftReportDetails.of(lines.asSequence(), data, 0))
    }

    @Test fun theSessionStillWritesTheCaptureSize() {
        val session = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite/DraftSession.kt").readText()
        assertTrue("\"app=" in session && "\"capture \${capture.capW}x\${capture.capH} display " in session)
    }
}
