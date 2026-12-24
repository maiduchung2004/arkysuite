package io.github.maiduchung2004.arkysuite.core.draft

import com.sun.management.ThreadMXBean
import io.github.maiduchung2004.arkysuite.core.draft.DraftTestData.Companion.objects
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import java.io.File
import java.lang.management.ManagementFactory
import java.nio.file.Files
import org.junit.Test

class DraftReadTimingTest {
    private val readings = 20
    private val builds = 10

    private fun <T> timed(work: () -> T): Double {
        val start = System.nanoTime()
        work()
        return (System.nanoTime() - start) / 1e6
    }

    private fun report(what: String, times: List<Double>) {
        val sorted = times.sorted()
        fun percentile(share: Double) = sorted[Math.ceil(share * sorted.size).toInt().coerceIn(1, sorted.size) - 1]
        println("%s, %d times: p50 %.1f ms, p99 %.1f ms".format(what, sorted.size, percentile(0.5), percentile(0.99)))
    }

    @Test fun timeOneReadingAndTheTemplates() {
        val names = DraftTestData.jsonValue("pictures").objects().map { it["name"] as String }
        val pictures = names.associateWith { DraftTestData.heroPicture(it) }
        val list = names.map { HeroPicture(it, 1, "") }
        report("build all templates from ${names.size} decoded pictures", List(builds) { timed { DraftTemplates.build(list) { pictures.getValue(it.name) } } })
        val templates = DraftTemplates.build(list) { pictures.getValue(it.name) }
        val folder = Files.createTempDirectory("draft").toFile()
        try {
            val file = File(folder, "templates.bin")
            report("save the templates", List(builds) { timed { templates.save(file, "key") } })
            report("load the templates", List(builds) { timed { DraftTemplates.load(file, "key") } })
        } finally {
            folder.deleteRecursively()
        }
        val parallel = Ncc.parallel
        Ncc.parallel = false
        try {
            for (firstStep in listOf(true, false)) timeReadings(templates, firstStep)
        } finally {
            Ncc.parallel = parallel
        }
    }

    private fun timeReadings(templates: DraftTemplates, firstStep: Boolean) {
        val screens = DraftScreens(DraftTestData.assets)
        lateinit var vision: DraftVision
        report("make the matchers, first step $firstStep", List(3) { timed { vision = DraftVision(templates, DraftTestData.assets, firstStep) } })
        val turns = DraftTestData.json("vision")["frames"].objects().filter { it["stage"] == "my_turn" || it["stage"] == "opp_turn" }
        val canons = turns.take(readings).map { DraftTestData.image(it["canon"] as String) }
        fun read(canon: Img) {
            repeat(2) { vision.endLook() }
            val label = vision.label(canon)
            screens.read(canon, label.stage)
            checkNotNull(vision.read(canon, label, null))
        }
        repeat(2) { canons.take(10).forEach(::read) }
        report("full reading, one thread, first step $firstStep", canons.map { timed { read(it) } })
        println("memory of one full reading, first step $firstStep: ${allocated { canons.forEach(::read) } / canons.size / 1024} KB")
        report("turn label and screens only", canons.map { timed { screens.read(it, vision.label(it).stage) } })
    }

    private fun allocated(work: () -> Unit): Long {
        val threads = ManagementFactory.getThreadMXBean() as ThreadMXBean
        val before = threads.getThreadAllocatedBytes(Thread.currentThread().id)
        work()
        return threads.getThreadAllocatedBytes(Thread.currentThread().id) - before
    }

    @Test fun timeTheAdvice() {
        val adviser = DraftAdvisor(DraftTestData.assets)
        val cases = DraftTestData.json("advisor")["cases"].objects().groupBy { (it["expected"] as Map<*, *>)["kind"] as String }
        for ((kind, boards) in cases) {
            val questions = boards.map { DraftTestData.board(it["board"]) to DraftTestData.context(it["context"]) }
            fun ask() = questions.map { (board, context) -> timed { adviser.view(board, context) } }
            repeat(2) { ask() }
            report("advice of kind $kind", ask())
        }
    }
}
