package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.forge.ForgeAssets
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLayout
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLock
import io.github.maiduchung2004.arkysuite.core.forge.ForgeScreen
import io.github.maiduchung2004.arkysuite.core.forge.RealForgeVision
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.RealShopVision
import io.github.maiduchung2004.arkysuite.core.vision.ShopAssets
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * The BlueStacks frames (secret-shop/calib/epic_seven_1.0.1053, idle-forge/calib/native_bs_20261213; LOCAL
 * ONLY, skipped when absent) through the whole :app path: GeometryDetector (Secret Shop: no anchors, the centre 16:9
 * crop; Idle Forge: ForgeLayout.WIDE_ANCHORS, the full width), FrameNormalizer and the vision. Sizes: 960 x 540,
 * 1280 x 720, 1440 x 810, 1600 x 900 and 1920 x 1080 (16:9), 1440 x 1080 (4:3) and 1728 x 1080 (16:10) with the 16:9
 * game picture between bars top and bottom, 2160 / 2340 / 2400 x 1080 (the game fills the screen, the HUD pinned to the
 * edges) and 2520 x 1080 (21:9, the game adds dark side bars of about 76 px). Every size must give the same screen and
 * the same decisions (Secret Shop: the exact gold and Skystone of the game's HUD on every list frame; Idle Forge: only
 * the groups of [forgeSameState], whose game state did not change between sizes), and every tap the
 * bot would send (with its largest random offset) must land on the same spot of the button as on the 16:9 1920 x 1080
 * frame, whose base frame the PC values were measured on (the 80 % tap box is compared pixel by pixel).
 */
class NativeBsFramesTest {

    private fun calibDir(rel: String): File {
        val dir = listOf(File("../../$rel"), File("../$rel"), File(rel)).firstOrNull { it.isDirectory }
        Assume.assumeTrue("$rel missing (local only): skipped", dir != null)
        return dir!!
    }

    private fun calib(tool: String): File =
        calibDir(if (tool == "secret-shop") "$tool/calib/epic_seven_1.0.1053" else "$tool/calib/native_bs_20261213")

    /** kind (file name without the size) -> size -> file. */
    private fun frames(dir: File): Map<String, Map<String, File>> {
        val re = Regex("(.+)_(\\d+x\\d+)\\.png")
        val out = java.util.TreeMap<String, java.util.TreeMap<String, File>>()
        for (f in dir.listFiles()!!.sortedBy { it.name }) {
            val m = re.matchEntire(f.name) ?: continue
            out.getOrPut(m.groupValues[1]) { java.util.TreeMap() }[m.groupValues[2]] = f
        }
        return out
    }

    private class Base(val g: Geometry, val img: Img)

    private fun base(f: File, anchors: Map<String, io.github.maiduchung2004.arkysuite.core.vision.Anchor>): Base =
        base(VisionFixtures.decode(f), f.name, anchors)

    private fun base(full: Img, name: String, anchors: Map<String, io.github.maiduchung2004.arkysuite.core.vision.Anchor>): Base {
        val g = GeometryDetector.detect(full, 1.0, anchors)
        assertNotNull("$name: no geometry", g)
        g!!
        assertTrue("$name: too small ${g.content}", !g.tooSmall)
        // 4:3 / 16:10: the 16:9 picture between the bars, no bar row inside it
        val (w, h) = full.width to full.height
        if (w * 9 < h * 16) {
            assertEquals("$name: content height", Math.round(w * 9.0 / 16).toInt(), g.content.h)
            assertEquals("$name: content top", (h - g.content.h) / 2, g.content.y)
        }
        return Base(g, FrameNormalizer().normalize(full, g))
    }

    /** True when two read summaries match verbatim except for +/-1 px rounding on y coordinates (odd-height letterbox). */
    private fun readsWithin1Px(a: String, b: String): Boolean {
        val re = Regex("\\d+")
        if (re.replace(a, "#") != re.replace(b, "#")) return false
        val na = re.findAll(a).map { it.value.toInt() }.toList()
        val nb = re.findAll(b).map { it.value.toInt() }.toList()
        return na.size == nb.size && na.zip(nb).all { (x, y) -> abs(x - y) <= 1 }
    }

    /** Mean |difference| of two base frames over [r] (all channels). */
    private fun diff(a: Img, b: Img, r: Rect): Double {
        var s = 0L
        var n = 0
        for (y in r.y0 until r.y1) for (x in r.x0 until r.x1) for (c in 0 until 3) {
            s += abs((a.data[(y * a.width + x) * 3 + c].toInt() and 0xFF) - (b.data[(y * b.width + x) * 3 + c].toInt() and 0xFF))
            n++
        }
        return s.toDouble() / n
    }

    /** The 80 % tap box of a button (centre x, centre y, w, h) as a half-open Rect. */
    private fun tapBox(cx: Int, cy: Int, w: Int, h: Int): Rect {
        val hw = ShopLayout.TAP_BOX * w / 2
        val hh = ShopLayout.TAP_BOX * h / 2
        return Rect(Math.floor(cx - hw).toInt(), Math.floor(cy - hh).toInt(), Math.ceil(cx + hw).toInt() + 1, Math.ceil(cy + hh).toInt() + 1)
    }

    // ------------------------------------------------------------------------------------------------ Secret Shop

    /**
     * Gold and Skystone on each Secret Shop list frame group, read by eye off the game's own HUD (the same at every
     * size of a group).
     */
    private val shopBalances = mapOf(
        "shop_top" to (8_364_924L to 3_955L),
        "shop_top_fp_covenant" to (209_799_606L to 19_216L),
        "shop_top_fp_covenant_sold" to (209_597_606L to 19_216L), "shop_top_buy_anim" to (8_363_657L to 3_422L),
        "shop_top_mystic" to (210_281_606L to 19_264L), "shop_top_mystic_sold" to (210_001_606L to 19_264L),
        // a second account (9-digit gold, 5-digit Skystone): the widest numbers of the HUD
        "shop_top_stone5" to (206_554_924L to 19_065L), "shop_bottom_stone5" to (206_554_924L to 19_065L),
        "shop_bottom_fp" to (210_001_606L to 19_255L), "shop_bottom_fp_sold" to (209_983_606L to 19_255L),
        "shop_bottom_fp_covenant" to (209_413_606L to 18_964L),
        "shop_bottom_covenant_sold" to (210_281_606L to 19_285L),
        // Covenant Bookmarks and Friendship Points both bought (rows dim, 0/1)
        "shop_bottom_fp_covenant_sold" to (209_211_606L to 18_964L),
        "shop_bottom_fp_mystic" to (209_211_606L to 18_757L),
        "shop_bottom_fp_mystic_sold" to (208_913_606L to 18_757L),
        // the APK's own run at 1512 x 1080, 13/12: floating panel on the left; after FP bought, then after 3 refreshes
        "shop_top_panel_running" to (205_452_924L to 18_993L),
        "shop_top_panel_stopped" to (205_452_924L to 18_984L),
        // the same list right after, panel closed: 1920 x 1080 and the four tablet sizes
        "shop_top_after_refresh" to (205_452_924L to 18_984L),
        "shop_gold_dark_bg" to (8_346_509L to 3_885L),
        // the APK's own 5-refresh runs, one frame per size (balances only): mini bar running or panel stopped, the
        // merchant's speech bubble, a chat summon banner over the top row (2400) and the buy banner over the list (2520)
        "shop_live_running" to (205_128_924L to 18_912L), "shop_live_running_b" to (205_200_924L to 18_927L),
        "shop_live_bubble" to (205_020_924L to 18_882L), "shop_live_bubble_b" to (204_948_924L to 18_867L),
        "shop_live_bubble_c" to (205_074_924L to 18_897L), "shop_live_chat_banner" to (204_894_924L to 18_852L),
        "shop_live_buy_anim" to (204_822_924L to 18_837L), "shop_live_stopped" to (204_804_924L to 18_834L),
        // 15/12/2026: 15-size top/bottom/covenant + 24-frame drift sequence + before/after buy
        "shop_top_fp" to (210_685_606L to 19_342L), "shop_bottom" to (210_685_606L to 19_342L),
        "shop_top_covenant" to (210_649_606L to 19_288L), "shop_top_covenant_sold" to (210_465_606L to 19_288L),
        "shop_bottom_covenant" to (210_465_606L to 19_285L),
        "shop_top_before_buy" to (210_685_606L to 19_339L), "shop_top_after_buy" to (210_667_606L to 19_339L),
        *(0..23).map { "shop_bottom_drift_%02d".format(it) to (210_685_606L to 19_342L) }.toTypedArray(),
    )

