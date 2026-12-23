package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.StopReason

object DraftEnds {
    const val SMALLEST_LONG_SIDE = 960
    const val SMALLEST_SHORT_SIDE = 540
    private val WITH_THE_SCREEN = setOf(StopReason.SCREEN_OFF, StopReason.CAPTURE_STOPPED)

    fun requireReadable(screen: ScreenSize) {
        if (screen.longSide < SMALLEST_LONG_SIDE || screen.shortSide < SMALLEST_SHORT_SIDE) {
            throw BotError(StopReason.TOO_SMALL, listOf("${screen.longSide}"))
        }
    }

    fun of(asked: StopReason?, failure: Throwable?, watched: DraftEnd?): DraftEnd = when {
        asked != null -> DraftEnd(asked, isError = false)
        failure is BotError -> DraftEnd(failure.reason, failure.reason !in WITH_THE_SCREEN, failure)
        failure != null -> DraftEnd(StopReason.UNEXPECTED, isError = true, failure)
        else -> watched ?: DraftEnd(StopReason.USER, isError = false)
    }
}

val DraftEnd.words: Phrase
    get() = Phrase(reason.key, (cause as? BotError)?.args ?: listOfNotNull(cause?.toString()))
