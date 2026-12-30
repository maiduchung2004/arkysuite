package io.github.maiduchung2004.arkysuite.core.draft

import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max

class DraftAdvisor(private val model: DraftModel, private val heroes: HeroList) : DraftAdviser {
    constructor(assets: DraftAssets) : this(assets.model, assets.heroes)

    private val size = model.size
    private val banRate = DoubleArray(size) { (model.banned[it] + 5.0) / (model.bannable[it] + 20.0) }

    private inner class Situation(context: MatchContext) {
        val grades = BySide(gradeRow(context.myGrade), gradeRow(context.oppGrade))
        val rule: Int? = model.rules.indexOf(context.rule).takeIf { it >= 0 }
        val owned = BooleanArray(size) { context.owned.isEmpty() || model.codes[it] in context.owned }
        val ownsEveryHero = owned.all { it }

        private fun gradeRow(grade: String?): Int? = model.grades.indexOf(grade).takeIf { it >= 0 }
    }

    private class Seat(val role: PickRole, val cards: Int, val mine: List<Int>, val theirs: List<Int>, val prebans: List<Int>, val grade: Int?)

    private class Choices(val logits: DoubleArray, val share: DoubleArray, val strength: DoubleArray, val score: DoubleArray, val gain: DoubleArray)

    private class PairTable(
        val heroes: IntArray, val joint: Array<DoubleArray>, val score: Array<DoubleArray>, val first: DoubleArray, val card: Int,
    )

    override fun view(board: Board?, context: MatchContext): DraftAdvice {
        val prebans = board?.let { b -> Side.entries.flatMap { side -> b.prebans[side].filterNotNull() } }.orEmpty()
        val picked = board?.let { b -> Side.entries.sumOf { side -> b.picks[side].count { it != null } } } ?: 0
        if (board == null || board.upcoming || (picked == 0 && prebans.isEmpty() && board.stage == null)) {
            val side = board?.takeIf { it.upcoming }?.firstPick
            val lead = when (side) {
                null -> "preban_note"
                Side.ME -> "preban_note_first"
                Side.OPP -> "preban_note_second"
            }
            return DraftAdvice(AdviceKind.PREBAN, Phrase("preban_title"), Phrase(lead), rows = prebanRows(side)).about(board)
        }
        if (picked > 0 && finished(board)) return DraftAdvice(AdviceKind.PREPARE)
        val noStats = noStatsNote(board)
        val first = board.firstPick ?: return DraftAdvice(AdviceKind.WAIT, Phrase("reading"), notes = listOfNotNull(noStats)).about(board)
        val turn = nextTurn(board) ?: return finalBan(board, PickOrder.roleOf(Side.ME, first), picked, noStats).about(board)
        return turnAdvice(board, first, turn, prebans, Situation(context), noStats).about(board)
    }

    private fun DraftAdvice.about(board: Board?): DraftAdvice =
        if (board == null) this else copy(nextTurn = nextTurn(board), unread = unread(board))

    private fun noStatsNote(board: Board): Phrase? {
        val unknown = Side.entries.flatMap { board.prebans[it] + board.picks[it] }.filterNotNull().distinct().filter { it !in model.index }
        return if (unknown.isEmpty()) null else Phrase("note_no_stats", listOf(unknown.joinToString(", ") { heroes.name(it) }))
    }

    private fun prebanRows(side: Side?): List<AdviceRow> {
        val rate = { row: Int, hero: Int -> model.preban[row, hero].toDouble() }
        val order = DoubleArray(size) { hero ->
            when (side) {
                null -> max(rate(PickRole.FIRST.ordinal, hero), rate(PickRole.SECOND.ordinal, hero))
                Side.ME -> rate(PickRole.FIRST.ordinal, hero)
                Side.OPP -> rate(PickRole.SECOND.ordinal, hero)
            }
        }
        return best(order, PREBAN_SUGGESTIONS).map { hero ->
            val first = rate(PickRole.FIRST.ordinal, hero)
            val second = rate(PickRole.SECOND.ordinal, hero)
            AdviceRow.Preban(model.codes[hero], first, second, DraftNumbers.percent(first), DraftNumbers.percent(second))
        }
    }

