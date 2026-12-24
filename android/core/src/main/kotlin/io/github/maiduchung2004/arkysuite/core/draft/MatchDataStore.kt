package io.github.maiduchung2004.arkysuite.core.draft

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.zip.ZipFile

class MatchDataStore(private val file: File, private val packed: DraftFiles = DraftAssets.packed) {
    @Synchronized
    fun files(): DraftFiles {
        if (!file.isFile) return packed
        val downloaded = zipped(file)
        if (isNewerThanPacked(downloaded)) return downloaded
        remove()
        return packed
    }

    @Synchronized
    fun save(news: MatchDataNews, zip: ByteArray): MatchDataEnd {
        val part = File(file.path + PART)
        return try {
            file.parentFile.mkdirs()
            FileOutputStream(part).use {
                it.write(zip)
                it.fd.sync()
            }
            if (!isUsable(zipped(part), news.info)) return MatchDataEnd.FAILED
            Files.move(part.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
            MatchDataEnd.UPDATED
        } catch (_: IOException) {
            MatchDataEnd.NO_SPACE
        } finally {
            part.delete()
        }
    }

    @Synchronized
    fun remove() {
        file.delete()
    }

    private fun isNewerThanPacked(downloaded: DraftFiles): Boolean = try {
        val own = DraftAssets.info(packed)
        val other = DraftAssets.info(downloaded)
        own != null && other != null && other.isNewerThan(own)
    } catch (_: Exception) {
        false
    }

    private fun isUsable(files: DraftFiles, promised: DraftInfo): Boolean = try {
        val assets = DraftAssets.load(files)
        assets?.info == promised && DraftAssets.pictures(files) != null && PreDraftCard.of(assets).rows.isNotEmpty()
    } catch (_: Exception) {
        false
    }

    private fun zipped(zip: File) = DraftFiles { name ->
        val mostBytes = MOST_BYTES[name]
        if (mostBytes == null) packed.open(name) else read(zip, name, mostBytes)?.inputStream()
    }

    private fun read(zip: File, name: String, mostBytes: Int): ByteArray? = ZipFile(zip).use { archive ->
        archive.getEntry(name)?.let { entry -> archive.getInputStream(entry).use { readAtMost(it, name, mostBytes) } }
    }

    private fun readAtMost(stream: InputStream, name: String, mostBytes: Int): ByteArray {
        val out = ByteArrayOutputStream()
        val buffer = ByteArray(BUFFER_BYTES)
        while (true) {
            val count = stream.read(buffer)
            if (count < 0) return out.toByteArray()
            if (out.size() + count > mostBytes) throw IOException("$name is too large")
            out.write(buffer, 0, count)
        }
    }

    companion object {
        private const val PART = ".part"
        private const val BUFFER_BYTES = 64 * 1024
        private const val MB = 1024 * 1024
        val MOST_BYTES: Map<String, Int> = mapOf(
            DraftAssets.INFO to MB, DraftAssets.MODEL to 32 * MB, DraftAssets.HEROES to 4 * MB, DraftAssets.PICTURES to 4 * MB,
        )
    }
}
