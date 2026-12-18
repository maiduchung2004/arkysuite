package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import io.github.maiduchung2004.arkysuite.core.vision.Match
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/**
 * Port of forge.py Vision (idle-forge/forge.py class Vision) and its frame comparisons (small_gray, card_changed,
 * mission_changed 513-540), on the shifted [layout]. Colour rules are exactly forge.py's today (phone-robust stamina
 * and challenge dots). The connection check is steam_window.connection_error with its default base width (ShopLayout.PC_W), like
 * forge.py. Parity with forge.py on the calib frames: ForgeParityTest (local only).
 */
class RealForgeVision(val assets: ForgeAssets, layout: ForgeLayout = ForgeLayout.PC) : ForgeVision {
    @Volatile
    override var layout: ForgeLayout = layout
        private set

    private val tmplMean = HashMap<String, Double>()

    private fun tmean(name: String): Double = synchronized(tmplMean) { tmplMean.getOrPut(name) { assets[name].mean() } }

    private fun best(img: Img, name: String, region: Rect): Match = Ncc.best(img, assets[name], region)

    /** cv2.minMaxLoc of the full exact map (the lock positions must not depend on the pyramid). */
    private fun exactBest(img: Img, name: String, region: Rect): Match {
        val m = Ncc.matchMap(img, assets[name], region)
        if (m.data.isEmpty()) return Match(0.0, region.x0, region.y0)
        val (s, x, y) = Ncc.argmax(m)
        return Match(s.toDouble(), x + region.x0.coerceIn(0, img.width), y + region.y0.coerceIn(0, img.height))
    }

    /** forge _locate: (score, brightness against the template, match). */
    private fun locate(img: Img, name: String, region: Rect): Triple<Double, Double, Match> {
        val m = best(img, name, region)
        val t = assets[name]
        val bright = meanInRect(img, m.x, m.y, m.x + t.width, m.y + t.height) / max(1.0, tmean(name))
        return Triple(m.score, bright, m)
    }

    private var tapCloseCacheImg: Img? = null
    private var tapCloseCacheExact = false
    private var tapCloseCacheLayout: ForgeLayout? = null
    private var tapCloseCacheVal: Pair<Int, Int>? = null

    private var popupCacheImg: Img? = null
    private var popupCacheExact = false
    private var popupCacheLayout: ForgeLayout? = null
    private var popupCacheVal: ForgeScreen? = null

    private var feverCacheImg: Img? = null
    private var feverCacheLayout: ForgeLayout? = null
    private var feverCacheVal = false

    private var fullCacheImg: Img? = null
    private var fullCacheExact = false
    private var fullCacheLayout: ForgeLayout? = null
    private var fullCacheVal = false

    private var countCacheImg: Img? = null
    private var countCacheLayout: ForgeLayout? = null
    private var countCacheVal: Pair<Int, Int>? = null

    private fun brightMatch(img: Img, name: String, region: Rect): Boolean {
        val (score, bright) = locate(img, name, region)
        return score >= ForgeLayout.SCREEN_THRESHOLD && bright > ForgeLayout.COVERED_BRIGHT
    }

    // ------------------------------------------------------------------ lock
    override fun lock(img: Img): ForgeLock {
        val w = img.width
        if (w == ForgeLayout.PC_W) {
            layout = ForgeLayout.PC
            return ForgeLock.Locked(ForgeLayout.PC)
        }
        if (w < ForgeLayout.PC_W) return ForgeLock.Unsupported("frame ${w}px wide")
        val title = exactBest(img, "title", ForgeLayout.titleSearch(w))
        val button = exactBest(img, "upgrade_button", ForgeLayout.upgradeButtonSearch(w))
        // the better of the PC cut and the wide-frame cut (frames 2400 px wide and wider are drawn softer: SPEC 11.2)
        val mission = listOfNotNull("mission_word", "mission_word_wide".takeIf { it in assets.t })
            .map { exactBest(img, it, ForgeLayout.missionWordSearch(w)) }.maxByOrNull { it.score }!!
        val craft = exactBest(img, "crafting_label", ForgeLayout.craftingSearch(w))
        val detail = "title=${f2(title.score)}@${title.x} upgrade_button=${f2(button.score)}@${button.x} " +
            "mission_word=${f2(mission.score)}@${mission.x} crafting_label=${f2(craft.score)}@${craft.x}"
        if (minOf(title.score, button.score, mission.score, craft.score) < ForgeLayout.LOCK_THRESHOLD) {
            layout = ForgeLayout.provisional(w)
            return ForgeLock.NotForge(detail)
        }
        val c = (w - ForgeLayout.PC_W) / 2
        if (abs(craft.x - ForgeLayout.CRAFTING_LABEL_X - c) > ForgeLayout.CRAFTING_TOL) return ForgeLock.Unsupported(detail)
        // The no-tap areas move with the same offsets, so a wrong match could not be caught later: only plausible
        // places count (the right row, an offset between the PC place and the far edge of the frame).
        val tl = title.x - ForgeLayout.TITLE_X
        val col = button.x - ForgeLayout.UPGRADE_BUTTON_X
        val r = mission.x - ForgeLayout.MISSION_WORD_X
        if (!ForgeLayout.plausibleLock(w, tl, col, r, title.y, button.y, mission.y)) {
            return ForgeLock.Unsupported("$detail y=${title.y},${button.y},${mission.y}")
        }
        val l = ForgeLayout.of(w, tl, col, r)
        layout = l
        return ForgeLock.Locked(l)
    }

