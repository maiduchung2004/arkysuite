package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LabyrinthStartPictureTest {
    private val vision = RealLabyrinthVision(LabyrinthAssets.shared)

    private fun Img.map(change: (Int, Int, Int) -> Int): Img = Img(width, height, channels, ByteArray(data.size) { i ->
        val pixel = i / channels
        change(pixel % width, pixel / width, data[i].toInt() and 0xFF).toByte()
    })

    private fun change(a: Img, b: Img): Double = vision.meanAbsDiff(vision.teamPower(a), vision.teamPower(b))

    @Test fun onlyTheSameBrightTeamSetupMayBeStartedAgain() {
        LabyrinthCalib.orSkip()
        val files = LabyrinthCalib.pictures(LabyrinthCalib.native).filter { LabyrinthCalib.state(it) == "team_setup_tirel" }
        assertEquals(15, files.size)
        for (file in files) {
            val team = LabyrinthCalib.frame(file)
            assertEquals(file.name, LabyrinthScreen.TEAM, vision.screen(team))
            val noisy = team.map { x, y, value -> (value + (x + y) % 3 - 1).coerceIn(0, 255) }
            assertTrue(file.name, change(team, noisy) < LabyrinthLayout.TEAM_POWER_DIFF)
            for (light in listOf(97, 90, 70, 50, 0)) {
                val dim = team.map { _, _, value -> value * light / 100 }
                assertTrue("${file.name} $light", change(team, dim) >= LabyrinthLayout.TEAM_POWER_DIFF)
            }
            val area = LabyrinthLayout.forWidth(team.width).region(LabyrinthLayout.TEAM_POWER_REGION)
            val otherDigit = team.map { x, y, value -> if (x in area.x0 + 20..area.x0 + 36 && y in area.y0..area.y1) 20 else value }
            assertTrue(file.name, change(team, otherDigit) >= LabyrinthLayout.TEAM_POWER_DIFF)
        }
    }
}
