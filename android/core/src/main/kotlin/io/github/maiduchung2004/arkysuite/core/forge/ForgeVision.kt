package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.vision.Rect

/** Result of [ForgeVision.lock]. */
sealed class ForgeLock {
    /** The offsets are known: [layout] is now [ForgeVision.layout]. */
    data class Locked(val layout: ForgeLayout) : ForgeLock()
    /** Not the forge main screen (a lock template scored below 0.75): wait, then err_forge_not_forge. Until the lock
     *  [ForgeVision.layout] is [ForgeLayout.provisional] for this width, so the screen can be told and a "Tap to
     *  close." popup, a Challenge result popup or the Upgrade panel can be closed (IdleForgeBot.lockLayout). */
    data class NotForge(val detail: String) : ForgeLock()
    /** Looks like the forge but the centre does not sit at (W - PC_W) / 2 (or the frame is narrower than PC_W). */
    data class Unsupported(val detail: String) : ForgeLock()
}

/** forge.py Challenge button style in the Promotion Rewards popup. */
enum class ButtonState { LIT, OFF }

/** forge.py retry_confirm: the "Promotion Challenge again?" dialog lit (Confirm may be tapped) or still fading in / out
 *  (wait). */
enum class RetryAsk { LIT, FADING }

/** (background brightness, background saturation, white text pixels) of the popup's Challenge button. */
data class ButtonStyle(val mean: Double, val sat: Double, val white: Int)

/**
 * What IdleForgeBot needs to know about a base frame (forge.py Vision + small_gray / card_changed / mission_changed).
 * [RealForgeVision] reads pixels; tests fake it from a scripted state.
 */
interface ForgeVision {
    /** The layout used by every other method: [ForgeLayout.PC] until [lock] succeeds on a wider frame, then the locked
     *  layout; after a [ForgeLock.NotForge] on a wider frame [ForgeLayout.provisional] for that width. */
    val layout: ForgeLayout

    /** Lock the layout offsets on this frame (spec section 2). A PC_W-wide frame always locks to [ForgeLayout.PC]. */
    fun lock(img: Img): ForgeLock

    fun screen(img: Img): ForgeScreen?

    /** The frame shows Artena's Idle Forge for sure (two marks or more: the main screen, the Upgrade panel, a known
     *  popup or Challenge screen), read on the current layout or, before the lock, the provisional one for this
     *  width. [layout] does not change. Used only to reopen a gate shut by a late window event. */
    fun gameVisible(img: Img): Boolean
    /** The known popup open ("Tap to close." and its title bright), or null. The Request popup: its "Daily Delivery"
     *  tab or its footer line bright (under the game's reward banner, which hides the tab, it is still the Request
     *  popup; it is tapped only while [requestTab] holds). */
    fun popup(img: Img): ForgeScreen?
    /** forge Vision.request_tab: the "Daily Delivery" tab of the Request popup shows bright (no reward banner over it).
     *  Only then are the card dots / "Complete" stamps read for a tap and the popup tapped. */
    fun requestTab(img: Img): Boolean
    /** The Challenge result popup [kind] sits where Back / Confirm are tapped: its title and "Tap to close." are
     *  within [ForgeLayout.POPUP_TOL] px of their PC x plus c. */
    fun resultPopupAligned(img: Img, kind: ForgeScreen): Boolean
    /** Centre of the bright "Tap to close." line, or null. */
    fun tapClosePoint(img: Img): Pair<Int, Int>?
    fun storageFull(img: Img): Boolean
    /** (items, capacity) read from the storage line "N/cap", or null when it cannot be read for sure (forge.py
     *  Vision.storage_count; flying "+N" numbers often cover the line). */
    fun storageCount(img: Img): Pair<Int, Int>?
    fun feverActive(img: Img): Boolean
    fun feverReady(img: Img): Boolean
    /** Blue pixels of Artena's stamina ring. */
    fun stamina(img: Img): Int
    fun artenaTired(img: Img): Boolean = stamina(img) !in ForgeLayout.STAMINA_MIN..ForgeLayout.STAMINA_MAX
    fun upgradeBadge(img: Img): Boolean
    fun upgradeNew(img: Img): Boolean = false
    fun challengeDots(img: Img): Int
    fun missionGlow(img: Img): Double
    fun missionClaimable(img: Img): Boolean = missionGlow(img) >= ForgeLayout.MISSION_GLOW
    /** The orange dot on the Request button of the forge main screen (something finished may be claimed). */
    fun requestDot(img: Img): Boolean
    fun requestNew(img: Img): Boolean = false
    /** x centres of the orange dots of the finished cards in the Request popup (Daily Delivery), left to right. */
    fun requestCardDots(img: Img): List<Int>
    /** forge request_leftmost_complete: the leftmost card of the Request popup (Daily Delivery, list not scrolled) and
     *  cards 2-4 show a bright "Complete" label, so every daily card was claimed. Covered, dimmed or not sure: false. */
    fun requestLeftmostComplete(img: Img): Boolean
    fun sellAllReady(img: Img): Boolean
    fun buttonStyle(img: Img): ButtonStyle
    /** LIT / OFF, or null when not sure (never pressed). */
    fun challengeButton(img: Img): ButtonState?
    /** Centres of the orange price arrows of the Upgrade panel, left to right. */
    fun priceArrows(img: Img): List<Pair<Int, Int>>
    /** forge upgrades_left: the Upgrade panel still has a card to buy (true: a price coin or an orange arrow, the price
     *  yellow or red), every card wholly on screen is done (false: at least [ForgeLayout.MIN_FULL_SLOTS] cards, each
     *  "Upgrade Complete" or "Unlocks at Lv. N"), or null when not sure. The default (and any doubt) is null, never
     *  false: false is what lets a lost Challenge be answered with Retry. */
    fun upgradesLeft(img: Img): Boolean? = null
    /** forge retry_confirm: the "Promotion Challenge again?" dialog, or null (also the default). */
    fun retryConfirm(img: Img): RetryAsk? = null

    /** forge.small_gray(img, region): half-size gray copy, to compare frames. */
    fun smallGray(img: Img, region: Rect): ShortArray
    /** np.abs(a - b).mean() of two [smallGray] results of the same region (0.0 when empty). */
    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double
    fun missionChanged(before: Img, img: Img): Boolean
    fun cardChanged(before: Img, img: Img, ax: Int): Boolean
}
