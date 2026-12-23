package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import java.util.stream.Collectors
import java.util.stream.IntStream
import kotlin.math.roundToInt
import kotlin.random.Random
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class DraftMatcherParityTest {
    private val templates by lazy { DraftTemplatesParityTest.built }
    private val quick by lazy { DraftVision(templates, DraftTestData.assets) }
    private val whole by lazy { DraftVision(templates, DraftTestData.assets, firstStep = false) }

    private class Drawing(val canon: Img, val drawn: List<String?>)

    private fun Img.draw(set: TemplateSet, centre: Spot, shiftX: Int, shiftY: Int, hero: Int, other: Int, share: Double) {
        val left = (centre.x - (set.width - 1) / 2.0).roundToInt() + shiftX
        val top = (centre.y - (set.height - 1) / 2.0).roundToInt() + shiftY
        for (pixel in 0 until set.width * set.height) if (set.inside(hero, pixel)) {
            val at = ((top + pixel / set.width) * width + left + pixel % set.width) * 3
            for (c in 0 until 3) data[at + c] = (set.colour(hero, pixel, c) * share + set.colour(other, pixel, c) * (1 - share)).roundToInt().toByte()
        }
    }

    private fun drawing(seed: Int, mixed: Boolean): Drawing {
        val random = Random(seed)
        val canon = Img(960, DraftLayout.HEIGHT, 3, ByteArray(960 * DraftLayout.HEIGHT * 3) { 20 })
        val layout = DraftLayout.forWidth(canon.width)
        val places = Side.entries.flatMap { side -> (0 until CARDS).map { TemplateKind.card(side, it) to layout.cardCentre(side, it) } } +
            DraftLayout.PREBAN_X.indices.map { TemplateKind.PREBAN to layout.prebanCentre(it) }
        return Drawing(canon, places.map { (kind, centre) ->
            val set = templates[kind]
            val hero = random.nextInt(set.codes.size)
            canon.draw(
                set, centre, random.nextInt(-1, 2), random.nextInt(-1, 2), hero, random.nextInt(set.codes.size),
                if (mixed) random.nextDouble(0.5, 0.7) else 1.0,
            )
            set.codes[hero]
        })
    }

    private fun answers(vision: DraftVision, canon: Img): List<Any?> {
        val reading = vision.read(canon, LabelReading(Stage.MY_TURN, 1.0), null)!!
        return Side.entries.flatMap { reading.cards[it] }.map { it.hero to it.state } + reading.prebans!!.map { it.hero }
    }

    private fun heroes(vision: DraftVision, canon: Img): List<Any?> = answers(vision, canon).map { if (it is Pair<*, *>) it.first else it }

    private fun <T> each(count: Int, work: (Int) -> T): List<T> = IntStream.range(0, count).parallel().mapToObj(work).collect(Collectors.toList())

    @Test fun everyHeroIsFoundOnePixelFromItsPlace() {
        val wrong = each(BOARDS) { seed ->
            val board = drawing(seed, mixed = false)
            val read = heroes(quick, board.canon)
            val exact = if (read == board.drawn) read else heroes(whole, board.canon)
            read.indices.filter { read[it] != board.drawn[it] }.map { Triple(read[it], exact[it], board.drawn[it]) }
        }.flatten()
        println("shifted cards: ${wrong.size} of ${BOARDS * 14} not found, all refused without the first step too: $wrong")
        assertEquals(emptyList(), wrong.filter { (read, exact, _) -> read != null || exact != null })
        assertTrue(wrong.size <= BOARDS * 14 / 100, "$wrong")
    }

    @Test fun theFirstStepChangesNoAnswerOfMixedAndShiftedCards() {
        val pairs = each(MIXED_BOARDS) { seed -> drawing(seed, mixed = true).canon.let { answers(whole, it).zip(answers(quick, it)) } }.flatten()
        val refused = pairs.count { (pc, _) -> pc == null || (pc is Pair<*, *> && pc.first == null) }
        println("mixed cards: ${pairs.size}, $refused refused, ${pairs.count { it.first != it.second }} other answers with the first step")
        assertTrue(refused in pairs.size / 10..pairs.size * 9 / 10)
        assertEquals(emptyList(), pairs.filter { it.first != it.second })
    }

    private companion object {
        const val BOARDS = 600
        const val MIXED_BOARDS = 60
    }
}