    // ------------------------------------------------------------------ screens
    /** forge_state: "bright" (title lit), "covered" (dimmed by a popup) or null. */
    fun forgeState(img: Img): String? {
        val (score, bright) = locate(img, "title", layout.TITLE_REGION)
        if (score < ForgeLayout.TITLE_THRESHOLD) return null
        return if (bright > ForgeLayout.COVERED_BRIGHT) "bright" else "covered"
    }

    override fun tapClosePoint(img: Img): Pair<Int, Int>? {
        val ex = Ncc.exact
        val l = layout
        if (img === tapCloseCacheImg && ex == tapCloseCacheExact && l === tapCloseCacheLayout) return tapCloseCacheVal
        val (score, bright, m) = locate(img, "tap_close", l.TAP_CLOSE_REGION)
        val res = if (score < ForgeLayout.SCREEN_THRESHOLD || bright <= ForgeLayout.COVERED_BRIGHT) {
            null
        } else {
            val t = assets["tap_close"]
            Pair(m.x + t.width / 2, m.y + t.height / 2)
        }
        tapCloseCacheImg = img; tapCloseCacheExact = ex; tapCloseCacheLayout = l; tapCloseCacheVal = res
        return res
    }

    override fun popup(img: Img): ForgeScreen? {
        val ex = Ncc.exact
        val l = layout
        if (img === popupCacheImg && ex == popupCacheExact && l === popupCacheLayout) return popupCacheVal
        var res: ForgeScreen? = null
        if (tapClosePoint(img) != null) {
            for ((s, name, region) in listOf(
                Triple(ForgeScreen.CHALLENGE_FAILED, "failed_title", l.RESULT_TITLE_REGION),
                Triple(ForgeScreen.CHALLENGE_SUCCESS, "success_title", l.RESULT_TITLE_REGION),
                Triple(ForgeScreen.STORAGE, "storage_title", l.STORAGE_TITLE_REGION),
                Triple(ForgeScreen.CHALLENGE, "challenge_title", l.CHALLENGE_TITLE_REGION),
                Triple(ForgeScreen.CRAFTING, "crafting_title", l.CRAFTING_TITLE_REGION),
                Triple(ForgeScreen.REQUEST, "request_tab", l.REQUEST_TAB_REGION),
                Triple(ForgeScreen.REQUEST, "request_footer", l.REQUEST_FOOTER_REGION),
                Triple(ForgeScreen.LEVELUP, "levelup_title", l.LEVELUP_TITLE_REGION),
            )) {
                if (brightMatch(img, name, region)) { res = s; break }
            }
        }
        popupCacheImg = img; popupCacheExact = ex; popupCacheLayout = l; popupCacheVal = res
        return res
    }

    override fun requestTab(img: Img): Boolean = brightMatch(img, "request_tab", layout.REQUEST_TAB_REGION)

    override fun resultPopupAligned(img: Img, kind: ForgeScreen): Boolean {
        val l = layout
        val (name, x) = when (kind) {
            ForgeScreen.CHALLENGE_FAILED -> Pair("failed_title", ForgeLayout.FAILED_TITLE_X)
            ForgeScreen.CHALLENGE_SUCCESS -> Pair("success_title", ForgeLayout.SUCCESS_TITLE_X)
            else -> return false
        }
        // exact positions (not the pyramid), like the lock
        val t = exactBest(img, name, l.RESULT_TITLE_REGION)
        val close = exactBest(img, "tap_close", l.TAP_CLOSE_REGION)
        return t.score >= ForgeLayout.SCREEN_THRESHOLD && close.score >= ForgeLayout.SCREEN_THRESHOLD &&
            abs(t.x - x - l.c) <= ForgeLayout.POPUP_TOL && abs(close.x - ForgeLayout.TAP_CLOSE_X - l.c) <= ForgeLayout.POPUP_TOL
    }