    /** Item rows that must be found (key to buy available) on each list frame group. */
    private val shopItems = mapOf(
        "shop_top_fp" to mapOf(Item.FRIENDSHIP to true),
        "shop_top_covenant" to mapOf(Item.COVENANT to true),
        "shop_bottom_covenant" to mapOf(Item.COVENANT to true),
        "shop_top_fp_covenant" to mapOf(Item.COVENANT to true, Item.FRIENDSHIP to true),
        "shop_top_covenant_sold" to mapOf(Item.COVENANT to false),
        "shop_top_fp_covenant_sold" to mapOf(Item.COVENANT to false, Item.FRIENDSHIP to false),
        "shop_top_mystic" to mapOf(Item.MYSTIC to true),
        "shop_top_mystic_sold" to mapOf(Item.MYSTIC to false),
        "shop_top_stone5" to mapOf(Item.FRIENDSHIP to true),
        "shop_bottom_fp" to mapOf(Item.FRIENDSHIP to true),
        "shop_bottom_fp_sold" to mapOf(Item.FRIENDSHIP to false),
        "shop_bottom_fp_covenant" to mapOf(Item.COVENANT to true, Item.FRIENDSHIP to true),
        "shop_bottom_covenant_sold" to mapOf(Item.COVENANT to false),
        "shop_bottom_fp_covenant_sold" to mapOf(Item.COVENANT to false, Item.FRIENDSHIP to false),
        "shop_bottom_fp_mystic" to mapOf(Item.MYSTIC to true, Item.FRIENDSHIP to true),
        "shop_bottom_fp_mystic_sold" to mapOf(Item.MYSTIC to false, Item.FRIENDSHIP to false),
    )

    /** List frame groups of the second account -> the group of the first one whose list must read the same per size. */
    private val shopSameList = mapOf("shop_top_stone5" to "shop_top")

