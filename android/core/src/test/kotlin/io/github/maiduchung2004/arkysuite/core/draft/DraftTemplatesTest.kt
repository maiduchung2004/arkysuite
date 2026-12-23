package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Blur
import io.github.maiduchung2004.arkysuite.core.image.FloatPixels
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Warp
import java.io.File
import java.io.IOException
import java.nio.file.Files
import kotlin.math.abs
import kotlin.random.Random
import org.junit.After
import org.junit.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class DraftTemplatesTest {
    private val folder: File = Files.createTempDirectory("draft-templates").toFile()
    private val file = File(folder, "draft/templates.bin")

    @After fun removeFolder() {
        folder.deleteRecursively()
    }

    private val names = listOf("c0001_l.png", "c0001_s01_l.png", "c0002_l.png", "c0001_s.png", "c0002_s.png")

    private fun list(commit: Char = 'a', names: List<String> = this.names): HeroPictureList {
        val files = names.joinToString(",") { """{"name":"$it","size":1,"sha256":"${"0".repeat(64)}"}""" }
        return HeroPictureList.parse("""{"commit":"${"$commit".repeat(40)}","files":[$files]}""".toByteArray())
    }

    private fun picture(entry: HeroPicture, opaque: Boolean = true): Img {
        val random = Random(entry.name.hashCode())
        val (width, height) = if (entry.wide) 200 to 89 else 112 to 112
        return Img(width, height, 4, ByteArray(width * height * 4) { at -> if (at % 4 == 3) (if (opaque) -1 else 0) else random.nextInt(256).toByte() })
    }

    private fun build(list: HeroPictureList = list()): DraftTemplates = DraftTemplates.build(list.files) { picture(it) }

    @Test fun skinsKeepTheCodeOfTheHero() {
        val templates = build()
        assertEquals(listOf("c0001", "c0001", "c0002"), templates[TemplateKind.OPP_GUARD].codes)
        assertEquals(listOf("c0001", "c0002"), templates[TemplateKind.PREBAN].codes)
    }

    @Test fun picturesThatAreMissingOrEmptyGiveNoTemplate() {
        val steps = ArrayList<Int>()
        val templates = DraftTemplates.build(list().files, { steps += it }) { entry ->
            when (entry.name) {
                "c0001_l.png" -> null
                "c0002_l.png" -> picture(entry, opaque = false)
                else -> picture(entry)
            }
        }
        assertEquals(listOf(1, 2, 3, 4, 5), steps)
        assertEquals(listOf("c0001"), templates[TemplateKind.ME].codes)
        assertFailsWith<IOException> { DraftTemplates.build(list().files) { entry -> if (entry.wide) picture(entry) else null } }
        assertFailsWith<IOException> { DraftTemplates.build(list().files) { entry -> if (entry.wide) null else picture(entry) } }
    }

    @Test fun theKeyChangesWithTheListAndWithTheMissingPictures() {
        val key = DraftTemplates.key(list())
        assertEquals(key, DraftTemplates.key(list()))
        assertNotEquals(key, DraftTemplates.key(list(commit = 'b')))
        val oneMissing = DraftTemplates.key(list(), listOf(names[0]))
        assertNotEquals(key, oneMissing)
        assertEquals(DraftTemplates.key(list(), listOf(names[0], names[1])), DraftTemplates.key(list(), listOf(names[1], names[0])))
        assertNotEquals(oneMissing, DraftTemplates.key(list(), listOf(names[1])))
    }

    @Test fun onlyAWholeFileWithTheSameKeyIsLoaded() {
        assertNull(DraftTemplates.load(file, "key"))
        val templates = build()
        assertTrue(templates.save(file, "key"))
        assertEquals(listOf(file.name), file.parentFile.list()?.toList())
        val loaded = assertNotNull(DraftTemplates.load(file, "key"))
        for (kind in TemplateKind.entries) {
            assertEquals(templates[kind].codes, loaded[kind].codes)
            assertContentEquals(templates[kind].patches, loaded[kind].patches)
            assertContentEquals(templates[kind].masks, loaded[kind].masks)
        }
        assertNull(DraftTemplates.load(file, "another key"))
        val whole = file.readBytes()
        val damaged = mapOf(
            "cut off" to whole.copyOf(whole.size - 1), "half" to whole.copyOf(whole.size / 2), "empty" to ByteArray(0), "too long" to whole + 0,
            "another format" to whole.copyOf().also { it[4] = 2 }, "zeros" to ByteArray(whole.size),
        )
        for ((what, bytes) in damaged) {
            file.writeBytes(bytes)
            assertNull(DraftTemplates.load(file, "key"), what)
        }
        assertTrue(templates.save(file, "key"))
        assertNotNull(DraftTemplates.load(file, "key"))
    }

    @Test fun aFolderThatCannotBeWrittenIsNoError() {
        val blocked = File(folder, "blocked").apply { writeText("a file, not a folder") }
        assertFalse(build().save(File(blocked, "templates.bin"), "key"))
    }

    @Test fun theBlurKeepsEvenColoursAndMirrors() {
        assertEquals(listOf(5, 11), listOf(0.4418, 1.2545).map { Blur.gaussianKernel(it).size })
        assertEquals(1f, Blur.gaussianKernel(1.2545).sum(), 1e-6f)
        val even = Blur.gaussian(FloatPixels(9, 7, 4, FloatArray(9 * 7 * 4) { (it % 4) * 50f }), 1.25)
        for (at in even.data.indices) assertEquals((at % 4) * 50f, even.data[at], 1e-4f)
        val random = Random(1)
        val picture = FloatPixels(9, 7, 4, FloatArray(9 * 7 * 4) { random.nextFloat() })
        val one = Blur.gaussian(picture.mirrored(), 0.8).data
        val other = Blur.gaussian(picture, 0.8).mirrored().data
        assertTrue(one.indices.all { abs(one[it] - other[it]) < 1e-6f })
    }

    @Test fun aWindowOnWholePixelsIsACropAndRepeatsTheEdge() {
        val random = Random(2)
        val picture = Img(12, 10, 3, random.nextBytes(12 * 10 * 3))
        assertContentEquals(picture.crop(3, 2, 8, 7).data, Warp.subPixelRect(picture, 5.0, 4.0, 5, 5).data)
        val outside = Warp.subPixelRect(picture, 0.0, 0.0, 3, 3)
        assertEquals(picture.get(0, 0, 1), outside.get(0, 0, 1))
        assertEquals(picture.get(1, 0, 2), outside.get(2, 0, 2))
        val between = Warp.subPixelRect(picture, 5.5, 4.0, 1, 1)
        assertEquals((picture.get(5, 4) + picture.get(6, 4) + 1) / 2, between.get(0, 0))
    }
}
