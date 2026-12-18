package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.vision.MiniJson
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.arr
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.int
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.num
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures.obj
import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * RealForgeVision against forge.py Vision on the local calib frames (idle-forge/calib/regressions: the 2400x1080 phone
 * frames of calib_sets.json 'phone_expected', normalised to 1200x540 like FrameNormalizer, and the old 966x543 'user'
 * frames brought to the base size; both like
 * build_assets.to_base, see ForgeCalib.toBase), with forge.py's constants shifted by
 * layout group exactly like ForgeLayout. Expected values: android/tools/export_forge.py expected ->
 * fixtures/forge_expected.json (LOCAL ONLY). Skipped when that file or calib/ is missing. Runs with the exact NCC and
 * with the pyramid. Also: the HSV saturation against cv2 (committed parity/forge_synthetic.json) and the assets.
 */
class ForgeParityTest {

    private val expectedFile = File(VisionFixtures.fixturesDir, "forge_expected.json")

    @Suppress("UNCHECKED_CAST")
    private fun doc(): Map<String, Any?> {
        ForgeCalib.orSkip()
        org.junit.Assume.assumeTrue(
            "fixtures/forge_expected.json missing: run idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py expected",
            expectedFile.isFile)
        return MiniJson.parse(expectedFile.readText(Charsets.UTF_8)) as Map<String, Any?>
    }

    @Test
    fun parityExact() = run(exact = true)

    @Test
    fun parityPyramid() = run(exact = false)

