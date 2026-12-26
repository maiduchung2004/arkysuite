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

    @Test fun filterCombinesOrWithinKindAndAcrossKindsWithTypedText() {
        val pool = OwnedHeroes(
            HeroList(
                listOf(
                    HeroInfo("c1001", "Ras", HeroElement.FIRE, HeroRole.KNIGHT, 3),
                    HeroInfo("c1002", "Cecilia", HeroElement.FIRE, HeroRole.KNIGHT, 5),
                    HeroInfo("c1003", "Rose", HeroElement.ICE, HeroRole.KNIGHT, 4),
                    HeroInfo("c1005", "Mercedes", HeroElement.FIRE, HeroRole.MAGE, 4),
                    HeroInfo("c1006", "Kise", HeroElement.ICE, HeroRole.THIEF, 5),
                    HeroInfo("c9999", "Unknown", HeroElement.DARK, HeroRole.MAGE, null),
                ),
            ),
        )
        fun codes(typed: String, filter: HeroFilter) = pool.shown(typed, filter).map { it.code }.toSet()

        assertEquals(listOf(5, 4, 3), HeroFilter.STARS)

        val empty = HeroFilter()
        assertFalse(empty.isOn)
        assertEquals(0, empty.count)
        assertFalse(OwnedHeroes.isSearching(" ", empty))

        val fireOrIce = empty.toggle(HeroElement.FIRE).toggle(HeroElement.ICE)
        assertTrue(fireOrIce.isOn)
        assertEquals(2, fireOrIce.count)
        assertTrue(OwnedHeroes.isSearching("", fireOrIce))
        assertEquals(setOf("c1001", "c1002", "c1003", "c1005", "c1006"), codes("", fireOrIce))
        assertEquals(setOf("c1001", "c1002", "c1005"), codes("", fireOrIce.toggle(HeroElement.ICE)))

        val fireOrIceKnight = fireOrIce.toggle(HeroRole.KNIGHT)
        assertEquals(3, fireOrIceKnight.count)
        assertEquals(setOf("c1001", "c1002", "c1003"), codes("", fireOrIceKnight))
        assertEquals(setOf("c1002"), codes("", fireOrIceKnight.toggle(5)))
        assertEquals(setOf("c1001", "c1002"), codes("", fireOrIceKnight.toggle(3).toggle(5)))
        assertEquals(setOf("c1001"), codes("ra", fireOrIceKnight.toggle(3).toggle(5)))
        assertEquals(setOf(HeroRole.KNIGHT), fireOrIceKnight.clearElements().roles)
        assertTrue(fireOrIceKnight.clearElements().elements.isEmpty())
        assertTrue(fireOrIceKnight.clearRoles().roles.isEmpty())
        assertTrue(fireOrIceKnight.toggle(5).clearStars().stars.isEmpty())

        val anyStar = empty.toggle(3).toggle(4).toggle(5)
        assertEquals(3, anyStar.count)
        assertFalse("c9999" in codes("", anyStar))
        assertTrue("c9999" in codes("", empty))
    }

    @Test fun heroListParseReadsValidStarsAndIgnoresOddValues() {
        val list = HeroList.parse(
            """{
              "c1": {"name": "A", "element": "fire", "role": "knight", "stars": 3},
              "c2": {"name": "B", "element": "ice", "role": "mage", "stars": 5},
              "c3": {"name": "C", "element": "wind", "role": "ranger"},
              "c4": {"name": "D", "element": "light", "role": "warrior", "stars": 6},
              "c5": {"name": "E", "element": "dark", "role": "assassin", "stars": "4"},
              "c6": {"name": "F", "element": "fire", "role": "manauser", "stars": 4.5}
            }""",
        )
        assertEquals(3, list.byCode["c1"]?.stars)
        assertEquals(5, list.byCode["c2"]?.stars)
        assertEquals(null, list.byCode["c3"]?.stars)
        assertEquals(null, list.byCode["c4"]?.stars)
        assertEquals(null, list.byCode["c5"]?.stars)
        assertEquals(null, list.byCode["c6"]?.stars)
    }
}
