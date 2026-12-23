package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.image.Img
import java.awt.image.BufferedImage
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import javax.imageio.ImageIO

@Suppress("UNCHECKED_CAST")
object VisionFixtures {
    private val testResources: File by lazy {
        val cands = listOf(File("src/test/resources"), File("core/src/test/resources"))
        cands.firstOrNull { File(it, "parity").isDirectory || File(it, "fixtures").isDirectory }
            ?: File("src/test/resources")
    }

    val fixturesDir: File get() = File(testResources, "fixtures")

    val hasFixtures: Boolean get() = File(fixturesDir, "expected.json").isFile

    fun fixturesOrSkip(): Map<String, Any?> {
        org.junit.Assume.assumeTrue(
            "local fixtures missing: run secret-shop\\.venv\\Scripts\\python.exe android\\tools\\export_fixtures.py fixtures",
            hasFixtures,
        )
        return expected
    }

    val expected: Map<String, Any?> by lazy {
        MiniJson.parse(File(fixturesDir, "expected.json").readText(Charsets.UTF_8)) as Map<String, Any?>
    }

    val synthetic: Map<String, Any?> by lazy {
        val f = File(testResources, "parity/synthetic.json")
        val text = if (f.isFile) f.readText(Charsets.UTF_8)
        else VisionFixtures::class.java.getResourceAsStream("/parity/synthetic.json")!!.readBytes().toString(Charsets.UTF_8)
        MiniJson.parse(text) as Map<String, Any?>
    }

    private val cache = ConcurrentHashMap<String, java.lang.ref.SoftReference<Img>>()

    fun png(rel: String): Img {
        cache[rel]?.get()?.let { return it }
        return decode(File(fixturesDir, rel)).also { cache[rel] = java.lang.ref.SoftReference(it) }
    }

    fun pngNoCache(rel: String): Img = decode(File(fixturesDir, rel))

    fun withBrightCorner(img: Img, area: Rect): Img = painted(img) { x, y, level ->
        val lit = x in area.x0 until area.x1 && y in area.y0 until area.y1 && x - area.x0 >= y - area.y0
        if (lit) maxOf(level, 120) else level
    }

    fun dimmed(img: Img, share: Double): Img = painted(img) { _, _, level -> (level * share).toInt() }

    private inline fun painted(img: Img, level: (Int, Int, Int) -> Int): Img {
        val data = img.data.copyOf()
        for (i in data.indices) {
            val pixel = i / img.channels
            data[i] = level(pixel % img.width, pixel / img.width, data[i].toInt() and 0xFF).toByte()
        }
        return Img(img.width, img.height, img.channels, data)
    }

    fun decode(file: File): Img {
        val bi = ImageIO.read(file) ?: error("cannot decode $file")
        val w = bi.width
        val h = bi.height
        if (bi.type == BufferedImage.TYPE_3BYTE_BGR) {
            val raster = bi.raster
            val data = (raster.dataBuffer as java.awt.image.DataBufferByte).data
            if (data.size == w * h * 3) return Img(w, h, 3, data.copyOf())
        }
        val out = ByteArray(w * h * 3)
        val row = IntArray(w)
        for (y in 0 until h) {
            bi.getRGB(0, y, w, 1, row, 0, w)
            for (x in 0 until w) {
                val p = row[x]
                val o = (y * w + x) * 3
                out[o] = (p and 0xFF).toByte()
                out[o + 1] = ((p shr 8) and 0xFF).toByte()
                out[o + 2] = ((p shr 16) and 0xFF).toByte()
            }
        }
        return Img(w, h, 3, out)
    }

    fun Any?.obj(): Map<String, Any?> = this as Map<String, Any?>
    fun Any?.arr(): List<Any?> = this as List<Any?>
    fun Any?.num(): Double = (this as Number).toDouble()
    fun Any?.int(): Int = (this as Number).toInt()
    fun Any?.long(): Long? = (this as Number?)?.toLong()
    fun Any?.ints(): IntArray = (this as List<Any?>).map { (it as Number).toInt() }.toIntArray()
    fun Any?.floats(): FloatArray = (this as List<Any?>).map { (it as Number).toFloat() }.toFloatArray()
    fun Any?.bytes(): ByteArray = (this as List<Any?>).map { (it as Number).toInt().toByte() }.toByteArray()

    fun rect(v: Any?): Rect? = (v as List<Any?>?)?.let { val a = it.ints(); Rect(a[0], a[1], a[2], a[3]) }
}
