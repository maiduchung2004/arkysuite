package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ForgeDigitsParityTest {

    private val expectedFile = File(VisionFixtures.fixturesDir, "forge_digits_expected.json")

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
            val img = ForgeCalib.toBase(VisionFixtures.decode(File(dir.parentFile, rel)))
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
