package io.github.maiduchung2004.arkysuite.core.draft

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertIs
import kotlin.test.assertNotNull
import kotlin.test.assertSame
import kotlin.test.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class MatchDataTest {
    @get:Rule val temporary = TemporaryFolder()

    private val own = DraftInfo(100, "2026-01-01", "2026-06-10", "own")
    private val asked = mutableListOf<Pair<String, Int>>()
    private val answers = HashMap<String, PictureAnswer>()
    private val download = MatchDataDownload { path, mostBytes, _ ->
        asked += path to mostBytes
        when (val answer = answers[path.substringAfterLast('/')]) {
            is PictureAnswer.Body -> PictureAnswer.Body(answer.bytes.copyOf(minOf(mostBytes, answer.bytes.size)))
            else -> answer ?: PictureAnswer.Refused(404, null)
        }
    }
    private val stored: File by lazy { File(temporary.root, "draft-data/data.zip") }

    private fun infoJson(info: DraftInfo) =
        """"format":1,"matches":${info.matches},"first_day":"${info.firstDay}","last_day":"${info.lastDay}","model_sha256":"${info.modelSha256}""""

    private fun newsJson(info: DraftInfo, zip: ByteArray, file: String = FILE, size: Int = zip.size, sha256: String = HeroPictureList.sha256Of(zip)) =
        """{${infoJson(info)},"file":"$file","size":$size,"sha256":"$sha256"}"""

    private fun offer(news: String, zip: ByteArray? = null) {
        answers[MatchDataDownload.LATEST] = PictureAnswer.Body(news.toByteArray())
        if (zip != null) answers[FILE] = PictureAnswer.Body(zip)
    }

    private fun zipOf(vararg files: Pair<String, ByteArray>): ByteArray = ByteArrayOutputStream().also { out ->
        ZipOutputStream(out).use { zip ->
            for ((name, bytes) in files) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(bytes)
            }
        }
    }.toByteArray()

    private fun ended(end: MatchDataEnd) = assertEquals(MatchDataAnswer.Ended(end), download.newerThan(own))

    @Test fun newerDataIsDownloadedFromTheVersionedFolder() {
        val zip = "new data".toByteArray()
        offer(newsJson(own.copy(lastDay = "2026-06-11"), zip), zip)
        val answer = assertIs<MatchDataAnswer.Newer>(download.newerThan(own))
        assertEquals("2026-06-11", answer.news.info.lastDay)
        assertTrue(zip.contentEquals(answer.zip))
        val folder = "/maiduchung2004/arkysuite/draft-data/v1/"
        assertEquals(listOf(folder + "latest.json" to MatchDataDownload.MAX_NEWS_BYTES + 1, folder + FILE to zip.size + 1), asked)
    }

    @Test fun sameOlderOrNoDataAsksForNoSecondFile() {
        ended(MatchDataEnd.NOTHING_NEW)
        for (info in listOf(own, own.copy(matches = 99), own.copy(lastDay = "2026-06-09", matches = 999))) {
            offer(newsJson(info, ByteArray(3)))
            ended(MatchDataEnd.NOTHING_NEW)
        }
        assertTrue(asked.all { it.first.endsWith("latest.json") })
        assertTrue(own.copy(matches = 101).isNewerThan(own))
    }

    @Test fun badNewsOrABadFileIsAFailure() {
        val newer = own.copy(lastDay = "2026-06-11")
        val zip = "new data".toByteArray()
        val bad = listOf(
            "no json", "[]", newsJson(newer, zip, file = "../data.zip"), newsJson(newer, zip, size = 0),
            newsJson(newer, zip, size = MatchDataNews.MAX_ZIP_BYTES + 1), newsJson(newer, zip, sha256 = "x"),
            newsJson(newer.copy(lastDay = "2026-13-01"), zip), newsJson(newer, zip).replace("\"format\":1", "\"format\":2"),
            newsJson(newer, zip) + " ".repeat(MatchDataDownload.MAX_NEWS_BYTES),
            newsJson(newer, zip, size = zip.size - 1), newsJson(newer, zip, size = zip.size + 1), newsJson(newer, zip, sha256 = "a".repeat(64)),
        )
        for (news in bad) {
            offer(news, zip)
            ended(MatchDataEnd.FAILED)
        }
        offer(newsJson(newer, zip))
        answers.remove(FILE)
        ended(MatchDataEnd.FAILED)
        answers[FILE] = PictureAnswer.Refused(429, "60")
        ended(MatchDataEnd.LIMITED)
        answers[MatchDataDownload.LATEST] = PictureAnswer.None
        ended(MatchDataEnd.FAILED)
        answers[MatchDataDownload.LATEST] = PictureAnswer.Refused(500, null)
        ended(MatchDataEnd.FAILED)
        answers[MatchDataDownload.LATEST] = PictureAnswer.Refused(403, null)
        ended(MatchDataEnd.LIMITED)
    }

    private fun packedBytes(name: String): ByteArray = assertNotNull(DraftAssets.packed.open(name), name).use { it.readBytes() }

    private fun realNews(info: DraftInfo, zip: ByteArray) = MatchDataNews(info, FILE, zip.size, HeroPictureList.sha256Of(zip))

    private fun realZip(info: DraftInfo, vararg changed: Pair<String, ByteArray?>): ByteArray {
        val files = linkedMapOf<String, ByteArray?>(DraftAssets.INFO to "{${infoJson(info)}}".toByteArray())
        for (name in listOf(DraftAssets.MODEL, DraftAssets.HEROES, DraftAssets.PICTURES)) files[name] = packedBytes(name)
        files.putAll(changed)
        return zipOf(*files.mapNotNull { (name, bytes) -> bytes?.let { name to it } }.toTypedArray())
    }

    @Test fun savedDataIsUsedWithThePackedLabelsUntilTheAppBringsNewerData() {
        DraftTestData.orSkip()
        val packed = DraftTestData.assets
        val newer = packed.info.copy(matches = packed.info.matches + 1)
        val store = MatchDataStore(stored)
        assertSame(DraftAssets.packed, store.files())
        val list = packedBytes(DraftAssets.PICTURES) + ' '.code.toByte()
        val zip = realZip(newer, DraftAssets.PICTURES to list, "labels/my_turn.img" to ByteArray(3), "../outside.txt" to ByteArray(3))

        assertEquals(MatchDataEnd.UPDATED, store.save(realNews(newer, zip), zip))

        val again = MatchDataStore(stored).files()
        val loaded = assertNotNull(DraftAssets.load(again))
        assertEquals(newer, loaded.info)
        assertTrue(packed.label("my_turn").data.contentEquals(loaded.label("my_turn").data))
        assertEquals(HeroPictureList.sha256Of(list), DraftAssets.pictures(again)?.sha256)
        assertEquals(listOf("data.zip"), stored.parentFile.list()?.toList())

        val appWithNewer = DraftFiles { name -> if (name == DraftAssets.INFO) "{${infoJson(newer)}}".byteInputStream() else DraftAssets.packed.open(name) }
        assertSame(appWithNewer, MatchDataStore(stored, appWithNewer).files())
        assertFalse(stored.exists())
    }

    @Test fun unusableDataLeavesTheOldDataAlone() {
        DraftTestData.orSkip()
        val first = DraftTestData.assets.info.let { it.copy(matches = it.matches + 1) }
        val store = MatchDataStore(stored)
        val good = realZip(first)
        assertEquals(MatchDataEnd.UPDATED, store.save(realNews(first, good), good))
        val next = first.copy(matches = first.matches + 1)
        val model = packedBytes(DraftAssets.MODEL)
        val bad = mapOf(
            "not a zip" to "no zip".toByteArray(),
            "cut off" to realZip(next).let { it.copyOf(it.size / 2) },
            "other info" to realZip(first),
            "no model" to realZip(next, DraftAssets.MODEL to null),
            "half a model" to realZip(next, DraftAssets.MODEL to model.copyOf(model.size / 2)),
            "no list" to realZip(next, DraftAssets.PICTURES to null),
            "too large" to realZip(next, DraftAssets.HEROES to ByteArray(MatchDataStore.MOST_BYTES.getValue(DraftAssets.HEROES) + 1)),
        )
        for ((what, zip) in bad) assertEquals(MatchDataEnd.FAILED, store.save(realNews(next, zip), zip), what)
        assertTrue(good.contentEquals(stored.readBytes()))
        assertEquals(listOf("data.zip"), stored.parentFile.list()?.toList())
        assertEquals(first, DraftAssets.info(store.files()))
    }

    @Test fun aBrokenFileOnThePhoneIsDroppedForThePackedData() {
        DraftTestData.orSkip()
        stored.parentFile.mkdirs()
        stored.writeText("broken")
        assertSame(DraftAssets.packed, MatchDataStore(stored).files())
        assertFalse(stored.exists())
    }

    @Test fun aFolderThatCannotBeWrittenIsNoSpace() {
        val blocked = File(temporary.newFile("blocked"), "data.zip")
        assertEquals(MatchDataEnd.NO_SPACE, MatchDataStore(blocked).save(realNews(own, ByteArray(3)), ByteArray(3)))
    }

    @Test fun badDaysAreRefused() {
        assertFailsWith<IOException> { DraftAssets.info(DraftAssets.fields("{${infoJson(own.copy(firstDay = "1 May"))}}".toByteArray())) }
    }

    private companion object {
        const val FILE = "data-0123456789abcdef.zip"
    }
}
