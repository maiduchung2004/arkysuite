package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.Clock

/**
 * Idle Forge job switches and timing (forge.py Settings; random tap delay / offset are IdleForgeBot constructor
 * arguments like ShopBot's). Defaults = PC defaults.
 */
data class ForgeSettings(
    val sell: Boolean = true,               // Sell items (when the storage is full, or holds sellAt items)
    val upgrade: Boolean = true,            // Buy upgrades until none are left
    val challenge: Boolean = true,          // Press Challenge when all 4 conditions are met
    val fever: Boolean = true,              // Press FEVER at 100%
    val missions: Boolean = true,           // Claim Mission rewards
    val requests: Boolean = true,           // Claim the finished Requests (Daily Delivery)
    val checkEverySec: Double = 5.0,        // With nothing to do, check again every N seconds ("Check every")
    val maxMinutes: Double = 0.0,           // Stop after N minutes (0 = no limit); waiting time is not counted
    val sellAt: Int = 30,                   // Sell at N items too (storage line "N/cap"); default 30, 0 = only when "Full" shows
    val server: String = ForgeServers.DEFAULT,  // Game server: its daily reset starts the Requests again (ForgeServers)
)

/**
 * Sell at after the one-time move to the default 30 (SPEC.md 6.8 `forge_sell_at`; forge.py Settings.load does the same
 * with `sell_at_default30`). Up to 1.8 the default was 0 ("Full" only), so a saved 0 or no value at all was not surely
 * the user's choice. [stored]: the saved value, null when none; [moved]: the `forge_sell_at_v30` marker. When [moved]
 * is false, Prefs saves the result together with the marker, so a 0 the user sets afterwards stays.
 */
fun forgeSellAtAfterUpgrade(stored: Int?, moved: Boolean): Int = when {
    stored == null -> ForgeSettings().sellAt
    moved || stored > 0 -> stored.coerceAtLeast(0)
    else -> ForgeSettings().sellAt
}

/** Run counters (forge.py ForgeBot fields). Written by the bot thread, read by the UI through [snapshot].
 *  Times use the [Clock.nowMs] timebase. */
class ForgeStats {
    @Volatile var sold = 0                 // times the storage was sold
    @Volatile var upgrades = 0             // upgrades bought
    @Volatile var fevers = 0
    @Volatile var challenges = 0           // Challenges won
    @Volatile var challengeFails = 0
    @Volatile var missions = 0             // Mission rewards claimed
    @Volatile var requests = 0             // finished Requests claimed (one per claim tap, which claims them all)
    @Volatile var popupsClosed = 0
    @Volatile var startMs = 0L
    @Volatile var endMs: Long? = null
    /** Time spent waiting for the game to come back to the front (not counted in [elapsedMs] / max minutes). */
    @Volatile var waitedMs = 0L
    /** Start of the current wait for the game, or null. */
    @Volatile var waitingSinceMs: Long? = null
    /** null; "touch" while waiting for the user to stop touching; "game" while the game is not in front. */
    @Volatile var status: String? = null
    /** [ForgeScreen.id] of the last frame looked at ("unknown" = not recognised), null before the first one. */
    @Volatile var screen: String? = null

    /** Running time without the waits for the game. */
    fun elapsedMs(clock: Clock): Long {
        val end = endMs ?: clock.nowMs()
        val waiting = waitingSinceMs?.let { maxOf(0L, end - it) } ?: 0L
        return maxOf(0L, end - startMs - waitedMs - waiting)
    }

    fun snapshot(): ForgeStats {
        val s = ForgeStats()
        s.sold = sold; s.upgrades = upgrades; s.fevers = fevers; s.challenges = challenges
        s.challengeFails = challengeFails; s.missions = missions; s.requests = requests; s.popupsClosed = popupsClosed
        s.startMs = startMs; s.endMs = endMs; s.waitedMs = waitedMs; s.waitingSinceMs = waitingSinceMs
        s.status = status; s.screen = screen
        return s
    }

    override fun toString(): String =
        "ForgeStats(sold=$sold, upgrades=$upgrades, fevers=$fevers, challenges=$challenges, " +
            "challengeFails=$challengeFails, missions=$missions, requests=$requests, popupsClosed=$popupsClosed, status=$status, screen=$screen)"
}
