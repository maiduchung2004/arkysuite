package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.DataInputStream
import java.io.File

class ForgeCalibPlacesTest {

    private fun pc(rel: String): Img {
        ForgeCalib.orSkip()
        val f = ForgeCalib.full(rel)
        val g = Geometry(f.width, f.height, 1.0, IntRect(0, 0, f.width, f.height), FrameMode.WIDE, baseW = ForgeLayout.PC_W)
        return FrameNormalizer().normalize(f, g)
    }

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
        for ((rel, kind) in listOf(ForgeCalib.reg("challenge_failed_1280x720.png") to ForgeScreen.CHALLENGE_FAILED,
                                   ForgeCalib.reg("challenge_success_1280x720.png") to ForgeScreen.CHALLENGE_SUCCESS)) {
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
            val other = if (kind == ForgeScreen.CHALLENGE_FAILED) ForgeScreen.CHALLENGE_SUCCESS else ForgeScreen.CHALLENGE_FAILED
            assertFalse(w.resultPopupAligned(inPlace, other))
        }
    }

    @Test
    fun phoneArrowsInsideUpgradePanel() {
        ForgeCalib.orSkip()
        var n = 0
        for (rel in listOf("upgrade_affordable_2400x1080.png", "upgrade_affordable_2_2400x1080.png",
                "upgrade_locked_2400x1080.png").map { ForgeCalib.reg(it) }) {
            val img = ForgeCalib.base(rel)
            val v = RealForgeVision(ForgeAssets.shared)
            assertTrue(rel, v.lock(ForgeCalib.base(ForgeCalib.reg("main_3_2400x1080.png"))) is ForgeLock.Locked)
            assertEquals(rel, ForgeScreen.UPGRADE, v.screen(img))
            val arrows = v.priceArrows(img)
            for ((x, _) in arrows) assertTrue("$rel arrow at $x outside ${v.layout.UPGRADE_PANEL_X}", v.layout.priceTapInPanel(x))
            n += arrows.size
        }
        assertTrue("no arrow found on the phone Upgrade frames", n > 0)
    }

    @Test
    fun secondLookAtOnePicture_followsTheLayoutAndThePicture() {
        ForgeCalib.orSkip()
        val main = ForgeCalib.base(ForgeCalib.reg("main_3_2400x1080.png"))
        val panel = ForgeCalib.base(ForgeCalib.reg("upgrade_locked_2400x1080.png"))
        fun fresh(l: ForgeLayout) = RealForgeVision(ForgeAssets.shared, l)
        val v = fresh(ForgeLayout.provisional(main.width))
        val before = v.layout
        for (img in listOf(panel, panel, main, panel)) {
            assertEquals(fresh(before).screen(img), v.screen(img))
            assertEquals(fresh(before).priceArrows(img), v.priceArrows(img))
        }
        assertTrue(v.lock(main) is ForgeLock.Locked)
        val locked = v.layout
        assertTrue(locked !== before)
        for (img in listOf(panel, main, main, panel)) {
            assertEquals(fresh(locked).screen(img), v.screen(img))
            assertEquals(fresh(locked).priceArrows(img), v.priceArrows(img))
        }
        assertEquals(ForgeScreen.UPGRADE, v.screen(panel))
        assertEquals(ForgeScreen.MAIN, v.screen(main))
    }

    @Test
    fun provisionalScreen_sameAsLocked_onPhoneFrames() {
        val dir = ForgeCalib.orSkip()
        val assets = ForgeAssets.shared
        val frames: Sequence<Pair<String, () -> Img>> = ForgeCalib.set("phone_frames").asSequence()
            .map { ForgeCalib.reg(it) }.map { rel -> rel to { ForgeCalib.base(rel) } } +
            (java.io.File(dir, ForgeCalib.REG).listFiles { f -> f.name.startsWith("rec_c_") && f.name.endsWith(".png") }
                ?: emptyArray()).sortedBy { it.name }
                .asSequence().map { f -> ForgeCalib.reg(f.name) to { ForgeCalib.toBase(VisionFixtures.decode(f)) } }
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
            if (got == ForgeScreen.CHALLENGE_RUN) assertTrue(rel, pv.lock(img) is ForgeLock.NotForge)
        }
        println("phone frames by screen (locked layout): $seen")
        assertTrue("provisional != locked on ${diff.size} frames: ${diff.take(20)}", diff.isEmpty())
        for (id in listOf("main", "upgrade")) assertTrue("no $id frame in the set: $seen", (seen[id] ?: 0) > 0)
    }

    private fun isWide(f: File): Boolean = DataInputStream(f.inputStream().buffered()).use {
        it.readFully(ByteArray(16))
        it.readInt().toDouble() / it.readInt() > ForgeLayout.PC_W.toDouble() / ForgeLayout.PC_H + 0.02
    }

    @Test
    fun fightBeforeTheLock_isNeverAPictureTheLockSearchAnswers() {
        val dir = ForgeCalib.orSkip()
        val stored = dir.walkTopDown().filter { it.extension == "png" && !it.name.startsWith("rec_") && isWide(it) }
            .sortedBy { it.path }.map { f -> f.name to ForgeCalib.toBase(VisionFixtures.decode(f)) }
        val c = ForgeLayout.provisional(1200).c
        val moved = ForgeCalib.set("challenge_1280").asSequence().map { "$it at C" to paste(pc(ForgeCalib.reg(it)), 1200, c) }
        val fights = java.util.TreeSet<String>()
        var looked = 0
        var locks = 0
        val saved = Ncc.exact
        try {
            for ((name, img) in stored + moved) for (exact in listOf(false, true)) {
                Ncc.exact = exact
                looked++
                val v = RealForgeVision(ForgeAssets.shared, ForgeLayout.provisional(img.width))
                val fight = v.screen(img) == ForgeScreen.CHALLENGE_RUN
                val r = v.lock(img)
                if (r is ForgeLock.Locked) locks++
                if (!fight) continue
                fights.add(name)
                assertTrue("$name exact=$exact is a fight before the lock, the search says $r", r is ForgeLock.NotForge)
            }
        } finally {
            Ncc.exact = saved
        }
        println("wide pictures looked at: $looked, locked: $locks, fights before the lock: $fights")
        assertTrue("too few fights: $fights", fights.count { it.startsWith("challenge_battle") && !it.endsWith("at C") } >= 4)
        assertTrue("no picture locks", locks > 0)
    }

    @Test
    fun provisionalScreen_challengeFramesAtC() {
        ForgeCalib.orSkip()
        val w = 1200
        val p = ForgeLayout.provisional(w)
        val c = p.c
        val l = ForgeLayout.of(w, c, c, c)
        val files = ForgeCalib.set("challenge_1280")
        var runs = 0
        for (name in files) {
            val img = paste(pc(ForgeCalib.reg(name)), w, c)
            val want = RealForgeVision(ForgeAssets.shared, l).screen(img)
            val got = RealForgeVision(ForgeAssets.shared, p).screen(img)
            assertEquals(name, want, got)
            if (got == ForgeScreen.CHALLENGE_RUN) runs++
            if (got in ForgeScreen.RESULTS) assertTrue("$name aligned before the lock",
                RealForgeVision(ForgeAssets.shared, p).resultPopupAligned(img, got!!))
        }
        assertTrue("no Challenge-in-progress frame among $files", runs > 0)
        assertEquals(ForgeScreen.CHALLENGE_FAILED, RealForgeVision(ForgeAssets.shared, p).screen(paste(pc(ForgeCalib.reg("challenge_failed_1280x720.png")), w, c)))
        assertEquals(ForgeScreen.CHALLENGE_SUCCESS, RealForgeVision(ForgeAssets.shared, p).screen(paste(pc(ForgeCalib.reg("challenge_success_1280x720.png")), w, c)))
        val old = RealForgeVision(ForgeAssets.shared, ForgeLayout.of(w, 0, 0, 0))
        assertTrue(files.map { paste(pc(ForgeCalib.reg(it)), w, c) }.none { old.screen(it) == ForgeScreen.CHALLENGE_RUN })
    }
}
