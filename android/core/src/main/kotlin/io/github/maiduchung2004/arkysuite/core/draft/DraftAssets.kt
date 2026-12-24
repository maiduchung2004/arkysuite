package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.E7Im
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.io.InputStream
import java.time.DateTimeException
import java.time.LocalDate

fun interface DraftFiles {
    fun open(name: String): InputStream?
}

data class DraftInfo(val matches: Int, val firstDay: String, val lastDay: String, val modelSha256: String) {
    fun isNewerThan(other: DraftInfo): Boolean = compareValuesBy(this, other, DraftInfo::lastDay, DraftInfo::matches) > 0
}

class DraftAssets(val info: DraftInfo, val heroes: HeroList, val model: DraftModel, val labels: Map<String, Img>) {
    fun label(name: String): Img = labels[name] ?: throw IllegalArgumentException("no draft label $name")

    companion object {
        const val ROOT = "/draft/"
        private const val INFO_FORMAT = 1L
        const val INFO = "info.json"
        const val MODEL = "model.bin"
        const val HEROES = "heroes.json"
        const val PICTURES = "pictures.json"

        val STAGE_LABELS: List<String> = listOf("my_turn", "opp_turn", "ban", "ready")
        val SCREEN_LABELS: List<String> = listOf(
            "vs_logo", "pill_vs", "preban_title", "preban_time", "pill_preban", "rank_silver", "rank_master", "rank_placement",
        )

        val packed = DraftFiles { DraftAssets::class.java.getResourceAsStream(ROOT + it) }

        fun available(files: DraftFiles = packed): Boolean =
            listOf(INFO, MODEL, HEROES, PICTURES).all { name -> files.open(name)?.use { true } ?: false }

        fun load(files: DraftFiles = packed): DraftAssets? {
            val info = info(files) ?: return null
            val heroes = HeroList.parse(String(files.need(HEROES).use { it.readBytes() }, Charsets.UTF_8))
            val model = DraftModel(files.need(MODEL).buffered().use { ArrayFile.read(it) })
            val labels = (STAGE_LABELS + SCREEN_LABELS).associateWith { name -> files.need("labels/$name.img").use { E7Im.read(it) } }
            return DraftAssets(info, heroes, model, labels)
        }

        fun pictures(files: DraftFiles = packed): HeroPictureList? = files.open(PICTURES)?.use { HeroPictureList.parse(it.readBytes()) }

        fun icon(key: String, files: DraftFiles = packed): ByteArray? = files.open("icons/$key.png")?.use { it.readBytes() }

        fun info(files: DraftFiles = packed): DraftInfo? = files.open(INFO)?.use { info(fields(it.readBytes())) }

        internal fun fields(json: ByteArray): Map<*, *> =
            MiniJson.parse(String(json, Charsets.UTF_8)) as? Map<*, *> ?: throw IOException("$INFO: not an object")

        internal fun info(fields: Map<*, *>): DraftInfo {
            if (fields["format"] != INFO_FORMAT) throw IOException("$INFO: format ${fields["format"]} not supported")
            fun text(name: String): String = fields[name] as? String ?: throw IOException("$INFO: no $name")
            fun day(name: String): String = try {
                LocalDate.parse(text(name)).toString()
            } catch (_: DateTimeException) {
                throw IOException("$INFO: bad $name")
            }
            val matches = fields["matches"] as? Long ?: throw IOException("$INFO: no matches")
            return DraftInfo(matches.toInt(), day("first_day"), day("last_day"), text("model_sha256"))
        }

        private fun DraftFiles.need(name: String): InputStream = open(name) ?: throw IOException("missing resource $ROOT$name")
    }
}
