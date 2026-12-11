package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.image.Img

/**
 * Everything the bot asks about a base frame (SPEC.md 1.5). The real implementation is [RealShopVision] (port of
 * e7bot.Vision + the numpy bits of ShopBot); bot tests use a symbolic fake, so this stays an interface.
 * Python line numbers refer to secret-shop/e7bot.py.
 */
interface ShopVision {
    val layout: ShopLayout
    /** (score, brightness ratio) of the Refresh corner mark, 302-306. */
    fun shopMark(img: Img): Pair<Double, Double>
    /** score >= 0.75 && bright > 0.7, 308-311. */
    fun isShop(img: Img): Boolean
    /** score >= 0.75 && bright <= 0.7, 313-316. */
    fun isShopCovered(img: Img): Boolean
    fun isConnectionError(img: Img): Boolean
    fun isBuyPopup(img: Img): Boolean
    fun isRefreshPopup(img: Img): Boolean
    fun findItem(img: Img, item: Item): List<ItemHit>
    fun buyAvailable(img: Img, buyY: Int): Boolean
    fun listPosition(img: Img): ListPos
    /** coin y -> gray 57x57 icon of that row. */
    fun rowIcons(img: Img): Map<Int, Img>
    fun iconsChanged(old: Map<Int, Img>, new: Map<Int, Img>): Boolean
    /** buy y -> in stock (ShopBot.row_states 1152-1159). */
    fun rowStates(img: Img): Map<Int, Boolean>
    fun popupItemScore(img: Img, item: Item): Double
    /** (gold box, stone box) or null, find_resource_boxes 237-252. */
    fun resourceBoxes(img: Img): Pair<Rect, Rect>?
    fun readResources(img: Img, expectGold: Long? = null, expectStone: Long? = null): Resources
    /** Read only one resource (0 = gold, 1 = Skystone) to avoid running OCR on both boxes. */
    fun readResource(img: Img, which: Int, expected: Long? = null): Long? {
        val r = readResources(img, if (which == 0) expected else null, if (which == 1) expected else null)
        return if (which == 0) r.gold else r.skystone
    }
    /** ShopBot._small 791-795: gray of MOTION_COLUMNS x MOTION_Y side by side (445 x 217), as int16. */
    fun motionSignature(img: Img): ShortArray
    /** mean |a - b|. */
    fun motionDiff(a: ShortArray, b: ShortArray): Double
    /** wait_settled: mean |a - b| over BGR of the region y +- 22, x +- 75 around [point]. */
    fun settleDiff(prev: Img, cur: Img, point: Pair<Int, Int>): Double
    fun settleRegion(img: Img, point: Pair<Int, Int>): Img
}
