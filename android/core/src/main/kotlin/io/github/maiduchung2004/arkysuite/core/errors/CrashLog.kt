package io.github.maiduchung2004.arkysuite.core.errors

import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import java.io.File
import java.io.RandomAccessFile

class CrashLog(private val file: File) {
    fun add(time: String, version: String, build: String, tool: String, thread: String, error: Throwable) {
        file.parentFile?.mkdirs()
        file.appendText("$time Arkysuite $version ($build) | Tool: $tool | Thread: $thread | ${RunLogLines.stack(error)}\n")
    }

    /** Keeps the newest whole lines. Not for the crash itself: a dying process only adds its line. */
    fun trim(max: Int = MAX_BYTES) {
        if (file.length() <= max) return
        val newest = RandomAccessFile(file, "r").use { f ->
            f.seek(f.length() - max)
            ByteArray(max).also(f::readFully)
        }
        val lineEnd = newest.indexOf('\n'.code.toByte())
        file.writeBytes(newest.copyOfRange(lineEnd + 1, newest.size))
    }

    companion object {
        const val MAX_BYTES = 200 * 1024
    }
}
