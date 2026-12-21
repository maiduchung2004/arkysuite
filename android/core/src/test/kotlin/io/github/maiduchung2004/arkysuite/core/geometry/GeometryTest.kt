package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.ints
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.long
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.random.Random

/** SPEC.md 6.1.4: GeometryDetector, FrameNormalizer and the base <-> device mapping. */
class GeometryTest {

    // ------------------------------------------------------------------------------------- fixtures (local only)

    /**
     * RealShopVision.readGold on a non-WIDE vision (SPEC.md 2.3): Gold the base frame cannot read (its number blanked)
     * is read in [WideFrame.hudAlt] (here the frame's own top rows); the same pixels as a plain Img read null.
     */
    @Test
    fun goldSecondTryInHudBand_notWideOnly() {
        val doc = VisionFixtures.fixturesOrSkip()
        val v = RealShopVision(ShopAssets.shared)
        assertTrue(!v.wide)
        val rows = FrameNormalizer.HUD_ROWS
        var n = 0
        for (e in doc["images"].arr()) {
            if (n >= 40) break
            val m = e.obj()
            val gold = m["truth"]?.obj()?.get("gold").long() ?: continue
            val base = VisionFixtures.png(m["base"] as String)
            if (v.readResource(base, 0, null) != gold) continue
            val box = v.resourceBoxes(base)!!.first
            val data = base.data.copyOf()
            for (y in box.y0 until box.y1) for (x in box.x0 until box.x1) for (c in 0 until 3) data[(y * base.width + x) * 3 + c] = 0
            val band = Img(base.width, rows, 3, base.data.copyOf(base.width * rows * 3))
            val plain = Img(base.width, base.height, 3, data)
            assertNull("${m["name"]}: blanked Gold read", v.readResource(plain, 0, null))
            val frame = WideFrame(base.width, base.height, 3, data, band)
            assertEquals("${m["name"]}: Gold from the band", gold, v.readResource(frame, 0, null))
            assertEquals("${m["name"]}: Gold from the band (both)", gold, v.readResources(frame).gold)
            n++
        }
        assertTrue("no fixture frame with a readable Gold", n > 0)
    }

    @Test
    fun fixtureFrames() {
        val doc = VisionFixtures.fixturesOrSkip()
        val v = RealShopVision(ShopAssets.shared)
        val norm = FrameNormalizer()
        val geo = doc["geometry"].arr()
        assertEquals(5, geo.size)
        for (e in geo) {
            val m = e.obj()
            val name = m["name"] as String
            val frame = VisionFixtures.pngNoCache(m["frame"] as String)
            val want = m["expected"].obj()
            val g = GeometryDetector.detect(frame, 1.0)
            assertNotNull("$name: no geometry", g)
            g!!
            assertEquals("$name: mode", want["mode"], g.mode.name)
            val r = want["rect"].ints()
            for ((got, exp) in listOf(g.content.x to r[0], g.content.y to r[1], g.content.w to r[2], g.content.h to r[3])) {
                assertTrue("$name: rect ${g.content} vs ${r.toList()}", abs(got - exp) <= 2)
            }
            // our normalization vs cv2 INTER_AREA of the expected rect
            val ours = norm.normalize(frame, g)
            val cv = VisionFixtures.pngNoCache(m["cv2_base"] as String)
            assertEquals(cv.md5(), m["cv2_base_bgr_md5"])
            var maxD = 0
            var sum = 0L
            for (i in cv.data.indices) {
                val d = abs((ours.data[i].toInt() and 0xFF) - (cv.data[i].toInt() and 0xFF))
                if (d > maxD) maxD = d
                sum += d
            }
            val mean = sum.toDouble() / cv.data.size
            println("$name: ${g.mode} ${g.content}, normalize vs cv2: max |d| $maxD, mean |d| ${"%.5f".format(mean)}")
            assertTrue("$name: normalize max |d| $maxD", maxD <= 2)
            assertTrue("$name: normalize mean |d| $mean", mean <= 0.1)
            // vision decisions on our own normalized frame
            val x = m["vision"].obj()
            assertEquals("$name: is_shop", x["is_shop"], v.isShop(ours))
            assertEquals("$name: is_buy_popup", x["is_buy_popup"], v.isBuyPopup(ours))
            assertEquals("$name: is_refresh_popup", x["is_refresh_popup"], v.isRefreshPopup(ours))
            assertEquals("$name: is_connection_error", x["is_connection_error"], v.isConnectionError(ours))
            val rr = v.readResources(ours)
            val wr = x["read_resources"].obj()
            assertEquals("$name: gold", wr["gold"].long(), rr.gold)
            assertEquals("$name: skystone", wr["skystone"].long(), rr.skystone)
            assertEquals("$name: list", x["list_position"], v.listPosition(ours).name.lowercase())
            for (item in Item.entries) {
                val wfi = x["items"].obj()[item.key].obj()["find_item"].arr().map { it.obj() }
                val fi = v.findItem(ours, item)
                assertEquals("$name: ${item.key} hits", wfi.map { it["buy_y"].int() to it["available"] }, fi.map { it.buyY to it.available })
            }
        }
    }

