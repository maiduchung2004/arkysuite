package io.github.maiduchung2004.arkysuite.core.feedback

import io.github.maiduchung2004.arkysuite.core.feedback.ReportPictures.Picture
import java.time.ZoneId
import kotlin.test.assertEquals
import org.junit.Test

class ReportPicturesTest {
    private val reported = "20261223_180000"
    private val newest = "20261223_190000"
    private val older = "20261223_170000"
    private val runs = ReportRuns.choose(
        listOf(newest to "stop_user", reported to "err_not_shop", older to "stop_user")
            .map { (id, reason) -> mapOf("started" to id, "minutes" to "1.0", "stop_reason" to reason) },
        null, null, null, requireNotNull(ReportRuns.startMs("20261223_200000", ZoneId.of("UTC"))), ZoneId.of("UTC"),
    )

    private fun frame(run: String, n: Int, bytes: Long = 100_000) = Picture(run, "%04d_180102_error_-%d.00s.jpg".format(n, n), bytes)
    private fun raw(run: String, n: Int, bytes: Long = 100_000) = Picture(run, "%04d_180103_raw_err_not_shop.jpg".format(n), bytes)

    @Test fun stopPictureThenNewestFramesThenTheStopOfOtherRuns() {
        val stop = raw(reported, 3)
        val chosen = ReportPictures.choose(runs, listOf(
            frame(older, 1), raw(older, 2), frame(reported, 1), frame(reported, 4), stop, frame(reported, 2), frame(newest, 6), frame(newest, 7),
        ))
        assertEquals(listOf(stop, frame(reported, 4), frame(reported, 2), frame(reported, 1), frame(newest, 7), raw(older, 2)), chosen)
    }

    @Test fun atMostTwelve() {
        val chosen = ReportPictures.choose(runs, (1..40).map { frame(reported, it) } + raw(reported, 41) + raw(newest, 1))
        assertEquals(listOf(raw(reported, 41)) + (40 downTo 30).map { frame(reported, it) }, chosen)
    }

    @Test fun atMostThreeMillionBytesTogether() {
        val exact = ReportPictures.choose(runs, listOf(raw(reported, 9, 1_000_000), frame(reported, 8, 2_000_000), frame(reported, 7, 1)))
        assertEquals(3_000_000L, exact.sumOf { it.bytes })
        val skipped = ReportPictures.choose(runs, listOf(raw(reported, 9, 1_000_000), frame(reported, 8, 2_000_001), frame(reported, 7)))
        assertEquals(listOf(raw(reported, 9, 1_000_000), frame(reported, 7)), skipped)
    }

    @Test fun aReportedRunWithoutPicturesLeavesTheOtherStops() {
        assertEquals(listOf(raw(older, 2)), ReportPictures.choose(runs, listOf(frame(older, 1), raw(older, 2))))
        assertEquals(emptyList(), ReportPictures.choose(runs, emptyList()))
    }

    @Test fun anExplicitlySelectedRunIncludesOnlyItsOwnPictures() {
        val explicitRuns = ReportRuns.choose(
            listOf(newest to "stop_user", reported to "err_not_shop", older to "stop_user")
                .map { (id, reason) -> mapOf("started" to id, "minutes" to "1.0", "stop_reason" to reason) },
            null, null, null, requireNotNull(ReportRuns.startMs("20261223_200000", ZoneId.of("UTC"))), ZoneId.of("UTC"),
            selectedId = older,
        )
        val chosen = ReportPictures.choose(explicitRuns, listOf(frame(reported, 1), raw(reported, 2), frame(older, 3)))
        assertEquals(listOf(frame(older, 3)), chosen)
        assertEquals(emptyList(), ReportPictures.choose(explicitRuns, listOf(frame(reported, 1), raw(reported, 2))))
    }
}