    fun isConnectionError(img: Img): Boolean =
        ColorChecks.connectionBand(img, ShopLayout.PC) && ColorChecks.connectionPlain(img, ShopLayout.PC)

    override fun gameVisible(img: Img): Boolean {
        if (img.width < ForgeLayout.PC_W) return false
        val saved = layout
        if (saved.baseW != img.width) layout = ForgeLayout.provisional(img.width)
        try {
            return screenOf(img, intro = false) in ForgeScreen.SURE   // the intro is one mark only: not sure
        } finally {
            layout = saved
        }
    }

    override fun screen(img: Img): ForgeScreen? = screenOf(img, intro = true)

    private fun screenOf(img: Img, intro: Boolean): ForgeScreen? {
        if (isConnectionError(img)) return ForgeScreen.CONNECTION
        popup(img)?.let { return it }
        if (intro && challengeIntro(img)) return ForgeScreen.CHALLENGE_INTRO
        val state = forgeState(img)
        if (state == "bright") {
            val l = layout
            if (brightMatch(img, "upgrade_header", l.UPGRADE_HEADER_REGION)) return ForgeScreen.UPGRADE
            if (brightMatch(img, "crafting_label", l.CRAFTING_LABEL_REGION)) return ForgeScreen.MAIN
            if (best(img, "retry_button", l.RETRY_REGION).score >= ForgeLayout.RETRY_THRESHOLD) return ForgeScreen.CHALLENGE_RUN
            return null
        }
        return if (state == "covered") ForgeScreen.COVERED else null
    }

    /** forge challenge_intro: the pink anvil of the Challenge intro in the middle of the screen (the 3-2-1 countdown
     *  between shows no anvil: null screen). Assets without the template (tests that build their own): false. */
    fun challengeIntro(img: Img): Boolean {
        if ("challenge_intro" !in assets.t) return false
        val (score, bright) = locate(img, "challenge_intro", layout.CHALLENGE_INTRO_REGION)
        return score >= ForgeLayout.INTRO_THRESHOLD && bright > ForgeLayout.COVERED_BRIGHT
    }

    // ------------------------------------------------------------------ forge screen
    override fun storageFull(img: Img): Boolean {
        val ex = Ncc.exact
        val l = layout
        if (img === fullCacheImg && ex == fullCacheExact && l === fullCacheLayout) return fullCacheVal
        val res = best(img, "full_badge", l.FULL_BADGE_REGION).score >= ForgeLayout.FULL_THRESHOLD
        fullCacheImg = img; fullCacheExact = ex; fullCacheLayout = l; fullCacheVal = res
        return res
    }

    override fun storageCount(img: Img): Pair<Int, Int>? {
        val l = layout
        if (img === countCacheImg && l === countCacheLayout) return countCacheVal
        val res = StorageCount.read(img, l.STORAGE_COUNT_REGION, assets.digitSamples)
        countCacheImg = img; countCacheLayout = l; countCacheVal = res
        return res
    }

    override fun feverActive(img: Img): Boolean {
        val l = layout
        if (img === feverCacheImg && l === feverCacheLayout) return feverCacheVal
        val r = l.FEVER_GLOW
        val x0 = max(0, r.x0); val x1 = min(img.width, r.x1)
        val y0 = max(0, r.y0); val y1 = min(img.height, r.y1)
        val n = max(0, x1 - x0) * max(0, y1 - y0)
        val res = n > 0 && orangeCountInRect(img, x0, y0, x1, y1).toDouble() / n >= ForgeLayout.GLOW_ORANGE
        feverCacheImg = img; feverCacheLayout = l; feverCacheVal = res
        return res
    }

