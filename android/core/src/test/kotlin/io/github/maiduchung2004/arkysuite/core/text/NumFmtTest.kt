package io.github.maiduchung2004.arkysuite.core.text

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.util.Locale

class NumFmtTest {
    @Test fun compactNumber() {
        assertEquals("999,999" to false, NumFmt.compactNumber(999_999))
        assertEquals("1M" to false, NumFmt.compactNumber(1_000_000))
        assertEquals("1.5M" to false, NumFmt.compactNumber(1_500_000))
        assertEquals("1.2M" to true, NumFmt.compactNumber(1_234_567))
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

    @Test fun megabytesUseADotInEveryLanguage() {
        val before = Locale.getDefault()
        try {
            Locale.setDefault(Locale.forLanguageTag("vi"))
            assertEquals("8.87 MB", NumFmt.megabytes(8_870_431))
            assertEquals("0.01 MB", NumFmt.megabytes(9_600))
        } finally {
            Locale.setDefault(before)
        }
    }

    @Test fun wholeNumberInARange() {
        for ((text, value) in listOf("-10" to -10, " 0 " to 0, "-50" to -50, "50" to 50)) {
            assertEquals(value, NumFmt.parseWhole(text, -50..50))
            assertEquals(value, NumFmt.parseWhole(NumFmt.number(value.toLong()), -50..50))
        }
        for (text in listOf("", "-", "-51", "51", "1.5", "--5", "5-", "99999999999")) {
            assertNull(text, NumFmt.parseWhole(text, -50..50))
        }
    }
}
