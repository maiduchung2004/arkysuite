package io.github.maiduchung2004.arkysuite.core.draft

data class PanelFacts(
    val state: PanelState,
    val board: Board?,
    val advice: DraftAdvice,
    val settings: MatchContext,
    val followed: TrackedDraft?,
    val nothingReadable: Boolean,
)

class DraftPanel(private val heroes: HeroList, private val rules: List<String>) {
    private var page: PanelPage? = null
    private var slot: DraftSlot? = null
    private var element: HeroElement? = null
    private var role: HeroRole? = null
    private var draftOnPage: TrackedDraft? = null

    val chosenSlot: DraftSlot? get() = slot

    fun open(facts: PanelFacts) {
        if (page != null || facts.state in HIDDEN) return
        page = if (facts.nothingReadable) PanelPage.BOARD else PanelPage.SUGGESTIONS
    }

    fun close() {
        page = null
        slot = null
    }

    fun openBoard(facts: PanelFacts) {
        if (page != null && facts.followed != null) page = PanelPage.BOARD
    }

    fun openSlot(slot: DraftSlot) {
        if (page != PanelPage.BOARD) return
        page = PanelPage.HERO_CHOICE
        this.slot = slot
        element = null
        role = null
    }

    fun back() {
        page = when (page) {
            PanelPage.HERO_CHOICE -> PanelPage.BOARD
            PanelPage.BOARD -> PanelPage.SUGGESTIONS
            else -> page
        }
        slot = null
    }

    fun press(pressed: HeroElement) {
        element = pressed.takeIf { it != element }
    }

    fun press(pressed: HeroRole) {
        role = pressed.takeIf { it != role }
    }

    fun show(facts: PanelFacts): DraftView {
        if (facts.state in HIDDEN) close()
        if (facts.followed !== draftOnPage) {
            draftOnPage = facts.followed
            slot = null
            if (page != null) page = PanelPage.SUGGESTIONS
        }
        val inTurn = facts.state in TURN_TONES
        val zone = when {
            facts.state in HIDDEN -> null
            page != null -> if (inTurn) PanelZone.DRAFT_CARD else PanelZone.PRE_DRAFT_CARD
            else -> if (inTurn) PanelZone.LINE else PanelZone.BUBBLE
        }
        return DraftView(
            facts.state, zone, StatusDot.WATCHING,
            canDrag = facts.state == PanelState.WATCHING && page == null,
            clock = if (inTurn) facts.followed?.clock() else null,
            line = if (inTurn) line(facts) else null,
            page = page,
            suggestions = if (page == PanelPage.SUGGESTIONS) suggestions(facts) else null,
            board = if (page == PanelPage.BOARD) boardPage(facts) else null,
            heroChoice = if (page == PanelPage.HERO_CHOICE) heroChoice(facts) else null,
        )
    }

    private fun cell(code: String): HeroCell = HeroCell(code, heroes.name(code))

    private fun line(facts: PanelFacts): LineView {
        val advice = facts.advice
        val best = advice.rows.firstOrNull()?.hero?.let(::cell)
        val finalBan = facts.state == PanelState.FINAL_BAN
        val key = when {
            facts.nothingReadable -> null
            finalBan -> "line_ban".takeIf { advice.kind == AdviceKind.BAN }
            advice.kind == AdviceKind.PICK -> "line_pick"
            advice.kind == AdviceKind.OPP_PICK -> "line_threat"
            else -> null
        }
        val words = when {
            key != null -> if (best == null) Phrase("line_none") else Phrase(key, listOf(best.name))
            facts.nothingReadable || (finalBan && somethingIsUnknown(facts)) -> Phrase("unread")
            finalBan -> Phrase("line_none")
            else -> Phrase("reading")
        }
        val turn = when (facts.state) {
            PanelState.MY_TURN -> "stage_my_turn"
            PanelState.OPP_TURN -> "stage_opp_turn"
            else -> "stage_ban"
        }
        return LineView(TURN_TONES.getValue(facts.state), Phrase(turn), best.takeIf { key != null }, words, facts.nothingReadable)
    }

    private fun somethingIsUnknown(facts: PanelFacts): Boolean {
        val board = facts.board ?: return true
        return board.firstPick == null || Side.entries.any { null in board.picks[it] }
    }

