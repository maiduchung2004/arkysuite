package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Test
import kotlin.test.assertEquals

class DraftWatchParityTest {
    private class KeptReadings(private val reader: DraftReader, private val screens: PreDraftReader) : DraftReader, PreDraftReader {
        private val labels = HashMap<Img, LabelReading>()
        private val seen = HashMap<Pair<Img, Stage?>, ScreenReading>()
        private val boards = HashMap<Pair<Img, BySide<List<String?>>?>, BoardReading?>()

        override fun label(canon: Img): LabelReading = labels.getOrPut(canon) { reader.label(canon) }

        override fun read(canon: Img, stage: Stage?): ScreenReading = seen.getOrPut(canon to stage) { screens.read(canon, stage) }

        override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? =
            boards.getOrPut(canon to known) { reader.read(canon, label, known) }
    }

    @Test fun picturesReadOnThePhoneGiveTheDraftsOfThePc() {
        DraftTestData.orSkip()
        val pictures = HashMap<String, Img>()
        val assets = DraftTestData.assets
        val readings = KeptReadings(DraftVision(DraftTemplatesParityTest.built, assets), DraftScreens(assets))
        val steps = DraftWatchReplay.compareWithThePc(readings, readings) { name -> pictures.getOrPut(name) { DraftTestData.image(name) } }
        println("watch: $steps steps with the readers of the phone, 0 differences")
        assertEquals(916, steps)
    }
}
