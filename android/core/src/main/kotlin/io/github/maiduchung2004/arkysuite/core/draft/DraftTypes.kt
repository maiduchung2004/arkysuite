package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.abs

const val CARDS = 5
const val PREBANS = 2

enum class Side(val key: String) {
    ME("me"),
    OPP("opp");

    val other: Side get() = if (this == ME) OPP else ME

    companion object {
        fun of(key: String?): Side? = entries.firstOrNull { it.key == key }
    }
}

enum class Stage(val key: String) {
    MY_TURN("my_turn"),
    OPP_TURN("opp_turn"),
    BAN("ban"),
    READY("ready");

    companion object {
        fun of(key: String?): Stage? = entries.firstOrNull { it.key == key }
    }
}

enum class CardState(val key: String) {
    EMPTY("empty"),
    DARK("dark"),
    HELD("held"),
    LOCKED("locked");

    companion object {
        fun of(key: String?): CardState? = entries.firstOrNull { it.key == key }
    }
}

enum class PreDraftScreen(val key: String) {
    VS("vs"),
    PREBAN("preban"),
    EMPTY_BOARD("empty_board");

    companion object {
        fun of(key: String?): PreDraftScreen? = entries.firstOrNull { it.key == key }
    }
}

enum class OpponentRank(val key: String) {
    SILVER("silver"),
    MASTER("master"),
    PLACEMENT("placement");

    companion object {
        fun of(key: String?): OpponentRank? = entries.firstOrNull { it.key == key }
    }
}

data class BySide<out T>(val me: T, val opp: T) {
    operator fun get(side: Side): T = if (side == Side.ME) me else opp

    companion object {
        fun <T> of(make: (Side) -> T): BySide<T> = BySide(make(Side.ME), make(Side.OPP))
    }
}

data class CardReading(
    val hero: String?,
    val state: CardState = CardState.EMPTY,
    val guess: String? = null,
    val score: Double = 0.0,
    val gap: Double = 0.0,
    val gain: Double = 0.0,
    val dimmed: Boolean = false,
)

data class PrebanReading(
    val hero: String?,
    val guess: String? = null,
    val score: Double = 0.0,
    val gap: Double = 0.0,
    val gain: Double = 0.0,
)

data class BoardReading(
    val stage: Stage,
    val cards: BySide<List<CardReading>>,
    val prebans: List<PrebanReading>?,
    val stageScore: Double = 1.0,
)

data class ScreenReading(
    val screen: PreDraftScreen?,
    val firstPick: Side?,
    val rank: OpponentRank?,
) {
    companion object {
        val NOTHING = ScreenReading(null, null, null)
    }
}

sealed class DraftSlot {
    abstract val side: Side

    data class Pick(override val side: Side, val card: Int) : DraftSlot()
    data class Preban(override val side: Side, val place: Int) : DraftSlot()
}

data class Board(
    val firstPick: Side? = null,
    val picks: BySide<List<String?>> = BySide.of { List(CARDS) { null } },
    val prebans: BySide<List<String?>> = BySide.of { List(PREBANS) { null } },
    val banned: BySide<Int?> = BySide(null, null),
    val stage: Stage? = null,
    val readAt: Double = 0.0,
    val changedAt: Double = 0.0,
    val upcoming: Boolean = false,
)

data class MatchContext(
    val myGrade: String? = null,
    val oppGrade: String? = null,
    val rule: String? = null,
    val owned: Set<String> = emptySet(),
)

data class Phrase(val key: String, val args: List<String> = emptyList())

data class LabelReading(val stage: Stage?, val score: Double, val offCentre: Double = 0.0) {
    val isInPlace: Boolean get() = stage != null && abs(offCentre) <= MOST_OFF_CENTRE

    private companion object {
        const val MOST_OFF_CENTRE = 5.0
    }
}

data class PickTurn(val side: Side, val card: Int, val number: Int)

enum class AdviceKind(val key: String) {
    PREBAN("preban"),
    PICK("pick"),
    OPP_PICK("opp_pick"),
    BAN("ban"),
    WAIT("wait"),
    PREPARE("prepare");

    companion object {
        fun of(key: String?): AdviceKind? = entries.firstOrNull { it.key == key }
    }
}

sealed class AdviceRow {
    abstract val hero: String

    data class Preban(
        override val hero: String,
        val first: Double,
        val second: Double,
        val firstText: String,
        val secondText: String,
    ) : AdviceRow()

    data class Pick(
        override val hero: String,
        val share: Double,
        val winChange: Double,
        val winChangeText: String,
        val matches: Int,
        val sample: Phrase?,
        val threat: Phrase,
        val topReason: Phrase?,
    ) : AdviceRow()

    data class Ban(
        override val hero: String,
        val share: Double,
        val winChange: Double,
        val winChangeText: String,
        val matches: Int,
        val sample: Phrase?,
        val win: Double,
        val winText: String,
        val reason: Phrase?,
    ) : AdviceRow()
}

data class ReplyAdvice(val hero: String, val share: Double)

data class DraftAdvice(
    val kind: AdviceKind,
    val title: Phrase? = null,
    val lead: Phrase? = null,
    val notes: List<Phrase> = emptyList(),
    val rows: List<AdviceRow> = emptyList(),
    val mates: List<List<String>> = emptyList(),
    val matesTitle: Phrase? = null,
    val replies: List<ReplyAdvice> = emptyList(),
    val nextTurn: PickTurn? = null,
    val unread: List<PickTurn> = emptyList(),
)

interface DraftReader {
    fun label(canon: Img): LabelReading

    fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading?

    fun endLook(): Int = 0
}

interface PreDraftReader {
    fun read(canon: Img, stage: Stage?): ScreenReading
}

interface DraftAdviser {
    fun view(board: Board?, context: MatchContext): DraftAdvice
}
