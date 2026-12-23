package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import io.github.maiduchung2004.arkysuite.core.draft.DraftSettings
import io.github.maiduchung2004.arkysuite.core.draft.MatchContext

object DraftPrefs {
    fun load(ctx: Context): MatchContext = DraftSettings.read(Prefs.sp(ctx).all)

    fun save(ctx: Context, settings: MatchContext) = Prefs.sp(ctx).edit {
        put(DraftSettings.MY_GRADE, settings.myGrade)
        put(DraftSettings.OPP_GRADE, settings.oppGrade)
        put(DraftSettings.RULE, settings.rule)
        putStringSet(DraftSettings.OWNED, settings.owned)
    }

    fun chooseMyGrade(ctx: Context, grade: String?) = Prefs.sp(ctx).edit { put(DraftSettings.MY_GRADE, grade) }

    fun chooseOpponentGrade(ctx: Context, grade: String?) = Prefs.sp(ctx).edit { put(DraftSettings.OPP_GRADE, grade) }

    fun chooseRule(ctx: Context, rule: String?) = Prefs.sp(ctx).edit { put(DraftSettings.RULE, rule) }

    fun chooseHeroes(ctx: Context, owned: Set<String>) = Prefs.sp(ctx).edit { putStringSet(DraftSettings.OWNED, owned) }

    fun picturesAllowed(ctx: Context, list: String): Boolean = DraftSettings.picturesAllowed(Prefs.sp(ctx).all, list)

    fun allowPictures(ctx: Context, list: String) = Prefs.sp(ctx).edit {
        putBoolean(DraftSettings.PICTURES_OK, true)
        putString(DraftSettings.PICTURES_LIST, list)
    }

    fun forbidPictures(ctx: Context) = Prefs.sp(ctx).edit {
        putBoolean(DraftSettings.PICTURES_OK, false)
        remove(DraftSettings.PICTURES_LIST)
    }

    private fun SharedPreferences.Editor.put(key: String, value: String?) {
        if (value == null) remove(key) else putString(key, value)
    }
}
