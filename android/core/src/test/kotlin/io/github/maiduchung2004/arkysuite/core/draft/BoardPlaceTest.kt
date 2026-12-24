package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

class BoardPlaceTest {
    private val folder = File("../../draft-helper/calib/epic_seven_1.0.1053")

    private fun picture(name: String): Img = VisionFixtures.decode(File(folder, "${name}_2400x1080.png"))

    private fun canon(picture: Img): Img =
        FrameNormalizer().normalize(picture, GeometrySearch.fullHeight(picture.width, picture.height, 1.0), needHudAlt = false)

    private fun Img.withGameBetween(left: Int, right: Int): Img {
        val out = Img(width, height, channels, ByteArray(data.size))
        fun move(columns: IntRange, by: Int) {
            val first = maxOf(columns.first, -by)
            val count = minOf(columns.last + 1, width - by) - first
            for (y in 0 until height) data.copyInto(out.data, (y * width + first + by) * channels, (y * width + first) * channels, (y * width + first + count) * channels)
        }
        val leftBy = left - SIDE_BAR
        val rightBy = right - (width - SIDE_BAR)
        move(620 until 1720, (leftBy + rightBy) / 2)
        move(SIDE_BAR until 600, leftBy)
        move(1740 until width - SIDE_BAR, rightBy)
        return out
    }

    private fun heroes(reading: BoardReading?, side: Side): List<String?> = reading?.cards?.get(side)?.map { it.hero } ?: List(CARDS) { null }

    @Test fun aBoardPushedAsideByACameraIsReadAfterAPreDraftScreenLockedTheWholeScreen() {
        assumeTrue("no pictures of a real draft", folder.isDirectory)
        val vision = DraftVision(DraftTemplatesParityTest.built, DraftTestData.assets)
        val screens = DraftScreens(DraftTestData.assets)
        val vs = canon(picture("vs_first_me"))
        val boards = listOf("draft_my_turn_3", "draft_opp_turn_3", "draft_ban", "draft_ready").map(::picture)
        val expected = boards.map { board -> canon(board).let { vision.read(it, vision.label(it), null)!! } }
        val usual = DraftWatchRig(reader = vision, screens = screens, heroes = DraftTestData.assets.heroes)
        for (picture in listOf(vs) + boards.map(::canon)) repeat(POLLS) { usual.step(picture) }
        val unmoved = usual.watch.tracker.draft!!.board().picks
        assertEquals(emptyList(), usual.traces.filter { it.startsWith("board cut") })
        val report = StringBuilder()
        for ((left, right) in listOf(60 to 2384, 80 to 2384, 104 to 2384, 120 to 2384, 60 to 2400, 104 to 2400, 16 to 2296, 0 to 2296)) {
            val moved = boards.map { canon(it.withGameBetween(left, right)) }
            val before = moved.map { vision.read(it, vision.label(it), null) }
            val seen = ArrayList<BoardReading?>()
            val recorder = object : DraftReader by vision {
                override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? = vision.read(canon, label, known).also { seen += it }
            }
            val rig = DraftWatchRig(reader = recorder, screens = screens, heroes = DraftTestData.assets.heroes)
            repeat(3) { rig.step(vs) }
            assertEquals(PanelState.VS, rig.view.state)
            val after = moved.map { board ->
                repeat(POLLS) { rig.step(board) }
                seen.clear()
                rig.step(board)
                seen.maxByOrNull { reading -> Side.entries.sumOf { side -> heroes(reading, side).count { it != null } } }
            }
            val where = "game from $left to $right"
            assertEquals(expected.map { it.stage }, after.map { it?.stage }, where)
            for (side in Side.entries) assertEquals(expected.map { heroes(it, side) }, after.map { heroes(it, side) }, "$where, ${side.key}")
            assertTrue(before[1] == null, where)
            assertEquals(unmoved, rig.watch.tracker.draft?.board()?.picks, where)
            fun line(readings: List<BoardReading?>) = readings.joinToString { "${it?.stage?.key} ${heroes(it, Side.ME).count { hero -> hero != null }}+${heroes(it, Side.OPP).count { hero -> hero != null }}" }
            report.append("$where\n  before ${line(before)}\n  after  ${line(after)}\n  ${rig.traces.filter { it.startsWith("board cut") }}\n")
        }
        println(report)
    }

