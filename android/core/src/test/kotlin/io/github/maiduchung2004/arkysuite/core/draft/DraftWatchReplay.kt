package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftPcFixtures.shown
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.heroes
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.int
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.test.assertEquals

object DraftWatchReplay {
    class Picture(val name: String) : Img(1, 1, 3, ByteArray(3))

    class RecordedReader : DraftReader, PreDraftReader {
        private val frames = DraftTestData.json("vision")["frames"].objects().associateBy { it["canon"] as String }
        private val screens = DraftTestData.json("screens")["screens"].objects()
        private val byPicture = screens.associate { it["canon"] as String to DraftTestData.screen(it["expected"]) }
        private val byFrame = screens.filter { (it["name"] as String).startsWith("real_") }
            .associate { "vision/${(it["name"] as String).removePrefix("real_")}_1280x720_canon.png" to DraftTestData.screen(it["expected"]) }

        private fun name(canon: Img): String = (canon as Picture).name

        override fun label(canon: Img): LabelReading {
            val seen = frames[name(canon)] ?: screens.first { it["canon"] == name(canon) }
            return LabelReading(Stage.of(seen["stage"] as String?), (seen["stage_score"] ?: seen["label_score"]).number())
        }

        override fun read(canon: Img, stage: Stage?): ScreenReading =
            byPicture[name(canon)] ?: byFrame[name(canon)] ?: ScreenReading.NOTHING

        override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? {
            val frame = frames[name(canon)] ?: return null
            val (unknown, all) = frame["readings"].objects().map { it["known"]?.let(::heroes) to DraftTestData.reading(it["reading"])!! }
            val cards = BySide.of { side ->
                List(CARDS) { card ->
                    val hero = known?.get(side)?.get(card)
                    (if (hero != null && hero == all.first!![side][card]) all else unknown).second.cards[side][card]
                }
            }
            return unknown.second.copy(cards = cards)
        }
    }

    fun compareWithThePc(reader: DraftReader, screens: PreDraftReader, picture: (String) -> Img): Int {
        val pcAdviser = DraftAdvisor(DraftTestData.assets)
        var compared = 0
        for (run in DraftTestData.json("watch")["runs"].objects()) {
            var answer: DraftAdvice? = null
            val adviserWithoutRanks = object : DraftAdviser {
                override fun view(board: Board?, context: MatchContext): DraftAdvice = pcAdviser.view(board, MatchContext()).also { answer = it }
            }
            val rig = DraftWatchRig(reader = reader, screens = screens, adviser = adviserWithoutRanks, heroes = DraftTestData.assets.heroes)
            var advice: DraftAdvice? = null
            for (step in run["steps"].objects()) {
                if ("correct" in step) {
                    rig.watch.tracker.correct(DraftTestData.slot(step["correct"] as String)!!, step["value"] as String?)
                    continue
                }
                val t = step["t"].number()
                val where = "${run["name"]} at $t"
                assertEquals(step["fast"], rig.step(picture(step["picture"] as String), t - rig.now), where)
                val draft = rig.watch.tracker.draft
                val lobby = rig.watch.lobbyWatch.lobby.takeIf { draft == null }
                assertEquals(
                    listOf(step["drafting"], step["stage"], step["first_pick"], step["rank"], step["time_left"]?.int()),
                    listOf(
                        draft != null, draft?.stage?.key, (if (draft != null) draft.firstPick else lobby?.firstPick)?.key,
                        (if (draft != null) draft.opponentRank else lobby?.opponentRank)?.key, rig.watch.tracker.timeLeft(t),
                    ),
                    where,
                )
                assertEquals(step["lobby"], rig.watch.lobbyWatch.lobby?.screen?.key, where)
                step["advice"]?.let { advice = DraftTestData.advice(it) }
                assertEquals(advice?.shown(), answer?.shown(), where)
                compared++
            }
        }
        return compared
    }
}
