package io.github.maiduchung2004.arkysuite.core.draft

import java.io.ByteArrayInputStream
import java.io.File
import javax.imageio.ImageIO
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import org.junit.Test

class HeroPixelsTest {
    @Test fun redAndBlueChangePlacesAndTheRestStays() {
        val rgba = byteArrayOf(1, 2, 3, 4, 5, 6, 7, 8, 99, 99, 9, 10, 11, 12, 13, 14, 15, 16)
        val image = HeroPixels.bgraFromRgba(rgba, 2, 2, rowBytes = 10)
        assertEquals(listOf(2, 2, 4), listOf(image.width, image.height, image.channels))
        assertContentEquals(byteArrayOf(3, 2, 1, 4, 7, 6, 5, 8, 11, 10, 9, 12, 15, 14, 13, 16), image.data)
        assertFailsWith<IllegalArgumentException> { HeroPixels.bgraFromRgba(rgba, 3, 2, rowBytes = 10) }
    }

    @Test fun aHeroPictureGivesThePixelsTheTemplatesAreMadeOf() {
        DraftTestData.orSkip()
        for (name in listOf("c1001_l.png", "c1001_s.png")) {
            val png = File("../draft-data/tests/pictures", name).readBytes()
            val picture = ImageIO.read(ByteArrayInputStream(png))
            val rgba = ByteArray(picture.width * picture.height * 4)
            for (y in 0 until picture.height) for (x in 0 until picture.width) {
                val argb = picture.getRGB(x, y)
                val at = (y * picture.width + x) * 4
                rgba[at] = (argb shr 16).toByte()
                rgba[at + 1] = (argb shr 8).toByte()
                rgba[at + 2] = argb.toByte()
                rgba[at + 3] = (argb shr 24).toByte()
            }
            val expected = DraftTestData.heroPicture(name)
            assertContentEquals(expected.data, HeroPixels.bgraFromRgba(rgba, picture.width, picture.height, picture.width * 4).data, name)
        }
    }
}
