package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.security.MessageDigest

data class HeroPicture(val name: String, val size: Int, val sha256: String) {
    val code: String get() = name.take(CODE_LENGTH)
    val wide: Boolean get() = name.endsWith("_l.png")

    private companion object {
        const val CODE_LENGTH = 5
    }
}

class HeroPictureList(val commit: String, val files: List<HeroPicture>, val sha256: String) {
    val bytes: Long get() = files.sumOf { it.size.toLong() }

    companion object {
        private val COMMIT = Regex("[0-9a-f]{40}")
        private val NAME = Regex("c\\d{4}(_s\\d\\d)?_l\\.png|c\\d{4}_s\\.png")
        private val SHA256 = Regex("[0-9a-f]{64}")

        fun parse(json: ByteArray): HeroPictureList {
            val root = MiniJson.parse(String(json, Charsets.UTF_8)) as? Map<*, *> ?: throw IOException("pictures.json: not a list")
            val commit = (root["commit"] as? String)?.takeIf(COMMIT::matches) ?: throw IOException("pictures.json: bad commit")
            val files = (root["files"] as? List<*> ?: throw IOException("pictures.json: no files")).map { entry ->
                val fields = entry as? Map<*, *> ?: throw IOException("pictures.json: bad entry")
                val name = (fields["name"] as? String)?.takeIf(NAME::matches) ?: throw IOException("pictures.json: bad name ${fields["name"]}")
                val size = (fields["size"] as? Long)?.takeIf { it in 1..Int.MAX_VALUE } ?: throw IOException("pictures.json: bad size of $name")
                val sha256 = (fields["sha256"] as? String)?.takeIf(SHA256::matches) ?: throw IOException("pictures.json: bad SHA-256 of $name")
                HeroPicture(name, size.toInt(), sha256)
            }
            return HeroPictureList(commit, files, sha256Of(json))
        }

        fun sha256Of(bytes: ByteArray): String =
            MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xFF) }
    }
}
