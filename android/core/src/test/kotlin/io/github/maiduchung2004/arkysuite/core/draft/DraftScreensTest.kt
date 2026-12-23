package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.screen
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.abs
import kotlin.math.roundToInt
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class DraftScreensTest {
    @Test fun screensEqualThePc() {
        val cases = DraftTestData.json("screens")["screens"].objects()
        val screens = DraftScreens(DraftTestData.assets)
        var largest = 0.0
        for (case in cases) {
            val canon = DraftTestData.image(case["canon"] as String)
            assertEquals(screen(case["expected"]), screens.read(canon, Stage.of(case["stage"] as String?)), "${case["name"]}")
            val difference = abs(screens.vsLogoScore(canon) - case["vs_logo_score"].number())
            largest = maxOf(largest, difference)
        }
        println("${cases.size} screens, largest difference of the VS logo score $largest")
        assertTrue(largest < 1e-5)
    }

    @Test fun ranksInTheHeaderEqualThePc() {
        val cases = DraftTestData.json("screens")["headers"].objects()
        val screens = DraftScreens(DraftTestData.assets)
        for (case in cases) {
            val rank = screens.headerRank(DraftTestData.image(case["canon"] as String), Side.of(case["side"] as String)!!)
            assertEquals(case["rank"], rank?.key, "${case["name"]}")
        }
        println("${cases.size} rank headers")
    }

    @Test fun aRankWordEndsAtTheFirstGapWiderThanSixColumns() {
        DraftTestData.orSkip()
        val screens = DraftScreens(DraftTestData.assets)
        for ((rank, label) in DraftLayout.RANKS) {
            val word = DraftTestData.assets.label(label.key)
            val brightest = (0 until word.width).map { x -> (0 until word.height).maxOf { word.get(x, it) } }
            val background = (0 until word.width).flatMap { x -> (0 until word.height).map { word.get(x, it) } }.sorted()[word.width * word.height / 2]
            val lastInk = brightest.indices.last { brightest[it] - background > DraftScreens.RANK_CONTRAST * (brightest.max() - background) }
            fun read(nameStart: Int): OpponentRank? {
                val canon = Img(960, DraftLayout.HEIGHT, 3, ByteArray(960 * DraftLayout.HEIGHT * 3) { background.toByte() })
                val centre = DraftLayout.forWidth(canon.width).headerRank(Side.ME, label)
                val left = (centre.x - word.width / 2.0).roundToInt()
                val top = (centre.y - word.height / 2.0).roundToInt()
                for (y in 0 until word.height) for (x in 0 until nameStart + 20) {
                    val shade = if (x >= nameStart) 255 else if (x < word.width) word.get(x, y) else background
                    for (c in 0 until 3) canon.data[((top + y) * canon.width + left + x) * 3 + c] = shade.toByte()
                }
                return screens.headerRank(canon, Side.ME)
            }
            assertEquals(null, read(lastInk + DraftScreens.RANK_NAME_GAP), "$rank with a name six columns on")
            assertEquals(rank, read(lastInk + DraftScreens.RANK_NAME_GAP + 1), "$rank with a name seven columns on")
        }
    }

    @Test fun labelPicturesHaveTheSizesOfTheLayout() {
        DraftTestData.orSkip()
        for (label in ScreenLabel.entries) {
            val picture = DraftTestData.assets.label(label.key)
            assertEquals(label.width to label.height, picture.width to picture.height, label.key)
        }
    }
}
