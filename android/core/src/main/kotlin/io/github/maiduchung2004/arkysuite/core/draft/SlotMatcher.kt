package io.github.maiduchung2004.arkysuite.core.draft

import io.github.maiduchung2004.arkysuite.core.image.Img

internal class SlotMatcher(private val matcher: DraftMatcher, private val centre: (DraftLayout) -> Spot) {
    private class Answer(val window: Img, val known: String?, val match: HeroMatch) {
        fun isFor(window: Img, known: String?) = this.known == known && this.window.data.contentEquals(window.data)
    }

    @Volatile private var lastLook = emptyList<Answer>()
    @Volatile private var thisLook = emptyList<Answer>()
    @Volatile private var reused = 0

    fun match(canon: Img, known: String?): HeroMatch {
        val window = matcher.window(canon, centre(DraftLayout.forWidth(canon.width)))
        val fromThisLook = thisLook.firstOrNull { it.isFor(window, known) }
        val earlier = fromThisLook ?: lastLook.firstOrNull { it.isFor(window, known) }
        if (earlier != null) reused++
        val answer = earlier ?: Answer(window, known, matcher.match(window, known))
        if (fromThisLook == null) thisLook = (thisLook + answer).takeLast(MOST_CUTS)
        return answer.match
    }

    fun endLook(): Int {
        lastLook = thisLook
        thisLook = emptyList()
        return reused.also { reused = 0 }
    }

    private companion object {
        const val MOST_CUTS = 3
    }
}