    private fun finalBan(board: Board, role: PickRole, picked: Int, noStats: Phrase?): DraftAdvice {
        val rows = if (picked == Side.entries.size * CARDS) banRows(role, board.picks.me, board.picks.opp) else null
        if (rows != null) return DraftAdvice(AdviceKind.BAN, Phrase("final_ban"), Phrase("note_ban"), listOfNotNull(noStats), rows)
        val unknown = if (picked == Side.entries.size * CARDS) null else Phrase("note_unknown")
        return DraftAdvice(AdviceKind.WAIT, Phrase("final_ban"), notes = listOfNotNull(unknown, noStats))
    }

    private fun turnAdvice(
        board: Board, first: Side, turn: PickTurn, prebans: List<String>, situation: Situation, noStats: Phrase?,
    ): DraftAdvice {
        val mine = turn.side == Side.ME
        val cards = BySide.of { board.picks[it].take(board.picks[it].reachedCards()) }
        val role = PickOrder.roleOf(turn.side, first)
        val seat = seat(role, cards[turn.side], cards[turn.side.other], prebans, situation.grades[turn.side])
        var rows = emptyList<AdviceRow>()
        var mates = emptyList<List<String>>()
        var matesTitle: Phrase? = null
        if (seat.cards < CARDS) {
            val choices = choices(seat, situation.rule)
            rows = pickRows(seat, choices, if (mine) situation.owned else null)
            val pairs = if (mine && rows.isNotEmpty()) pairTable(seat, choices, situation) else null
            if (pairs != null) {
                mates = pairsWith(pairs, model.index.getValue(rows[0].hero))
                matesTitle = Phrase("mates_of", listOf(heroes.name(rows[0].hero)))
            } else if (mine && seat.cards == turn.card && PickStep(role, turn.card - 1) in PAIR_STARTS) {
                val last = cards.me.last()!!
                mates = partners(last, seat, situation).map { listOf(it) }
                matesTitle = Phrase("best_with", listOf(heroes.name(last)))
            }
        }
        val notes = ArrayList<Phrase>()
        val cardsOnBoard = cards.me.size + cards.opp.size
        if (null in cards.me || null in cards.opp || (board.stage != null && cardsOnBoard < turn.number - 1)) notes += Phrase("note_unknown")
        if (Side.entries.any { null in board.prebans[it] }) {
            notes += Phrase(if (board.stage?.picker != null) "note_prebans_missing" else "note_prebans")
        }
        if (turn.card == PickOrder.GUARD && mine) notes += Phrase("note_guard")
        if (rows.isEmpty()) notes += Phrase(if (mine) "note_none_mine" else "note_no_data")
        if (noStats != null) notes += noStats
        val who = if (mine) "turn_me" else "turn_opp"
        val title = if (PickStep(role, turn.card) in PAIR_STARTS) {
            Phrase("${who}_two", listOf("${turn.number}", "${turn.number + 1}"))
        } else {
            Phrase("${who}_one", listOf("${turn.number}"))
        }
        return DraftAdvice(
            if (mine) AdviceKind.PICK else AdviceKind.OPP_PICK, title,
            if (rows.isEmpty()) null else Phrase(if (mine) "order_line" else "note_opp"), notes, rows, mates, matesTitle,
            if (mine) emptyList() else replies(seat(role.other, cards.me, cards.opp, prebans, situation.grades.me), cards.opp.size, situation),
        )
    }

    private fun ids(codes: List<String?>): List<Int> = codes.mapNotNull { model.index[it] }

    private fun seat(role: PickRole, mine: List<String?>, theirs: List<String?>, prebans: List<String>, grade: Int?): Seat =
        Seat(role, mine.size, ids(mine), ids(theirs), ids(prebans), grade)

    private fun allyRow(hero: Int): Int = DraftModel.PICK_STEPS + hero
    private fun enemyRow(hero: Int): Int = DraftModel.PICK_STEPS + size + hero
    private fun prebanRow(hero: Int): Int = DraftModel.PICK_STEPS + 2 * size + hero
    private fun gradeRow(grade: Int): Int = DraftModel.PICK_STEPS + 3 * size + grade
    private fun ruleRow(rule: Int): Int = gradeRow(model.grades.size) + rule

