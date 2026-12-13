package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Places the safety checks rely on, on the local calib frames (LOCAL ONLY: skipped without idle-forge/calib):
 *  - RealForgeVision.resultPopupAligned on the PC Challenge result frames (calib/challenge1280), pasted into a
 *    1200-wide frame at +c (where the phone shows its popups) and 40 px further left: the shifted popup is still
 *    recognised as the result popup, but Back / Confirm must not be tapped;
 *  - every real price arrow on the phone Upgrade frames is inside the Upgrade panel span (ForgeLayout.priceTapInPanel);
 *  - before the lock (ForgeLayout.provisional) RealForgeVision.screen names every phone frame (calib/phone,
 *    calib/phone_rec) exactly as the locked layout does, and the PC Challenge frames pasted at +c (a Challenge in
 *    progress, the result popups) are named and placed the same before and after the lock.
 */
class ForgeCalibPlacesTest {

    private fun pc(rel: String): Img {
        ForgeCalib.orSkip()
        val f = ForgeCalib.full(rel)
        val g = Geometry(f.width, f.height, 1.0, IntRect(0, 0, f.width, f.height), FrameMode.WIDE, baseW = ForgeLayout.PC_W)
        return FrameNormalizer().normalize(f, g)
    }

    /** [src] (PC_W x PC_H) pasted at x [dx] into a black frame [w] wide. */
    private fun paste(src: Img, w: Int, dx: Int): Img {
        val out = ByteArray(w * src.height * 3)
        for (y in 0 until src.height) for (x in 0 until src.width) {
            val tx = x + dx
            if (tx !in 0 until w) continue
            for (ch in 0 until 3) out[(y * w + tx) * 3 + ch] = src.data[(y * src.width + x) * 3 + ch]
        }
        return Img(w, src.height, 3, out)
    }

    @Test
    fun alignedOnlyWhereBackAndConfirmBelong() {
        val wide = ForgeLayout.of(1200, 7, 53, 232)
        for ((rel, kind) in listOf("calib/challenge1280/failed_popup.png" to ForgeScreen.CHALLENGE_FAILED,
                                   "calib/challenge1280/success_popup.png" to ForgeScreen.CHALLENGE_SUCCESS)) {
            val img = pc(rel)
            val v = RealForgeVision(ForgeAssets.shared)
            assertEquals(rel, kind, v.popup(img))
            assertTrue("$rel PC", v.resultPopupAligned(img, kind))
            val w = RealForgeVision(ForgeAssets.shared, wide)
            val inPlace = paste(img, 1200, wide.c)
            assertEquals(rel, kind, w.popup(inPlace))
            assertTrue("$rel at +c", w.resultPopupAligned(inPlace, kind))
            val shifted = paste(img, 1200, wide.c - 40)
            assertEquals("$rel shifted is still that popup", kind, w.popup(shifted))
            assertFalse("$rel shifted 40 px", w.resultPopupAligned(shifted, kind))
            // the other result kind is never "aligned"
            val other = if (kind == ForgeScreen.CHALLENGE_FAILED) ForgeScreen.CHALLENGE_SUCCESS else ForgeScreen.CHALLENGE_FAILED
            assertFalse(w.resultPopupAligned(inPlace, other))
        }
    }

    @Test
    fun phoneArrowsInsideUpgradePanel() {
        ForgeCalib.orSkip()
        var n = 0
        for (rel in listOf("calib/phone/p09_upgrade_arrows.png", "calib/phone/p10_upgrade_arrows2.png", "calib/phone/p02_upgrade.png")) {
            val img = ForgeCalib.base(rel)
            val v = RealForgeVision(ForgeAssets.shared)
            assertTrue(rel, v.lock(ForgeCalib.base("calib/phone/p05_main.png")) is ForgeLock.Locked)
            assertEquals(rel, ForgeScreen.UPGRADE, v.screen(img))
            val arrows = v.priceArrows(img)
            for ((x, _) in arrows) assertTrue("$rel arrow at $x outside ${v.layout.UPGRADE_PANEL_X}", v.layout.priceTapInPanel(x))
            n += arrows.size
        }
        assertTrue("no arrow found on the phone Upgrade frames", n > 0)
    }

