package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.bot.RunWaits

data class RouteStep(val ways: Set<LabyrinthDir>, val go: LabyrinthDir, val talkTo: String? = null) {
    init {
        require(go in ways) { "bad route step ${LabyrinthRoute.dirsText(ways)} -> $go" }
    }
}

class RouteUnexpected(val ways: Set<LabyrinthDir>, val expected: Set<LabyrinthDir>?) :
    Exception(LabyrinthRoute.dirsText(ways))

object LabyrinthRoute {
    const val TALK_TRIES = RunWaits.TAPS

    val TIREL_AREA1: List<RouteStep> = listOf(
        step("NW", LabyrinthDir.N),
        step("NEWS", LabyrinthDir.N),
        step("S", LabyrinthDir.S, talkTo = "Aither"),
        step("NEWS", LabyrinthDir.W),
        step("NEW", LabyrinthDir.W),
        step("E", LabyrinthDir.E),
        step("NEW", LabyrinthDir.N),
    )

    private fun step(ways: String, go: LabyrinthDir, talkTo: String? = null) =
        RouteStep(ways.map { LabyrinthDir.valueOf(it.toString()) }.toSet(), go, talkTo)

    fun dirsText(ways: Set<LabyrinthDir>): String =
        LabyrinthDir.entries.filter { it in ways }.joinToString("") { it.name }.ifEmpty { "-" }
}

class RouteTracker(val steps: List<RouteStep> = LabyrinthRoute.TIREL_AREA1) {
    var index = 0
        private set
    var talkTries = 0
        private set

    val total: Int get() = steps.size
    val done: Boolean get() = index >= steps.size
    val step: RouteStep? get() = steps.getOrNull(index)
    val next: RouteStep? get() = steps.getOrNull(index + 1)

    fun check(ways: Set<LabyrinthDir>): RouteStep {
        val expected = step
        if (expected == null || ways != expected.ways) throw RouteUnexpected(ways, expected?.ways)
        return expected
    }

    fun wantsTalk(bubbleSeen: Boolean): Boolean =
        step?.talkTo != null && bubbleSeen && talkTries < LabyrinthRoute.TALK_TRIES

    fun talked() {
        talkTries++
    }

    fun advance() {
        if (done) throw RouteUnexpected(emptySet(), null)
        index++
        talkTries = 0
    }
}
