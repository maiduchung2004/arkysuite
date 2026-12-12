package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.random.Random

/**
 * RealForgeVision.gameVisible (reopening a gate shut by a late window event, SPEC 5.5): never true on frames that are
 * not the forge, true on the forge screens, and [ForgeVision.layout] never changes. The calib part is LOCAL ONLY
 * (skipped when idle-forge/calib is missing).
 */
class GameVisibleTest {

    private fun noise(w: Int, seed: Int): Img {
        val r = Random(seed)
        return Img(w, 543, 3, ByteArray(w * 543 * 3) { r.nextInt(256).toByte() })
    }

    private fun flat(w: Int, v: Int): Img = Img(w, 543, 3, ByteArray(w * 543 * 3) { v.toByte() })

    @Test
    fun notForge_false_layoutKept() {
        val v = RealForgeVision(ForgeAssets.shared)
        for (img in listOf(noise(1207, 1), noise(966, 2), flat(1207, 0), flat(1207, 255), flat(1207, 128), noise(800, 3))) {
            assertFalse("${img.width}", v.gameVisible(img))
            assertEquals(ForgeLayout.PC, v.layout)
        }
        val locked = ForgeLayout.of(1207, 7, 53, 234)
        val v2 = RealForgeVision(ForgeAssets.shared, locked)
        assertFalse(v2.gameVisible(noise(1207, 4)))
        assertEquals(locked, v2.layout)
    }

    @Test
    fun calibPhone_forgeScreens_true_layoutKept() {
        val dir = ForgeCalib.orSkip()
        val names = File(dir, "phone").list()!!.filter { it.endsWith(".png") && !it.endsWith("s.png") }.sorted()
        assertTrue(names.isNotEmpty())
        for (n in names) {
            val img = ForgeCalib.base("calib/phone/$n")
            val v = RealForgeVision(ForgeAssets.shared)
            assertTrue(n, v.gameVisible(img))
            assertEquals(n, ForgeLayout.PC, v.layout)       // before the lock: the provisional look leaves no trace
            if (v.lock(img) is ForgeLock.Locked) {
                val l = v.layout
                assertTrue(n, v.gameVisible(img))
                assertEquals(n, l, v.layout)
            }
        }
    }
}