    override fun stamina(img: Img): Int {
        val r = layout.STAMINA_REGION
        val x0 = max(0, r.x0); val x1 = min(img.width, r.x1)
        val y0 = max(0, r.y0); val y1 = min(img.height, r.y1)
        var n = 0
        val d = img.data
        val cn = img.channels
        for (y in y0 until y1) {
            var i = (y * img.width + x0) * cn
            for (x in x0 until x1) {
                val b = d[i].toInt() and 0xFF
                val rr = d[i + 2].toInt() and 0xFF
                if (b - rr > 60 && b > 120) n++
                i += cn
            }
        }
        return n
    }

    override fun feverReady(img: Img): Boolean =
        best(img, "fever_100", layout.FEVER_TEXT_REGION).score >= ForgeLayout.FEVER_THRESHOLD && !feverActive(img)

    override fun upgradeBadge(img: Img): Boolean {
        val r = layout.UPGRADE_BADGE_BOX
        return orangeCountInRect(img, max(0, r.x0), max(0, r.y0), min(img.width, r.x1), min(img.height, r.y1)) >= ForgeLayout.BADGE_MIN_PIXELS
    }

    private fun newBadgeInRect(img: Img, r: Rect): Pair<Int, Int> {
        val x0 = max(0, r.x0); val x1 = min(img.width, r.x1)
        val y0 = max(0, r.y0); val y1 = min(img.height, r.y1)
        var orange = 0
        var white = 0
        val d = img.data
        val cn = img.channels
        for (y in y0 until y1) {
            var i = (y * img.width + x0) * cn
            for (x in x0 until x1) {
                val b = d[i].toInt() and 0xFF
                val g = d[i + 1].toInt() and 0xFF
                val rr = d[i + 2].toInt() and 0xFF
                if (isRequestOrange(b, g, rr)) orange++
                if (minOf(b, g, rr) > 200) white++
                i += cn
            }
        }
        return Pair(orange, white)
    }

    override fun upgradeNew(img: Img): Boolean {
        val (orange, white) = newBadgeInRect(img, layout.UPGRADE_NEW_BOX)
        return orange >= ForgeLayout.REQUEST_DOT_MIN && white >= ForgeLayout.REQUEST_DOT_WHITE
    }

    /** forge request_dot: enough dot-orange pixels and fewer than [ForgeLayout.REQUEST_DOT_WHITE] white ones (an
     *  orange "N" badge with its white letter is not a finished Request). */
    override fun requestDot(img: Img): Boolean {
        val (orange, white) = newBadgeInRect(img, layout.REQUEST_DOT_BOX)
        return orange >= ForgeLayout.REQUEST_DOT_MIN && white < ForgeLayout.REQUEST_DOT_WHITE
    }

    override fun requestNew(img: Img): Boolean {
        val (orange, white) = newBadgeInRect(img, layout.REQUEST_DOT_BOX)
        return orange >= ForgeLayout.REQUEST_DOT_MIN && white >= ForgeLayout.REQUEST_DOT_WHITE
    }

    /** forge request_daily_tab: the Request popup shows the Daily Delivery tab (white) and not Special Delivery. */
    fun requestDailyTab(img: Img): Boolean {
        fun warm(r: Rect): Double {
            var sum = 0L
            var n = 0
            for (y in max(0, r.y0) until min(img.height, r.y1)) for (x in max(0, r.x0) until min(img.width, r.x1)) {
                val i = (y * img.width + x) * img.channels
                sum += (img.data[i + 2].toInt() and 0xFF) - (img.data[i].toInt() and 0xFF)
                n++
            }
            return if (n == 0) 0.0 else sum.toDouble() / n
        }
        return warm(layout.REQUEST_SPECIAL_PATCH) - warm(layout.REQUEST_DAILY_PATCH) >= ForgeLayout.REQUEST_TAB_WARM_GAP
    }

    override fun requestLeftmostComplete(img: Img): Boolean {
        if (!requestDailyTab(img)) return false
        return layout.REQUEST_COMPLETE_REGIONS.all { region ->
            val (score, bright) = locate(img, "request_complete", region)
            score >= ForgeLayout.REQUEST_COMPLETE_THRESHOLD && bright > ForgeLayout.COVERED_BRIGHT
        }
    }

