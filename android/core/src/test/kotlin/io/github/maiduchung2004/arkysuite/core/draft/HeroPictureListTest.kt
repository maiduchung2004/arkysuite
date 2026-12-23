package io.github.maiduchung2004.arkysuite.core.draft

import java.io.IOException
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class HeroPictureListTest {
    private val commit = "0123456789abcdef0123456789abcdef01234567"
    private val hash = "a".repeat(64)

    private fun list(name: String = "c1001_l.png", size: String = "12", sha256: String = hash, at: String = commit) =
        """{"commit":"$at","files":[{"name":"c1001_s01_l.png","size":7,"sha256":"$hash"},{"name":"$name","size":$size,"sha256":"$sha256"}]}"""
            .toByteArray()

    @Test fun readsTheList() {
        val pictures = HeroPictureList.parse(list("c1001_s.png"))
        assertEquals(commit, pictures.commit)
        assertEquals(19, pictures.bytes)
        assertEquals(listOf("c1001" to true, "c1001" to false), pictures.files.map { it.code to it.wide })
        assertEquals(HeroPictureList.sha256Of(list("c1001_s.png")), pictures.sha256)
    }

    @Test fun refusesAnythingUnexpected() {
        for (name in listOf("../c1001_l.png", "c1001.png", "c1001_l.png/x", "c1001_s01_s.png", "x1001_l.png")) {
            assertFailsWith<IOException>(name) { HeroPictureList.parse(list(name)) }
        }
        for (size in listOf("0", "-1", "1.5", "\"7\"", "99999999999")) assertFailsWith<IOException>(size) { HeroPictureList.parse(list(size = size)) }
        assertFailsWith<IOException> { HeroPictureList.parse(list(sha256 = "abc")) }
        assertFailsWith<IOException> { HeroPictureList.parse(list(at = "main")) }
        assertFailsWith<IOException> { HeroPictureList.parse("[]".toByteArray()) }
    }
}
