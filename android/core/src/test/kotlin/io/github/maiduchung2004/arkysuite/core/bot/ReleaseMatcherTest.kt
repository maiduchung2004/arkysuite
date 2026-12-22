package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ReleaseMatcherTest {
    @Test fun versionTupleParsesSupportedTags() {
        assertEquals(listOf(1, 9, 0), ReleaseMatcher.versionTuple("v1.9.0"))
        assertEquals(listOf(1, 10, 2), ReleaseMatcher.versionTuple("android-v1.10.2"))
        assertEquals(listOf(1, 9, 0), ReleaseMatcher.versionTuple("1.9.0-rc1"))
        assertNull(ReleaseMatcher.versionTuple(""))
        assertNull(ReleaseMatcher.versionTuple("not-a-version"))
    }

    @Test fun isNewerComparesNumericSegments() {
        assertTrue(ReleaseMatcher.isNewer("v1.10.0", "1.9.0"))
        assertTrue(ReleaseMatcher.isNewer("android-v1.9.1", "1.9"))
        assertFalse(ReleaseMatcher.isNewer("v1.9.0", "1.9.0"))
        assertFalse(ReleaseMatcher.isNewer("v1.8.9", "1.9.0"))
        assertFalse(ReleaseMatcher.isNewer("invalid", "1.9.0"))
    }

    @Test fun pickLatestApkSkipsDraftPrereleaseAndPcOnly() {
        val releases = listOf(
            ReleaseEntry("v2.0.0", "https://draft", draft = true, prerelease = false, assetNames = listOf("app.apk")),
            ReleaseEntry("v1.11.0", "https://pre", draft = false, prerelease = true, assetNames = listOf("app.apk")),
            ReleaseEntry("v1.10.0", "https://pc", draft = false, prerelease = false, assetNames = listOf("Arkysuite-Setup.exe")),
            ReleaseEntry("android-v1.9.1", "", draft = false, prerelease = false, assetNames = listOf("Arkysuite.APK")),
        )
        assertEquals("android-v1.9.1" to "https://fallback", ReleaseMatcher.pickLatestApk(releases, "https://fallback"))
        assertNull(ReleaseMatcher.pickLatestApk(releases.take(3), "https://fallback"))
    }
}
