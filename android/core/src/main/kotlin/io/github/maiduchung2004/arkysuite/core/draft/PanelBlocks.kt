package io.github.maiduchung2004.arkysuite.core.draft

enum class PanelChoice { MY_RANK, OPPONENT_RANK, WARFARE, FIRST_PICK }

enum class PanelButton { CORRECT, STOP, CLEAR }

sealed class PanelBlock {
    data class Heading(val words: Phrase) : PanelBlock()
    data class Note(val words: Phrase) : PanelBlock()
    data class Rows(val valueTitle: Phrase?, val rows: List<RowView>) : PanelBlock()
    data class Names(val names: NamesView) : PanelBlock()
    data class Choice(val what: PanelChoice, val view: ChoiceView) : PanelBlock()
    data class Slots(val title: Phrase, val prebans: Boolean, val slots: List<SlotView>) : PanelBlock()
    data class Heroes(val title: Phrase?, val heroes: List<HeroCell>) : PanelBlock()
    data class Elements(val icons: List<IconChoice<HeroElement>>) : PanelBlock()
    data class Roles(val icons: List<IconChoice<HeroRole>>) : PanelBlock()
    data class Button(val button: PanelButton) : PanelBlock()
}

data class PanelHeader(val tone: PanelTone, val title: Phrase?)

data class CardContent(val page: PanelPage, val header: PanelHeader, val blocks: List<PanelBlock>) {
    fun startsOverAfter(before: CardContent?): Boolean = before == null || before.page != page || before.header != header

    fun changedSince(before: CardContent?): List<Int> = blocks.indices.filter { before == null || before.blocks.getOrNull(it) != blocks[it] }

    companion object {
        private val NO_TITLE = PanelHeader(PanelTone.TEXT, null)

        fun of(view: DraftView): CardContent? = view.suggestions?.let(::suggestions) ?: view.board?.let(::board) ?: view.heroChoice?.let(::heroChoice)

        private fun suggestions(page: SuggestionsPage) = CardContent(
            PanelPage.SUGGESTIONS,
            PanelHeader(page.tone, page.title),
            buildList {
                page.lead?.let { add(PanelBlock.Note(it)) }
                if (page.rows.isNotEmpty()) add(PanelBlock.Rows(page.valueTitle, page.rows))
                page.names.forEach { add(PanelBlock.Names(it)) }
                page.notes.forEach { add(PanelBlock.Note(it)) }
                if (page.canCorrect) add(PanelBlock.Button(PanelButton.CORRECT))
                page.choices?.let {
                    add(PanelBlock.Choice(PanelChoice.MY_RANK, it.myGrade))
                    add(PanelBlock.Choice(PanelChoice.OPPONENT_RANK, it.oppGrade))
                    add(PanelBlock.Choice(PanelChoice.WARFARE, it.rule))
                }
                if (page.canStop) add(PanelBlock.Button(PanelButton.STOP))
            },
        )

        private fun board(page: BoardPage) = CardContent(
            PanelPage.BOARD,
            NO_TITLE,
            buildList {
                page.note?.let { add(PanelBlock.Note(it)) }
                for (side in Side.entries) {
                    add(PanelBlock.Slots(page.sides[side].title, prebans = false, page.sides[side].cards))
                    add(PanelBlock.Slots(Phrase("prebans"), prebans = true, page.sides[side].prebans))
                }
                add(PanelBlock.Choice(PanelChoice.FIRST_PICK, firstPick(page)))
            },
        )

        private fun firstPick(page: BoardPage): ChoiceView {
            val options = page.firstPickOptions.associateWith { ChoiceOption(it.side?.key, PanelText.Words(it.words)) }
            return ChoiceView(page.firstPick, options.values.toList(), options.getValue(page.chosenFirstPick), enabled = true)
        }

        private fun heroChoice(page: HeroChoicePage) = CardContent(
            PanelPage.HERO_CHOICE,
            NO_TITLE,
            buildList {
                add(PanelBlock.Heading(page.title))
                if (page.guesses.isNotEmpty()) add(PanelBlock.Heroes(page.guessTitle, page.guesses))
                add(PanelBlock.Elements(page.elements))
                add(PanelBlock.Roles(page.roles))
                val filtered = page.elements.any { it.chosen } || page.roles.any { it.chosen }
                if (page.heroes.isNotEmpty()) add(PanelBlock.Heroes(null, page.heroes)) else if (filtered) add(PanelBlock.Note(Phrase("no_such_hero")))
                if (page.canClear) add(PanelBlock.Button(PanelButton.CLEAR))
            },
        )
    }
}

enum class LineStyle(val textSp: Float, val rows: Int, val withPicture: Boolean) {
    ONE_ROW(13f, 1, true),
    TWO_ROWS(11f, 2, true),
    TWO_LONG_ROWS(11f, 2, false),
    THREE_LONG_ROWS(11f, 3, false);

    companion object {
        fun fitting(rowsNeeded: (LineStyle) -> Int): LineStyle = entries.firstOrNull { rowsNeeded(it) <= it.rows } ?: THREE_LONG_ROWS
    }
}

fun TurnClock.msToNextSecond(now: Double): Long? {
    if (left(now) == null) return null
    val intoSecond = ((now - start) * 1000).toLong().mod(SECOND_MS)
    return SECOND_MS - intoSecond
}

private const val SECOND_MS = 1000L
