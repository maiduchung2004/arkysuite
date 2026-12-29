package io.github.maiduchung2004.arkysuite.core.feedback

object ReportPictures {
    const val MAX_COUNT = 12
    const val MAX_BYTES = 3_000_000L
    private val STOP_PICTURE = Regex("""^\d+_\d+_raw_.*""")

    data class Picture(val runId: String, val name: String, val bytes: Long)

    fun choose(runs: ReportRuns, saved: List<Picture>): List<Picture> {
        val newestFirst = saved.sortedByDescending { it.name }.groupBy { it.runId }
        fun stopOf(id: String): Picture? =
            newestFirst[id]?.let { pictures -> pictures.firstOrNull { STOP_PICTURE.matches(it.name) } ?: pictures.first() }

        val reported = runs.reported ?: return emptyList()
        val wanted = if (runs.explicit) {
            listOfNotNull(stopOf(reported)) + newestFirst[reported].orEmpty()
        } else {
            listOfNotNull(stopOf(reported)) + newestFirst[reported].orEmpty() +
                runs.sent.filter { it != reported }.mapNotNull(::stopOf)
        }
        val chosen = mutableListOf<Picture>()
        var bytes = 0L
        for (picture in wanted.distinct()) {
            if (chosen.size == MAX_COUNT) break
            if (bytes + picture.bytes > MAX_BYTES) continue
            chosen.add(picture)
            bytes += picture.bytes
        }
        return chosen
    }
}
