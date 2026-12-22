package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.io.InputStream

class ForgeAssets(val t: Map<String, Img>, val digits: Img? = null) {
    operator fun get(name: String): Img = t[name] ?: throw IllegalArgumentException("no Idle Forge template $name")

    val digitSamples: StorageCount.Samples by lazy {
        StorageCount.samples(digits ?: throw IllegalStateException("no Idle Forge digit samples ($DIGITS.img)"))
    }

    companion object {
        const val ROOT = "/idleforge/"

        val NAMES = listOf(
            "title", "crafting_label", "upgrade_header", "tap_close", "storage_title", "sell_all", "levelup_title",
            "crafting_title", "request_tab", "challenge_title", "full_badge", "fever_100", "price_arrow",
            "retry_button", "failed_title", "success_title", "request_complete", "challenge_intro", "upgrade_button",
            "request_footer", "price_coin", "upgrade_lock", "upgrade_complete", "retry_ask", "mission_word",
            "mission_word_wide",
        )

        const val DIGITS = "storage_digits"

        val shared: ForgeAssets by lazy { load() }

        fun load(): ForgeAssets {
            @Suppress("UNCHECKED_CAST")
            val manifest = MiniJson.parse(text("manifest.json")) as Map<String, Any?>
            @Suppress("UNCHECKED_CAST")
            val files = manifest["files"] as Map<String, Map<String, Any?>>
            fun read(name: String): Img {
                val file = "$name.img"
                val m = files[file] ?: throw IOException("manifest has no $file")
                val im = stream(file).use { E7Im.read(it) }
                if (im.width.toLong() != m["w"] || im.height.toLong() != m["h"] || im.channels.toLong() != m["c"]) {
                    throw IOException("$file: size ${im.width}x${im.height}x${im.channels} differs from manifest")
                }
                if (im.md5() != m["bgr_md5"]) throw IOException("$file: md5 differs from manifest (stale conversion?)")
                return im
            }
            val out = LinkedHashMap<String, Img>()
            for (name in NAMES) out[name] = read(name)
            return ForgeAssets(out, read(DIGITS))
        }

        private fun stream(name: String): InputStream =
            ForgeAssets::class.java.getResourceAsStream(ROOT + name) ?: throw IOException("missing resource $ROOT$name")

        private fun text(name: String): String = stream(name).use { it.readBytes().toString(Charsets.UTF_8) }
    }
}
