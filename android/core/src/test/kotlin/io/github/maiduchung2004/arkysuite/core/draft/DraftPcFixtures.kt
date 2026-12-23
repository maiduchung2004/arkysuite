package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.list
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.File
import java.util.zip.GZIPInputStream

object DraftPcFixtures {
    private val folder = File("../../draft-helper/tests/fixtures")

    fun json(name: String): Any? {
        val file = File(folder, name)
        val stream = file.inputStream().buffered().let { if (name.endsWith(".gz")) GZIPInputStream(it) else it }
        return MiniJson.parse(stream.use { String(it.readBytes(), Charsets.UTF_8) })
    }

    val reads: List<Pair<Double, BoardReading?>> by lazy {
        json("reads.json.gz").list().map { it.list() }.map { (t, reading) -> t.number() to DraftTestData.reading(reading) }
    }

    fun cards(heroes: List<String?>, state: CardState = CardState.LOCKED): List<CardReading> = List(CARDS) { at ->
        val hero = heroes.getOrNull(at)
        CardReading(hero, if (hero == null) CardState.EMPTY else state)
    }

    fun board(stage: Stage, me: List<String?> = emptyList(), opp: List<String?> = emptyList(), prebans: List<String?>? = null): BoardReading =
        BoardReading(stage, BySide(cards(me), cards(opp)), prebans?.map { PrebanReading(it) })

    fun DraftAdvice.shown(): DraftAdvice = copy(rows = rows.map { it.shown() }, replies = replies.map { it.copy(share = 0.0) })

    private fun AdviceRow.shown(): AdviceRow = when (this) {
        is AdviceRow.Preban -> copy(first = 0.0, second = 0.0)
        is AdviceRow.Pick -> copy(share = 0.0, winChange = 0.0)
        is AdviceRow.Ban -> copy(share = 0.0, winChange = 0.0, win = 0.0)
    }

    fun sizes(turns: Int, extra: Int = 0): BySide<Int> {
        val mover = if (turns % 2 == 0) Side.OPP else Side.ME
        return BySide.of { side ->
            val role = if (side == Side.OPP) PickRole.FIRST else PickRole.SECOND
            PickOrder.TURNS.take(turns).filter { it.first == role }.sumOf { it.second } + if (side == mover) extra else 0
        }
    }

    fun boardAfter(stage: Stage, turns: Int, extra: Int = 0): BoardReading {
        val sizes = sizes(turns, extra)
        return board(stage, List(sizes.me) { "c1%03d".format(it) }, List(sizes.opp) { "c2%03d".format(it) })
    }
}