    private fun DoubleArray.addPickRow(row: Int) {
        val from = row * size
        for (hero in indices) this[hero] += model.pick.values[from + hero].toDouble()
    }

    private fun logits(seat: Seat, card: Int, rule: Int?): DoubleArray {
        val z = DoubleArray(size)
        z.addPickRow(PickOrder.numberOf(seat.role, card) - 1)
        seat.mine.forEach { z.addPickRow(allyRow(it)) }
        seat.theirs.forEach { z.addPickRow(enemyRow(it)) }
        seat.prebans.distinct().forEach { z.addPickRow(prebanRow(it)) }
        seat.grade?.let { z.addPickRow(gradeRow(it)) }
        rule?.let { z.addPickRow(ruleRow(it)) }
        for (gone in listOf(seat.mine, seat.theirs, seat.prebans)) for (hero in gone) z[hero] = Double.NEGATIVE_INFINITY
        return z
    }

    private fun softmax(logits: DoubleArray): DoubleArray {
        val top = logits.max()
        val out = DoubleArray(logits.size) { exp(logits[it] - top) }
        val sum = out.sum()
        for (at in out.indices) out[at] /= sum
        return out
    }

    private fun sigmoid(z: Double): Double = 1 / (1 + exp(-z))

    private fun orderScore(share: Double, gain: Double): Double = ln(max(share, SMALLEST_SHARE)) + PICK_WIN_WEIGHT * ln(sigmoid(gain))

    private fun choices(seat: Seat, rule: Int?): Choices {
        val logits = logits(seat, seat.cards, rule)
        val share = softmax(logits)
        val win = model.fiveCards
        val strength = DoubleArray(size) { hero ->
            win.hero[hero].toDouble() + seat.mine.sumOf { win.ally[hero, it].toDouble() } + seat.theirs.sumOf { win.enemy[hero, it].toDouble() }
        }
        val mean = share.indices.sumOf { share[it] * strength[it] }
        val gain = DoubleArray(size) { strength[it] - mean }
        val score = DoubleArray(size) { if (share[it] >= MIN_SHARE) orderScore(share[it], gain[it]) else Double.NEGATIVE_INFINITY }
        return Choices(logits, share, strength, score, gain)
    }

    private fun best(values: DoubleArray, count: Int): List<Int> =
        values.indices.filter { values[it] > Double.NEGATIVE_INFINITY }.sortedByDescending { values[it] }.take(count)

    private fun onlyOwned(score: DoubleArray, owned: BooleanArray?): DoubleArray =
        if (owned == null) score else DoubleArray(size) { if (owned[it]) score[it] else Double.NEGATIVE_INFINITY }

    private fun sampleOf(matches: Int): Phrase? = when {
        matches < MIN_PAIR -> Phrase("sample_none")
        matches < MIN_DETAIL -> Phrase("sample_low")
        else -> null
    }

    private fun threatOf(winChange: Double): Phrase = Phrase(
        when {
            winChange >= HIGH_THREAT -> "threat_high"
            winChange >= WORTH -> "threat_medium"
            else -> "threat_low"
        },
    )

    private fun pickRows(seat: Seat, choices: Choices, owned: BooleanArray?): List<AdviceRow> {
        val meanPush = HashMap<Int, Double>()
        val meanOf = { row: Int -> meanPush.getOrPut(row) { choices.share.indices.sumOf { choices.share[it] * model.pick[row, it].toDouble() } } }
        return best(onlyOwned(choices.score, owned), SUGGESTIONS).map { hero ->
            val winChange = sigmoid(choices.gain[hero]) - 0.5
            val matches = model.heroMatches[hero]
            AdviceRow.Pick(
                model.codes[hero], choices.share[hero], winChange, DraftNumbers.change(winChange), matches, sampleOf(matches),
                threatOf(winChange), strongestReason(hero, seat, meanOf),
            )
        }
    }

    private class Reason(val push: Double, val key: String, val hero: String)

