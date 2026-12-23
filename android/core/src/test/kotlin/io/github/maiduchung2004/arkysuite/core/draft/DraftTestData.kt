package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import java.io.File
import java.util.zip.GZIPInputStream
import javax.imageio.ImageIO
import org.junit.Assume.assumeTrue

@Suppress("UNCHECKED_CAST")
open class DraftTestData(private val root: File) {
    companion object : DraftTestData(File("../draft-data")) {
        const val MISSING = "no draft-data"

        val assets: DraftAssets by lazy { checkNotNull(DraftAssets.load()) { "draft-data is not packed into the resources" } }

        fun Any?.obj(): Map<String, Any?> = this as Map<String, Any?>
        fun Any?.list(): List<Any?> = this as List<Any?>
        fun Any?.objects(): List<Map<String, Any?>> = this as List<Map<String, Any?>>
        fun Any?.texts(): List<String> = this as List<String>
        fun Any?.number(): Double = (this as Number).toDouble()
        fun Any?.int(): Int = (this as Number).toInt()

        fun <T> bySide(value: Any?, make: (Any?) -> T): BySide<T> = BySide.of { make(value.obj()[it.key]) }

        fun heroes(value: Any?): BySide<List<String?>> = bySide(value) { it as List<String?> }

        fun reading(value: Any?): BoardReading? {
            val fields = value as? Map<String, Any?> ?: return null
            return BoardReading(
                Stage.of(fields["stage"] as String)!!,
                bySide(fields) { cards -> cards.objects().map(::card) },
                fields["prebans"]?.objects()?.map(::preban),
                (fields["stage_score"] ?: 1.0).number(),
            )
        }

        private fun card(fields: Map<String, Any?>) = CardReading(
            fields["hero"] as String?, CardState.of(fields["state"] as String)!!, fields["guess"] as String?,
            fields["score"].number(), fields["gap"].number(), fields["gain"].number(), fields["dimmed"] as Boolean,
        )

        private fun preban(fields: Map<String, Any?>) = PrebanReading(
            fields["hero"] as String?, fields["guess"] as String?, fields["score"].number(), fields["gap"].number(), fields["gain"].number(),
        )

        fun screen(value: Any?): ScreenReading = value.obj().let {
            ScreenReading(PreDraftScreen.of(it["screen"] as String?), Side.of(it["first_pick"] as String?), OpponentRank.of(it["rank"] as String?))
        }

        fun board(value: Any?): Board? {
            val fields = value as? Map<String, Any?> ?: return null
            return Board(
                Side.of(fields["first_pick"] as String?), heroes(fields["picks"]), heroes(fields["prebans"]),
                bySide(fields["banned"]) { (it as Number?)?.toInt() }, Stage.of(fields["stage"] as String?),
                fields["read_at"].number(), fields["changed_at"].number(), fields["upcoming"] as Boolean,
            )
        }

        fun context(value: Any?): MatchContext = value.obj().let {
            MatchContext(it["my_grade"] as String?, it["opp_grade"] as String?, it["rule"] as String?, it["owned"].texts().toSet())
        }

        fun phrase(value: Any?): Phrase? = (value as? Map<String, Any?>)?.let { Phrase(it["key"] as String, it["args"].texts()) }

        private fun word(key: Any?): Phrase? = (key as String?)?.let { Phrase(it) }

        private fun turn(value: Any?): PickTurn? = (value as? List<Any?>)?.let { (side, card, number) -> PickTurn(Side.of(side as String)!!, card.int(), number.int()) }

        private fun row(kind: AdviceKind, fields: Map<String, Any?>): AdviceRow {
            val hero = fields["hero"] as String
            fun number(name: String) = fields[name].number()
            fun text(name: String) = fields[name] as String
            return when (kind) {
                AdviceKind.PREBAN -> AdviceRow.Preban(hero, number("first"), number("second"), text("first_text"), text("second_text"))
                AdviceKind.BAN -> AdviceRow.Ban(
                    hero, number("share"), number("win_change"), text("win_change_text"), fields["matches"].int(), word(fields["sample"]),
                    number("win"), text("win_text"), phrase(fields["reason"]),
                )
                else -> AdviceRow.Pick(
                    hero, number("share"), number("win_change"), text("win_change_text"), fields["matches"].int(), word(fields["sample"]),
                    word(fields["threat"])!!, phrase(fields["top_reason"]),
                )
            }
        }

        fun advice(value: Any?): DraftAdvice {
            val fields = value.obj()
            val kind = AdviceKind.of(fields["kind"] as String)!!
            fun objects(name: String) = (fields[name] ?: emptyList<Any?>()).objects()
            return DraftAdvice(
                kind, phrase(fields["title"]), phrase(fields["lead"]), objects("notes").map { phrase(it)!! }, objects("rows").map { row(kind, it) },
                (fields["mates"] ?: emptyList<Any?>()).list().map { it.texts() }, phrase(fields["mates_title"]),
                objects("replies").map { ReplyAdvice(it["hero"] as String, it["share"].number()) }, turn(fields["next_turn"]),
                (fields["unread"] ?: emptyList<Any?>()).list().map { turn(it)!! },
            )
        }

        fun slot(key: String): DraftSlot? {
            val parts = key.split('.')
            return when (parts[0]) {
                "pick" -> DraftSlot.Pick(Side.of(parts[1])!!, parts[2].toInt())
                "preban" -> DraftSlot.Preban(Side.of(parts[1])!!, parts[2].toInt())
                else -> null
            }
        }
    }

    val available: Boolean get() = file("model.json").isFile

    fun orSkip() = assumeTrue(MISSING, available)

    fun file(name: String): File = File(root, "tests/$name")

    fun json(name: String): Map<String, Any?> = jsonValue(name).obj()

    fun jsonValue(name: String): Any? {
        orSkip()
        val packed = file("$name.json.gz")
        val stream = if (packed.isFile) GZIPInputStream(packed.inputStream().buffered()) else file("$name.json").inputStream()
        return MiniJson.parse(stream.use { String(it.readBytes(), Charsets.UTF_8) })
    }

    fun arrays(name: String): ArrayFile {
        orSkip()
        return file(name).inputStream().buffered().use { ArrayFile.read(it) }
    }

    fun image(name: String): Img {
        orSkip()
        return VisionFixtures.decode(file(name))
    }

    fun heroPicture(name: String): Img {
        orSkip()
        val image = ImageIO.read(file("pictures/$name")) ?: error("cannot decode $name")
        val out = ByteArray(image.width * image.height * 4)
        var at = 0
        for (y in 0 until image.height) for (x in 0 until image.width) {
            val argb = image.getRGB(x, y)
            for (shift in intArrayOf(0, 8, 16, 24)) out[at++] = (argb ushr shift).toByte()
        }
        return Img(image.width, image.height, 4, out)
    }
}
