package io.github.maiduchung2004.arkysuite.core.draft

import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption

interface HeroPictureFolder {
    fun names(): List<String>
    fun read(name: String): ByteArray?
    fun save(name: String, bytes: ByteArray)
    fun remove(name: String)
    fun readRecord(): String?
    fun saveRecord(text: String)
    fun freeBytes(): Long
    fun removeAll()
}

class DiskHeroPictureFolder(private val root: File) : HeroPictureFolder {
    private val pictures = File(root, "pictures")
    private val record = File(root, "pictures.txt")

    override fun names(): List<String> = pictures.list()?.sorted().orEmpty()

    override fun read(name: String): ByteArray? = readOrNull(File(pictures, name))

    override fun save(name: String, bytes: ByteArray) = replace(File(pictures, name), bytes)

    override fun remove(name: String) {
        File(pictures, name).delete()
    }

    override fun readRecord(): String? = readOrNull(record)?.toString(Charsets.UTF_8)

    override fun saveRecord(text: String) = replace(record, text.toByteArray(Charsets.UTF_8))

    override fun freeBytes(): Long = generateSequence(root.absoluteFile) { it.parentFile }.first { it.exists() }.usableSpace

    override fun removeAll() {
        root.deleteRecursively()
    }

    private fun readOrNull(file: File): ByteArray? = try {
        file.readBytes()
    } catch (_: IOException) {
        null
    }

    private fun replace(file: File, bytes: ByteArray) {
        val part = File(file.path + PART)
        try {
            file.parentFile.mkdirs()
            part.writeBytes(bytes)
            Files.move(part.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
        } catch (e: IOException) {
            part.delete()
            throw e
        }
    }

    private companion object {
        const val PART = ".part"
    }
}
