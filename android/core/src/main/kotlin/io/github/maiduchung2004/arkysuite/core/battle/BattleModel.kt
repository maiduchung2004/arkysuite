package io.github.maiduchung2004.arkysuite.core.battle

/** Defaults match PC `arb.py` `Config` (10 battles, Max Leif 1). `0` runs, `0` Max Leif (blank field) and `0` total
 *  minutes mean unlimited, like PC. */
data class BattleSettings(
    val runs: Int = 10,
    val story: Boolean = false,
    val buyLeif: Boolean = false,
    val maxLeif: Int = 1,
    val maxMinutes: Int = 0,
    val battleMinutes: Int = 10,
    val autoOn: Boolean = false,
    val tapDelay: Boolean = false,
    val tapOffset: Boolean = false,
)

/** The one clamp for loaded and saved settings: counts never negative (`0` = unlimited), one battle lasts >= 1 minute. */
fun BattleSettings.clamped(): BattleSettings = copy(
    runs = runs.coerceAtLeast(0),
    maxLeif = maxLeif.coerceAtLeast(0),
    maxMinutes = maxMinutes.coerceAtLeast(0),
    battleMinutes = battleMinutes.coerceAtLeast(1),
)

data class BattleStats(
    val runs: Int = 0,
    val leif: Int = 0,
)
