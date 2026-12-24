package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.PictureAction.CHECK
import io.github.maiduchung2004.arkysuite.core.draft.PictureAction.DELETE
import io.github.maiduchung2004.arkysuite.core.draft.PictureAction.DOWNLOAD
import io.github.maiduchung2004.arkysuite.core.draft.PictureAction.RETRY
import io.github.maiduchung2004.arkysuite.core.draft.PictureAction.STOP
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Test

class HeroPictureCardTest {
    private val files = listOf("c1001_l.png", "c1002_l.png", "c1001_s.png", "c1002_s.png").map { HeroPicture(it, 100, "a".repeat(64)) }
    private val all = files.map { it.name }.toSet()
    private val none = stock()
    private val half = stock(setOf("c1001_l.png", "c1001_s.png"))

    private fun stock(present: Set<String> = emptySet(), hopeless: Set<String> = emptySet()) = HeroPictureStock(files, present, hopeless)

    private fun card(
        stock: HeroPictureStock?, end: DownloadEnd? = null, mustWait: Boolean = false, panelIsOpen: Boolean = false,
    ) = HeroPictureCard.of(PictureWork(stock, null, end, mustWait, panelIsOpen))

    private fun expect(card: HeroPictureCard, lines: List<PictureLine>, vararg buttons: PictureButton) {
        assertEquals(lines to buttons.toList(), card.lines to card.buttons)
    }

    @Test fun nothingCanBePressedBeforeTheFirstCheck() = expect(card(null), listOf(PictureLine.Checking))

    @Test fun matchDataCanChangeOnlyWhileNothingUsesThePictures() {
        val idle = PictureWork(half)
        assertTrue(idle.isIdle)
        for (busy in listOf(PictureWork(), idle.copy(progress = PictureProgress(1, 4)), idle.copy(checkingAgain = true), idle.copy(panelIsOpen = true))) {
            assertFalse(busy.isIdle, "$busy")
        }
    }

    @Test fun offersTheDownloadWithItsSize() =
        expect(card(none), listOf(PictureLine.NotDownloaded, PictureLine.ToDownload(4, 400)), PictureButton(DOWNLOAD))

    @Test fun aDownloadShowsHowFarItIsAndCanOnlyBeStopped() {
        for (known in listOf(null, none, half)) {
            val card = HeroPictureCard.of(PictureWork(known, PictureProgress(1, 4), DownloadEnd.FAILED, mustWait = true))
            expect(card, listOf(PictureLine.Downloading(1, 4)), PictureButton(STOP))
            assertEquals(PictureLine.Downloading(1, 4), card.progress)
        }
        assertNull(card(half).progress)
    }

    @Test fun aStoppedDownloadContinuesOrIsDeleted() {
        for (end in listOf(null, DownloadEnd.STOPPED)) {
            expect(card(half, end), listOf(PictureLine.Partial(2, 4), PictureLine.ToDownload(2, 200)), PictureButton(DELETE), PictureButton(DOWNLOAD))
        }
    }

    @Test fun aFailedDownloadSaysHowManyAreMissing() {
        expect(card(half, DownloadEnd.FAILED), listOf(PictureLine.Failed(2)), PictureButton(DELETE), PictureButton(RETRY))
        expect(card(none, DownloadEnd.FAILED), listOf(PictureLine.Failed(4)), PictureButton(RETRY))
    }

    @Test fun afterTooManyRequestsTryAgainWaits() {
        expect(card(half, DownloadEnd.LIMITED, mustWait = true), listOf(PictureLine.Limited), PictureButton(DELETE), PictureButton(RETRY, enabled = false))
        expect(card(half, DownloadEnd.LIMITED), listOf(PictureLine.Limited), PictureButton(DELETE), PictureButton(RETRY))
        expect(card(none, mustWait = true), listOf(PictureLine.Limited), PictureButton(RETRY, enabled = false))
    }

    @Test fun aWaitMeansNothingWhenThereIsNothingToDownload() =
        expect(card(stock(all), mustWait = true), listOf(PictureLine.Ready(4, 400)), PictureButton(DELETE))

    @Test fun tooLittleSpaceSaysHowMuchIsNeeded() = expect(
        card(half, DownloadEnd.NO_SPACE), listOf(PictureLine.NoSpace(200 + HeroPictureStock.TEMPLATE_BYTES)), PictureButton(DELETE), PictureButton(RETRY),
    )

