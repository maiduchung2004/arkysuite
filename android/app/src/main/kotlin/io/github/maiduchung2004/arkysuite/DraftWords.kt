package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import io.github.maiduchung2004.arkysuite.core.draft.DraftSettings
import io.github.maiduchung2004.arkysuite.core.draft.PanelText
import io.github.maiduchung2004.arkysuite.core.draft.Phrase

object DraftWords {
    @SuppressLint("DiscouragedApi")
    fun of(ctx: Context, phrase: Phrase): String {
        val key = DraftSettings.PREFIX + phrase.key
        if (phrase.args.isNotEmpty()) return Strings.byKey(ctx, key, phrase.args)
        val id = ctx.resources.getIdentifier(key, "string", ctx.packageName)
        return if (id == 0) key else ctx.getString(id)
    }

    fun of(ctx: Context, text: PanelText): String = when (text) {
        is PanelText.Words -> of(ctx, text.phrase)
        is PanelText.Plain -> text.text
        is PanelText.Labelled -> "${of(ctx, text.label)}: ${of(ctx, text.value)}"
    }
}
