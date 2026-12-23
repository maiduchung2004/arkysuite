package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import java.util.Locale

object HistoryCsv {
    const val MAX_ROWS = 500
    const val HEADER_V1 =
        "started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified"
    const val HEADER =
        HEADER_V1 + ",tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests,battle_runs,battle_leif" +
            ",laby_battles,laby_morale"

    data class AppendResult(val rewrite: Boolean, val content: String)

    fun formatShopRow(runId: String, minutes: String, s: Stats, reasonKey: String, toolKey: String): String =
        listOf(
            runId,
            minutes,
            s.refreshes,
            s.skystoneSpent,
            s.goldSpent,
            s.bought[Item.COVENANT] ?: 0,
            s.bought[Item.MYSTIC] ?: 0,
            s.bought[Item.FRIENDSHIP] ?: 0,
            reasonKey,
            s.unverified,
        ).joinToString(",") + "," + toolKey + ",,,,,,,,,,,"

    fun formatForgeRow(runId: String, minutes: String, s: ForgeStats, reasonKey: String, toolKey: String): String =
        listOf(
            runId,
            minutes,
            "",
            "",
            "",
            "",
            "",
            "",
            reasonKey,
            "",
            toolKey,
            s.sold,
            s.upgrades,
            s.fevers,
            s.challenges,
            s.challengeFails,
            s.missions,
            s.requests,
            "",
            "",
            "",
            "",
        ).joinToString(",")

    fun formatBattleRow(runId: String, minutes: String, s: BattleStats, reasonKey: String, toolKey: String): String =
        listOf(
            runId,
            minutes,
            "",
            "",
            "",
            "",
            "",
            "",
            reasonKey,
            "",
            toolKey,
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            s.runs,
            s.leif,
            "",
            "",
        ).joinToString(",")

    fun formatLabyrinthRow(runId: String, s: LabyrinthStats, reasonKey: String, toolKey: String): String =
        listOf(
            runId,
            String.format(Locale.US, "%.1f", s.minutes),
            "",
            "",
            "",
            "",
            "",
            "",
            reasonKey,
            "",
            toolKey,
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            s.battles,
            s.morale ?: "",
        ).joinToString(",")

    fun planAppend(existingNonBlankLines: List<String>, row: String, maxRows: Int = MAX_ROWS): AppendResult =
        when {
            existingNonBlankLines.isEmpty() -> AppendResult(rewrite = true, content = HEADER + "\n" + row + "\n")
            existingNonBlankLines.size - 1 >= maxRows || existingNonBlankLines[0] != HEADER -> {
                val keep = existingNonBlankLines.drop(1).takeLast((maxRows - 1).coerceAtLeast(0))
                AppendResult(rewrite = true, content = (listOf(HEADER) + keep + row).joinToString("\n") + "\n")
            }
            else -> AppendResult(rewrite = false, content = row + "\n")
        }

    fun parseRows(nonBlankLines: List<String>): List<Map<String, String>> {
        val head = nonBlankLines.firstOrNull()?.split(',') ?: return emptyList()
        return nonBlankLines.drop(1).map { line ->
            val cols = line.split(',')
            head.indices.associate { head[it] to cols.getOrElse(it) { "" } }
        }
    }

    fun filterForTool(
        rows: List<Map<String, String>>,
        targetToolKey: String,
        normalizeToolKey: (String?) -> String,
        limit: Int,
    ): List<Map<String, String>> =
        rows.filter { normalizeToolKey(it["tool"]) == targetToolKey }.takeLast(limit).reversed()

    fun clearToolLines(
        nonBlankLines: List<String>,
        targetToolKey: String,
        normalizeToolKey: (String?) -> String,
    ): List<String>? {
        if (nonBlankLines.isEmpty()) return null
        val head = nonBlankLines[0].split(',')
        val toolCol = head.indexOf("tool")
        val keep = nonBlankLines.drop(1).filter { line ->
            normalizeToolKey(line.split(',').getOrNull(toolCol)) != targetToolKey
        }
        return if (keep.isEmpty()) null else listOf(nonBlankLines[0]) + keep
    }
}
