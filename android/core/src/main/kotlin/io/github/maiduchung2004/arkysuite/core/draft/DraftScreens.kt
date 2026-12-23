package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs
import kotlin.math.floor

class DraftScreens(assets: DraftAssets) : PreDraftReader {
    private val labels = ScreenLabel.entries.associateWith { label ->
        assets.label(label.key).also { require(it.width == label.width && it.height == label.height) { "${label.key}: ${it.width}x${it.height}" } }
    }

    override fun read(canon: Img, stage: Stage?): ScreenReading {
        val layout = DraftLayout.forWidth(canon.width)
        return when {
            (stage == null || stage == Stage.READY) && isPrebanWindow(canon, layout) ->
                ScreenReading(PreDraftScreen.PREBAN, prebanFirstPick(canon, layout), null)
            stage != null -> {
                val emptyBoard = stage == Stage.READY && isEmptyBoard(canon, layout)
                ScreenReading(if (emptyBoard) PreDraftScreen.EMPTY_BOARD else null, null, headerRank(canon, Side.OPP))
            }
            isVsScreen(canon, layout) -> ScreenReading(PreDraftScreen.VS, vsFirstPick(canon, layout), vsRank(canon, layout))
            else -> ScreenReading.NOTHING
        }
    }

    fun headerRank(canon: Img, side: Side): OpponentRank? {
        val layout = DraftLayout.forWidth(canon.width)
        return rank(canon, layout, checkAfter = side == Side.ME, checkBefore = side == Side.OPP) { listOf(layout.headerRank(side, it)) }
    }

    fun vsLogoScore(canon: Img): Double {
        val layout = DraftLayout.forWidth(canon.width)
        return find(canon, layout, ScreenLabel.VS_LOGO, listOf(layout.spot(DraftLayout.VS_LOGO)), DraftLayout.WIDE_SLACK, ::redPart).score
    }

    private class Found(val score: Double, val x: Int, val y: Int)

    private fun find(
        canon: Img, layout: DraftLayout, label: ScreenLabel, centres: List<Spot>, slack: Int, plane: (Img, Rect) -> Img = ::greyPart,
    ): Found {
        var best = Found(0.0, 0, 0)
        for (area in layout.searchAreas(label, centres, slack)) {
            val seen = plane(canon, area)
            if (seen.width < label.width || seen.height < label.height || seen.max() < TEXT_PEAK_MIN) continue
            val (score, x, y) = Ncc.argmax(Ncc.matchMap(seen, labels.getValue(label), Rect(0, 0, seen.width, seen.height)))
            if (score > best.score) best = Found(score.toDouble(), area.x0 + x, area.y0 + y)
        }
        return best
    }

    private fun isPrebanWindow(canon: Img, layout: DraftLayout): Boolean {
        val title = layout.centredAndAtEdge(DraftLayout.PREBAN_TITLE)
        val time = layout.centredAndAtEdge(DraftLayout.PREBAN_TIME)
        return find(canon, layout, ScreenLabel.PREBAN_TITLE, title, DraftLayout.SLACK).score >= PREBAN_TEXT_MIN &&
            find(canon, layout, ScreenLabel.PREBAN_TIME, time, DraftLayout.SLACK).score >= PREBAN_TEXT_MIN
    }

    private fun prebanFirstPick(canon: Img, layout: DraftLayout): Side? {
        val pill = find(canon, layout, ScreenLabel.PREBAN_PILL, layout.centredAndAtEdge(DraftLayout.PREBAN_PILL), DraftLayout.SLACK)
        return if (pill.score >= PILL_MIN) Side.ME else null
    }

    private fun isVsScreen(canon: Img, layout: DraftLayout): Boolean =
        DraftLayout.VS_GAPS.all { greyPart(canon, layout.region(it)).mean() <= VS_GAP_MAX } && vsLogoScore(canon) >= VS_LOGO_MIN

    private fun vsFirstPick(canon: Img, layout: DraftLayout): Side? = Side.entries.filter { side ->
        val pill = layout.centredAndAtEdge(DraftLayout.VS_PILL[side])
        find(canon, layout, ScreenLabel.VS_PILL, pill, DraftLayout.WIDE_SLACK).score >= PILL_MIN
    }.singleOrNull()

    private fun vsRank(canon: Img, layout: DraftLayout): OpponentRank? =
        rank(canon, layout, checkAfter = true, checkBefore = true) { layout.centredAndAtEdge(DraftLayout.VS_RANK) }