    @Test fun completePicturesCanOnlyBeDeleted() {
        for (end in listOf(null, DownloadEnd.DONE)) expect(card(stock(all), end), listOf(PictureLine.Ready(4, 400)), PictureButton(DELETE))
    }

    @Test fun picturesThatNeverPassAreCountedByHero() = expect(
        card(stock(all - "c1002_l.png", setOf("c1002_l.png")), DownloadEnd.DONE), listOf(PictureLine.Ready(3, 300), PictureLine.Gaps(1)), PictureButton(DELETE),
    )

    @Test fun aSourceThatIsGoneCanBeTriedAgain() {
        val hopeless = setOf("c1001_s.png", "c1002_s.png")
        expect(card(stock(all - hopeless, hopeless), DownloadEnd.DONE), listOf(PictureLine.Gone), PictureButton(DELETE), PictureButton(RETRY))
        expect(card(stock(emptySet(), all)), listOf(PictureLine.Gone), PictureButton(RETRY))
    }

    @Test fun nothingIsDeletedUnderAnOpenPanel() {
        expect(
            card(stock(all), panelIsOpen = true), listOf(PictureLine.Ready(4, 400), PictureLine.PanelIsOpen), PictureButton(DELETE, enabled = false),
        )
        expect(card(none, panelIsOpen = true), listOf(PictureLine.NotDownloaded, PictureLine.ToDownload(4, 400)), PictureButton(DOWNLOAD))
    }

    @Test fun onlyAFullSetIsMarkedComplete() {
        val gap = stock(all - "c1002_l.png", setOf("c1002_l.png"))
        assertTrue(card(stock(all)).isComplete)
        assertTrue(card(stock(all), panelIsOpen = true).isComplete)
        for (other in listOf(null, none, half, gap)) assertFalse(card(other).isComplete)
        assertFalse(HeroPictureCard.of(PictureWork(stock(all), checkingAgain = true)).isComplete)
        assertFalse(HeroPictureCard.of(PictureWork(half, PictureProgress(2, 4))).isComplete)
    }

    @Test fun picturesOnThePhoneCanBeCheckedAgain() {
        for (known in listOf(half, stock(all))) {
            assertEquals(PictureButton(CHECK), card(known).check)
            assertEquals(PictureButton(CHECK, enabled = false), card(known, panelIsOpen = true).check)
            val checking = HeroPictureCard.of(PictureWork(known, checkingAgain = true))
            expect(checking, listOf(PictureLine.Checking))
            assertEquals(PictureButton(CHECK, enabled = false), checking.check)
        }
        for (known in listOf(null, none)) assertNull(card(known).check)
        assertNull(HeroPictureCard.of(PictureWork(half, PictureProgress(2, 4))).check)
    }

    @Test fun theStartChecksComeInTheOrderOfTheSpec() {
        val ready = DraftStartFacts(otherToolRuns = false, riskAccepted = true, overlayAllowed = true, PictureWork(stock(all)))
        assertEquals(DraftStartAnswer.READY, ready.answer())
        assertEquals(DraftStartAnswer.OTHER_TOOL_RUNS, ready.copy(otherToolRuns = true, riskAccepted = false, pictures = PictureWork()).answer())
        assertEquals(DraftStartAnswer.ONBOARDING, ready.copy(riskAccepted = false, pictures = PictureWork()).answer())
        assertEquals(DraftStartAnswer.ONBOARDING, ready.copy(overlayAllowed = false).answer())
        fun with(work: PictureWork) = ready.copy(pictures = work).answer()
        assertEquals(DraftStartAnswer.CHECKING_PICTURES, with(PictureWork()))
        assertEquals(DraftStartAnswer.DOWNLOADING_PICTURES, with(PictureWork(half, PictureProgress(2, 4))))
        assertEquals(DraftStartAnswer.ASK_FOR_PICTURES, with(PictureWork(none)))
        assertEquals(DraftStartAnswer.ASK_FOR_PICTURES, with(PictureWork(half, end = DownloadEnd.LIMITED)))
        assertEquals(DraftStartAnswer.PICTURES_LIMITED, with(PictureWork(half, end = DownloadEnd.LIMITED, mustWait = true)))
        assertEquals(DraftStartAnswer.PICTURES_GONE, with(PictureWork(stock(emptySet(), all))))
        assertEquals(DraftStartAnswer.READY, with(PictureWork(stock(all - "c1002_l.png", setOf("c1002_l.png")), mustWait = true)))
        assertEquals(DraftStartAnswer.READY, with(PictureWork(stock(all), panelIsOpen = true)))
    }
}
