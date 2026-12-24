package io.github.maiduchung2004.arkysuite.core.stats

import io.github.maiduchung2004.arkysuite.core.errors.SavedValues

class SendingQuestion(private val saved: SavedValues, private val choiceKeys: List<String>) {
    val isDue: Boolean
        get() = saved.read(DUE) == true && !hasChosen

    private val hasChosen: Boolean
        get() = choiceKeys.any { saved.read(it) != null }

    fun runEnded() {
        if (!hasChosen) saved.write(mapOf(DUE to true))
    }

    private companion object {
        const val DUE = "ask_sending_due"
    }
}
