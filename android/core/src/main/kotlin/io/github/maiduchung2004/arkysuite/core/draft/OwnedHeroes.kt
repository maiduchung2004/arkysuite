package io.github.maiduchung2004.arkysuite.core.draft

import java.text.Normalizer
import java.util.Locale

class OwnedHeroes(private val heroes: HeroList) {
    val total: Int get() = heroes.listed.size

    fun shown(typed: String): List<HeroInfo> {
        val words = plain(typed).split(BLANKS).filter { it.isNotEmpty() }
        return heroes.listed.filter { hero -> plain(hero.name).let { name -> words.all { it in name } } }
    }

    fun listed(owned: Set<String>): Set<String> = heroes.newestCodes(owned.sorted()).toSet()

    companion object {
        private val BLANKS = Regex("\\s+")
        private val ACCENTS = Regex("\\p{Mn}+")

        private fun plain(text: String): String =
            Normalizer.normalize(text.lowercase(Locale.ROOT), Normalizer.Form.NFD).replace(ACCENTS, "").replace('\u0111', 'd')

        fun isSearching(typed: String): Boolean = typed.isNotBlank()

        fun toggle(owned: Set<String>, code: String): Set<String> = if (code in owned) owned - code else owned + code

        fun tick(owned: Set<String>, shown: List<HeroInfo>, on: Boolean): Set<String> {
            val codes = shown.map { it.code }.toSet()
            return if (on) owned + codes else owned - codes
        }
    }
}
