package io.github.maiduchung2004.arkysuite.core.bot

data class ReleaseEntry(
    val tag: String,
    val url: String,
    val draft: Boolean,
    val prerelease: Boolean,
    val assetNames: List<String>,
)

object ReleaseMatcher {
    fun versionTuple(tag: String?): List<Int>? {
        if (tag.isNullOrBlank()) return null
        val s = tag.trim()
            .removePrefix("android-").removePrefix("ANDROID-")
            .removePrefix("v").removePrefix("V")
            .substringBefore('-')
        val parts = s.split('.')
        if (parts.isEmpty()) return null
        return parts.map { it.toIntOrNull() ?: return null }
    }

    fun isNewer(remoteTag: String?, currentVersion: String): Boolean {
        val r = versionTuple(remoteTag) ?: return false
        val c = versionTuple(currentVersion) ?: return false
        val len = maxOf(r.size, c.size)
        for (i in 0 until len) {
            val rv = r.getOrElse(i) { 0 }
            val cv = c.getOrElse(i) { 0 }
            if (rv != cv) return rv > cv
        }
        return false
    }

    fun pickLatestApk(releases: List<ReleaseEntry>, fallbackUrl: String): Pair<String, String>? {
        for (rel in releases) {
            if (rel.draft || rel.prerelease) continue
            if (rel.assetNames.none { it.endsWith(".apk", ignoreCase = true) }) continue
            if (versionTuple(rel.tag) != null) {
                return rel.tag to rel.url.ifBlank { fallbackUrl }
            }
        }
        return null
    }
}
