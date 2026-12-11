package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.SharedPreferences
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import io.github.maiduchung2004.arkysuite.core.bot.DEFAULT_GAME_PACKAGES
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.Settings

/** SharedPreferences "settings" with the English keys of SPEC.md 1.7 `Settings` (snake_case). */
object Prefs {
    const val FILE = "settings"

    const val TARGET_COVENANT = "target_covenant"
    const val TARGET_MYSTIC = "target_mystic"
    const val TARGET_FRIENDSHIP = "target_friendship"
    const val MAX_COVENANT = "max_covenant"
    const val MAX_MYSTIC = "max_mystic"
    const val MAX_FRIENDSHIP = "max_friendship"
    const val MAX_REFRESHES = "max_refreshes"
    const val SKYSTONE_BUDGET = "skystone_budget"
    const val LANGUAGE = "language"
    const val THEME = "theme"
    const val SOUND_ENABLED = "sound_enabled"
    const val CHECK_UPDATES = "check_updates"
    const val RANDOM_DELAY = "random_delay"
    const val RANDOM_OFFSET = "random_offset"
    const val LAST_UPDATE_CHECK = "last_update_check"
    /** Newer APK release found by the last update check (tag + page), so the banner survives recreation. */
    const val UPDATE_TAG = "update_tag"
    const val UPDATE_URL = "update_url"
    const val GAME_PACKAGES = "game_packages"
    const val RISK_ACCEPTED_VERSION = "risk_accepted_version"
    const val PANEL_X = "panel_x"
    const val PANEL_Y = "panel_y"

    /** The user confirmed the "no refresh / Skystone limit" dialog (msg_no_limit) for the saved limits. */
    const val NO_LIMIT_CONFIRMED = "no_limit_confirmed"
    /** Last run summary line for the main screen (already formatted in the language of that moment). */
    const val LAST_RUN = "last_run"
    const val NOTIF_ASKED = "notif_asked"
    /** Debug builds only: extra allowed foreground packages for the AVD smoke test (newline-separated). */
    const val DEBUG_TEST_PACKAGES = "debug_test_packages"

    /** Pseudo package the debug build reports while its DebugShopActivity (a scripted fake shop) is in front. */
    const val DEBUG_GAME_PACKAGE = "io.github.maiduchung2004.arkysuite.debug"

    fun sp(ctx: Context): SharedPreferences = ctx.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun load(ctx: Context): Settings {
        val p = sp(ctx)
        val d = Settings()
        val targets = buildSet {
            if (p.getBoolean(TARGET_COVENANT, Item.COVENANT in d.targets)) add(Item.COVENANT)
            if (p.getBoolean(TARGET_MYSTIC, Item.MYSTIC in d.targets)) add(Item.MYSTIC)
            if (p.getBoolean(TARGET_FRIENDSHIP, Item.FRIENDSHIP in d.targets)) add(Item.FRIENDSHIP)
        }
        val limits = Limits(
            maxCovenant = p.getInt(MAX_COVENANT, d.limits.maxCovenant),
            maxMystic = p.getInt(MAX_MYSTIC, d.limits.maxMystic),
            maxFriendship = p.getInt(MAX_FRIENDSHIP, d.limits.maxFriendship),
            maxRefreshes = p.getInt(MAX_REFRESHES, d.limits.maxRefreshes),
            skystoneBudget = p.getInt(SKYSTONE_BUDGET, d.limits.skystoneBudget),
        )
        val pkgText = p.getString(GAME_PACKAGES, null)
        val packages = if (pkgText == null) d.gamePackages else GamePackages.parse(pkgText)
        return Settings(
            targets = targets,
            limits = limits,
            language = p.getString(LANGUAGE, d.language) ?: d.language,
            theme = p.getString(THEME, d.theme) ?: d.theme,
            soundEnabled = p.getBoolean(SOUND_ENABLED, d.soundEnabled),
            checkUpdates = p.getBoolean(CHECK_UPDATES, d.checkUpdates),
            randomDelay = p.getBoolean(RANDOM_DELAY, d.randomDelay),
            randomOffset = p.getBoolean(RANDOM_OFFSET, d.randomOffset),
            gamePackages = packages.ifEmpty { DEFAULT_GAME_PACKAGES },
            riskAcceptedVersion = p.getInt(RISK_ACCEPTED_VERSION, 0),
            panelX = p.getInt(PANEL_X, -1),
            panelY = p.getInt(PANEL_Y, -1),
        )
    }

