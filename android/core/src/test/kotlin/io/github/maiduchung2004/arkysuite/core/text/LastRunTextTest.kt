package io.github.maiduchung2004.arkysuite.core.text

import org.junit.Test
import kotlin.test.assertEquals

class LastRunTextTest {
    private fun bright(text: String) = LastRunText.numbers(text, LastRunText.reasonStart(text)).map { text.substring(it) }

    @Test fun picksWholeNumbersAndLeavesTheReason() {
        val text = "Summary: 400 refreshes \u00B7 1,200 Skystone \u00B7 2,760,000 gold\n" +
            "Covenant 5 \u00B7 Mystic 2 \u00B7 Friendship 0\n41m 48s \u00B7 Reached 400 refreshes."
        assertEquals(listOf("400", "1,200", "2,760,000", "5", "2", "0", "41", "48"), bright(text))
    }

    @Test fun aMinusBelongsToItsNumber() {
        fun numbers(text: String) = LastRunText.numbers(text).map { text.substring(it) }
        assertEquals(listOf("4", "-12"), numbers("4 battles · Morale -12"))
        assertEquals(listOf("4", "8"), numbers("4-8"))
        assertEquals(listOf("4"), numbers("4 battles · Morale —"))
    }

    @Test fun reasonAloneOnTheLastLineStaysPlain() {
        assertEquals(listOf("12", "24"), bright("12m 24s\nReached 120 refreshes."))
        assertEquals(emptyList(), bright("Reached 120 refreshes."))
    }

    @Test fun shortReasonDropsDetails() {
        assertEquals("Out of energy", LastRunText.shortReason("Out of energy (Leif limit reached or buy Leif is off)."))
        assertEquals("Battle failed", LastRunText.shortReason("Battle failed: stopped."))
    }

    @Test fun punctuationAfterANumberIsNotPartOfIt() {
        assertEquals(listOf("3", "9.5"), LastRunText.numbers("lost 3, 9.5.").map { "lost 3, 9.5.".substring(it) })
    }
}
