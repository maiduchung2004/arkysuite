package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthCalib
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import org.junit.Assume.assumeTrue
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class BattleParityTest {
    @Test fun templatesLoad() {
        assertEquals(46, BattleAssets.shared.t.size)
    }

    @Test fun phoneScreens() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1057")
        assumeTrue(folder.isDirectory)
        val vision = RealBattleVision(BattleAssets.shared)
        val normalizer = FrameNormalizer()
        val expected = mapOf(
            "supporter" to BattleScreen.SUPPORTER,
            "ready_story_team" to BattleScreen.STORY_TEAM,
            "ready_hunt" to BattleScreen.READY,
        )
        assumeTrue(expected.keys.any { File(folder, "${it}_2400x1080.png").isFile })
        for ((name, screen) in expected) {
            val file = File(folder, "${name}_2400x1080.png")
            if (!file.exists()) continue
            val image = VisionFixtures.decode(file)
            val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS))
            val frame = normalizer.normalize(image, geometry)
            assertEquals(screen, vision.screen(frame), name)
            assertEquals(true, vision.isScreen(frame, screen), name)
            if (screen == BattleScreen.STORY_TEAM) assertEquals(true, vision.storyTeamHasEmpty(frame), name)
        }
    }

    @Test fun readyWithoutPetIsReady() {
        val file = File("../../auto-repeat-battle/calib/regressions/ready_no_pet_960x540.png")
        assumeTrue(file.isFile)
        val vision = RealBattleVision(BattleAssets.shared)
        val image = VisionFixtures.decode(file)
        val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS))
        val frame = FrameNormalizer().normalize(image, geometry)
        assertEquals(BattleScreen.READY, vision.screen(frame))
        assertEquals(true, vision.isScreen(frame, BattleScreen.READY))
    }

    @Test fun stageWithLockedScalesIsStage() {
        val file = File("../../auto-repeat-battle/calib/regressions/stage_scales_locked_1280x720.png")
        assumeTrue(file.isFile)
        val vision = RealBattleVision(BattleAssets.shared)
        val image = VisionFixtures.decode(file)
        val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS))
        val frame = FrameNormalizer().normalize(image, geometry)
        assertEquals(BattleScreen.STAGE, vision.screen(frame))
        assertEquals(true, vision.isScreen(frame, BattleScreen.STAGE))
    }

    @Test fun similarRomanStageNamesDifferAcrossAllSizes() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1057")
        val pairs = folder.listFiles().orEmpty()
            .filter { it.name.startsWith("stage_roman_1_") && it.extension == "png" }
            .sortedBy { it.name }
            .map { it to File(folder, it.name.replace("roman_1_", "roman_2_")) }
            .filter { it.second.isFile }
        assumeTrue(pairs.isNotEmpty())
        val vision = RealBattleVision(BattleAssets.shared)
        val normalizer = FrameNormalizer()
        val failed = mutableListOf<String>()
        for ((f1, f2) in pairs) {
            val img1 = VisionFixtures.decode(f1)
            val img2 = VisionFixtures.decode(f2)
            val geometry = assertNotNull(GeometryDetector.detect(img1, 1.0, BattleLayout.WIDE_ANCHORS), f1.name)
            val t1 = vision.stageTitleGray(normalizer.normalize(img1, geometry))
            val t2 = vision.stageTitleGray(normalizer.normalize(img2, geometry))
            val diff = vision.meanAbsDiff(t2, t1)
            if (!RealBattleVision.isStageChanged(t2, t1, diff)) failed += "${f1.name}: diff=$diff px=${RealBattleVision.stageChangedPx(t2, t1)}"
        }
        val b8 = File(folder, "stage_bright_8_1920x1080.png")
        val b9 = File(folder, "stage_bright_9_1920x1080.png")
        if (b8.isFile && b9.isFile) {
            val i8 = VisionFixtures.decode(b8)
            val i9 = VisionFixtures.decode(b9)
            val g = assertNotNull(GeometryDetector.detect(i8, 1.0, BattleLayout.WIDE_ANCHORS), b8.name)
            val t8 = vision.stageTitleGray(normalizer.normalize(i8, g))
            val t9 = vision.stageTitleGray(normalizer.normalize(i9, g))
            val diff = vision.meanAbsDiff(t9, t8)
            if (!RealBattleVision.isStageChanged(t9, t8, diff)) failed += "stage_bright_8 vs 9: diff=$diff px=${RealBattleVision.stageChangedPx(t9, t8)}"
            if (RealBattleVision.isStageChanged(t8, t8, 0.0)) failed += "stage_bright_8 same-frame changed"
        }
        assertEquals(emptyList(), failed, "${pairs.size} pairs")
    }

    @Test fun stageClearedAndBelowMatchAllSizes() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1057")
        val files = folder.listFiles().orEmpty()
            .filter { it.name.startsWith("stage_") && it.extension == "png" }
            .sortedBy { it.name }
        assumeTrue(files.isNotEmpty())
        val uncleared = listOf("stage_ready_2_", "stage_ready_3_", "stage_roman_2_", "stage_view_story_2_",
            "stage_bright_9_", "stage_bright_last_")
        val vision = RealBattleVision(BattleAssets.shared)
        val normalizer = FrameNormalizer()
        val failed = mutableListOf<String>()
        for (file in files) {
            val image = VisionFixtures.decode(file)
            val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS), file.name)
            val frame = normalizer.normalize(image, geometry)
            val wantCleared = uncleared.none { file.name.startsWith(it) }
            val wantBelow = !((file.name.startsWith("stage_ready_") &&
                !file.name.startsWith("stage_ready_2_") && !file.name.startsWith("stage_ready_3_")) ||
                file.name.startsWith("stage_bright_last_"))
            val cs = vision.stageClearedScore(frame)
            val bs = vision.stageBelowScore(frame)
            if (RealBattleVision.isStageCleared(cs) != wantCleared || RealBattleVision.hasStageBelow(bs) != wantBelow) {
                failed += "${file.name}: cleared=$cs/$wantCleared below=$bs/$wantBelow"
            }
        }
        assertEquals(emptyList(), failed, "${files.size} stage frames")
    }

    @Test fun nativeScreens() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1057")
        val common = File("../../calib/game_common/epic_seven_1.0.1057")
        assumeTrue(folder.isDirectory)
        val expected = mapOf(
            "stage_ready" to "stage",
            "supporter" to "supporter",
            "ready" to "ready",
            "quick_battling" to "quick",
            "purchase_energy" to "energy_popup",
            "story_dialog_skip" to "skip",
            "skip_popup_story" to "story_skip",
            "clear" to "clear",
            "result" to "result",
            "try_again" to "try_again",
            "friend_request" to "friend",
            "wanted_poster" to "wanted_poster",
            "stage_view_story" to "stage",
            "stage_roman_1" to "stage",
            "stage_roman_2" to "stage",
            "stage_bright_last" to "stage",
            "friendly_3way" to "friendly_dir",
            "friendly_4way" to "friendly_dir",
            "friendly_2way" to "friendly_dir",
            "friendly_4way_talked" to "friendly_dir",
            "friendly_dead_end" to "friendly_dir",
            "new_ally_talk" to "unknown",
            "new_ally" to "new_ally",
            "friendly_portal" to "clear_portal",
            "friendly_portal_popup" to "clear_portal_popup",
            "ready_hunt" to "ready",
            "ready_altar" to "ready",
            "inv_full_hero" to "inventory_full",
            "inv_full_artifact" to "inventory_full",
            "connection_unlocked" to "ok_popup",
            "cutscene_hint" to "unknown",
            "cutscene_ring" to "unknown",
            "tap_close" to "tap_close",
            "rank_up" to "rank_up",
            "skip_tutorial_battle_auto_speed" to "skip_tutorial",
            "skip_tutorial_ready_supporter_auto" to "skip_tutorial",
            "skip_tutorial_labyrinth_large_map" to "skip_tutorial",
            "skip_tutorial_labyrinth_clear_portal" to "skip_tutorial",
            "quick_menu" to "quick_menu",
            "ready_story_team" to "story_team",
            "ready_start_quest_green" to "ready",
            "battle_auto_off" to "unknown",
            "battle_auto_off_try_again" to "try_again",
            "battle_auto_on" to "unknown",
            "battle_auto_locked" to "unknown",
        )
        val vision = RealBattleVision(BattleAssets.shared)
        val normalizer = FrameNormalizer()
        val locks = mutableMapOf<String, Geometry>()
        val mismatches = mutableListOf<String>()
        var checked = 0
        for (file in folder.listFiles().orEmpty().toList() + common.listFiles().orEmpty()) {
            if (file.extension != "png") continue
            val screen = expected[file.nameWithoutExtension.substringBeforeLast('_')] ?: continue
            val image = VisionFixtures.decode(file)
            val size = file.name.substringAfterLast('_')
            val geometry = locks.getOrPut(size) {
                val ready = File(folder, "ready_hunt_$size")
                val reference = if (ready.exists()) VisionFixtures.decode(ready) else image
                assertNotNull(GeometryDetector.detect(reference, 1.0, BattleLayout.WIDE_ANCHORS), file.name)
            }
            val frame = normalizer.normalize(image, geometry)
            val actual = vision.screen(frame)?.id ?: "unknown"
            if (actual != screen) mismatches += "${file.name} -> $actual"
            if (screen == "energy_popup") {
                val popup = vision.energyPopup(frame)
                assertEquals(true, popup.layoutOk && popup.leifSelected, file.name)
                assertEquals(false, popup.copy(stoneBorder = popup.leifBorder).leifSelected, file.name)
                for (share in listOf(0.3, 0.6)) {
                    val underSpinner = VisionFixtures.dimmed(frame, share)
                    assertEquals(BattleScreen.COVERED, vision.screen(underSpinner), "${file.name} dimmed to $share")
                    assertEquals(false, vision.isScreen(underSpinner, BattleScreen.ENERGY_POPUP), "${file.name} dimmed to $share")
                    assertEquals(true, vision.isScreen(underSpinner, BattleScreen.COVERED), "${file.name} dimmed to $share")
                }
                val owned = vision.ownedLeif(frame)
                for (changed in 2..3) {
                    val other = owned.copyOf()
                    for (i in 700 until 700 + changed) other[i] = (other[i] + if (other[i] < 128) 60 else -60).toShort()
                    assertEquals(changed < 3, RealBattleVision.isSameNumber(owned, other), "${file.name}: $changed pixels changed")
                }
                val otherNumber = File(folder, "insufficient_energy_$size")
                if (otherNumber.exists()) {
                    val other = normalizer.normalize(VisionFixtures.decode(otherNumber), geometry)
                    assertEquals(false, RealBattleVision.isSameNumber(owned, vision.ownedLeif(other)), file.name)
                }
            }
            if (file.name.startsWith("skip_popup_story_")) assertEquals(true, vision.asksToSkip(frame), file.name)
            assertEquals(file.name.startsWith("cutscene_"), vision.cutsceneMarks(frame).isShown, "${file.name} ${vision.cutsceneMarks(frame)}")
            if (file.name.startsWith("battle_auto_")) {
                val off = file.name.startsWith("battle_auto_off_")
                val corner = BattleLayout.forWidth(frame.width).shiftR(BattleLayout.BATTLE_AUTO_REGION)
                val lit = VisionFixtures.withBrightCorner(frame, corner)
                assertEquals(off, vision.battleAutoOffPoint(frame) != null, file.name)
                if (off) assertEquals(vision.battleAutoOffPoint(frame), vision.battleAutoOffPoint(lit), "${file.name} on bright scenery")
                for (share in listOf(0.6, 0.8)) for (picture in listOf(frame, lit)) {
                    assertNull(vision.battleAutoOffPoint(VisionFixtures.dimmed(picture, share)), "${file.name} dimmed to $share")
                }
            }
            checked++
        }
        assumeTrue(checked > 0)
        assertEquals(emptyList(), mismatches, "$checked native captures")
    }

    @Test fun talkAndBattleMarksShowOnlyOnTheirPictures() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1057")
        val files = LabyrinthCalib.pictures(folder, LabyrinthCalib.common)
        assumeTrue(files.isNotEmpty())
        val sizes = files.groupBy({ LabyrinthCalib.state(it) }, { LabyrinthCalib.size(it) }).mapValues { it.value.toSet() }
        for (state in listOf("friendly_4way", "friendly_3way", "new_ally_talk", "new_ally", "battle_auto_on")) {
            assertEquals(sizes["ready_hunt"], sizes[state], state)
        }
        val vision = ThreadLocal.withInitial { RealBattleVision(BattleAssets.shared) }
        val normalizers = ThreadLocal.withInitial { FrameNormalizer() }
        val locks = ConcurrentHashMap<String, Geometry>()
        val wrong = LabyrinthCalib.each(files) { file ->
            val image = VisionFixtures.decode(file)
            val state = LabyrinthCalib.state(file)
            val geometry = locks.getOrPut(LabyrinthCalib.size(file)) {
                val ready = File(folder, "ready_hunt_${LabyrinthCalib.size(file)}.png")
                val reference = if (ready.exists()) VisionFixtures.decode(ready) else image
                assertNotNull(GeometryDetector.detect(reference, 1.0, BattleLayout.WIDE_ANCHORS), file.name)
            }
            val frame = normalizers.get().normalize(image, geometry)
            val v = vision.get()
            val bubble = v.npcBubble(frame)
            val isInBubble = bubble == null || frame.crop(bubble.first - 11, bubble.second - 7, bubble.first + 11, bubble.second + 7).mean() >= 200
            val isAllyDimmed = state == "new_ally" && listOf(0.3, 0.5).any { v.isScreen(VisionFixtures.dimmed(frame, it), BattleScreen.NEW_ALLY) }
            val seen = listOf(bubble != null, v.talkArrow(frame) != null && v.screen(frame) == null,
                v.isScreen(frame, BattleScreen.NEW_ALLY), v.battleHud(frame))
            val want = listOf(state in LIT_NPC, state == "new_ally_talk", state == "new_ally",
                FIGHTS.any { state.startsWith(it) } && state != "friendly_portal_popup" && file.name != LIGHT_BEHIND_HUD)
            if (seen == want && isInBubble && !isAllyDimmed) null else "${file.name}: $seen in bubble=$isInBubble dimmed=$isAllyDimmed"
        }.filterNotNull()
        assertEquals(emptyList(), wrong, "${files.size} pictures: bubble, arrow, new ally, Chat and Pause")
    }

    @Test fun everyMarkOnScreenStaysClearOfTheCut() {
        val calib = File("../../auto-repeat-battle/calib")
        val folder = File(calib, "epic_seven_1.0.1057")
        val files = LabyrinthCalib.pictures(folder, File(calib, "regressions"), LabyrinthCalib.common)
        assumeTrue(files.isNotEmpty())
        val locks = ConcurrentHashMap<String, Geometry>()
        val normalizers = ThreadLocal.withInitial { FrameNormalizer() }
        val found = LabyrinthCalib.each(files) { file ->
            val image = VisionFixtures.decode(file)
            val size = LabyrinthCalib.size(file)
            val geometry = locks.getOrPut(size) {
                val ready = File(folder, "ready_hunt_$size.png")
                val reference = if (ready.exists()) VisionFixtures.decode(ready) else image
                assertNotNull(GeometryDetector.detect(reference, 1.0, BattleLayout.WIDE_ANCHORS), file.name)
            }
            val frame = normalizers.get().normalize(image, geometry)
            marks(BattleLayout.forWidth(frame.width)).mapNotNull { (name, area) ->
                fun search(floor: Double) =
                    Ncc.best(frame, BattleAssets.shared[name], area, floor, greyFirst = name == "tap_close")
                val match = search(BattleLayout.SCREEN_THRESHOLD)
                if (match.score < BattleLayout.SCREEN_THRESHOLD) null
                else Triple(file.name, name, search(BattleLayout.SCREEN_THRESHOLD + CLEAR_OF_CUT) == match)
            }
        }.flatten()
        assertEquals(emptyList(), found.filterNot { it.third }, "${found.size} marks on ${files.size} pictures")
        assertEquals(marks(BattleLayout.forWidth(BattleLayout.PC_W)).keys, found.map { it.second }.toSet())
    }

    @Test fun popupButtonsAreFoundOnlyOnTheirOwnPopup() {
        val calib = File("../../auto-repeat-battle/calib")
        val folder = File(calib, "epic_seven_1.0.1057")
        val files = LabyrinthCalib.pictures(folder, File(calib, "regressions"), LabyrinthCalib.common)
        assumeTrue(files.isNotEmpty())
        val locks = ConcurrentHashMap<String, Geometry>()
        val normalizers = ThreadLocal.withInitial { FrameNormalizer() }
        val scores = LabyrinthCalib.each(files) { file ->
            val image = VisionFixtures.decode(file)
            val size = LabyrinthCalib.size(file)
            val geometry = locks.getOrPut(size) {
                val ready = File(folder, "ready_hunt_$size.png")
                val reference = if (ready.exists()) VisionFixtures.decode(ready) else image
                assertNotNull(GeometryDetector.detect(reference, 1.0, BattleLayout.WIDE_ANCHORS), file.name)
            }
            val frame = normalizers.get().normalize(image, geometry)
            val areas = marks(BattleLayout.forWidth(frame.width))
            POPUP_BUTTONS.map { (mark, own) ->
                Triple(mark, LabyrinthCalib.state(file) in own, Ncc.best(frame, BattleAssets.shared[mark], areas.getValue(mark)).score to file.name)
            }
        }.flatten()
        for (mark in POPUP_BUTTONS.keys) {
            val (own, others) = scores.filter { it.first == mark }.partition { it.second }
            println("$mark: own popup from ${own.minOf { it.third.first }}, others up to ${others.maxBy { it.third.first }.third}")
        }
        val wrong = scores.filter { (_, isOwn, at) -> at.first >= BattleLayout.BUTTON_THRESHOLD != isOwn }
        assertEquals(emptyList(), wrong, "${files.size} pictures")
    }

    private fun marks(l: BattleLayout): Map<String, Rect> = mapOf(
        "start_btn" to l.shiftR(BattleLayout.START_REGION),
        "start_quest_btn" to l.shiftR(BattleLayout.START_REGION),
        "story_team_badge" to l.shiftL(BattleLayout.STORY_TEAM_REGION),
        "inv_buttons" to l.shiftC(BattleLayout.INV_BUTTONS_REGION),
        "popup_ok" to l.shiftC(BattleLayout.OK_POPUP_REGION),
        "cutscene_hint" to l.shiftC(BattleLayout.CUTSCENE_HINT_REGION),
        "cutscene_ring" to l.shiftC(BattleLayout.CUTSCENE_RING_REGION),
        "pe_subtitle" to l.shiftC(BattleLayout.PE_SUBTITLE_REGION),
        "pe_buttons" to l.shiftC(BattleLayout.PE_BUTTONS_REGION),
        "pe_leif" to l.shiftC(BattleLayout.PE_LEIF_REGION),
        "pe_stone" to l.shiftC(BattleLayout.PE_STONE_REGION),
        "skip_btn" to l.shiftR(BattleLayout.SKIP_CORNER_REGION),
        "skip_tutorial" to l.shiftR(BattleLayout.SKIP_TUTORIAL_REGION),
        "quick_menu_close" to l.shiftR(BattleLayout.QUICK_MENU_CLOSE_REGION),
        "quick_menu_mark" to l.shiftR(BattleLayout.QUICK_MENU_MARK_REGION),
        "skip_text" to l.shiftC(BattleLayout.SKIP_TEXT_REGION),
        "skip_buttons" to l.shiftC(BattleLayout.SKIP_BUTTONS_REGION),
        "friend_buttons" to l.shiftC(BattleLayout.FRIEND_BUTTONS_REGION),
        "wanted_buttons" to l.shiftC(BattleLayout.WANTED_BUTTONS_REGION),
        "tap_close" to l.shiftC(BattleLayout.TAP_CLOSE_REGION),
        "rank_up" to l.shiftC(BattleLayout.RANK_UP_REGION),
        "quick_btn" to l.shiftR(BattleLayout.QUICK_REGION),
        "quick_toggle_on" to l.shiftR(BattleLayout.QUICK_REGION),
        "select_team" to l.shiftR(BattleLayout.SELECT_TEAM_REGION),
        "supporter_ready_heart" to l.shiftR(BattleLayout.SUPPORTER_READY_HEART_REGION),
        "stage_ready" to l.shiftR(BattleLayout.STAGE_READY_REGION),
        "stage_view_story" to l.shiftR(BattleLayout.STAGE_READY_REGION),
        "stage_icons" to l.shiftR(BattleLayout.STAGE_ICONS_REGION),
        "result_confirm" to l.shiftR(BattleLayout.RESULT_CONFIRM_REGION),
        "result_details" to l.shiftR(BattleLayout.RESULT_DETAILS_REGION),
        "try_again" to l.shiftR(BattleLayout.TRY_AGAIN_REGION),
        "leave_lobby" to l.shiftL(BattleLayout.LEAVE_LOBBY_REGION),
        "clear_text" to l.shiftC(BattleLayout.CLEAR_REGION),
        "clear_text_top" to l.shiftC(BattleLayout.CLEAR_TOP_REGION),
        "clear_portal" to l.shiftC(BattleLayout.CLEAR_PORTAL_REGION),
        "clear_portal_buttons" to l.shiftC(BattleLayout.CLEAR_PORTAL_BUTTONS_REGION),
        "npc_bubble" to l.shiftC(BattleLayout.NPC_BUBBLE_REGION),
        "talk_arrow" to l.shiftC(BattleLayout.TALK_ARROW_REGION),
        "new_ally_confirm" to l.shiftR(BattleLayout.NEW_ALLY_REGION),
    )

    private companion object {
        const val CLEAR_OF_CUT = 0.10

        val LIT_NPC = setOf("friendly_4way", "friendly_3way", "friendly_2way")
        /** Chat and Pause also stand on Try again and while exploring a Friendly Stage. */
        val FIGHTS = listOf("battle_auto_", "battle_repeat", "friendly_", "try_again")
        /** Light grey scenery behind Chat and Pause, over the white limit; PC misses them here as well (0.54). */
        const val LIGHT_BEHIND_HUD = "battle_auto_on_1512x1080.png"

        /** The popups known by their buttons alone, with their pictures. */
        val POPUP_BUTTONS = mapOf(
            "inv_buttons" to setOf("inv_full_hero", "inv_full_artifact"),
            "popup_ok" to setOf("connection_unlocked"),
            "skip_buttons" to setOf("skip_popup_story"),
            "friend_buttons" to setOf("friend_request"),
            "wanted_buttons" to setOf("wanted_poster"),
            "clear_portal_buttons" to setOf("friendly_portal_popup"),
        )
    }
}
