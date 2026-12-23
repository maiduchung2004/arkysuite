package io.github.maiduchung2004.arkysuite.core.draft

enum class DraftSound { TURN, BAN, LOW_TIME }

object DraftGrades {
    val ALL: List<String> = listOf("legend", "emperor", "warlord", "champion", "challenger", "master", "gold")
    private val WITH_WARFARE: List<String> = ALL.take(ALL.indexOf("champion") + 1)

    fun warfareIsBlocked(settings: MatchContext): Boolean =
        listOfNotNull(settings.myGrade, settings.oppGrade).any { it !in WITH_WARFARE }

    fun of(rank: OpponentRank): String? = when (rank) {
        OpponentRank.SILVER -> "gold"
        OpponentRank.MASTER -> "master"
        OpponentRank.PLACEMENT -> null
    }
}

class MatchFollower(initial: MatchContext, private val heroes: HeroList) {
    private class Opponent(val grade: String?, val rule: String?)

    var settings = initial
        private set
    private var followed: TrackedDraft? = null
    private var lobbySeen: Lobby? = null
    private var ended: TrackedDraft? = null
    private var endedOpponent = Opponent(null, null)
    private var endedGradeWasChosen = false
    private var beforeLobby = Opponent(null, null)
    private var gradeWasChosen = initial.oppGrade != null
    private var gradeWasRead: String? = null

    val contextForAdvice: MatchContext
        get() = if (DraftGrades.warfareIsBlocked(settings)) settings.copy(rule = null) else settings

    val settingsToSave: MatchContext
        get() = if (!gradeWasChosen && settings.oppGrade == gradeWasRead) settings.copy(oppGrade = null) else settings

    private val opponent: Opponent get() = Opponent(settings.oppGrade, settings.rule)

    private fun use(opponent: Opponent) {
        settings = settings.copy(oppGrade = opponent.grade, rule = opponent.rule)
    }

    fun follow(live: TrackedDraft?, lobby: Lobby?): List<String> {
        var used = emptyList<String>()
        val before = followed
        if (live !== before) {
            followed = live
            if (before != null) {
                ended = before
                endedOpponent = opponent
                endedGradeWasChosen = gradeWasChosen
                gradeWasChosen = false
                use(Opponent(null, null))
                used = addUsedHeroes(before)
            }
        }
        val old = ended
        if (live != null && old != null) DraftTracker.sameMatch(old.facts(), live.facts())?.let { settle(old, live, it) }
        followLobby(if (live == null) lobby else null)
        useRank(if (live != null) live.opponentRank else lobby?.opponentRank)
        return used
    }

    private fun addUsedHeroes(draft: TrackedDraft): List<String> {
        val reachedFinalBan = draft.stage == Stage.BAN || draft.stage == Stage.READY || Side.entries.all { draft.picks[it].last() != null }
        if (!reachedFinalBan || settings.owned.isEmpty()) return emptyList()
        val new = heroes.newestCodes(draft.picks.me.filterNotNull()).filter { it !in settings.owned }
        settings = settings.copy(owned = settings.owned + new)
        return new
    }

    private fun settle(old: TrackedDraft, live: TrackedDraft, same: Boolean) {
        if (same) {
            gradeWasChosen = gradeWasChosen || endedGradeWasChosen
            old.turn?.takeIf { DraftTracker.sameTurn(old, live) }?.let { live.resumeTurn(it) }
            use(Opponent(endedOpponent.grade ?: settings.oppGrade, endedOpponent.rule ?: settings.rule))
        }
        forgetEnded()
    }

    private fun forgetEnded() {
        ended = null
        endedOpponent = Opponent(null, null)
    }

    private fun followLobby(lobby: Lobby?) {
        val before = lobbySeen
        if (lobby === before) return
        lobbySeen = lobby
        if (followed == null && before != null) leaveLobby()
        if (lobby != null) {
            beforeLobby = opponent
            gradeWasChosen = settings.oppGrade != null
            forgetEnded()
        }
    }

    private fun leaveLobby() {
        use(beforeLobby)
        gradeWasChosen = settings.oppGrade != null
    }

    private fun useRank(rank: OpponentRank?) {
        if (rank == null || gradeWasChosen || (ended != null && endedGradeWasChosen)) return
        val grade = DraftGrades.of(rank)
        if (settings.oppGrade == grade) return
        gradeWasRead = grade
        settings = settings.copy(oppGrade = grade)
    }

    fun chooseMyGrade(grade: String?) {
        settings = settings.copy(myGrade = grade)
    }

    fun chooseOpponentGrade(grade: String?) {
        settings = settings.copy(oppGrade = grade)
        endedOpponent = Opponent(null, endedOpponent.rule)
        gradeWasChosen = grade != null || followed != null || lobbySeen != null || ended != null
    }

    fun chooseRule(rule: String?) {
        settings = settings.copy(rule = rule)
        endedOpponent = Opponent(endedOpponent.grade, null)
    }

    fun chooseHeroes(owned: Set<String>) {
        settings = settings.copy(owned = owned)
    }

    fun sounds(now: Double): List<DraftSound> {
        val draft = followed ?: return emptyList()
        val turn = draft.turn ?: return emptyList()
        val sounds = ArrayList<DraftSound>()
        val call = when (turn.stage) {
            Stage.MY_TURN -> DraftSound.TURN
            Stage.BAN -> DraftSound.BAN
            else -> null
        }
        if (call != null && !turn.called && !maybeCalledBeforeTheBreak(turn, now)) {
            turn.called = true
            sounds += call
        }
        if (!turn.warned && draft.clock()?.low(now) == true) {
            turn.warned = true
            sounds += DraftSound.LOW_TIME
        }
        return sounds
    }

    private fun maybeCalledBeforeTheBreak(turn: DraftTurn, now: Double): Boolean {
        val lost = ended ?: return false
        val old = lost.turn ?: return false
        return old.stage == turn.stage && old.called && now - lost.last < SAME_TURN
    }

    companion object {
        const val SAME_TURN = 60.0
    }
}

fun HeroList.newestCodes(codes: List<String>): List<String> {
    val newest = listed.associate { it.name to it.code }
    return codes.mapNotNull { code -> byCode[code]?.let { newest[it.name] } }.distinct()
}
