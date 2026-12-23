package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import java.io.File
import java.nio.file.Files
import kotlin.math.abs
import org.junit.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class DraftTemplatesParityTest {
    companion object {
        val built: DraftTemplates by lazy {
            val names = DraftTestData.jsonValue("pictures").objects().map { it["name"] as String }
            val pictures = names.map { DraftTestData.heroPicture(it) }.let { names.zip(it).toMap() }
            DraftTemplates.build(names.map { HeroPicture(it, 1, "") }) { pictures.getValue(it.name) }
        }
    }

    @Test fun decodedPicturesEqualThePc() {
        val facts = DraftTestData.jsonValue("pictures").objects()
        val wrong = facts.filter { DraftTestData.heroPicture(it["name"] as String).md5() != it["bgra_md5"] }
        assertEquals(emptyList(), wrong.map { it["name"] })
        assertEquals(facts.map { it["code"] }, facts.map { HeroPicture(it["name"] as String, 1, "").code })
        assertEquals(facts.map { it["kind"] == "wide" }, facts.map { HeroPicture(it["name"] as String, 1, "").wide })
    }

    @Test fun templatesEqualThePc() {
        val pc = DraftTestData.arrays("templates.bin")
        for (kind in TemplateKind.entries) {
            val set = built[kind]
            val pixels = set.width * set.height
            val patches = pc.bytes("${kind.key}.patches")
            val masks = pc.bytes("${kind.key}.masks")
            assertContentEquals(intArrayOf(set.codes.size, set.height, set.width, 3), pc.shape("${kind.key}.patches"))
            assertEquals(pc.texts("${kind.key}.pictures").map { it.take(5) }, set.codes, kind.key)
            val otherMasks = (0 until set.codes.size * pixels).count { set.inside(it / pixels, it % pixels) != (masks[it] == 1.toByte()) }
            assertEquals(0, otherMasks, "${kind.key}: pixels inside on one side only")
            val steps = patches.indices.map { abs((patches[it].toInt() and 0xFF) - (set.patches[it].toInt() and 0xFF)) }
            println("templates ${kind.key}: ${set.codes.size} of ${set.width}x${set.height}, ${steps.count { it > 0 }} of ${steps.size} values differ, largest ${steps.max()}")
            assertTrue(steps.max() <= 1, kind.key)
            assertTrue(steps.count { it > 0 } <= steps.size / 50_000, kind.key)
            val rows = pc.ints("${kind.key}.exact_rows")
            val exact = pc.floats("${kind.key}.exact_patches")
            val largest = exact.indices.maxOf { at ->
                abs(exact[at] - (set.patches[rows[at / (pixels * 3)] * pixels * 3 + at % (pixels * 3)].toInt() and 0xFF))
            }
            assertTrue(largest <= 0.501f, "${kind.key}: $largest from the PC value before rounding")
        }
    }

    @Test fun aSavedFileGivesTheSameTemplates() {
        val file = File(Files.createTempDirectory("draft").toFile(), "templates.bin")
        try {
            assertTrue(built.save(file, "key"))
            val loaded = assertNotNull(DraftTemplates.load(file, "key"))
            for (kind in TemplateKind.entries) {
                assertEquals(built[kind].codes, loaded[kind].codes)
                assertContentEquals(built[kind].patches, loaded[kind].patches)
                assertContentEquals(built[kind].masks, loaded[kind].masks)
            }
            val content = TemplateKind.entries.sumOf { built[it].patches.size + built[it].masks.size }
            println("templates.bin: ${file.length()} bytes, $content of them pixels")
        } finally {
            file.parentFile.deleteRecursively()
        }
    }
}
