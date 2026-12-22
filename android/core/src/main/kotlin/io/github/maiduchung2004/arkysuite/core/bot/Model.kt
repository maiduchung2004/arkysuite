package io.github.maiduchung2004.arkysuite.core.bot

/** The shop items the bot can buy (e7bot.py ITEMS 128-132). Declaration order = scan order. */
enum class Item(val key: String, val displayName: String, val price: Long) {
    COVENANT("covenant", "Covenant Bookmarks", 184_000),
    MYSTIC("mystic", "Mystic Medals", 280_000),
    FRIENDSHIP("friendship", "Friendship Points", 18_000);

    companion object {
        fun ofKey(key: String): Item? = entries.firstOrNull { it.key == key }
    }
}

/** Skystone per refresh (e7bot.py REFRESH_COST). */
const val REFRESH_COST = 3

/** Limits of one run; 0 = no limit (e7bot.py Limits 401-408 + the Android Skystone budget). */
data class Limits(
    val maxCovenant: Int = 0,
    val maxMystic: Int = 0,
    val maxFriendship: Int = 0,
    val maxRefreshes: Int = 0,
    val skystoneBudget: Int = 0,
    val maxMinutes: Int = 0,
) {
    /** True when at least one refresh cap is set (a budget below 3 Skystone is a cap of 0 refreshes). */
    val hasRefreshLimit: Boolean get() = maxRefreshes > 0 || skystoneBudget > 0

    /** Min of the non-zero caps among maxRefreshes and skystoneBudget / 3; 0 if both are 0.
     *  Use [hasRefreshLimit] to tell "no limit" from "budget too small for one refresh". */
    val refreshCap: Int
        get() {
            val caps = buildList {
                if (maxRefreshes > 0) add(maxRefreshes)
                if (skystoneBudget > 0) add(skystoneBudget / REFRESH_COST)
            }
            return caps.minOrNull() ?: 0
        }

    /** Per-item buy cap, 0 = no limit. */
    fun maxFor(item: Item): Int = when (item) {
        Item.COVENANT -> maxCovenant
        Item.MYSTIC -> maxMystic
        Item.FRIENDSHIP -> maxFriendship
    }
}

/** Exact names or globs with '*'. Default follows the PC rule (adb_game.GAME_PACKAGE = 'epic7', a substring)
 *  plus the Korean publisher prefix. */
val DEFAULT_GAME_PACKAGES: List<String> = listOf("*epic7*", "com.smilegate.epicseven*")

/** Persisted by :app in SharedPreferences "settings" with exactly these English keys (snake_case in prefs). */
data class Settings(
    val targets: Set<Item> = Item.entries.toSet(),                 // "target_covenant", "target_mystic", "target_friendship"
    val limits: Limits = Limits(maxRefreshes = 50),                // "max_covenant" ... "max_refreshes", "skystone_budget", "max_shop_minutes"
    val language: String = "system",                               // "language": "system" | "en" | "vi"
    val theme: String = "system",                                  // "theme": "system" | "light" | "dark"
    val soundEnabled: Boolean = true,                              // "sound_enabled"
    val checkUpdates: Boolean = true,                              // "check_updates"
    val randomDelay: Boolean = false,                              // "random_delay" (default off = fastest safe)
    val randomOffset: Boolean = false,                             // "random_offset" (default off = button center)
    val gamePackages: List<String> = DEFAULT_GAME_PACKAGES,       // "game_packages": newline-separated
    val riskAcceptedVersion: Int = 0,                              // "risk_accepted_version" (current = 1)
    val panelX: Int = -1, val panelY: Int = -1,                    // "panel_x", "panel_y" (device px)
) {
    companion object {
        const val RISK_VERSION = 1
    }
}

/** Foreground-package matching for the [ForegroundGate] (SPEC 5.2): exact names or globs where '*' matches any
 *  run of characters (also empty). Case-sensitive. Blank patterns are ignored. */
object GamePackages {
    fun matches(pkg: String?, patterns: List<String>): Boolean {
        if (pkg.isNullOrEmpty()) return false
        return patterns.any { p -> val t = p.trim(); t.isNotEmpty() && glob(pkg, t) }
    }

    /** Parse the newline-separated prefs value. */
    fun parse(text: String): List<String> = text.lines().map { it.trim() }.filter { it.isNotEmpty() }

