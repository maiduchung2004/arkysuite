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

object ForgeCalib {
    const val NATIVE = "epic_seven_1.0.1053"
    const val REG = "regressions"

    val dir: File? by lazy {
        listOf(File("../../idle-forge/calib"), File("../idle-forge/calib"), File("idle-forge/calib"))
            .firstOrNull { File(it, REG).isDirectory }
    }

    @Suppress("UNCHECKED_CAST")
    val sets: Map<String, Any?> by lazy {
        val f = listOf(File("../../idle-forge/tests/calib_sets.json"), File("../idle-forge/tests/calib_sets.json"),
            File("idle-forge/tests/calib_sets.json")).first { it.isFile }
        MiniJson.parse(f.readText(Charsets.UTF_8)) as Map<String, Any?>
    }

    fun reg(name: String): String = "calib/$REG/$name"

    @Suppress("UNCHECKED_CAST")
    fun set(key: String): List<String> = sets.getValue(key) as List<String>

    fun orSkip(): File {
        org.junit.Assume.assumeTrue("idle-forge/calib missing (local only): forge calib tests skipped", dir != null)
        return dir!!
    }

    private val cache = ConcurrentHashMap<String, Img>()

    fun full(rel: String): Img = cache.getOrPut("full:$rel") { VisionFixtures.decode(File(dir!!.parentFile, rel)) }

    fun base(rel: String): Img = cache.getOrPut("base:$rel") { toBase(full(rel)) }

    fun toBase(f: Img): Img {
        val wide = f.width.toDouble() / f.height > ForgeLayout.PC_W.toDouble() / ForgeLayout.PC_H + 0.02
        val w = if (wide) (f.width * ForgeLayout.PC_H.toDouble() / f.height).roundToInt() else ForgeLayout.PC_W
        if (f.width == w && f.height == ForgeLayout.PC_H) return f
        val g = Geometry(f.width, f.height, 1.0, IntRect(0, 0, f.width, f.height), FrameMode.WIDE, baseW = w)
        return FrameNormalizer().normalize(f, g)
    }
}
