package io.github.maiduchung2004.arkysuite.core.draft

object PreDraftCard {
    fun of(assets: DraftAssets): SuggestionsPage = of(assets.heroes, assets.model.rules, DraftAdvisor(assets))

    fun of(heroes: HeroList, rules: List<String>, adviser: DraftAdviser): SuggestionsPage {
        val settings = MatchContext()
        val facts = PanelFacts(PanelState.WATCHING, null, adviser.view(null, settings), settings, null, nothingReadable = false)
        return DraftPanel(heroes, rules).run {
            open(facts)
            checkNotNull(show(facts).suggestions) { "no pre-ban suggestions" }
        }
    }
}
