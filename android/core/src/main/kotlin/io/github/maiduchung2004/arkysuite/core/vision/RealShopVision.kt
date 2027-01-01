package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.WideFrame
import io.github.maiduchung2004.arkysuite.core.image.FImg
import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.ocr.GlyphReader
import io.github.maiduchung2004.arkysuite.core.ocr.NumberReader
import io.github.maiduchung2004.arkysuite.core.ocr.Segmenter
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

class RealShopVision(
    val assets: ShopAssets,
    override val layout: ShopLayout = ShopLayout.PC,
    val wide: Boolean = false,
) : ShopVision {

    val numbers = NumberReader(assets.digits, GlyphReader(assets.glyphs))
    private val resGoldRmb: FImg = ColorChecks.redMinusBlue(assets.resGold, assets.resGold.height)
    private val shopMarkMean = assets.shopMark.mean()


    private class MarkCache(val img: Img, val exact: Boolean, val result: Pair<Match, Double>)

    @Volatile
    private var markCache: MarkCache? = null

    fun shopMarkMatch(img: Img): Pair<Match, Double> {
        val exact = Ncc.exact
        markCache?.let { if (it.img === img && it.exact == exact) return it.result }
        val m = Ncc.best(img, assets.shopMark, layout.SHOP_MARK_REGION)
        return Pair(m, brightness(img, m, assets.shopMark, shopMarkMean)).also { markCache = MarkCache(img, exact, it) }
    }

    /** Relative to the template: the match score alone ignores brightness. */
    private fun brightness(img: Img, m: Match, mark: Img, markMean: Double = mark.mean()): Double =
        ImgOps.meanInRect(img, m.x, m.y, m.x + mark.width, m.y + mark.height) / max(1.0, markMean)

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

    override fun isLoading(img: Img): Boolean = ColorChecks.connectionLoading(img)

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

    /** Not under the darkening loading overlay, which [isBuyPopup] still matches. */
    override fun isBuyPopupClear(img: Img): Boolean = isClear(img, buyPopupMatch(img), assets.buyPopup)
    override fun isRefreshPopupClear(img: Img): Boolean = isClear(img, refreshPopupMatch(img), assets.refreshPopup)

    private fun isClear(img: Img, m: Match, header: Img): Boolean =
        m.score >= ShopLayout.SCREEN_THRESHOLD && brightness(img, m, header) > ShopLayout.SHOP_BRIGHT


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
        if (n == 0) return false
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

    override fun coinYs(img: Img): List<Int> = coins(img).map { it.y }.sorted()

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

    private fun readNumber(img: Img, box: Rect, expected: Long?): Long? = numbers.read(img, cut(img, box), expected)

    private fun cut(img: Img, box: Rect): Rect = if (wide) Segmenter.cutAfterNumber(img, box) else box

    private fun readOtherPhase(img: Img, which: Int, expected: Long?): Long? {
        val alt = (img as? WideFrame)?.hudAlt ?: return null
        val altBoxes = resourceBoxes(resourceIcons(alt)) ?: return null
        return readNumber(alt, if (which == 0) altBoxes.first else altBoxes.second, expected)
    }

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
        return ImgOps.meanAbsDiff(a, b)
    }

    override fun settleRegion(img: Img, point: Pair<Int, Int>): Img {
        val (x, y) = point
        return img.crop(max(0, x - 75), max(0, y - 22), x + 75, y + 22)
    }

    override fun settleDiff(prev: Img, cur: Img, point: Pair<Int, Int>): Double =
        meanAbsDiff(settleRegion(prev, point), settleRegion(cur, point))

    override fun balanceDiff(a: Img, b: Img): Int {
        val r = layout.BALANCE_REGION
        val before = a.crop(r.x0, r.y0, r.x1, r.y1)
        val after = b.crop(r.x0, r.y0, r.x1, r.y1)
        return before.data.indices.maxOf { abs((before.data[it].toInt() and 0xFF) - (after.data[it].toInt() and 0xFF)) }
    }

    private fun meanAbsDiff(a: Img, b: Img): Double = ImgOps.meanAbsDiff(a, b)

    companion object {
        fun forGeometry(assets: ShopAssets, g: Geometry): RealShopVision =
            RealShopVision(assets, g.layout(), wide = g.mode == FrameMode.WIDE)
    }
}
