package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.ceil
import kotlin.math.floor

enum class ScreenLabel(val key: String, val width: Int, val height: Int) {
    VS_LOGO("vs_logo", 162, 119),
    VS_PILL("pill_vs", 106, 25),
    PREBAN_TITLE("preban_title", 183, 25),
    PREBAN_TIME("preban_time", 72, 21),
    PREBAN_PILL("pill_preban", 95, 23),
    RANK_SILVER("rank_silver", 40, 19),
    RANK_MASTER("rank_master", 49, 19),
    RANK_PLACEMENT("rank_placement", 107, 19),
}

enum class ReadGroup { TURN_LABEL, CARDS, PREBANS, OPPONENT_RANK, EMPTY_BOARD, PREBAN_WINDOW, VS_SCREEN }

data class ReadBox(val name: String, val group: ReadGroup, val rect: Rect)

private val READ_WHEN_THE_PANEL_CHANGES = setOf(ReadGroup.TURN_LABEL, ReadGroup.PREBAN_WINDOW)
private val READ_IN_A_DRAFT = setOf(ReadGroup.TURN_LABEL, ReadGroup.CARDS, ReadGroup.PREBANS, ReadGroup.OPPONENT_RANK)

enum class PanelZone(val keepsClearOf: Set<ReadGroup>, val staysOffWhenMoved: Set<ReadGroup>) {
    BUBBLE(ReadGroup.entries.toSet(), READ_WHEN_THE_PANEL_CHANGES),
    PRE_DRAFT_CARD(ReadGroup.entries.toSet(), READ_WHEN_THE_PANEL_CHANGES),
    LINE(ReadGroup.entries.toSet() - ReadGroup.VS_SCREEN, READ_IN_A_DRAFT),
    DRAFT_CARD(ReadGroup.entries.toSet() - ReadGroup.VS_SCREEN, READ_IN_A_DRAFT),
}

data class BaseBox(val x0: Double, val y0: Double, val x1: Double, val y1: Double) {
    fun touches(rect: Rect): Boolean = x0 <= rect.x1 && x1 >= rect.x0 && y0 <= rect.y1 && y1 >= rect.y0
}

data class Spot(val x: Double, val y: Double)

data class ReferenceBox(val x0: Int, val x1: Int, val anchor: Anchor, val y0: Int, val y1: Int)

data class ReferencePoint(val x: Int, val y: Int, val anchor: Anchor)

data class CardPatch(val x0: Int, val x1: Int, val y0: Int, val y1: Int) {
    val width: Int get() = DraftLayout.nearest((x1 - x0) * DraftLayout.UNIT)
    val height: Int get() = DraftLayout.nearest((y1 - y0) * DraftLayout.UNIT)
}

enum class TemplateKind(val key: String, val width: Int, val height: Int) {
    ME("me", DraftLayout.MY_CARD.width, DraftLayout.MY_CARD.height),
    ME_GUARD("me_guard", DraftLayout.MY_THIRD_CARD.width, DraftLayout.MY_THIRD_CARD.height),
    OPP("opp", DraftLayout.OPPONENT_CARD.width, DraftLayout.OPPONENT_CARD.height),
    OPP_GUARD("opp_guard", DraftLayout.OPPONENT_THIRD_CARD.width, DraftLayout.OPPONENT_THIRD_CARD.height),
    PREBAN("preban", DraftLayout.PREBAN_SIDE, DraftLayout.PREBAN_SIDE);

    companion object {
        fun card(side: Side, card: Int): TemplateKind = when (side) {
            Side.ME -> if (card == DraftLayout.THIRD_CARD) ME_GUARD else ME
            Side.OPP -> if (card == DraftLayout.THIRD_CARD) OPP_GUARD else OPP
        }
    }
}

class DraftLayout private constructor(val width: Int) {
    val readBoxes: List<ReadBox> by lazy(::allReadBoxes)
    private val bar: Double = maxOf(0.0, (width - MAX_CONTENT_W) / 2.0)

    fun x(referenceX: Double, anchor: Anchor): Double = when (anchor) {
        Anchor.LEFT -> bar + referenceX * UNIT
        Anchor.CENTER -> width / 2.0 + (referenceX - REFERENCE_WIDTH / 2) * UNIT
        Anchor.RIGHT -> width - bar - (REFERENCE_WIDTH - referenceX) * UNIT
    }