    private fun glob(s: String, p: String): Boolean {
        // iterative wildcard match, '*' only
        var si = 0; var pi = 0; var star = -1; var mark = 0
        while (si < s.length) {
            if (pi < p.length && p[pi] != '*' && p[pi] == s[si]) { si++; pi++ }
            else if (pi < p.length && p[pi] == '*') { star = pi++; mark = si }
            else if (star >= 0) { pi = star + 1; si = ++mark }
            else return false
        }
        while (pi < p.length && p[pi] == '*') pi++
        return pi == p.length
    }
}

/** Run statistics (e7bot Stats 411-441). Written by the bot thread, read by the UI through [snapshot].
 *  Times use the [Clock.nowMs] timebase. */
class Stats {
    @Volatile var refreshes = 0
    @Volatile var skystoneSpent = 0
    @Volatile var goldSpent = 0L
    val bought: MutableMap<Item, Int> = java.util.Collections.synchronizedMap(
        linkedMapOf(Item.COVENANT to 0, Item.MYSTIC to 0, Item.FRIENDSHIP to 0))
    @Volatile var gold: Long? = null
    @Volatile var skystone: Long? = null
    /** Actions confirmed in the game (confirm tap delivered) but not balance-proved; the run stopped. */
    @Volatile var unverified = 0
    @Volatile var startMs = 0L
    @Volatile var endMs: Long? = null
    /** null, or "touch" while the bot waits for the user to stop touching the screen. */
    @Volatile var status: String? = null

    fun elapsedMs(clock: Clock): Long = maxOf(0L, (endMs ?: clock.nowMs()) - startMs)

    fun snapshot(): Stats {
        val s = Stats()
        s.refreshes = refreshes; s.skystoneSpent = skystoneSpent; s.goldSpent = goldSpent
        synchronized(bought) { s.bought.putAll(bought) }
        s.gold = gold; s.skystone = skystone; s.unverified = unverified
        s.startMs = startMs; s.endMs = endMs; s.status = status
        return s
    }

    override fun toString(): String =
        "Stats(refreshes=$refreshes, skystoneSpent=$skystoneSpent, goldSpent=$goldSpent, bought=$bought, " +
            "gold=$gold, skystone=$skystone, unverified=$unverified, status=$status)"
}

/** e7bot.run_estimate: (fraction done 0..1, ms left, expected total refreshes); unknown parts are null.
 *  Uses the cap reached first: [Limits.refreshCap], the Skystone on hand or [Limits.maxMinutes]. The time cap uses
 *  the clock of ShopBot.timeUp ([Stats.elapsedMs]): the fraction is the larger of the refresh and time fractions,
 *  the time left the smaller; with only the time cap both come from time alone (total stays null). */
object RunEstimate {
    fun of(s: Stats, l: Limits, clock: Clock): Triple<Double?, Long?, Int?> {
        val caps = mutableListOf<Int>()
        if (l.hasRefreshLimit) caps.add(l.refreshCap)
        val sky = s.skystone
        if (sky != null) caps.add(s.refreshes + (sky / REFRESH_COST).toInt())
        val total = caps.minOrNull()?.let { maxOf(it, s.refreshes) }
        val elapsed = s.elapsedMs(clock)
        var fraction: Double? = null
        var eta: Long? = null
        if (total != null) {
            fraction = if (total > 0) s.refreshes.toDouble() / total else 1.0
            if (s.refreshes > 0) eta = (total - s.refreshes).toLong() * elapsed / s.refreshes
        }
        if (l.maxMinutes > 0) {
            val limit = l.maxMinutes * 60_000L
            fraction = minOf(1.0, maxOf(fraction ?: 0.0, elapsed.toDouble() / limit))
            val left = maxOf(0L, limit - elapsed)
            eta = if (eta == null) left else minOf(eta, left)
        }
        return Triple(fraction, eta, total)
    }
}

