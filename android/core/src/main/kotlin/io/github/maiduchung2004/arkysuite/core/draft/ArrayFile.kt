package io.github.maiduchung2004.arkysuite.core.draft

import java.io.DataInputStream
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

class ArrayFile private constructor(private val arrays: Map<String, Entry>) {
    private class Entry(val shape: IntArray, val values: Any)

    val names: Set<String> get() = arrays.keys

    fun shape(name: String): IntArray = entry(name).shape

    fun floats(name: String): FloatArray = entry(name).values as? FloatArray ?: wrongType(name)

    fun ints(name: String): IntArray = entry(name).values as? IntArray ?: wrongType(name)

    fun bytes(name: String): ByteArray = entry(name).values as? ByteArray ?: wrongType(name)

    fun texts(name: String): List<String> = (entry(name).values as? Texts ?: wrongType(name)).list

    private class Texts(val list: List<String>)

    private fun entry(name: String): Entry = arrays[name] ?: throw IOException("E7DM: no array $name")

    private fun wrongType(name: String): Nothing = throw IOException("E7DM: array $name has another type")

    companion object {
        private const val FORMAT = 1
        private const val TYPE_U8 = 1
        private const val TYPE_I32 = 2
        private const val TYPE_F16 = 3
        private const val TYPE_F32 = 4
        private const val TYPE_TEXT = 5
        private const val MAX_BYTES = 64L shl 20

        fun read(stream: InputStream): ArrayFile {
            val input = DataInputStream(stream)
            if (String(input.take(4), Charsets.US_ASCII) != "E7DM") throw IOException("not an E7DM file")
            val head = input.numbers(4)
            val format = head.short.toInt() and 0xFFFF
            if (format != FORMAT) throw IOException("E7DM format $format not supported")
            val count = head.short.toInt() and 0xFFFF
            val arrays = LinkedHashMap<String, Entry>(count * 2)
            repeat(count) {
                val name = String(input.take(input.readUnsignedByte()), Charsets.US_ASCII)
                val type = input.readUnsignedByte()
                val dimensions = input.readUnsignedByte()
                val sizes = input.numbers(4 * dimensions)
                val shape = IntArray(dimensions) { sizes.int }
                arrays[name] = Entry(shape, input.values(name, type, shape))
            }
            if (input.read() != -1) throw IOException("E7DM: extra bytes")
            return ArrayFile(arrays)
        }

        private fun DataInputStream.values(name: String, type: Int, shape: IntArray): Any {
            var size = 1L
            for (length in shape) {
                if (length < 0) throw IOException("E7DM: bad shape of $name")
                size *= length
                if (size > MAX_BYTES) throw IOException("E7DM: $name is too large")
            }
            val n = size.toInt()
            return when (type) {
                TYPE_U8 -> take(n)
                TYPE_I32 -> IntArray(n).also { numbers(4 * n).asIntBuffer().get(it) }
                TYPE_F32 -> FloatArray(n).also { numbers(4 * n).asFloatBuffer().get(it) }
                TYPE_F16 -> numbers(2 * n).asShortBuffer().let { half -> FloatArray(n) { HalfFloat.toFloat(half.get(it).toInt()) } }
                TYPE_TEXT -> Texts(List(n) { String(take(numbers(2).short.toInt() and 0xFFFF), Charsets.UTF_8) })
                else -> throw IOException("E7DM: type $type of $name not supported")
            }
        }

        private fun DataInputStream.take(size: Int): ByteArray = ByteArray(size).also { readFully(it) }

        private fun DataInputStream.numbers(size: Int): ByteBuffer = ByteBuffer.wrap(take(size)).order(ByteOrder.LITTLE_ENDIAN)
    }
}

object HalfFloat {
    private const val SMALLEST = 1f / (1 shl 24)

    fun toFloat(half: Int): Float {
        val sign = (half and 0x8000) shl 16
        val exponent = (half shr 10) and 0x1F
        val fraction = half and 0x3FF
        return when (exponent) {
            0 -> (if (sign == 0) SMALLEST else -SMALLEST) * fraction
            0x1F -> Float.fromBits(sign or 0x7F800000 or (fraction shl 13))
            else -> Float.fromBits(sign or ((exponent + 112) shl 23) or (fraction shl 13))
        }
    }
}
