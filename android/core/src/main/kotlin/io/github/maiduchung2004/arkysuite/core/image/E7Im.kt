package io.github.maiduchung2004.arkysuite.core.image

import java.io.DataInputStream
import java.io.IOException
import java.io.InputStream

/**
 * E7IM image file (SPEC.md 3): 12-byte header "E7IM", u8 version = 1, u8 channels, u16 width, u16 height,
 * u16 reserved = 0 (little-endian), then width*height*channels bytes, row-major, BGR.
 */
object E7Im {
    fun read(stream: InputStream): Img {
        val input = DataInputStream(stream)
        val head = ByteArray(12)
        input.readFully(head)
        if (head[0] != 'E'.code.toByte() || head[1] != '7'.code.toByte() ||
            head[2] != 'I'.code.toByte() || head[3] != 'M'.code.toByte()) throw IOException("not an E7IM file")
        val version = head[4].toInt() and 0xFF
        if (version != 1) throw IOException("E7IM version $version not supported")
        val channels = head[5].toInt() and 0xFF
        val w = (head[6].toInt() and 0xFF) or ((head[7].toInt() and 0xFF) shl 8)
        val h = (head[8].toInt() and 0xFF) or ((head[9].toInt() and 0xFF) shl 8)
        if (channels !in 1..4) throw IOException("E7IM: bad channel count $channels")
        val data = ByteArray(w * h * channels)
        input.readFully(data)
        return Img(w, h, channels, data)
    }
}