    /** Columns of [ForgeLayout.REQUEST_DOT_BAND] holding dot-orange pixels, grouped when at most [DOT_GAP] px apart;
     *  each group with at least [ForgeLayout.REQUEST_CARD_DOT_MIN] pixels is one dot (its centre x); none when the popup
     *  is not on the Daily Delivery tab. */
    override fun requestCardDots(img: Img): List<Int> {
        if (!requestDailyTab(img)) return emptyList()
        val r = layout.REQUEST_DOT_BAND
        val x0 = max(0, r.x0)
        val x1 = min(img.width, r.x1)
        val y0 = max(0, r.y0)
        val y1 = min(img.height, r.y1)
        val out = ArrayList<Int>()
        var start = -1
        var end = -1
        var sum = 0
        fun flush() {
            if (start >= 0 && sum >= ForgeLayout.REQUEST_CARD_DOT_MIN) out.add((start + end) / 2)
            start = -1
            sum = 0
        }
        for (x in x0 until x1) {
            var n = 0
            for (y in y0 until y1) {
                val i = (y * img.width + x) * img.channels
                if (isRequestOrange(img.data[i].toInt() and 0xFF, img.data[i + 1].toInt() and 0xFF,
                        img.data[i + 2].toInt() and 0xFF)) n++
            }
            if (n == 0) continue
            if (start >= 0 && x - end > DOT_GAP) flush()
            if (start < 0) start = x
            end = x
            sum += n
        }
        flush()
        return out
    }

    /** forge dot_green: mean colour of the 7 x 7 patch around the dot. */
    fun dotGreen(img: Img, center: Pair<Int, Int>): Boolean {
        val (cx, cy) = center
        val r = ForgeLayout.DOT_R
        val x0 = max(0, cx - r); val x1 = min(img.width, cx + r + 1)
        val y0 = max(0, cy - r); val y1 = min(img.height, cy + r + 1)
        val n = max(0, x1 - x0) * max(0, y1 - y0)
        if (n == 0) return false
        var sb = 0L; var sg = 0L; var sr = 0L
        val d = img.data
        val cn = img.channels
        for (y in y0 until y1) {
            var i = (y * img.width + x0) * cn
            for (x in x0 until x1) {
                sb += d[i].toInt() and 0xFF
                sg += d[i + 1].toInt() and 0xFF
                sr += d[i + 2].toInt() and 0xFF
                i += cn
            }
        }
        val b = sb.toDouble() / n
        val g = sg.toDouble() / n
        val rr = sr.toDouble() / n
        return g > 110 && g - rr > 20 && g - b > 50
    }

    override fun challengeDots(img: Img): Int = layout.CHALLENGE_DOTS.count { dotGreen(img, it) }

    override fun missionGlow(img: Img): Double {
        val o = layout.MISSION_RING_OUTER
        val inn = layout.MISSION_RING_INNER
        var hit = 0
        var all = 0
        for (y in max(0, o.y0) until min(img.height, o.y1)) {
            for (x in max(0, o.x0) until min(img.width, o.x1)) {
                if (inn.contains(x.toDouble(), y.toDouble())) continue
                all++
                val i = (y * img.width + x) * img.channels
                val b = img.data[i].toInt() and 0xFF
                val g = img.data[i + 1].toInt() and 0xFF
                val r = img.data[i + 2].toInt() and 0xFF
                if (r > 200 && g > 170 && r - b > 25) hit++
            }
        }
        return if (all == 0) 0.0 else hit.toDouble() / all
    }

    // ------------------------------------------------------------------ popups
    override fun sellAllReady(img: Img): Boolean =
        popup(img) == ForgeScreen.STORAGE && brightMatch(img, "sell_all", layout.SELL_ALL_REGION)

    override fun buttonStyle(img: Img): ButtonStyle {
        val bandR = layout.CHALLENGE_BTN_BAND
        val bx0 = max(0, bandR.x0); val bx1 = min(img.width, bandR.x1)
        val by0 = max(0, bandR.y0); val by1 = min(img.height, bandR.y1)
        val n = max(0, bx1 - bx0) * max(0, by1 - by0)
        var graySum = 0L
        var satSum = 0L
        val d = img.data
        val cn = img.channels
        for (y in by0 until by1) {
            var i = (y * img.width + bx0) * cn
            for (x in bx0 until bx1) {
                val b = d[i].toInt() and 0xFF
                val g = d[i + 1].toInt() and 0xFF
                val r = d[i + 2].toInt() and 0xFF
                graySum += Gray.of(b, g, r)
                satSum += saturation(b, g, r)
                i += cn
            }
        }
        val mean = if (n == 0) 0.0 else graySum.toDouble() / n
        val sat = if (n == 0) 0.0 else satSum.toDouble() / n
        val textR = layout.CHALLENGE_BTN_TEXT
        val tx0 = max(0, textR.x0); val tx1 = min(img.width, textR.x1)
        val ty0 = max(0, textR.y0); val ty1 = min(img.height, textR.y1)
        var white = 0
        for (y in ty0 until ty1) {
            var i = (y * img.width + tx0) * cn
            for (x in tx0 until tx1) {
                val b = d[i].toInt() and 0xFF
                val g = d[i + 1].toInt() and 0xFF
                val r = d[i + 2].toInt() and 0xFF
                if (Gray.of(b, g, r) > 235) white++
                i += cn
            }
        }
        return ButtonStyle(mean, sat, white)
    }

