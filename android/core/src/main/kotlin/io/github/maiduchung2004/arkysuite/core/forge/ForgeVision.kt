package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect

sealed class ForgeLock {
    data class Locked(val layout: ForgeLayout) : ForgeLock()
    data class NotForge(val detail: String) : ForgeLock()
    data class Unsupported(val detail: String) : ForgeLock()
}

enum class ButtonState { LIT, OFF }

enum class RetryAsk { LIT, FADING }

data class ButtonStyle(val mean: Double, val sat: Double, val white: Int)

interface ForgeVision {
    val layout: ForgeLayout

    fun lock(img: Img): ForgeLock

    fun screen(img: Img): ForgeScreen?

    fun gameVisible(img: Img): Boolean
    fun popup(img: Img): ForgeScreen?
    fun requestTab(img: Img): Boolean
    fun resultPopupAligned(img: Img, kind: ForgeScreen): Boolean
    fun tapClosePoint(img: Img): Pair<Int, Int>?
    fun storageFull(img: Img): Boolean
    fun storageCount(img: Img): Pair<Int, Int>?
    fun feverActive(img: Img): Boolean
    fun feverReady(img: Img): Boolean
    fun stamina(img: Img): Int
    fun artenaTired(img: Img): Boolean = stamina(img) !in ForgeLayout.STAMINA_MIN..ForgeLayout.STAMINA_MAX
    fun upgradeBadge(img: Img): Boolean
    fun upgradeNew(img: Img): Boolean = false
    fun challengeDots(img: Img): Int
    fun missionGlow(img: Img): Double
    fun missionClaimable(img: Img): Boolean = missionGlow(img) >= ForgeLayout.MISSION_GLOW
    fun requestDot(img: Img): Boolean
    fun requestNew(img: Img): Boolean = false
    fun requestCardDots(img: Img): List<Int>
    fun requestDotsUnderBanner(img: Img): List<Int>
    fun requestLeftmostComplete(img: Img): Boolean
    fun sellAllReady(img: Img): Boolean
    fun buttonStyle(img: Img): ButtonStyle
    fun challengeButton(img: Img): ButtonState?
    fun priceArrows(img: Img): List<Pair<Int, Int>>
    fun upgradesLeft(img: Img): Boolean? = null
    fun retryConfirm(img: Img): RetryAsk? = null

    fun smallGray(img: Img, region: Rect): ShortArray
    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double
    fun missionChanged(before: Img, img: Img): Boolean
    fun cardChanged(before: Img, img: Img, ax: Int): Boolean
}
