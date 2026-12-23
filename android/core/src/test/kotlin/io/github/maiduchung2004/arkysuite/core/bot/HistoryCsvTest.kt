package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.battle.BattleStats
import io.github.maiduchung2004.arkysuite.core.forge.ForgeStats
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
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

    @Test fun everyRowHasOneCellPerColumn() {
        val columns = HistoryCsv.HEADER.split(',')
        val rows = listOf(
            HistoryCsv.formatShopRow("20261223_010000", "1.0", Stats(), "stop_user", "secret_shop"),
            HistoryCsv.formatForgeRow("20261223_020000", "2.0", ForgeStats(), "stop_user", "idle_forge"),
            HistoryCsv.formatBattleRow("20261223_030000", "3.0", BattleStats(), "stop_battle_done", "repeat_battle"),
            HistoryCsv.formatLabyrinthRow("20261223_040000", LabyrinthStats(8, 30, 12.34), "stop_laby_done", "labyrinth"),
        )
        for (row in rows) assertEquals(row, columns.size, row.split(',').size)
        assertEquals(columns.size, columns.toSet().size)
    }

    @Test fun labyrinthRowKeepsBattlesAndMorale() {
        val done = HistoryCsv.formatLabyrinthRow("20261223_040000", LabyrinthStats(8, -12, 12.34), "stop_laby_done", "labyrinth")
        val unread = HistoryCsv.formatLabyrinthRow("20261223_050000", LabyrinthStats(), "err_laby_name", "labyrinth")
        val rows = HistoryCsv.parseRows(listOf(HistoryCsv.HEADER, done, unread))
        assertEquals(
            listOf("12.3", "stop_laby_done", "labyrinth", "8", "-12"),
            listOf("minutes", "stop_reason", "tool", "laby_battles", "laby_morale").map { rows[0][it] },
        )
        assertEquals(listOf("0", ""), listOf("laby_battles", "laby_morale").map { rows[1][it] })
        assertTrue(rows.all { it["battle_runs"] == "" && it["sold"] == "" && it["refreshes"] == "" })
    }

    private val shopColumns = "started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified"
    private val filesOfReleasedVersions = mapOf(
        "1.5.0" to listOf(shopColumns, "20261020_090000,12.4,400,1200,2760000,5,2,0,stop_max_refreshes,0"),
        "1.6.0" to listOf(
            "$shopColumns,tool,sold,upgrades,fevers,challenges,challenge_fails,missions",
            "20261110_090000,12.4,400,1200,2760000,5,2,0,stop_max_refreshes,0,secret_shop,,,,,,",
            "20261110_100000,30.0,,,,,,,stop_user,,idle_forge,41,48,3,6,1,5",
        ),
        "1.8.0" to listOf(
            "$shopColumns,tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests",
            "20261210_090000,12.4,400,1200,2760000,5,2,0,stop_max_refreshes,0,secret_shop,,,,,,,",
            "20261210_100000,30.0,,,,,,,stop_user,,idle_forge,41,48,3,6,1,5,2",
        ),
        "1.9.0" to listOf(
            "$shopColumns,tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests,battle_runs,battle_leif",
            "20261220_090000,12.4,400,1200,2760000,5,2,0,stop_max_refreshes,0,secret_shop,,,,,,,,,",
            "20261220_100000,30.0,,,,,,,stop_user,,idle_forge,41,48,3,6,1,5,2,,",
            "20261220_110000,25.0,,,,,,,stop_battle_done,,repeat_battle,,,,,,,,4,1",
        ),
    )

    @Test fun filesOfEveryReleasedVersionKeepTheirRowsAndValues() {
        val shop = HistoryCsv.formatShopRow("20261223_120000", "1.5", Stats().apply { refreshes = 10 }, "stop_user", "secret_shop")
        val labyrinth = HistoryCsv.formatLabyrinthRow("20261223_130000", LabyrinthStats(8, 30, 12.0), "stop_laby_done", "labyrinth")
        for ((version, file) in filesOfReleasedVersions) {
            val before = HistoryCsv.parseRows(file)
            val updated = HistoryCsv.planAppend(file, shop)
            assertTrue(version, updated.rewrite)
            val lines = updated.content.trimEnd().lines()
            assertEquals(version, listOf(HistoryCsv.HEADER) + file.drop(1) + shop, lines)
            val next = HistoryCsv.planAppend(lines, labyrinth)
            assertFalse("$version is rewritten only once", next.rewrite)
            val after = HistoryCsv.parseRows(lines + next.content.trimEnd())
            assertEquals(version, before.size + 2, after.size)
            for ((old, now) in before.zip(after)) {
                assertEquals(version, old, now.filterKeys { it in old })
                assertTrue(version, now.filterKeys { it !in old }.values.all { it == "" })
            }
            assertEquals(version, listOf("8", "30"), listOf("laby_battles", "laby_morale").map { after.last()[it] })
        }
    }
}