    fun region(box: ReferenceBox): Rect = Rect(
        nearest(x(box.x0.toDouble(), box.anchor)), nearest(box.y0 * UNIT), nearest(x(box.x1.toDouble(), box.anchor)), nearest(box.y1 * UNIT),
    )

    fun cardCentre(side: Side, card: Int): Spot {
        val patch = cardPatch(side, card)
        val anchor = if (side == Side.ME) Anchor.LEFT else Anchor.RIGHT
        return Spot(x((patch.x0 + patch.x1) / 2.0, anchor) - 0.5, (CARD_TOP[card] + (patch.y0 + patch.y1) / 2.0) * UNIT - 0.5)
    }

    fun prebanCentre(place: Int): Spot = Spot(x(PREBAN_X[place].toDouble(), Anchor.CENTER) - 0.5, PREBAN_Y * UNIT - 0.5)

    fun spot(point: ReferencePoint): Spot = Spot(x(point.x.toDouble(), point.anchor), point.y * UNIT)

    fun centredAndAtEdge(point: ReferencePoint): List<Spot> {
        val edgeX = if (point.anchor == Anchor.LEFT) point.x - SPARE_WIDTH else point.x + SPARE_WIDTH
        return listOf(Spot(x(point.x.toDouble(), Anchor.CENTER), point.y * UNIT), Spot(x(edgeX, point.anchor), point.y * UNIT))
    }

    fun headerRank(side: Side, label: ScreenLabel): Spot {
        val towardsName = if (side == Side.ME) 0.5 else -0.5
        val end = if (side == Side.ME) x(MY_RANK_START.toDouble(), Anchor.LEFT) else x(OPPONENT_RANK_END.toDouble(), Anchor.RIGHT)
        return Spot(end + towardsName * label.width, HEADER_RANK_Y * UNIT)
    }

    fun searchAreas(label: ScreenLabel, centres: List<Spot>, slack: Int): List<Rect> = centres.map { centre ->
        val x0 = maxOf(0, nearest(centre.x - label.width / 2.0) - slack)
        val y0 = maxOf(0, nearest(centre.y - label.height / 2.0) - slack)
        Rect(x0, y0, x0 + label.width + 2 * slack, y0 + label.height + 2 * slack)
    }.distinct()

    fun readBoxes(zone: PanelZone): List<ReadBox> = readBoxes.filter { it.group in zone.keepsClearOf }

    fun zone(zone: PanelZone, bubbleSize: Double): BaseBox = when (zone) {
        PanelZone.BUBBLE -> BaseBox(CLEAR_OF_THE_EDGE, BELOW_MY_CARDS, CLEAR_OF_THE_EDGE + bubbleSize, BELOW_MY_CARDS + bubbleSize)
        PanelZone.LINE -> BaseBox(0.0, BELOW_MY_CARDS, width / 2.0 - 202, BELOW_MY_CARDS + 81)
        PanelZone.DRAFT_CARD -> BaseBox(bar + 262, 90.0, width - bar - 476, 355.0)
        PanelZone.PRE_DRAFT_CARD -> BaseBox(bar + 100, 90.0, width / 2.0 - 138, 355.0)
    }

