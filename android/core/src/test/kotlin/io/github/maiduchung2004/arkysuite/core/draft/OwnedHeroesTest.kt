package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import org.junit.Test

class OwnedHeroesTest {
    private val names = mapOf(
        "c0002" to "Mercedes", "c1005" to "Mercedes", "c1001" to "Ras", "c2001" to "Adventurer Ras", "c1035" to "Baal & Sezan",
        "c2035" to "Sage Baal & Sezan", "c1067" to "Jack-O'",
    )
    private val heroes = OwnedHeroes(HeroList(names.map { (code, name) -> HeroInfo(code, name, null, null) }))

    private fun shown(typed: String) = heroes.shown(typed).map { it.code }

    @Test fun nothingTypedShowsEveryNameOnce() {
        assertEquals(listOf("c2001", "c1035", "c1067", "c1005", "c1001", "c2035"), shown(""))
        assertEquals(shown(""), shown("  "))
        assertEquals(6, heroes.total)
        assertFalse(OwnedHeroes.isSearching("  "))
        assertTrue(OwnedHeroes.isSearching(" r"))
    }

    @Test fun accentsAKeyboardAddsAreIgnored() {
        assertEquals(listOf("c1005"), shown("m\u1ebbr"))
        assertEquals(listOf("c2001"), shown("\u00c1dv"))
        assertEquals(listOf("c1005"), shown("ce\u0111es"))
    }

    @Test fun everyTypedWordMustBeInTheName() {
        assertEquals(listOf("c2001", "c1001"), shown("RAS"))
        assertEquals(listOf("c2001"), shown(" ras  adv "))
        assertEquals(listOf("c1035", "c2035"), shown("& baal"))
        assertEquals(listOf("c1067"), shown("o'"))
        assertEquals(emptyList(), shown("ras baal"))
    }

    @Test fun olderAndUnknownCodesAreNotCountedTwice() {
        assertEquals(setOf("c1005", "c1001"), heroes.listed(setOf("c0002", "c1005", "c1001", "c9999")))
        assertEquals(emptySet(), heroes.listed(setOf("c9999")))
    }

    @Test fun ticksOneHeroOrTheHeroesShown() {
        assertEquals(setOf("c1001", "c1005"), OwnedHeroes.toggle(setOf("c1001"), "c1005"))
        assertEquals(emptySet(), OwnedHeroes.toggle(setOf("c1001"), "c1001"))
        val ras = heroes.shown("ras")
        assertEquals(setOf("c1005", "c1001", "c2001"), OwnedHeroes.tick(setOf("c1005", "c1001"), ras, on = true))
        assertEquals(setOf("c1005"), OwnedHeroes.tick(setOf("c1005", "c1001"), ras, on = false))
        assertEquals(heroes.total, OwnedHeroes.tick(emptySet(), heroes.shown(""), on = true).size)
    }
}