enum class StopReason(val key: String, val isError: Boolean) {
    SHOP_TIME_UP("stop_shop_time_up", false),
    USER("stop_user", false), MAX_REFRESHES("stop_max_refreshes", false), SKYSTONE_SHORT("stop_sky_short", false),
    ALL_BOUGHT("stop_all_bought", false), GOLD_SHORT("buy_gold_short", false),
    NO_TARGETS("err_no_targets", true), NOT_SHOP("err_not_shop", true),
    SCROLL_TOP("err_scroll_top", true), SCROLL_BOTTOM("err_scroll_bottom", true),
    NO_BUY_POPUP("err_no_buy_popup", true), WRONG_ITEM("err_wrong_item", true), WRONG_ITEM_OPEN("err_wrong_item_open", true),
    BUY_POPUP_STUCK("err_buy_popup_stuck", true), BUY_UNVERIFIED("err_buy_unverified", true),
    NO_REFRESH_POPUP("err_no_refresh_popup", true), REFRESH_POPUP_STUCK("err_refresh_popup_stuck", true),
    REFRESH_UNVERIFIED("err_refresh_unverified", true), CONNECTION("err_connection", true),
    RESOURCE_LOW("err_resource_low", true), SCREEN_CHANGED("err_screen_changed", true),
    NO_CAPTURE("err_no_capture", true), CAPTURE_STOPPED("err_capture_stopped", true),
    A11Y_DISCONNECTED("err_a11y_disconnected", true),
    GAME_NOT_ON_TOP("err_game_not_on_top", true), GAME_NO_SIGNAL("err_game_no_signal", true),
    TOUCH_BUSY("err_touch", true),
    TAP_FAILED("err_tap_failed", true), UNCERTAIN_BUY("err_uncertain_buy", true),
    UNCERTAIN_REFRESH("err_uncertain_refresh", true), UNREADABLE_BALANCE("err_unreadable_balance", true),
    TOO_SMALL("err_too_small", true), UNSUPPORTED_SCREEN("err_unsupported_screen", true),
    SCREEN_OFF("err_screen_off", true),
    UNEXPECTED("err_unexpected", true),

    // Idle Forge (IdleForgeBot). Arguments are listed in IdleForgeBot's class doc; an argument starting with '@' is
    // the name of another string resource that :app resolves (screen, button, no-tap area and job names).
    FORGE_TIME_UP("stop_forge_time_up", false), FORGE_NOT_FORGE("err_forge_not_forge", true),
    FORGE_SCREEN_CHANGED("err_forge_screen_changed", true), FORGE_FORBIDDEN_TAP("err_forge_forbidden_tap", true),
    FORGE_UNEXPECTED("err_forge_unexpected", true), FORGE_NO_EFFECT("err_forge_no_effect", true),
    FORGE_FEVER_NO_EFFECT("err_forge_fever_no_effect", true),
    FORGE_FEVER_IGNORED_TIRED("err_forge_fever_ignored_tired", true), FORGE_POPUP_STUCK("err_forge_popup_stuck", true),
    FORGE_SELL_FAILED("err_forge_sell_failed", true), FORGE_SELL_NOT_LESS("err_forge_sell_not_less", true),
    FORGE_UPGRADE_NO_CHANGE("err_forge_upgrade_no_change", true),
    FORGE_CONNECTION("err_forge_connection", true), FORGE_UNKNOWN_POPUP("err_forge_unknown_popup", true),
    FORGE_UNKNOWN_SCREEN("err_forge_unknown_screen", true), FORGE_CHALLENGE_STUCK("err_forge_challenge_stuck", true),
    FORGE_CHALLENGE_LOST_STREAK("err_forge_challenge_lost_streak", true),

    // Auto Repeat Battle (BattleBot).
    BATTLE_DONE("stop_battle_done", false), BATTLE_ENERGY("stop_battle_energy", false),
    BATTLE_FAILED("err_battle_failed", true), BATTLE_TIMEOUT("err_battle_timeout", true),
    BATTLE_UNKNOWN("err_battle_unknown", true), BATTLE_AUTO("err_battle_auto", true),
}

/** A stop with a reason. [args] are pre-formatted strings for the string resource named [StopReason.key]
 *  (positional %1$s ...). [diagPath] = the diagnostic frame saved for it, if any. */
class BotError(val reason: StopReason, val args: List<String> = emptyList(), val diagPath: String? = null) :
    Exception("${reason.key} $args")

/** The user pressed Stop (not an error). */
class StopRequested : Exception("stop requested")

enum class TapResult { COMPLETED, CANCELLED, NOT_SENT }
// COMPLETED: onCompleted fired. CANCELLED: onCancelled (may or may not have reached the game).
// NOT_SENT: service not connected / dispatchGesture returned false / gate closed: certainly not delivered.
