package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.abs
import kotlin.math.roundToInt

data class SideCut(val left: Int, val right: Int) {
    fun of(picture: Img): Img = if (this == NONE) picture else picture.crop(left, 0, picture.width - right, picture.height)

    companion object {
        val NONE = SideCut(0, 0)
    }
}

internal class BoardPlace {
    private var width = 0
    private var ofLabel = SideCut.NONE
    private var ofCards = listOf(SideCut.NONE)
    private var lastShift = 0
    private var equalShifts = 0
    private val behind = HashMap<SideCut, Int>()

    val labelCut: SideCut get() = ofLabel
    val cardCut: SideCut get() = ofCards.first()
    val isCut: Boolean get() = ofLabel != SideCut.NONE

    fun forget() {
        stay(SideCut.NONE, listOf(SideCut.NONE))
    }

    fun label(picture: Img, isLocked: Boolean, read: (Img) -> LabelReading): LabelReading {
        if (picture.width != width) {
            forget()
            width = picture.width
        }
        var from = ofLabel
        var seen = read(from.of(picture))
        if (seen.stage == null && isCut) {
            from = SideCut.NONE
            seen = read(picture)
        }
        if (seen.stage == null || (seen.isInPlace && from == ofLabel)) {
            equalShifts = 0
            return seen
        }
        val shift = (from.left - from.right + 2 * (seen.offCentre - USUAL_OFF_CENTRE)).roundToInt()
        equalShifts = if (equalShifts > 0 && abs(shift - lastShift) <= SAME_SHIFT) equalShifts + 1 else 1
        lastShift = shift
        if (equalShifts < (if (isLocked) PROOF_WHEN_LOCKED else PROOF_WHILE_SEARCHING)) return seen
        moveTo(if (seen.isInPlace) 0 else shift)
        return read(ofLabel.of(picture))
    }

    fun cards(picture: Img, read: (Img) -> BoardReading?): BoardReading? {
        val best = ofCards.first()
        val reading = read(best.of(picture))
        if (ofCards.size == 1) return reading
        val rival = ofCards[1]
        val others = ofCards.drop(2)
        val rivalReading = read(rival.of(picture))
        val lead = heroes(reading) - heroes(rivalReading)
        val (winner, loser) = if (lead >= 0) best to rival else rival to best
        if (lead < 0) behind.clear()
        val missed = (behind[loser] ?: 0) + abs(lead)
        behind[loser] = missed
        ofCards = listOf(winner) + others + (if (missed >= CLEAR_LEAD) emptyList() else listOf(loser))
        return if (lead >= 0) reading else rivalReading
    }

    private fun heroes(reading: BoardReading?): Int =
        if (reading == null) 0 else Side.entries.sumOf { side -> reading.cards[side].count { it.hero != null } }

    private fun moveTo(shift: Int) {
        val bar = maxOf(0, (width - DraftLayout.MAX_CONTENT_W) / 2)
        val possible = listOf(bar, 0).map { SideCut(it + maxOf(0, shift), it + maxOf(0, -shift)) }.distinct()
            .filter { width - it.left - it.right >= NARROWEST }
        if (shift == 0 || possible.isEmpty()) forget() else stay(possible.first(), possible + SideCut.NONE)
    }

    private fun stay(label: SideCut, cards: List<SideCut>) {
        ofLabel = label
        ofCards = cards
        equalShifts = 0
        behind.clear()
    }

    private companion object {
        const val USUAL_OFF_CENTRE = 1.75
        const val SAME_SHIFT = 2
        const val PROOF_WHEN_LOCKED = 2
        const val PROOF_WHILE_SEARCHING = 3
        const val CLEAR_LEAD = 2
        const val NARROWEST = 960
    }
}
