package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import kotlin.test.assertEquals
import kotlin.test.assertNotEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

class GeometrySearchTest {
    private class Frame(val name: String, val stage: String, val picture: Img)

    private val vision by lazy { DraftVision(DraftTemplatesParityTest.built, DraftTestData.assets) }
    private val frames by lazy {
        DraftTestData.json("vision")["frames"].objects().filter { it["source"] != null }
            .map { Frame("${it["name"]} ${it["width"]}", it["stage"] as String, DraftTestData.image(it["source"] as String)) }
    }

    private fun Img.inside(width: Int, height: Int, left: Int, top: Int): Img {
        val data = ByteArray(width * height * channels)
        for (y in 0 until this.height) this.data.copyInto(data, ((top + y) * width + left) * channels, y * this.width * channels, (y + 1) * this.width * channels)
        return Img(width, height, channels, data)
    }

    private fun Img.between(left: Int, right: Int): Img = inside(left + width + right, height, left, 0)

    private fun measure(picture: Img): Geometry? = GeometryDetector.detect(picture, 1.0, DraftLayout.WIDE_ANCHORS)

    private fun label(picture: Img, geometry: Geometry): LabelReading =
        vision.label(FrameNormalizer().normalize(picture, geometry, needHudAlt = false))

    private fun stage(picture: Img, geometry: Geometry): String? = label(picture, geometry).stage?.key

    private fun find(picture: Img, stage: String, search: GeometrySearch = GeometrySearch()): Pair<Int, Geometry>? {
        for (poll in 1..MOST_POLLS) {
            val guess = search.nextGuess(picture.width, picture.height, 1.0)
            if (guess == null) search.measured(measure(picture))
            else if (label(picture, guess).let { it.stage?.key == stage && it.isInPlace }) return poll to guess.also(search::read)
        }
        return null
    }

    private val withoutSideBars by lazy { frames.filter { it.picture.width == 1280 } }
    private val withSideBars by lazy { frames.filter { it.picture.width == 2400 } }

    private fun Img.withBlackSideBars(): Img {
        val data = this.data.copyOf()
        for (y in 0 until height) for (x in listOf(0, width - SIDE_BAR)) data.fill(0, (y * width + x) * channels, (y * width + x + SIDE_BAR) * channels)
        return Img(width, height, channels, data)
    }

    @Test fun theDarkTopOfTheBoardLooksLikeABar() {
        for (frame in withoutSideBars) {
            val measured = assertNotNull(measure(frame.picture), frame.name)
            assertNotEquals(frame.picture.height, measured.content.h, frame.name)
            assertNull(stage(frame.picture, measured), frame.name)
        }
        assertEquals(4, withoutSideBars.size)
    }

    private fun eachColourOfTheSideBars(picture: Img) = listOf(
        Triple("grey", picture, IntRect(0, 0, picture.width, picture.height)),
        Triple("black", picture.withBlackSideBars(), IntRect(SIDE_BAR, 0, picture.width - 2 * SIDE_BAR, picture.height)),
    )

    @Test fun betweenTheSideBarsOfTheGameTheHeightIsMeasuredRight() {
        for (frame in withSideBars) for ((bars, picture, content) in eachColourOfTheSideBars(frame.picture)) {
            val measured = assertNotNull(measure(picture), "${frame.name} $bars")
            assertEquals(content, measured.content, "${frame.name} $bars")
            assertEquals(frame.stage, stage(picture, measured), "${frame.name} $bars")
        }
        assertEquals(4, withSideBars.size)
    }

    @Test fun aRealBoardOnAWideScreenIsReadByTheSecondPicture() {
        val folder = File("../../draft-helper/calib")
        val boards = DraftTestData.json("vision")["drafts"].objects().filter { it["stage"] != null && File(folder, it["file"] as String).isFile }
        assumeTrue("no pictures of a real draft", boards.isNotEmpty())
        for (board in boards) {
            val picture = VisionFixtures.decode(File(folder, board["file"] as String))
            for ((bars, shown, content) in eachColourOfTheSideBars(picture)) {
                val where = "${board["file"]} $bars"
                val (polls, geometry) = assertNotNull(find(shown, board["stage"] as String), where)
                assertTrue(polls <= 2, "$where: $polls")
                assertEquals(content, geometry.content, where)
            }
        }
    }

    @Test fun aBoardOnTheWholeScreenIsReadInTheSecondPicture() {
        for (frame in frames) {
            val (polls, geometry) = assertNotNull(find(frame.picture, frame.stage), frame.name)
            assertEquals(2, polls, frame.name)
            assertEquals(IntRect(0, 0, frame.picture.width, frame.picture.height), geometry.content, frame.name)
        }
    }

    @Test fun aStatusBarOverTheDarkTopChangesNothing() {
        for (frame in withoutSideBars) {
            val lit = Img(frame.picture.width, frame.picture.height, frame.picture.channels, frame.picture.data.copyOf())
            for (at in 0 until 40 * lit.channels) lit.data[(STATUS_ROW * lit.width + 200) * lit.channels + at] = -1
            assertEquals(STATUS_ROW, measure(lit)?.content?.y, frame.name)
            val (polls, geometry) = assertNotNull(find(lit, frame.stage), frame.name)
            assertEquals(2, polls, frame.name)
            assertEquals(IntRect(0, 0, lit.width, lit.height), geometry.content, frame.name)
            val (_, onAWidePhone) = assertNotNull(find(lit.between(160, 160), frame.stage), frame.name)
            assertEquals(IntRect(160, 0, lit.width, lit.height), onAWidePhone.content, frame.name)
        }
    }

