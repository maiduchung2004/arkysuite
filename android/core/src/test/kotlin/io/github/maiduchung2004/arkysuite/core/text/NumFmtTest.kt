package io.github.maiduchung2004.arkysuite.core.text

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Same rule as shared/numfmt.py compact_number (PC cases in secret-shop/tests/test_parse_int.py): PC and Android
 *  must show the same text. */
class NumFmtTest {
    @Test fun compactNumber() {
        assertEquals("999,999" to false, NumFmt.compactNumber(999_999))
        assertEquals("1M" to false, NumFmt.compactNumber(1_000_000))
        assertEquals("1.5M" to false, NumFmt.compactNumber(1_500_000))
        assertEquals("1.2M" to true, NumFmt.compactNumber(1_234_567))
        // round first, then move to the next unit when the rounded value reaches 1000
        assertEquals("999.9M" to true, NumFmt.compactNumber(999_949_999))
        assertEquals("1B" to true, NumFmt.compactNumber(999_950_000))
        assertEquals("1B" to true, NumFmt.compactNumber(999_999_999))
        assertEquals("1B" to false, NumFmt.compactNumber(1_000_000_000))
        assertEquals("6.4B" to true, NumFmt.compactNumber(6_442_450_941))
    }

    @Test fun numberAndParse() {
        assertEquals("35,382", NumFmt.number(35_382))
        assertEquals(0L, NumFmt.parseNumber(" "))
        assertEquals(1000L, NumFmt.parseNumber("1.000"))
        assertEquals(1000L, NumFmt.parseNumber("1 000"))
        assertNull(NumFmt.parseNumber("1,00"))
        assertNull(NumFmt.parseNumber("1.5M"))
    }
}
