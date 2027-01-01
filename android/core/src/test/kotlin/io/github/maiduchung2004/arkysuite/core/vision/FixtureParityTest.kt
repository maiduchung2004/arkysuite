package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.FrameNormalizer
import io.github.maiduchung2004.arkysuite.core.geometry.GeometryDetector
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.ocr.NumberReader
import io.github.maiduchung2004.arkysuite.core.ocr.Segmenter
import io.github.maiduchung2004.arkysuite.core.ocr.Token
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.floats
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.long
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import kotlin.math.abs

class FixtureParityTest {

    @Test
    fun parityExact() = run(exact = true)

    @Test
    fun parityPyramid() = run(exact = false)

    @Test
    fun motionPairs() {
        val doc = VisionFixtures.fixturesOrSkip()
        val v = RealShopVision(ShopAssets.shared)
        val pairs = doc["motion_pairs"].arr()
        val bad = ArrayList<String>()
        for (p in pairs) {
            val m = p.obj()
            val a = v.motionSignature(VisionFixtures.png(m["a_base"] as String))
            val b = v.motionSignature(VisionFixtures.png(m["b_base"] as String))
            val d = v.motionDiff(a, b)
            if (abs(d - m["mean_abs_diff"].num()) > 1e-6 || d >= ShopLayout.STILL_DIFF) bad.add("${m["a"]}: $d vs ${m["mean_abs_diff"]}")
        }
        println("motion pairs: ${pairs.size - bad.size}/${pairs.size} equal")
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
    }

    @Test
    fun wideRulesNeverWrong() {
        val doc = VisionFixtures.fixturesOrSkip()
        val v = RealShopVision(ShopAssets.shared, wide = true)
        val bad = ArrayList<String>()
        val extra = ArrayList<String>()
        var reads = 0
        for (e in doc["images"].arr()) {
            val ent = e.obj()
            val name = "${ent["source"]}/${ent["name"]}"
            val img = VisionFixtures.png(ent["base"] as String)
            val pc = ent["vision"].obj()["read_resources"].obj()
            val truth = ent["truth"]?.obj()
            val rr = v.readResources(img)
            for ((key, got) in listOf("gold" to rr.gold, "skystone" to rr.skystone)) {
                if (got == null) continue
                reads++
                if (got == pc[key].long()) continue
                if (truth?.get(key) != null && truth[key].long() == got) { extra.add("$name $key $got (truth)"); continue }
                if (WIDE_KNOWN_READS["$name $key"] == got) { extra.add("$name $key $got (known)"); continue }
                bad.add("$name: $key $got, PC ${pc[key]}, truth ${truth?.get(key)}")
            }
        }
        println("wide rules: $reads reads, ${extra.size} beyond the PC: $extra")
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
        assertTrue("no read", reads > 0)
    }

    @Test
    fun madeUpNumbersReadLikeThePc() {
        val numbers = VisionFixtures.fixturesOrSkip()["numbers"].arr().map { it.obj() }
        val reader = RealShopVision(ShopAssets.shared).numbers
        val bad = ArrayList<String>()
        val stages = sortedMapOf<String, Int>()
        var viewReads = 0
        for (n in numbers) {
            val img = VisionFixtures.pngNoCache(n["image"] as String)
            val box = VisionFixtures.rect(n["box"])!!
            val once = reader.readOnce(img, box)
            val joined = reader.readOnce(img, box, joined = true)
            val views = NumberReader.HALF_PIXEL_VIEWS.map { (dx, dy) ->
                val (view, viewBox) = NumberReader.halfPixelView(img, box, dx, dy)
                reader.readOnce(view, viewBox)
            }
            viewReads += views.count { it != null }
            val read = reader.read(img, box)
            val got = listOf(once, joined) + views + read
            val pc = (listOf(n["once"], n["joined"]) + n["views"].arr() + n["read"]).map { it.long() }
            if (got != pc) bad.add("${n["image"]}: $got, PC $pc")
            if (read != null && read != n["truth"].long()) bad.add("${n["image"]}: read $read, truth ${n["truth"]}")
            stages.merge(if (once != null) "once" else if (joined != null) "joined" else if (read != null) "views" else "unread", 1, Int::plus)
        }
        val sizes = numbers.groupingBy { it["size"] as String }.eachCount()
        println("made-up numbers: ${numbers.size} on ${sizes.size} sizes, $stages, $viewReads reads on half-pixel views, ${bad.size} different")
        assertTrue(bad.joinToString("\n"), bad.isEmpty())
        assertEquals("$sizes", 15, sizes.size)
        assertTrue("$sizes", sizes.values.all { it >= 20 })
        assertTrue("$viewReads", viewReads > 0)
        assertTrue("$stages", stages.keys.containsAll(listOf("once", "joined")))
    }

