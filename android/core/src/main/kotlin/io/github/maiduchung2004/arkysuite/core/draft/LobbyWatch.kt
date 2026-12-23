package io.github.maiduchung2004.arkysuite.core.draft

private class Steady<T : Any> {
    var value: T? = null
        private set
    private val repeats = Repeats<T>()

    fun feed(read: T?) {
        if (repeats.count(read) >= EQUAL_READS && read != null) value = read
    }

    private companion object {
        const val EQUAL_READS = 2
    }
}

class Lobby internal constructor(seenAt: Double, screen: PreDraftScreen) {
    var last = seenAt
        internal set
    var screen = screen
        internal set
    var firstPick: Side? = null
        internal set
    var opponentRank: OpponentRank? = null
        internal set
}

class LobbyWatch {
    var lobby: Lobby? = null
        private set
    private var firstPick = Steady<Side>()
    private var rank = Steady<OpponentRank>()

    fun feed(t: Double, seen: ScreenReading) {
        lobby?.takeIf { t - it.last > LOBBY_KEPT }?.let { forget(null) }
        val screen = seen.screen
        val known = lobby
        if (screen != null) {
            val anotherMatch = known != null && screen == PreDraftScreen.VS && (known.screen != PreDraftScreen.VS || t - known.last > VS_AWAY_MAX)
            if (known == null || anotherMatch) forget(Lobby(t, screen))
        }
        firstPick.feed(seen.firstPick)
        rank.feed(seen.rank)
        val current = lobby ?: return
        if (screen != null) {
            current.last = t
            current.screen = screen
        }
        current.firstPick = firstPick.value
        current.opponentRank = rank.value
    }

    fun started(draft: TrackedDraft) {
        val before = lobby
        if (before != null) {
            draft.labelFirstPick = before.firstPick
            draft.opponentRank = before.opponentRank
        } else {
            rank = Steady()
        }
        lobby = null
    }

    fun follow(draft: TrackedDraft) {
        if (lobby == null) rank.value?.let { draft.opponentRank = it }
    }

    private fun forget(next: Lobby?) {
        lobby = next
        firstPick = Steady()
        rank = Steady()
    }

    companion object {
        const val LOBBY_KEPT = 45.0
        const val VS_AWAY_MAX = 5.0
    }
}
