package io.github.maiduchung2004.arkysuite.core.labyrinth

data class LabyrinthSettings(
    val camp: Boolean = true,
    val campMorale: Int = -10,
    val battleMinutes: Int = 10,
    val tapDelay: Boolean = false,
    val tapOffset: Boolean = false,
) {
    companion object {
        val CAMP_MORALE_RANGE = -50..50
    }
}

fun LabyrinthSettings.clamped(): LabyrinthSettings = copy(
    campMorale = campMorale.coerceIn(LabyrinthSettings.CAMP_MORALE_RANGE),
    battleMinutes = battleMinutes.coerceAtLeast(1),
)

data class LabyrinthStats(
    val battles: Int = 0,
    val morale: Int? = null,
    val minutes: Double = 0.0,
) {
    val moraleText: String get() = morale?.toString() ?: NO_DATA

    companion object {
        const val NO_DATA = "\u2014"
    }
}
