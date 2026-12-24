package io.github.maiduchung2004.arkysuite.core.draft

enum class PictureAction { DOWNLOAD, RETRY, STOP, DELETE, CHECK }

data class PictureButton(val action: PictureAction, val enabled: Boolean = true)

sealed class PictureLine(val isProblem: Boolean = false) {
    data object Checking : PictureLine()
    data object NotDownloaded : PictureLine()
    data class ToDownload(val files: Int, val bytes: Long) : PictureLine()
    data class Downloading(val have: Int, val total: Int) : PictureLine()
    data class Partial(val have: Int, val total: Int) : PictureLine()
    data class Failed(val files: Int) : PictureLine(isProblem = true)
    data object Limited : PictureLine(isProblem = true)
    data class NoSpace(val bytes: Long) : PictureLine(isProblem = true)
    data class Ready(val files: Int, val bytes: Long) : PictureLine()
    data class Gaps(val heroes: Int) : PictureLine(isProblem = true)
    data object Gone : PictureLine(isProblem = true)
    data object PanelIsOpen : PictureLine()
}

data class PictureProgress(val have: Int, val total: Int)

data class PictureWork(
    val stock: HeroPictureStock? = null,
    val progress: PictureProgress? = null,
    val end: DownloadEnd? = null,
    val mustWait: Boolean = false,
    val panelIsOpen: Boolean = false,
    val checkingAgain: Boolean = false,
) {
    val isLimited: Boolean get() = mustWait && stock?.toDownload?.isNotEmpty() == true
    val isIdle: Boolean get() = stock != null && progress == null && !checkingAgain && !panelIsOpen
}

data class HeroPictureCard(
    val lines: List<PictureLine>,
    val buttons: List<PictureButton>,
    val check: PictureButton? = null,
    val isComplete: Boolean = false,
) {
    val progress: PictureLine.Downloading? get() = lines.firstNotNullOfOrNull { it as? PictureLine.Downloading }

    companion object {
        fun of(work: PictureWork): HeroPictureCard {
            work.progress?.let { return HeroPictureCard(listOf(PictureLine.Downloading(it.have, it.total)), listOf(PictureButton(PictureAction.STOP))) }
            val stock = work.stock ?: return HeroPictureCard(listOf(PictureLine.Checking), emptyList())
            val deletable = stock.present.isNotEmpty()
            val delete = listOf(PictureButton(PictureAction.DELETE, !work.panelIsOpen)).takeIf { deletable }.orEmpty()
            val whyLocked = listOf(PictureLine.PanelIsOpen).takeIf { deletable && work.panelIsOpen }.orEmpty()
            val canCheck = !work.panelIsOpen && !work.checkingAgain
            val check = PictureButton(PictureAction.CHECK, canCheck).takeIf { deletable }
            if (work.checkingAgain) return HeroPictureCard(listOf(PictureLine.Checking), emptyList(), check)
            return HeroPictureCard(
                lines(stock, work) + whyLocked, delete + listOfNotNull(download(stock, work)), check, stock.state == HeroPictureState.READY,
            )
        }

        private fun lines(stock: HeroPictureStock, work: PictureWork): List<PictureLine> {
            val ready = PictureLine.Ready(stock.present.size, stock.presentBytes)
            return when {
                stock.state == HeroPictureState.READY -> listOf(ready)
                stock.state == HeroPictureState.READY_WITH_GAPS -> listOf(ready, PictureLine.Gaps(stock.heroesWithGaps))
                work.isLimited || work.end == DownloadEnd.LIMITED -> listOf(PictureLine.Limited)
                work.end == DownloadEnd.NO_SPACE -> listOf(PictureLine.NoSpace(stock.neededBytes))
                stock.state == HeroPictureState.GONE -> listOf(PictureLine.Gone)
                work.end == DownloadEnd.FAILED -> listOf(PictureLine.Failed(stock.toDownload.size))
                else -> {
                    val now = if (stock.present.isEmpty()) PictureLine.NotDownloaded else PictureLine.Partial(stock.present.size, stock.total)
                    listOf(now, PictureLine.ToDownload(stock.toDownload.size, stock.toDownloadBytes))
                }
            }
        }

        private fun download(stock: HeroPictureStock, work: PictureWork): PictureButton? = when {
            stock.toDownload.isEmpty() -> null
            work.isLimited -> PictureButton(PictureAction.RETRY, enabled = false)
            stock.state == HeroPictureState.GONE || work.end in ENDS_TO_RETRY -> PictureButton(PictureAction.RETRY)
            else -> PictureButton(PictureAction.DOWNLOAD)
        }

        private val ENDS_TO_RETRY = setOf(DownloadEnd.FAILED, DownloadEnd.LIMITED, DownloadEnd.NO_SPACE)
    }
}
