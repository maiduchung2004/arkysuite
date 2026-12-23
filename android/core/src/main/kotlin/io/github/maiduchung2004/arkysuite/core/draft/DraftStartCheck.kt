package io.github.maiduchung2004.arkysuite.core.draft

enum class DraftStartAnswer {
    OTHER_TOOL_RUNS,
    ONBOARDING,
    CHECKING_PICTURES,
    DOWNLOADING_PICTURES,
    PICTURES_LIMITED,
    PICTURES_GONE,
    ASK_FOR_PICTURES,
    READY,
}

data class DraftStartFacts(
    val otherToolRuns: Boolean,
    val riskAccepted: Boolean,
    val overlayAllowed: Boolean,
    val pictures: PictureWork,
) {
    fun answer(): DraftStartAnswer = when {
        otherToolRuns -> DraftStartAnswer.OTHER_TOOL_RUNS
        !riskAccepted || !overlayAllowed -> DraftStartAnswer.ONBOARDING
        pictures.progress != null -> DraftStartAnswer.DOWNLOADING_PICTURES
        pictures.stock == null -> DraftStartAnswer.CHECKING_PICTURES
        pictures.stock.canStart -> DraftStartAnswer.READY
        pictures.isLimited -> DraftStartAnswer.PICTURES_LIMITED
        pictures.stock.state == HeroPictureState.GONE -> DraftStartAnswer.PICTURES_GONE
        else -> DraftStartAnswer.ASK_FOR_PICTURES
    }
}
