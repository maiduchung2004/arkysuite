package io.github.maiduchung2004.arkysuite.core.vision

import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.image.Img

interface ShopVision {
    val layout: ShopLayout
    fun shopMark(img: Img): Pair<Double, Double>
    fun isShop(img: Img): Boolean
    fun isShopCovered(img: Img): Boolean
    fun isLoading(img: Img): Boolean
    fun isConnectionError(img: Img): Boolean
    fun isBuyPopup(img: Img): Boolean
    fun isRefreshPopup(img: Img): Boolean
    fun isBuyPopupClear(img: Img): Boolean
    fun isRefreshPopupClear(img: Img): Boolean
    fun findItem(img: Img, item: Item): List<ItemHit>
    fun buyAvailable(img: Img, buyY: Int): Boolean
    fun listPosition(img: Img): ListPos
    fun coinYs(img: Img): List<Int> = emptyList()
    fun rowIcons(img: Img): Map<Int, Img>
    fun iconsChanged(old: Map<Int, Img>, new: Map<Int, Img>): Boolean
    fun rowStates(img: Img): Map<Int, Boolean>
    fun popupItemScore(img: Img, item: Item): Double
    fun resourceBoxes(img: Img): Pair<Rect, Rect>?
    fun readResources(img: Img, expectGold: Long? = null, expectStone: Long? = null): Resources
    fun readResource(img: Img, which: Int, expected: Long? = null): Long? {
        val r = readResources(img, if (which == 0) expected else null, if (which == 1) expected else null)
        return if (which == 0) r.gold else r.skystone
    }
    fun motionSignature(img: Img): ShortArray
    fun motionDiff(a: ShortArray, b: ShortArray): Double
    fun settleDiff(prev: Img, cur: Img, point: Pair<Int, Int>): Double
    fun settleRegion(img: Img, point: Pair<Int, Int>): Img
    fun balanceDiff(a: Img, b: Img): Int
}
