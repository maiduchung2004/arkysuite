package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.io.InputStream

fun interface DraftFiles {
    fun open(name: String): InputStream?
}

data class DraftInfo(val matches: Int, val firstDay: String, val lastDay: String, val modelSha256: String)

class DraftAssets(val info: DraftInfo, val heroes: HeroList, val model: DraftModel, val labels: Map<String, Img>) {
    fun label(name: String): Img = labels[name] ?: throw IllegalArgumentException("no draft label $name")

    companion object {
        const val ROOT = "/draft/"
        private const val INFO_FORMAT = 1L
        private const val INFO = "info.json"
        private const val MODEL = "model.bin"
        private const val HEROES = "heroes.json"
        private const val PICTURES = "pictures.json"

        val STAGE_LABELS: List<String> = listOf("my_turn", "opp_turn", "ban", "ready")
        val SCREEN_LABELS: List<String> = listOf(
            "vs_logo", "pill_vs", "preban_title", "preban_time", "pill_preban", "rank_silver", "rank_master", "rank_placement",
        )

        val packed = DraftFiles { DraftAssets::class.java.getResourceAsStream(ROOT + it) }

        fun available(files: DraftFiles = packed): Boolean =
            listOf(INFO, MODEL, HEROES, PICTURES).all { name -> files.open(name)?.use { true } ?: false }

        fun load(files: DraftFiles = packed): DraftAssets? {
            val info = files.open(INFO)?.use { parseInfo(it.readBytes()) } ?: return null
            val heroes = HeroList.parse(String(files.need(HEROES).use { it.readBytes() }, Charsets.UTF_8))
            val model = DraftModel(files.need(MODEL).buffered().use { ArrayFile.read(it) })
            val labels = (STAGE_LABELS + SCREEN_LABELS).associateWith { name -> files.need("labels/$name.img").use { E7Im.read(it) } }
            return DraftAssets(info, heroes, model, labels)
        }

        fun pictures(files: DraftFiles = packed): HeroPictureList? = files.open(PICTURES)?.use { HeroPictureList.parse(it.readBytes()) }

        fun icon(key: String, files: DraftFiles = packed): ByteArray? = files.open("icons/$key.png")?.use { it.readBytes() }

        private fun parseInfo(json: ByteArray): DraftInfo {
            val fields = MiniJson.parse(String(json, Charsets.UTF_8)) as? Map<*, *> ?: throw IOException("$INFO: not an object")
            if (fields["format"] != INFO_FORMAT) throw IOException("$INFO: format ${fields["format"]} not supported")
            fun text(name: String): String = fields[name] as? String ?: throw IOException("$INFO: no $name")
            val matches = fields["matches"] as? Long ?: throw IOException("$INFO: no matches")
            return DraftInfo(matches.toInt(), text("first_day"), text("last_day"), text("model_sha256"))
        }

        private fun DraftFiles.need(name: String): InputStream = open(name) ?: throw IOException("missing resource $ROOT$name")
    }
}
