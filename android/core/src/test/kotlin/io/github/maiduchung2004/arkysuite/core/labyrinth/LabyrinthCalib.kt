package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertNotNull
import org.junit.Assume.assumeTrue
import java.io.File
import java.util.concurrent.Callable
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

object LabyrinthCalib {
    const val EXPORT = "auto-repeat-battle\\.venv\\Scripts\\python.exe android\\tools\\export_labyrinth.py"
    private const val THREADS = 4

    private val repo: File by lazy {
        listOf(File("../.."), File(".."), File(".")).first { File(it, "auto-labyrinth/assets").isDirectory }
    }

    val native: File get() = File(repo, "auto-labyrinth/calib/epic_seven_1.0.1053")
    val common: File get() = File(repo, "calib/game_common/epic_seven_1.0.1053")
    val battle: File get() = File(repo, "auto-repeat-battle/calib/epic_seven_1.0.1053")
    val morale: File get() = File(repo, "auto-labyrinth/calib/video_20261129/morale")
    val assets: File get() = File(repo, "auto-labyrinth/assets")

    fun orSkip() = assumeTrue("auto-labyrinth/calib missing (local only): skipped", native.isDirectory && common.isDirectory)

    fun pictures(vararg folders: File): List<File> =
        folders.flatMap { it.listFiles().orEmpty().toList() }.filter { it.extension == "png" }.sortedBy { it.path }

    fun relative(file: File): String = file.relativeTo(repo).invariantSeparatorsPath

    fun state(file: File): String = file.nameWithoutExtension.substringBeforeLast('_')

    fun size(file: File): String = file.nameWithoutExtension.substringAfterLast('_')

    private val locks = ConcurrentHashMap<String, Geometry>()

    fun geometry(size: String): Geometry = locks.getOrPut(size) {
        val reference = VisionFixtures.decode(File(native, "area_select_tirel_$size.png"))
        val geometry = GeometryDetector.detect(reference, 1.0, LabyrinthLayout.WIDE_ANCHORS)
        assertNotNull("no geometry at $size", geometry)
        geometry!!
    }

    fun frame(file: File): Img = normalize(VisionFixtures.decode(file), geometry(size(file)))

    fun normalize(full: Img, geometry: Geometry): Img {
        val c = geometry.content
        if (geometry.mode == FrameMode.FULL_16_9 && c.w == geometry.baseW && c.h == geometry.baseH) return full
        return FrameNormalizer().normalize(full, geometry, needHudAlt = false)
    }

    fun <T> each(files: List<File>, work: (File) -> T): List<T> {
        val pool = Executors.newFixedThreadPool(THREADS)
        try {
            return pool.invokeAll(files.map { Callable { work(it) } }).map { it.get() }
        } finally {
            pool.shutdown()
        }
    }

    @Suppress("UNCHECKED_CAST")
    val synthetic: Map<String, Any?> by lazy {
        val text = LabyrinthCalib::class.java.getResourceAsStream("/parity/labyrinth_synthetic.json")!!
            .use { it.readBytes().toString(Charsets.UTF_8) }
        MiniJson.parse(text) as Map<String, Any?>
    }

    @Suppress("UNCHECKED_CAST")
    fun expectedOrSkip(): Map<String, Any?> {
        orSkip()
        val file = File(VisionFixtures.fixturesDir, "labyrinth_expected.json")
        assumeTrue("fixtures/labyrinth_expected.json missing: run $EXPORT expected", file.isFile)
        return MiniJson.parse(file.readText(Charsets.UTF_8)) as Map<String, Any?>
    }
}