    private fun suggestions(facts: PanelFacts): SuggestionsPage {
        val advice = facts.advice
        val finalBan = facts.state == PanelState.FINAL_BAN
        val shown = !finalBan || advice.kind == AdviceKind.BAN
        val rows = if (shown) advice.rows.map { row(it, advice.kind, facts.board?.firstPick) } else emptyList()
        val leadIsTitle = advice.kind == AdviceKind.PREBAN || advice.kind == AdviceKind.BAN
        val beforeDraft = facts.state !in TURN_TONES
        return SuggestionsPage(
            TURN_TONES[facts.state] ?: PanelTone.TEXT,
            if (finalBan) Phrase("final_ban") else advice.title ?: Phrase("reading"),
            advice.lead.takeIf { shown && leadIsTitle },
            Phrase("col_win").takeIf { shown && rows.isNotEmpty() && (advice.kind == AdviceKind.PICK || advice.kind == AdviceKind.BAN) },
            rows,
            if (shown) names(advice) else emptyList(),
            if (shown) listOfNotNull(advice.lead.takeUnless { leadIsTitle }) + notes(advice) else finalBanNotes(facts),
            if (beforeDraft) MatchChoices.of(facts.settings, rules) else null,
            canCorrect = facts.followed != null,
            canStop = beforeDraft,
        )
    }

    private fun notes(advice: DraftAdvice): List<Phrase> =
        advice.notes.map { if (it.key == "note_prebans") Phrase("note_prebans_missing") else it }.distinct()

    private fun finalBanNotes(facts: PanelFacts): List<Phrase> =
        listOfNotNull(Phrase("note_unknown").takeIf { somethingIsUnknown(facts) }) + facts.advice.notes.filter { it.key == "note_no_stats" }

    private fun names(advice: DraftAdvice): List<NamesView> {
        val best = advice.rows.firstOrNull()?.hero
        val mates = advice.mates.mapNotNull { team -> if (team.size == 1) team[0] else team.firstOrNull { it != best } }
        return listOfNotNull(
            advice.matesTitle?.takeIf { mates.isNotEmpty() }?.let { NamesView(it, mates.map(::cell)) },
            advice.replies.takeIf { it.isNotEmpty() }?.let { replies -> NamesView(Phrase("replies_title"), replies.map { cell(it.hero) }) },
        )
    }

    private fun row(row: AdviceRow, kind: AdviceKind, firstPick: Side?): RowView = when (row) {
        is AdviceRow.Preban -> {
            val pickFirst = when (firstPick) {
                Side.ME -> true
                Side.OPP -> false
                null -> row.first >= row.second
            }
            RowView(cell(row.hero), listOf(ToneText(PanelText.Plain(if (pickFirst) row.firstText else row.secondText))), null)
        }
        is AdviceRow.Pick -> if (kind == AdviceKind.OPP_PICK) threatRow(row) else pickRow(row)
        is AdviceRow.Ban -> RowView(
            cell(row.hero), listOfNotNull(row.reason?.let(::words)),
            known(row.sample, ToneText(PanelText.Plain(row.winText), if (row.winChange >= WORTH) PanelTone.GOOD else PanelTone.TEXT)),
        )
    }

    private fun pickRow(row: AdviceRow.Pick): RowView = RowView(
        cell(row.hero), listOfNotNull(row.topReason?.let(::words), row.sample?.let { words(it).copy(tone = PanelTone.WARNING) }),
        known(row.sample, ToneText(PanelText.Plain(row.winChangeText), toneOf(row.winChange))),
    )

    private fun threatRow(row: AdviceRow.Pick): RowView {
        val threat = known(row.sample, words(row.threat))
        return RowView(cell(row.hero), listOf(ToneText(PanelText.Labelled(Phrase("col_threat"), threat.text), threatTone(row, threat))), null)
    }

    private fun threatTone(row: AdviceRow.Pick, shown: ToneText): PanelTone = when {
        shown == NO_NUMBER -> PanelTone.MUTED
        row.threat.key == "threat_high" -> PanelTone.BAD
        row.threat.key == "threat_medium" -> PanelTone.WARNING
        else -> PanelTone.TEXT
    }

    private fun words(phrase: Phrase): ToneText = ToneText(PanelText.Words(phrase))

