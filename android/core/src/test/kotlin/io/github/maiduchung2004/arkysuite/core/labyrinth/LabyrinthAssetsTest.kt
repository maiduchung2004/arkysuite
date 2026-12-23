package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LabyrinthAssetsTest {
    private val assets = LabyrinthAssets.load()

    @Test
    fun allTemplatesLoad() {
        assertEquals(41, LabyrinthAssets.NAMES.toSet().size)
        assertEquals(8, LabyrinthAssets.NAME_PICTURES.toSet().size)
        assertEquals((LabyrinthAssets.NAMES + LabyrinthAssets.NAME_PICTURES).toSet(), assets.t.keys)
        for ((name, img) in assets.t) assertTrue(name, img.channels == 3 && img.width >= 20 && img.height >= 16)
    }

    @Test
    fun templatesAreThePicturesOfThePcTool() {
        val files = LabyrinthCalib.pictures(LabyrinthCalib.assets)
        assertEquals((LabyrinthAssets.NAMES + LabyrinthAssets.DIGITS).toSet(), files.map { it.nameWithoutExtension }.toSet())
        for (file in files) {
            if (file.nameWithoutExtension == LabyrinthAssets.DIGITS) continue
            assertEquals(file.name, VisionFixtures.decode(file).md5(), assets[file.nameWithoutExtension].md5())
        }
    }

    @Test
    fun everySearchedMarkHasATemplateThatFitsItsArea() {
        assertEquals((LabyrinthAssets.NAMES - setOf("topbar", "map_pin", "camp_bubble", "battle_auto_off")).toSet(), LabyrinthLayout.MARKS.keys)
        for ((name, zone) in LabyrinthLayout.MARKS + ("battle_auto_off" to LabyrinthLayout.BATTLE_AUTO_REGION)) {
            assertTrue(name, assets[name].width <= zone.rect.width && assets[name].height <= zone.rect.height)
        }
    }

    @Test
    fun namePicturesAreTheOnesOfTheExport() {
        val names = LabyrinthCalib.synthetic["names"].obj()
        assertEquals(LabyrinthAssets.NAME_PICTURES.toSet(), names.keys)
        for ((name, value) in names) {
            val img = assets[name]
            assertEquals(name, listOf(value.obj()["w"].int(), value.obj()["h"].int()), listOf(img.width, img.height))
            assertEquals(name, value.obj()["md5"], img.md5())
        }
    }

    @Test
    fun digitSheetKeepsItsGreyValues() {
        val digits = assets.digits
        assertEquals(listOf(80, 14, 1), listOf(digits.width, digits.height, digits.channels))
        assertEquals(146145, digits.data.sumOf { it.toInt() and 0xFF })
        assertEquals("b8d261b6beae661d5115efbeded047f4", digits.md5())
    }
}
