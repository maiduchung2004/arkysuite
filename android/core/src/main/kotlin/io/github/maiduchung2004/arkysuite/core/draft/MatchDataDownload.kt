package io.github.maiduchung2004.arkysuite.core.draft

import java.io.IOException
import java.net.HttpURLConnection

enum class MatchDataEnd(val isProblem: Boolean = true) {
    UPDATED(false),
    NOTHING_NEW(false),
    LIMITED,
    FAILED,
    NO_SPACE,
    BUSY,
}

sealed class MatchDataAnswer {
    class Newer(val news: MatchDataNews, val zip: ByteArray) : MatchDataAnswer()
    data class Ended(val end: MatchDataEnd) : MatchDataAnswer()
}

class MatchDataNews(val info: DraftInfo, val file: String, val size: Int, val sha256: String) {
    companion object {
        const val MAX_ZIP_BYTES = 8 * 1024 * 1024
        private val FILE = Regex("data-[0-9a-f]{16}\\.zip")
        private val SHA256 = Regex("[0-9a-f]{64}")

        fun parse(json: ByteArray): MatchDataNews {
            val fields = DraftAssets.fields(json)
            val file = (fields["file"] as? String)?.takeIf(FILE::matches) ?: throw IOException("latest.json: bad file name")
            val size = (fields["size"] as? Long)?.takeIf { it in 1..MAX_ZIP_BYTES } ?: throw IOException("latest.json: bad size")
            val sha256 = (fields["sha256"] as? String)?.takeIf(SHA256::matches) ?: throw IOException("latest.json: bad SHA-256")
            return MatchDataNews(DraftAssets.info(fields), file, size.toInt(), sha256)
        }
    }
}

class MatchDataDownload(private val transport: HeroPictureTransport) {
    /** Why the last look ended in a problem, for the log of the next run. */
    var problem: String? = null
        private set

    fun newerThan(current: DraftInfo): MatchDataAnswer {
        problem = null
        val news = when (val answer = get(LATEST, MAX_NEWS_BYTES)) {
            is PictureAnswer.Body -> parse(answer.bytes) ?: return FAILED
            is PictureAnswer.Refused -> return if (answer.status == HttpURLConnection.HTTP_NOT_FOUND) NOTHING_NEW else refused(LATEST, answer)
            PictureAnswer.None -> return noAnswer(LATEST)
        }
        if (!news.info.isNewerThan(current)) return NOTHING_NEW
        return when (val answer = get(news.file, news.size)) {
            is PictureAnswer.Body -> if (isListed(answer.bytes, news)) MatchDataAnswer.Newer(news, answer.bytes)
                else failed("${news.file}: ${answer.bytes.size} bytes of ${news.size}, or another SHA-256")
            is PictureAnswer.Refused -> refused(news.file, answer)
            PictureAnswer.None -> noAnswer(news.file)
        }
    }

    private fun get(file: String, mostBytes: Int): PictureAnswer = transport.get(FOLDER + file, mostBytes + 1, DownloadStop())

    private fun parse(json: ByteArray): MatchDataNews? = try {
        if (json.size > MAX_NEWS_BYTES) throw IOException("$LATEST: too long")
        MatchDataNews.parse(json)
    } catch (e: Exception) {
        problem = "${e.javaClass.simpleName}: ${e.message}"
        null
    }

    private fun failed(cause: String): MatchDataAnswer {
        problem = cause
        return FAILED
    }

    private fun noAnswer(file: String) = failed("$file: no answer, ${transport.problem}")

    private fun isListed(zip: ByteArray, news: MatchDataNews) = zip.size == news.size && HeroPictureList.sha256Of(zip) == news.sha256

    private fun refused(file: String, answer: PictureAnswer.Refused): MatchDataAnswer {
        problem = "$file: status ${answer.status}"
        return if (answer.status in HeroPictures.LIMIT_STATUSES) LIMITED else FAILED
    }

    companion object {
        const val FOLDER = "/maiduchung2004/arkysuite/draft-data/v1/"
        const val LATEST = "latest.json"
        const val MAX_NEWS_BYTES = 4 * 1024
        private val NOTHING_NEW = MatchDataAnswer.Ended(MatchDataEnd.NOTHING_NEW)
        private val LIMITED = MatchDataAnswer.Ended(MatchDataEnd.LIMITED)
        private val FAILED = MatchDataAnswer.Ended(MatchDataEnd.FAILED)
    }
}
