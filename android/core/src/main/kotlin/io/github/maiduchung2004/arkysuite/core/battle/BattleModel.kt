package io.github.maiduchung2004.arkysuite.core.battle

data class BattleSettings(
    val runs: Int = 1,
    val story: Boolean = false,
    val buyLeif: Boolean = false,
    val maxLeif: Int = 1,
    val maxMinutes: Int = 0,
    val battleMinutes: Int = 10,
    val autoOn: Boolean = false,
    val tapDelay: Boolean = false,
    val tapOffset: Boolean = false,
)

data class BattleStats(
    val runs: Int = 0,
    val leif: Int = 0,
)