    private fun strongestReason(hero: Int, seat: Seat, meanOf: (Int) -> Double): Phrase? {
        fun reasons(key: String, others: List<Int>, rowOf: (Int) -> Int, matches: IntTable) = others
            .map { other -> Reason(model.pick[rowOf(other), hero] - meanOf(rowOf(other)), key, model.codes[other]) to matches[hero, other] }
            .filter { (reason, seen) -> reason.push > WORTH_SAYING && seen >= MIN_PAIR }.map { it.first }
        val found = reasons("fits_with", seat.mine, ::allyRow, model.allyMatches) + reasons("fits_against", seat.theirs, ::enemyRow, model.enemyMatches)
        val strongest = found.maxWithOrNull(compareBy<Reason> { it.push }.thenBy { it.key }.thenBy { it.hero }) ?: return null
        return Phrase(strongest.key, listOf(heroes.name(strongest.hero)))
    }

    private fun afterPicking(logits: DoubleArray, hero: Int): DoubleArray {
        val z = logits.copyOf()
        z.addPickRow(allyRow(hero))
        z[hero] = Double.NEGATIVE_INFINITY
        return softmax(z)
    }

    private fun pairTable(seat: Seat, choices: Choices, situation: Situation): PairTable? {
        if (PickStep(seat.role, seat.cards) !in PAIR_STARTS) return null
        val nextLogits = logits(seat, seat.cards + 1, situation.rule)
        val second = HashMap<Int, DoubleArray>()
        val secondAfter = { hero: Int -> second.getOrPut(hero) { afterPicking(nextLogits, hero) } }
        val pool = java.util.TreeSet<Int>()
        val starters = best(choices.score, PAIR_POOL)
        pool += starters
        starters.forEach { pool += best(secondAfter(it), PAIR_MATES) }
        if (!situation.ownsEveryHero) {
            val ownStarters = best(onlyOwned(choices.score, situation.owned), PAIR_POOL)
            pool += ownStarters
            for (hero in ownStarters) {
                val share = secondAfter(hero)
                pool += best(DoubleArray(size) { if (situation.owned[it]) share[it] else 0.0 }, PAIR_MATES)
            }
        }
        val c = pool.filter { choices.logits[it] > Double.NEGATIVE_INFINITY }.toIntArray()
        val oneWay = Array(c.size) { i -> secondAfter(c[i]).let { share -> DoubleArray(c.size) { j -> choices.share[c[i]] * share[c[j]] } } }
        val joint = Array(c.size) { i -> DoubleArray(c.size) { j -> oneWay[i][j] + oneWay[j][i] } }
        val strength = Array(c.size) { i ->
            DoubleArray(c.size) { j -> choices.strength[c[i]] + choices.strength[c[j]] + model.fiveCards.ally[c[i], c[j]].toDouble() }
        }
        var weight = 0.0
        var weighted = 0.0
        for (i in c.indices) for (j in i + 1 until c.size) {
            weight += joint[i][j]
            weighted += joint[i][j] * strength[i][j]
        }
        val mean = weighted / weight
        val score = Array(c.size) { i ->
            DoubleArray(c.size) { j ->
                val usable = j > i && situation.owned[c[i]] && situation.owned[c[j]]
                if (usable) orderScore(joint[i][j], strength[i][j] - mean) else Double.NEGATIVE_INFINITY
            }
        }
        return PairTable(c, joint, score, choices.share, seat.cards)
    }

    private fun pairsWith(table: PairTable, hero: Int): List<List<String>> {
        val c = table.heroes
        val heroIndex = c.indexOf(hero)
        if (heroIndex < 0) return emptyList()
        // Scores use the upper triangle. Ascending partner indices preserve the tie order.
        val pairs = c.indices.mapNotNull { other ->
            if (other == heroIndex) return@mapNotNull null
            val i = minOf(heroIndex, other)
            val j = maxOf(heroIndex, other)
            if (table.score[i][j] > Double.NEGATIVE_INFINITY) i to j else null
        }.sortedByDescending { (i, j) -> table.score[i][j] }.take(MATES)
            .takeWhile { (i, j) -> table.joint[i][j] >= MIN_PAIR_SHARE }
        val guardAt = PickOrder.GUARD - table.card
        return pairs.map { (i, j) ->
            val importance = { at: Int -> if (guardAt in 0..1) banRate[at] else table.first[at] }
            val (leading, trailing) = if (importance(c[j]) > importance(c[i])) c[j] to c[i] else c[i] to c[j]
            val inCardOrder = if (guardAt == 1) listOf(trailing, leading) else listOf(leading, trailing)
            inCardOrder.map { model.codes[it] }
        }
    }