    private fun known(sample: Phrase?, value: ToneText): ToneText = if (sample?.key == "sample_none") NO_NUMBER else value

    private fun toneOf(winChange: Double): PanelTone = when {
        winChange >= WORTH -> PanelTone.GOOD
        winChange <= -WORTH -> PanelTone.BAD
        else -> PanelTone.TEXT
    }

    private fun boardPage(facts: PanelFacts): BoardPage {
        val board = facts.board ?: Board()
        val due = DraftAdvisor.unread(board).map { DraftSlot.Pick(it.side, it.card) }.toSet()
        val sides = BySide.of { side ->
            val reached = board.picks[side].reachedCards()
            SideView(
                Phrase("side_${side.key}"),
                board.picks[side].mapIndexed { card, hero -> DraftSlot.Pick(side, card).let { slotView(it, hero, it in due || card < reached) } },
                board.prebans[side].mapIndexed { place, hero -> slotView(DraftSlot.Preban(side, place), hero, true) },
            )
        }
        val options = listOf(FirstPickOption(null, Phrase("first_auto"))) + Side.entries.map { FirstPickOption(it, Phrase("first_${it.key}")) }
        val chosen = facts.followed?.correctedFirstPick
        return BoardPage(
            Phrase("screen_unread").takeIf { facts.nothingReadable }, sides, Phrase("first_${board.firstPick?.key ?: "none"}"), options,
            options.first { it.side == chosen },
        )
    }

    private fun slotView(slot: DraftSlot, hero: String?, due: Boolean): SlotView =
        SlotView(slot, hero?.let(::cell), Phrase("unread").takeIf { hero == null && due })

    private fun heroChoice(facts: PanelFacts): HeroChoicePage? {
        val at = slot ?: return null
        val board = facts.board ?: return null
        val taken = takenFor(at, board)
        val now = board.heroAt(at)
        val guesses = heroes.newestCodes(facts.followed?.guesses(at).orEmpty()).filter { it !in taken && it != now }
        val matching = if (element == null && role == null) emptyList() else heroes.listed(element, role).map { it.code }.filter { it !in taken }
        return HeroChoicePage(
            at, titleOf(at, board), Phrase("guess_first").takeIf { guesses.isNotEmpty() }, guesses.map(::cell),
            HeroElement.entries.map { IconChoice(it, it.key, it.label, it == element) },
            HeroRole.entries.map { IconChoice(it, it.key, it.label, it == role) },
            matching.map(::cell), now != null,
        )
    }

    private fun titleOf(slot: DraftSlot, board: Board): Phrase = when (slot) {
        is DraftSlot.Preban -> Phrase("preban_${slot.side.key}", listOf("${slot.place + 1}"))
        is DraftSlot.Pick -> board.firstPick?.let { first ->
            Phrase("pick_${slot.side.key}", listOf("${PickOrder.numberOf(PickOrder.roleOf(slot.side, first), slot.card)}"))
        } ?: Phrase("card_${slot.side.key}", listOf("${slot.card + 1}"))
    }

    companion object {
        private const val WORTH = 0.01
        private val NO_NUMBER = ToneText(PanelText.Plain("\u2014"), PanelTone.MUTED)
        private val HIDDEN = setOf(PanelState.PREBAN_WINDOW, PanelState.EMPTY_BOARD, PanelState.READY)
        private val TURN_TONES = mapOf(
            PanelState.MY_TURN to PanelTone.ACCENT, PanelState.OPP_TURN to PanelTone.OPPONENT, PanelState.FINAL_BAN to PanelTone.FINAL_BAN,
        )

        fun Board.heroAt(slot: DraftSlot): String? = when (slot) {
            is DraftSlot.Pick -> picks[slot.side][slot.card]
            is DraftSlot.Preban -> prebans[slot.side][slot.place]
        }

        fun takenFor(slot: DraftSlot, board: Board): Set<String> {
            val sidesWithPrebans = if (slot is DraftSlot.Pick) Side.entries else listOf(slot.side)
            val slots = Side.entries.flatMap { side -> (0 until CARDS).map { DraftSlot.Pick(side, it) } } +
                sidesWithPrebans.flatMap { side -> (0 until PREBANS).map { DraftSlot.Preban(side, it) } }
            return slots.filter { it != slot }.mapNotNull { board.heroAt(it) }.toSet()
        }
    }
}
