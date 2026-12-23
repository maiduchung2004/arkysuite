package io.github.maiduchung2004.arkysuite.core.battle

import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import org.junit.Assume.assumeTrue
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class BattleParityTest {
    @Test fun templatesLoad() {
        assertEquals(41, BattleAssets.shared.t.size)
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
            "ready_story_team" to "story_team",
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
}
