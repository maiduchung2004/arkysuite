package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.Clock
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import java.io.IOException
import java.time.DateTimeException
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

enum class HeroPictureState { NONE, PARTIAL, READY, READY_WITH_GAPS, GONE }

class HeroPictureStock(files: List<HeroPicture>, presentNames: Set<String>, hopelessNames: Set<String>) {
    val total: Int = files.size
    val present: List<HeroPicture> = files.filter { it.name in presentNames }
    private val missing = files.filter { it.name !in presentNames }
    private val retryable = missing.filter { it.name !in hopelessNames }
    private val hopeless = missing.filter { it.name in hopelessNames }
    private val sourceGone = listOf(true, false).any { wide -> files.count { it.wide == wide } == hopeless.count { it.wide == wide } }

    val state: HeroPictureState = when {
        sourceGone -> HeroPictureState.GONE
        present.isEmpty() -> HeroPictureState.NONE
        retryable.isNotEmpty() -> HeroPictureState.PARTIAL
        hopeless.isNotEmpty() -> HeroPictureState.READY_WITH_GAPS
        else -> HeroPictureState.READY
    }
    val canStart: Boolean = state == HeroPictureState.READY || state == HeroPictureState.READY_WITH_GAPS
    val toDownload: List<HeroPicture> = if (sourceGone) missing else retryable
    val presentBytes: Long get() = present.sumOf { it.size.toLong() }
    val toDownloadBytes: Long get() = toDownload.sumOf { it.size.toLong() }
    val neededBytes: Long get() = toDownloadBytes + TEMPLATE_BYTES
    val heroesWithGaps: Int get() = missing.distinctBy { it.code }.size

    companion object {
        const val TEMPLATE_BYTES = 13_058_386L
    }
}

enum class DownloadEnd { DONE, FAILED, LIMITED, NO_SPACE, STOPPED, ALREADY_RUNNING }

