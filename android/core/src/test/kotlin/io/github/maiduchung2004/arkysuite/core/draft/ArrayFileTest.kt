package io.github.maiduchung2004.arkysuite.core.draft

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class ArrayFileTest {
    private fun number(bytes: Int, write: ByteBuffer.() -> Unit) = ByteBuffer.allocate(bytes).order(ByteOrder.LITTLE_ENDIAN).apply(write).array()

    private fun file(format: Int = 1, count: Int = 5): ByteArray = ByteArrayOutputStream().apply {
        fun array(name: String, type: Int, vararg shape: Int) {
            write(name.length)
            write(name.toByteArray())
            write(type)
            write(shape.size)
            shape.forEach { write(number(4) { putInt(it) }) }
        }
        write("E7DM".toByteArray())
        write(number(4) { putShort(format.toShort()).putShort(count.toShort()) })
        array("small", 1, 3)
        write(byteArrayOf(1, 2, -1))
        array("whole", 2, 2, 1)
        write(number(8) { putInt(-7).putInt(1 shl 30) })
        array("half", 3, 2)
        write(number(4) { putShort(0x3C00).putShort(0xC000.toShort()) })
        array("one", 4)
        write(number(4) { putFloat(0.1f) })
        array("words", 5, 2)
        for (word in listOf("c1001", "đ")) word.toByteArray().let { write(number(2) { putShort(it.size.toShort()) }); write(it) }
    }.toByteArray()

    private fun read(bytes: ByteArray) = ArrayFile.read(bytes.inputStream())

    @Test fun everyType() {
        val file = read(file())
        assertEquals(setOf("small", "whole", "half", "one", "words"), file.names)
        assertContentEquals(byteArrayOf(1, 2, -1), file.bytes("small"))
        assertContentEquals(intArrayOf(-7, 1 shl 30), file.ints("whole"))
        assertContentEquals(intArrayOf(2, 1), file.shape("whole"))
        assertContentEquals(floatArrayOf(1f, -2f), file.floats("half"))
        assertContentEquals(floatArrayOf(0.1f), file.floats("one"))
        assertContentEquals(intArrayOf(), file.shape("one"))
        assertEquals(listOf("c1001", "đ"), file.texts("words"))
    }

    @Test fun damagedFilesAreRefused() {
        val good = file()
        for (size in 0 until good.size) assertFailsWith<IOException>("cut at $size") { read(good.copyOf(size)) }
        assertFailsWith<IOException> { read(good + 0) }
        assertFailsWith<IOException> { read(file(format = 2)) }
        assertFailsWith<IOException> { read(byteArrayOf('X'.code.toByte()) + good.drop(1)) }
        assertFailsWith<IOException> { read(good).floats("whole") }
        assertFailsWith<IOException> { read(good).ints("none") }
    }

    @Test fun halfFloats() {
        val expected = mapOf(
            0x0000 to 0f, 0x8000 to -0f, 0x0001 to 5.9604645e-8f, 0x03FF to 6.097555e-5f, 0x0400 to 6.1035156e-5f, 0x3555 to 0.33325195f,
            0x7BFF to 65504f, 0xFBFF to -65504f, 0x7C00 to Float.POSITIVE_INFINITY, 0xFC00 to Float.NEGATIVE_INFINITY,
        )
        for ((half, value) in expected) assertEquals(value.toRawBits(), HalfFloat.toFloat(half).toRawBits(), "%04x".format(half))
        assertEquals(true, HalfFloat.toFloat(0x7E00).isNaN())
        assertEquals(-2f, HalfFloat.toFloat(0xC000.toShort().toInt()))
    }
}