    override fun challengeButton(img: Img): ButtonState? {
        val s = buttonStyle(img)
        if (s.mean < ForgeLayout.BTN_LIT_MEAN && s.sat > ForgeLayout.BTN_LIT_SAT && s.white >= ForgeLayout.BTN_LIT_WHITE) {
            return ButtonState.LIT
        }
        if (s.mean > ForgeLayout.BTN_OFF_MEAN && s.sat < ForgeLayout.BTN_OFF_SAT) return ButtonState.OFF
        return null
    }

    override fun priceArrows(img: Img): List<Pair<Int, Int>> {
        val region = layout.PRICE_ROW_REGION
        val tmpl = assets["price_arrow"]
        val th = tmpl.height
        val tw = tmpl.width
        val map = Ncc.matchMap(img, tmpl, region)
        if (map.data.isEmpty()) return emptyList()
        val res = map.data
        val mw = map.width
        val mh = map.height
        val x0 = region.x0
        val y0 = region.y0
        val points = ArrayList<Pair<Int, Int>>()
        while (true) {
            var mx = Float.NEGATIVE_INFINITY
            var bi = 0
            for (i in res.indices) if (res[i] > mx) { mx = res[i]; bi = i }
            if (mx < ForgeLayout.ARROW_THRESHOLD) break
            val lx = bi % mw
            val ly = bi / mw
            val px0 = max(0, lx + x0); val px1 = min(img.width, lx + x0 + tw)
            val py0 = max(0, ly + y0); val py1 = min(img.height, ly + y0 + th)
            val n = max(0, px1 - px0) * max(0, py1 - py0)
            // a real arrow is orange (not text or an icon of the same shape) with a yellow core (not the red price text
            // of a card without enough gold): forge.py price_arrows, the green sum compared as integers
            val (orange, green) = orangeGreenInRect(img, px0, py0, px1, py1)
            if (n > 0 && orange.toDouble() / n > ForgeLayout.ARROW_ORANGE && green >= ForgeLayout.ARROW_GREEN.toLong() * orange) {
                points.add(Pair(lx + x0 + tw / 2, ly + y0 + th / 2))
            }
            clearPeak(res, mw, mh, lx, ly, th)
        }
        return points.sortedWith(compareBy({ it.first }, { it.second }))
    }

    /** Clears the match map around the peak at ([lx], [ly]): [ForgeLayout.PRICE_PEAK_GAP] in x, the template height in y
     *  (forge.py price_arrows / _row_hits). */
    private fun clearPeak(res: FloatArray, mw: Int, mh: Int, lx: Int, ly: Int, th: Int) {
        val gap = ForgeLayout.PRICE_PEAK_GAP
        for (y in max(0, ly - th) until min(mh, ly + th)) {
            for (x in max(0, lx - gap) until min(mw, lx + gap)) res[y * mw + x] = -1f
        }
    }

    /** forge _row_hits: x centres of the matches of template [name] scoring at least [threshold] along the price row,
     *  at least [ForgeLayout.PRICE_PEAK_GAP] apart like [priceArrows], left to right. */
    private fun rowHits(img: Img, name: String, threshold: Double): List<Int> {
        val region = layout.PRICE_ROW_REGION
        val tmpl = assets[name]
        val map = Ncc.matchMap(img, tmpl, region)
        if (map.data.isEmpty()) return emptyList()
        val res = map.data
        val xs = ArrayList<Int>()
        while (true) {
            var mx = Float.NEGATIVE_INFINITY
            var bi = 0
            for (i in res.indices) if (res[i] > mx) { mx = res[i]; bi = i }
            if (mx < threshold) break
            val lx = bi % map.width
            xs.add(lx + region.x0 + tmpl.width / 2)
            clearPeak(res, map.width, map.height, lx, bi / map.width, tmpl.height)
        }
        return xs.sorted()
    }

