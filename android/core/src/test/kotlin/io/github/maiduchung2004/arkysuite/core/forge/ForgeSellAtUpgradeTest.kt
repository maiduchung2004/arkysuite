package io.github.maiduchung2004.arkysuite.core.forge

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ForgeSellAtUpgradeTest {
    private val sellAtKey = "forge_sell_at"
    private val movedKey = "forge_sell_at_v30"

    private fun load(prefs: MutableMap<String, Any>): Int {
        val moved = prefs[movedKey] == true
        val v = forgeSellAtAfterUpgrade(prefs[sellAtKey] as Int?, moved)
        if (!moved) { prefs[sellAtKey] = v; prefs[movedKey] = true }
        return v
    }

    private fun save(prefs: MutableMap<String, Any>, sellAt: Int) {
        prefs[sellAtKey] = sellAt
        prefs[movedKey] = true
    }

    @Test fun oldZeroBecomes30OnceThenUserZeroStays() {
        val prefs = mutableMapOf<String, Any>(sellAtKey to 0)
        assertEquals(30, load(prefs))
        assertEquals(mapOf<String, Any>(sellAtKey to 30, movedKey to true), prefs)
        assertEquals(30, load(prefs))
        save(prefs, 0)
        assertEquals(listOf(0, 0, 0), List(3) { load(prefs) })
    }

    @Test fun noStoredValueGets30() {
        val upgraded = mutableMapOf<String, Any>()
        assertEquals(30, load(upgraded))
        assertTrue(upgraded[movedKey] == true)
        save(upgraded, 0)
        assertEquals(0, load(upgraded))
    }

    @Test fun nonZeroValuesUntouched() {
        for (v in listOf(1, 12, 100, 500)) {
            val prefs = mutableMapOf<String, Any>(sellAtKey to v)
            assertEquals("old $v", v, load(prefs))
            assertEquals("old $v", v, load(prefs))
        }
        assertEquals(0, forgeSellAtAfterUpgrade(-5, moved = true))
        assertEquals(30, forgeSellAtAfterUpgrade(-5, moved = false))
        assertEquals(30, forgeSellAtAfterUpgrade(null, moved = true))
        assertEquals(30, ForgeSettings().sellAt)
    }
}
