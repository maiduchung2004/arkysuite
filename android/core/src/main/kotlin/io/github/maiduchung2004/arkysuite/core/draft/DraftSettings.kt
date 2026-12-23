package io.github.maiduchung2004.arkysuite.core.draft

object DraftSettings {
    const val PREFIX = "draft_"
    const val MY_GRADE = "draft_my_grade"
    const val OPP_GRADE = "draft_opp_grade"
    const val RULE = "draft_rule"
    const val OWNED = "draft_owned"
    const val PICTURES_OK = "draft_pictures_ok"
    const val PICTURES_LIST = "draft_pictures_list"
    private const val LONGEST_RULE = 80
    private val CODE = Regex("c\\d{4}")

    fun read(stored: Map<String, *>): MatchContext =
        MatchContext(grade(stored[MY_GRADE]), grade(stored[OPP_GRADE]), rule(stored[RULE]), owned(stored[OWNED]))

    fun picturesAllowed(stored: Map<String, *>, list: String): Boolean = stored[PICTURES_OK] == true && stored[PICTURES_LIST] == list

    private fun grade(value: Any?): String? = (value as? String)?.takeIf { it in DraftGrades.ALL }

    private fun rule(value: Any?): String? = (value as? String)?.takeIf { it.length in 1..LONGEST_RULE }

    private fun owned(value: Any?): Set<String> = (value as? Set<*>).orEmpty().filterIsInstance<String>().filter(CODE::matches).toSet()
}
