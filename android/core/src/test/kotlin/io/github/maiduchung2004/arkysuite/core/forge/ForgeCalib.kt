package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt

/**
 * Test-only access to idle-forge/calib (LOCAL ONLY, git-ignored: the frames show player names). Tests call [orSkip],
 * which uses JUnit Assume, so they are skipped when calib/ is absent. Two folders (CALIB.md section 4): [NATIVE]
 * (frames by game version, <screen>[_<state>][_N]_<W>x<H>.png) and [REG] (older or irregular frames at their real size
 * and the recordings rec_a / rec_b / rec_c); the ordered sets of [REG] come from idle-forge/tests/calib_sets.json.
 */
object ForgeCalib {
    const val NATIVE = "epic_seven_1.0.1053"
    const val REG = "regressions"

    val dir: File? by lazy {
        listOf(File("../../idle-forge/calib"), File("../idle-forge/calib"), File("idle-forge/calib"))
            .firstOrNull { File(it, REG).isDirectory }
    }

    /** The ordered sets of idle-forge/tests/calib_sets.json (names only; committed, so present without calib/). */
    @Suppress("UNCHECKED_CAST")
    val sets: Map<String, Any?> by lazy {
        val f = listOf(File("../../idle-forge/tests/calib_sets.json"), File("../idle-forge/tests/calib_sets.json"),
            File("idle-forge/tests/calib_sets.json")).first { it.isFile }
        MiniJson.parse(f.readText(Charsets.UTF_8)) as Map<String, Any?>
    }

    /** Path relative to idle-forge/ of a [REG] frame, e.g. reg("main_3_2400x1080.png"). */
    fun reg(name: String): String = "calib/$REG/$name"

    /** The frame names (in [REG]) of calib_sets.json set [key], in their listed order. */
    @Suppress("UNCHECKED_CAST")
    fun set(key: String): List<String> = sets.getValue(key) as List<String>

    fun orSkip(): File {
        org.junit.Assume.assumeTrue("idle-forge/calib missing (local only): forge calib tests skipped", dir != null)
        return dir!!
    }

    private val cache = ConcurrentHashMap<String, Img>()

    /** A calib PNG (path relative to idle-forge/, e.g. "calib/regressions/main_966x543.png") as BGR, full size. */
    fun full(rel: String): Img = cache.getOrPut("full:$rel") { VisionFixtures.decode(File(dir!!.parentFile, rel)) }

    /** The base frame :app would get for a calib frame with no bars: [toBase] of [full]. */
    fun base(rel: String): Img = cache.getOrPut("base:$rel") { toBase(full(rel)) }

    /** idle-forge build_assets.to_base (the PC tool and export_forge.py): about 16:9 -> PC_W x PC_H, wider (more than
     *  0.02 above 16:9) -> height PC_H, width round(w * PC_H / h); INTER_AREA like FrameNormalizer, kept as is when it
     *  is the size already. The old calib frames (966 x 543, 1206 x 543) are resampled a second time. */
    fun toBase(f: Img): Img {
        val wide = f.width.toDouble() / f.height > ForgeLayout.PC_W.toDouble() / ForgeLayout.PC_H + 0.02
        val w = if (wide) (f.width * ForgeLayout.PC_H.toDouble() / f.height).roundToInt() else ForgeLayout.PC_W
        if (f.width == w && f.height == ForgeLayout.PC_H) return f
        val g = Geometry(f.width, f.height, 1.0, IntRect(0, 0, f.width, f.height), FrameMode.WIDE, baseW = w)
        return FrameNormalizer().normalize(f, g)
    }
}
