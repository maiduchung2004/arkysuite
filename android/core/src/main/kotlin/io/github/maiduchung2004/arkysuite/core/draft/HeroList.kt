package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import java.io.IOException
import java.util.Locale

enum class HeroElement(val key: String, val label: String) {
    FIRE("fire", "Fire"),
    ICE("ice", "Ice"),
    EARTH("wind", "Earth"),
    LIGHT("light", "Light"),
    DARK("dark", "Dark"),
}

enum class HeroRole(val key: String, val label: String) {
    KNIGHT("knight", "Knight"),
    WARRIOR("warrior", "Warrior"),
    THIEF("assassin", "Thief"),
    RANGER("ranger", "Ranger"),
    MAGE("mage", "Mage"),
    SOUL_WEAVER("manauser", "Soul Weaver"),
}

data class HeroInfo(val code: String, val name: String, val element: HeroElement?, val role: HeroRole?, val stars: Int? = null)

class HeroList(heroes: Collection<HeroInfo>) {
    val byCode: Map<String, HeroInfo> = heroes.associateBy { it.code }

    val listed: List<HeroInfo> = heroes.sortedBy { it.code }.associateBy { it.name }.values.sortedBy { it.name.lowercase(Locale.ROOT) }

    fun name(code: String): String = byCode[code]?.name ?: code

    fun listed(chosenElement: HeroElement?, chosenRole: HeroRole?): List<HeroInfo> =
        listed.filter { (chosenElement == null || it.element == chosenElement) && (chosenRole == null || it.role == chosenRole) }

    companion object {
        fun parse(json: String): HeroList {
            val all = MiniJson.parse(json) as? Map<*, *> ?: throw IOException("heroes.json: not a list of heroes")
            return HeroList(all.map { (code, value) ->
                val fields = value as? Map<*, *> ?: throw IOException("heroes.json: bad hero $code")
                HeroInfo(
                    code as String,
                    fields["name"] as? String ?: throw IOException("heroes.json: $code has no name"),
                    HeroElement.entries.firstOrNull { it.key == fields["element"] },
                    HeroRole.entries.firstOrNull { it.key == fields["role"] },
                    (fields["stars"] as? Long)?.toInt()?.takeIf { it in HeroFilter.STARS },
                )
            })
        }
    }
}
