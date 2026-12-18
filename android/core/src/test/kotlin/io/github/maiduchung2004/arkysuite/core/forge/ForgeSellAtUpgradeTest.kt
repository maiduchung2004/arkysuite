package io.github.maiduchung2004.arkysuite.core.forge

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The one-time move of `forge_sell_at` to the default 30 (SPEC.md 6.8), on a map shaped like the "settings" prefs. */
class ForgeSellAtUpgradeTest {
    private val sellAtKey = "forge_sell_at"
    private val movedKey = "forge_sell_at_v30"

    /** Prefs.loadForge: read through [forgeSellAtAfterUpgrade], then save the value with the marker once. */
    private fun load(prefs: MutableMap<String, Any>): Int {
        val moved = prefs[movedKey] == true
        val v = forgeSellAtAfterUpgrade(prefs[sellAtKey] as Int?, moved)
        if (!moved) { prefs[sellAtKey] = v; prefs[movedKey] = true }
        return v
    }

    /** Prefs.saveForge: the value the user set plus the marker. */
    private fun save(prefs: MutableMap<String, Any>, sellAt: Int) {
        prefs[sellAtKey] = sellAt
        prefs[movedKey] = true
    }

    @Test fun oldZeroBecomes30OnceThenUserZeroStays() {
        val prefs = mutableMapOf<String, Any>(sellAtKey to 0)     // 1.6-1.8: the old default 0 was saved
        assertEquals(30, load(prefs))
        assertEquals(mapOf<String, Any>(sellAtKey to 30, movedKey to true), prefs)
        assertEquals(30, load(prefs))
        save(prefs, 0)                                            // the user clears "Sell at" again
        assertEquals(listOf(0, 0, 0), List(3) { load(prefs) })
    }

    @Test fun noStoredValueGets30() {
        val upgraded = mutableMapOf<String, Any>()                // never touched a Forge setting before the update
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
