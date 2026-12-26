package io.github.maiduchung2004.arkysuite.core.draft

import java.text.Normalizer
import java.util.Locale

data class HeroFilter(
    val elements: Set<HeroElement> = emptySet(),
    val roles: Set<HeroRole> = emptySet(),
    val stars: Set<Int> = emptySet(),
) {
    val count: Int get() = elements.size + roles.size + stars.size

    val isOn: Boolean get() = count > 0

    fun toggle(element: HeroElement): HeroFilter = copy(elements = toggleIn(elements, element))

    fun toggle(role: HeroRole): HeroFilter = copy(roles = toggleIn(roles, role))

    fun toggle(star: Int): HeroFilter = copy(stars = toggleIn(stars, star))

    fun clearElements(): HeroFilter = copy(elements = emptySet())

    fun clearRoles(): HeroFilter = copy(roles = emptySet())

    fun clearStars(): HeroFilter = copy(stars = emptySet())

    fun matches(hero: HeroInfo): Boolean =
        (elements.isEmpty() || (hero.element != null && hero.element in elements)) &&
            (roles.isEmpty() || (hero.role != null && hero.role in roles)) &&
            (stars.isEmpty() || (hero.stars != null && hero.stars in stars))

    companion object {
        val STARS: List<Int> = listOf(5, 4, 3)

        private fun <T> toggleIn(set: Set<T>, item: T): Set<T> = if (item in set) set - item else set + item
    }
}

class OwnedHeroes(private val heroes: HeroList) {
    val total: Int get() = heroes.listed.size

    fun shown(typed: String, filter: HeroFilter = HeroFilter()): List<HeroInfo> {
        val words = plain(typed).split(BLANKS).filter { it.isNotEmpty() }
        return heroes.listed.filter { hero -> filter.matches(hero) && plain(hero.name).let { name -> words.all { it in name } } }
    }

    fun listed(owned: Set<String>): Set<String> = heroes.newestCodes(owned.sorted()).toSet()

    companion object {
        private val BLANKS = Regex("\\s+")
        private val ACCENTS = Regex("\\p{Mn}+")

        private fun plain(text: String): String =
            Normalizer.normalize(text.lowercase(Locale.ROOT), Normalizer.Form.NFD).replace(ACCENTS, "").replace('\u0111', 'd')

        fun isSearching(typed: String, filter: HeroFilter = HeroFilter()): Boolean = typed.isNotBlank() || filter.isOn

        fun toggle(owned: Set<String>, code: String): Set<String> = if (code in owned) owned - code else owned + code

        fun tick(owned: Set<String>, shown: List<HeroInfo>, on: Boolean): Set<String> {
            val codes = shown.map { it.code }.toSet()
            return if (on) owned + codes else owned - codes
        }
    }
}
