package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.SharedPreferences
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.content.edit
import androidx.core.os.LocaleListCompat
import io.github.maiduchung2004.arkysuite.core.battle.BattleSettings
import io.github.maiduchung2004.arkysuite.core.battle.clamped
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Settings
import io.github.maiduchung2004.arkysuite.core.bot.SettingsMigration
import io.github.maiduchung2004.arkysuite.core.bot.ToolRules
import io.github.maiduchung2004.arkysuite.core.feedback.RunEnd
import io.github.maiduchung2004.arkysuite.core.feedback.StartFailure
import io.github.maiduchung2004.arkysuite.core.forge.ForgeDayStore
import io.github.maiduchung2004.arkysuite.core.forge.ForgeServers
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.forgeSellAtAfterUpgrade
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthSettings
import io.github.maiduchung2004.arkysuite.core.labyrinth.clamped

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
    const val UPDATE_TAG = "update_tag"
    const val UPDATE_URL = "update_url"
    private const val NOTICES = "notices"
    private const val NOTICES_TRIED_AT = "notices_tried_at"
    private const val NOTICES_HIDDEN = "notices_hidden"
    const val GAME_PACKAGES = "game_packages"
    const val LAST_GAME_PACKAGE = "last_game_package"
    const val RISK_ACCEPTED_VERSION = "risk_accepted_version"
    const val PANEL_X = "panel_x"
    const val PANEL_Y = "panel_y"

    const val NO_LIMIT_CONFIRMED = "no_limit_confirmed"
    const val LAST_RUN = "last_run"
    const val LAST_RUN_ID = "last_run_id"
    private const val LAST_ERROR_STOP = "last_error_stop"
    private const val LAST_NUMBER_ERRORS = "last_number_errors"
    private const val LAST_START_FAILURE = "last_start_failure"
    private const val DIAG_DELETED_AT = "diag_deleted_at"
    private const val A11Y_LOST_AT = "a11y_lost_at"
    private const val A11Y_LOST_BY = "a11y_lost_by"
    const val NOTIF_ASKED = "notif_asked"
    const val A11Y_GUIDE_TRIED = "a11y_guide_tried"
    const val A11Y_GUIDE_UNBLOCKED = "a11y_guide_unblocked"
    const val ERROR_PROMPT_MUTE_DAY = "error_prompt_mute_day"
    const val PENDING_ERROR_REPORT = "pending_error_report"
    private const val PENDING_IS_ABOUT_NUMBERS = "pending_error_is_about_numbers"
    const val DEBUG_TEST_PACKAGES = "debug_test_packages"

    const val DEBUG_GAME_PACKAGE = "io.github.maiduchung2004.arkysuite.debug"

    const val TOOL = "tool"

    const val FORGE_SELL = "forge_sell"
    const val FORGE_UPGRADE = "forge_upgrade"
    const val FORGE_CHALLENGE = "forge_challenge"
    const val FORGE_FEVER = "forge_fever"
    const val FORGE_MISSIONS = "forge_missions"
    const val FORGE_REQUESTS = "forge_requests"
    const val FORGE_CHECK_EVERY = "forge_check_every"
    const val FORGE_MAX_MINUTES = "forge_max_minutes"
    const val FORGE_SELL_AT = "forge_sell_at"
    const val FORGE_SELL_AT_V30 = "forge_sell_at_v30"
    const val FORGE_RANDOM_DELAY = "forge_random_delay"
    const val FORGE_RANDOM_OFFSET = "forge_random_offset"
    const val FORGE_SERVER = "forge_server"
    const val FORGE_REQUEST_DAY = "forge_request_day"

    const val FORGE_MIN_CHECK_EVERY = 3.0

    const val BATTLE_RUNS = "battle_runs"
    const val BATTLE_STORY = "battle_story"
    const val BATTLE_BUY_LEIF = "battle_buy_leif"
    const val BATTLE_MAX_LEIF = "battle_max_leif"
    const val BATTLE_MAX_MINUTES = "battle_max_minutes"
    const val BATTLE_MINUTES = "battle_minutes"
    const val BATTLE_AUTO_ON = "battle_auto_on"
    const val BATTLE_TAP_DELAY = "battle_tap_delay"
    const val BATTLE_TAP_OFFSET = "battle_tap_offset"

    const val LABY_CAMP = "laby_camp"
    const val LABY_CAMP_MORALE = "laby_camp_morale"
    const val LABY_BATTLE_MINUTES = "laby_battle_minutes"
    const val LABY_TAP_DELAY = "laby_tap_delay"
    const val LABY_TAP_OFFSET = "laby_tap_offset"

    fun lastGamePackage(ctx: Context): String? = sp(ctx).getString(LAST_GAME_PACKAGE, null)

    fun setLastGamePackage(ctx: Context, pkg: String) {
        sp(ctx).edit { putString(LAST_GAME_PACKAGE, pkg) }
    }

    fun sp(ctx: Context): SharedPreferences = ctx.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun tool(ctx: Context): Tool =
        ToolRules.openTool(Tool.of(sp(ctx).getString(TOOL, null)), Tool.shown, Tool.SECRET_SHOP)

    fun setTool(ctx: Context, t: Tool) {
        sp(ctx).edit { putString(TOOL, t.key) }
    }

    data class Forge(val settings: ForgeSettings, val randomDelay: Boolean, val randomOffset: Boolean)

    fun loadForge(ctx: Context): Forge {
        val p = sp(ctx)
        val d = ForgeSettings()
        val rawEvery = p.getFloat(FORGE_CHECK_EVERY, d.checkEverySec.toFloat()).toDouble()
        val rawMins = p.getFloat(FORGE_MAX_MINUTES, d.maxMinutes.toFloat()).toDouble()
        val (every, mins) = SettingsMigration.normalizeForgeTiming(rawEvery, d.checkEverySec, rawMins, FORGE_MIN_CHECK_EVERY)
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
                checkEverySec = every,
                maxMinutes = mins,
                sellAt = sellAt,
                server = ForgeServers.normalize(p.getString(FORGE_SERVER, d.server)),
            ),
            randomDelay = p.getBoolean(FORGE_RANDOM_DELAY, false),
            randomOffset = p.getBoolean(FORGE_RANDOM_OFFSET, false),
        )
    }

    fun forgeDayStore(ctx: Context): ForgeDayStore {
        val app = ctx.applicationContext
        return object : ForgeDayStore {
            override fun requestDay(): String? = sp(app).getString(FORGE_REQUEST_DAY, null)
            override fun setRequestDay(value: String) {
                sp(app).edit { putString(FORGE_REQUEST_DAY, value) }
            }
        }
    }

    fun parseSellAt(text: String): Int? = SettingsMigration.parseSellAt(text)

    fun saveForge(ctx: Context, f: Forge) {
        val s = f.settings
        sp(ctx).edit {
            putBoolean(FORGE_SELL, s.sell)
            putBoolean(FORGE_UPGRADE, s.upgrade)
            putBoolean(FORGE_CHALLENGE, s.challenge)
            putBoolean(FORGE_FEVER, s.fever)
            putBoolean(FORGE_MISSIONS, s.missions)
            putBoolean(FORGE_REQUESTS, s.requests)
            putFloat(FORGE_CHECK_EVERY, s.checkEverySec.toFloat())
            putFloat(FORGE_MAX_MINUTES, s.maxMinutes.toFloat())
            putInt(FORGE_SELL_AT, s.sellAt.coerceAtLeast(0))
            putBoolean(FORGE_SELL_AT_V30, true)
            putString(FORGE_SERVER, ForgeServers.normalize(s.server))
            putBoolean(FORGE_RANDOM_DELAY, f.randomDelay)
            putBoolean(FORGE_RANDOM_OFFSET, f.randomOffset)
        }
    }

    fun loadBattle(ctx: Context): BattleSettings {
        val p = sp(ctx)
        val d = BattleSettings()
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
        sp(ctx).edit {
            putInt(BATTLE_RUNS, b.runs)
            putBoolean(BATTLE_STORY, b.story)
            putBoolean(BATTLE_BUY_LEIF, b.buyLeif)
            putInt(BATTLE_MAX_LEIF, b.maxLeif)
            putInt(BATTLE_MAX_MINUTES, b.maxMinutes)
            putInt(BATTLE_MINUTES, b.battleMinutes)
            putBoolean(BATTLE_AUTO_ON, b.autoOn)
            putBoolean(BATTLE_TAP_DELAY, b.tapDelay)
            putBoolean(BATTLE_TAP_OFFSET, b.tapOffset)
        }
    }

    fun loadLabyrinth(ctx: Context): LabyrinthSettings {
        val p = sp(ctx)
        val d = LabyrinthSettings()
        return LabyrinthSettings(
            camp = p.getBoolean(LABY_CAMP, d.camp),
            campMorale = p.getInt(LABY_CAMP_MORALE, d.campMorale),
            battleMinutes = p.getInt(LABY_BATTLE_MINUTES, d.battleMinutes),
            tapDelay = p.getBoolean(LABY_TAP_DELAY, d.tapDelay),
            tapOffset = p.getBoolean(LABY_TAP_OFFSET, d.tapOffset),
        ).clamped()
    }

    fun saveLabyrinth(ctx: Context, settings: LabyrinthSettings) {
        val l = settings.clamped()
        sp(ctx).edit {
            putBoolean(LABY_CAMP, l.camp)
            putInt(LABY_CAMP_MORALE, l.campMorale)
            putInt(LABY_BATTLE_MINUTES, l.battleMinutes)
            putBoolean(LABY_TAP_DELAY, l.tapDelay)
            putBoolean(LABY_TAP_OFFSET, l.tapOffset)
        }
    }

    fun load(ctx: Context): Settings {
        val p = sp(ctx)
        val d = Settings()
        val targets = buildSet {
            if (p.getBoolean(TARGET_COVENANT, Item.COVENANT in d.targets)) add(Item.COVENANT)
            if (p.getBoolean(TARGET_MYSTIC, Item.MYSTIC in d.targets)) add(Item.MYSTIC)
            if (p.getBoolean(TARGET_FRIENDSHIP, Item.FRIENDSHIP in d.targets)) add(Item.FRIENDSHIP)
        }
        val limits = SettingsMigration.migrateShopLimits(
            maxCovenant = p.getInt(MAX_COVENANT, d.limits.maxCovenant),
            maxMystic = p.getInt(MAX_MYSTIC, d.limits.maxMystic),
            maxFriendship = p.getInt(MAX_FRIENDSHIP, d.limits.maxFriendship),
            maxRefreshes = p.getInt(MAX_REFRESHES, d.limits.maxRefreshes),
            maxMinutes = p.getInt(MAX_SHOP_MINUTES, d.limits.maxMinutes),
            legacySkystoneBudget = p.getInt(LEGACY_SKYSTONE_BUDGET, d.limits.skystoneBudget),
        )
        val packages = SettingsMigration.resolveGamePackages(p.getString(GAME_PACKAGES, null), d.gamePackages)
        return Settings(
            targets = targets,
            limits = limits,
            language = p.getString(LANGUAGE, d.language) ?: d.language,
            theme = p.getString(THEME, d.theme) ?: d.theme,
            soundEnabled = p.getBoolean(SOUND_ENABLED, d.soundEnabled),
            checkUpdates = p.getBoolean(CHECK_UPDATES, d.checkUpdates),
            randomDelay = p.getBoolean(RANDOM_DELAY, d.randomDelay),
            randomOffset = p.getBoolean(RANDOM_OFFSET, d.randomOffset),
            gamePackages = packages,
            riskAcceptedVersion = p.getInt(RISK_ACCEPTED_VERSION, 0),
            panelX = p.getInt(PANEL_X, -1),
            panelY = p.getInt(PANEL_Y, -1),
        )
    }

    fun save(ctx: Context, s: Settings) {
        sp(ctx).edit {
            putBoolean(TARGET_COVENANT, Item.COVENANT in s.targets)
            putBoolean(TARGET_MYSTIC, Item.MYSTIC in s.targets)
            putBoolean(TARGET_FRIENDSHIP, Item.FRIENDSHIP in s.targets)
            putInt(MAX_COVENANT, s.limits.maxCovenant)
            putInt(MAX_MYSTIC, s.limits.maxMystic)
            putInt(MAX_FRIENDSHIP, s.limits.maxFriendship)
            putInt(MAX_REFRESHES, s.limits.maxRefreshes)
            putInt(MAX_SHOP_MINUTES, s.limits.maxMinutes)
            putInt(LEGACY_SKYSTONE_BUDGET, s.limits.skystoneBudget)
            putString(LANGUAGE, s.language)
            putString(THEME, s.theme)
            putBoolean(SOUND_ENABLED, s.soundEnabled)
            putBoolean(CHECK_UPDATES, s.checkUpdates)
            putBoolean(RANDOM_DELAY, s.randomDelay)
            putBoolean(RANDOM_OFFSET, s.randomOffset)
            putString(GAME_PACKAGES, s.gamePackages.joinToString("\n"))
        }
        A11yForegroundGate.reload(ctx)
    }

    fun setTheme(ctx: Context, theme: String) {
        sp(ctx).edit { putString(THEME, theme) }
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

    fun applyLanguage(lang: String) {
        AppCompatDelegate.setApplicationLocales(
            if (lang == "system") LocaleListCompat.getEmptyLocaleList() else LocaleListCompat.forLanguageTags(lang))
    }

    fun setSoundEnabled(ctx: Context, v: Boolean) {
        sp(ctx).edit { putBoolean(SOUND_ENABLED, v) }
    }

    fun setCheckUpdates(ctx: Context, v: Boolean) {
        sp(ctx).edit { putBoolean(CHECK_UPDATES, v) }
    }

    fun autoDnd(ctx: Context): Boolean = sp(ctx).getBoolean(AUTO_DND, false)

    fun setAutoDnd(ctx: Context, v: Boolean) {
        sp(ctx).edit { putBoolean(AUTO_DND, v) }
    }

    fun dimScreen(ctx: Context): Boolean = sp(ctx).getBoolean(DIM_SCREEN, false)

    fun setDimScreen(ctx: Context, v: Boolean) {
        sp(ctx).edit { putBoolean(DIM_SCREEN, v) }
    }

    fun setLanguage(ctx: Context, lang: String) {
        sp(ctx).edit { putString(LANGUAGE, lang) }
        applyLanguage(lang)
    }

    fun lastUpdateCheck(ctx: Context): Long = sp(ctx).getLong(LAST_UPDATE_CHECK, 0L)

    fun setLastUpdateCheck(ctx: Context, ms: Long) {
        sp(ctx).edit { putLong(LAST_UPDATE_CHECK, ms) }
    }

    fun foundUpdate(ctx: Context): Pair<String, String?>? {
        val p = sp(ctx)
        val tag = p.getString(UPDATE_TAG, null) ?: return null
        return tag to p.getString(UPDATE_URL, null)
    }

    fun setFoundUpdate(ctx: Context, tag: String?, url: String?) {
        sp(ctx).edit {
            if (tag == null) remove(UPDATE_TAG).remove(UPDATE_URL) else putString(UPDATE_TAG, tag).putString(UPDATE_URL, url)
        }
    }

    fun notices(ctx: Context): String? = sp(ctx).getString(NOTICES, null)

    fun hiddenNotices(ctx: Context): Set<String> = sp(ctx).getStringSet(NOTICES_HIDDEN, null)?.toSet().orEmpty()

    fun saveNotices(ctx: Context, json: String, hidden: Set<String>) {
        sp(ctx).edit { putString(NOTICES, json).putStringSet(NOTICES_HIDDEN, hidden) }
    }

    fun hideNotice(ctx: Context, key: String) {
        sp(ctx).edit { putStringSet(NOTICES_HIDDEN, hiddenNotices(ctx) + key) }
    }

    fun noticesTriedAt(ctx: Context): Long = sp(ctx).getLong(NOTICES_TRIED_AT, 0L)

    fun setNoticesTriedAt(ctx: Context, ms: Long) {
        sp(ctx).edit { putLong(NOTICES_TRIED_AT, ms) }
    }

    private fun lastRunKey(tool: Tool) = if (tool == Tool.SECRET_SHOP) LAST_RUN else LAST_RUN + "_" + tool.key

    fun clearLastRun(ctx: Context, tool: Tool) {
        sp(ctx).edit { remove(lastRunKey(tool)) }
    }

    fun riskAccepted(ctx: Context): Boolean = sp(ctx).getInt(RISK_ACCEPTED_VERSION, 0) >= Settings.RISK_VERSION

    fun acceptRisk(ctx: Context) {
        sp(ctx).edit { putInt(RISK_ACCEPTED_VERSION, Settings.RISK_VERSION) }
    }

    fun savePanelPos(ctx: Context, x: Int, y: Int) {
        sp(ctx).edit { putInt(PANEL_X, x).putInt(PANEL_Y, y) }
    }

    fun noLimitConfirmed(ctx: Context): Boolean = sp(ctx).getBoolean(NO_LIMIT_CONFIRMED, false)

    fun setNoLimitConfirmed(ctx: Context, v: Boolean) {
        sp(ctx).edit { putBoolean(NO_LIMIT_CONFIRMED, v) }
    }

    fun lastRun(ctx: Context, tool: Tool): String? = sp(ctx).getString(lastRunKey(tool), null)

    fun setLastRun(ctx: Context, tool: Tool, text: String) {
        sp(ctx).edit { putString(lastRunKey(tool), text) }
    }

    fun lastRunId(ctx: Context, tool: Tool): String? = sp(ctx).getString(LAST_RUN_ID + "_" + tool.key, null)

    fun setLastRunId(ctx: Context, tool: Tool, runId: String) {
        sp(ctx).edit { putString(LAST_RUN_ID + "_" + tool.key, runId) }
    }

    fun lastErrorStop(ctx: Context, tool: Tool): RunEnd? =
        RunEnd.fromText(sp(ctx).getString(LAST_ERROR_STOP + "_" + tool.key, null))

    fun setLastErrorStop(ctx: Context, tool: Tool, end: RunEnd) {
        sp(ctx).edit { putString(LAST_ERROR_STOP + "_" + tool.key, end.toText()) }
    }

    fun lastNumberErrors(ctx: Context, tool: Tool): RunEnd? =
        RunEnd.fromText(sp(ctx).getString(LAST_NUMBER_ERRORS + "_" + tool.key, null))

    fun setLastNumberErrors(ctx: Context, tool: Tool, end: RunEnd) {
        sp(ctx).edit { putString(LAST_NUMBER_ERRORS + "_" + tool.key, end.toText()) }
    }

    fun lastStartFailure(ctx: Context): StartFailure? = StartFailure.fromText(sp(ctx).getString(LAST_START_FAILURE, null))

    fun setLastStartFailure(ctx: Context, failure: StartFailure) {
        sp(ctx).edit { putString(LAST_START_FAILURE, failure.toText()) }
    }

    fun diagnosticsDeletedAt(ctx: Context): Long = sp(ctx).getLong(DIAG_DELETED_AT, 0L)

    fun setDiagnosticsDeletedAt(ctx: Context, ms: Long) {
        sp(ctx).edit { putLong(DIAG_DELETED_AT, ms).remove(LAST_START_FAILURE) }
    }

    fun accessibilityLost(ctx: Context): Pair<Long, String?> =
        sp(ctx).let { it.getLong(A11Y_LOST_AT, 0L) to it.getString(A11Y_LOST_BY, null) }

    fun setAccessibilityLost(ctx: Context, ms: Long, by: String) {
        sp(ctx).edit(commit = true) { putLong(A11Y_LOST_AT, ms).putString(A11Y_LOST_BY, by) }
    }

    private fun todayLocal(): String = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date())

    fun isErrorPromptMutedToday(ctx: Context, tool: Tool, today: String = todayLocal()): Boolean =
        sp(ctx).getString(ERROR_PROMPT_MUTE_DAY + "_" + tool.key, null) == today

    fun muteErrorPromptToday(ctx: Context, tool: Tool, today: String = todayLocal()) {
        sp(ctx).edit { putString(ERROR_PROMPT_MUTE_DAY + "_" + tool.key, today) }
    }

    fun setPendingErrorReport(ctx: Context, tool: Tool, message: String, aboutNumbers: Boolean = false) {
        sp(ctx).edit {
            putString(PENDING_ERROR_REPORT + "_" + tool.key, message.take(300))
            putBoolean(PENDING_IS_ABOUT_NUMBERS + "_" + tool.key, aboutNumbers)
        }
    }

    fun dropPendingNumberErrors(ctx: Context, tool: Tool) {
        if (sp(ctx).getBoolean(PENDING_IS_ABOUT_NUMBERS + "_" + tool.key, false)) takePendingErrorReport(ctx, tool)
    }

    fun takePendingErrorReport(ctx: Context, tool: Tool): String? {
        val k = PENDING_ERROR_REPORT + "_" + tool.key
        val v = sp(ctx).getString(k, null) ?: return null
        sp(ctx).edit { remove(k).remove(PENDING_IS_ABOUT_NUMBERS + "_" + tool.key) }
        return v
    }

    fun debugTestPackages(ctx: Context): List<String> {
        if (!BuildConfig.DEBUG) return emptyList()
        return io.github.maiduchung2004.arkysuite.core.bot.GamePackages.parse(sp(ctx).getString(DEBUG_TEST_PACKAGES, "") ?: "")
    }

    fun addDebugTestPackage(ctx: Context, pkg: String) {
        if (!BuildConfig.DEBUG || pkg.isBlank()) return
        val now = debugTestPackages(ctx).toMutableList()
        if (pkg.trim() !in now) now.add(pkg.trim())
        sp(ctx).edit { putString(DEBUG_TEST_PACKAGES, now.joinToString("\n")) }
        A11yForegroundGate.reload(ctx)
    }

    private const val NICKNAME = "nickname"
    private const val EMAIL = "email"

    fun nickname(ctx: Context): String = sp(ctx).getString(NICKNAME, "") ?: ""

    fun setNickname(ctx: Context, value: String) {
        val clean = io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.cleanNickname(value)
        sp(ctx).edit { if (clean.isEmpty()) remove(NICKNAME) else putString(NICKNAME, clean) }
    }

    fun email(ctx: Context): String = sp(ctx).getString(EMAIL, "") ?: ""

    fun setEmail(ctx: Context, value: String) {
        val clean = io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.cleanEmail(value)
        sp(ctx).edit { if (clean.isEmpty()) remove(EMAIL) else putString(EMAIL, clean) }
    }
}
