package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assume.assumeTrue
import org.junit.Test

class MoraleReaderTest {
    private val sheet = LabyrinthAssets.shared.digits
    private val reader = MoraleReader(sheet)

    private fun written(text: String): List<MoraleReader.Glyph> = text.mapIndexed { i, ch ->
        MoraleReader.Glyph(48 + 10 * i, if (ch == '-') null else FImg(MoraleReader.GLYPH_W, MoraleReader.GLYPH_H,
            FloatArray(MoraleReader.GLYPH_W * MoraleReader.GLYPH_H) { p ->
                sheet.get(ch.digitToInt() * MoraleReader.GLYPH_W + p % MoraleReader.GLYPH_W, p / MoraleReader.GLYPH_W) / 255f
            }))
    }

    @Test
    fun labelledPictures() {
        val files = LabyrinthCalib.pictures(LabyrinthCalib.morale)
        assumeTrue("auto-labyrinth/calib missing (local only): skipped", files.isNotEmpty())
        assertEquals(34, files.size)
        assertEquals(17, files.count { it.name.startsWith("-") })
        for (file in files) {
            val img = VisionFixtures.decode(file)
            assertEquals(file.name, LabyrinthCalib.state(file).toInt(), reader.value(reader.glyphs(img, Rect(0, 0, img.width, img.height))))
        }
    }

    @Test
    fun everyValueInRange() {
        for (value in -MoraleReader.MAX_MORALE..MoraleReader.MAX_MORALE) assertEquals(value, reader.value(written("$value")))
    }

    @Test
    fun valuesOutOfRangeAreNotRead() {
        for (value in listOf(51, 60, 99, -51, -99)) assertNull("$value", reader.value(written("$value")))
    }

    @Test
    fun threeDigitsOrNoneAreNotRead() {
        for (text in listOf("123", "012", "-100", "000", "-", "")) assertNull(text, reader.value(written(text)))
    }
}