class HeroPictures(
    private val list: HeroPictureList,
    private val folder: HeroPictureFolder,
    private val transport: HeroPictureTransport,
    private val clock: Clock,
    private val sleeper: Sleeper,
    private val decodes: (ByteArray) -> Boolean,
) {
    private enum class Attempt(val end: DownloadEnd? = null) {
        SAVED,
        NEVER_PASSES,
        SERVER_ERROR,
        NO_ANSWER(DownloadEnd.FAILED),
        LIMITED(DownloadEnd.LIMITED),
        NO_SPACE(DownloadEnd.NO_SPACE),
        STOPPED(DownloadEnd.STOPPED),
    }

    private val present = HashSet<String>()
    private val hopeless = LinkedHashSet<String>()
    private var recordRead = false
    private var downloading = false

    @Volatile private var limitedAt = 0L
    @Volatile private var limitedForMs = 0L

    @Volatile
    var stock: HeroPictureStock? = null
        private set

    /** Why the last picture of the last download did not arrive, for the log of the next run. */
    @Volatile
    var problem: String? = null
        private set

    fun check(): HeroPictureStock = synchronized(this) { stock?.takeIf { downloading } ?: scan() }

    fun retryInMs(): Long {
        synchronized(this) { readRecordOnce() }
        val passed = clock.wallMs() - limitedAt
        return if (passed < 0) 0 else (limitedForMs - passed).coerceAtLeast(0)
    }

    fun download(stop: DownloadStop, onProgress: (have: Int, total: Int) -> Unit = { _, _ -> }): DownloadEnd {
        val before = synchronized(this) {
            if (downloading) return DownloadEnd.ALREADY_RUNNING
            problem = null
            scan().also { downloading = true }
        }
        try {
            return when {
                before.toDownload.isEmpty() -> DownloadEnd.DONE
                retryInMs() > 0 -> DownloadEnd.LIMITED
                folder.freeBytes() < before.neededBytes -> DownloadEnd.NO_SPACE
                else -> Run(stop, onProgress).download(before.toDownload)
            }
        } finally {
            synchronized(this) { downloading = false }
        }
    }

    fun delete(): Boolean = synchronized(this) {
        if (downloading) return false
        folder.removeAll()
        hopeless.clear()
        scan().present.isEmpty()
    }

    private fun scan(): HeroPictureStock {
        readRecordOnce()
        val listed = list.files.associateBy { it.name }
        present.clear()
        for (name in folder.names()) {
            val picture = listed[name]
            if (picture == null) {
                folder.remove(name)
                continue
            }
            val bytes = folder.read(name) ?: continue
            if (hasListedContent(picture, bytes)) present.add(name) else folder.remove(name)
        }
        hopeless.removeAll(present)
        return newStock()
    }

    private fun newStock() = HeroPictureStock(list.files, present, hopeless).also { stock = it }

    private fun hasListedContent(picture: HeroPicture, bytes: ByteArray): Boolean =
        bytes.size == picture.size && HeroPictureList.sha256Of(bytes) == picture.sha256

    private inner class Run(private val stop: DownloadStop, private val onProgress: (Int, Int) -> Unit) {
        private var requestSent = false

        fun download(pictures: List<HeroPicture>): DownloadEnd {
            if (hopeless.removeAll(pictures.map { it.name }.toSet())) saveRecord()
            newStock()
            showProgress()
            val early = try {
                tryAll(pictures)
            } finally {
                saveRecord()
            }
            val after = newStock()
            return early ?: if (after.canStart || after.state == HeroPictureState.GONE) DownloadEnd.DONE else DownloadEnd.FAILED
        }

        private fun tryAll(pictures: List<HeroPicture>): DownloadEnd? {
            val refused = LinkedHashMap<HeroPicture, Attempt>()
            for (picture in pictures) {
                val attempt = attempt(picture)
                if (attempt.end != null) return attempt.end
                if (attempt != Attempt.SAVED) refused[picture] = attempt
                if (refused.size == GONE_AFTER && refused.values.all { it == Attempt.NEVER_PASSES } && refused.keys.toList() == pictures.take(GONE_AFTER)) {
                    if (present.isNotEmpty()) return DownloadEnd.FAILED
                    hopeless.addAll(pictures.map { it.name })
                    return null
                }
            }
            for ((picture, earlier) in refused) {
                val attempt = attempt(picture)
                if (attempt.end != null) return attempt.end
                if (attempt == Attempt.NEVER_PASSES && earlier == Attempt.NEVER_PASSES) hopeless.add(picture.name)
            }
            return null
        }

        private fun attempt(picture: HeroPicture): Attempt {
            repeat(TRIES_WITHOUT_ANSWER) {
                if (stop.requested) return Attempt.STOPPED
                if (requestSent) sleeper.sleep(PAUSE_MS)
                requestSent = true
                when (val answer = transport.get(pathOf(list.commit, picture.name), picture.size + 1, stop)) {
                    is PictureAnswer.Body -> return keep(picture, answer.bytes)
                    is PictureAnswer.Refused -> return refused(picture, answer)
                    PictureAnswer.None -> Unit
                }
            }
            if (stop.requested) return Attempt.STOPPED
            problem = "${picture.name}: no answer, ${transport.problem}"
            return Attempt.NO_ANSWER
        }

        private fun keep(picture: HeroPicture, bytes: ByteArray): Attempt {
            if (!hasListedContent(picture, bytes) || !decodes(bytes)) {
                problem = "${picture.name}: ${bytes.size} bytes of ${picture.size}, another SHA-256 or not a picture"
                return Attempt.NEVER_PASSES
            }
            try {
                folder.save(picture.name, bytes)
            } catch (e: IOException) {
                problem = "${picture.name}: not saved, ${e.javaClass.simpleName}"
                return Attempt.NO_SPACE
            }
            present.add(picture.name)
            newStock()
            showProgress()
            return Attempt.SAVED
        }

        private fun refused(picture: HeroPicture, answer: PictureAnswer.Refused): Attempt {
            problem = "${picture.name}: status ${answer.status}"
            return when (answer.status) {
                in LIMIT_STATUSES -> {
                    limitedAt = clock.wallMs()
                    limitedForMs = waitMs(answer.retryAfter, limitedAt)
                    Attempt.LIMITED
                }
                in REMOVED_STATUSES -> Attempt.NEVER_PASSES
                else -> Attempt.SERVER_ERROR
            }
        }

        private fun showProgress() = onProgress(present.size, list.files.size)
    }

    private fun readRecordOnce() {
        if (recordRead) return
        recordRead = true
        val lines = folder.readRecord()?.lines() ?: return
        val limit = lines.first().split(' ').mapNotNull(String::toLongOrNull)
        if (limit.size == 2) {
            limitedAt = limit[0]
            limitedForMs = limit[1].coerceAtMost(LONGEST_WAIT_MS)
        }
        if (lines.getOrNull(1) == list.sha256) hopeless.addAll(lines.drop(2).filter(String::isNotEmpty))
    }

    private fun saveRecord() {
        try {
            folder.saveRecord((listOf("$limitedAt $limitedForMs", list.sha256) + hopeless).joinToString("\n"))
        } catch (_: IOException) {
            return
        }
    }

    companion object {
        const val PAUSE_MS = 50L
        const val GONE_AFTER = 20
        const val LONGEST_WAIT_MS = 24L * 60L * 60L * 1000L
        private const val TRIES_WITHOUT_ANSWER = 2
        internal val LIMIT_STATUSES = setOf(403, 429)
        private val REMOVED_STATUSES = setOf(404, 410, 451)
        private val SECONDS = Regex("\\d{1,18}")

        internal fun pathOf(commit: String, name: String): String = "/CeciliaBot/E7Assets-Temp/$commit/assets/face/$name"

        internal fun waitMs(retryAfter: String?, nowMs: Long): Long {
            val text = retryAfter?.trim().orEmpty()
            val asked = if (SECONDS.matches(text)) text.toLong().coerceAtMost(LONGEST_WAIT_MS / 1000) * 1000 else dateMs(text)?.minus(nowMs)
            return (asked ?: UsageStatsCore.RETRY_COOLDOWN_MS).coerceIn(0, LONGEST_WAIT_MS)
        }

        private fun dateMs(text: String): Long? = try {
            ZonedDateTime.parse(text, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli()
        } catch (_: DateTimeException) {
            null
        }
    }
}