    private fun partners(code: String, seat: Seat, situation: Situation): List<String> {
        val hero = model.index[code] ?: return emptyList()
        val gone = (seat.mine + seat.theirs + seat.prebans + hero).toSet()
        val lift = DoubleArray(size) { other ->
            val gain = sigmoid(model.fiveCards.ally[other, hero].toDouble()) - 0.5
            val fits = situation.owned[other] && other !in gone && model.allyMatches[other, hero] >= MIN_PAIR && gain >= WORTH
            if (fits) gain else Double.NEGATIVE_INFINITY
        }
        return best(lift, MATES).map { model.codes[it] }
    }

    private fun replies(seat: Seat, theirCards: Int, situation: Situation): List<ReplyAdvice> {
        if (seat.cards >= CARDS) return emptyList()
        val before = PickOrder.STEPS.take(PickOrder.numberOf(seat.role, seat.cards) - 1)
        val unknown = before.count { it.role != seat.role && it.card >= theirCards }
        if (unknown == 0) return emptyList()
        val opponent = Seat(seat.role.other, theirCards, seat.theirs, seat.mine, seat.prebans, situation.grades.opp)
        val first = softmax(logits(opponent, theirCards, situation.rule))
        val likely = first.indices.sortedByDescending { first[it] }.take(REPLY_POOL)
        val own = logits(seat, seat.cards, situation.rule)
        val share = DoubleArray(size)
        var total = 0.0
        fun answerTo(heroes: List<Int>, weight: Double) {
            val z = own.copyOf()
            heroes.forEach { z.addPickRow(enemyRow(it)) }
            heroes.forEach { z[it] = Double.NEGATIVE_INFINITY }
            val answer = softmax(z)
            for (hero in share.indices) share[hero] += weight * answer[hero]
            total += weight
        }
        if (unknown == 1) {
            likely.forEach { answerTo(listOf(it), first[it]) }
        } else {
            val nextLogits = logits(opponent, theirCards + 1, situation.rule)
            val then = likely.map { afterPicking(nextLogits, it) }
            for (a in likely.indices) for (b in a + 1 until likely.size) {
                answerTo(listOf(likely[a], likely[b]), first[likely[a]] * then[a][likely[b]] + first[likely[b]] * then[b][likely[a]])
            }
        }
        for (hero in share.indices) share[hero] /= total
        return best(onlyOwned(share, situation.owned), REPLIES).filter { share[it] >= MIN_SHARE }.map { ReplyAdvice(model.codes[it], share[it]) }
    }

    private fun banRows(role: PickRole, mine: List<String?>, theirs: List<String?>): List<AdviceRow>? {
        val a = ids(mine)
        val b = ids(theirs)
        if (a.size != CARDS || b.size != CARDS) return null
        val share = banShares(role.other, b, a)
        val risk = banShares(role, a, b)
        val bannable = DraftModel.BANNABLE
        val win = DoubleArray(bannable.size) { i -> bannable.indices.sumOf { j -> risk[j] * winAfterBans(role, a, b, bannable[j], bannable[i]) } }
        val mean = share.indices.sumOf { share[it] * win[it] }
        val order = DoubleArray(bannable.size) { ln(max(share[it], SMALLEST_SHARE)) + BAN_WIN_WEIGHT * ln(win[it]) }
        return best(order, bannable.size).map { i ->
            val hero = b[bannable[i]]
            val winChange = win[i] - mean
            val matches = model.heroMatches[hero]
            AdviceRow.Ban(
                model.codes[hero], share[i], winChange, DraftNumbers.change(winChange), matches, sampleOf(matches), win[i],
                DraftNumbers.percent(win[i]), banReason(hero, a),
            )
        }
    }

    private fun banShares(role: PickRole, team: List<Int>, other: List<Int>): DoubleArray = softmax(
        DoubleArray(DraftModel.BANNABLE.size) { j ->
            val hero = team[DraftModel.BANNABLE[j]]
            model.banHero[hero].toDouble() + model.banSlot[role.ordinal, j] +
                team.filter { it != hero }.sumOf { model.banTeam[hero, it].toDouble() } + other.sumOf { model.banOther[hero, it].toDouble() }
        },
    )

