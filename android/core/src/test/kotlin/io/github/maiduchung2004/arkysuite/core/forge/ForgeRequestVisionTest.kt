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
 * without idle-forge/calib/regressions):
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

    private val phone = ForgeLayout.of(1200, 7, 53, 232)

    @Test
    fun mainScreen_requestDot_notTheUpgradeBadge() {
        val img = frame(ForgeCalib.reg("main_request_dot_2_2400x1080.png"))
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
        val img = Img(r.x1 + 20, ForgeLayout.PC_H, 3, ByteArray((r.x1 + 20) * ForgeLayout.PC_H * 3))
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
        val done = frame(ForgeCalib.reg("request_daily_done_2400x1080.png"))
        assertEquals(ForgeScreen.REQUEST, v.popup(done))
        val dots = v.requestCardDots(done)
        assertEquals("$dots", 5, dots.size)
        // the dots sit at card centre - 22: unscrolled centres 182, 341, 499, 657, 816 (+c)
        for ((i, cx) in listOf(182, 341, 499, 657, 816).withIndex()) {
            assertTrue("$dots card $i", abs(dots[i] + ForgeLayout.REQUEST_CARD_DX - (cx + phone.c)) <= 4)
        }
        assertEquals(Pair(dots[0] + ForgeLayout.REQUEST_CARD_DX, ForgeLayout.REQUEST_CARD_Y), phone.requestCardTap(dots[0]))
    }

    @Test
    fun popup_specialDeliveryTab_noDots() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val done = frame(ForgeCalib.reg("request_daily_done_2400x1080.png"))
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
        val img = frame(ForgeCalib.reg("request_daily_scrolled_2400x1080.png"))
        assertEquals(ForgeScreen.REQUEST, v.popup(img))
        val dots = v.requestCardDots(img)
        assertEquals("$dots", 4, dots.size)
        assertTrue("$dots", dots.zipWithNext().all { (a, b) -> b > a })
    }

    @Test
    fun popup_claimed_noDot() {
        val v = RealForgeVision(ForgeAssets.shared, phone)
        val img = frame(ForgeCalib.reg("request_daily_claimed_2400x1080.png"))
        assertEquals(ForgeScreen.REQUEST, v.popup(img))
        assertEquals(emptyList<Int>(), v.requestCardDots(img))
    }

    @Test
    fun popup_leftmostComplete_onlyWhenEveryCardIsClaimed() {
        // phone: the leftmost card is finished (dot), unfinished 0/5 after the claim (cards 2-4 "Complete"), or the list
        // is scrolled -> no
        val v = RealForgeVision(ForgeAssets.shared, phone)
        for (name in listOf("request_daily_done", "request_daily_claimed", "request_daily_scrolled")) {
            assertFalse(name, v.requestLeftmostComplete(frame(ForgeCalib.reg("${name}_2400x1080.png"))))
        }
        // PC u08 / u10 (old 966 x 543 frames): every card "Complete" -> yes
        val pc = RealForgeVision(ForgeAssets.shared)
        for (name in listOf("request_daily_all_complete", "request_daily_all_complete_2")) {
            assertTrue(name, pc.requestLeftmostComplete(frame(ForgeCalib.reg("${name}_966x543.png"))))
        }
    }

    @Test
    fun popup_leftmostComplete_syntheticPlacement() {
        // the template pasted on a plain popup: cards 1-4 (base x 141, +159, +317, +475) count; card 1 alone (a claimed
        // card stamped in place next to an unfinished one), cards 1-3, cards 2-4, card 2 alone or a list scrolled 30 px
        // do not, nor the same stamps darkened under a dialog
        val t = ForgeAssets.shared["request_complete"]
        val all = listOf(141, 300, 458, 616)
        fun popup(xs: List<Int>, dim: Boolean = false): Img {
            val img = Img(ForgeLayout.PC_W, ForgeLayout.PC_H, 3, ByteArray(ForgeLayout.PC_W * ForgeLayout.PC_H * 3) { 240.toByte() })
            fun fill(r: io.github.maiduchung2004.arkysuite.core.vision.Rect, b: Int, g: Int, rr: Int) {
                for (y in r.y0 until r.y1) for (xx in r.x0 until r.x1) {
                    val i = (y * img.width + xx) * 3
                    img.data[i] = b.toByte(); img.data[i + 1] = g.toByte(); img.data[i + 2] = rr.toByte()
                }
            }
            fill(ForgeLayout.PC.REQUEST_DAILY_PATCH, 247, 247, 247)     // Daily Delivery selected
            fill(ForgeLayout.PC.REQUEST_SPECIAL_PATCH, 233, 243, 247)
            for (x in xs) for (y in 0 until t.height) for (xx in 0 until t.width) for (ch in 0 until 3) {
                img.data[((259 + y) * img.width + x + xx) * 3 + ch] = t.data[(y * t.width + xx) * 3 + ch]
            }
            if (dim) for (i in img.data.indices) img.data[i] = ((img.data[i].toInt() and 0xFF) * 35 / 100).toByte()
            return img
        }
        val v = RealForgeVision(ForgeAssets.shared)
        assertTrue(v.requestLeftmostComplete(popup(all)))
        assertFalse(v.requestLeftmostComplete(popup(emptyList())))
        assertFalse(v.requestLeftmostComplete(popup(listOf(141))))
        assertFalse(v.requestLeftmostComplete(popup(all.take(3))))
        assertFalse(v.requestLeftmostComplete(popup(all.drop(1))))
        assertFalse(v.requestLeftmostComplete(popup(listOf(141 + 158))))
        assertFalse(v.requestLeftmostComplete(popup(all.map { it + 30 })))
        assertFalse(v.requestLeftmostComplete(popup(all.map { it - 30 })))
        assertFalse(v.requestLeftmostComplete(popup(all, dim = true)))
    }

    @Test
    fun popup_rewardBannerOverTheTab_stillRequestByTheFooter_tabHidden() {
        // "Tap to close." with the Daily Delivery tab and / or the footer line pasted on a plain frame (PC and phone
        // layouts): the tab or the footer makes the Request popup; only the tab makes requestTab (the reward banner
        // over the tabs, real run 13/12); neither -> no known popup; the same darkened under a dialog -> none
        for (l in listOf(ForgeLayout.PC, phone)) {
            fun popup(tab: Boolean, footer: Boolean, dim: Boolean = false): Img {
                val img = Img(l.baseW, ForgeLayout.PC_H, 3, ByteArray(l.baseW * ForgeLayout.PC_H * 3) { 200.toByte() })
                fun paste(name: String, x: Int, y: Int) {
                    val t = ForgeAssets.shared[name]
                    for (yy in 0 until t.height) for (xx in 0 until t.width) for (ch in 0 until 3) {
                        img.data[((y + yy) * img.width + x + xx) * 3 + ch] = t.data[(yy * t.width + xx) * 3 + ch]
                    }
                }
                paste("tap_close", ForgeLayout.TAP_CLOSE_X + l.c, l.TAP_CLOSE_REGION.y0 + 8)
                if (tab) paste("request_tab", l.REQUEST_TAB_REGION.x0 + 5, l.REQUEST_TAB_REGION.y0 + 8)
                if (footer) paste("request_footer", 302 + l.c, 428)
                if (dim) for (i in img.data.indices) img.data[i] = ((img.data[i].toInt() and 0xFF) * 35 / 100).toByte()
                return img
            }
            val v = RealForgeVision(ForgeAssets.shared, l)
            for ((tab, footer) in listOf(true to true, true to false, false to true)) {
                val img = popup(tab, footer)
                assertEquals("$l tab=$tab footer=$footer", ForgeScreen.REQUEST, v.popup(img))
                assertEquals("$l tab=$tab footer=$footer", tab, v.requestTab(img))
            }
            assertEquals(null, v.popup(popup(tab = false, footer = false)))
            assertEquals(null, v.popup(popup(tab = true, footer = true, dim = true)))
            assertFalse(v.requestTab(popup(tab = true, footer = true, dim = true)))
        }
    }

    @Test
    fun pcMainScreen_withoutDot() {
        // the PC lock basis frame shows no dot on the Request button
        val img = frame(ForgeCalib.reg("main_966x543.png"))
        val v = RealForgeVision(ForgeAssets.shared)
        assertTrue(v.lock(img) is ForgeLock.Locked)
        assertFalse(v.requestDot(img))
    }
}
