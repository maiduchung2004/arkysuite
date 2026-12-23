package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.annotation.MainThread
import io.github.maiduchung2004.arkysuite.core.draft.DraftAdvisor
import io.github.maiduchung2004.arkysuite.core.draft.DraftAssets
import io.github.maiduchung2004.arkysuite.core.draft.DraftReportDetails
import io.github.maiduchung2004.arkysuite.core.draft.PreDraftCard
import io.github.maiduchung2004.arkysuite.core.draft.SuggestionsPage

object DraftData {
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var isLoaded = false

    val available: Boolean by lazy { DraftAssets.available() }

    val assets: DraftAssets by lazy { checkNotNull(DraftAssets.load()) { "this build has no draft data" } }

    val beforeDraft: SuggestionsPage by lazy { PreDraftCard.of(assets.heroes, assets.model.rules, DraftAdvisor(assets)) }

    @MainThread
    fun whenLoaded(then: (DraftAssets?) -> Unit) {
        if (isLoaded) return then(assets)
        Thread({
            val loaded = try {
                assets.also {
                    beforeDraft
                    isLoaded = true
                }
            } catch (_: Exception) {
                null
            }
            main.post { then(loaded) }
        }, "arkysuite-assets").apply { isDaemon = true }.start()
    }

    @MainThread
    fun reportDetails(ctx: Context): String {
        val data = if (isLoaded) assets.info else null
        val pictures = DraftPictureStore.work.stock?.present?.size
        val log = RunFiles.latestRunId(ctx, Tool.DRAFT_HELPER)?.let { RunFiles.logFile(ctx, it) }?.takeIf { it.isFile }
        return runCatching { log?.useLines { DraftReportDetails.of(it, data, pictures) } }.getOrNull()
            ?: DraftReportDetails.of(emptySequence(), data, pictures)
    }
}
