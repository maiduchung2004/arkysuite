package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.int
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.list
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.number
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.obj
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.texts
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assume.assumeTrue
import org.junit.AssumptionViolatedException
import org.junit.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class DraftAssetsTest {
    private fun sha256(floats: FloatArray): String = ByteBuffer.allocate(4 * floats.size).order(ByteOrder.LITTLE_ENDIAN)
        .also { it.asFloatBuffer().put(floats) }.let { HeroPictureList.sha256Of(it.array()) }

    private fun sha256(ints: IntArray): String = ByteBuffer.allocate(4 * ints.size).order(ByteOrder.LITTLE_ENDIAN)
        .also { it.asIntBuffer().put(ints) }.let { HeroPictureList.sha256Of(it.array()) }

    private fun checkFloats(name: String, pc: Any?, values: FloatArray) {
        for ((at, value) in pc.obj()["samples"].list().map { it.list() }) assertEquals(value.number().toFloat(), values[at.int()], "$name[$at]")
        assertEquals(pc.obj()["sha256"], sha256(values), name)
    }

    private fun checkInts(name: String, pc: Any?, values: IntArray) {
        for ((at, value) in pc.obj()["samples"].list().map { it.list() }) assertEquals(value.int(), values[at.int()], "$name[$at]")
        assertEquals(pc.obj()["sha256"], sha256(values), name)
    }

    @Test fun modelEqualsThePcModel() {
        val pc = DraftTestData.json("model")["arrays"].obj()
        val model = DraftTestData.assets.model
        val checked = LinkedHashSet<String>()
        fun floats(name: String, values: FloatArray) = checkFloats(name, pc[name], values).also { checked += name }
        fun ints(name: String, values: IntArray) = checkInts(name, pc[name], values).also { checked += name }
        fun texts(name: String, values: List<String>) = assertEquals(pc[name].obj()["texts"].texts(), values, name).also { checked += name }

        texts("codes", model.codes)
        texts("grades", model.grades)
        texts("rules", model.rules)
        floats("pick", model.pick.values)
        floats("preban", model.preban.values)
        for ((prefix, win) in listOf("v5_" to model.fiveCards, "v4_" to model.fourCards)) {
            floats(prefix + "bias", floatArrayOf(win.bias))
            floats(prefix + "hero", win.hero)
            floats(prefix + "ally", win.ally.values)
            floats(prefix + "enemy", win.enemy.values)
        }
        floats("ban_hero", model.banHero)
        floats("ban_slot", model.banSlot.values)
        floats("ban_team", model.banTeam.values)
        floats("ban_other", model.banOther.values)
        val packed = assertNotNull(DraftAssets.packed.open("model.bin")).use { ArrayFile.read(it) }
        for ((name, matches) in listOf("n_hero" to model.heroMatches, "n_ally" to model.allyMatches.values, "n_enemy" to model.enemyMatches.values)) {
            val matchesThenWins = packed.ints(name)
            ints(name, matchesThenWins)
            assertEquals(matchesThenWins.size, 2 * matches.size, name)
            assertContentEquals(matchesThenWins.copyOf(matches.size), matches, name)
        }
        ints("n_bannable", model.bannable)
        ints("n_banned", model.banned)
        ints("gear_first", model.gearFirst)
        ints("gear_n", model.gearMatches)
        assertEquals(pc.keys, checked)
        assertEquals(model.codes.size, model.index.size)
        assertTrue(model.codes.withIndex().all { (at, code) -> model.index[code] == at })
    }

    @Test fun everyHalfFloatIsReadLikeOnPc() {
        val pc = DraftTestData.json("model")["half_floats"]
        checkFloats("half", pc, (0..0xFFFF).map(HalfFloat::toFloat).filterNot { it.isNaN() }.toFloatArray())
    }

    @Test fun infoBelongsToTheModel() {
        DraftTestData.orSkip()
        val info = DraftTestData.assets.info
        val packed = assertNotNull(DraftAssets.packed.open("model.bin")).use { it.readBytes() }
        assertEquals(info.modelSha256, HeroPictureList.sha256Of(packed))
        assertTrue(info.matches > 0 && info.firstDay < info.lastDay, "$info")
    }

    @Test fun heroListEqualsThePcList() {
        val pc = DraftTestData.json("heroes")
        val heroes = DraftTestData.assets.heroes
        assertEquals(pc["listed"].list().map { it.texts() }, heroes.listed.map { listOf(it.code, it.name) })
        assertEquals(pc["elements"].obj(), HeroElement.entries.associate { it.key to it.label })
        assertEquals(pc["roles"].obj(), HeroRole.entries.associate { it.key to it.label })
        val groups = HeroElement.entries.flatMap { element ->
            HeroRole.entries.map { role -> "${element.key}.${role.key}" to heroes.listed(element, role).map { it.code } }
        }.toMap()
        assertEquals(pc["groups"].obj(), groups)
        val stars = HeroFilter.STARS.associate { star -> star.toString() to heroes.listed.filter { it.stars == star }.map { it.code } }
        assertEquals(pc["stars"].obj(), stars)
        assertEquals(heroes.listed.size, stars.values.sumOf { it.size }, "every hero has its base stars")
        val outsideEveryPair = heroes.listed.filter { it.element == null || it.role == null }
        assertEquals(heroes.listed.size, groups.values.sumOf { it.size } + outsideEveryPair.size)
        assertEquals(heroes.listed.toSet(), HeroRole.entries.flatMap { heroes.listed(null, it) }.toSet(), "every hero is found by role alone")
        assertEquals("c9999", heroes.name("c9999"))
    }

    @Test fun labelsAndIconsAreThere() {
        val pc = DraftTestData.json("model")["labels"].obj()
        val labels = DraftTestData.assets.labels
        assertEquals(pc, labels.mapValues { (_, img) -> listOf(img.width.toLong(), img.height.toLong(), img.md5()) })
        assertTrue(labels.values.all { it.channels == 1 })
        for (key in HeroElement.entries.map { it.key } + HeroRole.entries.map { it.key }) {
            val png = assertNotNull(DraftAssets.icon(key), key)
            assertContentEquals(byteArrayOf(0x89.toByte(), 'P'.code.toByte(), 'N'.code.toByte(), 'G'.code.toByte()), png.copyOf(4), key)
        }
    }

    @Test fun picturesAreDecodedLikeOnPc() {
        val wrong = DraftTestData.jsonValue("pictures").objects().filter { pc ->
            val img = DraftTestData.heroPicture(pc["name"] as String)
            listOf(img.width, img.height, img.md5()) != listOf(pc["width"].int(), pc["height"].int(), pc["bgra_md5"])
        }
        assertEquals(emptyList(), wrong.map { it["name"] })
    }

    @Test fun toolIsAvailableOnlyWithThePictureList() {
        DraftTestData.orSkip()
        assertEquals(DraftAssets.pictures() != null, DraftAssets.available())
    }

    @Test fun pictureListNamesThePicturesOfThePcTool() {
        val pc = DraftTestData.jsonValue("pictures").objects()
        val pictures = DraftAssets.pictures()
        assumeTrue("no pictures.json in draft-data", pictures != null)
        assertEquals(pc.map { it["name"] }, pictures!!.files.map { it.name })
        for ((entry, picture) in pc zip pictures.files) {
            val bytes = DraftTestData.file("pictures/${picture.name}").readBytes()
            assertEquals(bytes.size to HeroPictureList.sha256Of(bytes), picture.size to picture.sha256, picture.name)
            assertEquals(entry["code"] to (entry["kind"] == "wide"), picture.code to picture.wide, picture.name)
        }
    }

    @Test fun missingDataIsAnAnswerNotAnError() {
        val nothing = DraftFiles { null }
        assertEquals(false, DraftAssets.available(nothing))
        assertNull(DraftAssets.load(nothing))
        assertNull(DraftAssets.pictures(nothing))
        assertNull(DraftAssets.icon("fire", nothing))
    }

    @Test fun halfMissingOrUnknownDataIsAnError() {
        val info = """{"format":1,"matches":5,"first_day":"2026-01-01","last_day":"2026-01-02","model_sha256":"x"}"""
        assertFailsWith<IOException> { DraftAssets.load { name -> info.byteInputStream().takeIf { name == "info.json" } } }
        assertFailsWith<IOException> { DraftAssets.load { info.replace("\"format\":1", "\"format\":2").byteInputStream() } }
    }

    @Test fun testsWithoutTheFolderAreSkippedWithTheReason() {
        val away = DraftTestData(File("no such folder"))
        val skips = listOf<() -> Any?>({ away.orSkip() }, { away.json("model") }, { away.arrays("templates.bin") }, { away.image("a.png") },
            { away.heroPicture("a.png") })
        for (skip in skips) assertTrue(DraftTestData.MISSING in assertFailsWith<AssumptionViolatedException> { skip() }.message.orEmpty())
    }
}