    private fun run(exact: Boolean) {
        val doc = doc()
        val frames = doc["frames"].arr()
        val assets = ForgeAssets.shared
        val fails = ArrayList<String>()
        val warns = ArrayList<String>()
        var checks = 0
        val saved = Ncc.exact
        Ncc.exact = exact
        try {
            for (f in frames) {
                val e = f.obj()
                val rel = e["file"] as String
                val full = ForgeCalib.full(rel)
                if (full.md5() != e["md5_full"]) warns.add("$rel: decoded PNG differs from cv2.imdecode")
                val img = ForgeCalib.base(rel)
                if (img.width != e["w"].int()) fails.add("$rel: width ${img.width} vs ${e["w"]}")
                if (img.md5() != e["md5"]) warns.add("$rel: normalised frame differs from cv2.resize INTER_AREA")
                fun check(name: String, got: Any?, want: Any?) {
                    checks++
                    if (got != want) fails.add("$rel $name: kotlin=$got python=$want")
                }
                fun near(name: String, got: Double, want: Any?, tol: Double) {
                    checks++
                    if (want == null || abs(got - want.num()) > tol) fails.add("$rel $name: kotlin=$got python=$want")
                }

                // lock
                val lk = e["lock"].obj()
                val lock = RealForgeVision(assets).lock(img)
                when (lk["status"]) {
                    "locked" -> {
                        check("lock", lock is ForgeLock.Locked, true)
                        if (lock is ForgeLock.Locked && img.width != ForgeLayout.PC_W) {
                            check("lock offsets", listOf(lock.layout.tl, lock.layout.col, lock.layout.r),
                                listOf(lk["tl"].int(), lk["col"].int(), lk["r"].int()))
                        }
                    }
                    "not_forge" -> check("lock", lock is ForgeLock.NotForge, true)
                    else -> check("lock", lock is ForgeLock.Unsupported, true)
                }

                // vision on the session layout
                val u = e["layout"].obj()
                val v = RealForgeVision(assets, ForgeLayout.of(img.width, u["tl"].int(), u["col"].int(), u["r"].int()))
                val x = e["vision"].obj()
                check("screen", v.screen(img)?.id, x["screen"])
                check("popup", v.popup(img)?.id, x["popup"])
                check("tap_close", v.tapClosePoint(img)?.toList(), x["tap_close"]?.arr()?.map { it.int() })
                check("connection", v.isConnectionError(img), x["connection"])
                check("forge_state", v.forgeState(img), x["forge_state"])
                check("storage_full", v.storageFull(img), x["storage_full"])
                check("fever_active", v.feverActive(img), x["fever_active"])
                check("fever_ready", v.feverReady(img), x["fever_ready"])
                check("stamina", v.stamina(img), x["stamina"].int())
                check("tired", v.artenaTired(img), x["tired"])
                check("badge", v.upgradeBadge(img), x["badge"])
                check("dots", v.challengeDots(img), x["dots"].int())
                near("mission_glow", v.missionGlow(img), x["mission_glow"], 1e-6)
                check("mission_claimable", v.missionClaimable(img), x["mission_claimable"])
                check("sell_all_ready", v.sellAllReady(img), x["sell_all_ready"])
                if (x.containsKey("storage_count")) {
                    val want = x["storage_count"]?.arr()?.map { it.int() }
                    val got = v.storageCount(img)?.toList()
                    // a resized frame that differs from cv2's by a pixel may read or not; it never reads another number
                    if (img.md5() == e["md5"] || (got != null && want != null)) check("storage_count", got, want)
                    else if (got != want) warns.add("$rel storage_count: kotlin=$got python=$want (resized frame differs)")
                }
                val bs = v.buttonStyle(img)
                val ebs = x["button_style"].arr()
                near("button mean", bs.mean, ebs[0], 1e-4)
                near("button sat", bs.sat, ebs[1], 1e-4)
                check("button white", bs.white, ebs[2].int())
                check("challenge_button", v.challengeButton(img)?.name?.lowercase(), x["challenge_button"])
                check("price_arrows", v.priceArrows(img).map { it.toList() }, x["price_arrows"].arr().map { p -> p.arr().map { it.int() } })
                check("upgrades_left", v.upgradesLeft(img), x["upgrades_left"])
                check("retry_confirm", v.retryConfirm(img)?.name?.lowercase(), x["retry_confirm"])
                val l = v.layout
                val scores = x["scores"].obj()
                for ((name, region) in listOf("crafting_label" to l.CRAFTING_LABEL_REGION, "upgrade_header" to l.UPGRADE_HEADER_REGION,
                    "tap_close" to l.TAP_CLOSE_REGION, "retry_button" to l.RETRY_REGION, "full_badge" to l.FULL_BADGE_REGION,
                    "fever_100" to l.FEVER_TEXT_REGION)) {
                    val want = scores[name].num()
                    val got = Ncc.best(img, assets[name], region).score
                    // the pyramid may miss a weak best match (FixtureParityTest's noise floor); strong ones must agree
                    if (exact || want >= 0.5) near("score $name", got, want, 1e-4)
                }
            }
            // change detectors (mission_changed / card_changed) on frame pairs (no NCC: same for both modes)
            for (pr in doc["pairs"]?.arr() ?: emptyList()) {
                val e = pr.obj()
                val tag = "${e["before"]} -> ${e["after"]}"
                val a = ForgeCalib.base(e["before"] as String)
                val b = ForgeCalib.base(e["after"] as String)
                val u = e["layout"].obj()
                val v = RealForgeVision(assets, ForgeLayout.of(a.width, u["tl"].int(), u["col"].int(), u["r"].int()))
                val l = v.layout
                fun diff(r: Rect) = v.meanAbsDiff(v.smallGray(b, r), v.smallGray(a, r))
                fun near(name: String, got: Double, want: Any?) {
                    checks++
                    if (want == null || abs(got - want.num()) > 1e-5) fails.add("$tag $name: kotlin=$got python=$want")
                }
                fun check(name: String, got: Any?, want: Any?) {
                    checks++
                    if (got != want) fails.add("$tag $name: kotlin=$got python=$want")
                }
                val sg = v.smallGray(a, l.MISSION_CARD)
                check("small_gray md5", Img(sg.size, 1, 1, ByteArray(sg.size) { sg[it].toByte() }).md5(), e["small_gray_md5"])
                near("mission_diff", diff(l.MISSION_CARD), e["mission_diff"])
                check("mission_changed", v.missionChanged(a, b), e["mission_changed"])
                for (c in e["cards"].arr()) {
                    val cd = c.obj()
                    val ax = cd["ax"].int()
                    near("card $ax region", diff(l.cardRegion(ax)), cd["region"])
                    l.cardStrips(ax).zip(cd["strips"].arr()).forEachIndexed { i, (r, w) -> near("card $ax strip $i", diff(r), w) }
                    check("card $ax changed", v.cardChanged(a, b, ax), cd["changed"])
                }
            }
        } finally {
            Ncc.exact = saved
        }
        println("forge parity (${if (exact) "exact" else "pyramid"}): ${frames.size} frames, $checks checks, ${fails.size} differences")
        warns.forEach { println("  warn: $it") }
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    @Test
    fun saturationMatchesCv2() {
        val f = listOf(File("src/test/resources/parity/forge_synthetic.json"), File("core/src/test/resources/parity/forge_synthetic.json"))
            .firstOrNull { it.isFile }
        val text = f?.readText(Charsets.UTF_8)
            ?: ForgeParityTest::class.java.getResourceAsStream("/parity/forge_synthetic.json")!!.readBytes().toString(Charsets.UTF_8)
        @Suppress("UNCHECKED_CAST")
        val c = (MiniJson.parse(text) as Map<String, Any?>)["hsv_s"].obj()
        val src = c["src"].arr().map { it.int() }
        val want = c["s"].arr().map { it.int() }
        val got = (want.indices).map { RealForgeVision.saturation(src[it * 3], src[it * 3 + 1], src[it * 3 + 2]) }
        assertEquals(want, got)
    }

    @Test
    fun assetsLoad() {
        val a = ForgeAssets.load()
        assertEquals(ForgeAssets.NAMES.toSet(), a.t.keys)
        for ((n, im) in a.t) assertTrue("$n", im.channels == 3 && im.width > 0 && im.height > 0)
        // crop sizes of idle-forge/build_assets.py
        assertEquals(Pair(164, 26), a["title"].let { it.width to it.height })
        assertEquals(Pair(62, 40), a["upgrade_button"].let { it.width to it.height })
        assertEquals(Pair(36, 14), a["mission_word"].let { it.width to it.height })
        assertEquals(Pair(22, 28), a["price_arrow"].let { it.width to it.height })
        assertEquals(Pair(36, 14), a["mission_word_wide"].let { it.width to it.height })
        assertEquals(Pair(24, 24), a["price_coin"].let { it.width to it.height })
        assertEquals(Pair(18, 18), a["upgrade_lock"].let { it.width to it.height })
        assertEquals(Pair(56, 18), a["upgrade_complete"].let { it.width to it.height })
        assertEquals(Pair(188, 20), a["retry_ask"].let { it.width to it.height })
    }
}
