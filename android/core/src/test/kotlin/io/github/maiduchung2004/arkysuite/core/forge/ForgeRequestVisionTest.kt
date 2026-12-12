package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Img
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * The Request dots (RealForgeVision.requestDot / requestCardDots) on the local phone calib frames (LOCAL ONLY: skipped
 * without idle-forge/calib/request):
 *  - the forge main screen with the orange dot on the Request button (the Upgrade "N" badge, orange too, is not it);
 *  - the Request popup (Daily Delivery): 5 finished cards, the list scrolled with 4 finished cards and one 0/5, and
 *    the claimed state (4 "Complete" stamps and one 0/5, no dot).
 * Plus a synthetic frame (always runs): an orange dot counts, the same dot with a white "N" letter does not.
 */
class ForgeRequestVisionTest {

    private fun frame(rel: String): Img {
        val dir = ForgeCalib.orSkip()
        Assume.assumeTrue("$rel missing (local only)", File(dir.parentFile, rel).isFile)
        return ForgeCalib.base(rel)
    }

    private val phone = ForgeLayout.of(1207, 7, 53, 234)

    @Test
    fun mainScreen_requestDot_notTheUpgradeBadge() {
        val img = frame("calib/request/phone/main_after_claim_dot_still.png")
        val v = RealForgeVision(ForgeAssets.shared)
        val lock = v.lock(img)
        assertTrue("$lock", lock is ForgeLock.Locked)
        val l = v.layout
        assertEquals(53, l.col)
        assertEquals(ForgeScreen.MAIN, v.screen(img))
        assertTrue(v.requestDot(img))
        // the Upgrade badge area holds no dot-orange pixel worth a dot
        val b = l.UPGRADE_BADGE_BOX
        assertTrue(RealForgeVision.requestOrangeCount(img.crop(b.x0, b.y0, b.x1, b.y1)) < ForgeLayout.REQUEST_DOT_MIN)
        // without the dot (painted over with a pixel next to the box) the button reads as nothing to claim
        val r = l.REQUEST_DOT_BOX
        val bare = Img(img.width, img.height, img.channels, img.data.copyOf())
        val src = ((r.y0 - 2) * img.width + r.x0 - 2) * 3
        for (y in r.y0 until r.y1) for (x in r.x0 until r.x1) {
            for (ch in 0 until 3) bare.data[(y * img.width + x) * 3 + ch] = img.data[src + ch]
        }
        assertFalse(v.requestDot(bare))
    }

    @Test
    fun requestDot_orangeDot_notAnNBadge() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val r = phone.REQUEST_DOT_BOX
        val img = Img(r.x1 + 20, 543, 3, ByteArray((r.x1 + 20) * 543 * 3))
        fun paint(x: Int, y: Int, b: Int, g: Int, rr: Int) {
            val i = (y * img.width + x) * 3
            img.data[i] = b.toByte(); img.data[i + 1] = g.toByte(); img.data[i + 2] = rr.toByte()
        }
        val cx = (r.x0 + r.x1) / 2
        val cy = (r.y0 + r.y1) / 2
        for (y in r.y0 until r.y1) for (x in r.x0 until r.x1) {
            if ((x - cx) * (x - cx) + (y - cy) * (y - cy) <= 36) paint(x, y, 42, 96, 208)   // main-screen dot colour
        }
        assertTrue(v.requestDot(img))
        for (y in cy - 3..cy + 3) {                     // a white "N": two strokes and the diagonal
            paint(cx - 2, y, 255, 255, 255); paint(cx + 2, y, 255, 255, 255); paint(cx + (y - cy) / 2, y, 255, 255, 255)
        }
        assertFalse(v.requestDot(img))
    }

    @Test
    fun popup_finishedCards_dotsLeftToRight() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val done = frame("calib/request/phone/daily_done.png")
        assertEquals(ForgeScreen.REQUEST, v.popup(done))
        val dots = v.requestCardDots(done)
        assertEquals("$dots", 5, dots.size)
        // the dots sit at card centre - 22: unscrolled centres 184, 343, 503, 662, 821 (+c)
        for ((i, cx) in listOf(184, 343, 503, 662, 821).withIndex()) {
            assertTrue("$dots card $i", abs(dots[i] + ForgeLayout.REQUEST_CARD_DX - (cx + phone.c)) <= 4)
        }
        assertEquals(Pair(dots[0] + ForgeLayout.REQUEST_CARD_DX, ForgeLayout.REQUEST_CARD_Y), phone.requestCardTap(dots[0]))
    }

    @Test
    fun popup_specialDeliveryTab_noDots() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val done = frame("calib/request/phone/daily_done.png")
        assertTrue(v.requestDailyTab(done))
        // swap the tab backgrounds: Special Delivery selected (white), Daily Delivery not (beige)
        val img = Img(done.width, done.height, done.channels, done.data.copyOf())
        fun fill(r: io.github.maiduchung2004.arkysuite.core.vision.Rect, b: Int, g: Int, rr: Int) {
            for (y in r.y0 until r.y1) for (x in r.x0 until r.x1) {
                val i = (y * img.width + x) * 3
                img.data[i] = b.toByte(); img.data[i + 1] = g.toByte(); img.data[i + 2] = rr.toByte()
            }
        }
        fill(phone.REQUEST_SPECIAL_PATCH, 247, 247, 247)
        fill(phone.REQUEST_DAILY_PATCH, 233, 243, 247)
        assertFalse(v.requestDailyTab(img))
        assertEquals(emptyList<Int>(), v.requestCardDots(img))
    }

    @Test
    fun popup_scrolledList_fourDots() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val img = frame("calib/request/phone/daily_scrolled_one_left.png")
        assertEquals(ForgeScreen.REQUEST, v.popup(img))
        val dots = v.requestCardDots(img)
        assertEquals("$dots", 4, dots.size)
        assertTrue("$dots", dots.zipWithNext().all { (a, b) -> b > a })
    }

    @Test
    fun popup_claimed_noDot() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val img = frame("calib/request/phone/daily_claimed.png")
        assertEquals(ForgeScreen.REQUEST, v.popup(img))
        assertEquals(emptyList<Int>(), v.requestCardDots(img))
    }

    @Test
    fun pcMainScreen_withoutDot() {
        // the PC lock basis frame shows no dot on the Request button
        val img = frame("calib/user/u17.png")
        val v = RealForgeVision(ForgeAssets.shared)
        assertTrue(v.lock(img) is ForgeLock.Locked)
        assertFalse(v.requestDot(img))
    }
}
