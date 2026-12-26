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
        assertEquals(45, BattleAssets.shared.t.size)
    }

    @Test fun phoneScreens() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1053")
        assumeTrue(folder.isDirectory)
        val vision = RealBattleVision(BattleAssets.shared)
        val normalizer = FrameNormalizer()
        val expected = mapOf(
            "select_supporter_story_background_battling_cleared" to BattleScreen.SUPPORTER,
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
        val file = File("../../auto-repeat-battle/calib/regressions/ready_start_quest_story_no_pet_960x540.png")
        assumeTrue(file.isFile)
        val vision = RealBattleVision(BattleAssets.shared)
        val image = VisionFixtures.decode(file)
        val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS))
        val frame = FrameNormalizer().normalize(image, geometry)
        assertEquals(BattleScreen.READY, vision.screen(frame))
        assertEquals(true, vision.isScreen(frame, BattleScreen.READY))
    }

    @Test fun stageWithLockedScalesIsStage() {
        val file = File("../../auto-repeat-battle/calib/regressions/stage_info_story_scales_locked_1280x720.png")
        assumeTrue(file.isFile)
        val vision = RealBattleVision(BattleAssets.shared)
        val image = VisionFixtures.decode(file)
        val geometry = assertNotNull(GeometryDetector.detect(image, 1.0, BattleLayout.WIDE_ANCHORS))
        val frame = FrameNormalizer().normalize(image, geometry)
        assertEquals(BattleScreen.STAGE, vision.screen(frame))
        assertEquals(true, vision.isScreen(frame, BattleScreen.STAGE))
    }

    @Test fun nativeScreens() {
        val folder = File("../../auto-repeat-battle/calib/epic_seven_1.0.1053")
        val common = File("../../calib/game_common/epic_seven_1.0.1053")
        assumeTrue(folder.isDirectory)
        val expected = mapOf(
            "stage_info_story_background_battling_cleared" to "stage",
            "select_supporter_story_background_battling_cleared" to "supporter",
            "ready_friendly_stage_cleared" to "ready",
            "ready_story_background_battling_cleared" to "ready",
            "quick_battling" to "quick",
            "purchase_energy" to "energy_popup",
            "story_dialog_skip" to "skip",
            "skip_popup_story" to "story_skip",
            "clear_story_missions_done" to "clear",
            "clear_friendly_stage" to "clear",
            "result_story" to "result",
            "try_again" to "try_again",
            "friend_request" to "friend",
            "stage_info_story_scroll_cleared" to "stage",
            "stage_info_story_scroll_uncleared" to "stage",
            "friendly_stage_junction_3way" to "friendly_dir",
            "friendly_stage_junction_4way" to "friendly_dir",
            "friendly_stage_dead_end" to "friendly_dir",
            "friendly_stage_clear_portal" to "clear_portal",
            "friendly_stage_stop_exploring_popup" to "clear_portal_popup",
            "ready_hunt" to "ready",
            "ready_spirit_altar" to "ready",
            "ready_insufficient_hero_inventory" to "inventory_full",
            "ready_insufficient_artifact_inventory" to "inventory_full",
            "connection_unlocked" to "connection_unlocked",
            "tap_to_close" to "tap_close",
            "rank_up" to "rank_up",
            "skip_tutorial_battle_auto_speed" to "skip_tutorial",
            "skip_tutorial_ready_supporter_auto" to "skip_tutorial",
            "skip_tutorial_labyrinth_large_map" to "skip_tutorial",
            "skip_tutorial_labyrinth_clear_portal" to "skip_tutorial",
            "stage_quick_menu_open" to "quick_menu",
            "ready_story_team" to "story_team",
            "ready_start_quest_story_green" to "ready",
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

    @Test fun everyMarkOnScreenStaysClearOfTheCut() {
        val calib = File("../../auto-repeat-battle/calib")
        val folder = File(calib, "epic_seven_1.0.1053")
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

    private fun marks(l: BattleLayout): Map<String, Rect> = mapOf(
        "ready_title" to l.shiftL(BattleLayout.READY_TITLE_REGION),
        "start_btn" to l.shiftR(BattleLayout.START_REGION),
        "start_quest_btn" to l.shiftR(BattleLayout.START_REGION),
        "story_team_badge" to l.shiftL(BattleLayout.STORY_TEAM_REGION),
        "inv_title" to l.shiftC(BattleLayout.INV_TITLE_REGION),
        "inv_buttons" to l.shiftC(BattleLayout.INV_BUTTONS_REGION),
        "conn_unlock_title" to l.shiftC(BattleLayout.CONN_UNLOCK_TITLE_REGION),
        "conn_unlock_ok" to l.shiftC(BattleLayout.CONN_UNLOCK_OK_REGION),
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
        "friend_title" to l.shiftC(BattleLayout.FRIEND_TITLE_REGION),
        "friend_text" to l.shiftC(BattleLayout.FRIEND_TEXT_REGION),
        "friend_buttons" to l.shiftC(BattleLayout.FRIEND_BUTTONS_REGION),
        "tap_close" to l.shiftC(BattleLayout.TAP_CLOSE_REGION),
        "rank_up" to l.shiftC(BattleLayout.RANK_UP_REGION),
        "quick_btn" to l.shiftR(BattleLayout.QUICK_REGION),
        "quick_toggle_on" to l.shiftR(BattleLayout.QUICK_REGION),
        "select_team" to l.shiftR(BattleLayout.SELECT_TEAM_REGION),
        "supporter_title" to l.shiftL(BattleLayout.SUPPORTER_TITLE_REGION),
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
        "clear_portal_title" to l.shiftC(BattleLayout.CLEAR_PORTAL_TITLE_REGION),
        "clear_portal_buttons" to l.shiftC(BattleLayout.CLEAR_PORTAL_BUTTONS_REGION),
    )

    private companion object {
        const val CLEAR_OF_CUT = 0.10
    }
}
