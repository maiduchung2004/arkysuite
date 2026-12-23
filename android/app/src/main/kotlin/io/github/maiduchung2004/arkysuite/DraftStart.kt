package io.github.maiduchung2004.arkysuite

import android.content.Context
import androidx.annotation.MainThread
import io.github.maiduchung2004.arkysuite.core.draft.DraftStartAnswer
import io.github.maiduchung2004.arkysuite.core.draft.DraftStartFacts

object DraftStart {
    @MainThread
    fun check(ctx: Context, otherToolRuns: Boolean): DraftStartAnswer =
        DraftStartFacts(otherToolRuns, Perms.risk(ctx), Perms.overlay(ctx), DraftPictureStore.work).answer()
}