    private fun winAfterBans(role: PickRole, mine: List<Int>, theirs: List<Int>, myBan: Int, theirBan: Int): Double {
        val win = model.fourCards
        val a = mine.filterIndexed { at, _ -> at != myBan }
        val b = theirs.filterIndexed { at, _ -> at != theirBan }
        fun together(team: List<Int>) = team.sumOf { x -> team.sumOf { y -> win.ally[x, y].toDouble() } } / 2
        val z = a.sumOf { win.hero[it].toDouble() } - b.sumOf { win.hero[it].toDouble() } +
            a.sumOf { x -> b.sumOf { y -> win.enemy[x, y].toDouble() } } + together(a) - together(b)
        return sigmoid(if (role == PickRole.FIRST) z + win.bias else z - win.bias)
    }

    private fun banReason(hero: Int, mine: List<Int>): Phrase? {
        val harmed = mine.filter { model.enemyMatches[hero, it] >= MIN_PAIR }
            .map { sigmoid(model.fourCards.enemy[hero, it].toDouble()) - 0.5 to it }.maxWithOrNull(compareBy({ it.first }, { it.second }))
        val harm = harmed?.first ?: 0.0
        val first = firstRate(hero)
        if (harm < 2 * WORTH && first != null && first >= OFTEN_FIRST) return Phrase("often_first")
        return if (harmed != null && harm >= WORTH) Phrase("counters", listOf(heroes.name(model.codes[harmed.second]))) else null
    }

    private fun firstRate(hero: Int): Double? =
        if (model.gearMatches[hero] >= MIN_FIRST) model.gearFirst[hero].toDouble() / model.gearMatches[hero] else null

    companion object {
        const val SUGGESTIONS = 5
        const val PREBAN_SUGGESTIONS = 6
        const val MATES = 3
        const val REPLIES = 3
        private const val MIN_PAIR = 30
        private const val MIN_DETAIL = 100
        private const val MIN_FIRST = 30
        private const val WORTH = 0.01
        private const val HIGH_THREAT = 0.05
        private const val OFTEN_FIRST = 0.5
        private const val WORTH_SAYING = 0.1
        private const val REPLY_POOL = 30
        private const val PAIR_POOL = 12
        private const val PAIR_MATES = 4
        private const val MIN_PAIR_SHARE = 0.001
        private const val MIN_SHARE = 0.005
        private const val SMALLEST_SHARE = 1e-12
        private const val PICK_WIN_WEIGHT = 3.0
        private const val BAN_WIN_WEIGHT = 6.0
        private const val STALE = 2.0
        private val PAIR_STARTS: Set<PickStep> = PickOrder.STEPS.zipWithNext().filter { (now, next) -> now.role == next.role }.map { it.first }.toSet()

        fun labelDecidesTheTurn(board: Board): Boolean = board.readAt - board.changedAt > STALE

        fun nextTurn(board: Board): PickTurn? {
            val left = turns(board).filter { board.picks[it.side].reachedCards() <= it.card }
            val next = left.firstOrNull() ?: return null
            val shown = board.stage?.picker
            if (shown == null || next.side == shown || !labelDecidesTheTurn(board)) return next
            return left.firstOrNull { it.side == shown } ?: next
        }

        fun unread(board: Board): List<PickTurn> {
            val turns = turns(board)
            val next = nextTurn(board)
            val lastKnown = turns.lastOrNull { board.picks[it.side][it.card] != null }?.number ?: 0
            val done = if (next == null || board.stage == Stage.BAN || board.stage == Stage.READY) turns.size else max(next.number - 1, lastKnown)
            return turns.take(done).filter { board.picks[it.side][it.card] == null }
        }

        fun finished(board: Board): Boolean = board.stage == Stage.READY ||
            Side.entries.all { board.banned[it] != null && board.picks[it].last() != null }

        private fun turns(board: Board): List<PickTurn> {
            val first = board.firstPick ?: return emptyList()
            return PickOrder.STEPS.mapIndexed { at, step -> PickTurn(PickOrder.sideOf(step.role, first), step.card, at + 1) }
        }
    }
}