    @Test
    fun provisionalScreen_sameAsLocked_onPhoneFrames() {
        val dir = ForgeCalib.orSkip()
        val assets = ForgeAssets.shared
        // calib/phone frames are 2400 x 1080 (normalised to 1200 x 540, cached); calib/phone_rec frames (1206 x 543,
        // brought to 1199 x 540 like build_assets.to_base) are many: decoded one at a time, not cached
        val frames: Sequence<Pair<String, () -> Img>> = listOf("p01", "p02_upgrade", "p03_closed", "p04_storage", "p05_main",
            "p06_challenge", "p07_main", "p08_badge", "p09_upgrade_arrows", "p10_upgrade_arrows2", "p11_closed",
            "p12_levelup_new_upgrade").asSequence().map { "calib/phone/$it.png" }.map { rel -> rel to { ForgeCalib.base(rel) } } +
            (java.io.File(dir, "phone_rec").listFiles { f -> f.name.endsWith(".png") } ?: emptyArray()).sortedBy { it.name }
                .asSequence().map { f -> "calib/phone_rec/${f.name}" to { ForgeCalib.toBase(VisionFixtures.decode(f)) } }
        val locked = HashMap<Int, RealForgeVision>()
        val seen = java.util.TreeMap<String, Int>()
        val diff = ArrayList<String>()
        for ((rel, load) in frames) {
            val img = load()
            assertEquals(rel, ForgeLayout.PC_H, img.height)
            val w = img.width
            val lv = locked.getOrPut(w) {
                val v = RealForgeVision(assets)
                val main = frames.map { it.second() }.firstOrNull { it.width == w && v.lock(it) is ForgeLock.Locked }
                assertNotNull("no frame $w wide locks", main)
                v
            }
            val pv = RealForgeVision(assets, ForgeLayout.provisional(w))
            val want = lv.screen(img)
            val got = pv.screen(img)
            seen.merge(want?.id ?: "unknown", 1, Int::plus)
            if (want != got) diff.add("$rel locked=${want?.id} provisional=${got?.id}")
        }
        println("phone frames by screen (locked layout): $seen")
        assertTrue("provisional != locked on ${diff.size} frames: ${diff.take(20)}", diff.isEmpty())
        for (id in listOf("main", "upgrade")) assertTrue("no $id frame in the set: $seen", (seen[id] ?: 0) > 0)
    }

    @Test
    fun provisionalScreen_challengeFramesAtC() {
        ForgeCalib.orSkip()
        val w = 1200
        val p = ForgeLayout.provisional(w)
        val c = p.c
        // a PC frame pasted at +c is the phone layout with tl = col = r = c (a plausible lock)
        val l = ForgeLayout.of(w, c, c, c)
        val files = java.io.File(ForgeCalib.dir!!, "challenge1280").listFiles { f -> f.name.endsWith(".png") }!!.map { it.name }.sorted()
        var runs = 0
        for (name in files) {
            val img = paste(pc("calib/challenge1280/$name"), w, c)
            val want = RealForgeVision(ForgeAssets.shared, l).screen(img)
            val got = RealForgeVision(ForgeAssets.shared, p).screen(img)
            assertEquals(name, want, got)
            if (got == ForgeScreen.CHALLENGE_RUN) runs++
            if (got in ForgeScreen.RESULTS) assertTrue("$name aligned before the lock",
                RealForgeVision(ForgeAssets.shared, p).resultPopupAligned(img, got!!))
        }
        assertTrue("no Challenge-in-progress frame among $files", runs > 0)
        assertEquals(ForgeScreen.CHALLENGE_FAILED, RealForgeVision(ForgeAssets.shared, p).screen(paste(pc("calib/challenge1280/failed_popup.png"), w, c)))
        assertEquals(ForgeScreen.CHALLENGE_SUCCESS, RealForgeVision(ForgeAssets.shared, p).screen(paste(pc("calib/challenge1280/success_popup.png"), w, c)))
        // the old provisional regions (tl = col = 0) did not see the Challenge in progress at col = c
        val old = RealForgeVision(ForgeAssets.shared, ForgeLayout.of(w, 0, 0, 0))
        assertTrue(files.map { paste(pc("calib/challenge1280/$it"), w, c) }.none { old.screen(it) == ForgeScreen.CHALLENGE_RUN })
    }
}
