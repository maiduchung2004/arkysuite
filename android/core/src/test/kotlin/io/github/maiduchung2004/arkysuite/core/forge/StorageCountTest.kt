package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * [StorageCount] against forge.py on generated data (no game frames; committed parity/forge_synthetic.json from
 * `export_forge.py synthetic`): cv2.getGaussianKernel(3, 0.8), cv2.GaussianBlur of a float window, forge._ncc, and
 * storage lines built from the digit samples, read by forge.read_storage_count (PC and wide frames, and lines that
 * must not read). The calib frames: ForgeDigitsParityTest (local only).
 */
class StorageCountTest {

    @Suppress("UNCHECKED_CAST")
    private val doc: Map<String, Any?> by lazy {
        val f = listOf(File("src/test/resources/parity/forge_synthetic.json"), File("core/src/test/resources/parity/forge_synthetic.json"))
            .firstOrNull { it.isFile }
        val text = f?.readText(Charsets.UTF_8)
            ?: StorageCountTest::class.java.getResourceAsStream("/parity/forge_synthetic.json")!!.readBytes().toString(Charsets.UTF_8)
        MiniJson.parse(text) as Map<String, Any?>
    }

    private fun floats(v: Any?): FloatArray = v.arr().map { it.num().toFloat() }.toFloatArray()

    @Test
    fun kernelMatchesCv2() {
        val want = floats(doc["gauss_kernel"])
        for (i in 0 until 3) assertEquals("k[$i]", want[i], StorageCount.KERNEL[i], 1e-7f)
    }

    @Test
    fun blurMatchesCv2() {
        val c = doc["digit_blur"].obj()
        val w = c["w"].int()
        val h = c["h"].int()
        val got = StorageCount.blur(floats(c["src"]), w, h)
        val want = floats(c["out"])
        for (i in want.indices) assertEquals("px $i", want[i], got[i], 1e-3f)
    }

    @Test
    fun nccMatchesForge() {
        val c = doc["digit_ncc"].obj()
        val w = StorageCount.W
        val h = StorageCount.H
        val a = StorageCount.prepare(StorageCount.blur(floats(c["a"]), w, h))
        val b = StorageCount.prepare(StorageCount.blur(floats(c["b"]), w, h))
        assertEquals(c["ncc"].num(), StorageCount.ncc(a, b), 1e-5)
        assertEquals(1.0, StorageCount.ncc(a, a), 1e-9)
        val flat = StorageCount.prepare(FloatArray(w * h) { 7f })
        assertEquals(0.0, StorageCount.ncc(a, flat), 0.0)
    }

    @Test
    fun storageLinesMatchForge() {
        val samples = ForgeAssets.shared.digitSamples
        val lines = doc["storage_lines"].arr()
        assertTrue("no storage lines in forge_synthetic.json", lines.size >= 8)
        var read = 0
        for (o in lines) {
            val e = o.obj()
            val w = e["w"].int()
            val bg = e["bg"].int().toByte()
            val data = ByteArray(w * ForgeLayout.PC_H * 3) { bg }
            val layout = ForgeLayout.of(w, 0, 0, 0)
            val r = layout.STORAGE_COUNT_REGION
            assertEquals(e["x_off"].int(), layout.c)
            val g = e["g"].arr()
            val rw = r.x1 - r.x0
            for ((i, v) in g.withIndex()) {
                val x = r.x0 + i % rw
                val y = r.y0 + i / rw
                data[(y * w + x) * 3 + 1] = v.int().toByte()
            }
            val img = Img(w, ForgeLayout.PC_H, 3, data)
            val want = e["count"]?.arr()?.map { it.int() }
            val got = StorageCount.read(img, r, samples)?.toList()
            assertEquals("line '${e["text"]}' at width $w", want, got)
            if (got != null) read++
            // the same through RealForgeVision on that layout
            assertEquals(want, RealForgeVision(ForgeAssets.shared, layout).storageCount(img)?.toList())
        }
        assertTrue("too few lines read: $read", read >= 6)
    }

    @Test
    fun blankOrNoisyLineDoesNotRead() {
        val samples = ForgeAssets.shared.digitSamples
        val w = ForgeLayout.PC_W
        val h = ForgeLayout.PC_H
        val blank = Img(w, h, 3, ByteArray(w * h * 3) { 230.toByte() })
        assertNull(StorageCount.read(blank, ForgeLayout.PC.STORAGE_COUNT_REGION, samples))
        // one wide dark bar (joined characters / covered line): wider than MAX_W
        val d = blank.data.copyOf()
        val r = ForgeLayout.PC.STORAGE_COUNT_REGION
        for (y in r.y0 + 5 until r.y0 + 20) for (x in r.x0 + 10 until r.x0 + 30) d[(y * w + x) * 3 + 1] = 20
        assertNull(StorageCount.read(Img(w, h, 3, d), r, samples))
    }

    @Test
    fun samplesLoaded() {
        val s = ForgeAssets.shared.digitSamples.byChar
        assertEquals(StorageCount.CHARS.toSet(), s.keys)
        for ((ch, list) in s) assertTrue("$ch", list.isNotEmpty())
        assertEquals(Pair(319, 220), ForgeAssets.shared.digits!!.let { it.width to it.height })
    }

    @Test
    fun windowUsesFloorDivisionAndBounds() {
        val w = 20
        val h = 28
        val ink = FloatArray(w * h) { it.toFloat() }
        // centre (3 + 6) // 2 = 4 -> x = 4 - 5 = -1: outside
        assertNull(StorageCount.window(w, h, ink, 3, 6, 0, 0))
        val win = StorageCount.window(w, h, ink, 5, 8, 0, 0)!!    // centre 6 -> x 1
        assertEquals(ink[3 * w + 1], win[0], 0f)
        assertNull(StorageCount.window(w, h, ink, 5, 8, 0, 6))   // rows 9..29 > 28
    }
}
