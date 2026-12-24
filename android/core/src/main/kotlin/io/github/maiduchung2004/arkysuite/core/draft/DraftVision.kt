package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import java.math.BigDecimal
import java.math.RoundingMode

class DraftVision(templates: DraftTemplates, assets: DraftAssets, firstStep: Boolean = true) : DraftReader {
    private val matchers = TemplateKind.entries.associateWith { DraftMatcher(templates[it], firstStep) }
    private val cardSlots = BySide.of { side ->
        List(CARDS) { card -> SlotMatcher(matchers.getValue(TemplateKind.card(side, card))) { it.cardCentre(side, card) } }
    }
    private val prebanSlots = DraftLayout.PREBAN_X.indices.map { place ->
        SlotMatcher(matchers.getValue(TemplateKind.PREBAN)) { it.prebanCentre(place) }
    }
    private val stageLabels = Stage.entries.associateWith { assets.label(it.key) }

    override fun label(canon: Img): LabelReading {
        val box = DraftLayout.forWidth(canon.width).region(DraftLayout.TURN_LABEL)
        val seen = Gray.bgr2grayRect(canon, box.x0, box.y0, box.x1, box.y1)
        if (seen.max() < DARKEST_LABEL_PEAK) return LabelReading(null, 0.0)
        val whole = Rect(0, 0, seen.width, seen.height)
        var best = LabelReading(null, 0.0)
        for ((stage, label) in stageLabels) {
            val matches = Ncc.matchMap(seen, label, whole)
            if (matches.data.isEmpty()) continue
            val (score, x) = Ncc.argmax(matches)
            if (score > best.score) best = LabelReading(stage, score.toDouble(), x + (label.width - seen.width) / 2.0)
        }
        return if (best.score >= LABEL_MIN) best else best.copy(stage = null)
    }

    override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? {
        val stage = label.stage ?: return null
        val cards = BySide.of { side -> List(CARDS) { card -> cardReading(cardMatch(canon, side, card, known?.get(side)?.get(card))) } }
        val prebans = if (stage == Stage.MY_TURN || stage == Stage.OPP_TURN) {
            DraftLayout.PREBAN_X.indices.map { prebanReading(prebanMatch(canon, it)) }
        } else {
            null
        }
        return BoardReading(stage, cards, prebans, rounded(label.score, 3))
    }

    override fun endLook(): Int = (cardSlots.me + cardSlots.opp + prebanSlots).sumOf { it.endLook() }

    fun cardMatch(canon: Img, side: Side, card: Int, known: String?): HeroMatch = cardSlots[side][card].match(canon, known)

    fun prebanMatch(canon: Img, place: Int): HeroMatch = prebanSlots[place].match(canon, null)

    private fun cardReading(match: HeroMatch): CardReading {
        val accepted = match.score >= HERO_MIN && match.gap >= HERO_GAP && match.gain >= CARD_GAIN_MIN
        val state = when {
            !accepted -> CardState.EMPTY
            match.gain >= CARD_GAIN_LOCKED -> CardState.LOCKED
            match.gain >= CARD_GAIN_HELD -> CardState.HELD
            else -> CardState.DARK
        }
        val dimmed = match.known != null && match.known.score >= DIM_MIN && match.known.gain < CARD_GAIN_HELD
        return CardReading(
            if (accepted) match.code else null, state, match.code,
            rounded(match.score, 3), rounded(match.gap, 3), rounded(match.gain, 2), dimmed,
        )
    }

    private fun prebanReading(match: HeroMatch): PrebanReading {
        val gapMin = if (match.score >= PREBAN_HIGH_SCORE) PREBAN_HIGH_SCORE_GAP else PREBAN_GAP
        val accepted = match.score >= PREBAN_MIN && match.gap >= gapMin && match.gain >= PREBAN_GAIN_MIN
        return PrebanReading(
            if (accepted) match.code else null, match.code, rounded(match.score, 3), rounded(match.gap, 3), rounded(match.gain, 2),
        )
    }

    private fun rounded(value: Double, digits: Int): Double = BigDecimal(value).setScale(digits, RoundingMode.HALF_EVEN).toDouble()

    companion object {
        const val DARKEST_LABEL_PEAK = 60
        const val LABEL_MIN = 0.75
        const val HERO_MIN = 0.80
        const val HERO_GAP = 0.05
        const val PREBAN_MIN = 0.80
        const val PREBAN_GAP = 0.08
        const val PREBAN_HIGH_SCORE = 0.97
        const val PREBAN_HIGH_SCORE_GAP = 0.06
        const val DIM_MIN = 0.50
        const val CARD_GAIN_MIN = 0.12
        const val CARD_GAIN_HELD = 0.36
        const val CARD_GAIN_LOCKED = 0.74
        const val PREBAN_GAIN_MIN = 0.76
    }
}