    /**
     * forge upgrades_left. Only matches whose centre lies in [ForgeLayout.UPGRADE_PANEL_X] count. Any price coin or
     * orange arrow: true. Otherwise each padlock / "Complete" gives a card anchor (centre minus
     * [ForgeLayout.CARD_ANCHOR_DX]); the grid phase is the leftmost anchor plus the median of every anchor's circular
     * offset from it ([ForgeLayout.CARD_PITCH]); card k at phase + k * pitch is wholly on screen when its price button
     * ([ForgeLayout.CARD_PILL]) lies in [ForgeLayout.UPGRADE_PANEL_INNER_X], and is known when an anchor lies within
     * [ForgeLayout.CARD_SLOT_TOL] px of it. False only with at least [ForgeLayout.MIN_FULL_SLOTS] whole cards, all known;
     * no anchor, or any doubt: null. Assets without the templates (tests that build their own): null.
     */
    override fun upgradesLeft(img: Img): Boolean? {
        if (UPGRADE_TEMPLATES.any { it !in assets.t }) return null
        val l = layout
        val (px0, px1) = l.UPGRADE_PANEL_X
        val inPanel = { x: Int -> x >= px0 && x < px1 }
        if (rowHits(img, "price_coin", ForgeLayout.PRICE_COIN_THRESHOLD).any(inPanel)) return true
        if (priceArrows(img).any { inPanel(it.first) }) return true
        val dx = ForgeLayout.CARD_ANCHOR_DX
        val anchors = (rowHits(img, "upgrade_lock", ForgeLayout.UPGRADE_LOCK_THRESHOLD).filter(inPanel).map { it - dx.getValue("lock") } +
            rowHits(img, "upgrade_complete", ForgeLayout.UPGRADE_COMPLETE_THRESHOLD).filter(inPanel).map { it - dx.getValue("complete") })
            .sorted()
        if (anchors.isEmpty()) return null
        val pitch = ForgeLayout.CARD_PITCH
        val a0 = anchors[0]
        // circular offsets around the leftmost anchor (Python % is a floor modulo: always >= 0), numpy's median
        val res = anchors.map { (it - a0 + pitch / 2).mod(pitch) - pitch / 2 }.sorted()
        val mid = res.size / 2
        val median = if (res.size % 2 == 1) res[mid] else (res[mid - 1] + res[mid]) / 2
        val phase = a0 + median
        val (ix0, ix1) = l.UPGRADE_PANEL_INNER_X
        val (lo, hi) = ForgeLayout.CARD_PILL
        var k = ceil((ix0 - lo - phase) / pitch).toInt()
        var full = 0
        var known = 0
        while (phase + k * pitch + hi <= ix1) {
            val slot = phase + k * pitch
            full++
            if (anchors.any { abs(it - slot) <= ForgeLayout.CARD_SLOT_TOL }) known++
            k++
        }
        return if (full >= ForgeLayout.MIN_FULL_SLOTS && known == full) false else null
    }

    /** forge retry_confirm: retry_ask scoring at least [ForgeLayout.RETRY_ASK_THRESHOLD] in RETRY_ASK_REGION, lit when
     *  its brightness against the template (forge _locate) is above [ForgeLayout.COVERED_BRIGHT], else fading; null
     *  below the threshold (or without the template). */
    override fun retryConfirm(img: Img): RetryAsk? {
        if ("retry_ask" !in assets.t) return null
        val (score, bright) = locate(img, "retry_ask", layout.RETRY_ASK_REGION)
        if (score < ForgeLayout.RETRY_ASK_THRESHOLD) return null
        return if (bright > ForgeLayout.COVERED_BRIGHT) RetryAsk.LIT else RetryAsk.FADING
    }

    // ------------------------------------------------------------------ frame comparisons
    override fun smallGray(img: Img, region: Rect): ShortArray {
        val crop = img.crop(region.x0, region.y0, region.x1, region.y1)
        val dw = crop.width / 2
        val dh = crop.height / 2
        if (dw == 0 || dh == 0) return ShortArray(0)
        val small = Resize.areaU8(Gray.bgr2gray(crop), dw, dh)
        return ShortArray(small.data.size) { (small.data[it].toInt() and 0xFF).toShort() }
    }

    override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double = ImgOps.meanAbsDiff(a, b)

    private fun diff(before: Img, img: Img, region: Rect): Double =
        meanAbsDiff(smallGray(img, region), smallGray(before, region))