    @Test
    fun aFaintCommaIsNoDigit() {
        val frame = VisionFixtures.fixturesOrSkip()["images"].arr().map { it.obj() }
            .firstOrNull { it["name"] == "regressions/shop_top_gold_comma_1792x828.png" }
        assumeTrue("calib picture missing", frame != null)
        val want = Resources(55_284_424L, 5_630L)
        val raw = VisionFixtures.pngNoCache(frame!!["raw"] as String)
        val geometry = checkNotNull(GeometryDetector.detect(raw, 1.0))
        assertEquals(FrameMode.WIDE, geometry.mode)
        assertEquals(want, RealShopVision.forGeometry(ShopAssets.shared, geometry).readResources(FrameNormalizer().normalize(raw, geometry)))
    }

    private class Report(val mode: String) {
        val fails = ArrayList<String>()
        val warns = ArrayList<String>()
        val noise = ArrayList<String>()
        val pyramid get() = mode == "pyramid"
        var checks = 0
        fun check(ok: Boolean, msg: () -> String) {
            checks++
            if (!ok) fails.add(msg())
        }
    }

    private fun run(exact: Boolean) {
        val doc = VisionFixtures.fixturesOrSkip()
        val saved = Ncc.exact
        Ncc.exact = exact
        try {
            val v = RealShopVision(ShopAssets.shared)
            val rep = Report(if (exact) "exact" else "pyramid")
            val images = doc["images"].arr()
            var truthGold = 0; var truthWrong = 0; var truthUnread = 0
            for (e in images) {
                val ent = e.obj()
                val name = "${ent["source"]}/${ent["name"]}"
                val img = VisionFixtures.png(ent["base"] as String)
                rep.check(img.md5() == ent["base_bgr_md5"]) { "$name: decoded md5 differs" }
                compareFrame(v, img, ent["vision"].obj(), name, rep, withVectors = ent["source"] == "ss")
                val truth = ent["truth"]?.obj() ?: continue
                val res = v.readResources(img)
                for ((key, got) in listOf("gold" to res.gold, "skystone" to res.skystone)) {
                    if (!truth.containsKey(key) || truth[key] == null) continue
                    truthGold++
                    when (got) {
                        null -> truthUnread++
                        truth[key].long() -> {}
                        else -> { truthWrong++; rep.fails.add("$name: truth $key ${truth[key]} read $got") }
                    }
                }
                truth["items"]?.obj()?.forEach { (key, avail) ->
                    val hits = v.findItem(img, Item.entries.first { it.key == key })
                    rep.check(hits.isNotEmpty() && hits.any { it.available } == avail) { "$name: truth item $key=$avail, got $hits" }
                }
                (truth["popup_item"] as String?)?.let { key ->
                    val s = v.popupItemScore(img, Item.entries.first { it.key == key })
                    rep.check(s >= ShopLayout.POPUP_ITEM_THRESHOLD) { "$name: popup item $key score $s" }
                }
                (truth["connection_error"] as Boolean?)?.let { want ->
                    rep.check(v.isConnectionError(img) == want) { "$name: connection truth $want" }
                }
            }
            println("[${rep.mode}] ${images.size} frames, ${rep.checks} checks, ${rep.fails.size} failed, ${rep.warns.size} near-tie warnings, " +
                "${rep.noise.size} below-floor noise differences; " +
                "truth reads $truthGold: wrong $truthWrong, unread $truthUnread")
            rep.warns.forEach { println("  warning: $it") }
            if (rep.noise.isNotEmpty()) println("  ${rep.noise.size} below-floor (< $NOISE_FLOOR) best matches differ from exact, e.g. ${rep.noise.first()}")
            rep.fails.take(60).forEach { println("  FAIL: $it") }
            assertTrue("${rep.fails.size} mismatches (first: ${rep.fails.firstOrNull()})", rep.fails.isEmpty())
        } finally {
            Ncc.exact = saved
        }
    }

