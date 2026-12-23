package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftPcFixtures.shown
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import kotlin.math.abs
import kotlin.math.max
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Test

class DraftAdvisorParityTest {
    private class Difference {
        var largest = 0.0
        var where = ""

        fun compare(name: String, pc: Double, phone: Double): Double {
            val difference = abs(pc - phone)
            if (difference > largest) {
                largest = difference
                where = name
            }
            return 0.0
        }
    }

    private val shares = Difference()
    private val wins = Difference()
    private val answers = Difference()

    private fun compareNumbers(name: String, pc: DraftAdvice, phone: DraftAdvice) {
        for ((want, got) in pc.rows.zip(phone.rows)) {
            if (want is AdviceRow.Preban && got is AdviceRow.Preban) {
                assertEquals(want.first to want.second, got.first to got.second, name)
            } else if (want is AdviceRow.Pick && got is AdviceRow.Pick) {
                shares.compare(name, want.share, got.share)
                wins.compare(name, want.winChange, got.winChange)
            } else if (want is AdviceRow.Ban && got is AdviceRow.Ban) {
                shares.compare(name, want.share, got.share)
                wins.compare(name, want.winChange, got.winChange)
                wins.compare(name, want.win, got.win)
            }
        }
        for ((want, got) in pc.replies.zip(phone.replies)) answers.compare(name, want.share, got.share)
    }

    @Test fun everyBoardGetsTheAdviceOfThePc() {
        val cases = DraftTestData.json("advisor")["cases"].objects()
        val adviser = DraftAdvisor(DraftTestData.assets)
        val different = ArrayList<String>()
        for (case in cases) {
            val name = case["name"] as String
            val pc = DraftTestData.advice(case["expected"])
            val phone = adviser.view(DraftTestData.board(case["board"]), DraftTestData.context(case["context"]))
            if (pc.shown() != phone.shown()) different += "$name\n  PC    ${pc.shown()}\n  phone ${phone.shown()}"
            compareNumbers(name, pc, phone)
        }
        println("adviser: ${cases.size} boards, ${different.size} different; largest difference: share ${shares.largest} (${shares.where}), " +
            "win ${wins.largest} (${wins.where}), reply ${answers.largest} (${answers.where})")
        assertTrue(different.isEmpty(), different.take(5).joinToString("\n"))
        assertTrue(cases.size > 500)
        assertTrue(max(shares.largest, max(wins.largest, answers.largest)) < 1e-5)
    }

    @Test fun sameAdviceTwiceForTheSameBoard() {
        val case = DraftTestData.json("advisor")["cases"].objects().first { it["expected"].obj()["kind"] == "opp_pick" }
        val adviser = DraftAdvisor(DraftTestData.assets)
        val board = DraftTestData.board(case["board"])
        adviser.view(board, MatchContext(owned = setOf(DraftTestData.assets.model.codes[0])))
        assertEquals(adviser.view(board, MatchContext()), DraftAdvisor(DraftTestData.assets).view(board, MatchContext()))
    }
}