    override fun missionChanged(before: Img, img: Img): Boolean =
        diff(before, img, layout.MISSION_CARD) > ForgeLayout.MISSION_CHANGED

    override fun cardChanged(before: Img, img: Img, ax: Int): Boolean {
        if (diff(before, img, layout.cardRegion(ax)) > ForgeLayout.CARD_CHANGED) return true
        return layout.cardStrips(ax).any { diff(before, img, it) > ForgeLayout.STRIP_CHANGED }
    }

    companion object {
        fun meanInRect(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Double =
            ImgOps.meanInRect(img, x0, y0, x1, y1)

        fun orangeCountInRect(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Int {
            var n = 0
            val d = img.data
            val cn = img.channels
            for (y in y0 until y1) {
                var i = (y * img.width + x0) * cn
                for (x in x0 until x1) {
                    if (isOrange(d[i].toInt() and 0xFF, d[i + 1].toInt() and 0xFF, d[i + 2].toInt() and 0xFF)) n++
                    i += cn
                }
            }
            return n
        }

        /** (orange pixels, sum of their green channel) in the rect: forge price_arrows' mask of the match and
         *  patch[..., 1][mask].sum(). */
        fun orangeGreenInRect(img: Img, x0: Int, y0: Int, x1: Int, y1: Int): Pair<Int, Long> {
            var n = 0
            var g = 0L
            val d = img.data
            val cn = img.channels
            for (y in y0 until y1) {
                var i = (y * img.width + x0) * cn
                for (x in x0 until x1) {
                    val gv = d[i + 1].toInt() and 0xFF
                    if (isOrange(d[i].toInt() and 0xFF, gv, d[i + 2].toInt() and 0xFF)) {
                        n++
                        g += gv
                    }
                    i += cn
                }
            }
            return Pair(n, g)
        }

        /** The templates [upgradesLeft] reads. */
        private val UPGRADE_TEMPLATES = listOf("price_coin", "upgrade_lock", "upgrade_complete", "price_arrow")

        /** forge._orange: red high, blue low, green medium (upgrade arrows, Fever fire). */
        fun isOrange(b: Int, g: Int, r: Int): Boolean = r > 190 && r - b > 90 && g > 70 && g < 200 && r - g > 40

        fun orangeCount(img: Img): Int {
            var n = 0
            val d = img.data
            val cn = img.channels
            for (i in 0 until img.width * img.height) {
                if (isOrange(d[i * cn].toInt() and 0xFF, d[i * cn + 1].toInt() and 0xFF, d[i * cn + 2].toInt() and 0xFF)) n++
            }
            return n
        }

        /** The orange of the Request dots (BGR about (13, 87, 221) in the popup, (42, 96, 208) on the main screen). */
        fun isRequestOrange(b: Int, g: Int, r: Int): Boolean = r > 190 && g > 60 && g < 130 && b < 90 && r - g > 80

        fun requestOrangeCount(img: Img): Int {
            var n = 0
            val d = img.data
            val cn = img.channels
            for (i in 0 until img.width * img.height) {
                if (isRequestOrange(d[i * cn].toInt() and 0xFF, d[i * cn + 1].toInt() and 0xFF, d[i * cn + 2].toInt() and 0xFF)) n++
            }
            return n
        }

        /** Pixels with min(B, G, R) > 200 (forge request_dot: the white letter of an "N" badge). */
        fun whiteCount(img: Img): Int {
            var n = 0
            val d = img.data
            val cn = img.channels
            for (i in 0 until img.width * img.height) {
                val p = i * cn
                if (minOf(d[p].toInt() and 0xFF, d[p + 1].toInt() and 0xFF, d[p + 2].toInt() and 0xFF) > 200) n++
            }
            return n
        }

        /** Request card dots: columns with dot pixels at most this many px apart belong to one dot. */
        const val DOT_GAP = 3

        /** OpenCV's 8-bit BGR2HSV saturation: s = (diff * sdiv[v] + 2^11) >> 12 with sdiv[v] = round(255 * 2^12 / v). */
        private val SDIV = IntArray(256) { if (it == 0) 0 else Math.round((255 shl 12).toDouble() / it).toInt() }

        fun saturation(b: Int, g: Int, r: Int): Int {
            val v = maxOf(b, g, r)
            val diff = v - minOf(b, g, r)
            return (diff * SDIV[v] + (1 shl 11)) shr 12
        }

        private fun f2(v: Double): String = String.format(java.util.Locale.ROOT, "%.2f", v)
    }
}
