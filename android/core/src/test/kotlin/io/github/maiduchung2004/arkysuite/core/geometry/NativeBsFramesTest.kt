package io.github.maiduchung2004.arkysuite.core.geometry

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.forge.ForgeAssets
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLayout
import io.github.maiduchung2004.arkysuite.core.forge.ForgeLock
import io.github.maiduchung2004.arkysuite.core.forge.ForgeScreen
import io.github.maiduchung2004.arkysuite.core.forge.RealForgeVision
import io.github.maiduchung2004.arkysuite.core.forge.RetryAsk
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
 * The BlueStacks frames (secret-shop/calib/epic_seven_1.0.1053, idle-forge/calib/epic_seven_1.0.1053; LOCAL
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

    private fun calib(tool: String): File = calibDir("$tool/calib/epic_seven_1.0.1053")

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
        "main_exchange_fever_locked" to ForgeScreen.MAIN, "request_daily_locked" to ForgeScreen.REQUEST,
        "request_daily_all_complete" to ForgeScreen.REQUEST, "request_daily_claimable" to ForgeScreen.REQUEST,
        "request_daily_claimed" to ForgeScreen.REQUEST,
        "storage" to ForgeScreen.STORAGE, "upgrade_affordable" to ForgeScreen.UPGRADE,
        // Lv. 71 (17/12): every card's price red (not enough gold); with "Unlocks at Lv. N" cards next to them (5 sizes)
        "upgrade_unaffordable" to ForgeScreen.UPGRADE, "upgrade_unaffordable_locked" to ForgeScreen.UPGRADE,
        "main_fever_ready_mission_done" to ForgeScreen.MAIN,
        "challenge_popup_ready" to ForgeScreen.CHALLENGE, "challenge_battle" to ForgeScreen.CHALLENGE_RUN,
        // the pink anvil of the Challenge intro (template challenge_intro, 13/12; 4:3 and 16:10 frames only)
        "challenge_intro" to ForgeScreen.CHALLENGE_INTRO,
        "challenge_failed" to ForgeScreen.CHALLENGE_FAILED, "challenge_success" to ForgeScreen.CHALLENGE_SUCCESS,
        // "Would you like to try the Promotion Challenge again?" Cancel / Confirm: the screen stays covered; the dialog
        // (template retry_ask, [idleForge_upgradesLeftAndRetryConfirm_everySize]) is answered only right after a Retry
        "challenge_retry_confirm" to ForgeScreen.COVERED,
        "level_up_new_crafting" to ForgeScreen.LEVELUP,
        "main_challenge_open_request_dot" to ForgeScreen.MAIN, "main_request_dot" to ForgeScreen.MAIN,
        "main_fever_active" to ForgeScreen.MAIN,
        "main_fever_active_7" to ForgeScreen.MAIN,
        "main_fever_active_2" to ForgeScreen.MAIN,
        "main_fever_active_storage_full" to ForgeScreen.MAIN,
        "main_fever_ready" to ForgeScreen.MAIN,
        // an account at the level cap (13/12, idle-forge/calib/NOTES.md)
        "main_n_badges_fever_ready" to ForgeScreen.MAIN, "main_upgrade_arrow_exchange_n" to ForgeScreen.MAIN,
        "main_fever_active_4" to ForgeScreen.MAIN,
        // right after Sell All (the coin ring flying to the gold) and settled: the main screen
        "main_after_sell_coins_2" to ForgeScreen.MAIN,
        "main_storage_empty" to ForgeScreen.MAIN,
        "upgrade_affordable_2" to ForgeScreen.UPGRADE, "upgrade_locked_complete" to ForgeScreen.UPGRADE,
        // one buy: the white flash and the "Strike Output" toast stay the Upgrade panel (the toast is no popup)
        "upgrade_bought_flash" to ForgeScreen.UPGRADE, "upgrade_bought_toast" to ForgeScreen.UPGRADE,
        "upgrade_bought_locked" to ForgeScreen.UPGRADE, "upgrade_bought_resorted" to ForgeScreen.UPGRADE,
        // the frame right after the Challenge press: still the main screen with FEVER ready; only the bot's
        // Challenge-transition rule keeps FEVER untapped (IdleForgeBotTest.feverRightAfterChallengePress_noTapUntilResult)
        "challenge_pressed_main" to ForgeScreen.MAIN,
        // the running Challenge (never Retry): a skill flash (START: [forgeTransition])
        "challenge_battle_skill_flash" to ForgeScreen.CHALLENGE_RUN,
        // the 15-size sets of 17/12 (idle-forge/calib/NOTES.md): Request popups with unfinished cards (the list
        // dragged one card left), the 13/12 all-claimed frame kept as the request_complete template source
        "request_daily_scrolled" to ForgeScreen.REQUEST,
        "request_daily_all_complete_2" to ForgeScreen.REQUEST,
        // the Upgrade panel at its right end with two cards still to buy (the left one cut by the panel edge), with
        // nothing left to buy, every card "Unlocks at Lv." (low level), and a still panel taken twice 1 s apart
        "upgrade_affordable_locked_complete" to ForgeScreen.UPGRADE, "upgrade_all_locked" to ForgeScreen.UPGRADE,
        "upgrade_idle_00" to ForgeScreen.UPGRADE, "upgrade_idle_01" to ForgeScreen.UPGRADE,
        // the main screen: nothing to do; FEVER at 100 % with Artena tired; the storage-full toast; "N" badges with
        // Mission done, Challenge 4/4, Request dot, storage full and FEVER ready in the combinations of their names
        "main_fever_charging" to ForgeScreen.MAIN, "main_artena_tired" to ForgeScreen.MAIN,
        "main_storage_full_toast_no_space" to ForgeScreen.MAIN, "main_exchange_n_mission_done" to ForgeScreen.MAIN,
        "main_upgrade_arrow_exchange_n_mission_done" to ForgeScreen.MAIN,
        "main_n_badges_request_dot_fever_ready_mission_done" to ForgeScreen.MAIN,
        "main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done" to ForgeScreen.MAIN,
        // the Lv. 70 account of 17/12 (15 sizes): the main screen with the storage full at 1970 / 1970 (4 digits),
        // Challenge 4/4, the Mission done (gold), "N" badges; the full Storage panel (12-item grid, Sell All)
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold" to ForgeScreen.MAIN,
        "storage_full_many_items" to ForgeScreen.STORAGE,
        // the APK's live run 13/12 (1920 x 1080; Android's pointer-location strip over the top ~25 px): 5 cards to
        // claim; right after the claim the game's reward banner over the tabs (still the Request popup, by its
        // footer: [idleForge_requestLiveFrames]); all claimed after the stop (the floating panel over the left)
        "request_live_before_claim" to ForgeScreen.REQUEST, "request_live_claim_banner" to ForgeScreen.REQUEST,
        "request_live_after_stop" to ForgeScreen.REQUEST,
    )

    /**
     * Groups caught in the middle of an animation, with no stable screen (the Challenge 3-2-1 countdown): no expected
     * screen, only the geometry and the tap safety checks.
     */
    private val forgeTransition = setOf(
        "challenge_countdown_1",
        // "START" after the countdown (the pink anvil and hammer mid-animation, ~1 frame): no screen, so the bot waits
        // (the grace after the Challenge press covers it), never a tap
        "challenge_start",
    )

    /**
     * KNOWN GAPS (13/12), "group size" -> the screen the vision gives today instead of [forgeScreens]: fails once fixed
     * (then drop the entry). main_fever_active_7 2520 x 1080: a main screen during FEVER (sparks over the anvil and the
     * FEVER ring) read as no screen, so the bot waits for the next frame. main_storage_full_toast_no_space 1620 x 1080
     * (17/12): the glow of the "no free space" toast over the Crafting Info label (crafting_label 0.734; 0.758-0.797 on
     * the other sizes) reads as no screen, so the bot waits for the next frame.
     */
    private val forgeScreenGaps = mapOf<String, ForgeScreen?>("main_fever_active_7 2520x1080" to null,
        "main_storage_full_toast_no_space 1620x1080" to null)

    /** Reads (parts of the read string) each group must give at every size, on top of its screen. */
    private val forgeFlags = mapOf(
        "main_fever_active_storage_full" to listOf("full=true", "fever=false", "active=true"),
        "main_challenge_open_request_dot" to listOf("full=false", "dots=4", "badge=true", "request_dot=true"),
        "main_request_dot" to listOf("full=false", "request_dot=true"),
        "main_fever_active_2" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_ready_mission_done" to listOf("fever=true", "mission=true"),
        "challenge_popup_ready" to listOf("button=LIT"),
        "challenge_popup" to listOf("button=OFF"),
        "storage" to listOf("sell_all=true"),
        // the 15-size main screens of 17/12, read by eye (idle-forge/calib/NOTES.md). FEVER on (Mission 2/2 claimable;
        // 1920 x 1080 was taken in a later round: 3/4 and the Upgrade arrow, so dots / badge are not listed)
        "main_fever_active" to listOf("full=false", "fever=false", "active=true", "request_dot=false", "mission=true"),
        // nothing to do: FEVER charging, Challenge 1/4, no arrow, dot or finished Mission
        "main_fever_charging" to listOf("full=false", "dots=1", "badge=false", "fever=false", "active=false",
            "request_dot=false", "mission=false"),
        // FEVER at 100 % but Artena tired (her stamina ring empty): fever=true yet no FEVER tap ([forgeTired])
        "main_artena_tired" to listOf("full=false", "dots=1", "fever=true", "active=false", "request_dot=false",
            "mission=true"),
        // the red "N" badges (not opened since the daily reset) are no Upgrade arrow and no Request dot
        "main_exchange_n_mission_done" to listOf("full=false", "badge=false", "fever=false", "active=false",
            "request_dot=false", "mission=true"),
        "main_upgrade_arrow_exchange_n_mission_done" to listOf("full=false", "dots=3", "badge=true", "fever=false",
            "active=false", "request_dot=false", "mission=true"),
        "main_n_badges_request_dot_fever_ready_mission_done" to listOf("full=false", "dots=3", "badge=false",
            "fever=true", "active=false", "request_dot=true", "mission=true"),
        "main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done" to listOf("full=true", "badge=true",
            "fever=true", "active=false", "request_dot=false", "mission=true"),
        // the "no space" toast over the main screen while full: the "Full" badge still shows (Sell). KNOWN GAP: FEVER is
        // at 100 % on every size, but the sparks of its "ready" animation streak over the "100%" text (fever_100
        // 0.75-0.84 against FEVER_THRESHOLD 0.88 on the PC frames), so fever=false except 2520 x 1080
        // ([forgeFrameFlags]); the bot sells first and taps FEVER on a later frame. Fails once read (then fever=true)
        "main_storage_full_toast_no_space" to listOf("full=true", "dots=3", "badge=true", "fever=false",
            "active=false", "request_dot=false", "mission=true"),
        // KNOWN GAP: the FEVER ring is at 100 %, but the sparks of its "ready" animation cover the "100%" text on this
        // frame, so fever_100 does not match (the bot taps FEVER on a later frame); fails once read (then use fever=true)
        "main_fever_ready" to listOf("full=false", "fever=false", "active=false", "request_dot=true"),
        // the level-cap account, read by eye (idle-forge/calib/NOTES.md). The red "N" badges on Upgrade / Request /
        // Exchange only mean "not opened since the daily reset": not the orange upgrade arrow (badge=false) and not a
        // finished Request (request_dot=false); nothing taps Exchange
        "main_n_badges_fever_ready" to listOf("full=false", "dots=4", "badge=false", "fever=true", "active=false",
            "request_dot=false", "mission=false"),
        // after opening Upgrade / Request: the orange arrow on Upgrade, no Request badge, Exchange still "N", FEVER 0 %
        "main_upgrade_arrow_exchange_n" to listOf("full=false", "dots=4", "badge=true", "fever=false", "active=false",
            "request_dot=false", "mission=true"),
        // FEVER running (67 % left): active, never ready (no FEVER tap)
        "main_fever_active_4" to listOf("dots=4", "badge=false", "fever=false", "active=true", "request_dot=false", "mission=true"),
        // the Lv. 70 account (17/12): storage full (1970 / 1970: [forgeCounts]), 4/4, Mission done, the "N" badge on
        // Upgrade ([forgeUpgradeNew]) is no orange arrow, no Request dot, FEVER not at 100 %
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold" to listOf("full=true", "dots=4",
            "badge=false", "fever=false", "active=false", "request_dot=false", "mission=true"),
        "storage_full_many_items" to listOf("sell_all=true"),
        // after Sell All: storage 0, the Upgrade arrow, Mission 1/1; the coin ring over the storage box and FEVER ring
        // is no "Full" and no Sell All (FEVER 100 % on coins_2 and storage_empty).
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
    )

    /** Reads that lead to a tap (Sell, FEVER, Request, Mission, Sell All): false on every frame unless listed. */
    private val forgeTapFlags = listOf("full", "fever", "request_dot", "mission", "sell_all")

    /**
     * "group size" -> reads of that one frame, instead of [forgeFlags] (groups whose state changed between sizes),
     * read by eye off each frame: the Mission card (claimable when its count is full, e.g. 2/2, 10/10) and the red dot
     * on the Request button.
     */
    private val forgeFrameFlags = mapOf(
        // FEVER on, 13/12 (the set was main_fever_active before the 15-size set of 17/12 took that name)
        "main_fever_active_7 1920x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true", "mission=true"),
        "main_fever_active_7 2160x1080" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_active_7 2340x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true"),
        "main_fever_active_7 2400x1080" to listOf("full=false", "fever=false", "active=true", "mission=true"),
        "main_fever_active_7 2520x1080" to listOf("full=false", "fever=false", "active=true"),
        "main_fever_active_2 2340x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=true"),
        // KNOWN GAP: Mission 1/1 shows, but its pulsing glow is at a low phase on this one frame (0.167 against
        // MISSION_GLOW 0.17; 0.172-0.269 on the other sizes): no tap now, the claim waits for a brighter frame; fails
        // once read (then drop the entry)
        "main_upgrade_arrow_exchange_n 2160x1080" to listOf("full=false", "dots=4", "badge=true", "fever=false",
            "active=false", "request_dot=false", "mission=false"),
        // KNOWN GAPS (17/12), the same pulsing Mission glow: Mission 2/2 shows on these frames, but the glow is at a low
        // phase, so no claim on this frame (the claim waits for a brighter one); fail once read (then drop the entry)
        "main_exchange_n_mission_done 2520x1080" to listOf("full=false", "badge=false", "fever=false", "active=false",
            "request_dot=false", "mission=false"),
        "main_n_badges_request_dot_fever_ready_mission_done 2160x1080" to listOf("full=false", "dots=3", "badge=false",
            "fever=true", "active=false", "request_dot=true", "mission=false"),
        "main_fever_active 2340x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=false",
            "mission=false"),
        "main_fever_active 2400x1080" to listOf("full=false", "fever=false", "active=true", "request_dot=false",
            "mission=false"),
        // the same KNOWN GAP on the Lv. 70 set (Mission 70/70 shows, glow 0.164 at its low phase; fails once read)
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold 2400x1080" to listOf("full=true", "dots=4",
            "badge=false", "fever=false", "active=false", "request_dot=false", "mission=false"),
        // FEVER at 100 % read on this frame (the "100%" text clear of the sparks; see the group's KNOWN GAP in
        // [forgeFlags]); the storage-full toast still shows, so the bot sells first
        "main_storage_full_toast_no_space 2520x1080" to listOf("full=true", "dots=3", "badge=true", "fever=true",
            "active=false", "request_dot=false", "mission=true"),
    )

    /**
     * Same-state groups -> reads left out of the same-reads comparison and of the tap check, with the reason. The FEVER
     * ring at 100 % shows through the dimmed Challenge / Storage popup of 17/12 on some sizes (the bot taps FEVER only on
     * the main screen); the Upgrade button's box falls on the cut card's orange label on the 20:9 / 21:9 frames of the
     * Upgrade panel's right end (the button is under the panel; the badge leads to no tap there).
     */
    private val forgeSameMask = mapOf(
        "challenge_popup" to setOf("fever"), "storage" to setOf("fever"), "upgrade_locked_complete" to setOf("badge"),
        "upgrade_affordable_locked_complete" to setOf("badge"),
    )

    /**
     * Groups whose game state is the same on every size (a still screen, or a popup over it, captured size after size
     * without anything changing): only these must give the same reads at every size (the storage count included), the
     * same price arrows on 16:9 and the same pixels as 1920 x 1080 under every fixed tap box. The other groups were
     * captured over minutes while the forge kept running, so the game itself differs between sizes, for example
     * main_fever_ready_mission_done (the FEVER ring and the Challenge label animate: the boxes differ by 12-18). Every
     * frame of every group still gets the geometry, the expected screen and the tap safety checks. Every group must be
     * listed in exactly one of [forgeSameState] and [forgeStateDiffers], so a group captured later is never left out
     * of the same-reads checks without a decision.
     */
    private val forgeSameState = setOf(
        "challenge_popup", "crafting_info", "main_exchange_fever_locked", "storage", "upgrade_affordable",
        "upgrade_unaffordable", "request_daily_locked", "request_daily_all_complete",
        "request_daily_claimable", "request_daily_claimed",
        "challenge_popup_ready", "challenge_failed", "challenge_success", "challenge_retry_confirm",
        "level_up_new_crafting", "upgrade_locked_complete",
        // 17/12 popups captured in one run each (idle-forge/calib/NOTES.md)
        "request_daily_scrolled", "upgrade_affordable_2", "upgrade_affordable_locked_complete",
        "upgrade_all_locked", "upgrade_idle_00", "upgrade_idle_01",
        // Lv. 71 (17/12): the red prices next to "Unlocks at Lv. N" cards, one still panel (no 1920 x 1080 frame, so no
        // pixel comparison under the tap boxes)
        "upgrade_unaffordable_locked",
        // Lv. 70 (17/12): the full Storage panel (the storage is full, so nothing changes between sizes)
        "storage_full_many_items",
    )

    /** "group size tap" whose box pixels are not compared with 1920 x 1080 although the group is in [forgeSameState]:
     *  the forge behind the panel animates there (every other read of the frame is still compared). Upgrade panel at
     *  Lv. 71, 1726 x 1080 (17/12): a sparkle over the furnace under UPGRADE_CLOSE (box diff 14.1). */
    private val forgeBoxAnimated = setOf("upgrade_unaffordable 1726x1080 close_upgrade")

    /** Groups whose game state changed between sizes (see [forgeSameState]): per-frame checks only. */
    private val forgeStateDiffers = setOf(
        "main_fever_ready_mission_done",
        // the forge kept making items between sizes (storage count 10 / 11 of 14, 0..3 of 14), FEVER animating
        "main_challenge_open_request_dot", "main_request_dot", "main_fever_active_7", "main_fever_active_2",
        "main_fever_active_storage_full",
        "main_fever_ready",
        // the Challenge battle and the animations of [forgeTransition]
        "challenge_battle", "challenge_intro", "challenge_countdown_1",
        // the level-cap account: the forge kept making items between sizes (main storage count 875..882), the FEVER
        // flame animates; the single-size groups have nothing to compare with; the price
        // arrows blink, so the affordable Upgrade frames differ in the arrow phase
        "main_n_badges_fever_ready", "main_upgrade_arrow_exchange_n", "main_fever_active_4",
        "main_after_sell_coins_2", "main_storage_empty", "upgrade_bought_flash",
        "upgrade_bought_toast", "upgrade_bought_locked", "upgrade_bought_resorted", "challenge_pressed_main",
        "challenge_start", "challenge_battle_skill_flash",
        // the live run's single-size Request frames; the single 13/12 all-claimed frame (template source)
        "request_live_before_claim", "request_live_claim_banner", "request_live_after_stop", "request_daily_all_complete_2",
        // 17/12 main screens: the forge kept making items between sizes and the FEVER ring / Challenge label animate;
        // main_fever_active: 1920 x 1080 was taken in a later round
        "main_fever_active", "main_fever_charging", "main_artena_tired", "main_storage_full_toast_no_space",
        "main_exchange_n_mission_done", "main_upgrade_arrow_exchange_n_mission_done",
        "main_n_badges_request_dot_fever_ready_mission_done",
        "main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done",
        // Lv. 70 (17/12): the Mission glow pulses and the Challenge label blinks between sizes
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold",
    )

    /**
     * Price arrows the bot may tap (cards with the orange arrow, the whole card on screen), read by eye: group -> count
     * on 16:9 frames, "group size" -> count of that frame (the blinking arrows at their dimmest phase too:
     * upgrade_affordable 1920 x 1080 of 17/12, 0.70-0.75 against ForgeLayout.ARROW_THRESHOLD 0.65).
     * upgrade_locked_complete: locked cards ("Unlocks at Lv. N", padlock) and Auto Forging "Upgrade Complete" have no
     * arrow, so nothing to buy; upgrade_affordable_locked_complete: the same right end with two cards still to buy (the
     * left one cut by the panel edge); upgrade_all_locked: every card "Unlocks at Lv." (low level). upgrade_bought_*: the
     * bought card (first) flashes, turns "Unlocks at Lv. 63" without arrow, then leaves the front and the cards shift
     * left; the 6th card is cut by the panel edge.
     */
    private val forgeArrows = mapOf(
        // red prices (not enough gold) are no arrow (ForgeLayout.ARROW_GREEN)
        "upgrade_affordable_2" to 5, "upgrade_locked_complete" to 0, "upgrade_unaffordable" to 0,
        "upgrade_unaffordable_locked" to 0,
        "upgrade_bought_flash" to 4, "upgrade_bought_toast" to 4, "upgrade_bought_locked" to 4,
        "upgrade_bought_resorted" to 5, "upgrade_affordable" to 5, "upgrade_affordable_locked_complete" to 2,
        "upgrade_all_locked" to 0, "upgrade_idle_00" to 0, "upgrade_idle_01" to 0,
    )
    private val forgeFrameArrows = mapOf(
        // a 6th whole card on the wide frames (the 7th is cut by the panel edge, its arrow hidden)
        "upgrade_affordable 2160x1080" to 6, "upgrade_affordable 2340x1080" to 6,
        "upgrade_affordable 2400x1080" to 6, "upgrade_affordable 2520x1080" to 6,
        "upgrade_affordable_2 2160x1080" to 6, "upgrade_affordable_2 2340x1080" to 6,
        "upgrade_affordable_2 2400x1080" to 6, "upgrade_affordable_2 2520x1080" to 6,
        // the right end on 20:9 / 21:9: a third card with its arrow (the left one cut by the panel edge)
        "upgrade_affordable_locked_complete 2340x1080" to 3, "upgrade_affordable_locked_complete 2400x1080" to 3,
        "upgrade_affordable_locked_complete 2520x1080" to 3,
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
        "main_fever_active_4 1920x1080" to 34,
        // settled after Sell All: 0 / 1415
        "main_storage_empty 1920x1080" to 0,
        // the narrowest digit read of the set ('6' over '5', gap 0.0997 vs DIGIT_MARGIN 0.08): keep this frame
        "challenge_pressed_main 1920x1080" to 61,
    )

    /** Request popup groups -> the leftmost card shows "Complete" (every daily card claimed). */
    private val forgeRequestComplete = mapOf(
        "request_daily_all_complete" to true, "request_daily_claimable" to false, "request_daily_claimed" to false,
        "request_daily_locked" to false, "request_daily_all_complete_2" to true,
        "request_daily_scrolled" to false,
    )

    /**
     * Groups whose storage count (items, capacity) is the same at every size (the storage full: nothing more is made).
     */
    private val forgeCounts = mapOf(
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold" to Pair(1970, 1970),
    )

    /** KNOWN GAPS, "group size" whose [forgeCounts] count is not read today (the reason at each entry). */
    private val forgeCountGaps = setOf<String>()

    /** Groups -> the red "N" badge on the Upgrade button (not opened since the daily reset), at every size. */
    private val forgeUpgradeNew = mapOf(
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold" to true,
    )

    /** Groups -> the "Tap to close" point in the base frame of 16:9 (moved by the lock's centre offset when wider). */
    private val forgeTapClose = mapOf("storage_full_many_items" to Pair(479, 520))

    /**
     * Artena tired (stamina ring empty or under ~1/4: FEVER at 100 % is not tapped): group -> every size, "group size"
     * -> that frame instead (checked against the portrait of each frame, 17/12).
     */
    private val forgeTired = mapOf(
        "main_artena_tired" to true,
        // the storage full hides Artena's stamina bubble (no ring): tired at every size, so no FEVER tap (the bot sells)
        "main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done" to true,
        "main_n_badges_challenge_open_storage_full_many_items_mission_gold" to true,
        // FEVER ready and Artena rested (FEVER is tapped), except the frames where the portrait is faded (stamina
        // near 0): 1440 x 810, 1512 x 1080, 1800 x 1080 and, slightly, 2520 x 1080
        "main_n_badges_request_dot_fever_ready_mission_done" to false,
        "main_n_badges_request_dot_fever_ready_mission_done 1440x810" to true,
        "main_n_badges_request_dot_fever_ready_mission_done 1512x1080" to true,
        "main_n_badges_request_dot_fever_ready_mission_done 1800x1080" to true,
        "main_n_badges_request_dot_fever_ready_mission_done 2520x1080" to true,
        // FEVER charging (nothing to tap either way): the ring drains and refills between sizes; faded portrait on
        // 1280 x 720, 1512 x 1080, 1800 x 1080 and 2340 x 1080, an empty ring on 1728 x 1080. 960 x 540 shows an empty
        // ring too, but its pale outline counts as blue (not tired): a doubtful read, harmless while FEVER is not ready
        "main_fever_charging" to false,
        "main_fever_charging 1280x720" to true, "main_fever_charging 1512x1080" to true,
        "main_fever_charging 1728x1080" to true, "main_fever_charging 1800x1080" to true,
        "main_fever_charging 2340x1080" to true,
    )

    /**
     * The Steam 13/12 kinds that share the Idle Forge folder (4 window sizes 960 x 540 .. 1920 x 1080 taken on the PC,
     * names in idle-forge/tests/calib_sets.json 'steam_kinds'): left out of [idleForge_sameReadsAtEverySize] as when
     * they had a folder of their own; the PC test_multiscale, [idleForge_steamMissionDoneGold_everySize] and
     * [idleForge_requestFooter_everySize] (brought to the base frame like the PC tool) check them.
     */
    private val steamKinds: Set<String> by lazy {
        io.github.maiduchung2004.arkysuite.core.forge.ForgeCalib.set("steam_kinds").toSet()
    }

    /**
     * The Date Changed dialog (game-wide, calib/game_common/epic_seven_1.0.1053: the dialog over a dimmed screen) through
     * the whole :app path, with the lock of that size where the Idle Forge folder has one (main_exchange_fever_locked):
     * never the Request screen or popup, no bright Request footer, and no read that leads to a tap.
     */
    @Test
    fun idleForge_dateChangedPopup_noRequestNoTap() {
        val common = calibDir("calib/game_common/epic_seven_1.0.1053")
        val sizes = frames(common)["popup_date_changed"].orEmpty()
        Assume.assumeTrue("no popup_date_changed frame", sizes.isNotEmpty())
        val mains = frames(calib("idle-forge"))["main_exchange_fever_locked"].orEmpty()
        val fails = ArrayList<String>()
        for ((size, f) in sizes) {
            val img = base(f, ForgeLayout.WIDE_ANCHORS).img
            val lk = mains[size]?.let { RealForgeVision(ForgeAssets.shared).lock(base(it, ForgeLayout.WIDE_ANCHORS).img) }
            val layout = (lk as? ForgeLock.Locked)?.layout ?: ForgeLayout.provisional(img.width)
            val v = RealForgeVision(ForgeAssets.shared, layout)
            val scr = v.screen(img)
            val read = "screen=${scr?.id} popup=${v.popup(img)?.id} full=${v.storageFull(img)} fever=${v.feverReady(img)} " +
                "request_dot=${v.requestDot(img)} mission=${v.missionClaimable(img)} sell_all=${v.sellAllReady(img)}"
            println("popup_date_changed $size baseW ${img.width}: $read")
            if (scr == ForgeScreen.REQUEST || v.popup(img) == ForgeScreen.REQUEST) fails += "$size: Request ($read)"
            if (footerBright(footer(img, layout))) fails += "$size: bright Request footer ($read)"
            for (tap in forgeTapFlags) if (!" $read ".contains(" $tap=false ")) fails += "$size: $tap ($read)"
        }
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    @Test
    fun idleForge_sameReadsAtEverySize() {
        val dir = calib("idle-forge")
        val all = frames(dir)
        val mains = all.getValue("main_exchange_fever_locked")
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
            if (kind in steamKinds) continue                // Steam: test_multiscale and the tests named in [steamKinds]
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
                    " tired=${v.artenaTired(img)} upgrade_new=${v.upgradeNew(img)} glow=${"%.3f".format(v.missionGlow(img))}" +
                    " tap_close=${v.tapClosePoint(img)}" +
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
                val mask = forgeSameMask[kind].orEmpty()
                for (tap in forgeTapFlags) if (tap !in mask && flags.none { it.startsWith("$tap=") }) {
                    assertTrue("$kind $size: $tap=false (read $read)", " $read ".contains(" $tap=false "))
                }
                forgeRequestComplete[kind]?.let { assertEquals("$kind $size leftmost Request card Complete", it, v.requestLeftmostComplete(img)) }
                (forgeTired[gap] ?: forgeTired[kind])?.let { assertEquals("$kind $size Artena tired", it, v.artenaTired(img)) }
                forgeUpgradeNew[kind]?.let { assertEquals("$kind $size Upgrade N badge", it, v.upgradeNew(img)) }
                if (gap !in forgeCountGaps) forgeCounts[kind]?.let { assertEquals("$kind $size storage count", it, count) }
                forgeTapClose[kind]?.let { (x, y) ->
                    // the tap_close region's shift from the PC layout (the lock's centre group on the wide frames)
                    val dx = layout.TAP_CLOSE_REGION.x0 - ForgeLayout.PC.TAP_CLOSE_REGION.x0
                    val dy = layout.TAP_CLOSE_REGION.y0 - ForgeLayout.PC.TAP_CLOSE_REGION.y0
                    val p = v.tapClosePoint(img)
                    assertTrue("$kind $size tap_close $p, want (${x + dx}, ${y + dy}) +-2",
                        p != null && abs(p.first - x - dx) <= 2 && abs(p.second - y - dy) <= 2)
                }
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
                    val sameRead = mask.fold(read) { r, k -> r.replace(Regex(" $k=\\S+"), " $k=?") }
                    if (refRead == null) refRead = sameRead
                    assertEquals("$kind $size reads differ from the other sizes", refRead, sameRead)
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
                    if (ref == null || !same || "$gap $name" in forgeBoxAnimated) continue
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
     * Upgrade groups -> RealForgeVision.upgradesLeft at every size (forge.py upgrades_left, read on the lock of that
     * size like the run): true while a card still has a price (a coin or an orange arrow, yellow or red), false when
     * every card wholly on screen is "Upgrade Complete" or "Unlocks at Lv. N" (only then may a lost Challenge get Retry).
     */
    private val forgeUpgradesLeft = mapOf(
        "upgrade_affordable" to true, "upgrade_affordable_2" to true, "upgrade_affordable_locked_complete" to true,
        "upgrade_unaffordable" to true, "upgrade_unaffordable_locked" to true,
        // a card just bought (its flash, the toast, "Unlocks at Lv. 63", the cards shifted): the others keep a price
        "upgrade_bought_flash" to true, "upgrade_bought_toast" to true, "upgrade_bought_locked" to true,
        "upgrade_bought_resorted" to true,
        "upgrade_all_locked" to false, "upgrade_locked_complete" to false,
        "upgrade_idle_00" to false, "upgrade_idle_01" to false,
    )

    /** "group size" -> RealForgeVision.retryConfirm: the "Promotion Challenge again?" dialog (lit, then fading on the
     *  next frame); null on every other frame of the folder. */
    private val forgeRetryConfirm = mapOf(
        "challenge_retry_confirm 2340x1080" to RetryAsk.LIT, "challenge_retry_confirm 2400x1080" to RetryAsk.FADING,
    )

    /**
     * The checks after a lost Challenge through the whole :app path at every BlueStacks size, on the lock of each size
     * (main_exchange_fever_locked): [forgeUpgradesLeft] for every Upgrade group, [forgeRetryConfirm] on every frame of
     * the folder (the Steam kinds too). A size that reads otherwise fails with its read.
     */
    @Test
    fun idleForge_upgradesLeftAndRetryConfirm_everySize() {
        val all = frames(calib("idle-forge"))
        val locks = HashMap<String, ForgeLayout>()
        for ((size, f) in all.getValue("main_exchange_fever_locked")) {
            val lk = RealForgeVision(ForgeAssets.shared).lock(base(f, ForgeLayout.WIDE_ANCHORS).img)
            assertTrue("main $size: lock $lk", lk is ForgeLock.Locked)
            locks[size] = (lk as ForgeLock.Locked).layout
        }
        val fails = ArrayList<String>()
        val seen = HashSet<String>()
        var upgrades = 0
        for ((kind, sizes) in all) for ((size, f) in sizes) {
            val img = base(f, ForgeLayout.WIDE_ANCHORS).img
            val layout = locks[size] ?: ForgeLayout.provisional(img.width)
            val v = RealForgeVision(ForgeAssets.shared, layout)
            val ask = v.retryConfirm(img)
            val wantAsk = forgeRetryConfirm["$kind $size"]
            if (wantAsk != null) seen.add("$kind $size")
            if (ask != wantAsk) fails += "$kind $size: retryConfirm $ask, want $wantAsk"
            val want = forgeUpgradesLeft[kind] ?: continue
            val got = v.upgradesLeft(img)
            println("$kind $size baseW ${img.width} panel ${layout.UPGRADE_PANEL_X} inner ${layout.UPGRADE_PANEL_INNER_X}: " +
                "upgradesLeft=$got arrows=${v.priceArrows(img).size}")
            if (got != want) fails += "$kind $size: upgradesLeft $got, want $want"
            upgrades++
        }
        assertEquals("retry dialog frames found", forgeRetryConfirm.keys, seen)
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("only $upgrades Upgrade frames", upgrades >= 100)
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
     * no other frame of the BlueStacks and Steam captures. Prints the min positive and the max bright negative score.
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
        // Steam 13/12 (4 window sizes; its request_* frames are the popup) and the older Request captures of
        // calib/regressions (PC and phone, calib_sets.json 'request_pc' / 'request_phone': the request_* frames are the
        // popup, main_* the forge) are brought to the base frame like the PC tool (ForgeCalib.toBase)
        val toBase = io.github.maiduchung2004.arkysuite.core.forge.ForgeCalib::toBase
        for ((kind, sizes) in frames(dir)) for ((size, f) in sizes) {
            if (kind in forgeTransition) continue           // mid-animation: may be a popup fading in
            val img = if (kind in steamKinds) toBase(VisionFixtures.decode(f)) else base(f, ForgeLayout.WIDE_ANCHORS).img
            check("$kind $size", img, kind.startsWith("request_"))
        }
        val calibSets = io.github.maiduchung2004.arkysuite.core.forge.ForgeCalib
        val reg = File(dir.parentFile, calibSets.REG)
        for (name in calibSets.set("request_pc") + calibSets.set("request_phone")) {
            val f = File(reg, name)
            if (!f.isFile) continue
            check("${calibSets.REG}/$name", toBase(VisionFixtures.decode(f)), name.startsWith("request_"))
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
     * One Challenge run of the level-cap account (13/12, 1920 x 1080, idle-forge/calib/NOTES.md), on top of
     * [idleForge_sameReadsAtEverySize]: "START" after the countdown is no screen or the running Challenge (never main,
     * a popup or a result: the bot waits, no tap). Prints the challenge_intro score / brightness on START and the Mission
     * glow of main_upgrade_arrow_exchange_n at every size (known gap 2160 x 1080, see [forgeFrameFlags]). (The frame of
     * the success popup still opening left the folder on 17/12: opening frames are not kept.)
     */
    @Test
    fun idleForge_challengeRunFrames() {
        val dir = calib("idle-forge")
        val all = frames(dir)
        val start = all["challenge_start"]?.get("1920x1080")
        Assume.assumeTrue("challenge_start frame missing: skipped", start != null)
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
        // the storage count under the coins of main_after_sell_coins_2: unread or 0 / 1415, never another number
        all["main_after_sell_coins_2"]?.get("1920x1080")?.let { f ->
            val c = v.storageCount(base(f, ForgeLayout.WIDE_ANCHORS).img)
            assertTrue("main_after_sell_coins_2 storage count $c", c == null || c == Pair(0, 1415))
        }
        // the Mission glow of main_upgrade_arrow_exchange_n (Mission 1/1 on every size)
        for ((size, f) in all["main_upgrade_arrow_exchange_n"].orEmpty()) {
            val img = base(f, ForgeLayout.WIDE_ANCHORS).img
            // the lock of this size (on its main_exchange_fever_locked frame), as the bot and [idleForge_sameReadsAtEverySize] use
            val lk = all["main_exchange_fever_locked"]?.get(size)?.let { RealForgeVision(ForgeAssets.shared).lock(base(it, ForgeLayout.WIDE_ANCHORS).img) }
            val l = (lk as? ForgeLock.Locked)?.layout ?: ForgeLayout.provisional(img.width)
            val g = RealForgeVision(ForgeAssets.shared, l).missionGlow(img)
            println("main_upgrade_arrow_exchange_n $size: mission glow ${"%.3f".format(g)} (MISSION_GLOW ${ForgeLayout.MISSION_GLOW})")
        }
    }

    /**
     * A still Upgrade panel taken twice 1 s apart (17/12, upgrade_idle_00 / _01 at 1920 x 1080 and 2400 x 1080, as the
     * PC forge.card_changed idle pairs): through the whole :app path, no card counts as changed at any x of the card row
     * (the bot would take an idle panel for a buy that went through).
     */
    @Test
    fun idleForge_upgradeIdlePair_noCardChanged() {
        val all = frames(calib("idle-forge"))
        val a = all["upgrade_idle_00"].orEmpty()
        val b = all["upgrade_idle_01"].orEmpty()
        Assume.assumeTrue("upgrade_idle_00 / _01 frames missing: skipped", a.isNotEmpty() && b.isNotEmpty())
        val fails = ArrayList<String>()
        var checked = 0
        for ((size, f) in a) {
            val g = b[size] ?: continue
            val x = base(f, ForgeLayout.WIDE_ANCHORS).img
            val y = base(g, ForgeLayout.WIDE_ANCHORS).img
            val v = RealForgeVision(ForgeAssets.shared, ForgeLayout.provisional(x.width))
            assertEquals("upgrade_idle_00 $size screen", ForgeScreen.UPGRADE, v.screen(x))
            assertEquals("upgrade_idle_01 $size screen", ForgeScreen.UPGRADE, v.screen(y))
            val changed = (60 until x.width - 40 step 24).filter { v.cardChanged(x, y, it) }
            println("upgrade_idle $size baseW ${x.width}: changed at $changed")
            if (changed.isNotEmpty()) fails += "$size: card changed at $changed"
            checked++
        }
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
        assertTrue("only $checked idle pairs", checked >= 2)
    }

    /**
     * The Steam frames of 13/12 (in idle-forge/calib/epic_seven_1.0.1053, LOCAL ONLY) of the main screen with a finished
     * Mission whose reward is gold (main_mission_done_gold, 960 x 540 .. 1920 x 1080): main screen, the Mission card
     * claimable, 4 Challenge dots, nothing else to tap. The storage count moved by one item between sizes (901 / 902),
     * so it is not compared.
     */
    @Test
    fun idleForge_steamMissionDoneGold_everySize() {
        val dir = calib("idle-forge")
        val sizes = frames(dir)["main_mission_done_gold"].orEmpty()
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
