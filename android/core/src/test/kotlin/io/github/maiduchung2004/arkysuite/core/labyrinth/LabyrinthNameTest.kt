package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import kotlin.math.max
import kotlin.math.min

class LabyrinthNameTest {
    private val vision = RealLabyrinthVision(LabyrinthAssets.shared)
    private val shownOn = mapOf(
        "area_select_tirel" to LabyrinthScreen.AREA_SELECT,
        "area_select_tirel_area2_unlocked" to LabyrinthScreen.AREA_SELECT,
        "team_setup_tirel" to LabyrinthScreen.TEAM,
        "popup_auto_assign" to LabyrinthScreen.TEAM,
    )
    private val covered = setOf(
        "team_setup_tirel_1280x720", "team_setup_tirel_1920x1080", "team_setup_tirel_2520x1080", "popup_auto_assign_1800x1080",
    )

    private fun lowerScore(img: Img, screen: LabyrinthScreen): Double {
        val s = vision.nameScores(img, screen)!!
        return min(max(s.titleA, s.titleB), max(s.nameA, s.nameB))
    }

    @Test
    fun namesAreConfirmedUnlessABannerCoversThem() {
        LabyrinthCalib.orSkip()
        val files = LabyrinthCalib.pictures(LabyrinthCalib.native).filter { LabyrinthCalib.state(it) in shownOn }
        assertEquals(60, files.size)
        val scores = LabyrinthCalib.each(files) { file ->
            val img = LabyrinthCalib.frame(file)
            val screen = shownOn.getValue(LabyrinthCalib.state(file))
            val lower = lowerScore(img, screen)
            assertEquals(file.name, lower >= LabyrinthLayout.NAME_MATCH, vision.namesConfirmed(img, screen))
            file.nameWithoutExtension to lower
        }.toMap()
        assertEquals(covered, scores.filterValues { it < LabyrinthLayout.NAME_MATCH }.keys)
        val clear = scores - covered
        assertEquals(56, clear.size)
        assertTrue("$clear", clear.values.min() >= 0.92)
        assertTrue("$scores", covered.maxOf { scores.getValue(it) } < 0.5)
    }

    @Test
    fun noOtherPictureIsConfirmed() {
        LabyrinthCalib.orSkip()
        val files = LabyrinthCalib.pictures(LabyrinthCalib.native, LabyrinthCalib.common)
        val scores = LabyrinthCalib.each(files) { file ->
            val img = LabyrinthCalib.frame(file)
            listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)
                .filter { shownOn[LabyrinthCalib.state(file)] != it }
                .map { "${file.name} as ${it.id}" to lowerScore(img, it) }
        }.flatten()
        assertEquals(2 * files.size - 60, scores.size)
        val highest = scores.maxBy { it.second }
        assertTrue("$highest", highest.second < 0.5)
    }

    @Test
    fun supporterListLooksLikeAreaSelectButIsNotConfirmed() {
        LabyrinthCalib.orSkip()
        val files = LabyrinthCalib.pictures(LabyrinthCalib.battle).filter { it.name.startsWith("select_supporter_") }
        assumeTrue("auto-repeat-battle/calib missing (local only): skipped", files.isNotEmpty())
        val screens = LabyrinthCalib.each(files) { file ->
            val img = LabyrinthCalib.frame(file)
            assertTrue(file.name, lowerScore(img, LabyrinthScreen.AREA_SELECT) < 0.5)
            vision.namesConfirmed(img, LabyrinthScreen.AREA_SELECT) to RealLabyrinthVision(LabyrinthAssets.shared).screen(img)
        }
        assertTrue(screens.none { it.first })
        assertTrue("$screens", screens.any { it.second == LabyrinthScreen.AREA_SELECT })
    }

    @Test
    fun onlyAreaSelectAndTeamSetupHaveNames() {
        val black = Img(LabyrinthLayout.PC_W, LabyrinthLayout.PC_H, 3, ByteArray(LabyrinthLayout.PC_W * LabyrinthLayout.PC_H * 3))
        for (screen in LabyrinthScreen.entries) {
            val named = screen == LabyrinthScreen.AREA_SELECT || screen == LabyrinthScreen.TEAM
            if (!named) assertNull(screen.id, vision.nameScores(black, screen))
            assertEquals(screen.id, false, vision.namesConfirmed(black, screen))
        }
    }

    @Test
    fun oneNameAloneIsNotEnough() {
        assertTrue(LabyrinthNameScores(0.2, 0.85, 0.85, 0.1).confirmed)
        assertEquals(false, LabyrinthNameScores(0.99, 0.99, 0.84, 0.1).confirmed)
        assertEquals(false, LabyrinthNameScores(0.84, 0.1, 0.99, 0.99).confirmed)
    }
}
