package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.bytes
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.floats
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.max

class SyntheticParityTest {
    private val doc = VisionFixtures.synthetic

    @Test
    fun resizeFloatArea12x16() {
        val cases = doc["resize_float_area_12x16"].arr()
        assertEquals(156, cases.size)
        var worst = 0.0
        val bad = ArrayList<String>()
        for (c in cases) {
            val m = c.obj()
            val w = m["w"].int()
            val h = m["h"].int()
            val out = Resize.areaF32(FImg(w, h, m["src"].floats()), 12, 16)
            val want = m["dst"].floats()
            var d = 0.0
            for (i in want.indices) d = max(d, abs(out.data[i] - want[i]).toDouble())
            worst = max(worst, d)
            if (d > 1e-5) bad.add("${w}x$h: max |d| = $d")
        }
        println("resize_float_area_12x16: ${cases.size - bad.size}/${cases.size} within 1e-5, worst $worst")
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
    }

    @Test
    fun resizeU8Area() {
        val cases = doc["resize_u8_area"].arr()
        assertEquals(7, cases.size)
        val bad = ArrayList<String>()
        for (c in cases) {
            val m = c.obj()
            val sw = m["src_w"].int(); val sh = m["src_h"].int(); val dw = m["dst_w"].int(); val dh = m["dst_h"].int()
            val out = Resize.areaU8(Img(sw, sh, 3, m["src"].bytes()), dw, dh)
            val want = m["dst"].bytes()
            var maxD = 0
            var exact = 0
            for (i in want.indices) {
                val d = abs((out.data[i].toInt() and 0xFF) - (want[i].toInt() and 0xFF))
                maxD = max(maxD, d)
                if (d == 0) exact++
            }
            val ratio = exact.toDouble() / want.size
            println("resize_u8_area ${sw}x$sh -> ${dw}x$dh: max |d| = $maxD, exact ${"%.4f".format(ratio * 100)} %")
            if (maxD > 1 || ratio < 0.99) bad.add("${sw}x$sh -> ${dw}x$dh: max $maxD, exact $ratio")
        }
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
    }

    @Test
    fun gray() {
        val m = doc["gray"].obj()
        val out = Gray.bgr2gray(Img(m["w"].int(), m["h"].int(), 3, m["src"].bytes()))
        val want = m["dst"].bytes()
        assertTrue("gray differs", want.contentEquals(out.data))
    }

    @Test
    fun ncc() {
        val cases = doc["ncc"].arr()
        assertEquals(2, cases.size)
        for (c in cases) {
            val m = c.obj()
            val w = m["w"].int(); val h = m["h"].int(); val tw = m["tw"].int(); val th = m["th"].int()
            val want = m["result"].floats()
            val map = when (m["kind"]) {
                "u8c3" -> Ncc.matchMap(Img(w, h, 3, m["img"].bytes()), Img(tw, th, 3, m["tmpl"].bytes()), Rect(0, 0, w, h))
                else -> Ncc.matchMap(FImg(w, h, m["img"].floats()), FImg(tw, th, m["tmpl"].floats()), Rect(0, 0, w, h))
            }
            assertEquals(m["result_w"].int(), map.width)
            assertEquals(m["result_h"].int(), map.height)
            var worst = 0.0
            for (i in want.indices) worst = max(worst, abs(map.data[i] - want[i]).toDouble())
            println("ncc ${m["kind"]}: max |d| = $worst")
            assertTrue("ncc ${m["kind"]} max |d| = $worst", worst <= 2e-4)
            if (m["kind"] == "u8c3") {
                var flat = 0
                for (y in 0..(15 - th)) for (x in 0..(20 - tw)) {
                    assertEquals("flat window ($x,$y)", 0f, map.get(x, y))
                    assertEquals(0f, want[y * map.width + x])
                    flat++
                }
                assertTrue(flat > 0)
            }
        }
    }

    @Test
    fun aFloorOnlyRejectsWhatStaysFarBelowIt() {
        val picture = blocks(320, 200, seed = 1)
        val there = picture.crop(120, 80, 184, 120)
        val absent = blocks(64, 40, seed = 2)
        val area = Rect(20, 10, 300, 190)
        for (grey in listOf(false, true)) {
            assertEquals(Ncc.best(picture, there, area), Ncc.best(picture, there, area, floor = 0.75, greyFirst = grey))
            assertEquals(Match(Ncc.REJECTED, 20, 10), Ncc.best(picture, absent, area, floor = 0.75, greyFirst = grey))
            assertEquals(Ncc.best(picture, absent, area), Ncc.best(picture, absent, area, floor = 0.0, greyFirst = grey))
        }
        assertTrue(Ncc.best(picture, absent, area).score in 0.0..0.45)
        assertEquals(Ncc.best(picture, absent, area), Ncc.best(picture, absent, area, greyFirst = true))
        Ncc.exact = true
        try {
            assertEquals(Ncc.best(picture, absent, area), Ncc.best(picture, absent, area, floor = 0.75, greyFirst = true))
        } finally {
            Ncc.exact = false
        }
    }

    private fun blocks(w: Int, h: Int, seed: Int): Img {
        val random = java.util.Random(seed.toLong())
        val levels = ByteArray(w * h * 3).also { random.nextBytes(it) }
        return Img(w, h, 3, ByteArray(w * h * 3) { i ->
            val pixel = i / 3
            val x = pixel % w / BLOCK
            val y = pixel / w / BLOCK
            levels[(y * w + x) * 3 + i % 3]
        })
    }

    private companion object {
        const val BLOCK = 8
    }
}
