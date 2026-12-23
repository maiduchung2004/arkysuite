package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.list
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import kotlin.test.assertEquals
import kotlin.test.assertNotSame
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue
import org.junit.Test

class LobbyWatchTest {
    private val vs = ScreenReading(PreDraftScreen.VS, Side.ME, OpponentRank.SILVER)
    private val silentVs = ScreenReading(PreDraftScreen.VS, null, null)

    private fun LobbyWatch.see(screen: ScreenReading, from: Double, seconds: Double) {
        for (tick in 0 until (seconds * 4).toInt()) feed(from + tick / 4.0, screen)
    }

    @Test fun everyRecordedRunEqualsThePc() {
        var steps = 0
        for ((run, recorded) in DraftTestData.json("lobby")["runs"].list().withIndex()) {
            val watch = LobbyWatch()
            val lobbies = ArrayList<Lobby>()
            var draft = TrackedDraft(0.0)
            var t = 0.0
            for ((at, step) in recorded.objects().withIndex()) {
                val name = "run $run step $at"
                when (step["do"]) {
                    "started" -> {
                        draft = TrackedDraft(t)
                        watch.started(draft)
                    }
                    "follow" -> watch.follow(draft)
                    else -> {
                        t = step["t"].number()
                        watch.feed(t, DraftTestData.screen(step["seen"]))
                    }
                }
                val lobby = watch.lobby
                if (lobby != null && lobbies.none { it === lobby }) lobbies += lobby
                val shown = lobby?.let {
                    listOf(lobbies.indexOfFirst { known -> known === it }.toLong(), it.last, it.screen.key, it.firstPick?.key, it.opponentRank?.key)
                }
                val pc = step["lobby"]?.obj()?.let { listOf(it["number"], it["last"].number(), it["screen"], it["first_pick"], it["rank"]) }
                assertEquals(pc, shown, name)
                val read = step["draft"].obj()
                assertEquals(read["label_first"] to read["rank"], draft.labelFirstPick?.key to draft.opponentRank?.key, name)
                steps++
            }
        }
        assertTrue(steps > 2_000)
    }

    @Test fun labelFollowsIntoTheDraftAndIsForgottenWithoutOne() {
        val once = LobbyWatch().apply { feed(0.0, vs) }
        assertEquals(null to null, once.lobby!!.firstPick to once.lobby!!.opponentRank)
        once.feed(0.25, vs)
        assertEquals(Side.ME to OpponentRank.SILVER, once.lobby!!.firstPick to once.lobby!!.opponentRank)
        val draft = TrackedDraft(10.0)
        once.started(draft)
        assertEquals(Triple(Side.ME, OpponentRank.SILVER, null), Triple(draft.labelFirstPick, draft.opponentRank, once.lobby))

        val left = LobbyWatch().apply { see(vs, 0.0, 2.0) }
        left.see(ScreenReading.NOTHING, 2.0, LobbyWatch.LOBBY_KEPT - 1)
        assertEquals(Side.ME, left.lobby!!.firstPick)
        left.see(ScreenReading.NOTHING, 2 + LobbyWatch.LOBBY_KEPT, 1.0)
        assertNull(left.lobby)
    }

    @Test fun aSecondVsScreenIsAnotherMatch() {
        for ((away, same) in listOf(0.25 to true, 4.75 to true, 5.0 to false, 15.0 to false)) {
            val watch = LobbyWatch().apply { see(vs, 0.0, 3.0) }
            val lobby = watch.lobby
            watch.see(ScreenReading.NOTHING, 3.0, away)
            watch.see(silentVs, 3 + away, 2.0)
            if (same) assertSame(lobby, watch.lobby) else assertNotSame(lobby, watch.lobby)
            assertEquals(if (same) Side.ME else null, watch.lobby!!.firstPick)
        }
        val afterPreban = LobbyWatch().apply { see(vs, 0.0, 2.0) }
        afterPreban.see(ScreenReading(PreDraftScreen.PREBAN, null, null), 2.0, 2.0)
        assertEquals(Side.ME, afterPreban.lobby!!.firstPick)
        afterPreban.see(silentVs, 5.0, 2.0)
        assertEquals(null to null, afterPreban.lobby!!.firstPick to afterPreban.lobby!!.opponentRank)
    }

    @Test fun rankIsReadDuringTheDraftToo() {
        val watch = LobbyWatch()
        val draft = TrackedDraft(0.0)
        watch.started(draft)
        val seen = listOf(OpponentRank.MASTER, null, OpponentRank.MASTER, OpponentRank.MASTER, null, null)
        val known = seen.withIndex().map { (tick, rank) ->
            watch.feed(tick / 4.0, ScreenReading(null, null, rank))
            watch.follow(draft)
            draft.opponentRank
        }
        assertEquals(listOf(null, null, null, OpponentRank.MASTER, OpponentRank.MASTER, OpponentRank.MASTER), known)
    }
}