    private fun allReadBoxes(): List<ReadBox> {
        val out = ArrayList<ReadBox>()
        fun add(name: String, group: ReadGroup, rect: Rect) {
            out += ReadBox(name, group, rect)
        }
        fun addSearch(label: ScreenLabel, group: ReadGroup, centres: List<Spot>, slack: Int) {
            for (area in searchAreas(label, centres, slack)) add(label.key, group, area)
        }
        add("turn label", ReadGroup.TURN_LABEL, region(TURN_LABEL))
        for (side in Side.entries) for (card in 0 until CARDS) {
            val patch = cardPatch(side, card)
            add("${side.key} card ${card + 1}", ReadGroup.CARDS, windowAround(cardCentre(side, card), patch.width, patch.height))
        }
        for (place in PREBAN_X.indices) {
            add("pre-ban ${place + 1}", ReadGroup.PREBANS, windowAround(prebanCentre(place), PREBAN_SIDE, PREBAN_SIDE))
        }
        for (label in RANKS.values) {
            for (area in searchAreas(label, listOf(headerRank(Side.OPP, label)), RANK_SLACK)) {
                add(label.key, ReadGroup.OPPONENT_RANK, area)
                add("text before ${label.key}", ReadGroup.OPPONENT_RANK, Rect(area.x0 + label.width - RANK_MAX_WIDTH, area.y0, area.x1, area.y1))
            }
            for (area in searchAreas(label, centredAndAtEdge(VS_RANK), RANK_SLACK)) {
                val textStart = area.x0 + label.width - RANK_MAX_WIDTH
                val textEnd = minOf(width, area.x0 + 2 * RANK_SLACK + RANK_MAX_WIDTH)
                add("text around ${label.key}", ReadGroup.VS_SCREEN, Rect(textStart, area.y0, textEnd, area.y1))
            }
        }
        for (slot in EMPTY_SLOTS) add("empty slot", ReadGroup.EMPTY_BOARD, region(slot))
        addSearch(ScreenLabel.PREBAN_TITLE, ReadGroup.PREBAN_WINDOW, centredAndAtEdge(PREBAN_TITLE), SLACK)
        addSearch(ScreenLabel.PREBAN_TIME, ReadGroup.PREBAN_WINDOW, centredAndAtEdge(PREBAN_TIME), SLACK)
        addSearch(ScreenLabel.PREBAN_PILL, ReadGroup.PREBAN_WINDOW, centredAndAtEdge(PREBAN_PILL), SLACK)
        for (gap in VS_GAPS) add("dark strip", ReadGroup.VS_SCREEN, region(gap))
        addSearch(ScreenLabel.VS_LOGO, ReadGroup.VS_SCREEN, listOf(spot(VS_LOGO)), WIDE_SLACK)
        for (side in Side.entries) addSearch(ScreenLabel.VS_PILL, ReadGroup.VS_SCREEN, centredAndAtEdge(VS_PILL[side]), WIDE_SLACK)
        return out
    }

    private fun windowAround(centre: Spot, patchWidth: Int, patchHeight: Int): Rect {
        val w = patchWidth + 2 * REACH
        val h = patchHeight + 2 * REACH
        val x0 = floor(centre.x - (w - 1) / 2.0).toInt()
        val y0 = floor(centre.y - (h - 1) / 2.0).toInt()
        return Rect(x0, y0, x0 + w + 1, y0 + h + 1)
    }