    // ------------------------------------------------------------------------------------- synthetic (always)

    private fun picture(w: Int, h: Int, seed: Int): Img {
        val r = Random(seed)
        return Img(w, h, 3, ByteArray(w * h * 3) { (20 + r.nextInt(236)).toByte() })
    }

    private fun embed(pic: Img, fw: Int, fh: Int, x: Int, y: Int, fill: (Int, Int) -> Int = { _, _ -> 0 }): Img {
        val out = ByteArray(fw * fh * 3)
        for (yy in 0 until fh) for (xx in 0 until fw) {
            val px = xx - x
            val py = yy - y
            val o = (yy * fw + xx) * 3
            if (px in 0 until pic.width && py in 0 until pic.height) {
                System.arraycopy(pic.data, (py * pic.width + px) * 3, out, o, 3)
            } else {
                val f = fill(xx, yy).toByte()
                out[o] = f; out[o + 1] = f; out[o + 2] = f
            }
        }
        return Img(fw, fh, 3, out)
    }

    private fun check(frame: Img, mode: FrameMode, x: Int, y: Int, w: Int, h: Int) {
        val g = GeometryDetector.detect(frame, 1.0)
        assertNotNull("no geometry for ${frame.width}x${frame.height}", g)
        g!!
        assertEquals(mode, g.mode)
        assertTrue("rect ${g.content} vs ($x,$y,$w,$h)",
            abs(g.content.x - x) <= 2 && abs(g.content.y - y) <= 2 && abs(g.content.w - w) <= 2 && abs(g.content.h - h) <= 2)
        val base = FrameNormalizer().normalize(frame, g)
        assertEquals(ShopLayout.PC_W, base.width)
        assertEquals(ShopLayout.PC_H, base.height)
    }

    @Test
    fun syntheticBars() {
        val pic = picture(1920, 1080, 1)
        check(pic, FrameMode.FULL_16_9, 0, 0, 1920, 1080)
        check(embed(pic, 2400, 1080, 240, 0), FrameMode.PILLARBOX, 240, 0, 1920, 1080)
        check(embed(pic, 2400, 1080, 100, 0), FrameMode.PILLARBOX, 100, 0, 1920, 1080)           // cutout: one-sided
        check(embed(pic, 1920, 1200, 0, 60), FrameMode.LETTERBOX, 0, 60, 1920, 1080)
        // near-black bars (<= 12) still count as bars
        check(embed(pic, 2400, 1080, 240, 0) { x, _ -> x % 13 }, FrameMode.PILLARBOX, 240, 0, 1920, 1080)
        // bars with the picture 1.5 % too wide: snapped to 16:9, centred
        val wide = picture(1950, 1080, 2)
        check(embed(wide, 2400, 1080, 225, 0), FrameMode.PILLARBOX, 240, 0, 1920, 1080)
        // no bars, wider than 16:9: WIDE, centre 16:9 crop (default anchors all CENTER)
        check(picture(2400, 1080, 3), FrameMode.WIDE, 240, 0, 1920, 1080)
        // wide picture next to a one-sided cutout bar: still WIDE, centre 16:9 crop of the inner rect
        check(embed(picture(2300, 1080, 7), 2400, 1080, 100, 0), FrameMode.WIDE, 100 + 190, 0, 1920, 1080)
        // game capped at 19.5:9 on a 20:9 screen: two thin bars, still WIDE
        check(embed(picture(2340, 1080, 8), 2400, 1080, 30, 0), FrameMode.WIDE, 30 + 210, 0, 1920, 1080)
        // no bars, narrower (tablet 4:3): centre crop of the full width
        check(picture(1440, 1080, 4), FrameMode.LETTERBOX, 0, 135, 1440, 810)
    }

    @Test
    fun panelOnSideBarDoesNotShiftContent() {
        val pic = picture(1920, 1080, 11)
        val panel = IntRect(10, 130, 440, 360)
        // Paint bright panel pixels over the left black bar (x = 10..449, y = 130..489)
        val frame = embed(pic, 2400, 1080, 240, 0) { x, y ->
            if (x >= panel.x && x < panel.right && y >= panel.y && y < panel.bottom) 200 else 0
        }
        val g = GeometryDetector.detect(frame, 1.0, ignore = panel)!!
        assertEquals(FrameMode.PILLARBOX, g.mode)
        assertEquals(IntRect(240, 0, 1920, 1080), g.content)
    }

