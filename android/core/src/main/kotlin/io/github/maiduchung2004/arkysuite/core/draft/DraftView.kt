package io.github.maiduchung2004.arkysuite.core.draft

enum class PanelState { LOADING, WATCHING, VS, PREBAN_WINDOW, EMPTY_BOARD, MY_TURN, OPP_TURN, FINAL_BAN, READY }

enum class PanelPage { SUGGESTIONS, BOARD, HERO_CHOICE }

enum class PanelTone { TEXT, MUTED, ACCENT, OPPONENT, FINAL_BAN, GOOD, WARNING, BAD }

enum class StatusDot { LOADING, WATCHING }

sealed class PanelText {
    data class Words(val phrase: Phrase) : PanelText()
    data class Plain(val text: String) : PanelText()
    data class Labelled(val label: Phrase, val value: PanelText) : PanelText()
}

data class ToneText(val text: PanelText, val tone: PanelTone = PanelTone.TEXT)

data class HeroCell(val code: String, val name: String)

data class LineView(val tone: PanelTone, val turn: Phrase, val hero: HeroCell?, val advice: Phrase, val opensBoard: Boolean)

data class LineTop(val words: Phrase, val clock: String?, val low: Boolean)

data class RowView(val hero: HeroCell, val below: List<ToneText>, val value: ToneText?)

data class NamesView(val title: Phrase, val heroes: List<HeroCell>)

data class ChoiceOption(val value: String?, val text: PanelText)

data class ChoiceView(val label: Phrase, val options: List<ChoiceOption>, val chosen: ChoiceOption, val enabled: Boolean)

data class MatchChoices(val myGrade: ChoiceView, val oppGrade: ChoiceView, val rule: ChoiceView) {
    companion object {
        private val RULE_KEYS: Map<String, String> = mapOf(
            "rta_cs_heal_shield_up_desc" to "rule_heal_shield",
            "rta_cs_dodge_down_desc" to "rule_dodge_down",
            "rta_cs_resist_up_50_desc" to "rule_resist_50",
            "rta_cs_soulburn_dmg_up_desc" to "rule_soulburn",
            "rta_cs_soul_gain_10_desc" to "rule_soul_10",
            "rta_cs_shield_lv_60_desc" to "rule_shield_60",
        )

        fun of(settings: MatchContext, rules: List<String>): MatchChoices {
            val blocked = DraftGrades.warfareIsBlocked(settings)
            val none = if (blocked) "rule_none" else "rank_any"
            return MatchChoices(
                choice("my_rank", DraftGrades.ALL, settings.myGrade, "rank_any", true, ::gradeText),
                choice("opp_rank", DraftGrades.ALL, settings.oppGrade, "rank_any", true, ::gradeText),
                choice("warfare", rules, settings.rule.takeUnless { blocked }, none, rules.isNotEmpty() && !blocked, ::ruleText),
            )
        }

        private fun choice(
            label: String, values: List<String>, chosen: String?, none: String, enabled: Boolean, textOf: (String) -> PanelText,
        ): ChoiceView {
            val nothing = ChoiceOption(null, PanelText.Words(Phrase(none)))
            val options = listOf(nothing) + values.map { ChoiceOption(it, textOf(it)) }
            return ChoiceView(Phrase(label), options, options.firstOrNull { it.value == chosen } ?: nothing, enabled)
        }

        private fun gradeText(grade: String): PanelText = PanelText.Words(Phrase("grade_$grade"))

        fun ruleText(rule: String): PanelText {
            RULE_KEYS[rule]?.let { return PanelText.Words(Phrase(it)) }
            val words = rule.removePrefix("rta_cs_").removeSuffix("_desc").replace('_', ' ').lowercase()
            return PanelText.Plain(words.replaceFirstChar { it.uppercaseChar() })
        }
    }
}

data class SuggestionsPage(
    val tone: PanelTone,
    val title: Phrase,
    val lead: Phrase?,
    val valueTitle: Phrase?,
    val rows: List<RowView>,
    val names: List<NamesView>,
    val notes: List<Phrase>,
    val choices: MatchChoices?,
    val canCorrect: Boolean,
    val canStop: Boolean,
)

data class SlotView(val slot: DraftSlot, val hero: HeroCell?, val unread: Phrase?)

data class SideView(val title: Phrase, val cards: List<SlotView>, val prebans: List<SlotView>)

data class FirstPickOption(val side: Side?, val words: Phrase)

data class BoardPage(
    val note: Phrase?,
    val sides: BySide<SideView>,
    val firstPick: Phrase,
    val firstPickOptions: List<FirstPickOption>,
    val chosenFirstPick: FirstPickOption,
)

data class IconChoice<T>(val value: T, val iconKey: String, val spokenName: String, val chosen: Boolean)

data class HeroChoicePage(
    val slot: DraftSlot,
    val title: Phrase,
    val guessTitle: Phrase?,
    val guesses: List<HeroCell>,
    val elements: List<IconChoice<HeroElement>>,
    val roles: List<IconChoice<HeroRole>>,
    val heroes: List<HeroCell>,
    val canClear: Boolean,
)

data class DraftView(
    val state: PanelState,
    val zone: PanelZone?,
    val dot: StatusDot,
    val status: Phrase? = null,
    val canDrag: Boolean = false,
    val clock: TurnClock? = null,
    val line: LineView? = null,
    val page: PanelPage? = null,
    val suggestions: SuggestionsPage? = null,
    val board: BoardPage? = null,
    val heroChoice: HeroChoicePage? = null,
) {
    fun lineTop(now: Double): LineTop? {
        val turn = line?.turn ?: return null
        val left = clock?.left(now) ?: return LineTop(turn, null, false)
        val text = DraftNumbers.clock(left)
        return if (clock.low(now)) LineTop(Phrase("time_almost_up", listOf(text)), null, true) else LineTop(turn, text, false)
    }

    companion object {
        val LOADING = DraftView(PanelState.LOADING, PanelZone.BUBBLE, StatusDot.LOADING, Phrase("loading"))
    }
}