    private fun isEmptyBoard(canon: Img, layout: DraftLayout): Boolean =
        DraftLayout.EMPTY_SLOTS.all { colourfulness(canon, layout.region(it)) <= EMPTY_SLOT_COLOUR_MAX }

    private fun colourfulness(canon: Img, slot: Rect): Double {
        val seen = canon.crop(slot.x0, slot.y0, slot.x1, slot.y1)
        var sum = 0L
        for (y in 0 until seen.height) for (x in 0 until seen.width) {
            val blue = seen.get(x, y, 0)
            val green = seen.get(x, y, 1)
            val red = seen.get(x, y, 2)
            sum += maxOf(blue, green, red) - minOf(blue, green, red)
        }
        return sum.toDouble() / (seen.width * seen.height)
    }

    private fun rank(
        canon: Img, layout: DraftLayout, checkAfter: Boolean, checkBefore: Boolean, centres: (ScreenLabel) -> List<Spot>,
    ): OpponentRank? = DraftLayout.RANKS.entries.firstOrNull { (_, label) ->
        val found = find(canon, layout, label, centres(label), DraftLayout.RANK_SLACK)
        if (found.score < RANK_MIN) return@firstOrNull false
        val template = labels.getValue(label)
        val end = found.x + label.width
        val rows = found.y until found.y + label.height
        val textAfter = greyPart(canon, Rect(found.x, rows.first, found.x + DraftLayout.RANK_MAX_WIDTH, rows.last + 1))
        val textBefore = greyPart(canon, Rect(end - DraftLayout.RANK_MAX_WIDTH, rows.first, end, rows.last + 1))
        (!checkAfter || endsLike(textAfter, template, fromRight = false)) && (!checkBefore || endsLike(textBefore, template, fromRight = true))
    }?.key

    private fun endsLike(text: Img, template: Img, fromRight: Boolean): Boolean =
        abs(textWidth(text, template.width, fromRight) - textWidth(template, template.width, fromRight)) <= RANK_WIDTH_SLACK

    private fun textWidth(text: Img, labelWidth: Int, fromRight: Boolean): Int {
        val background = median(text)
        val columns = DoubleArray(text.width) { column ->
            val x = if (fromRight) text.width - 1 - column else column
            (0 until text.height).maxOf { text.get(x, it) } - background
        }
        val peak = percentile(columns.copyOf(minOf(labelWidth, columns.size)), 0.95)
        if (peak < RANK_CONTRAST_MIN) return 0
        val ink = columns.indices.filter { columns[it] > RANK_CONTRAST * peak }
        val end = ink.zipWithNext().firstOrNull { (column, next) -> next - column > RANK_NAME_GAP }?.first ?: ink.last()
        return end - ink.first() + 1
    }

    private fun median(text: Img): Double {
        val sorted = IntArray(text.data.size) { text.data[it].toInt() and 0xFF }.apply { sort() }
        return (sorted[(sorted.size - 1) / 2] + sorted[sorted.size / 2]) / 2.0
    }

    private fun percentile(values: DoubleArray, share: Double): Double {
        val sorted = values.sortedArray()
        val place = (sorted.size - 1) * share
        val below = floor(place).toInt()
        val above = minOf(below + 1, sorted.size - 1)
        return sorted[below] + (sorted[above] - sorted[below]) * (place - below)
    }

    private fun greyPart(canon: Img, area: Rect): Img = Gray.bgr2grayRect(canon, area.x0, area.y0, area.x1, area.y1)

    private fun redPart(canon: Img, area: Rect): Img {
        val part = canon.crop(area.x0, area.y0, area.x1, area.y1)
        return Img(part.width, part.height, 1, ByteArray(part.width * part.height) { part.data[it * part.channels + 2] })
    }

    companion object {
        const val TEXT_PEAK_MIN = 40
        const val VS_LOGO_MIN = 0.72
        const val VS_GAP_MAX = 35.0
        const val PREBAN_TEXT_MIN = 0.80
        const val PILL_MIN = 0.90
        const val EMPTY_SLOT_COLOUR_MAX = 12.0
        const val RANK_MIN = 0.85
        const val RANK_WIDTH_SLACK = 3
        const val RANK_NAME_GAP = 6
        const val RANK_CONTRAST = 0.35
        const val RANK_CONTRAST_MIN = 25.0
    }
}
