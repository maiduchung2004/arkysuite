package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.SharedPreferences
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.content.edit
import androidx.core.os.LocaleListCompat
import io.github.maiduchung2004.arkysuite.core.battle.BattleSettings
import io.github.maiduchung2004.arkysuite.core.battle.clamped
import io.github.maiduchung2004.arkysuite.core.bot.DEFAULT_GAME_PACKAGES
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.REFRESH_COST
import io.github.maiduchung2004.arkysuite.core.bot.Settings
import io.github.maiduchung2004.arkysuite.core.forge.ForgeDayStore
import io.github.maiduchung2004.arkysuite.core.forge.ForgeServers
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.forgeSellAtAfterUpgrade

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
    private const val MAX_SHOP_MINUTES = "max_shop_minutes"
    private const val LEGACY_SKYSTONE_BUDGET = "skystone_budget"
    const val LANGUAGE = "language"
    const val THEME = "theme"
    const val SOUND_ENABLED = "sound_enabled"
    const val CHECK_UPDATES = "check_updates"
    const val USAGE_STATS_ENABLED = "usage_stats_enabled"
    const val USAGE_INSTALL_ID = "usage_install_id"
    const val USAGE_SENT_DAY = "usage_sent_day"
    const val USAGE_SENT_KEYS = "usage_sent_keys"
    const val USAGE_FAILED_DAY = "usage_failed_day"
    const val USAGE_FAILED_MAP = "usage_failed_map"
    const val AUTO_DND = "auto_dnd"
    const val DIM_SCREEN = "dim_screen"
    const val RANDOM_DELAY = "random_delay"
    const val RANDOM_OFFSET = "random_offset"
    const val LAST_UPDATE_CHECK = "last_update_check"
    /** Newer APK release found by the last update check (tag + page), so the banner survives recreation. */
    const val UPDATE_TAG = "update_tag"
    const val UPDATE_URL = "update_url"
    const val GAME_PACKAGES = "game_packages"
    const val LAST_GAME_PACKAGE = "last_game_package"
    const val RISK_ACCEPTED_VERSION = "risk_accepted_version"
    const val PANEL_X = "panel_x"
    const val PANEL_Y = "panel_y"

    /** The user confirmed the "no refresh limit" dialog (msg_no_limit) for the saved limits. */
    const val NO_LIMIT_CONFIRMED = "no_limit_confirmed"
    /** Last run summary line for the main screen (already formatted in the language of that moment). */
    const val LAST_RUN = "last_run"
    /** The run id of each tool's last started session (+ "_" + tool key), so the Log tab finds that tool's newest
     *  log even when the run left no history row (stopped before the bot ran, or the app was killed). */
    const val LAST_RUN_ID = "last_run_id"
    const val NOTIF_ASKED = "notif_asked"
    /** Accessibility guide (onboarding, SPEC 8.4): the user opened Accessibility settings from it (step 1 done)
     *  and, after that, App info (step 2 done). Only used for the step marks on Android 13+. */
    const val A11Y_GUIDE_TRIED = "a11y_guide_tried"
    const val A11Y_GUIDE_UNBLOCKED = "a11y_guide_unblocked"
    const val ERROR_PROMPT_MUTE_DAY = "error_prompt_mute_day"
    const val PENDING_ERROR_REPORT = "pending_error_report"
    /** Debug builds only: extra allowed foreground packages for the AVD smoke test (newline-separated). */
    const val DEBUG_TEST_PACKAGES = "debug_test_packages"

    /** Pseudo package the debug build reports while its DebugShopActivity (a scripted fake shop) is in front. */
    const val DEBUG_GAME_PACKAGE = "io.github.maiduchung2004.arkysuite.debug"

    /** The selected tool ([Tool.key]); missing = Secret Shop, so existing users see no change. */
    const val TOOL = "tool"

    // Idle Forge settings (ForgeSettings; defaults = the PC tool's). Random tap delay / offset are Forge's own.
    const val FORGE_SELL = "forge_sell"
    const val FORGE_UPGRADE = "forge_upgrade"
    const val FORGE_CHALLENGE = "forge_challenge"
    const val FORGE_FEVER = "forge_fever"
    const val FORGE_MISSIONS = "forge_missions"
    const val FORGE_REQUESTS = "forge_requests"
    const val FORGE_CHECK_EVERY = "forge_check_every"
    const val FORGE_MAX_MINUTES = "forge_max_minutes"
    const val FORGE_SELL_AT = "forge_sell_at"
    /** Set once [FORGE_SELL_AT] was moved to the default 30 ([forgeSellAtAfterUpgrade]); later saves keep the user's 0. */
    const val FORGE_SELL_AT_V30 = "forge_sell_at_v30"
    const val FORGE_RANDOM_DELAY = "forge_random_delay"
    const val FORGE_RANDOM_OFFSET = "forge_random_offset"
    /** Game server of the Requests' daily reset (ForgeServers names; unknown -> Global). */
    const val FORGE_SERVER = "forge_server"
    /** Request day mark "<server>|<in-game date>" written by the bot after a claim (kept apart from [Forge], so a
     *  settings save never writes an old mark back). */
    const val FORGE_REQUEST_DAY = "forge_request_day"

    /** Smallest "Check every" value in seconds (PC idle-forge app.py MIN_CHECK_EVERY). */
    const val FORGE_MIN_CHECK_EVERY = 3.0

    // Repeat Battle settings (BattleSettings)
    const val BATTLE_RUNS = "battle_runs"
    const val BATTLE_STORY = "battle_story"
    const val BATTLE_BUY_LEIF = "battle_buy_leif"
    const val BATTLE_MAX_LEIF = "battle_max_leif"
    const val BATTLE_MAX_MINUTES = "battle_max_minutes"
    const val BATTLE_MINUTES = "battle_minutes"
    const val BATTLE_AUTO_ON = "battle_auto_on"
    const val BATTLE_TAP_DELAY = "battle_tap_delay"
    const val BATTLE_TAP_OFFSET = "battle_tap_offset"

    /** The last game package TapService saw in front ("last_game_package"), for [MainActivity] to reopen it. */
    fun lastGamePackage(ctx: Context): String? = sp(ctx).getString(LAST_GAME_PACKAGE, null)

    fun setLastGamePackage(ctx: Context, pkg: String) {
        sp(ctx).edit().putString(LAST_GAME_PACKAGE, pkg).apply()
    }

    fun sp(ctx: Context): SharedPreferences = ctx.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun tool(ctx: Context): Tool = Tool.of(sp(ctx).getString(TOOL, null))

    fun setTool(ctx: Context, t: Tool) {
        sp(ctx).edit().putString(TOOL, t.key).apply()
    }

    /** Idle Forge settings plus its random tap delay / offset switches. */
    data class Forge(val settings: ForgeSettings, val randomDelay: Boolean, val randomOffset: Boolean)

    fun loadForge(ctx: Context): Forge {
        val p = sp(ctx)
        val d = ForgeSettings()
        val every = p.getFloat(FORGE_CHECK_EVERY, d.checkEverySec.toFloat()).toDouble()
        val mins = p.getFloat(FORGE_MAX_MINUTES, d.maxMinutes.toFloat()).toDouble()
        val moved = p.getBoolean(FORGE_SELL_AT_V30, false)
        val sellAt = forgeSellAtAfterUpgrade(if (p.contains(FORGE_SELL_AT)) p.getInt(FORGE_SELL_AT, 0) else null, moved)
        if (!moved) p.edit { putInt(FORGE_SELL_AT, sellAt).putBoolean(FORGE_SELL_AT_V30, true) }
        return Forge(
            ForgeSettings(
                sell = p.getBoolean(FORGE_SELL, d.sell),
                upgrade = p.getBoolean(FORGE_UPGRADE, d.upgrade),
                challenge = p.getBoolean(FORGE_CHALLENGE, d.challenge),
                fever = p.getBoolean(FORGE_FEVER, d.fever),
                missions = p.getBoolean(FORGE_MISSIONS, d.missions),
                requests = p.getBoolean(FORGE_REQUESTS, d.requests),
                checkEverySec = if (every >= FORGE_MIN_CHECK_EVERY) every else d.checkEverySec,
                maxMinutes = if (mins > 0) mins else 0.0,
                sellAt = sellAt,
                server = ForgeServers.normalize(p.getString(FORGE_SERVER, d.server)),
            ),
            randomDelay = p.getBoolean(FORGE_RANDOM_DELAY, false),
            randomOffset = p.getBoolean(FORGE_RANDOM_OFFSET, false),
        )
    }

    /** The Idle Forge Request day mark in the preferences (the bot reads and writes it from its thread). */
    fun forgeDayStore(ctx: Context): ForgeDayStore {
        val app = ctx.applicationContext
        return object : ForgeDayStore {
            override fun requestDay(): String? = sp(app).getString(FORGE_REQUEST_DAY, null)
            override fun setRequestDay(value: String) {
                sp(app).edit().putString(FORGE_REQUEST_DAY, value).apply()
            }
        }
    }

    /** "Sell at (items)": blank = 0, else a whole number >= 0 (digits only, fits an Int); null when invalid. */
    fun parseSellAt(text: String): Int? {
        val t = text.trim()
        if (t.isEmpty()) return 0
        if (!t.all { it in '0'..'9' }) return null
        return t.toIntOrNull()
    }

    fun saveForge(ctx: Context, f: Forge) {
        val s = f.settings
        sp(ctx).edit()
            .putBoolean(FORGE_SELL, s.sell)
            .putBoolean(FORGE_UPGRADE, s.upgrade)
            .putBoolean(FORGE_CHALLENGE, s.challenge)
            .putBoolean(FORGE_FEVER, s.fever)
            .putBoolean(FORGE_MISSIONS, s.missions)
            .putBoolean(FORGE_REQUESTS, s.requests)
            .putFloat(FORGE_CHECK_EVERY, s.checkEverySec.toFloat())
            .putFloat(FORGE_MAX_MINUTES, s.maxMinutes.toFloat())
            .putInt(FORGE_SELL_AT, s.sellAt.coerceAtLeast(0))
            .putBoolean(FORGE_SELL_AT_V30, true)
            .putString(FORGE_SERVER, ForgeServers.normalize(s.server))
            .putBoolean(FORGE_RANDOM_DELAY, f.randomDelay)
            .putBoolean(FORGE_RANDOM_OFFSET, f.randomOffset)
            .apply()
    }

    fun loadBattle(ctx: Context): BattleSettings {
        val p = sp(ctx)
        val d = BattleSettings()
        // A saved value always wins over the default (runs 1 -> 10 reaches only users who never saved); Max Leif 0 = blank =
        // unlimited, older saved values (>= 1) load unchanged.
        return BattleSettings(
            runs = p.getInt(BATTLE_RUNS, d.runs),
            story = p.getBoolean(BATTLE_STORY, d.story),
            buyLeif = p.getBoolean(BATTLE_BUY_LEIF, d.buyLeif),
            maxLeif = p.getInt(BATTLE_MAX_LEIF, d.maxLeif),
            maxMinutes = p.getInt(BATTLE_MAX_MINUTES, d.maxMinutes),
            battleMinutes = p.getInt(BATTLE_MINUTES, d.battleMinutes),
            autoOn = p.getBoolean(BATTLE_AUTO_ON, d.autoOn),
            tapDelay = p.getBoolean(BATTLE_TAP_DELAY, d.tapDelay),
            tapOffset = p.getBoolean(BATTLE_TAP_OFFSET, d.tapOffset),
        ).clamped()
    }

    fun saveBattle(ctx: Context, settings: BattleSettings) {
        val b = settings.clamped()
        sp(ctx).edit()
            .putInt(BATTLE_RUNS, b.runs)
            .putBoolean(BATTLE_STORY, b.story)
            .putBoolean(BATTLE_BUY_LEIF, b.buyLeif)
            .putInt(BATTLE_MAX_LEIF, b.maxLeif)
            .putInt(BATTLE_MAX_MINUTES, b.maxMinutes)
            .putInt(BATTLE_MINUTES, b.battleMinutes)
            .putBoolean(BATTLE_AUTO_ON, b.autoOn)
            .putBoolean(BATTLE_TAP_DELAY, b.tapDelay)
            .putBoolean(BATTLE_TAP_OFFSET, b.tapOffset)
            .apply()
    }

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
            maxMinutes = p.getInt(MAX_SHOP_MINUTES, d.limits.maxMinutes).coerceAtLeast(0),
            skystoneBudget = p.getInt(LEGACY_SKYSTONE_BUDGET, d.limits.skystoneBudget).coerceAtLeast(0),
        ).let { stored ->
            // Convert the old budget to the actual cap. Sub-refresh budgets preserve an explicit zero cap.
            if (stored.skystoneBudget >= REFRESH_COST) stored.copy(maxRefreshes = stored.refreshCap, skystoneBudget = 0)
            else stored
        }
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
            .putInt(MAX_SHOP_MINUTES, s.limits.maxMinutes)
            .putInt(LEGACY_SKYSTONE_BUDGET, s.limits.skystoneBudget)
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

    fun autoDnd(ctx: Context): Boolean = sp(ctx).getBoolean(AUTO_DND, false)

    fun setAutoDnd(ctx: Context, v: Boolean) {
        sp(ctx).edit().putBoolean(AUTO_DND, v).apply()
    }

    fun dimScreen(ctx: Context): Boolean = sp(ctx).getBoolean(DIM_SCREEN, false)

    fun setDimScreen(ctx: Context, v: Boolean) {
        sp(ctx).edit().putBoolean(DIM_SCREEN, v).apply()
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

    /** The last run text of each tool: Secret Shop keeps the old "last_run" key (no change for existing users). */
    private fun lastRunKey(tool: Tool) = if (tool == Tool.SECRET_SHOP) LAST_RUN else LAST_RUN + "_" + tool.key

    fun clearLastRun(ctx: Context, tool: Tool) {
        sp(ctx).edit().remove(lastRunKey(tool)).apply()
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

    fun lastRun(ctx: Context, tool: Tool): String? = sp(ctx).getString(lastRunKey(tool), null)

    fun setLastRun(ctx: Context, tool: Tool, text: String) {
        sp(ctx).edit().putString(lastRunKey(tool), text).apply()
    }

    fun lastRunId(ctx: Context, tool: Tool): String? = sp(ctx).getString(LAST_RUN_ID + "_" + tool.key, null)

    fun setLastRunId(ctx: Context, tool: Tool, runId: String) {
        sp(ctx).edit { putString(LAST_RUN_ID + "_" + tool.key, runId) }
    }

    private fun todayLocal(): String = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())

    fun isErrorPromptMutedToday(ctx: Context, tool: Tool, today: String = todayLocal()): Boolean =
        sp(ctx).getString(ERROR_PROMPT_MUTE_DAY + "_" + tool.key, null) == today

    fun muteErrorPromptToday(ctx: Context, tool: Tool, today: String = todayLocal()) {
        sp(ctx).edit { putString(ERROR_PROMPT_MUTE_DAY + "_" + tool.key, today) }
    }

    fun setPendingErrorReport(ctx: Context, tool: Tool, message: String) {
        sp(ctx).edit { putString(PENDING_ERROR_REPORT + "_" + tool.key, message.take(300)) }
    }

    fun takePendingErrorReport(ctx: Context, tool: Tool): String? {
        val k = PENDING_ERROR_REPORT + "_" + tool.key
        val v = sp(ctx).getString(k, null) ?: return null
        sp(ctx).edit { remove(k) }
        return v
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