    companion object {
        const val HEIGHT = ShopLayout.PC_H
        const val REFERENCE_WIDTH = 2000.0
        const val REFERENCE_HEIGHT = 1070.0
        const val UNIT = HEIGHT / REFERENCE_HEIGHT
        const val MAX_CONTENT_W = 1184
        private const val CLEAR_OF_THE_EDGE = 40.0
        private const val BELOW_MY_CARDS = 446.0
        private const val SPARE_WIDTH = (REFERENCE_WIDTH - REFERENCE_HEIGHT * 16 / 9) / 2

        val WIDE_ANCHORS: Map<String, Anchor> = mapOf("DRAFT" to Anchor.LEFT)

        const val REACH = 2
        const val THIRD_CARD = 2
        val CARD_TOP = listOf(180, 328, 477, 625, 774)
        const val ART_HEIGHT = 126
        const val ART_LEFT = 27
        const val ART_RIGHT = 1550
        val MY_CARD = CardPatch(60, 190, 14, 90)
        val MY_THIRD_CARD = CardPatch(100, 188, 11, 79)
        val OPPONENT_CARD = CardPatch(1390, 1520, 14, 90)
        val OPPONENT_THIRD_CARD = CardPatch(1372, 1474, 11, 79)

        val PREBAN_X = listOf(649, 732, 842, 925)
        const val PREBAN_Y = 1008
        const val PREBAN_DIAMETER = 75
        const val PREBAN_RADIUS = 27
        val PREBAN_SIDE: Int get() = nearest(2 * PREBAN_RADIUS * UNIT) or 1

        val TURN_LABEL = ReferenceBox(660, 915, Anchor.CENTER, 30, 84)

        const val SLACK = 6
        const val WIDE_SLACK = 10
        const val RANK_SLACK = 4
        const val RANK_MAX_WIDTH = 170

        val VS_LOGO = ReferencePoint(1012, 498, Anchor.CENTER)
        val VS_GAPS = listOf(
            ReferenceBox(735, 815, Anchor.CENTER, 267, 712), ReferenceBox(1190, 1268, Anchor.CENTER, 267, 712),
            ReferenceBox(18, 160, Anchor.LEFT, 267, 712), ReferenceBox(1836, 1980, Anchor.RIGHT, 267, 712),
        )
        val VS_PILL = BySide(ReferencePoint(475, 1008, Anchor.LEFT), ReferencePoint(1518, 1008, Anchor.RIGHT))
        val VS_RANK = ReferencePoint(1583, 125, Anchor.RIGHT)

        val PREBAN_TITLE = ReferencePoint(351, 134, Anchor.LEFT)
        val PREBAN_TIME = ReferencePoint(1474, 863, Anchor.RIGHT)
        val PREBAN_PILL = ReferencePoint(1708, 823, Anchor.RIGHT)

        val EMPTY_SLOTS = listOf(60 to 190, 1390 to 1520).flatMap { (x0, x1) ->
            listOf(196 to 286, 344 to 434, 493 to 583, 641 to 731, 790 to 880).map { (y0, y1) ->
                ReferenceBox(x0, x1, if (x0 < REFERENCE_WIDTH / 2) Anchor.LEFT else Anchor.RIGHT, y0, y1)
            }
        }

        const val MY_RANK_START = 158
        const val OPPONENT_RANK_END = 1427
        const val HEADER_RANK_Y = 72
        val RANKS: Map<OpponentRank, ScreenLabel> = linkedMapOf(
            OpponentRank.SILVER to ScreenLabel.RANK_SILVER,
            OpponentRank.MASTER to ScreenLabel.RANK_MASTER,
            OpponentRank.PLACEMENT to ScreenLabel.RANK_PLACEMENT,
        )

        fun forWidth(width: Int): DraftLayout = DraftLayout(width)

        fun cardPatch(side: Side, card: Int): CardPatch = when (side) {
            Side.ME -> if (card == THIRD_CARD) MY_THIRD_CARD else MY_CARD
            Side.OPP -> if (card == THIRD_CARD) OPPONENT_THIRD_CARD else OPPONENT_CARD
        }

        fun nearest(value: Double): Int = Math.rint(value).toInt()

        fun zonePixels(zone: PanelZone, geometry: Geometry, bubblePixels: Int): IntRect {
            val unit = geometry.content.h / geometry.captureScale / geometry.baseH
            val box = forWidth(geometry.baseW).zone(zone, bubblePixels / unit)
            val left = ceil(geometry.displayX(box.x0)).toInt()
            val top = ceil(geometry.displayY(box.y0)).toInt()
            val right = floor(geometry.displayX(box.x1)).toInt()
            val bottom = floor(geometry.displayY(box.y1)).toInt()
            if (zone == PanelZone.BUBBLE) return IntRect(left, bottom - bubblePixels, bubblePixels, bubblePixels)
            return IntRect(left, top, maxOf(0, right - left), maxOf(0, bottom - top))
        }

        fun readPixels(groups: Set<ReadGroup>, geometry: Geometry): List<IntRect> = forWidth(geometry.baseW).readBoxes.filter { it.group in groups }.map { box ->
            val left = floor(geometry.displayX(box.rect.x0.toDouble())).toInt()
            val top = floor(geometry.displayY(box.rect.y0.toDouble())).toInt()
            val right = ceil(geometry.displayX(box.rect.x1.toDouble())).toInt()
            val bottom = ceil(geometry.displayY(box.rect.y1.toDouble())).toInt()
            IntRect(left, top, right - left, bottom - top)
        }

        private fun Geometry.displayX(x: Double): Double = (content.x + x * content.w / baseW) / captureScale

        private fun Geometry.displayY(y: Double): Double = (content.y + y * content.h / baseH) / captureScale
    }
}
