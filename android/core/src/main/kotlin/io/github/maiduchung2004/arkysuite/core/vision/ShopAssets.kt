package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.ocr.GlyphTemplates
import io.github.maiduchung2004.arkysuite.core.ocr.KnnSamples
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * The converted Secret Shop templates (SPEC.md 3), loaded from the classpath folder /secretshop/ (Java resources of
 * :core: works in JVM tests and on Android). [load] checks every md5 against manifest.json, so a stale conversion
 * fails loudly.
 */
class ShopAssets(
    val items: Map<Item, Img>, val coin: Img, val resGold: Img, val resStone: Img, val shopMark: Img,
    val buyPopup: Img, val refreshPopup: Img, val connRetry: Img,
    /** 96 %, 100 %, 104 % (pre-scaled with cv2 INTER_AREA by tools/export_fixtures.py). */
    val popupItems: Map<Item, List<Img>>,
    val digits: KnnSamples, val glyphs: GlyphTemplates,
) {
    companion object {
        const val ROOT = "/secretshop/"
        val POPUP_SCALES = listOf("096", "100", "104")

        /** Loaded once per process (the assets never change at run time). */
        val shared: ShopAssets by lazy { load() }

        fun load(): ShopAssets {
            @Suppress("UNCHECKED_CAST")
            val manifest = MiniJson.parse(text("manifest.json")) as Map<String, Any?>
            @Suppress("UNCHECKED_CAST")
            val files = manifest["files"] as Map<String, Map<String, Any?>>

            fun img(name: String): Img {
                val file = "$name.img"
                val m = files[file] ?: throw IOException("manifest has no $file")
                val im = stream(file).use { E7Im.read(it) }
                if (im.width.toLong() != m["w"] || im.height.toLong() != m["h"] || im.channels.toLong() != m["c"]) {
                    throw IOException("$file: size ${im.width}x${im.height}x${im.channels} differs from manifest")
                }
                if (im.md5() != m["bgr_md5"]) throw IOException("$file: md5 differs from manifest (stale conversion?)")
                return im
            }

            val items = Item.entries.associateWith { img(it.key) }
            val popup = Item.entries.associateWith { item -> POPUP_SCALES.map { img("popup_${item.key}_$it") } }

            val digits = stream("digits.bin").use { KnnSamples.read(it) }
            val dm = files["digits.bin"] ?: throw IOException("manifest has no digits.bin")
            if (digits.n.toLong() != dm["n"] || digits.dim.toLong() != dm["dim"]) throw IOException("digits.bin shape")
            if ((digits.xMd5 ?: Img.md5Hex(floatBytes(digits.x))) != dm["x_md5"] || Img.md5Hex(digits.labels) != dm["y_md5"]) {
                throw IOException("digits.bin: md5 differs from manifest")
            }
            val glyphs = stream("glyphs.bin").use { GlyphTemplates.read(it) }
            val gm = files["glyphs.bin"] ?: throw IOException("manifest has no glyphs.bin")
            if (glyphs.list.size.toLong() != gm["count"]) throw IOException("glyphs.bin count")
            if (Img.md5Hex(glyphs.pixelBytes()) != gm["pixels_md5"]) throw IOException("glyphs.bin: md5 differs")

            return ShopAssets(
                items = items, coin = img("coin"), resGold = img("res_gold"), resStone = img("res_stone"),
                shopMark = img("screen_shop"), buyPopup = img("popup_buy"), refreshPopup = img("popup_refresh"),
                connRetry = img("conn_retry"), popupItems = popup, digits = digits, glyphs = glyphs,
            )
        }

        private fun stream(name: String): InputStream =
            ShopAssets::class.java.getResourceAsStream(ROOT + name) ?: throw IOException("missing resource $ROOT$name")

        private fun text(name: String): String = stream(name).use { it.readBytes().toString(Charsets.UTF_8) }

        private fun floatBytes(a: FloatArray): ByteArray {
            val bb = ByteBuffer.allocate(a.size * 4).order(ByteOrder.LITTLE_ENDIAN)
            for (v in a) bb.putFloat(v)
            return bb.array()
        }
    }
}