    companion object {
        val WIDE_KNOWN_READS: Map<String, Long> = listOf("0001_094715_screen", "0002_094717_click_635_254", "0003_094717_screen")
            .associate { "arb/record_20261211_094715/$it.png skystone" to 18_946L }

        const val SCORE_TOL = 2e-3
        const val VEC_TOL = 1e-4
        const val NOISE_FLOOR = 0.65

        internal fun compareFrame(v: RealShopVision, img: Img, x: Map<String, Any?>, name: String, rep: Any, withVectors: Boolean) {
            rep as Report
            val a = v.assets
            val L = v.layout

            fun matchOk(label: String, got: Match, want: Map<String, Any?>, score: (Int, Int) -> Double): Boolean {
                val ws = want["score"].num(); val wx = want["x"].int(); val wy = want["y"].int()
                if (rep.pyramid && (got.x != wx || got.y != wy || abs(got.score - ws) > SCORE_TOL) &&
                    ws < NOISE_FLOOR && got.score <= ws + 1e-6) {
                    rep.checks++
                    rep.noise.add("$name: $label ${"%.4f".format(got.score)} at (${got.x},${got.y}) vs exact ${"%.4f".format(ws)} at ($wx,$wy)")
                    return false
                }
                rep.check(abs(got.score - ws) <= SCORE_TOL) { "$name: $label score ${got.score} vs $ws" }
                if (got.x != wx || got.y != wy) {
                    val alt = score(wx, wy)
                    if (abs(got.x - wx) <= 1 && abs(got.y - wy) <= 1 && abs(alt - got.score) <= SCORE_TOL) {
                        rep.warns.add("$name: $label at (${got.x},${got.y}) vs (${wx},$wy), near tie ${got.score} / $alt")
                    } else {
                        rep.fails.add("$name: $label at (${got.x},${got.y}) score ${got.score} vs ($wx,$wy) $ws (ours there $alt)")
                    }
                }
                return true
            }

            fun u8Score(t: Img, region: Rect): (Int, Int) -> Double = { px, py ->
                val m = Ncc.matchMap(img, t, region)
                val rx = px - region.x0; val ry = py - region.y0
                if (rx in 0 until m.width && ry in 0 until m.height) m.get(rx, ry).toDouble() else Double.NaN
            }

            val (sm, bright) = v.shopMarkMatch(img)
            if (matchOk("shop_mark", sm, x["shop_mark"].obj(), u8Score(a.shopMark, L.SHOP_MARK_REGION)))
            rep.check(abs(bright - x["shop_mark"].obj()["bright"].num()) <= SCORE_TOL) { "$name: bright $bright vs ${x["shop_mark"].obj()["bright"]}" }
            rep.check(v.isShop(img) == x["is_shop"]) { "$name: is_shop" }
            rep.check(v.isShopCovered(img) == x["is_shop_covered"]) { "$name: is_shop_covered" }
            rep.check(v.isLoading(img) == x["is_loading"]) { "$name: is_loading" }
            matchOk("buy_popup", v.buyPopupMatch(img), x["buy_popup"].obj(), u8Score(a.buyPopup, L.BUY_POPUP_REGION))
            rep.check(v.isBuyPopup(img) == x["is_buy_popup"]) { "$name: is_buy_popup" }
            matchOk("refresh_popup", v.refreshPopupMatch(img), x["refresh_popup"].obj(), u8Score(a.refreshPopup, L.REFRESH_POPUP_REGION))
            rep.check(v.isRefreshPopup(img) == x["is_refresh_popup"]) { "$name: is_refresh_popup" }
            matchOk("conn_retry", v.connRetryMatch(img), x["conn_retry"].obj(), u8Score(a.connRetry, L.CONN_RETRY_REGION))
            rep.check(ColorChecks.connectionBand(img, L) == x["connection_band"]) { "$name: connection_band" }
            rep.check(ColorChecks.connectionPlain(img, L) == x["connection_plain"]) { "$name: connection_plain" }
            rep.check(v.isConnectionError(img) == x["is_connection_error"]) { "$name: is_connection_error" }

            val (gi, si) = v.resourceIcons(img)
            val rmb = ColorChecks.redMinusBlue(img, L.TOPBAR_REGION.y1)
            val rmbT = ColorChecks.redMinusBlue(a.resGold, a.resGold.height)
            matchOk("res_gold_icon", gi, x["res_gold_icon"].obj()) { px, py ->
                val m = Ncc.matchMap(rmb, rmbT, L.TOPBAR_REGION); m.get(px - L.TOPBAR_REGION.x0, py).toDouble()
            }
            matchOk("res_stone_icon", si, x["res_stone_icon"].obj(), u8Score(a.resStone, L.TOPBAR_REGION))
            val boxes = v.resourceBoxes(img)
            val wb = x["resource_boxes"]?.obj()
            rep.check(if (wb == null) boxes == null else boxes == Pair(VisionFixtures.rect(wb["gold"]), VisionFixtures.rect(wb["stone"]))) {
                "$name: resource_boxes $boxes vs $wb"
            }
            val ocr = x["ocr"].obj()
            for (key in listOf("gold", "stone")) {
                val o = ocr[key]?.obj() ?: continue
                val box = VisionFixtures.rect(o["box"])!!
                val seg = Segmenter.segment(img, box)
                val kinds = seg?.tokens?.joinToString("") { if (it is Token.Digit) "d" else "," } ?: ""
                val ws = o["segment"].obj()
                rep.check(kinds == ws["kinds"]) { "$name: ocr $key kinds '$kinds' vs '${ws["kinds"]}'" }
                val ext = seg?.extent?.let { listOf(it.first.toLong(), it.second.toLong()) }
                rep.check(ext == ws["extent"]) { "$name: ocr $key extent $ext vs ${ws["extent"]}" }
                if (withVectors && seg != null && ws["vectors"] != null) {
                    val digits = seg.tokens.filterIsInstance<Token.Digit>()
                    val wv = ws["vectors"].arr()
                    rep.check(digits.size == wv.size) { "$name: ocr $key vector count" }
                    for ((i, d) in digits.withIndex()) {
                        if (i >= wv.size) break
                        val want = wv[i].floats()
                        var worst = 0.0
                        for (k in want.indices) worst = maxOf(worst, abs(d.vec[k] - want[k]).toDouble())
                        rep.check(worst <= VEC_TOL) { "$name: ocr $key vector $i max |d| $worst" }
                    }
                }
                val knn = v.numbers.readKnnEx(img, box)
                val wk = o["knn"].obj()
                rep.check(knn.value == wk["value"].long() && knn.sure == wk["sure"]) { "$name: ocr $key knn ${knn.value}/${knn.sure} vs $wk" }
                val glyph = v.numbers.glyphs.read(img, box)
                rep.check(glyph == o["glyph"].long()) { "$name: ocr $key glyph $glyph vs ${o["glyph"]}" }
                val read = v.numbers.read(img, box)
                rep.check(read == o["read"].long()) { "$name: ocr $key read $read vs ${o["read"]}" }
            }
            val rr = v.readResources(img)
            val wr = x["read_resources"].obj()
            rep.check(rr.gold == wr["gold"].long() && rr.skystone == wr["skystone"].long()) { "$name: read_resources $rr vs $wr" }

            val items = x["items"].obj()
            for (item in Item.entries) {
                val wi = items[item.key].obj()
                val fa = v.itemMatches(img, item)
                val wfa = wi["find_all"].arr()
                rep.check(fa.size == wfa.size) { "$name: ${item.key} find_all count ${fa.size} vs ${wfa.size}" }
                for ((i, m) in fa.withIndex()) {
                    if (i >= wfa.size) break
                    val w = wfa[i].obj()
                    rep.check(m.x == w["x"].int() && m.y == w["y"].int() && abs(m.score - w["score"].num()) <= SCORE_TOL) {
                        "$name: ${item.key} find_all[$i] $m vs $w"
                    }
                }
                val fi = v.findItem(img, item)
                val wfi = wi["find_item"].arr()
                rep.check(fi.size == wfi.size) { "$name: ${item.key} find_item count" }
                for ((i, h) in fi.withIndex()) {
                    if (i >= wfi.size) break
                    val w = wfi[i].obj()
                    rep.check(h.buyY == w["buy_y"].int() && h.available == w["available"] && abs(h.score - w["score"].num()) <= SCORE_TOL) {
                        "$name: ${item.key} find_item[$i] $h vs $w"
                    }
                }
                val ps = v.popupItemScore(img, item)
                val wps = wi["popup_item_score"].num()
                if (rep.pyramid && abs(ps - wps) > SCORE_TOL && wps < NOISE_FLOOR && ps <= wps + 1e-6) {
                    rep.noise.add("$name: ${item.key} popup_item_score ${"%.4f".format(ps)} vs exact ${"%.4f".format(wps)}")
                } else rep.check(abs(ps - wps) <= SCORE_TOL) { "$name: ${item.key} popup_item_score $ps vs ${wi["popup_item_score"]}" }
            }
            val coins = v.coins(img)
            val wc = x["coins"].arr()
            rep.check(coins.map { Pair(it.x, it.y) } == wc.map { Pair(it.obj()["x"].int(), it.obj()["y"].int()) }) { "$name: coins $coins vs $wc" }
            for ((i, c) in coins.withIndex()) if (i < wc.size) {
                rep.check(abs(c.score - wc[i].obj()["score"].num()) <= SCORE_TOL) { "$name: coin $i score" }
            }
            rep.check(v.listPosition(img).name.lowercase() == x["list_position"]) { "$name: list_position ${v.listPosition(img)} vs ${x["list_position"]}" }
            val rs = v.rowStates(img).mapKeys { it.key.toString() }
            rep.check(rs == x["row_states"].obj()) { "$name: row_states $rs vs ${x["row_states"]}" }
            val ri = v.rowIcons(img).map { (k, im) -> k.toString() to im.data.sumOf { (it.toInt() and 0xFF).toLong() } }.toMap()
            rep.check(ri == x["row_icons"].obj()) { "$name: row_icons $ri vs ${x["row_icons"]}" }
            val ms = v.motionSignature(img).sumOf { it.toLong() }
            rep.check(ms == x["motion_small"].obj()["sum"].long()) { "$name: motion_small $ms vs ${x["motion_small"]}" }
        }

        internal fun newReport(mode: String): Any = Report(mode)
        internal fun failures(rep: Any): List<String> = (rep as Report).fails
        internal fun warnings(rep: Any): List<String> = (rep as Report).warns
    }
}
