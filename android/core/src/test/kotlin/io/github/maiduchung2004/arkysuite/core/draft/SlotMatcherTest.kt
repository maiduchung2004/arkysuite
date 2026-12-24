package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.random.Random
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import org.junit.Test

class SlotMatcherTest {
    private val random = Random(5)
    private val kind = TemplateKind.card(Side.ME, 0)
    private val codes = List(40) { "c%04d".format(1000 + it / 2) }
    private val matcher = DraftMatcher(
        TemplateSet(
            kind.width, kind.height, codes, random.nextBytes(codes.size * kind.width * kind.height * 3),
            random.nextBytes(codes.size * TemplateSet.maskBytes(kind.width, kind.height)),
        ),
        firstStep = true,
    )
    private val slot = slotMatcher()

    private fun slotMatcher() = SlotMatcher(matcher) { it.cardCentre(Side.ME, 0) }

    private fun picture(width: Int = 960) = Img(width, DraftLayout.HEIGHT, 3, random.nextBytes(width * DraftLayout.HEIGHT * 3))

    private fun Img.withOtherPixel(x: Int, y: Int): Img {
        val other = data.copyOf()
        other[(y * width + x) * channels] = (other[(y * width + x) * channels] + 90).toByte()
        return Img(width, height, channels, other)
    }

    private fun look(vararg cuts: Pair<Img, String?>): Int {
        for ((canon, known) in cuts) assertEquals(slotMatcher().match(canon, known), slot.match(canon, known))
        return slot.endLook()
    }

    @Test fun theSameWindowKeepsItsAnswer() {
        val canon = picture()
        assertEquals(listOf(0, 1, 1), List(3) { look(canon to null) })
    }

    @Test fun oneOtherByteInTheWindowIsMatchedAgain() {
        val canon = picture()
        val centre = DraftLayout.forWidth(canon.width).cardCentre(Side.ME, 0)
        look(canon to null)
        assertEquals(0, look(canon.withOtherPixel(centre.x.toInt(), centre.y.toInt()) to null))
        look(canon to null)
        assertEquals(1, look(canon.withOtherPixel(canon.width - 1, canon.height - 1) to null))
    }

    @Test fun anotherKnownHeroIsMatchedAgain() {
        val canon = picture()
        look(canon to null)
        assertEquals(0, look(canon to codes[3]))
        assertNotNull(slot.match(canon, codes[3]).known)
        assertEquals(1, slot.endLook())
        assertEquals(0, look(canon to codes[9]))
    }

    @Test fun twoCutsOfOneLookShareAnEqualWindow() {
        val canon = picture(1200)
        val cut = SideCut(8, 8).of(canon)
        assertEquals(1, look(canon to null, cut to null))
        assertEquals(2, look(canon to null, cut to null))
    }

    @Test fun twoCutsWithOtherWindowsAreBothKept() {
        val first = picture()
        val second = picture()
        assertEquals(0, look(first to null, second to null))
        assertEquals(2, look(first to null, second to null))
    }

    @Test fun onlyTheWindowsOfTheLastLookAreKept() {
        val canon = picture()
        look(canon to null)
        look(picture() to null)
        assertEquals(0, look(canon to null))
        slot.endLook()
        assertEquals(0, look(canon to null))
    }
}
