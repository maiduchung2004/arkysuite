package io.github.maiduchung2004.arkysuite.core.bot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SettingsMigrationTest {
    @Test fun migrateShopLimitsFoldsLegacySkystoneBudget() {
        val folded = SettingsMigration.migrateShopLimits(
            maxCovenant = 1,
            maxMystic = 2,
            maxFriendship = 0,
            maxRefreshes = 50,
            maxMinutes = -5,
            legacySkystoneBudget = 30,
        )
        assertEquals(10, folded.maxRefreshes)
        assertEquals(0, folded.skystoneBudget)
        assertEquals(0, folded.maxMinutes)

        val tiny = SettingsMigration.migrateShopLimits(0, 0, 0, 50, 15, legacySkystoneBudget = 2)
        assertEquals(50, tiny.maxRefreshes)
        assertEquals(2, tiny.skystoneBudget)
        assertEquals(0, tiny.refreshCap)
        assertEquals(15, tiny.maxMinutes)
    }

    @Test fun normalizeForgeTimingAndSellAt() {
        assertEquals(10.0 to 0.0, SettingsMigration.normalizeForgeTiming(1.0, 10.0, -3.0))
        assertEquals(5.5 to 12.0, SettingsMigration.normalizeForgeTiming(5.5, 10.0, 12.0))
        assertEquals(0, SettingsMigration.parseSellAt("  "))
        assertEquals(42, SettingsMigration.parseSellAt("42"))
        assertNull(SettingsMigration.parseSellAt("-1"))
        assertNull(SettingsMigration.parseSellAt("12a"))
    }

    @Test fun resolveGamePackagesFallsBackWhenNullOrBlank() {
        assertEquals(DEFAULT_GAME_PACKAGES, SettingsMigration.resolveGamePackages(null))
        assertEquals(DEFAULT_GAME_PACKAGES, SettingsMigration.resolveGamePackages("\n  \n"))
        assertEquals(listOf("com.custom.game"), SettingsMigration.resolveGamePackages(" com.custom.game \n"))
    }
}