    /**
     * A real 16:10 tablet (user log: capture 1726 x 1080, geometry 1726x1080:LETTERBOX:0,54,1726,971; the gold read
     * timed out in an old build): every 1728 x 1080 list frame shrunk to exactly 1726 x 1080 with the capture path's
     * own resize (Resize.areaU8) must read the same gold and Skystone through the same geometry and vision.
     */
    @Test
    fun secretShop_tablet1726x1080_readsGoldAndSkystone() {
        val dir = calib("secret-shop")
        val fails = ArrayList<String>()
        var n = 0
        for ((kind, sizes) in frames(dir)) {
            if (!kind.startsWith("shop_top") && !kind.startsWith("shop_bottom")) continue
            val src = sizes["1728x1080"] ?: continue
            val small = Resize.areaU8(VisionFixtures.decode(src), 1726, 1080)
            val b = base(small, "${kind}_1726x1080", emptyMap())
            assertEquals("$kind mode", FrameMode.LETTERBOX, b.g.mode)
            assertEquals("$kind content", IntRect(0, 54, 1726, 971), b.g.content)
            val sv = RealShopVision.forGeometry(ShopAssets.shared, b.g)
            val res = sv.readResources(b.img)
            val (gold, stone) = shopBalances.getValue(kind)
            if (res.gold != gold || res.skystone != stone) fails += "$kind: gold ${res.gold} (want $gold) stone ${res.skystone} (want $stone)"
            if (sv.readResource(b.img, 0, null) != gold) fails += "$kind: gold alone"
            if (sv.readResource(b.img, 1, null) != stone) fails += "$kind: Skystone alone"
            n++
        }
        assertTrue("no 1728 x 1080 list frame", n > 0)
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    /**
     * Other tablet sizes: every tablet list frame (1512 / 1620 / 1726 / 1800 x 1080) shrunk with Resize.areaU8 by a few
     * factors, the ratio kept (1746 x 1048, 1674 x 1048, 1295 x 810, ...), must read the exact gold and Skystone. A
     * double resample blurs more than a real capture; on some of these the base frame reads null (an unsure kNN or
     * glyph digit) and the Gold or Skystone reads in the second HUD band, one capture row down (FrameNormalizer, SPEC.md 2.3).
     */
    @Test
    fun secretShop_tabletFramesShrunk_readGoldAndSkystone() {
        val dir = calib("secret-shop")
        val fails = ArrayList<String>()
        var n = 0
        val tabletSizes = setOf("1512x1080", "1620x1080", "1726x1080", "1800x1080")
        for ((kind, sizes) in frames(dir)) {
            if (kind.startsWith("shop_live_")) continue
            val (gold, stone) = shopBalances[kind] ?: continue
            for ((size, f) in sizes) {
                if (size !in tabletSizes) continue
                val src = VisionFixtures.decode(f)
                for (k in listOf(0.97, 0.93, 0.85, 0.75)) {
                    val w = Math.round(src.width * k).toInt()
                    val h = Math.round(src.height * k).toInt()
                    val b = base(Resize.areaU8(src, w, h), "${kind}_$size->${w}x$h", emptyMap())
                    assertEquals("${kind}_$size->${w}x$h mode", FrameMode.LETTERBOX, b.g.mode)
                    val res = RealShopVision.forGeometry(ShopAssets.shared, b.g).readResources(b.img)
                    if (res.gold != gold || res.skystone != stone) {
                        fails += "${kind}_$size->${w}x$h: gold ${res.gold} (want $gold) stone ${res.skystone} (want $stone)"
                    }
                    n++
                }
            }
        }
        assertTrue("no tablet list frame", n > 0)
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    @Test
    fun secretShop_sameReadsAtEverySize() {
        val dir = calib("secret-shop")
        val v = RealShopVision(ShopAssets.shared)
        val L = ShopLayout.PC
        var checked = 0
        var balances = 0
        val listReads = HashMap<String, String>()
        val report = StringBuilder()
        val fails = ArrayList<String>()
        for ((kind, sizes) in frames(dir)) {
            // a group with one frame only (shop_top_buy_anim): balances only, no other size to compare with
            val ref = sizes["1920x1080"]?.let { base(it, emptyMap()).img }
            var refRead: String? = null
            for ((size, f) in sizes) try {
                val b = base(f, emptyMap())
                val img = b.img
                assertEquals("$kind $size base width", ShopLayout.PC_W, img.width)
                val read = when {
                    kind.startsWith("shop_") -> {
                        // gold and Skystone: the exact HUD value at every size and ratio, read by the vision the
                        // session builds for this geometry (OverlayService); wider than 16:9: the WIDE one, on a
                        // frame with the second HUD phase of FrameNormalizer (SPEC.md 2.3)
                        val sv = RealShopVision.forGeometry(ShopAssets.shared, b.g)
                        val (w, h) = size.split('x').map { it.toInt() }
                        if (w * 9 > h * 16) {
                            assertEquals("$kind $size mode", FrameMode.WIDE, b.g.mode)
                            assertTrue("$kind $size: no second HUD phase", img is WideFrame)
                            assertTrue("$kind $size: not the WIDE vision", sv.wide)
                        } else {
                            assertTrue("$kind $size: WIDE rules on a ${b.g.mode} frame", !sv.wide)
                            // LETTERBOX above scale 1 (a bar row under the picture): the second HUD band, one row down
                            val band = b.g.mode == FrameMode.LETTERBOX && b.g.content.h > b.g.baseH
                            assertEquals("$kind $size: second HUD band", band, img is WideFrame)
                        }
                        val res = sv.readResources(img)
                        val (gold, stone) = shopBalances.getValue(kind)
                        report.append("balance $kind $size: gold ${res.gold} stone ${res.skystone}\n")
                        // the 9-digit Gold at 2400 / 2520 x 1080: unsure "5" on the base phase, read on the other
                        // phase (RealShopVision.readGold, SPEC.md 2.3); 205,488,924 at 1512 x 1080: the first "8" of
                        // "488" at glyph margin 0.038 (< 0.04) on the base frame, read in the band one row down
                        assertEquals("$kind $size gold", gold, res.gold)
                        assertEquals("$kind $size Skystone", stone, res.skystone)
                        // one at a time (ShopBot after a buy): the same
                        assertEquals("$kind $size gold alone", gold, sv.readResource(img, 0, null))
                        assertEquals("$kind $size Skystone alone", stone, sv.readResource(img, 1, null))
                        balances++
                        if (ref == null) {
                            // tablet-only groups (no 1920 x 1080 frame): list screen and items, no size compare
                            if (!kind.startsWith("shop_live_") && size in setOf("1512x1080", "1620x1080", "1726x1080", "1800x1080")) {
                                assertTrue("$kind $size isShop", v.isShop(img))
                                val want = if (kind.startsWith("shop_bottom")) ListPos.BOTTOM else ListPos.TOP
                                assertEquals("$kind $size list", want, v.listPosition(img))
                                for ((item, avail) in shopItems[kind].orEmpty()) {
                                    val hits = v.findItem(img, item)
                                    assertTrue("$kind $size ${item.key}: $hits, want available=$avail",
                                        hits.isNotEmpty() && hits.all { it.available == avail })
                                }
                            }
                            checked++; continue
                        }
                        assertTrue("$kind $size isShop", v.isShop(img))
                        val want = if (kind.startsWith("shop_bottom")) ListPos.BOTTOM else ListPos.TOP
                        assertEquals("$kind $size list", want, v.listPosition(img))
                        for ((item, avail) in shopItems[kind].orEmpty()) {
                            val hits = v.findItem(img, item)
                            assertTrue("$kind $size ${item.key}: $hits, want available=$avail",
                                hits.isNotEmpty() && hits.all { it.available == avail })
                        }
                        // rows by y: the order of the coin search may differ between sizes
                        "coins=${v.coins(img).map { it.y }.sorted()} rows=${v.rowStates(img).toSortedMap()} " +
                            Item.entries.joinToString(" ") { item -> "${item.key}=${v.findItem(img, item).map { it.buyY to it.available }}" }
                    }
                    kind.startsWith("popup_buy") -> {
                        assertTrue("$kind $size isBuyPopup", v.isBuyPopup(img))
                        val items = Item.entries.filter { v.popupItemScore(img, it) >= ShopLayout.POPUP_ITEM_THRESHOLD }
                        val want = Item.entries.firstOrNull { kind.endsWith("_${it.key}") }
                        if (want != null) assertEquals("$kind $size popup item", listOf(want), items)
                        "buy_popup item=$items"
                    }
                    kind == "popup_refresh" -> {
                        assertTrue("$kind $size isRefreshPopup", v.isRefreshPopup(img))
                        "refresh_popup"
                    }
                    else -> continue
                }
                ref!!
                report.append("$kind $size ${b.g.mode} ${b.g.content}: $read\n")
                if (refRead == null) refRead = read
                if (!readsWithin1Px(refRead, read)) {
                    assertEquals("$kind $size reads differ from the other sizes", refRead, read)
                }
                if (kind.startsWith("shop_")) listReads["$kind $size"] = read
                // every fixed button of this screen: its 80 % tap box shows the same pixels as on the 1920 x 1080 frame
                val buttons = when {
                    kind.startsWith("popup_buy") -> listOf(L.BUY_CONFIRM, L.BUY_CANCEL)
                    kind == "popup_refresh" -> listOf(L.REFRESH_CONFIRM, L.REFRESH_CANCEL)
                    else -> listOf(L.REFRESH_BTN)
                }
                for (p in buttons) {
                    val t = L.BUTTON_BOXES.getValue(p)
                    val r = tapBox(t.cx, t.cy, t.w, t.h)
                    val d = diff(img, ref, r)
                    assertTrue("$kind $size button $p box $r differs from 1920x1080 by $d", d <= 12.0)
                }
                if (kind.startsWith("shop")) {
                    for (c in v.coins(img)) {
                        val by = c.y + L.COIN_TO_BUY
                        val r = tapBox(L.BUY_ROW_BOX.cx, by + L.BUY_ROW_BOX.cy, L.BUY_ROW_BOX.w, L.BUY_ROW_BOX.h)
                        if (r.y1 > L.baseH) continue
                        val d = diff(img, ref, r)
                        assertTrue("$kind $size Buy row $by box $r differs from 1920x1080 by $d", d <= 12.0)
                    }
                }
                checked++
            } catch (e: AssertionError) {
                fails.add(e.message ?: e.toString())
            }
        }
        // the second account's list frames: the same rows, Buy buttons and items as the first account's at every size
        // (sizes the first account was captured at; every size of the group itself is checked above)
        var sameList = 0
        for ((kind, other) in shopSameList) for ((size, _) in frames(dir)[kind].orEmpty()) {
            val b = listReads["$other $size"] ?: continue
            val a = listReads["$kind $size"]
            if (a != b) fails.add("$kind $size list reads $a, $other: $b") else sameList++
        }
        if (frames(dir).keys.containsAll(shopSameList.keys) && sameList < 8) fails.add("only $sameList list frames compared")
        println(report)
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("no BlueStacks Secret Shop frame checked", checked > 0)
        assertTrue("only $checked frames", checked >= 110)
        assertTrue("only $balances balance frames", balances >= 72)
    }

    /**
     * The game's "Date Changed" popup at the daily reset (13/12, over the list, floating panel open; 1280 x 720,
     * 1440 x 1080, 1920 x 1080, 2400 x 1080, 2520 x 1080): never the list, a buy / refresh popup or a connection error,
     * so the bot taps nothing on it (its taps check isShop; the connection tap would close it and go to the Lobby) and
     * stops when the wait runs out.
     */
    @Test
    fun secretShop_dateChangedPopup_isNoKnownScreen() {
        val dir = calibDir("calib/game_common/epic_seven_1.0.1053")
        val sizes = frames(dir)["popup_date_changed"].orEmpty()
        Assume.assumeTrue("no popup_date_changed frame", sizes.isNotEmpty())
        val fails = ArrayList<String>()
        for ((size, f) in sizes) {
            val b = base(f, emptyMap())
            val v = RealShopVision.forGeometry(ShopAssets.shared, b.g)
            val got = listOf("isShop" to v.isShop(b.img), "isBuyPopup" to v.isBuyPopup(b.img),
                "isRefreshPopup" to v.isRefreshPopup(b.img), "isConnectionError" to v.isConnectionError(b.img))
            for ((name, hit) in got) if (hit) fails += "$size: $name"
        }
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    // ------------------------------------------------------------------------------------------------ Idle Forge

    private val forgeScreens = mapOf(
        "challenge_popup" to ForgeScreen.CHALLENGE, "crafting_info" to ForgeScreen.CRAFTING,
        "main_lv5_locked" to ForgeScreen.MAIN, "request_daily_locked" to ForgeScreen.REQUEST,
        "request_daily_all_complete" to ForgeScreen.REQUEST, "request_daily_claimable" to ForgeScreen.REQUEST,
        "request_daily_claimed" to ForgeScreen.REQUEST,
        "storage" to ForgeScreen.STORAGE, "upgrade_affordable" to ForgeScreen.UPGRADE,
        "upgrade_unaffordable" to ForgeScreen.UPGRADE, "level_up" to ForgeScreen.LEVELUP,
        "main_fever_ended" to ForgeScreen.MAIN, "main_fever_ready_mission_done" to ForgeScreen.MAIN,
        "date_changed_popup" to ForgeScreen.COVERED,
        "challenge_popup_ready" to ForgeScreen.CHALLENGE, "challenge_battle" to ForgeScreen.CHALLENGE_RUN,
        // the pink anvil of the Challenge intro (template challenge_intro, 13/12; 4:3 and 16:10 frames only)
        "challenge_intro" to ForgeScreen.CHALLENGE_INTRO,
        "challenge_failed" to ForgeScreen.CHALLENGE_FAILED, "challenge_success" to ForgeScreen.CHALLENGE_SUCCESS,
        // "Would you like to try the Promotion Challenge again?" Cancel / Confirm: no template of its own (yet)
        "challenge_retry_confirm" to ForgeScreen.COVERED,
        "level_up_after_promotion" to ForgeScreen.LEVELUP, "level_up_new_crafting" to ForgeScreen.LEVELUP,
        "main_challenge_open_request_dot" to ForgeScreen.MAIN, "main_request_dot" to ForgeScreen.MAIN,
        "main_storage_full" to ForgeScreen.MAIN, "main_fever_active" to ForgeScreen.MAIN,
        "main_fever_active_2" to ForgeScreen.MAIN, "main_fever_active_3" to ForgeScreen.MAIN,
        "main_fever_active_storage_full" to ForgeScreen.MAIN, "main_fever_charging_92" to ForgeScreen.MAIN,
        "main_fever_ended_storage_full" to ForgeScreen.MAIN, "main_fever_ready" to ForgeScreen.MAIN,
        "storage_full" to ForgeScreen.STORAGE,
        // an account at the level cap (13/12, NOTES_bs_20261213.txt)
        "main_n_badges_fever_ready" to ForgeScreen.MAIN, "main_upgrade_arrow_exchange_n" to ForgeScreen.MAIN,
        "main_challenge_blink_bright" to ForgeScreen.MAIN, "main_challenge_blink_dim" to ForgeScreen.MAIN,
        "main_skill_casting" to ForgeScreen.MAIN, "main_skill_casting_2" to ForgeScreen.MAIN,
        "main_fever_active_4" to ForgeScreen.MAIN, "main_fever_active_5" to ForgeScreen.MAIN,
        "main_fever_ending" to ForgeScreen.MAIN,
        "storage_many_items" to ForgeScreen.STORAGE, "challenge_popup_ready_2" to ForgeScreen.CHALLENGE,
        // right after Sell All (the coin ring flying to the gold) and settled: the main screen
        "main_after_sell_coins" to ForgeScreen.MAIN, "main_after_sell_coins_2" to ForgeScreen.MAIN,
        "main_storage_empty" to ForgeScreen.MAIN,
        "upgrade_affordable_2" to ForgeScreen.UPGRADE, "upgrade_locked_complete" to ForgeScreen.UPGRADE,
        // one buy: the white flash and the "Strike Output" toast stay the Upgrade panel (the toast is no popup)
        "upgrade_bought_flash" to ForgeScreen.UPGRADE, "upgrade_bought_toast" to ForgeScreen.UPGRADE,
        "upgrade_bought_locked" to ForgeScreen.UPGRADE, "upgrade_bought_resorted" to ForgeScreen.UPGRADE,
        // the frame right after the Challenge press: still the main screen with FEVER ready; only the bot's
        // Challenge-transition rule keeps FEVER untapped (IdleForgeBotTest.feverRightAfterChallengePress_noTapUntilResult)
        "challenge_pressed_main" to ForgeScreen.MAIN,
        // the running Challenge (never Retry): a skill flash, the won gauge with Retry bottom-left (START: [forgeTransition])
        "challenge_battle_skill_flash" to ForgeScreen.CHALLENGE_RUN,
        "challenge_battle_won" to ForgeScreen.CHALLENGE_RUN,
        // the success popup still opening (empty body, Confirm visible)
        "challenge_success_opening" to ForgeScreen.CHALLENGE_SUCCESS,
        // the APK's live run 13/12 (1920 x 1080; Android's pointer-location strip over the top ~25 px): 5 cards to
        // claim; right after the claim the game's reward banner over the tabs (still the Request popup, by its
        // footer: [idleForge_requestLiveFrames]); all claimed after the stop (the floating panel over the left)
        "request_live_before_claim" to ForgeScreen.REQUEST, "request_live_claim_banner" to ForgeScreen.REQUEST,
        "request_live_after_stop" to ForgeScreen.REQUEST,
    )

    /**
     * Groups caught in the middle of an animation, with no stable screen (the Challenge 3-2-1 countdown, the
     * Level Up popup still opening, a popup fading in): no expected screen, only the geometry and the tap safety checks.
     */
    private val forgeTransition = setOf(
        "challenge_countdown_1", "challenge_countdown_2", "challenge_countdown_3", "level_up_opening",
        "popup_transition",
        // "START" after the countdown (the pink anvil and hammer mid-animation, ~1 frame): no screen, so the bot waits
        // (the grace after the Challenge press covers it), never a tap
        "challenge_start",
    )

    /**
     * KNOWN GAPS (13/12), "group size" -> the screen the vision gives today instead of [forgeScreens]: fails once fixed
     * (then drop the entry). main_fever_active 2520 x 1080: a main screen during FEVER (sparks over the anvil and the
     * FEVER ring) read as no screen, so the bot waits for the next frame.
     */
    private val forgeScreenGaps = mapOf<String, ForgeScreen?>("main_fever_active 2520x1080" to null)

    /** Reads (parts of the read string) each group must give at every size, on top of its screen. */
    private val forgeFlags = mapOf(
        "main_storage_full" to listOf("full=true", "dots=3", "request_dot=true"),
        "main_fever_active_storage_full" to listOf("full=true", "fever=false", "active=true"),
        "main_fever_ended_storage_full" to listOf("full=true", "fever=false", "active=false"),
        "main_challenge_open_request_dot" to listOf("full=false", "dots=4", "badge=true", "request_dot=true"),
        "main_request_dot" to listOf("full=false", "request_dot=true"),
        "main_fever_active_2" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_active_3" to listOf("full=false", "fever=false", "active=true", "request_dot=true"),
        // Mission 2/2 (claimable), red dot on Request
        "main_fever_charging_92" to listOf("full=false", "fever=false", "active=false", "request_dot=true", "mission=true"),
        "main_fever_ready_mission_done" to listOf("fever=true", "mission=true"),
        "challenge_popup_ready" to listOf("button=LIT"),
        "storage" to listOf("sell_all=true"),
        "storage_full" to listOf("sell_all=true"),
        // KNOWN GAP: the FEVER ring is at 100 %, but the sparks of its "ready" animation cover the "100%" text on this
        // frame, so fever_100 does not match (the bot taps FEVER on a later frame); fails once read (then use fever=true)
        "main_fever_ready" to listOf("full=false", "fever=false", "active=false", "request_dot=true"),
        // the level-cap account, read by eye (NOTES_bs_20261213.txt). The red "N" badges on Upgrade / Request /
        // Exchange only mean "not opened since the daily reset": not the orange upgrade arrow (badge=false) and not a
        // finished Request (request_dot=false); nothing taps Exchange
        "main_n_badges_fever_ready" to listOf("full=false", "dots=4", "badge=false", "fever=true", "active=false",
            "request_dot=false", "mission=false"),
        // after opening Upgrade / Request: the orange arrow on Upgrade, no Request badge, Exchange still "N", FEVER 0 %
        "main_upgrade_arrow_exchange_n" to listOf("full=false", "dots=4", "badge=true", "fever=false", "active=false",
            "request_dot=false", "mission=true"),
        // the Challenge label in its two blink phases: the 4 dots in both
        "main_challenge_blink_bright" to listOf("dots=4", "badge=false", "fever=true", "active=false", "request_dot=false", "mission=false"),
        "main_challenge_blink_dim" to listOf("dots=4", "badge=false", "fever=true", "active=false", "request_dot=false", "mission=false"),
        // a right-side skill auto-casting (no countdown number): still the main screen; the skills are never tapped
        "main_skill_casting" to listOf("dots=4", "badge=false", "fever=false", "active=false", "request_dot=false", "mission=true"),
        "main_skill_casting_2" to listOf("dots=4", "badge=false", "fever=false", "active=false", "request_dot=false", "mission=true"),
        // FEVER running (67 / 10 % left) and its fading flame at 0 %: active, never ready (no FEVER tap)
        "main_fever_active_4" to listOf("dots=4", "badge=false", "fever=false", "active=true", "request_dot=false", "mission=true"),
        "main_fever_active_5" to listOf("dots=4", "badge=false", "fever=false", "active=true", "request_dot=false", "mission=true"),
        "main_fever_ending" to listOf("dots=4", "badge=false", "fever=false", "active=true", "request_dot=false", "mission=true"),
        "storage_many_items" to listOf("sell_all=true"),
        "challenge_popup_ready_2" to listOf("button=LIT"),
        // after Sell All: storage 0, the Upgrade arrow, Mission 1/1; the coin ring over the storage box and FEVER ring
        // is no "Full" and no Sell All (FEVER 0 % on coins, 100 % on coins_2 and storage_empty)
        "main_after_sell_coins" to listOf("full=false", "dots=4", "badge=true", "fever=false", "active=false",
            "request_dot=false", "mission=true"),
        // KNOWN GAP: FEVER is at 100 %, but the coins cover the ring, so fever_100 does not match (FEVER is tapped on
        // a later frame); fails once read (then use fever=true). The storage count under the coins: unread
        "main_after_sell_coins_2" to listOf("full=false", "dots=4", "badge=true", "fever=false", "active=false",
            "request_dot=false", "mission=true"),
        "main_storage_empty" to listOf("full=false", "dots=4", "badge=true", "fever=true", "active=false",
            "request_dot=false", "mission=true"),
        // the toast of a buy is no popup (no Back / Confirm tap)
        "upgrade_bought_flash" to listOf("popup=null"), "upgrade_bought_toast" to listOf("popup=null"),
        "upgrade_bought_locked" to listOf("popup=null"), "upgrade_bought_resorted" to listOf("popup=null"),
        // FEVER ready on the frame right after the Challenge press (the bot's transition rule skips it)
        "challenge_pressed_main" to listOf("full=false", "dots=4", "badge=true", "fever=true", "active=false",
            "request_dot=false", "mission=true"),
        // the running Challenge and the opening success popup: no popup read (so no Retry / Back tap)
        "challenge_start" to listOf("popup=null"), "challenge_battle_skill_flash" to listOf("popup=null"),
        "challenge_battle_won" to listOf("popup=null"),
    )

    /** Reads that lead to a tap (Sell, FEVER, Request, Mission, Sell All): false on every frame unless listed. */
    private val forgeTapFlags = listOf("full", "fever", "request_dot", "mission", "sell_all")

    /**
     * "group size" -> reads of that one frame, instead of [forgeFlags] (groups whose state changed between sizes),
     * read by eye off each frame: the Mission card (claimable when its count is full, e.g. 2/2, 10/10) and the red dot
     * on the Request button.
     */
    private val forgeFrameFlags = mapOf(
        "main_fever_active 1920x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true", "mission=true"),
        "main_fever_active 2160x1080" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_active 2340x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true"),
        "main_fever_active 2400x1080" to listOf("full=false", "fever=false", "active=true", "mission=true"),
        "main_fever_active 2520x1080" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_active_2 2340x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true"),
        // Mission 1/1 or 10/10 (or being claimed) on these, 0/1 on 1440 x 1080 and 1728 x 1080
        "main_fever_ended 1600x900" to listOf("mission=true"),
        "main_fever_ended 2160x1080" to listOf("mission=true"),
        "main_fever_ended 2340x1080" to listOf("mission=true"),
        "main_fever_ended 2400x1080" to listOf("mission=true"),
        "main_fever_ended 2520x1080" to listOf("mission=true"),
        // KNOWN GAP: Mission 1/1 shows, but its pulsing glow is at a low phase on this one frame (0.167 against
        // MISSION_GLOW 0.17; 0.172-0.269 on the other sizes): no tap now, the claim waits for a brighter frame; fails
        // once read (then drop the entry)
        "main_upgrade_arrow_exchange_n 2160x1080" to listOf("full=false", "dots=4", "badge=true", "fever=false",
            "active=false", "request_dot=false", "mission=false"),
    )

    /**
     * Groups whose game state is the same on every size (a still screen, or a popup over it, captured size after size
     * without anything changing): only these must give the same reads at every size (the storage count included), the
     * same price arrows on 16:9 and the same pixels as 1920 x 1080 under every fixed tap box. The other groups were
     * captured over minutes while the forge kept running, so the game itself differs between sizes: main_fever_ended
     * (items sold / made between sizes: storage 0..4 of 8, the Upgrade badge on and off) and
     * main_fever_ready_mission_done (the FEVER ring and the Challenge label animate: the boxes differ by 12-18). Every
     * frame of every group still gets the geometry, the expected screen and the tap safety checks. Every group must be
     * listed in exactly one of [forgeSameState] and [forgeStateDiffers], so a group captured later is never left out
     * of the same-reads checks without a decision.
     */
    private val forgeSameState = setOf(
        "challenge_popup", "crafting_info", "main_lv5_locked", "storage", "upgrade_affordable", "upgrade_unaffordable",
        "level_up", "date_changed_popup", "request_daily_locked", "request_daily_all_complete",
        "request_daily_claimable", "request_daily_claimed",
        "challenge_popup_ready", "challenge_failed", "challenge_success", "challenge_retry_confirm", "storage_full",
        "level_up_new_crafting", "level_up_after_promotion",
        "challenge_popup_ready_2", "upgrade_locked_complete",
    )

    /** Groups whose game state changed between sizes (see [forgeSameState]): per-frame checks only. */
    private val forgeStateDiffers = setOf(
        "main_fever_ended", "main_fever_ready_mission_done",
        // the forge kept making items between sizes (storage count 10 / 11 of 14, 0..3 of 14), FEVER animating (the
        // FEVER ring of main_storage_full differs by 15-16 under its tap box)
        "main_storage_full", "main_challenge_open_request_dot", "main_request_dot", "main_fever_active", "main_fever_active_2",
        "main_fever_active_3", "main_fever_active_storage_full", "main_fever_charging_92", "main_fever_ended_storage_full",
        "main_fever_ready",
        // the Challenge battle and the animations of [forgeTransition]
        "challenge_battle", "challenge_intro", "challenge_countdown_1", "challenge_countdown_2", "challenge_countdown_3",
        "level_up_opening", "popup_transition",
        // the level-cap account: the forge kept making items between sizes (main storage count 875..882, storage
        // panel 953..961), the FEVER flame animates; the single-size groups have nothing to compare with; the price
        // arrows blink, so the affordable Upgrade frames differ in the arrow phase
        "main_n_badges_fever_ready", "main_upgrade_arrow_exchange_n", "main_challenge_blink_bright",
        "main_challenge_blink_dim", "main_skill_casting", "main_skill_casting_2", "main_fever_active_4",
        "main_fever_active_5", "main_fever_ending", "storage_many_items", "upgrade_affordable_2",
        "main_after_sell_coins", "main_after_sell_coins_2", "main_storage_empty", "upgrade_bought_flash",
        "upgrade_bought_toast", "upgrade_bought_locked", "upgrade_bought_resorted", "challenge_pressed_main",
        "challenge_start", "challenge_battle_skill_flash", "challenge_battle_won", "challenge_success_opening",
        // the live run's single-size Request frames
        "request_live_before_claim", "request_live_claim_banner", "request_live_after_stop",
    )

    /**
     * Price arrows the bot may tap (cards with the orange arrow, the whole card on screen), read by eye: group -> count
     * on 16:9 frames, "group size" -> count of that frame (the blinking arrows at their dimmest phase too: 960 x 540 and 1512 x 1080 of upgrade_affordable_2,
     * ForgeLayout.ARROW_THRESHOLD 0.65). upgrade_locked_complete: locked cards ("Unlocks at Lv.
     * 61/62/70", padlock) and Auto Forging "Upgrade Complete" have no arrow, so nothing to buy. upgrade_bought_*: the
     * bought card (first) flashes, turns "Unlocks at Lv. 63" without arrow, then leaves the front and the cards shift
     * left; the 6th card is cut by the panel edge.
     */
    private val forgeArrows = mapOf(
        "upgrade_affordable_2" to 5, "upgrade_locked_complete" to 0, "upgrade_unaffordable" to 0,
        "upgrade_bought_flash" to 4, "upgrade_bought_toast" to 4, "upgrade_bought_locked" to 4,
        "upgrade_bought_resorted" to 5, "upgrade_affordable" to 5,
    )
    private val forgeFrameArrows = mapOf(
        // a 6th whole card on the wide frames (the 7th is cut by the panel edge, its arrow hidden)
        "upgrade_affordable 2160x1080" to 6, "upgrade_affordable 2340x1080" to 6,
        "upgrade_affordable 2400x1080" to 6, "upgrade_affordable 2520x1080" to 6,
    )

    /** Groups whose first card (base x < this) shows no price arrow: the bought card that turned "Unlocks at Lv. N". */
    private val forgeNoArrowLeftOf = mapOf(
        "upgrade_bought_flash" to 190, "upgrade_bought_toast" to 190, "upgrade_bought_locked" to 190,
    )

    /** "group size" -> the storage count of the main screen (x / 1415), read by eye off each frame. */
    private val forgeFrameCounts = mapOf(
        "main_n_badges_fever_ready 960x540" to 878, "main_n_badges_fever_ready 1280x720" to 877,
        "main_n_badges_fever_ready 1440x810" to 877, "main_n_badges_fever_ready 1512x1080" to 880,
        "main_n_badges_fever_ready 1620x1080" to 879, "main_n_badges_fever_ready 1726x1080" to 878,
        "main_n_badges_fever_ready 1800x1080" to 881, "main_n_badges_fever_ready 1920x1080" to 875,
        "main_n_badges_fever_ready 2160x1080" to 881, "main_n_badges_fever_ready 2400x1080" to 882,
        "main_upgrade_arrow_exchange_n 1920x1080" to 123,
        "main_challenge_blink_bright 1920x1080" to 890, "main_challenge_blink_dim 1920x1080" to 890,
        "main_skill_casting 1920x1080" to 916, "main_skill_casting_2 1920x1080" to 915,
        "main_fever_active_4 1920x1080" to 34, "main_fever_active_5 1920x1080" to 36,
        "main_fever_ending 1920x1080" to 37,
        // right after Sell All: 0 / 1415 under the flying coins and settled
        "main_after_sell_coins 1920x1080" to 0, "main_storage_empty 1920x1080" to 0,
        "challenge_pressed_main 1920x1080" to 61,
    )

    /** Request popup groups -> the leftmost card shows "Complete" (every daily card claimed). */
    private val forgeRequestComplete = mapOf(
        "request_daily_all_complete" to true, "request_daily_claimable" to false, "request_daily_claimed" to false,
        "request_daily_locked" to false,
    )

    @Test
    fun idleForge_sameReadsAtEverySize() {
        val dir = calib("idle-forge")
        val all = frames(dir)
        val mains = all.getValue("main_lv5_locked")
        var checked = 0
        val report = StringBuilder()
        val fails = ArrayList<String>()
        // the lock of each size, on its main screen frame
        val locks = HashMap<String, ForgeLayout>()
        for ((size, f) in mains) {
            val b = base(f, ForgeLayout.WIDE_ANCHORS)
            val v = RealForgeVision(ForgeAssets.shared)
            val lk = v.lock(b.img)
            assertTrue("main $size: lock $lk", lk is ForgeLock.Locked)
            locks[size] = (lk as ForgeLock.Locked).layout
            report.append("lock $size ${b.g.mode} ${b.g.content} baseW ${b.img.width}: ${lk.layout}\n")
        }
        val counts = HashMap<String, Pair<Int, Int>>()
        val arrows169 = HashMap<String, Int>()
        val wideArrows = ArrayList<Triple<String, String, Int>>()
        for ((kind, sizes) in all) {
            val want = forgeScreens[kind]
            val ref = sizes["1920x1080"]?.let { base(it, ForgeLayout.WIDE_ANCHORS).img }
            var refRead: String? = null
            for ((size, f) in sizes) try {
                val b = base(f, ForgeLayout.WIDE_ANCHORS)
                val img = b.img
                val layout = locks[size] ?: ForgeLayout.provisional(img.width)
                val v = RealForgeVision(ForgeAssets.shared, layout)
                val scr = v.screen(img)
                val same = kind in forgeSameState
                // compared as one string across sizes; the storage count, the price arrows and the request cards
                // are checked apart below
                val read = "screen=${scr?.id} popup=${v.popup(img)?.id} full=${v.storageFull(img)} " +
                    "dots=${v.challengeDots(img)} button=${v.challengeButton(img)} " +
                    "badge=${v.upgradeBadge(img)} fever=${v.feverReady(img)} request_dot=${v.requestDot(img)} " +
                    "active=${v.feverActive(img)} mission=${v.missionClaimable(img)} sell_all=${v.sellAllReady(img)}" +
                    (if (scr == ForgeScreen.REQUEST) " cards=${v.requestCardDots(img).size} " +
                        "complete=${v.requestLeftmostComplete(img)}" else "")
                val count = v.storageCount(img)
                val arrows = v.priceArrows(img).size
                report.append("$kind $size ${b.g.mode} ${b.g.content} baseW ${img.width}: $read count=$count arrows=$arrows" +
                    (if (same) "" else " (state differs between sizes: per-frame checks only)") + "\n")
                val transition = kind in forgeTransition
                assertTrue("$kind: no expected screen listed", (want != null) != transition)
                assertTrue("$kind: list it in forgeSameState or forgeStateDiffers (exactly one)",
                    same != (kind in forgeStateDiffers))
                val gap = "$kind $size"
                if (!transition) assertEquals("$kind $size screen", if (gap in forgeScreenGaps) forgeScreenGaps[gap] else want, scr)
                val flags = forgeFrameFlags[gap] ?: forgeFlags[kind].orEmpty()
                for (flag in flags) assertTrue("$kind $size: $flag (read $read)", " $read ".contains(" $flag "))
                // every flag that leads to a tap is false unless listed (as the PC test_multiscale TAP_FLAGS)
                for (tap in forgeTapFlags) if (flags.none { it.startsWith("$tap=") }) {
                    assertTrue("$kind $size: $tap=false (read $read)", " $read ".contains(" $tap=false "))
                }
                forgeRequestComplete[kind]?.let { assertEquals("$kind $size leftmost Request card Complete", it, v.requestLeftmostComplete(img)) }
                // the exact storage count of the main screen, and the price arrows the bot may tap
                forgeFrameCounts[gap]?.let { assertEquals("$kind $size storage count", Pair(it, 1415), count) }
                (forgeFrameArrows[gap] ?: forgeArrows[kind])?.let {
                    val inPanel = v.priceArrows(img).count { a -> layout.priceTapInPanel(a.first) }
                    assertEquals("$kind $size price arrows", it, inPanel)
                }
                forgeNoArrowLeftOf[kind]?.let { x ->
                    assertTrue("$kind $size: arrow on the bought (locked) card ${v.priceArrows(img)}",
                        v.priceArrows(img).none { a -> a.first < x })
                }
                if (same) {
                    if (refRead == null) refRead = read
                    assertEquals("$kind $size reads differ from the other sizes", refRead, read)
                    // storage count: unread (null) on some sizes as on the PC (forge.read_storage_count gives None on
                    // the same frames), never a different number
                    if (count != null) {
                        val c0 = counts.getOrPut(kind) { count }
                        assertEquals("$kind $size storage count", c0, count)
                    }
                    // price arrows: 16:9 sizes all see the same cards; a wider game picture shows more cards, never fewer
                    if (img.width == ForgeLayout.PC_W) {
                        val a0 = arrows169.getOrPut(kind) { arrows }
                        assertEquals("$kind $size price arrows (16:9)", a0, arrows)
                    } else wideArrows.add(Triple(kind, size, arrows))
                }
                // taps: inside the frame, out of the no-tap areas, and (price taps) inside the Upgrade panel
                val s = ForgeLayout.SPREAD
                val taps = when (scr) {
                    ForgeScreen.STORAGE -> listOf(layout.SELL_ALL to "sell_all")
                    ForgeScreen.CHALLENGE -> listOf(layout.CHALLENGE_BTN to "challenge_btn")
                    ForgeScreen.MAIN -> listOf(layout.STORAGE_TAP to "storage", layout.UPGRADE_BTN to "upgrade_btn",
                        layout.CHALLENGE_LABEL to "challenge_label", layout.FEVER_TAP to "fever")
                    ForgeScreen.UPGRADE -> listOf(layout.UPGRADE_CLOSE to "close_upgrade") +
                        v.priceArrows(img).map { Pair(it.first + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y) to "price" }
                    else -> emptyList()
                } + listOfNotNull(v.tapClosePoint(img)?.let { it to "tap_close" })
                for ((p, name) in taps) {
                    assertTrue("$kind $size $name $p", layout.tapBoxSafe(p, s.getValue(name), scr ?: ForgeScreen.COVERED))
                }
                if (scr == ForgeScreen.UPGRADE) {
                    for ((ax, _) in v.priceArrows(img)) assertTrue("$kind $size arrow $ax", layout.priceTapInPanel(ax))
                }
                // every fixed button tapped on this screen shows the same pixels as on 1920 x 1080 (the PC layout)
                // under its tap box with the full random offset, moved by its own group offset (TL / COL / C / R):
                // a wrong group offset on the wide locks would put the box on other art
                val P = ForgeLayout.PC
                val fixed = when (scr) {
                    ForgeScreen.STORAGE -> listOf(Triple(layout.SELL_ALL, P.SELL_ALL, "sell_all"))
                    ForgeScreen.CHALLENGE -> listOf(Triple(layout.CHALLENGE_BTN, P.CHALLENGE_BTN, "challenge_btn"))
                    ForgeScreen.MAIN -> listOf(Triple(layout.STORAGE_TAP, P.STORAGE_TAP, "storage"),
                        Triple(layout.UPGRADE_BTN, P.UPGRADE_BTN, "upgrade_btn"),
                        Triple(layout.CHALLENGE_LABEL, P.CHALLENGE_LABEL, "challenge_label"),
                        Triple(layout.FEVER_TAP, P.FEVER_TAP, "fever"),
                        // the col group (Request button) and the r group (mission card); both sit inside their own
                        // no-tap area ("request" / "mission"), which the bot allows for that tap only
                        Triple(layout.REQUEST_BTN, P.REQUEST_BTN, "request_btn"),
                        Triple(layout.MISSION_TAP, P.MISSION_TAP, "mission"))
                    ForgeScreen.UPGRADE -> listOf(Triple(layout.UPGRADE_CLOSE, P.UPGRADE_CLOSE, "close_upgrade"))
                    else -> emptyList()
                }
                for ((p, pc, name) in fixed) {
                    val sp = s.getValue(name)
                    val dx = p.first - pc.first
                    val dy = p.second - pc.second
                    val r = Rect(p.first - sp.first, p.second - sp.second, p.first + sp.first + 1, p.second + sp.second + 1)
                    val rr = Rect(r.x0 - dx, r.y0 - dy, r.x1 - dx, r.y1 - dy)
                    assertTrue("$kind $size $name box $r outside the frame", r.x0 >= 0 && r.y0 >= 0 && r.x1 <= img.width && r.y1 <= img.height)
                    // the pixels under the box: only where the game state is the same at every size
                    if (ref == null || !same) continue
                    // mean |difference| of the box against the 1920 x 1080 box moved by (sx, sy)
                    fun boxDiff(sx: Int, sy: Int): Double {
                        var sum = 0L
                        var n = 0
                        for (y in r.y0 until r.y1) for (x in r.x0 until r.x1) for (c in 0 until 3) {
                            val ry = y - dy + sy
                            val rx = x - dx + sx
                            if (ry !in 0 until ref.height || rx !in 0 until ref.width) return Double.MAX_VALUE
                            val a = img.data[(y * img.width + x) * 3 + c].toInt() and 0xFF
                            val bb = ref.data[(ry * ref.width + rx) * 3 + c].toInt() and 0xFF
                            sum += abs(a - bb); n++
                        }
                        return sum.toDouble() / n
                    }
                    val d = boxDiff(0, 0)
                    report.append("  $name at $p (1920x1080: $pc) box diff ${"%.1f".format(d)}\n")
                    if (name != "mission") {
                        assertTrue("$kind $size $name box $r (1920x1080: $rr) differs by $d", d <= 12.0)
                    } else if (d > 12.0) {
                        // the mission card's fine text is drawn a fraction of a pixel apart on 2400 / 2520 x 1080
                        // (15.0 there), so the box must instead be where it matches best (within 1 px over a +-6 px
                        // search) and not far off
                        var best = Triple(d, 0, 0)
                        for (sy in -6..6) for (sx in -6..6) {
                            val e = boxDiff(sx, sy)
                            if (e < best.first) best = Triple(e, sx, sy)
                        }
                        report.append("    best match ${"%.1f".format(best.first)} at shift (${best.second}, ${best.third})\n")
                        assertTrue("$kind $size $name box $r (1920x1080: $rr) differs by $d, best ${best.first} at " +
                            "shift (${best.second}, ${best.third})",
                            d <= 20.0 && abs(best.second) <= 1 && abs(best.third) <= 1)
                    }
                }
                checked++
            } catch (e: AssertionError) {
                fails.add(e.message ?: e.toString())
            }
        }
        for ((kind, size, n) in wideArrows) {
            val a0 = arrows169[kind] ?: 0
            if (n < a0) fails.add("$kind $size: $n price arrows, 16:9 frames show $a0")
        }
        assertTrue("upgrade_affordable: no price arrow on 16:9", (arrows169["upgrade_affordable"] ?: 0) > 0)
        assertTrue("no storage count read", counts.isNotEmpty())
        println(report)
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("no BlueStacks Idle Forge frame checked", checked > 0)
        assertTrue("only $checked frames", checked >= 60)
    }

    /**
     * The "Complete" stamps of Request cards 1-4 (RealForgeVision.requestLeftmostComplete) through the whole :app path
     * at every BlueStacks size: true on every request_daily_all_complete frame, false on every claimable, claimed and
     * locked frame (none of them has a "Complete" card among cards 1-4). Prints the template score of each card and the
     * margin (min score where Complete, max where not).
     */
    @Test
    fun idleForge_requestCompleteStamp_everySize() {
        val dir = calib("idle-forge")
        val tmpl = ForgeAssets.shared["request_complete"]
        var checked = 0
        var minTrue = 1.0
        var maxFalse = -1.0
        val report = StringBuilder()
        for ((kind, sizes) in frames(dir)) {
            val want = forgeRequestComplete[kind] ?: continue
            for ((size, f) in sizes) {
                val img = base(f, ForgeLayout.WIDE_ANCHORS).img
                val layout = ForgeLayout.provisional(img.width)
                val v = RealForgeVision(ForgeAssets.shared, layout)
                val scores = layout.REQUEST_COMPLETE_REGIONS.map {
                    io.github.maiduchung2004.arkysuite.core.vision.Ncc.best(img, tmpl, it).score
                }
                val shown = scores.joinToString(" ") { "%.3f".format(it) }
                report.append("$kind $size baseW ${img.width}: scores $shown\n")
                assertEquals("$kind $size screen", ForgeScreen.REQUEST, v.screen(img))
                assertEquals("$kind $size cards 1-4 Complete (scores $shown)", want, v.requestLeftmostComplete(img))
                if (want) minTrue = minOf(minTrue, scores.min()) else maxFalse = maxOf(maxFalse, scores.max())
                checked++
            }
        }
        report.append("min score where Complete ${"%.3f".format(minTrue)}, max where not ${"%.3f".format(maxFalse)}\n")
        println(report)
        assertTrue("no Request frame checked", checked > 0)
        assertTrue("only $checked Request frames", checked >= 40)
    }

    /** (score, brightness against the template) of request_footer in [ForgeLayout.REQUEST_FOOTER_REGION] (forge _locate). */
    private fun footer(img: Img, layout: ForgeLayout): Pair<Double, Double> {
        val t = ForgeAssets.shared["request_footer"]
        val m = io.github.maiduchung2004.arkysuite.core.vision.Ncc.best(img, t, layout.REQUEST_FOOTER_REGION)
        return m.score to img.crop(m.x, m.y, m.x + t.width, m.y + t.height).mean() / maxOf(1.0, t.mean())
    }

    private fun footerBright(s: Pair<Double, Double>) =
        s.first >= ForgeLayout.SCREEN_THRESHOLD && s.second > ForgeLayout.COVERED_BRIGHT

    /**
     * The Request footer marker (template request_footer, "The Daily Delivery list resets daily", which the game's
     * reward banner never covers) through the whole :app path: bright on every Request popup frame at every size and in
     * every state (locked, claimable, claimed, all complete, the live run's frames, the banner frame included), and on
     * no other frame of the BlueStacks and Steam captures (the Request popup dimmed by the date-change dialog scores high
     * but is dark: not counted). Prints the min positive and the max bright negative score.
     */
    @Test
    fun idleForge_requestFooter_everySize() {
        val dir = calib("idle-forge")
        var minPos = 1.0
        var maxNeg = -1.0
        var maxNegAt = ""
        var pos = 0
        var neg = 0
        val fails = ArrayList<String>()
        fun check(name: String, img: Img, request: Boolean) {
            val s = footer(img, ForgeLayout.provisional(img.width))
            if (footerBright(s) != request) fails += "$name: footer ${"%.3f".format(s.first)} bright ${"%.2f".format(s.second)}"
            if (request) { minPos = minOf(minPos, s.first); pos++ }
            else {
                if (s.second > ForgeLayout.COVERED_BRIGHT && s.first > maxNeg) { maxNeg = s.first; maxNegAt = name }
                neg++
            }
        }
        for ((kind, sizes) in frames(dir)) for ((size, f) in sizes) {
            if (kind in forgeTransition) continue           // mid-animation: may be a popup fading in
            check("$kind $size", base(f, ForgeLayout.WIDE_ANCHORS).img, kind.startsWith("request_"))
        }
        // Steam 13/12 (4 window sizes; its request_* frames are the popup) and the older Request captures (PC and
        // phone: the daily_* frames are the popup, main_* the forge), brought to the base frame like the PC tool
        for (sub in listOf("native_20261213", "request/pc", "request/phone")) {
            val d = File(dir.parentFile, sub)
            if (!d.isDirectory) continue
            for (f in d.listFiles()!!.filter { it.name.endsWith(".png") }.sortedBy { it.name }) {
                check("$sub/${f.name}", io.github.maiduchung2004.arkysuite.core.forge.ForgeCalib.toBase(VisionFixtures.decode(f)),
                    f.name.startsWith("request_") || f.name.startsWith("daily_"))
            }
        }
        println("request_footer: $pos Request frames min ${"%.3f".format(minPos)}, $neg other frames max bright " +
            "${"%.3f".format(maxNeg)} ($maxNegAt)")
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("only $pos Request frames", pos >= 40)
        assertTrue("only $neg other frames", neg >= 150)
    }

    /**
     * The APK's live run 13/12 (BlueStacks 1920 x 1080): the Request popup with 5 cards to claim; right after the claim
     * the game's reward banner ("Charm / Lesser Equipment Charm") over the Daily Delivery tab for more than 3 s (the
     * popup was taken for an unknown one and the run stopped); after the stop, every card claimed. The banner frame is
     * the Request popup by its footer, with the tab hidden (no tap until it shows) and no dot or "Complete" read.
     */
    @Test
    fun idleForge_requestLiveFrames() {
        val dir = calib("idle-forge")
        fun frame(kind: String): Img {
            val f = File(dir, "${kind}_1920x1080.png")
            Assume.assumeTrue("${f.name} missing (local only): skipped", f.isFile)
            return base(f, ForgeLayout.WIDE_ANCHORS).img
        }
        val v = RealForgeVision(ForgeAssets.shared)
        val before = frame("request_live_before_claim")
        assertEquals(ForgeScreen.REQUEST, v.screen(before))
        assertTrue(v.requestTab(before))
        assertEquals("${v.requestCardDots(before)}", 5, v.requestCardDots(before).size)
        assertTrue(footerBright(footer(before, v.layout)))
        val banner = frame("request_live_claim_banner")
        assertEquals(ForgeScreen.REQUEST, v.popup(banner))
        assertEquals(ForgeScreen.REQUEST, v.screen(banner))
        assertTrue("the tab shows under the banner", !v.requestTab(banner))
        assertTrue(footerBright(footer(banner, v.layout)))
        assertEquals(emptyList<Int>(), v.requestCardDots(banner))
        assertTrue(!v.requestLeftmostComplete(banner))
        val after = frame("request_live_after_stop")
        assertEquals(ForgeScreen.REQUEST, v.screen(after))
        assertTrue(v.requestTab(after))
        assertEquals(emptyList<Int>(), v.requestCardDots(after))
    }

    /**
     * One Challenge run of the level-cap account (13/12, 1920 x 1080, NOTES_bs_20261213.txt), on top of
     * [idleForge_sameReadsAtEverySize]: "START" after the countdown is no screen or the running Challenge (never main,
     * a popup or a result: the bot waits, no tap); the success popup still opening is the success popup in place, and
     * the Confirm tap box (full random offset) shows the same pixels as on the settled popup (challenge_success), so the
     * one tap lands on Confirm. Prints the challenge_intro score / brightness on START and the Mission glow of
     * main_upgrade_arrow_exchange_n at every size (known gap 2160 x 1080, see [forgeFrameFlags]).
     */
    @Test
    fun idleForge_challengeRunFrames() {
        val dir = calib("idle-forge")
        val all = frames(dir)
        val start = all["challenge_start"]?.get("1920x1080")
        val opening = all["challenge_success_opening"]?.get("1920x1080")
        val settled = all["challenge_success"]?.get("1920x1080")
        Assume.assumeTrue("challenge_start / challenge_success_opening frames missing: skipped",
            start != null && opening != null && settled != null)
        val layout = ForgeLayout.provisional(ForgeLayout.PC_W)
        val v = RealForgeVision(ForgeAssets.shared, layout)
        // START: the pink anvil of the intro mid-animation
        val s = base(start!!, ForgeLayout.WIDE_ANCHORS).img
        val intro = io.github.maiduchung2004.arkysuite.core.vision.Ncc.best(s, ForgeAssets.shared["challenge_intro"],
            layout.CHALLENGE_INTRO_REGION)
        println("challenge_start: screen ${v.screen(s)} popup ${v.popup(s)} intro score ${"%.3f".format(intro.score)} " +
            "(INTRO_THRESHOLD ${ForgeLayout.INTRO_THRESHOLD})")
        assertTrue("challenge_start: screen ${v.screen(s)}", v.screen(s).let { it == null || it in ForgeScreen.RUNNING })
        assertEquals("challenge_start popup", null, v.popup(s))
        // the success popup opening: in place, Confirm under the tap box as on the settled popup
        val o = base(opening!!, ForgeLayout.WIDE_ANCHORS).img
        val r = base(settled!!, ForgeLayout.WIDE_ANCHORS).img
        assertEquals("challenge_success_opening popup", ForgeScreen.CHALLENGE_SUCCESS, v.popup(o))
        assertTrue("challenge_success_opening: popup not in place",
            v.resultPopupAligned(o, ForgeScreen.CHALLENGE_SUCCESS))
        val (cx, cy) = layout.CONFIRM_BTN
        val (sx, sy) = ForgeLayout.SPREAD.getValue("confirm_btn")
        val box = Rect(cx - sx, cy - sy, cx + sx + 1, cy + sy + 1)
        val d = diff(o, r, box)
        println("challenge_success_opening: Confirm box $box differs from the settled popup by ${"%.1f".format(d)}")
        assertTrue("challenge_success_opening: Confirm box $box differs by $d", d <= 12.0)
        // the storage count under the coins of main_after_sell_coins_2: unread or 0 / 1415, never another number
        all["main_after_sell_coins_2"]?.get("1920x1080")?.let { f ->
            val c = v.storageCount(base(f, ForgeLayout.WIDE_ANCHORS).img)
            assertTrue("main_after_sell_coins_2 storage count $c", c == null || c == Pair(0, 1415))
        }
        // the Mission glow of main_upgrade_arrow_exchange_n (Mission 1/1 on every size)
        for ((size, f) in all["main_upgrade_arrow_exchange_n"].orEmpty()) {
            val img = base(f, ForgeLayout.WIDE_ANCHORS).img
            // the lock of this size (on its main_lv5_locked frame), as the bot and [idleForge_sameReadsAtEverySize] use
            val lk = all["main_lv5_locked"]?.get(size)?.let { RealForgeVision(ForgeAssets.shared).lock(base(it, ForgeLayout.WIDE_ANCHORS).img) }
            val l = (lk as? ForgeLock.Locked)?.layout ?: ForgeLayout.provisional(img.width)
            val g = RealForgeVision(ForgeAssets.shared, l).missionGlow(img)
            println("main_upgrade_arrow_exchange_n $size: mission glow ${"%.3f".format(g)} (MISSION_GLOW ${ForgeLayout.MISSION_GLOW})")
        }
    }

    /**
     * The Steam frames of 13/12 (idle-forge/calib/native_20261213, LOCAL ONLY) of the main screen with a finished
     * Mission whose reward is gold (main_mission_done_gold, 960 x 540 .. 1920 x 1080): main screen, the Mission card
     * claimable, 4 Challenge dots, nothing else to tap. The storage count moved by one item between sizes (901 / 902),
     * so it is not compared.
     */
    @Test
    fun idleForge_steamMissionDoneGold_everySize() {
        val dir = listOf(File("../../idle-forge/calib/native_20261213"), File("../idle-forge/calib/native_20261213"),
            File("idle-forge/calib/native_20261213")).firstOrNull { it.isDirectory }
        Assume.assumeTrue("idle-forge/calib/native_20261213 missing (local only): skipped", dir != null)
        val sizes = frames(dir!!)["main_mission_done_gold"].orEmpty()
        Assume.assumeTrue("main_mission_done_gold frames missing: skipped", sizes.isNotEmpty())
        val fails = ArrayList<String>()
        for ((size, f) in sizes) {
            val b = base(f, ForgeLayout.WIDE_ANCHORS)
            val v = RealForgeVision(ForgeAssets.shared, ForgeLayout.provisional(b.img.width))
            val got = listOf(v.screen(b.img), v.missionClaimable(b.img), v.challengeDots(b.img), v.storageFull(b.img),
                v.feverReady(b.img), v.requestDot(b.img))
            val want = listOf(ForgeScreen.MAIN, true, 4, false, false, false)
            println("main_mission_done_gold $size: screen, mission, dots, full, fever, request_dot = $got")
            if (got != want) fails.add("main_mission_done_gold $size: $got, want $want")
        }
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("only ${sizes.size} sizes", sizes.size >= 4)
    }
}