    /**
     * LETTERBOX with a scale above 1 and a capture row under the picture: the second HUD band (SPEC.md 2.3) is the top
     * HUD_ROWS rows of the whole content resized one capture row lower (same scale), on the area-table path (1512 wide,
     * the 3:2 tablet) and the box path (1920 wide, scale 2). No band without a row under the content or at scale 1.
     */
    @Test
    fun letterboxSecondHudBand() {
        val rows = FrameNormalizer.HUD_ROWS
        for ((pw, fh) in listOf(1512 to 1080, 1920 to 1200)) {
            val ph = Math.round(pw * 9.0 / 16).toInt()
            val frame = embed(picture(pw, ph, pw), pw, fh, 0, (fh - ph) / 2)
            val g = GeometryDetector.detect(frame, 1.0)!!
            assertEquals(FrameMode.LETTERBOX, g.mode)
            val img = FrameNormalizer().normalize(frame, g)
            assertTrue("${pw}x$fh: no second HUD band", img is WideFrame)
            val alt = (img as WideFrame).hudAlt
            val c = g.content
            val want = Resize.areaU8(frame, c.x, c.y + 1, c.w, c.h, g.baseW, g.baseH)
            assertEquals(g.baseW, alt.width)
            assertEquals(rows, alt.height)
            assertTrue("${pw}x$fh: band != top rows of the shifted resize",
                alt.data.contentEquals(want.data.copyOf(g.baseW * rows * 3)))
            assertTrue("${pw}x$fh: band equals the base frame", !alt.data.contentEquals(img.data.copyOf(g.baseW * rows * 3)))
        }
        // the picture down to the last row (no bar under it) and scale 1: no band
        val full = picture(1920, 1080, 9)
        assertTrue(FrameNormalizer().normalize(full, GeometryDetector.detect(full, 1.0)!!) !is WideFrame)
        val one = embed(picture(960, 540, 10), 960, 600, 0, 30)
        val g1 = GeometryDetector.detect(one, 1.0)!!
        assertEquals(IntRect(0, 30, 960, 540), g1.content)
        assertTrue(FrameNormalizer().normalize(one, g1) !is WideFrame)
    }

    @Test
    fun syntheticRejects() {
        assertNull("black frame", GeometryDetector.detect(Img(1920, 1080, 3, ByteArray(1920 * 1080 * 3)), 1.0))
        assertNull("dark frame (max 9)", GeometryDetector.detect(Img(64, 36, 3, ByteArray(64 * 36 * 3) { 9 }), 1.0))
        // side bars around a picture far from 16:9 -> unsupported
        assertNull(GeometryDetector.detect(embed(picture(1000, 1080, 5), 2400, 1080, 700, 0), 1.0))
    }

    @Test
    fun wideWithAnchorsUsesFullWidth() {
        val g = GeometryDetector.detect(picture(2400, 1080, 6), 1.0, mapOf("TOPBAR_REGION" to Anchor.RIGHT))!!
        assertEquals(FrameMode.WIDE, g.mode)
        assertEquals(IntRect(0, 0, 2400, 1080), g.content)
        assertEquals(1200, g.baseW)                                 // round(2400 * PC_H / 1080)
        val layout = g.layout(mapOf("TOPBAR_REGION" to Anchor.RIGHT, "ICON_REGION" to Anchor.LEFT))
        assertEquals(377 + 240, layout.TOPBAR_REGION.x0)
        assertEquals(1200, layout.TOPBAR_REGION.x1)
        assertEquals(402, layout.ICON_REGION.x0)
        assertEquals(164 + 120, layout.REFRESH_BTN.first)           // default CENTER: + (1200 - PC_W) / 2
    }

