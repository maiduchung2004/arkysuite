package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.roundToInt

/**
 * Test-only access to idle-forge/calib (LOCAL ONLY, git-ignored: the frames show player names). Tests call [orSkip],
 * which uses JUnit Assume, so they are skipped when calib/ is absent.
 */
object ForgeCalib {
    val dir: File? by lazy {
        listOf(File("../../idle-forge/calib"), File("../idle-forge/calib"), File("idle-forge/calib"))
            .firstOrNull { File(it, "user").isDirectory }
    }

    fun orSkip(): File {
        org.junit.Assume.assumeTrue("idle-forge/calib missing (local only): forge calib tests skipped", dir != null)
        return dir!!
    }

    private val cache = ConcurrentHashMap<String, Img>()

    /** A calib PNG (path relative to idle-forge/, e.g. "calib/user/u01.png") as BGR, full size. */
    fun full(rel: String): Img = cache.getOrPut("full:$rel") { VisionFixtures.decode(File(dir!!.parentFile, rel)) }

    /** The base frame :app would get: height 543, width round(w * 543 / h), INTER_AREA like FrameNormalizer. */
    fun base(rel: String): Img = cache.getOrPut("base:$rel") {
        val f = full(rel)
        if (f.height == 543) f else {
            val w = (f.width * 543.0 / f.height).roundToInt()
            val g = Geometry(f.width, f.height, 1.0, IntRect(0, 0, f.width, f.height), FrameMode.WIDE, baseW = w)
            FrameNormalizer().normalize(f, g)
        }
    }
}
