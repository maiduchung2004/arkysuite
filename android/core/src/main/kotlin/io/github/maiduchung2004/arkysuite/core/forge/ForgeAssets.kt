package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.io.InputStream

/**
 * The Idle Forge templates (the idle-forge/assets PNG files converted by `android/tools/export_forge.py assets`), loaded from
 * the classpath folder /idleforge/ of :core (works in JVM tests and in the APK). [load] checks every size and md5
 * against manifest.json, so a stale conversion fails loudly. [t] maps the forge.py template name to its image;
 * [digits] is the sample sheet of the storage line "N/cap" (idle-forge/assets/storage_digits.png, read by
 * [StorageCount]), or null in tests that build their own assets.
 */
class ForgeAssets(val t: Map<String, Img>, val digits: Img? = null) {
    operator fun get(name: String): Img = t[name] ?: throw IllegalArgumentException("no Idle Forge template $name")

    /** The digit samples, blurred once (forge.load_digit_samples). */
    val digitSamples: StorageCount.Samples by lazy {
        StorageCount.samples(digits ?: throw IllegalStateException("no Idle Forge digit samples ($DIGITS.img)"))
    }

    companion object {
        const val ROOT = "/idleforge/"

        /** forge.Vision.NAMES + the Android-only lock templates (build_assets.ANDROID_ONLY, and mission_word_wide cut by
         *  export_forge.py WIDE_CROPS). */
        val NAMES = listOf(
            "title", "crafting_label", "upgrade_header", "tap_close", "storage_title", "sell_all", "levelup_title",
            "crafting_title", "request_tab", "challenge_title", "full_badge", "fever_100", "price_arrow",
            "retry_button", "failed_title", "success_title", "request_complete", "challenge_intro", "upgrade_button",
            "request_footer", "price_coin", "upgrade_lock", "upgrade_complete", "retry_ask", "mission_word",
            "mission_word_wide",
        )

        /** The digit sample sheet: loaded and checked like the templates, kept apart from [t]. */
        const val DIGITS = "storage_digits"

        /** Loaded once per process (the templates never change at run time). */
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