    @Test
    fun deviceMapping() {
        // K70 Pro: display 3200 x 1440 captured at 2400 x 1080 (scale 0.75), pillarboxed 1920 x 1080 content
        val g = Geometry(2400, 1080, 0.75, IntRect(240, 0, 1920, 1080), FrameMode.PILLARBOX)
        val (x0, y0) = g.toDevice(0.0, 0.0)
        assertEquals(320f, x0, 1e-3f)
        assertEquals(0f, y0, 1e-3f)
        val (x1, y1) = g.toDevice(ShopLayout.PC_W.toDouble(), ShopLayout.PC_H.toDouble())
        assertEquals(2880f, x1, 1e-3f)
        assertEquals(1440f, y1, 1e-3f)
        val r = Random(7)
        repeat(10_000) {
            val bx = r.nextDouble(0.0, ShopLayout.PC_W.toDouble())
            val by = r.nextDouble(0.0, ShopLayout.PC_H.toDouble())
            val (dx, dy) = g.toDevice(bx, by)
            val back = g.toBase(dx, dy)
            assertNotNull(back)
            assertEquals(bx, back!!.first, 1e-3)
            assertEquals(by, back.second, 1e-3)
        }
        assertNull("left bar", g.toBase(100f, 500f))
        assertNull("right bar", g.toBase(3000f, 500f))
        assertEquals("2400x1080:PILLARBOX:240,0,1920,1080", g.key)
        assertTrue(!g.tooSmall)
        assertTrue(Geometry(1280, 720, 1.0, IntRect(0, 0, 900, 506), FrameMode.FULL_16_9).tooSmall)
    }

    @Test
    fun sameCapture_needsSameSizeAndScale() {
        // locked on 2400x1080 (capture 2400x1080, scale 1); CaptureFrameSource computes the scale as bufW / gameW
        val g = Geometry(2400, 1080, 2400.0 / 2400, IntRect(0, 0, 2400, 1080), FrameMode.WIDE, baseW = 1200)
        assertTrue(g.sameCapture(2400, 1080, 2400.0 / 2400))
        // 3200x1440 is captured at 2400x1080 too (height capped at 1080), at scale 0.75: not the same capture
        assertTrue(!g.sameCapture(2400, 1080, 2400.0 / 3200))
        assertTrue(!g.sameCapture(2340, 1080, 1.0))
        // the same capture at 0.75: a tap at base (600, 270) maps to other device px than at scale 1
        val q = Geometry(2400, 1080, 2400.0 / 3200, IntRect(0, 0, 2400, 1080), FrameMode.WIDE, baseW = 1200)
        assertTrue(q.sameCapture(2400, 1080, 2400.0 / 3200))
        assertTrue(g.toDevice(600.0, 270.0) != q.toDevice(600.0, 270.0))
    }

    @Test
    fun normalizeRgba_matchesToBgrAndNormalize_bitForBit() {
        data class Case(val bufW: Int, val bufH: Int, val rowPad: Int, val g: Geometry)
        val norm = FrameNormalizer()
        val cases = listOf(
            Case(960, 540, 0, Geometry(960, 540, 1.0, IntRect(0, 0, 960, 540), FrameMode.FULL_16_9)),
            Case(1920, 1080, 64, Geometry(1920, 1080, 1.0, IntRect(0, 0, 1920, 1080), FrameMode.FULL_16_9)),
            Case(2400, 1080, 128, Geometry(2400, 1080, 1.0, IntRect(240, 0, 1920, 1080), FrameMode.WIDE)),
            Case(1512, 1080, 32, Geometry(1512, 1080, 1.0, IntRect(0, 114, 1512, 851), FrameMode.LETTERBOX)),
            Case(2400, 1080, 0, Geometry(2400, 1080, 1.0, IntRect(0, 0, 2400, 1080), FrameMode.WIDE, baseW = 1200)),
        )
        val rng = Random(42)
        for ((bufW, bufH, rowPad, g) in cases) {
            val pixelStride = 4
            val rowStride = bufW * pixelStride + rowPad
            val rgba = ByteArray(bufH * rowStride)
            rng.nextBytes(rgba)
            val buf = java.nio.ByteBuffer.wrap(rgba)
            val fullBgr = ByteArray(bufW * bufH * 3)
            var o = 0
            for (y in 0 until bufH) {
                var i = y * rowStride
                for (x in 0 until bufW) {
                    fullBgr[o] = rgba[i + 2]
                    fullBgr[o + 1] = rgba[i + 1]
                    fullBgr[o + 2] = rgba[i]
                    o += 3
                    i += pixelStride
                }
            }
            val fullImg = Img(bufW, bufH, 3, fullBgr)
            for (hudAlt in listOf(false, true)) {
                val expected = norm.normalize(fullImg, g, hudAlt)
                val actual = norm.normalizeRgba(buf, bufW, bufH, rowStride, pixelStride, g, hudAlt)
                assertEquals("type ${bufW}x$bufH ${g.mode} hudAlt=$hudAlt", expected is WideFrame, actual is WideFrame)
                assertTrue("base mismatch ${bufW}x$bufH ${g.mode} hudAlt=$hudAlt", expected.data.contentEquals(actual.data))
                if (expected is WideFrame && actual is WideFrame) {
                    assertTrue("hudAlt mismatch ${bufW}x$bufH ${g.mode}", expected.hudAlt.data.contentEquals(actual.hudAlt.data))
                }
            }
        }
    }
}
