package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.WideFrame
import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.ocr.GlyphReader
import io.github.maiduchung2004.arkysuite.core.ocr.NumberReader
import io.github.maiduchung2004.arkysuite.core.ocr.Segmenter
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * Port of e7bot.Vision + the numpy helpers of ShopBot (SPEC.md 1.5 port notes). Frames are base frames
 * (layout.baseW x layout.baseH, BGR). Thread-safe: the only state is a one-entry cache each of the shop mark and the coin
 * search (keyed by frame identity; an Img is immutable once built).
 */
class RealShopVision(
    val assets: ShopAssets,
    override val layout: ShopLayout = ShopLayout.PC,
    /** The WIDE balance rules (SPEC.md 2.3): Gold and Skystone read in the box cut after the number, the Skystone in
     *  the better phase of a [WideFrame]. Set by [forGeometry] for a WIDE geometry only. (The second try in
     *  [WideFrame.hudAlt], of the Gold and off WIDE of the Skystone, is not WIDE only.) */
    val wide: Boolean = false,
) : ShopVision {

    val numbers = NumberReader(assets.digits, GlyphReader(assets.glyphs))
    private val resGoldRmb: FImg = ColorChecks.redMinusBlue(assets.resGold, assets.resGold.height)
    private val shopMarkMean = assets.shopMark.mean()

    // ------------------------------------------------------------------------------------------------ screens

    private class MarkCache(val img: Img, val exact: Boolean, val result: Pair<Match, Double>)

    @Volatile
    private var markCache: MarkCache? = null

    /**
     * Best match of the shop mark (score, x, y) + brightness ratio. Cached for the last frame (by identity, like
     * [coins]): the bot often asks [isShop] and then [isShopCovered] about the same frame.
     */
    fun shopMarkMatch(img: Img): Pair<Match, Double> {
        val exact = Ncc.exact
        markCache?.let { if (it.img === img && it.exact == exact) return it.result }
        val m = Ncc.best(img, assets.shopMark, layout.SHOP_MARK_REGION)
        val t = assets.shopMark
        val bright = img.crop(m.x, m.y, m.x + t.width, m.y + t.height).mean() / max(1.0, shopMarkMean)
        return Pair(m, bright).also { markCache = MarkCache(img, exact, it) }
    }

    override fun shopMark(img: Img): Pair<Double, Double> {
        val (m, bright) = shopMarkMatch(img)
        return Pair(m.score, bright)
    }

    override fun isShop(img: Img): Boolean {
        val (s, b) = shopMark(img)
        return s >= ShopLayout.SCREEN_THRESHOLD && b > ShopLayout.SHOP_BRIGHT
    }

    override fun isShopCovered(img: Img): Boolean {
        val (s, b) = shopMark(img)
        return s >= ShopLayout.SCREEN_THRESHOLD && b <= ShopLayout.SHOP_BRIGHT
    }

    fun connRetryMatch(img: Img): Match = Ncc.best(img, assets.connRetry, layout.CONN_RETRY_REGION)

    override fun isConnectionError(img: Img): Boolean {
        if (!ColorChecks.connectionBand(img, layout)) return false
        if (!ColorChecks.connectionPlain(img, layout) &&
            connRetryMatch(img).score < ShopLayout.CONN_RETRY_THRESHOLD) return false
        return !isRefreshPopup(img) && !isBuyPopup(img)
    }

    fun buyPopupMatch(img: Img): Match = Ncc.best(img, assets.buyPopup, layout.BUY_POPUP_REGION)
    fun refreshPopupMatch(img: Img): Match = Ncc.best(img, assets.refreshPopup, layout.REFRESH_POPUP_REGION)

    override fun isBuyPopup(img: Img): Boolean = buyPopupMatch(img).score >= ShopLayout.SCREEN_THRESHOLD
    override fun isRefreshPopup(img: Img): Boolean = refreshPopupMatch(img).score >= ShopLayout.SCREEN_THRESHOLD

    // ------------------------------------------------------------------------------------------------ items / rows

    /** find_all of the item icon in ICON_REGION at ITEM_THRESHOLD. */
    fun itemMatches(img: Img, item: Item): List<Match> =
        Ncc.findAll(img, assets.items.getValue(item), layout.ICON_REGION, ShopLayout.ITEM_THRESHOLD)

    override fun findItem(img: Img, item: Item): List<ItemHit> {
        val out = ArrayList<ItemHit>()
        for (m in itemMatches(img, item)) {
            val by = m.y + layout.BUY_BTN_DY
            if (by + 12 >= layout.baseH) continue
            out.add(ItemHit(m.score, by, buyAvailable(img, by)))
        }
        return out
    }

    override fun buyAvailable(img: Img, buyY: Int): Boolean {
        val (x0, x1) = layout.BUY_COLOR_X
        val c = img.crop(x0, max(0, buyY - 8), x1, buyY + 8)
        val n = c.width * c.height
        if (n == 0) return false            // numpy: mean of nothing = nan, comparisons false
        var b = 0L
        var g = 0L
        var r = 0L
        for (p in 0 until n) {
            b += c.data[p * 3].toInt() and 0xFF
            g += c.data[p * 3 + 1].toInt() and 0xFF
            r += c.data[p * 3 + 2].toInt() and 0xFF
        }
        val mb = b.toDouble() / n
        val mg = g.toDouble() / n
        val mr = r.toDouble() / n
        return mg - mr > 10 && mg - mb > 12
    }

    @Volatile
    private var coinCache: Triple<Img, Boolean, List<Match>>? = null

    /** Coins of the price column: find_all(coin, COIN_REGION, 0.7, limit 8). Cached for the last frame. */
    fun coins(img: Img): List<Match> {
        val exact = Ncc.exact
        coinCache?.let { if (it.first === img && it.second == exact) return it.third }
        val r = Ncc.findAll(img, assets.coin, layout.COIN_REGION, ShopLayout.COIN_THRESHOLD, ShopLayout.COIN_LIMIT)
        coinCache = Triple(img, exact, r)
        return r
    }

    override fun listPosition(img: Img): ListPos {
        val ys = coins(img).map { it.y }
        fun near(v: Int) = ys.any { abs(it - v) <= 6 }
        if (near(layout.LIST_TOP_COIN_Y) && !near(layout.LIST_TOP_COIN_Y + layout.LIST_TOP_PROBE_DY)) return ListPos.TOP
        if (near(layout.LIST_BOTTOM_COIN_Y) && !near(layout.LIST_BOTTOM_COIN_Y + layout.LIST_BOTTOM_PROBE_DY)) {
            return ListPos.BOTTOM
        }
        return ListPos.MIDDLE
    }

    override fun rowIcons(img: Img): Map<Int, Img> {
        val out = LinkedHashMap<Int, Img>()
        for (m in coins(img)) {
            val top = m.y + layout.COIN_TO_BUY - layout.BUY_BTN_DY
            if (top >= 0 && top + layout.ICON_SIZE <= layout.baseH) {
                out[m.y] = Gray.bgr2gray(img.crop(layout.ICON_X, top, layout.ICON_X + layout.ICON_SIZE, top + layout.ICON_SIZE))
            }
        }
        return out
    }

    override fun iconsChanged(old: Map<Int, Img>, new: Map<Int, Img>): Boolean {
        if (old.isEmpty()) return false
        var any = false
        var mx = Double.NEGATIVE_INFINITY
        for ((y, icon) in new) {
            val nearest = old.keys.minByOrNull { abs(it - y) } ?: continue
            if (abs(nearest - y) > 4) continue
            val d = meanAbsDiff(icon, old.getValue(nearest))
            any = true
            if (d > mx) mx = d
        }
        return any && mx > ShopLayout.NEW_LIST_ICON_DIFF
    }

    override fun rowStates(img: Img): Map<Int, Boolean> {
        val out = LinkedHashMap<Int, Boolean>()
        for (m in coins(img)) {
            val by = m.y + layout.COIN_TO_BUY
            if (by + 12 < layout.baseH) out[by] = buyAvailable(img, by)
        }
        return out
    }

    override fun popupItemScore(img: Img, item: Item): Double =
        Ncc.bestScore(img, assets.popupItems.getValue(item), layout.POPUP_ICON_REGION)

    // ------------------------------------------------------------------------------------------------ resources

    /** Gold icon on red-minus-blue (float) and stone icon on colour, both in TOPBAR_REGION. */
    fun resourceIcons(img: Img): Pair<Match, Match> {
        val top = layout.TOPBAR_REGION
        val g = Ncc.best(ColorChecks.redMinusBlue(img, top.y1), resGoldRmb, top)
        val s = Ncc.best(img, assets.resStone, top)
        return Pair(g, s)
    }

    override fun resourceBoxes(img: Img): Pair<Rect, Rect>? = resourceBoxes(resourceIcons(img))

    private fun resourceBoxes(icons: Pair<Match, Match>): Pair<Rect, Rect>? {
        val (g, s) = icons
        if (g.score < ShopLayout.GOLD_ICON_MIN || s.score < ShopLayout.STONE_ICON_MIN) return null
        val gap = s.x - g.x
        if (!(gap > 60 && gap < 400)) return null
        val (y0, y1) = layout.RES_Y
        val gold = Rect(g.x + layout.GOLD_BOX_DX, y0, s.x + layout.GOLD_BOX_END_DX, y1)
        val stone = Rect(s.x + layout.STONE_BOX_DX, y0, min(layout.baseW, s.x + layout.STONE_BOX_DX + layout.STONE_BOX_W), y1)
        return Pair(gold, stone)
    }

    /**
     * A number is read in its [resourceBoxes] box, cut just after the number (Segmenter.cutAfterNumber) when [wide]
     * is set (SPEC.md 2.3); otherwise the whole box, as on the PC.
     */
    private fun readNumber(img: Img, box: Rect, expected: Long?): Long? = numbers.read(img, cut(img, box), expected)

    private fun cut(img: Img, box: Rect): Rect = if (wide) Segmenter.cutAfterNumber(img, box) else box

    /**
     * After [readNumber] gave null on [img]: when [img] is a [WideFrame], again in its [WideFrame.hudAlt] band with
     * its own box ([which] 0 Gold, 1 Skystone; cut when [wide]) (SPEC.md 2.3). The second read keeps the full rule of
     * [NumberReader.read], so it never accepts more than the first.
     */
    private fun readOtherPhase(img: Img, which: Int, expected: Long?): Long? {
        val alt = (img as? WideFrame)?.hudAlt ?: return null
        val altBoxes = resourceBoxes(resourceIcons(alt)) ?: return null
        return readNumber(alt, if (which == 0) altBoxes.first else altBoxes.second, expected)
    }

    /**
     * The Skystone. [wide]: in the [WideFrame.hudAlt] band instead of [img] when the stone icon matches better there
     * (SPEC.md 2.3: the number is then on the other screen column phase, sharp in the band). Otherwise on [img], then
     * [readOtherPhase] when that gives null (a LETTERBOX tablet: an "8" 0.007 from "6" on one phase at 1512 x 1080).
     */
    private fun readStone(img: Img, icons: Pair<Match, Match>, box: Rect, expected: Long?): Long? {
        val alt = if (wide) (img as? WideFrame)?.hudAlt else null
        if (alt != null) {
            val altIcons = resourceIcons(alt)
            val altBox = resourceBoxes(altIcons)?.second
            if (altBox != null && altIcons.second.score > icons.second.score) return readNumber(alt, altBox, expected)
            return readNumber(img, box, expected)
        }
        return readNumber(img, box, expected) ?: readOtherPhase(img, 1, expected)
    }

    /**
     * The Gold: on [img], then [readOtherPhase] when that gives null (SPEC.md 2.3: a blurred "5" of a 9-digit Gold on
     * a WIDE frame, or an "8" near a "6" on a LETTERBOX tablet, can fall under a reader's margin on one phase and read
     * sure on the other).
     */
    private fun readGold(img: Img, box: Rect, expected: Long?): Long? =
        readNumber(img, box, expected) ?: readOtherPhase(img, 0, expected)

    override fun readResources(img: Img, expectGold: Long?, expectStone: Long?): Resources {
        val icons = resourceIcons(img)
        val boxes = resourceBoxes(icons) ?: return Resources(null, null)
        return Resources(readGold(img, boxes.first, expectGold), readStone(img, icons, boxes.second, expectStone))
    }

    override fun readResource(img: Img, which: Int, expected: Long?): Long? {
        val icons = resourceIcons(img)
        val boxes = resourceBoxes(icons) ?: return null
        return if (which == 0) readGold(img, boxes.first, expected) else readStone(img, icons, boxes.second, expected)
    }

    // ------------------------------------------------------------------------------------------------ motion

    override fun motionSignature(img: Img): ShortArray {
        val (y0, y1) = layout.MOTION_Y
        val cols = layout.MOTION_COLUMNS
        val w = cols.sumOf { it.second - it.first }
        val h = y1 - y0
        val out = ShortArray(w * h)
        var o = 0
        for (y in y0 until y1) for ((x0, x1) in cols) for (x in x0 until x1) {
            val i = (y * img.width + x) * img.channels
            out[o++] = Gray.of(img.data[i].toInt() and 0xFF, img.data[i + 1].toInt() and 0xFF,
                img.data[i + 2].toInt() and 0xFF).toShort()
        }
        return out
    }

    override fun motionDiff(a: ShortArray, b: ShortArray): Double {
        require(a.size == b.size) { "motion signatures differ in size" }
        if (a.isEmpty()) return 0.0
        var s = 0L
        for (i in a.indices) s += abs(a[i] - b[i])
        return s.toDouble() / a.size
    }

    override fun settleRegion(img: Img, point: Pair<Int, Int>): Img {
        val (x, y) = point
        return img.crop(max(0, x - 75), max(0, y - 22), x + 75, y + 22)
    }

    override fun settleDiff(prev: Img, cur: Img, point: Pair<Int, Int>): Double =
        meanAbsDiff(settleRegion(prev, point), settleRegion(cur, point))

    private fun meanAbsDiff(a: Img, b: Img): Double {
        require(a.data.size == b.data.size) { "images differ in size" }
        if (a.data.isEmpty()) return 0.0
        var s = 0L
        for (i in a.data.indices) s += abs((a.data[i].toInt() and 0xFF) - (b.data[i].toInt() and 0xFF))
        return s.toDouble() / a.data.size
    }

    companion object {
        /** The vision a Secret Shop session uses on the frames of [g]: its layout width, [wide] for a WIDE geometry. */
        fun forGeometry(assets: ShopAssets, g: Geometry): RealShopVision =
            RealShopVision(assets, g.layout(), wide = g.mode == FrameMode.WIDE)
    }
}
