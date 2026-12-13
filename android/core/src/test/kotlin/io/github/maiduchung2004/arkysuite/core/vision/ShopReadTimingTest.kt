package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assume
import org.junit.Test

/**
 * Benchmark, not a pass/fail test: measures the time of one full shop read on this JVM (isShop, covered, both
 * popups, connection error, readResources, listPosition, findItem for all three items), in both NCC modes, plus
 * geometry detect + normalize of a 2400 x 1080 capture. Runs only with `gradlew :core:test -Pbench` (and the local
 * fixtures); the normal test run skips it. Restores Ncc.exact and Ncc.parallel afterwards.
 */
class ShopReadTimingTest {
    private fun fullRead(v: RealShopVision, img: Img): Int {
        var n = 0
        if (v.isShop(img)) n++
        if (v.isShopCovered(img)) n++
        if (v.isBuyPopup(img)) n++
        if (v.isRefreshPopup(img)) n++
        if (v.isConnectionError(img)) n++
        val r = v.readResources(img)
        if (r.gold != null) n++
        n += v.listPosition(img).ordinal
        for (item in Item.entries) n += v.findItem(img, item).size
        return n
    }

    @Test
    fun timeFullShopRead() {
        Assume.assumeTrue("benchmark: run with -Pbench", System.getProperty("arkysuite.bench") != null)
        val doc = VisionFixtures.fixturesOrSkip()
        val v = RealShopVision(ShopAssets.shared)
        val shops = doc["images"].arr().map { it.obj() }.filter { it["vision"].obj()["is_shop"] == true }
            .map { VisionFixtures.png(it["base"] as String) }
        val saved = Ncc.exact
        val savedParallel = Ncc.parallel
        try {
            for (exact in listOf(true, false)) {
                Ncc.exact = exact
                repeat(2) { shops.take(10).forEach { fullRead(v, it) } }     // JIT warm-up
                val t0 = System.nanoTime()
                var sink = 0
                for (img in shops) sink += fullRead(v, img)
                val ms = (System.nanoTime() - t0) / 1e6 / shops.size
                // find_item for 3 items and isShop alone (the SPEC budgets)
                val t1 = System.nanoTime()
                for (img in shops) for (item in Item.entries) sink += v.findItem(img, item).size
                val fi = (System.nanoTime() - t1) / 1e6 / shops.size
                val t2 = System.nanoTime()
                for (img in shops) if (v.isShop(img)) sink++
                val shop = (System.nanoTime() - t2) / 1e6 / shops.size
                val parts = linkedMapOf<String, (Img) -> Any?>(
                    "shopMark" to { im -> v.shopMark(im) }, "buyPopup" to { im -> v.isBuyPopup(im) },
                    "refreshPopup" to { im -> v.isRefreshPopup(im) }, "connection" to { im -> v.isConnectionError(im) },
                    "resourceBoxes" to { im -> v.resourceBoxes(im) }, "readResources" to { im -> v.readResources(im) },
                    "coins" to { im -> Ncc.findAll(im, v.assets.coin, v.layout.COIN_REGION, 0.7, 8) },
                    "popupItem x3" to { im -> Item.entries.map { v.popupItemScore(im, it) } },
                )
                val sb = StringBuilder()
                for ((k, f) in parts) {
                    val ts = System.nanoTime()
                    for (img in shops) f(img)
                    sb.append("$k ${"%.1f".format((System.nanoTime() - ts) / 1e6 / shops.size)}; ")
                }
                println("  parts (ms/frame): $sb")
                println("full shop read (${if (exact) "exact" else "pyramid"}, ${shops.size} shop frames, " +
                    "${Runtime.getRuntime().availableProcessors()} cpus): ${"%.1f".format(ms)} ms/frame; " +
                    "findItem x3 ${"%.1f".format(fi)} ms; isShop ${"%.2f".format(shop)} ms [$sink]")
            }
            Ncc.parallel = false
            Ncc.exact = false
            val t0 = System.nanoTime()
            var sink = 0
            for (img in shops) sink += fullRead(v, img)
            println("full shop read (pyramid, single thread): ${"%.1f".format((System.nanoTime() - t0) / 1e6 / shops.size)} ms/frame [$sink]")
        } finally {
            Ncc.exact = saved
            Ncc.parallel = savedParallel
        }
        val geo = doc["geometry"].arr().map { it.obj() }.first { it["name"] == "phone_pillar_2400x1080" }
        val frame = VisionFixtures.pngNoCache(geo["frame"] as String)
        val norm = FrameNormalizer()
        repeat(3) { GeometryDetector.detect(frame, 1.0)?.let { norm.normalize(frame, it) } }
        val t0 = System.nanoTime()
        val n = 10
        repeat(n) { norm.normalize(frame, GeometryDetector.detect(frame, 1.0)!!) }
        println("detect + normalize 2400x1080 -> base frame: ${"%.1f".format((System.nanoTime() - t0) / 1e6 / n)} ms")
    }
}
