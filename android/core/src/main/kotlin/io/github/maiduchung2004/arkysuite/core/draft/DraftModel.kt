package io.github.maiduchung2004.arkysuite.core.draft

import java.io.IOException

class FloatTable(val rows: Int, val columns: Int, val values: FloatArray) {
    operator fun get(row: Int, column: Int): Float = values[row * columns + column]
}

class IntTable(val rows: Int, val columns: Int, val values: IntArray) {
    operator fun get(row: Int, column: Int): Int = values[row * columns + column]
}

class WinModel(val bias: Float, val hero: FloatArray, val ally: FloatTable, val enemy: FloatTable)

class DraftModel(file: ArrayFile) {
    val codes: List<String> = file.texts("codes")
    val grades: List<String> = file.texts("grades")
    val rules: List<String> = file.texts("rules")
    val size: Int = codes.size
    val index: Map<String, Int> = codes.withIndex().associate { (at, code) -> code to at }

    val pick: FloatTable = file.table("pick", PICK_STEPS + 3 * size + grades.size + rules.size, size)
    val preban: FloatTable = file.table("preban", 2, size)
    val fiveCards: WinModel = file.winModel("v5_")
    val fourCards: WinModel = file.winModel("v4_")

    val banHero: FloatArray = file.floats("ban_hero").sized("ban_hero", size)
    val banSlot: FloatTable = file.table("ban_slot", 2, BANNABLE.size)
    val banTeam: FloatTable = file.table("ban_team", size, size)
    val banOther: FloatTable = file.table("ban_other", size, size)

    val heroMatches: IntArray = file.ints("n_hero").sized("n_hero", 2 * size).copyOf(size)
    val allyMatches: IntTable = file.pairMatches("n_ally")
    val enemyMatches: IntTable = file.pairMatches("n_enemy")
    val bannable: IntArray = file.ints("n_bannable").sized("n_bannable", size)
    val banned: IntArray = file.ints("n_banned").sized("n_banned", size)
    val gearFirst: IntArray = file.ints("gear_first").sized("gear_first", size)
    val gearMatches: IntArray = file.ints("gear_n").sized("gear_n", size)

    private fun ArrayFile.winModel(prefix: String): WinModel = WinModel(
        floats(prefix + "bias").sized(prefix + "bias", 1)[0],
        floats(prefix + "hero").sized(prefix + "hero", size),
        table(prefix + "ally", size, size),
        table(prefix + "enemy", size, size),
    )

    private fun ArrayFile.pairMatches(name: String): IntTable =
        IntTable(size, size, ints(name).sized(name, 2 * size * size).copyOf(size * size))

    private fun ArrayFile.table(name: String, rows: Int, columns: Int): FloatTable =
        FloatTable(rows, columns, floats(name).also { if (!shape(name).contentEquals(intArrayOf(rows, columns))) wrongSize(name) })

    private fun FloatArray.sized(name: String, wanted: Int): FloatArray = also { if (it.size != wanted) wrongSize(name) }

    private fun IntArray.sized(name: String, wanted: Int): IntArray = also { if (it.size != wanted) wrongSize(name) }

    private fun wrongSize(name: String): Nothing = throw IOException("draft model: $name has another size")

    companion object {
        const val PICK_STEPS = 10
        val BANNABLE: List<Int> = listOf(0, 1, 3, 4)
    }
}
