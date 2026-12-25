package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.annotation.MainThread
import androidx.annotation.WorkerThread
import io.github.maiduchung2004.arkysuite.core.draft.DraftAssets
import io.github.maiduchung2004.arkysuite.core.draft.DraftFiles
import io.github.maiduchung2004.arkysuite.core.draft.DraftReportDetails
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureList
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureStock
import io.github.maiduchung2004.arkysuite.core.draft.HttpHeroPictureTransport
import io.github.maiduchung2004.arkysuite.core.draft.MatchDataAnswer
import io.github.maiduchung2004.arkysuite.core.draft.MatchDataDownload
import io.github.maiduchung2004.arkysuite.core.draft.MatchDataEnd
import io.github.maiduchung2004.arkysuite.core.draft.MatchDataStore
import io.github.maiduchung2004.arkysuite.core.draft.PreDraftCard
import io.github.maiduchung2004.arkysuite.core.draft.SuggestionsPage
import java.io.File

object DraftData {
    class Loaded(val assets: DraftAssets, val beforeDraft: SuggestionsPage)

    private const val DOWNLOADED = "draft-data/data.zip"

    private val main = Handler(Looper.getMainLooper())
    private var store: MatchDataStore? = null

    @Volatile
    var loaded: Loaded? = null
        private set

    @get:MainThread
    var isUpdating = false
        private set

    @get:MainThread
    var problem: MatchDataEnd? = null
        private set

    @get:MainThread
    val canUpdate: Boolean get() = !isUpdating && DraftPictureStore.work.isIdle

    val available: Boolean by lazy { DraftAssets.available() }

    @WorkerThread
    fun load(ctx: Context): Loaded = loaded ?: synchronized(this) { loaded ?: read(ctx).also { loaded = it } }

    @WorkerThread
    fun pictures(ctx: Context): HeroPictureList? = DraftAssets.pictures(store(ctx).files())

    @MainThread
    fun whenLoaded(ctx: Context, then: (Loaded?) -> Unit) {
        loaded?.let { return then(it) }
        val app = ctx.applicationContext
        inBackground("arkysuite-assets") {
            val data = try {
                load(app)
            } catch (_: Exception) {
                null
            }
            main.post { then(data) }
        }
    }

    @MainThread
    fun update(ctx: Context, then: (MatchDataEnd, HeroPictureStock?) -> Unit) {
        if (!canUpdate) return
        val app = ctx.applicationContext
        isUpdating = true
        problem = null
        DraftPictureStore.changed()
        inBackground("arkysuite-match-data") {
            val download = MatchDataDownload(HttpHeroPictureTransport())
            var cause: String? = null
            val answer = try {
                download.newerThan(load(app).assets.info)
            } catch (e: Exception) {
                cause = "${e.javaClass.simpleName}: ${e.message}"
                MatchDataAnswer.Ended(MatchDataEnd.FAILED)
            }
            main.post { use(app, answer, cause ?: download.problem, then) }
        }
    }

    @MainThread
    fun reportDetails(ctx: Context): String {
        val data = loaded?.assets?.info
        val pictures = DraftPictureStore.work.stock?.present?.size
        val log = RunFiles.latestRunId(ctx, Tool.DRAFT_HELPER)?.let { RunFiles.logFile(ctx, it) }?.takeIf { it.isFile }
        return runCatching { log?.useLines { DraftReportDetails.of(it, data, pictures) } }.getOrNull()
            ?: DraftReportDetails.of(emptySequence(), data, pictures)
    }

    private fun use(app: Context, answer: MatchDataAnswer, cause: String?, then: (MatchDataEnd, HeroPictureStock?) -> Unit) {
        fun finish(end: MatchDataEnd, pictures: HeroPictureStock?) {
            isUpdating = false
            problem = end.takeIf { it.isProblem }
            DraftPrefs.saveDownloadProblem(app, DraftPrefs.Download.MATCH_DATA, problem?.let { "$it, ${cause ?: "while saving the new data"}" })
            DraftPictureStore.changed()
            then(end, pictures)
        }
        when (answer) {
            is MatchDataAnswer.Ended -> finish(answer.end, null)
            is MatchDataAnswer.Newer -> {
                if (!DraftPictureStore.work.isIdle) return finish(MatchDataEnd.BUSY, null)
                var end = MatchDataEnd.FAILED
                DraftPictureStore.changeList(app, {
                    end = store(app).save(answer.news, answer.zip)
                    if (end == MatchDataEnd.UPDATED) loaded = read(app)
                }) { finish(end, it) }
            }
        }
    }

    private fun read(ctx: Context): Loaded {
        val files = store(ctx).files()
        return try {
            read(files)
        } catch (e: Exception) {
            if (files === DraftAssets.packed) throw e
            store(ctx).remove()
            read(DraftAssets.packed)
        }
    }

    private fun read(files: DraftFiles): Loaded {
        val assets = checkNotNull(DraftAssets.load(files)) { "this build has no draft data" }
        return Loaded(assets, PreDraftCard.of(assets))
    }

    @Synchronized
    private fun store(ctx: Context): MatchDataStore = store ?: MatchDataStore(File(ctx.applicationContext.filesDir, DOWNLOADED)).also { store = it }

    private fun inBackground(name: String, work: () -> Unit) = Thread(work, name).apply { isDaemon = true }.start()
}
