package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.Clock

data class ForgeSettings(
    val sell: Boolean = true,
    val upgrade: Boolean = true,
    val challenge: Boolean = true,
    val fever: Boolean = true,
    val missions: Boolean = true,
    val requests: Boolean = true,
    val checkEverySec: Double = 5.0,
    val maxMinutes: Double = 0.0,
    val sellAt: Int = 30,
    val server: String = ForgeServers.DEFAULT,
)

fun forgeSellAtAfterUpgrade(stored: Int?, moved: Boolean): Int = when {
    stored == null -> ForgeSettings().sellAt
    moved || stored > 0 -> stored.coerceAtLeast(0)
    else -> ForgeSettings().sellAt
}

class ForgeStats {
    @Volatile var sold = 0
    @Volatile var upgrades = 0
    @Volatile var fevers = 0
    @Volatile var challenges = 0
    @Volatile var challengeFails = 0
    @Volatile var missions = 0
    @Volatile var requests = 0
    @Volatile var popupsClosed = 0
    @Volatile var startMs = 0L
    @Volatile var endMs: Long? = null
    @Volatile var waitedMs = 0L
    @Volatile var waitingSinceMs: Long? = null
    @Volatile var status: String? = null
    @Volatile var screen: String? = null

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
