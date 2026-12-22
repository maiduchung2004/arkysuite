package io.github.maiduchung2004.arkysuite.core.bot

object SettingsMigration {
    fun migrateShopLimits(
        maxCovenant: Int,
        maxMystic: Int,
        maxFriendship: Int,
        maxRefreshes: Int,
        maxMinutes: Int,
        legacySkystoneBudget: Int,
    ): Limits {
        val stored = Limits(
            maxCovenant = maxCovenant,
            maxMystic = maxMystic,
            maxFriendship = maxFriendship,
            maxRefreshes = maxRefreshes,
            maxMinutes = maxMinutes.coerceAtLeast(0),
            skystoneBudget = legacySkystoneBudget.coerceAtLeast(0),
        )
        return if (stored.skystoneBudget >= REFRESH_COST) {
            stored.copy(maxRefreshes = stored.refreshCap, skystoneBudget = 0)
        } else {
            stored
        }
    }

    fun normalizeForgeTiming(
        checkEverySec: Double,
        defaultCheckEverySec: Double,
        maxMinutes: Double,
        minCheckEverySec: Double = 3.0,
    ): Pair<Double, Double> =
        (if (checkEverySec >= minCheckEverySec) checkEverySec else defaultCheckEverySec) to
            (if (maxMinutes > 0.0) maxMinutes else 0.0)

    fun parseSellAt(text: String): Int? {
        val t = text.trim()
        if (t.isEmpty()) return 0
        if (!t.all { it in '0'..'9' }) return null
        return t.toIntOrNull()
    }

    fun resolveGamePackages(raw: String?, fallback: List<String> = DEFAULT_GAME_PACKAGES): List<String> {
        if (raw == null) return fallback
        return GamePackages.parse(raw).ifEmpty { fallback }
    }
}
