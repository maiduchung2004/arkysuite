package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Blur
import io.github.maiduchung2004.arkysuite.core.image.FloatPixels
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Warp
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.OutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import kotlin.math.sqrt

class TemplateSet(val width: Int, val height: Int, val codes: List<String>, val patches: ByteArray, val masks: ByteArray) {
    private val patchBytes = width * height * 3
    private val maskBytes = maskBytes(width, height)

    init {
        require(codes.isNotEmpty() && patches.size == codes.size * patchBytes && masks.size == codes.size * maskBytes) {
            "${codes.size} templates of ${width}x$height do not fit ${patches.size} and ${masks.size} bytes"
        }
    }

    fun colour(template: Int, pixel: Int, channel: Int): Int = patches[template * patchBytes + pixel * 3 + channel].toInt() and 0xFF

    fun inside(template: Int, pixel: Int): Boolean =
        (masks[template * maskBytes + (pixel shr 3)].toInt() shr (pixel and 7)) and 1 == 1

    companion object {
        fun maskBytes(width: Int, height: Int): Int = (width * height + 7) / 8
    }
}

class DraftTemplates(private val sets: Map<TemplateKind, TemplateSet>) {
    init {
        for (kind in TemplateKind.entries) {
            val set = requireNotNull(sets[kind]) { "no templates for ${kind.key}" }
            require(set.width == kind.width && set.height == kind.height) { "${kind.key}: templates of ${set.width}x${set.height}" }
        }
    }

    operator fun get(kind: TemplateKind): TemplateSet = sets.getValue(kind)

