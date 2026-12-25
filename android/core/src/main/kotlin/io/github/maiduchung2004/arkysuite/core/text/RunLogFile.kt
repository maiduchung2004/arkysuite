package io.github.maiduchung2004.arkysuite.core.text

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.RandomAccessFile
import java.io.Writer

/** Every line reaches the system at once: a killed app loses none. */
class RunLogFile(private val file: File) {
    private var writer: Writer? = null
    private var isClosed = false

    init {
        file.parentFile?.mkdirs()
    }

    /** False after [close]: nothing may follow the last line. */
    @Synchronized
    fun write(line: String): Boolean {
        if (isClosed) return false
        try {
            val open = writer ?: FileOutputStream(file, true).bufferedWriter().also { writer = it }
            open.write(line + "\n")
            open.flush()
        } catch (_: IOException) {
            closeWriter()
        }
        return true
    }

    @Synchronized
    fun close(lastLine: String) {
        write(lastLine)
        isClosed = true
        closeWriter()
    }

    private fun closeWriter() {
        try {
            writer?.close()
        } catch (_: IOException) {
        }
        writer = null
    }

    companion object {
        private const val TAIL_BYTES = 2_048L

        fun lastLine(file: File): String? = try {
            RandomAccessFile(file, "r").use { f ->
                f.seek((f.length() - TAIL_BYTES).coerceAtLeast(0))
                ByteArray((f.length() - f.filePointer).toInt()).also(f::readFully)
            }.toString(Charsets.UTF_8).trimEnd().substringAfterLast('\n').ifEmpty { null }
        } catch (_: IOException) {
            null
        }

        fun endDead(file: File, exit: String) {
            if (RunLogLines.isLast(lastLine(file))) return
            val last = file.useLines { RunLogLines.lastOfDead(it, exit) } ?: return
            val isCut = RandomAccessFile(file, "r").use { f -> f.seek(f.length() - 1); f.read() != '\n'.code }
            file.appendText((if (isCut) "\n" else "") + last + "\n")
        }
    }
}
