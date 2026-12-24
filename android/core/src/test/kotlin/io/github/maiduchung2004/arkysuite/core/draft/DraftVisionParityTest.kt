package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.heroes
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.list
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.reading
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import java.util.stream.Collectors
import kotlin.math.abs
import org.junit.Assume.assumeTrue
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class DraftVisionParityTest {
    private companion object {
        const val GAIN_BELOW_HERO_MIN = "gain where the score is below the limit"
        const val GAIN_BELOW_DIM_MIN = "gain of the known hero where its score is below the limit"
    }

    private val templates get() = DraftTemplatesParityTest.built

    private fun frames(): List<Map<String, Any?>> = DraftTestData.json("vision")["frames"].objects()

    private fun <T> eachFrame(read: (Map<String, Any?>) -> List<T>): List<T> =
        frames().parallelStream().map(read).collect(Collectors.toList()).flatten()

    private fun canon(frame: Map<String, Any?>): Img = DraftTestData.image(frame["canon"] as String)

    private fun name(frame: Map<String, Any?>, case: Map<String, Any?>): String =
        "${frame["name"]}${if (case["known"] == null) "" else " with known heroes"}"

    @Test fun picturesAreScaledLikeOnThePc() {
        val scaled = frames().filter { it["source"] != null }
        for (frame in scaled) {
            val source = DraftTestData.image(frame["source"] as String)
            val canon = Resize.areaU8(source, frame["width"].number().toInt(), DraftLayout.HEIGHT)
            assertEquals(frame["canon_md5"], canon.md5(), "${frame["name"]}")
        }
        assertEquals(8, scaled.size)
        for (frame in frames()) assertEquals(frame["canon_md5"], canon(frame).md5(), "${frame["name"]}")
    }

    @Test fun turnLabelsEqualThePc() {
        val vision = DraftVision(templates, DraftTestData.assets)
        var largest = 0.0
        for (frame in frames()) {
            val label = vision.label(canon(frame))
            assertEquals(frame["stage"], label.stage?.key, "${frame["name"]}")
            largest = maxOf(largest, abs(label.score - frame["stage_score"].number()))
        }
        println("turn label: largest score difference $largest")
        assertTrue(largest < 1e-5)
    }

    @Test fun aPictureSeenTwiceKeepsEveryWindow() {
        val vision = DraftVision(templates, DraftTestData.assets)
        val canon = canon(frames().first { it["stage"] == Stage.MY_TURN.key })
        val label = vision.label(canon)
        val reading = vision.read(canon, label, null)
        assertEquals(0, vision.endLook())
        assertEquals(reading, vision.read(canon, label, null))
        assertEquals(2 * CARDS + DraftLayout.PREBAN_X.size, vision.endLook())
    }

    @Test fun everyTemplateGivesThePcNumbers() {
        val vision = DraftVision(templates, DraftTestData.assets, firstStep = false)
        val differences = eachFrame { frame ->
            val canon = canon(frame)
            frame["readings"].objects().flatMap { case ->
                val known = case["known"]?.let(::heroes)
                val cards = Side.entries.flatMap { side -> (0 until CARDS).map { vision.cardMatch(canon, side, it, known?.get(side)?.get(it)) } }
                val pc = case["matches"].list().map { it.list() }
                val prebans = (0 until pc.size - cards.size).map { vision.prebanMatch(canon, it) }
                (cards + prebans).zip(pc).mapIndexed { slot, (match, expected) ->
                    val where = "${name(frame, case)} slot $slot"
                    assertEquals(expected[0], match.code, where)
                    assertEquals(expected[4] == null, match.known == null, where)
                    val differences = linkedMapOf("score" to match.score - expected[1].number(), "gap" to match.gap - expected[2].number())
                    val decides = expected[1].number() >= DraftVision.HERO_MIN
                    differences[if (decides) "gain" else GAIN_BELOW_HERO_MIN] = match.gain - expected[3].number()
                    match.known?.let {
                        differences["score of the known hero"] = it.score - expected[4].number()
                        val knownDecides = expected[4].number() >= DraftVision.DIM_MIN
                        differences[if (knownDecides) "gain of the known hero" else GAIN_BELOW_DIM_MIN] = it.gain - expected[5].number()
                    }
                    differences.mapValues { abs(it.value) }
                }
            }
        }
        for (what in differences.flatMap { it.keys }.distinct()) {
            val values = differences.mapNotNull { it[what] }
            println("largest difference of $what in ${values.size} of ${differences.size} cells: ${values.max()}")
            if (what != GAIN_BELOW_HERO_MIN && what != GAIN_BELOW_DIM_MIN) assertTrue(values.max() < 0.0008, "$what: ${values.max()}")
        }
    }

    @Test fun readingsWithEveryTemplateEqualThePc() = compareReadings(firstStep = false)

    @Test fun readingsWithTheFirstStepEqualThePc() = compareReadings(firstStep = true)

    private class Cell(val guess: String?, val score: Double, val gap: Double)

    private fun cells(reading: BoardReading): List<Cell> =
        Side.entries.flatMap { reading.cards[it] }.map { Cell(it.guess, it.score, it.gap) } +
            reading.prebans.orEmpty().map { Cell(it.guess, it.score, it.gap) }

    private fun compareReadings(firstStep: Boolean) {
        val vision = DraftVision(templates, DraftTestData.assets, firstStep)
        val cells = eachFrame { frame ->
            val canon = canon(frame)
            frame["readings"].objects().flatMap { case ->
                val pc = assertNotNull(reading(case["reading"]))
                val phone = assertNotNull(vision.read(canon, vision.label(canon), case["known"]?.let(::heroes)))
                val where = "${name(frame, case)}, first step $firstStep"
                assertEquals(pc.stage, phone.stage, where)
                assertEquals(pc.stageScore, phone.stageScore, where)
                assertEquals(pc.prebans?.map { it.hero }, phone.prebans?.map { it.hero }, where)
                for (side in Side.entries) {
                    assertEquals(pc.cards[side].map { listOf(it.hero, it.state, it.dimmed) }, phone.cards[side].map { listOf(it.hero, it.state, it.dimmed) }, "$where, $side")
                }
                if (!firstStep) assertEquals(cells(pc).map { it.guess }, cells(phone).map { it.guess }, where)
                cells(pc).zip(cells(phone))
            }
        }
        val passed = cells.filter { (pc, _) -> pc.score >= DraftVision.HERO_MIN }
        assertTrue(passed.all { (pc, phone) -> pc.guess == phone.guess && phone.gap >= pc.gap - 0.0011 })
        println("first step $firstStep: ${cells.size} cells, ${cells.count { (pc, phone) -> pc.guess != phone.guess }} other guesses, " +
            "largest gap difference ${passed.maxOf { (pc, phone) -> abs(pc.gap - phone.gap) }} in ${passed.size} cells with a passing score, " +
            "${cells.maxOf { (pc, phone) -> abs(pc.gap - phone.gap) }} in all")
    }

    private fun answers(reading: BoardReading?): Any? = reading?.let {
        listOf(it.stage, it.prebans?.map { preban -> preban.hero }) +
            Side.entries.map { side -> it.cards[side].map { card -> listOf(card.hero, card.state, card.dimmed) } }
    }

    private fun compareCalib(list: String, root: String): List<Pair<ScreenReading, BoardReading?>> {
        val folder = File(root)
        assumeTrue("no $root", folder.isDirectory)
        val vision = DraftVision(templates, DraftTestData.assets)
        val screens = DraftScreens(DraftTestData.assets)
        val pictures = DraftTestData.json("vision")[list].objects().filter { File(folder, it["file"] as String).isFile }
        assumeTrue("no picture of $list in $root", pictures.isNotEmpty())
        return pictures.map { pc ->
            val file = File(folder, pc["file"] as String)
            val picture = VisionFixtures.decode(file)
            val canon = Resize.areaU8(picture, Math.rint(picture.width * DraftLayout.HEIGHT.toDouble() / picture.height).toInt(), DraftLayout.HEIGHT)
            val label = vision.label(canon)
            assertEquals(pc["stage"], label.stage?.key, "$file")
            assertEquals(pc["stage_score"].number(), label.score, 1e-5, "$file")
            val screen = screens.read(canon, label.stage)
            assertEquals(DraftTestData.screen(pc), screen, "$file")
            val board = vision.read(canon, label, null)
            assertEquals(answers(reading(pc["reading"])), answers(board), "$file")
            screen to board
        }
    }

    @Test fun nothingIsReadInMenus() {
        for (read in compareCalib("menus", "../../calib/game_common")) assertEquals(ScreenReading.NOTHING to null, read)
    }

    @Test fun aRealDraftOnAWideScreenIsReadLikeOnThePc() {
        val boards = compareCalib("drafts", "../../draft-helper/calib").mapNotNull { it.second }
        val full = boards.filter { board -> Side.entries.sumOf { side -> board.cards[side].count { it.hero != null } } == 9 }
        assertTrue(full.size >= 2, "${boards.size} boards, ${full.size} with nine heroes")
    }
}