    /** Writes the keys the Settings screen edits. The risk version and panel position have their own writers,
     *  so a Settings save never overwrites what the overlay stored meanwhile. */
    fun save(ctx: Context, s: Settings) {
        sp(ctx).edit()
            .putBoolean(TARGET_COVENANT, Item.COVENANT in s.targets)
            .putBoolean(TARGET_MYSTIC, Item.MYSTIC in s.targets)
            .putBoolean(TARGET_FRIENDSHIP, Item.FRIENDSHIP in s.targets)
            .putInt(MAX_COVENANT, s.limits.maxCovenant)
            .putInt(MAX_MYSTIC, s.limits.maxMystic)
            .putInt(MAX_FRIENDSHIP, s.limits.maxFriendship)
            .putInt(MAX_REFRESHES, s.limits.maxRefreshes)
            .putInt(SKYSTONE_BUDGET, s.limits.skystoneBudget)
            .putString(LANGUAGE, s.language)
            .putString(THEME, s.theme)
            .putBoolean(SOUND_ENABLED, s.soundEnabled)
            .putBoolean(CHECK_UPDATES, s.checkUpdates)
            .putBoolean(RANDOM_DELAY, s.randomDelay)
            .putBoolean(RANDOM_OFFSET, s.randomOffset)
            .putString(GAME_PACKAGES, s.gamePackages.joinToString("\n"))
            .apply()
        A11yForegroundGate.reload(ctx)
    }

    fun setTheme(ctx: Context, theme: String) {
        sp(ctx).edit().putString(THEME, theme).apply()
        applyTheme(theme)
    }

    fun applyTheme(theme: String) {
        val mode = when (theme) {
            "light" -> AppCompatDelegate.MODE_NIGHT_NO
            "dark" -> AppCompatDelegate.MODE_NIGHT_YES
            else -> AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM
        }
        AppCompatDelegate.setDefaultNightMode(mode)
    }

    /** Applies the app language ("system", "en" or "vi"); AppCompat recreates the open activities. */
    fun applyLanguage(lang: String) {
        AppCompatDelegate.setApplicationLocales(
            if (lang == "system") LocaleListCompat.getEmptyLocaleList() else LocaleListCompat.forLanguageTags(lang))
    }

    fun setSoundEnabled(ctx: Context, v: Boolean) {
        sp(ctx).edit().putBoolean(SOUND_ENABLED, v).apply()
    }

    fun setCheckUpdates(ctx: Context, v: Boolean) {
        sp(ctx).edit().putBoolean(CHECK_UPDATES, v).apply()
    }

    /** Stores and applies the app language. */
    fun setLanguage(ctx: Context, lang: String) {
        sp(ctx).edit().putString(LANGUAGE, lang).apply()
        applyLanguage(lang)
    }

    fun lastUpdateCheck(ctx: Context): Long = sp(ctx).getLong(LAST_UPDATE_CHECK, 0L)

    fun setLastUpdateCheck(ctx: Context, ms: Long) {
        sp(ctx).edit().putLong(LAST_UPDATE_CHECK, ms).apply()
    }

    /** The stored newer release (tag to page URL), or null. */
    fun foundUpdate(ctx: Context): Pair<String, String?>? {
        val p = sp(ctx)
        val tag = p.getString(UPDATE_TAG, null) ?: return null
        return tag to p.getString(UPDATE_URL, null)
    }

    fun setFoundUpdate(ctx: Context, tag: String?, url: String?) {
        val e = sp(ctx).edit()
        if (tag == null) e.remove(UPDATE_TAG).remove(UPDATE_URL) else e.putString(UPDATE_TAG, tag).putString(UPDATE_URL, url)
        e.apply()
    }

    fun clearLastRun(ctx: Context) {
        sp(ctx).edit().remove(LAST_RUN).apply()
    }

    fun riskAccepted(ctx: Context): Boolean = sp(ctx).getInt(RISK_ACCEPTED_VERSION, 0) >= Settings.RISK_VERSION

    fun acceptRisk(ctx: Context) {
        sp(ctx).edit().putInt(RISK_ACCEPTED_VERSION, Settings.RISK_VERSION).apply()
    }

    fun savePanelPos(ctx: Context, x: Int, y: Int) {
        sp(ctx).edit().putInt(PANEL_X, x).putInt(PANEL_Y, y).apply()
    }

    fun noLimitConfirmed(ctx: Context): Boolean = sp(ctx).getBoolean(NO_LIMIT_CONFIRMED, false)

    fun setNoLimitConfirmed(ctx: Context, v: Boolean) {
        sp(ctx).edit().putBoolean(NO_LIMIT_CONFIRMED, v).apply()
    }

    fun lastRun(ctx: Context): String? = sp(ctx).getString(LAST_RUN, null)

    fun setLastRun(ctx: Context, text: String) {
        sp(ctx).edit().putString(LAST_RUN, text).apply()
    }

    /** Debug builds: packages added with the "test_package" intent extra of MainActivity. Empty in release. */
    fun debugTestPackages(ctx: Context): List<String> {
        if (!BuildConfig.DEBUG) return emptyList()
        return GamePackages.parse(sp(ctx).getString(DEBUG_TEST_PACKAGES, "") ?: "")
    }

    fun addDebugTestPackage(ctx: Context, pkg: String) {
        if (!BuildConfig.DEBUG || pkg.isBlank()) return
        val now = debugTestPackages(ctx).toMutableList()
        if (pkg.trim() !in now) now.add(pkg.trim())
        sp(ctx).edit().putString(DEBUG_TEST_PACKAGES, now.joinToString("\n")).apply()
        A11yForegroundGate.reload(ctx)
    }
}