    @Test fun aRealDraftBesideACameraIsReadToTheEnd() {
        val names = listOf(
            "preban_first_me", "draft_my_turn", "draft_opp_turn", "draft_my_turn_2", "draft_opp_turn_2", "draft_my_turn_3", "draft_opp_turn_3", "draft_ban", "draft_ready",
        ).map { "${it}_aside" }
        assumeTrue("no pictures of a real draft beside a camera", names.all { File(folder, "${it}_2400x1080.png").isFile })
        val vision = DraftVision(DraftTemplatesParityTest.built, DraftTestData.assets)
        var reads = 0
        val counter = object : DraftReader by vision {
            override fun read(canon: Img, label: LabelReading, known: BySide<List<String?>>?): BoardReading? = vision.read(canon, label, known).also { reads++ }
        }
        val rig = DraftWatchRig(reader = counter, screens = DraftScreens(DraftTestData.assets), heroes = DraftTestData.assets.heroes)
        val states = ArrayList<PanelState>()
        val cards = ArrayList<Int>()
        val lastReads = ArrayList<Int>()
        for (name in names) {
            val board = canon(picture(name))
            repeat(POLLS) {
                reads = 0
                rig.step(board)
            }
            states += rig.view.state
            cards += Side.entries.sumOf { side -> rig.watch.tracker.draft?.board()?.picks?.get(side)?.count { it != null } ?: 0 }
            lastReads += reads
        }
        val turns = listOf(PanelState.MY_TURN, PanelState.OPP_TURN)
        assertEquals(listOf(PanelState.PREBAN_WINDOW) + turns + turns + turns + PanelState.FINAL_BAN + PanelState.READY, states)
        assertEquals(listOf(0, 0, 2, 4, 6, 8, 9, 10, 10), cards)
        assertEquals(listOf(0, 2, 1, 1, 1, 1, 1, 1, 1), lastReads)
        val board = rig.watch.tracker.draft!!.board()
        assertEquals(Side.ME, board.firstPick)
        assertEquals(BySide(listOf("c6005", "c2007", "c1168", "c2076", "c1007"), listOf("c1046", "c5128", "c2016", "c4042", "c1014")), board.picks)
        assertEquals(BySide(listOf("c2186", "c2188"), listOf("c1133", "c1153")), board.prebans)
        assertEquals(BySide(4, 4), board.banned)
        assertEquals(
            listOf(
                "log_draft_start" to "",
                "log_draft_prebans_me" to "Lisette, Psyche",
                "log_draft_prebans_opp" to "Zio, Harsetti",
                "log_draft_pick_me" to "Lady of the Scales",
                "log_draft_pick_opp" to "Lidica",
                "log_draft_pick_me" to "Arbiter Vildred",
                "log_draft_pick_opp" to "Argent Waves Hwayoung",
                "log_draft_pick_me" to "Rinak",
                "log_draft_pick_opp" to "Abyssal Yufine",
                "log_draft_pick_me" to "Shepherd of the Dark Diene",
                "log_draft_pick_opp" to "Angelic Montmorancy",
                "log_draft_pick_me" to "Vildred",
                "log_draft_pick_opp" to "Cidd",
                "log_draft_banned_me" to "Vildred",
                "log_draft_banned_opp" to "Cidd",
            ),
            rig.log.map { (key, args) -> key to args.joinToString() },
        )
        assertEquals(listOf("board cut 53 and 8 of 1200"), rig.traces.filter { it.startsWith("board cut") })
    }

    private val wide = Img(1200, 540, 3, ByteArray(1200 * 540 * 3))

    private fun labelAt(shift: Int) = { canon: Img -> LabelReading(Stage.MY_TURN, 0.9, USUAL + shift / 2.0 + (canon.width - 1200) / 2.0) }

    @Test fun oneLabelBesideItsPlaceIsNotEnough() {
        val place = BoardPlace()
        for (shift in listOf(40, 0, 40, 60, 40, 0)) place.label(wide, true, labelAt(shift))
        assertEquals(SideCut.NONE, place.labelCut)
        for (poll in 1..2) {
            place.label(wide, false, labelAt(40))
            assertEquals(SideCut.NONE, place.labelCut)
        }
        place.label(wide, false, labelAt(40))
        assertEquals(SideCut(48, 8), place.labelCut)
    }

    @Test fun aLabelBackInTheMiddleOrOnTheOtherSideMovesTheCut() {
        val place = BoardPlace()
        fun see(shift: Int) = place.label(wide, true) { canon ->
            val left = place.labelCut.left.takeIf { canon.width < 1200 } ?: 0
            val off = USUAL + 600 + shift / 2.0 - left - canon.width / 2.0
            if (off in -30.0..30.0) LabelReading(Stage.MY_TURN, 0.9, off) else LabelReading(null, 0.0)
        }
        for ((shift, cut) in listOf(40 to SideCut(48, 8), -40 to SideCut(8, 48), 0 to SideCut.NONE)) {
            repeat(2) { see(shift) }
            assertEquals(cut, place.labelCut, "$shift")
            assertTrue(see(shift).isInPlace)
        }
    }

    @Test fun onePlaceIsKeptWhenTheOthersMissTheSameHeroTwice() {
        val place = BoardPlace()
        repeat(2) { place.label(wide, true, labelAt(40)) }
        var reads = 0
        fun poll() {
            reads = 0
            place.cards(wide) { canon ->
                reads++
                val hero = if (canon.width == 1144) "c1" else null
                BoardReading(Stage.OPP_TURN, BySide(List(CARDS) { CardReading(if (it == 0) hero else null) }, List(CARDS) { CardReading(null) }), null)
            }
        }
        assertEquals(listOf(2, 2, 2, 2, 1), List(5) { poll().let { reads } })
    }

    @Test fun cardsAreReadWhereMostHeroesAre() {
        fun board(heroes: Int) = BoardReading(Stage.MY_TURN, BySide(List(CARDS) { CardReading(if (it < heroes) "c1" else null) }, List(CARDS) { CardReading(null) }), null)
        for (right in listOf(1144, 1160, 1200)) {
            val place = BoardPlace()
            repeat(2) { place.label(wide, true, labelAt(40)) }
            var reads = 0
            fun poll(heroes: Int) = place.cards(wide) { canon ->
                reads++
                board(if (canon.width == right) heroes else 0)
            }
            repeat(4) { poll(0) }
            repeat(4) { poll(3) }
            reads = 0
            assertEquals(3, poll(3)!!.cards.me.count { it.hero != null }, "$right")
            assertEquals(1, reads, "$right")
        }
    }

    private companion object {
        const val SIDE_BAR = 16
        const val POLLS = 6
        const val USUAL = 1.75
    }
}