    fun save(file: File, key: String): Boolean {
        val part = File(file.path + ".part")
        return try {
            file.absoluteFile.parentFile?.mkdirs()
            FileOutputStream(part).use { stream ->
                stream.buffered().also { write(it, key) }.flush()
                stream.fd.sync()
            }
            Files.move(part.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
            true
        } catch (_: IOException) {
            part.delete()
            false
        }
    }

    private fun write(stream: OutputStream, key: String) {
        val out = DataOutputStream(stream)
        out.write("E7DM".toByteArray(Charsets.US_ASCII))
        out.write(numbers(4) { putShort(ARRAY_FILE_FORMAT).putShort((1 + 3 * sets.size).toShort()) })
        out.writeTexts(KEY, listOf(key))
        for (kind in TemplateKind.entries) {
            val set = this[kind]
            out.writeTexts(kind.key + CODES, set.codes)
            out.writeBytes(kind.key + PATCHES, set.patches, set.codes.size, set.height, set.width, 3)
            out.writeBytes(kind.key + MASKS, set.masks, set.codes.size, TemplateSet.maskBytes(set.width, set.height))
        }
        out.flush()
    }

    private class Part(private val kind: TemplateKind, capacity: Int) {
        private val pixels = kind.width * kind.height
        private val maskBytes = TemplateSet.maskBytes(kind.width, kind.height)
        private val codes = ArrayList<String>(capacity)
        private val patches = ByteArray(capacity * pixels * 3)
        private val masks = ByteArray(capacity * maskBytes)

        fun add(code: String, warped: FloatPixels, smallestShare: Double, allowed: (Int) -> Boolean = { true }) {
            val inside = BooleanArray(pixels) { warped.data[it * 4 + 3] > OPAQUE && allowed(it) }
            if (inside.count { it } < smallestShare * pixels) return
            val patchStart = codes.size * pixels * 3
            val maskStart = codes.size * maskBytes
            for (pixel in 0 until pixels) {
                val alpha = maxOf(warped.data[pixel * 4 + 3], SMALLEST_ALPHA)
                for (c in 0 until 3) {
                    val colour = Math.rint((warped.data[pixel * 4 + c] / alpha).toDouble()).toInt()
                    patches[patchStart + pixel * 3 + c] = colour.coerceIn(0, 255).toByte()
                }
                if (inside[pixel]) {
                    val at = maskStart + (pixel shr 3)
                    masks[at] = (masks[at].toInt() or (1 shl (pixel and 7))).toByte()
                }
            }
            codes += code
        }

        fun finish(): TemplateSet {
            if (codes.isEmpty()) throw IOException("no hero picture gives a template for ${kind.key}")
            return TemplateSet(
                kind.width, kind.height, codes, patches.copyOf(codes.size * pixels * 3), masks.copyOf(codes.size * maskBytes),
            )
        }
    }

    companion object {
        const val FORMAT = 1
        private const val ARRAY_FILE_FORMAT: Short = 1
        private const val TYPE_BYTES = 1
        private const val TYPE_TEXTS = 5
        private const val KEY = "key"
        private const val CODES = ".codes"
        private const val PATCHES = ".patches"
        private const val MASKS = ".masks"
        private const val OPAQUE = 0.9f
        private const val SMALLEST_ALPHA = 1e-3f
        private const val SMALLEST_CARD_SHARE = 0.25

        fun key(pictures: HeroPictureList, missing: Collection<String> = emptyList()): String =
            HeroPictureList.sha256Of("$FORMAT\n${pictures.sha256}\n${missing.toSortedSet().joinToString("\n")}".toByteArray(Charsets.UTF_8))

        fun load(file: File, key: String): DraftTemplates? {
            if (!file.isFile) return null
            return try {
                val arrays = file.inputStream().buffered().use { ArrayFile.read(it) }
                if (arrays.texts(KEY) != listOf(key)) return null
                DraftTemplates(TemplateKind.entries.associateWith { kind ->
                    TemplateSet(kind.width, kind.height, arrays.texts(kind.key + CODES), arrays.bytes(kind.key + PATCHES), arrays.bytes(kind.key + MASKS))
                })
            } catch (_: IOException) {
                null
            } catch (_: IllegalArgumentException) {
                null
            }
        }

        fun build(pictures: List<HeroPicture>, onPicture: (Int) -> Unit = {}, decodeBgra: (HeroPicture) -> Img?): DraftTemplates {
            val wide = pictures.count { it.wide }
            val parts = TemplateKind.entries.associateWith { Part(it, if (it == TemplateKind.PREBAN) pictures.size - wide else wide) }
            for ((done, picture) in pictures.withIndex()) {
                decodeBgra(picture)?.let { if (picture.wide) addCards(parts, picture.code, it) else addPreban(parts, picture.code, it) }
                onPicture(done + 1)
            }
            return DraftTemplates(parts.mapValues { it.value.finish() })
        }

        private fun addCards(parts: Map<TemplateKind, Part>, code: String, picture: Img) {
            val unit = DraftLayout.UNIT
            val scale = DraftLayout.ART_HEIGHT * unit / picture.height
            val opponents = softened(picture, scale)
            for (side in Side.entries) {
                val source = if (side == Side.ME) opponents.mirrored() else opponents
                val left = if (side == Side.ME) DraftLayout.ART_LEFT * unit else DraftLayout.ART_RIGHT * unit - picture.width * scale
                for (card in listOf(0, DraftLayout.THIRD_CARD)) {
                    val kind = TemplateKind.card(side, card)
                    val patch = DraftLayout.cardPatch(side, card)
                    val warped = cut(source, scale, patch.x0 * unit - left, patch.y0 * unit, kind)
                    parts.getValue(kind).add(code, warped, SMALLEST_CARD_SHARE)
                }
            }
        }

        private fun addPreban(parts: Map<TemplateKind, Part>, code: String, picture: Img) {
            val kind = TemplateKind.PREBAN
            val scale = DraftLayout.PREBAN_DIAMETER * DraftLayout.UNIT / picture.height
            val middle = kind.width / 2
            val start = DraftLayout.PREBAN_DIAMETER * DraftLayout.UNIT / 2 - middle - 0.5
            val radius = DraftLayout.PREBAN_RADIUS * DraftLayout.UNIT
            parts.getValue(kind).add(code, cut(softened(picture, scale), scale, start, start, kind), 0.0) { pixel ->
                val x = pixel % kind.width - middle
                val y = pixel / kind.width - middle
                x * x + y * y <= radius * radius
            }
        }

        private fun softened(picture: Img, scale: Double): FloatPixels {
            val premultiplied = premultiplied(picture)
            return if (scale < 1) Blur.gaussian(premultiplied, 0.45 * sqrt(1 / (scale * scale) - 1) + 1e-3) else premultiplied
        }

        private fun premultiplied(picture: Img): FloatPixels {
            require(picture.channels == 4) { "hero pictures need 4 channels, not ${picture.channels}" }
            val out = FloatArray(picture.data.size)
            for (at in out.indices step 4) {
                val alpha = (picture.data[at + 3].toInt() and 0xFF) / 255f
                for (c in 0 until 3) out[at + c] = (picture.data[at + c].toInt() and 0xFF) * alpha
                out[at + 3] = alpha
            }
            return FloatPixels(picture.width, picture.height, 4, out)
        }

        private fun cut(source: FloatPixels, scale: Double, x0: Double, y0: Double, kind: TemplateKind): FloatPixels =
            Warp.scaledAndShifted(source, scale, -x0 + (scale - 1) / 2, -y0 + (scale - 1) / 2, kind.width, kind.height)

        private fun numbers(size: Int, put: ByteBuffer.() -> Unit): ByteArray =
            ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN).apply(put).array()

        private fun DataOutputStream.writeHead(name: String, type: Int, vararg shape: Int) {
            writeByte(name.length)
            write(name.toByteArray(Charsets.US_ASCII))
            writeByte(type)
            writeByte(shape.size)
            write(numbers(4 * shape.size) { shape.forEach { putInt(it) } })
        }

        private fun DataOutputStream.writeBytes(name: String, values: ByteArray, vararg shape: Int) {
            writeHead(name, TYPE_BYTES, *shape)
            write(values)
        }

        private fun DataOutputStream.writeTexts(name: String, texts: List<String>) {
            writeHead(name, TYPE_TEXTS, texts.size)
            val packed = ByteArrayOutputStream()
            for (text in texts.map { it.toByteArray(Charsets.UTF_8) }) {
                packed.write(numbers(2) { putShort(text.size.toShort()) })
                packed.write(text)
            }
            write(packed.toByteArray())
        }
    }
}
