package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * [StorageCount] against forge.read_storage_count on the local calib frames (LOCAL ONLY: skipped without
 * idle-forge/calib or fixtures/forge_digits_expected.json from `export_forge.py digits`): calib/phone_rec (1206 wide,
 * C = 120), calib/rec1 and calib/user (966), every 8th calib/rec1280 frame and calib/user1280 / challenge1280
 * (1280 x 720 normalised to 966 x 543). Frames at 543 px high must read exactly the same; a resized frame whose pixels
 * differ from cv2's may read where forge.py did not (or the other way round), but never another number.
 */
class ForgeDigitsParityTest {

    private val expectedFile = File(VisionFixtures.fixturesDir, "forge_digits_expected.json")

    private fun pc(full: Img): Img {
        if (full.height == ForgeLayout.PC_H) return full
        val exact = full.width * ForgeLayout.PC_H.toDouble() / full.height
        // 16:9 (1280 x 720 gives 965.3) -> 966 like the PC tool and export_forge.py digits
        val w = if (kotlin.math.abs(exact - ForgeLayout.PC_W) < 2) ForgeLayout.PC_W else Math.round(exact).toInt()
        val g = Geometry(full.width, full.height, 1.0, IntRect(0, 0, full.width, full.height), FrameMode.WIDE, baseW = w)
        return FrameNormalizer().normalize(full, g)
    }

    @Test
    fun calibFramesMatchForge() {
        val dir = ForgeCalib.orSkip()
        org.junit.Assume.assumeTrue(
            "fixtures/forge_digits_expected.json missing: run idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py digits",
            expectedFile.isFile)
        @Suppress("UNCHECKED_CAST")
        val doc = MiniJson.parse(expectedFile.readText(Charsets.UTF_8)) as Map<String, Any?>
        val samples = ForgeAssets.shared.digitSamples
        val fails = ArrayList<String>()
        var compared = 0
        var read = 0
        var resizedDiffer = 0
        var noneMismatch = 0
        for (o in doc["frames"].arr()) {
            val e = o.obj()
            val rel = e["file"] as String
            val img = pc(VisionFixtures.decode(File(dir.parentFile, rel)))
            if (img.width != e["w"].int()) {
                fails.add("$rel: width ${img.width} vs ${e["w"]}")
                continue
            }
            val layout = ForgeLayout.of(img.width, 0, 0, 0)
            val want = e["count"]?.arr()?.map { it.int() }
            val got = StorageCount.read(img, layout.STORAGE_COUNT_REGION, samples)?.toList()
            compared++
            if (want != null) read++
            if (got == want) continue
            val sameFrame = img.md5() == e["md5"]
            if (!sameFrame) resizedDiffer++
            if (sameFrame || (got != null && want != null)) fails.add("$rel: kotlin=$got python=$want")
            else noneMismatch++
        }
        println("storage count parity: $compared frames compared ($read read by forge.py), ${fails.size} differences, " +
            "$noneMismatch read-vs-unread on resized frames whose pixels differ from cv2 ($resizedDiffer such frames)")
        assertTrue("no frames compared", compared > 0)
        assertTrue(fails.take(40).joinToString("\n"), fails.isEmpty())
        assertTrue("too many read-vs-unread differences: $noneMismatch of $compared", noneMismatch * 50 <= compared)
    }
}
