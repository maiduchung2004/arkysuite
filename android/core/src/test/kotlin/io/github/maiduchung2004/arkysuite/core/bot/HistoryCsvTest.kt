package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HistoryCsvTest {
    private val normalize: (String?) -> String = { raw ->
        when (raw) {
            "idle_forge" -> "idle_forge"
            "repeat_battle" -> "repeat_battle"
            else -> "secret_shop"
        }
    }

    @Test fun planAppendHandlesEmptyLegacyAndTrim() {
        val shop = HistoryCsv.formatShopRow("20261222_120000", "1.5", Stats().apply {
            refreshes = 10
            skystoneSpent = 30
            bought[Item.COVENANT] = 2
        }, "stop_max_refreshes", "secret_shop")

        val first = HistoryCsv.planAppend(emptyList(), shop)
        assertTrue(first.rewrite)
        assertEquals(listOf(HistoryCsv.HEADER, shop), first.content.trimEnd().lines())

        val normal = HistoryCsv.planAppend(listOf(HistoryCsv.HEADER, shop), shop)
        assertFalse(normal.rewrite)
        assertEquals(shop + "\n", normal.content)

        val legacy = HistoryCsv.planAppend(listOf(HistoryCsv.HEADER_V1, "old_row"), shop)
        assertTrue(legacy.rewrite)
        assertEquals(listOf(HistoryCsv.HEADER, "old_row", shop), legacy.content.trimEnd().lines())

        val trimmed = HistoryCsv.planAppend(listOf(HistoryCsv.HEADER, "r1", "r2"), "r3", maxRows = 2)
        assertTrue(trimmed.rewrite)
        assertEquals(listOf(HistoryCsv.HEADER, "r2", "r3"), trimmed.content.trimEnd().lines())
    }

    @Test fun parseFilterAndClearPerToolPreserveOtherTools() {
        val shopRow = HistoryCsv.formatShopRow("20261222_010000", "1.0", Stats(), "stop_user", "secret_shop")
        val forgeRow = HistoryCsv.formatForgeRow("20261222_020000", "2.0", ForgeStats().apply { sold = 3 }, "stop_user", "idle_forge")
        val battleRow = HistoryCsv.formatBattleRow("20261222_030000", "3.0", BattleStats(runs = 4, leif = 1), "stop_battle_done", "repeat_battle")
        val lines = listOf(HistoryCsv.HEADER, shopRow, forgeRow, battleRow)

        val rows = HistoryCsv.parseRows(lines)
        assertEquals(3, rows.size)
        assertEquals("4", HistoryCsv.filterForTool(rows, "repeat_battle", normalize, 20).single()["battle_runs"])
        assertEquals("3", HistoryCsv.filterForTool(rows, "idle_forge", normalize, 20).single()["sold"])

        val legacyRows = HistoryCsv.parseRows(listOf(HistoryCsv.HEADER_V1, "20261201_000000,1.0,5,15,0,0,0,0,stop_user,0"))
        assertEquals(1, HistoryCsv.filterForTool(legacyRows, "secret_shop", normalize, 20).size)

        val kept = HistoryCsv.clearToolLines(lines, "idle_forge", normalize)!!
        assertEquals(listOf(HistoryCsv.HEADER, shopRow, battleRow), kept)
        assertNull(HistoryCsv.clearToolLines(listOf(HistoryCsv.HEADER, forgeRow), "idle_forge", normalize))
    }
}