    @Test fun aBoardBetweenBarsIsReadInTheSecondPicture() {
        for (frame in frames) for ((left, right) in listOf(96 to 0, 0 to 96, 60 to 60)) {
            val (polls, geometry) = assertNotNull(find(frame.picture.between(left, right), frame.stage), "${frame.name} $left $right")
            assertEquals(2, polls, "${frame.name} $left $right")
            assertEquals(IntRect(left, 0, frame.picture.width, frame.picture.height), geometry.content, "${frame.name} $left $right")
        }
    }

    @Test fun aTurnLabelReadInTheWholeScreenBesideACameraIsNotInPlace() {
        val read = withoutSideBars.flatMap { frame -> listOf(40, 60, 80).map { frame.stage to frame.picture.between(it, 0) } }
            .map { (stage, picture) -> stage to label(picture, GeometrySearch.fullHeight(picture.width, picture.height, 1.0)) }
            .filter { (stage, label) -> label.stage?.key == stage }
        assertTrue(read.isNotEmpty())
        assertTrue(read.none { (_, label) -> label.isInPlace }, "$read")
    }

    @Test fun aBoardBesideACameraIsNotReadAsTheWholeScreen() {
        for (frame in withoutSideBars) for (camera in listOf(40, 60, 80)) for (lobbyPictures in 0..5) {
            val where = "${frame.name} from x $camera after $lobbyPictures lobby pictures"
            val lobby = Img(frame.picture.width, frame.picture.height, frame.picture.channels, ByteArray(frame.picture.data.size) { 120 }).between(camera, 0)
            val search = GeometrySearch()
            repeat(lobbyPictures) { if (search.nextGuess(lobby.width, lobby.height, 1.0) == null) search.measured(measure(lobby)) }
            val (_, geometry) = assertNotNull(find(frame.picture.between(camera, 0), frame.stage, search), where)
            assertEquals(IntRect(camera, 0, frame.picture.width, frame.picture.height), geometry.content, where)
        }
    }

    @Test fun aBoardInTheMiddleOfATabletIsReadInTheSecondPicture() {
        for (frame in frames.filter { it.picture.width == 1280 }) {
            val (polls, geometry) = assertNotNull(find(frame.picture.inside(1280, 960, 0, 120), frame.stage), frame.name)
            assertEquals(2, polls, frame.name)
            assertEquals(IntRect(0, 120, 1280, 720), geometry.content, frame.name)
            assertEquals(960, geometry.baseW, frame.name)
        }
    }

    @Test fun aDarkScreenAfterTheLobbyDoesNotMoveTheGame() {
        val search = GeometrySearch()
        val lobby = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 90, wide = 2220)
        val dark = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 500, wide = 1400)
        search.measured(lobby)
        assertNull(search.nextGuess(2400, 1080, 1.0))
        search.measured(dark)
        val guesses = List(5) { search.nextGuess(2400, 1080, 1.0) }
        assertEquals(listOf(lobby, dark, lobby, GeometrySearch.fullHeight(2400, 1080, 1.0), lobby), guesses)
        assertNull(search.nextGuess(2400, 1080, 1.0))
    }

    @Test fun theLikelyPictureIsTheWidestLitPartUntilTheScreenTurns() {
        val search = GeometrySearch()
        assertNull(search.likely)
        val dark = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 300, wide = 2000)
        val lobby = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 90, wide = 2310)
        search.measured(dark)
        assertEquals(dark, search.likely)
        search.measured(lobby)
        search.measured(null)
        search.measured(dark)
        assertEquals(lobby, search.likely)
        search.startOver()
        assertNull(search.likely)
    }

    @Test fun theLastReadGeometryIsTriedFirst() {
        val search = GeometrySearch()
        val narrow = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 90, wide = 2220)
        search.read(narrow)
        search.nextGuess(2400, 1080, 1.0)
        assertEquals(narrow, search.nextGuess(2400, 1080, 1.0))
        assertEquals(IntRect(0, 0, 2400, 1080), search.nextGuess(2400, 1080, 1.0)?.content)
        search.startOver()
        assertNull(search.nextGuess(1920, 1080, 1.0))
        assertEquals(IntRect(0, 0, 1920, 1080), search.nextGuess(1920, 1080, 1.0)?.content)
    }

    @Test fun aGeometryThatCutsOffALitPartIsNotTriedAgain() {
        val search = GeometrySearch()
        val whole = GeometrySearch.fullHeight(2400, 1080, 1.0)
        search.read(GeometrySearch.fullHeight(2400, 1080, 1.0, left = 90, wide = 2220))
        search.measured(whole)
        assertEquals(setOf(null, whole), List(6) { search.nextGuess(2400, 1080, 1.0) }.toSet())
    }

    @Test fun aSmallLitSpotIsNeverTakenForTheGame() {
        val search = GeometrySearch()
        search.measured(GeometrySearch.fullHeight(2400, 1080, 1.0, left = 1000, wide = 400))
        assertEquals(setOf(null, GeometrySearch.fullHeight(2400, 1080, 1.0)), List(6) { search.nextGuess(2400, 1080, 1.0) }.toSet())
        assertEquals(setOf<Geometry?>(null), List(4) { search.nextGuess(800, 450, 1.0) }.toSet())
    }

    @Test fun aTurnedPhoneForgetsTheOldBars() {
        val search = GeometrySearch()
        search.measured(GeometrySearch.fullHeight(2400, 1080, 1.0, left = 90, wide = 2310))
        search.startOver()
        val turned = GeometrySearch.fullHeight(2400, 1080, 1.0, left = 0, wide = 2310)
        assertNull(search.nextGuess(2400, 1080, 1.0))
        search.measured(turned)
        assertEquals(turned, search.nextGuess(2400, 1080, 1.0))
    }

    private companion object {
        const val MOST_POLLS = 8
        const val STATUS_ROW = 6
        const val SIDE_BAR = 16
    }
}
