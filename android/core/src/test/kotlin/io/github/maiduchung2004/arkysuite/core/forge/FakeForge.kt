package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.BotError
import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.FakeClock
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import java.util.IdentityHashMap
import kotlin.math.abs

/**
 * A scripted Artena's Idle Forge, ported from idle-forge/tests/test_loop.py FakeWindow (same states, events and button
 * hit-tests) onto the fake clock. It is the FrameSource (1x1 frames mapped to a state snapshot), the ForgeVision
 * (answers from the snapshot), the Tapper (device px -> base through the geometry, then hit-tests), the gate, the
 * touch watch, the sleeper, the log and the diag sink.
 *
 * Every tap or drag sent (even refused ones) goes to [taps] before it is checked. A tap in a no-tap area, a tap that hits
 * no known button or a broken rule throws AssertionError (an Error: the bot cannot swallow it, the test fails).
 *
 * [wide] = a 2400x1080 phone: baseW 1200 and the phone offsets TL 7, COL 53, C 120, R 232; the Python test coordinates
 * are shifted by the same groups (independent copy of the rule, like the Python test's hand-written no-tap areas).
 *
 * After a loss (Python FakeWindow, 17/12): a card with buys left shows a price (a coin; the orange arrow only when it
 * is affordable: the cards in [left] are affordable only from [moneyAt] ms on); a card with no buys left shows its mark
 * ([cardMarks]: "lock" by default, "complete", or null = nothing drawn). [ForgeVision.upgradesLeft] answers the ground
 * truth (a priced card among the first five visible: true; the first five visible cards all marked: false; else null), or
 * [upgradesLeftOverride]. The lost popup's Retry may be tapped only when it is right ([retryOk]: a Back since the last
 * win, then the Upgrade panel opened, no card with a price left); every such tap goes to [retryAllowed]. Retry ->
 * the fight again ([retryTo] "battle"), or the run screen then the forge with no result ("run_main"), or the forge at
 * once ("main"); [retryDialog] "lit" / "fade" (dim for [dialogFade] ms, then lit) / "vanish" (gone after the first
 * two frames that show it: right before the bot's Confirm tap): the "Promotion Challenge again?" dialog first (Confirm -> the fight; any other tap is a
 * violation). [dropRetryTaps]: this many Retry taps are ignored. [winRearm]: after a win still 4/4, button lit.
 */
class FakeForge(
    var state: String = "main",
    var full: Boolean = false,
    var fever: String = "0",
    var dots: Int = 3,
    var lit: Any = false,                       // true / false / "mid"
    cards: List<Pair<Int, Int>> = emptyList(),  // (id, buys left), left to right
    val sellStays: Boolean = false,
    val sellDelay: Long = 0,
    val ignorePrice: Boolean = false,
    val ignoreFever: Boolean = false,
    val afterChallenge: Long = 1_000,
    val offTopAfterSell: Long = 0,              // the game leaves the front for this long after the storage closes
    val forceBadge: Boolean = false,
    val sellDialog: Boolean = false,
    val challengeResult: String = "flow",       // 'flow' (countdown, run, result) or 'unknown_tc'
    var dropUpgradeTaps: Int = 0,
    var dropStorageTaps: Int = 0,               // this many storage taps are ignored by the game (real run 12/12, Xiaomi)
    var dropSellTaps: Int = 0,                  // this many Sell All presses are ignored by the game
    // an accepted Sell All changes nothing on screen for this long (a slow server, no spinner), then sells; a press in
    // that time is ignored and counts as "pressed again after the sale"
    val sellAckDelay: Long = 0,
    val edgeArrow: Boolean = false,             // also report a price arrow of a card cut by the left edge (x = 11)
    val blink: Boolean = false,
    var dropFeverTaps: Int = 0,
    tiredFor: Long = 0,
    var drainOnFeverTap: Int = 0,               // this many FEVER taps land as Artena's ring drains: ignored, tired
    val drainFor: Long = 3_000,                 // ... for this long (real run 12/12)
    outcomes: List<String> = listOf("success"),
    val countdown: Long = 400,
    val runFor: Long = 800,
    missions: List<Long> = emptyList(),
    val ignoreMission: Boolean = false,
    lowStaminaFor: Long = 0,
    val temptOnRun: Boolean = false,
    val wide: Boolean = false,
    var count: Int? = null,                     // items on the storage line "N/cap" (null: the line is never read)
    val cap: Int = 300,
    val sellKeepsCount: Boolean = false,        // Sell All closes the storage but the line still shows as many items
    var reqDone: Int = 0,                       // finished, unclaimed Request cards (dots in the popup)
    var reqDot: Boolean = reqDone > 0,          // the orange dot on the main screen's Request button
    val reqDotStays: Boolean = false,           // the button dot stays after the claim (phone sample)
    val ignoreRequest: Boolean = false,         // the claim tap changes nothing
    var reqShift: Int = 0,                      // the Request card list is scrolled this many px left
    val reqHideFrames: Int = 0,                 // after an ignored claim tap the dots vanish for this many frames
    var reqComplete: Any = false,               // leftmost card "Complete" (every card claimed); "flicker": every 2nd frame
    completeAfter: List<Any> = emptyList(),     // reqComplete after the 1st, 2nd... claim (then kept)
    val reqAgain: Pair<Long, Int>? = null,      // (ms, cards): after each claim the button and that many cards get a dot
    var dropResultTaps: Int = 0,                // this many Back / Confirm taps are ignored (real run 13/12, Xiaomi)
    var dropChallengeTaps: Int = 0,             // this many presses of the popup's Challenge button are ignored
    var dropCloseTaps: Int = 0,                 // this many "Tap to close." taps are ignored
    var dropMissionTaps: Int = 0,               // this many taps on the glowing Mission card are ignored
    val mainAfterPress: Long = 0,               // after the Challenge press the forge shows this long before the countdown
    val introFor: Long = 0,                     // the Challenge intro (anvil) shows this long before the countdown
    val resultOpening: Long = 0,                // the result popup is still opening (frames differ) this long
    // the game's reward banner over the Request tabs (real run 13/12): for [bannerFor] ms after each claim, and for
    // [bannerNow] ms from the start (the popup already open with the banner). Any tap while it shows is a violation
    val bannerFor: Long = 0,
    bannerNow: Long = 0,
    cardMarks: Map<Int, String?> = emptyMap(),   // card id -> mark once bought out ("lock" when absent)
    val left: Set<Int> = emptySet(),             // cards with a price that are not affordable until [moneyAt]
    moneyAt: Long? = null,                       // ms from the start (null: never)
    val badgeOff: Boolean = false,               // the Upgrade button never shows an arrow
    val retryTo: String = "battle",
    val retryDialog: String? = null,
    val dialogFade: Long = 0,
    var dropRetryTaps: Int = 0,
    val winRearm: Boolean = false,
) {
    class Card(val id: Int, var buys: Int, var level: Int = 0, val mark: String? = "lock")

    data class Snap(
        val state: String, val full: Boolean, val fever: String, val dots: Int, val lit: Any, val badge: Boolean,
        val tired: Boolean, val low: Boolean, val missionIdx: Int, val glow: Boolean,
        val cards: List<Triple<Int, Boolean, Int>>,      // visible (id, arrow shown, level)
        val count: Pair<Int, Int>? = null,               // what storageCount reads on this frame
        val reqDot: Boolean = false,
        val reqDots: List<Int> = emptyList(),
        val sold: Int = 0,                               // sales done (the storage list is emptied by each)
        val reqComplete: Boolean = false,                // the leftmost Request card shows "Complete"
        val opening: Long = 0,                           // the result popup still opening: a value that differs per frame
        val banner: Boolean = false,                     // the reward banner covers the Request tabs
        val priced: List<Boolean> = emptyList(),         // visible cards: a price shows (coin), left to right
        val marks: List<String?> = emptyList(),          // visible cards: the mark of a bought-out card
        val dialog: RetryAsk? = null,                    // the "Promotion Challenge again?" dialog: lit / fading
    )

    data class Tap(val state: String, val x: Double, val y: Double, val at: Long)

    val clock = FakeClock()
    val layout: ForgeLayout = if (wide) ForgeLayout.of(1200, 7, 53, 232) else ForgeLayout.PC
    private val tl = layout.tl
    private val col = layout.col
    private val c = layout.c
    private val r = layout.r

    // Python test_loop.py MAIN_FORBIDDEN, written by hand and shifted by group
    val mainForbidden: Map<String, Rect> = linkedMapOf(
        "exchange" to Rect(34 + col, 452, 135 + col, ForgeLayout.PC_H), "back" to Rect(0 + tl, 0, 45 + tl, 50),
        "help" to Rect(210 + tl, 2, 257 + tl, 47), "mission" to Rect(730 + r, 44, 955 + r, 145),
        "request" to Rect(9 + col, 382, 90 + col, 460), "strike" to Rect(826 + r, 397, ForgeLayout.PC_W + r, ForgeLayout.PC_H),
        "retry_popup" to Rect(496 + c, 358, 562 + c, 428), "retry_run" to Rect(61 + col, 459, 122 + col, 525),
    )
    private val panelForbidden = listOf("back", "help", "mission")

    var cards: MutableList<Card> = cards.map { Card(it.first, it.second, mark = if (it.first in cardMarks) cardMarks[it.first] else "lock") }
        .toMutableList()
    val moneyAt: Long? = moneyAt?.let { clock.t + it }
    /** Ground truth for Retry: a Back since the last win / the Upgrade panel opened since that Back. */
    var lostSinceWin = false
    var checkedSinceBack = false
    /** Retry taps that were right ([retryOk]); test 31 checks every tap in a Retry area is one of them. */
    val retryAllowed = mutableListOf<Tap>()
    /** When the dialog showed. */
    var dialogAt = 0L
    private var dialogFrames = 0
    /** Replaces the ground-truth answer of [ForgeVision.upgradesLeft] (e.g. always null: never sure). */
    var upgradesLeftOverride: ((Snap) -> Boolean?)? = null
    var offset = 0
    var tiredUntil = clock.t + tiredFor
    val outcomes = ArrayDeque(outcomes)
    var afterResult: String? = null
    var arrowsHidden = false                    // set by a test: the next frames show no price arrow
    var resultStillAt = 0L                      // the result popup stands still from then on ([resultOpening])
    val missionQueue = ArrayDeque(missions)
    var missionIdx = 0
    var missionAt: Long? = if (missions.isNotEmpty()) clock.t + missions[0] else null
    val lowUntil = clock.t + lowStaminaFor
    val until = HashMap<String, Long>()
    var resortCard: Card? = null
    var afterBack: String? = null
    var sells = 0
    /** Sell All presses that reached the game (ignored ones included). */
    var sellPresses = 0
    var drags = 0
    var offTopUntil = 0L
    var onTop = true
    var lockFails = false
    /** The Challenge result popups sit this many px away from their expected place (RealForgeVision.resultPopupAligned). */
    var popupShift = 0
    /** An orange arrow-like shape reported at this x on the Upgrade screen (outside the panel on a wide frame). */
    var strayArrowX: Int? = null
    /** The storage line of a frame is unreadable (flying numbers cover it): asked once per frame read, with the number
     *  of frames read before it (0 = the first frame the bot reads the line on). */
    var countHidden: (Int) -> Boolean = { false }
    /** Frames whose storage line the bot has read. */
    var countReads = 0
    private val countSeen = IdentityHashMap<Img, Pair<Int, Int>?>()

    // records
    val taps = mutableListOf<Tap>()
    val clicks = mutableListOf<Pair<String, String>>()     // (state, what)
    val times = mutableListOf<Long>()
    val violations = mutableListOf<String>()
    val logs = mutableListOf<LogEvent>()
    val diagTags = mutableListOf<String>()
    var grabs = 0
    var tapperCalls = 0

    // hooks
    var onGrab: (Int) -> Unit = {}
    /** Called each time the bot reads the price arrows of an Upgrade frame. */
    var onPriceArrows: () -> Unit = {}
    var onSleep: (Long) -> Unit = {}
    /** Called on every grab and every sleep (time moved): scripted state changes that must happen while the bot only
     *  sleeps (the game out of the front) go here. */
    var onTime: () -> Unit = {}
    var tapResult: (String) -> TapResult = { TapResult.COMPLETED }

    var panelRect: IntRect? = null
    val geometry: Geometry = if (wide) Geometry(2400, 1080, 1.0, IntRect(0, 0, 2400, 1080), FrameMode.WIDE, baseW = 1200)
    else Geometry(ForgeLayout.PC_W, ForgeLayout.PC_H, 1.0, IntRect(0, 0, ForgeLayout.PC_W, ForgeLayout.PC_H), FrameMode.FULL_16_9)
    private val snaps = IdentityHashMap<Img, Snap>()

    val badge: Boolean get() = !badgeOff && (forceBadge || cards.any { it.buys > 0 && affordable(it) })
    /** Enough money for this card (the cards in [left] only from [moneyAt]). */
    fun affordable(card: Card) = card.id !in left || (moneyAt != null && clock.t >= moneyAt)
    /** Ground truth: Retry may be tapped now. */
    fun retryOk() = state == "challenge_failed" && checkedSinceBack && cards.none { it.buys > 0 }
    fun dialogLit() = retryDialog != "fade" || clock.t >= dialogAt + dialogFade
    val glowing: Boolean get() = missionAt?.let { clock.t >= it } ?: false
    fun visible(): List<Card> = cards.drop(offset).take(6)
    fun acts(): List<String> = clicks.map { it.second }
    fun count(what: String) = clicks.count { it.second == what }
    fun logKeys() = logs.map { it.key }
    fun hasLog(key: String, vararg args: String) = logs.any { it.key == key && (args.isEmpty() || it.args == args.toList()) }

    /** Python CARD_X0 + CARD_PITCH * i (+ the centre offset on the phone). */
    fun cardX(i: Int) = 104 + 169 * i + c
    /** x of the reward dot of Request card i (pitch 158, first card centre 182; dot = centre - 22; Python PC_DOTS). */
    fun reqDotX(i: Int) = 160 + 158 * i + c - reqShift
    fun reqDots(): List<Int> = (0 until reqDone).map { reqDotX(it) }
    /** Request claim taps seen. */
    var reqClaims = 0
    private var reqHide = 0
    private val completeAfter = ArrayDeque(completeAfter)
    private var flickerFrames = 0
    val tapClose = Pair(ForgeLayout.PC_W / 2 + c, 520)
    /** The reward banner covers the Request tabs until then. */
    var bannerUntil = clock.t + bannerNow
    /** Taps sent while the banner showed (each is also a violation). */
    val bannerTaps = mutableListOf<Tap>()
    /** The reward banner still covers the tabs of the Request popup. */
    fun bannerUp() = state == "request" && clock.t < bannerUntil

    private fun near(x: Double, y: Double, p: Pair<Int, Int>, tol: Pair<Int, Int>) =
        abs(x - p.first) <= tol.first + 1 && abs(y - p.second) <= tol.second + 1

    // ------------------------------------------------------------------ events (Python capture())
    private fun events() {
        val now = clock.t
        until["premain"]?.let {
            if (now >= it) {                    // the forge seen during the Challenge transition (real run 13/12)
                until.remove("premain")
                startIntro(now)
            }
        }
        until["intro"]?.let {
            if (now >= it) {
                until.remove("intro")
                state = "countdown"
                until["countdown"] = now + countdown
            }
        }
        until["countdown"]?.let {
            if (now >= it) {
                until.remove("countdown")
                state = "run"
                if (temptOnRun) {
                    full = true; fever = "100"
                    missionQueue.clear(); missionQueue.add(0); missionAt = now
                }
                until["run"] = now + runFor
            }
        }
        until["run"]?.let {
            if (now >= it) {
                until.remove("run")
                if (afterResult != null) {
                    state = "challenge_" + afterResult
                    resultStillAt = now + resultOpening
                }
                else state = if (afterBack == "failed") "main" else "challenge"
                afterResult = null
            }
        }
        until["ack"]?.let {
            if (now >= it) {
                until.remove("ack")
                sellNow(now)
            }
        }
        until["sell"]?.let {
            if (now >= it) {
                until.remove("sell")
                if (state == "storage") state = "main"
                if (offTopAfterSell > 0) offTopUntil = now + offTopAfterSell
            }
        }
        until["req_again"]?.let {
            if (now >= it) {                    // other cards finished later the same day: dots again
                until.remove("req_again")
                reqDone = reqAgain!!.second
                reqDot = true
            }
        }
        until["resort"]?.let {
            if (now >= it) {
                until.remove("resort")
                val card = resortCard!!
                cards.remove(card); cards.add(card)
            }
        }
        until["anim"]?.let {
            if (now >= it) {
                until.remove("anim")
                state = "levelup"
            }
        }
    }

    /** An accepted Sell All: the list empties, "Full" goes, then the storage closes (or stays / a dialog covers it). */
    private fun sellNow(now: Long) {
        sells++
        full = false
        if (!sellKeepsCount) count = count?.let { 0 }
        if (sellDialog) state = "covered_storage"
        else if (!sellStays) until["sell"] = now + sellDelay
    }

    // ------------------------------------------------------------------ BotIO parts
    val frames = object : FrameSource {
        override fun peek(): Img? = if (portraitWhileAway && !gate.gameOnTop()) null else grab()

        override fun grab(): Img? {
            // CaptureFrameSource in relock mode: portrait frames for 3 s stop the run (SCREEN_CHANGED)
            if ((portraitWhileAway || refuseWhileAway) && !gate.gameOnTop()) throw BotError(StopReason.SCREEN_CHANGED, listOf("-"))
            grabs++
            if (grabs > 400_000) throw AssertionError("runaway: too many grabs")
            onGrab(grabs)
            clock.t += 40
            onTime()
            events()
            if (state == "retry_confirm" && retryDialog == "vanish" && dialogFrames++ >= 2) startBattle(clock.t)
            val img = Img(1, 1, 1, ByteArray(1))
            val dark = blink && clock.t % 1000 < 500
            val vis = visible()
            snaps[img] = Snap(state, full, fever, dots, lit, badge, clock.t < tiredUntil, clock.t < lowUntil, missionIdx,
                glowing, vis.map { Triple(it.id, it.buys > 0 && affordable(it) && !dark && !arrowsHidden, it.level) }, count?.let { Pair(it, cap) },
                reqDot, if (reqHide > 0 && state == "request") { reqHide--; emptyList() } else reqDots(), sells,
                state == "request" && (if (reqComplete == "flicker") ++flickerFrames % 2 == 0 else reqComplete == true),
                if (state.startsWith("challenge_") && clock.t < resultStillAt) clock.t else 0L, bannerUp(),
                vis.map { it.buys > 0 }, vis.map { it.mark },
                if (state == "retry_confirm") (if (dialogLit()) RetryAsk.LIT else RetryAsk.FADING) else null)
            return img
        }

        override val geometry: Geometry get() = this@FakeForge.geometry
        override val panelRect: IntRect? get() = this@FakeForge.panelRect
    }

    private fun checkZone(x: Double, y: Double) {
        val names = if (state == "upgrade") panelForbidden else mainForbidden.keys
        for (name in names) {
            if (name == "mission" && state == "main" && glowing) continue
            if (name == "request" && state == "main" && reqDot) continue
            if (mainForbidden.getValue(name).contains(x, y)) {
                if (name == "retry_popup" && retryOk()) {       // only by the ground truth, not by the bot's allow
                    retryAllowed.add(taps.last())
                    continue
                }
                violation("$state: click ($x, $y) in $name")
            }
        }
    }

    private fun violation(msg: String): Nothing {
        violations.add(msg)
        throw AssertionError(msg)
    }

    private fun record(what: String, x: Double, y: Double) {
        clicks.add(Pair(state, what))
        times.add(clock.t)
    }

    private fun stray(x: Double, y: Double): Nothing = violation("$state: click ($x, $y) is not on a known button")

    val tapper = object : Tapper {
        override fun tap(x: Float, y: Float, durationMs: Long): TapResult {
            tapperCalls++
            val (bx, by) = geometry.toBase(x, y) ?: violation("tap outside the content")
            taps.add(Tap(state, bx, by, clock.t))
            if (bannerUp()) {       // tapping through the banner is not proven safe
                bannerTaps.add(taps.last())
                violation("request: click ($bx, $by) while the reward banner covered the tabs")
            }
            clock.t += durationMs
            checkZone(bx, by)
            val name = hitName(bx, by)
            val res = tapResult(name)
            if (res == TapResult.NOT_SENT) return res
            click(name, bx, by)
            return res
        }

        override fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult =
            violation("vertical drag is never used by Idle Forge")

        override fun swipe(x0: Float, y0: Float, x1: Float, y1: Float, durationMs: Long): TapResult {
            tapperCalls++
            val (bx0, by0) = geometry.toBase(x0, y0) ?: violation("swipe outside the content")
            val (bx1, by1) = geometry.toBase(x1, y1) ?: violation("swipe outside the content")
            taps.add(Tap(state, bx0, by0, clock.t)); taps.add(Tap(state, bx1, by1, clock.t))
            clock.t += durationMs
            checkZone(bx0, by0); checkZone(bx1, by1)
            if (abs(by0 - by1) > 0.01 || bx1 >= bx0) violations.add("swipe is not a leftward horizontal drag")
            if (state != "upgrade") violations.add("drag on $state")
            drags++
            offset = maxOf(0, cards.size - 5)
            return TapResult.COMPLETED
        }
    }

    /** Name of the button at (x, y) for [tapResult] (no state change). */
    private fun hitName(x: Double, y: Double): String {
        val s = ForgeLayout.SPREAD
        val l = layout
        return when (state) {
            "main" -> when {
                glowing && near(x, y, l.MISSION_TAP, s.getValue("mission")) -> "mission"
                reqDot && near(x, y, l.REQUEST_BTN, s.getValue("request_btn")) -> "request_btn"
                near(x, y, l.STORAGE_TAP, s.getValue("storage")) -> "storage"
                near(x, y, l.FEVER_TAP, s.getValue("fever")) -> "fever"
                near(x, y, l.CHALLENGE_LABEL, s.getValue("challenge_label")) -> "challenge_label"
                near(x, y, l.UPGRADE_BTN, s.getValue("upgrade_btn")) -> "upgrade_btn"
                else -> "stray"
            }
            "storage" -> if (near(x, y, l.SELL_ALL, s.getValue("sell_all"))) "sell_all"
                else if (near(x, y, tapClose, s.getValue("tap_close"))) "tap_close" else "stray"
            "upgrade" -> if (near(x, y, l.UPGRADE_CLOSE, s.getValue("close_upgrade"))) "close_upgrade" else "buy"
            "challenge" -> if (near(x, y, l.CHALLENGE_BTN, s.getValue("challenge_btn"))) "challenge_btn"
                else if (near(x, y, tapClose, s.getValue("tap_close"))) "tap_close" else "stray"
            "challenge_failed" -> if (near(x, y, l.BACK_BTN, s.getValue("back_btn"))) "back"
                else if (near(x, y, l.RETRY_BTN, s.getValue("retry_btn"))) "retry" else "stray"
            // the dialog's Confirm; Cancel or anywhere else is a violation
            "retry_confirm" -> if (near(x, y, l.RETRY_CONFIRM_BTN, s.getValue("retry_confirm"))) "retry_confirm" else "stray"
            "challenge_success" -> if (near(x, y, l.CONFIRM_BTN, s.getValue("confirm_btn"))) "confirm" else "stray"
            // only the item picture of a finished card (never the tabs, the timer or the reward icons below y 250)
            "request" -> if (reqDots().any { abs(x - (it + 22)) <= 60 } && y >= 200 && y <= 250) "request_card"
                else if (near(x, y, tapClose, s.getValue("tap_close"))) "tap_close" else "stray"
            else -> if (near(x, y, tapClose, s.getValue("tap_close"))) "tap_close" else "stray"
        }
    }

    /** Python FakeWindow.click after the zone check. */
    private fun click(name: String, x: Double, y: Double) {
        val now = clock.t
        when (state) {
            "main" -> when (name) {
                "mission" -> {
                    record("mission", x, y)
                    if (dropMissionTaps > 0) { dropMissionTaps--; return }
                    if (!ignoreMission) {
                        missionQueue.removeFirst()
                        missionIdx++
                        missionAt = missionQueue.firstOrNull()?.let { now + it }
                    }
                }
                "storage" -> {
                    record("storage", x, y)
                    if (dropStorageTaps > 0) { dropStorageTaps--; return }
                    state = "storage"
                }
                "fever" -> {
                    record("fever", x, y)
                    if (fever != "100") violations.add("FEVER tapped when not at 100%")
                    if (now >= tiredUntil && drainOnFeverTap > 0) { drainOnFeverTap--; tiredUntil = now + drainFor }
                    else if (now < tiredUntil) violations.add("FEVER tapped while Artena is tired")
                    else if (now < lowUntil) violations.add("FEVER tapped while stamina is low")
                    else if (dropFeverTaps > 0) dropFeverTaps--
                    else if (!ignoreFever) fever = "active"
                }
                "challenge_label" -> { record("challenge_label", x, y); state = "challenge" }
                "request_btn" -> { record("request_btn", x, y); state = "request" }
                "upgrade_btn" -> {
                    record("upgrade_btn", x, y)
                    if (dropUpgradeTaps > 0) { dropUpgradeTaps--; return }
                    state = "upgrade"; offset = 0
                    if (lostSinceWin) checkedSinceBack = true
                    onOpen()
                }
                else -> stray(x, y)
            }
            "storage" -> when (name) {
                "sell_all" -> {
                    record("sell_all", x, y)
                    sellPresses++
                    if (sellPresses > IdleForgeBot.MAX_TAP_TRIES) violations.add("Sell All pressed more than ${IdleForgeBot.MAX_TAP_TRIES} times")
                    if (sells > 0 || "ack" in until) violations.add("Sell All pressed again after the sale")
                    if ("ack" in until) return
                    if (dropSellTaps > 0) { dropSellTaps--; return }
                    if (sellAckDelay > 0) until["ack"] = now + sellAckDelay else sellNow(now)
                }
                "tap_close" -> { record("tap_close", x, y); state = "main" }
                else -> stray(x, y)
            }
            "upgrade" -> {
                if (name == "close_upgrade") {
                    record("close_upgrade", x, y); state = "main"; return
                }
                for ((i, card) in visible().withIndex()) {
                    if (near(x, y, Pair(cardX(i) + 46 + ForgeLayout.PRICE_TAP_DX, ForgeLayout.PRICE_TAP_Y), Pair(8, 6))) {
                        record("buy ${card.id}", x, y)
                        if (card.buys <= 0) violations.add("bought card ${card.id} without an arrow")
                        else if (!ignorePrice) {
                            card.buys--; card.level++
                            until["resort"] = now + RESORT_DELAY; resortCard = card
                        }
                        return
                    }
                }
                stray(x, y)
            }
            "challenge" -> when (name) {
                "challenge_btn" -> {
                    record("challenge_btn", x, y)
                    if (lit != true) violations.add("pressed a Challenge button that is not lit")
                    if (dropChallengeTaps > 0) { dropChallengeTaps--; return }
                    if (challengeResult == "flow") {
                        afterResult = outcomes.removeFirstOrNull() ?: "success"
                        if (mainAfterPress > 0) {
                            state = "main"
                            until["premain"] = now + mainAfterPress
                        } else startIntro(now)
                    } else {
                        state = challengeResult; dots = 0
                        until["anim"] = now + afterChallenge
                    }
                }
                "tap_close" -> { record("tap_close", x, y); state = "main" }
                else -> stray(x, y)
            }
            "challenge_failed" -> if (name == "back") {
                record("back", x, y)
                if (dropResultTaps > 0) { dropResultTaps--; return }
                afterBack = "failed"
                lostSinceWin = true; checkedSinceBack = false
                state = "run"; until["run"] = now + 300
            } else if (name == "retry") {
                record("retry", x, y)
                if (now < resultStillAt) violations.add("challenge_failed: Retry tapped while the popup was still opening")
                else if (dropRetryTaps > 0) dropRetryTaps--
                else if (retryDialog != null) {
                    state = "retry_confirm"; dialogAt = now; dialogFrames = 0
                } else if (retryTo == "main") state = "main"         // the fight does not start: back to the forge
                else if (retryTo == "run_main") {                    // the run screen, then the forge, no result
                    afterResult = null; afterBack = "failed"
                    state = "run"; until["run"] = now + runFor
                } else startBattle(now)
            } else stray(x, y)
            "retry_confirm" -> if (name == "retry_confirm") {
                record("retry_confirm", x, y)
                if (!dialogLit()) violations.add("retry_confirm: Confirm tapped while the dialog was fading")
                startBattle(now)
            } else stray(x, y)
            "challenge_success" -> if (name == "confirm") {
                record("confirm", x, y)
                if (dropResultTaps > 0) { dropResultTaps--; return }
                afterBack = "success"
                lostSinceWin = false; checkedSinceBack = false
                state = "run"
                if (!winRearm) { dots = 0; lit = false }
                until["run"] = now + 300
            } else stray(x, y)
            "request" -> when (name) {
                "request_card" -> {
                    record("request_card", x, y)
                    reqClaims++
                    if (reqClaims > IdleForgeBot.MAX_TAP_TRIES) violations.add("Request card tapped more than ${IdleForgeBot.MAX_TAP_TRIES} times")
                    if (ignoreRequest) reqHide = reqHideFrames
                    if (!ignoreRequest) {
                        reqDone = 0
                        if (!reqDotStays) reqDot = false
                        completeAfter.removeFirstOrNull()?.let { reqComplete = it }
                        reqAgain?.let { until["req_again"] = clock.t + it.first }
                        if (bannerFor > 0) bannerUntil = clock.t + bannerFor
                    }
                }
                "tap_close" -> { record("tap_close", x, y); state = "main" }
                else -> stray(x, y)
            }
            "levelup", "crafting" -> if (name == "tap_close") {
                record("tap_close", x, y)
                if (dropCloseTaps > 0) { dropCloseTaps--; return }
                state = "main"
            } else stray(x, y)
            else -> stray(x, y)
        }
    }

    /** The fight starts again (after Retry / the dialog's Confirm): countdown, run, the next result. */
    private fun startBattle(now: Long) {
        afterResult = outcomes.removeFirstOrNull() ?: "success"
        state = "countdown"
        until["countdown"] = now + countdown
    }

    /** The Challenge started: its intro ([introFor]), then the countdown. */
    private fun startIntro(now: Long) {
        if (introFor > 0) {
            state = "intro"
            until["intro"] = now + introFor
        } else {
            state = "countdown"
            until["countdown"] = now + countdown
        }
    }

    /** Called when the Upgrade panel opens (Python on_open). */
    var onOpen: () -> Unit = {}

    val gate = object : ForegroundGate {
        override fun gameOnTop(): Boolean = onTop && clock.t >= offTopUntil
        override fun topPackage(): String? =
            if (gameOnTop()) "com.stove.epic7.google" else offTopPackage
        override fun staleToken(): Long? = if (!gameOnTop() && staleAway) staleSeq else null
        override fun confirmGame(token: Long): Boolean {
            confirmCalls++
            if (gameOnTop() || !staleAway || token != staleSeq) return false
            onTop = true
            offTopUntil = 0
            staleAway = false
            staleSeq++
            return true
        }
        override fun recentEvents(): List<String> = listOf("$offTopPackage tracked")
    }

    /** The gate is shut by a window known to send a late event (the home screen, our own screen): the frames may reopen
     *  it (ForegroundGate.staleToken). [staleSeq] is that window event's token; bump it for a newer event. */
    var staleAway = false
    /** While the gate is shut the display is portrait: grab() stops the run like CaptureFrameSource, peek() is null. */
    var portraitWhileAway = false
    /** While the gate is shut a landscape app of another size is in front: grab() and peek() stop the run. */
    var refuseWhileAway = false
    var staleSeq = 1L
    var confirmCalls = 0
    /** While the gate is shut, the frames show the forge (true: a late event) or the other app (false). */
    var forgeVisibleWhileAway = true
    /** States read by gameVisible while the gate is shut. */
    val visibleChecks = mutableListOf<String>()

    /** What the gate reports while the game is away (ForegroundGate.NO_SIGNAL = the service saw no window yet). */
    var offTopPackage = "com.android.launcher"

    var touchFrom: Long? = null
    var touchUntil: Long = 0
    val touch = object : TouchWatch {
        override fun active(): Boolean = true
        override fun lastUserTouchMs(): Long? {
            val f = touchFrom ?: return null
            return if (clock.t < f) null else minOf(clock.t, touchUntil)
        }
    }

    val sleeper = object : Sleeper {
        override fun sleep(ms: Long) {
            if (ms <= 0) throw AssertionError("sleep($ms) does not move the fake clock")
            clock.t += ms
            onSleep(ms)
            onTime()
        }
    }

    val log = object : BotLog {
        override fun log(e: LogEvent) {
            logs.add(e)
        }
    }

    val diag = object : DiagSink {
        override fun remember(img: Img) {}
        override fun save(img: Img?, tag: String): String {
            diagTags.add(tag)
            return "diag/$tag.jpg"
        }
        override fun dumpRecent(tag: String) {
            diagTags.add("dump_$tag")
        }
    }

    val io = BotIO(frames, tapper, gate, touch, clock, sleeper, log, diag)

    // ------------------------------------------------------------------ ForgeVision from the snapshot
    fun snap(img: Img): Snap = snaps[img] ?: throw AssertionError("unknown frame")

    val vision = object : ForgeVision {
        private var locked: ForgeLayout? = null
        override val layout: ForgeLayout get() = locked ?: ForgeLayout.PC

        override fun lock(img: Img): ForgeLock {
            val s = snap(img)
            // like RealForgeVision: until the lock, a wide frame is read on the provisional layout (only c known)
            val notForge = { d: String -> locked = ForgeLayout.provisional(this@FakeForge.layout.baseW); ForgeLock.NotForge(d) }
            if (lockFails) return notForge("lockFails")
            if (this@FakeForge.layout.baseW != ForgeLayout.PC_W && s.state != "main") return notForge(s.state)
            locked = this@FakeForge.layout
            return ForgeLock.Locked(this@FakeForge.layout)
        }

        override fun screen(img: Img): ForgeScreen? = when (val st = snap(img).state) {
            "main" -> ForgeScreen.MAIN
            "run" -> ForgeScreen.CHALLENGE_RUN
            "intro" -> ForgeScreen.CHALLENGE_INTRO
            "countdown" -> null
            "upgrade" -> ForgeScreen.UPGRADE
            "connection" -> ForgeScreen.CONNECTION
            "unknown", "unknown_tc", "retry_confirm" -> ForgeScreen.COVERED
            else -> if (st.startsWith("covered_")) ForgeScreen.COVERED else popupOf(st)
        }

        private fun popupOf(st: String): ForgeScreen? = when (st) {
            "storage" -> ForgeScreen.STORAGE
            "levelup" -> ForgeScreen.LEVELUP
            "crafting" -> ForgeScreen.CRAFTING
            "request" -> ForgeScreen.REQUEST
            "challenge" -> ForgeScreen.CHALLENGE
            "challenge_failed" -> ForgeScreen.CHALLENGE_FAILED
            "challenge_success" -> ForgeScreen.CHALLENGE_SUCCESS
            else -> null
        }

        override fun gameVisible(img: Img): Boolean {
            val st = snap(img).state
            if (!gate.gameOnTop()) {
                visibleChecks.add(st)
                if (!forgeVisibleWhileAway) return false
            }
            return screen(img) in ForgeScreen.SURE
        }

        // under the banner the popup is still the Request popup (its footer), the tab is hidden
        override fun popup(img: Img): ForgeScreen? = popupOf(snap(img).state)
        override fun requestTab(img: Img): Boolean = snap(img).let { it.state == "request" && !it.banner }
        override fun resultPopupAligned(img: Img, kind: ForgeScreen): Boolean =
            popupOf(snap(img).state) == kind && kind in ForgeScreen.RESULTS && abs(popupShift) <= ForgeLayout.POPUP_TOL
        override fun tapClosePoint(img: Img): Pair<Int, Int>? =
            snap(img).state.let { if (popupOf(it) != null || it == "unknown_tc") tapClose else null }
        override fun storageFull(img: Img): Boolean = snap(img).full
        override fun storageCount(img: Img): Pair<Int, Int>? {
            val s = snap(img)
            if (s.state != "main") return null
            if (!countSeen.containsKey(img)) countSeen[img] = s.count?.takeIf { !countHidden(countReads++) }
            return countSeen[img]
        }
        override fun feverActive(img: Img): Boolean = snap(img).fever == "active"
        override fun feverReady(img: Img): Boolean = snap(img).fever == "100"
        override fun stamina(img: Img): Int = snap(img).let { if (it.tired) 0 else if (it.low) 110 else 620 }
        override fun upgradeBadge(img: Img): Boolean = snap(img).badge
        override fun challengeDots(img: Img): Int = snap(img).dots
        override fun missionGlow(img: Img): Double = if (snap(img).glow) 0.3 else 0.1
        override fun requestDot(img: Img): Boolean = snap(img).let { it.state == "main" && it.reqDot }
        // the banner covers both tab patches (requestDailyTab false): no dot and no "Complete" is read under it
        override fun requestCardDots(img: Img): List<Int> =
            snap(img).let { if (it.state == "request" && !it.banner) it.reqDots else emptyList() }
        override fun requestLeftmostComplete(img: Img): Boolean = snap(img).let { it.reqComplete && !it.banner }
        override fun sellAllReady(img: Img): Boolean = snap(img).state == "storage"
        override fun buttonStyle(img: Img): ButtonStyle = ButtonStyle(100.0, 50.0, 80)
        override fun challengeButton(img: Img): ButtonState? = snap(img).let {
            if (it.state != "challenge") null
            else when (it.lit) { true -> ButtonState.LIT; "mid" -> null; else -> ButtonState.OFF }
        }

        override fun priceArrows(img: Img): List<Pair<Int, Int>> {
            val s = snap(img)
            if (s.state != "upgrade") return emptyList()
            onPriceArrows()
            val shown = s.cards.withIndex().filter { (i, cd) -> cd.second && cardX(i) + 46 + 11 <= layout.baseW - c }
                .map { (i, _) -> Pair(cardX(i) + 46, 461) }
            val all = if (edgeArrow) listOf(Pair(11, 461)) + shown else shown
            return strayArrowX?.let { (all + Pair(it, 461)).sortedBy { a -> a.first } } ?: all
        }

        override fun upgradesLeft(img: Img): Boolean? {
            val s = snap(img)
            if (s.state != "upgrade") return null
            upgradesLeftOverride?.let { return it(s) }
            if (s.priced.take(5).any { it }) return true
            val full = s.marks.take(5)
            return if (full.size >= 3 && full.all { it != null }) false else null
        }

        override fun retryConfirm(img: Img): RetryAsk? = snap(img).dialog

        override fun smallGray(img: Img, region: Rect): ShortArray {
            val s = snap(img)
            return shortArrayOf(s.state.hashCode().toShort(), s.cards.hashCode().toShort(), s.missionIdx.toShort(),
                s.sold.toShort(), s.opening.toShort(), (if (s.banner) 1 else 0).toShort(), s.priced.hashCode().toShort(),
                s.marks.hashCode().toShort(), (s.dialog?.ordinal ?: -1).toShort())
        }

        override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double = if (a.contentEquals(b)) 0.0 else 50.0
        override fun missionChanged(before: Img, img: Img): Boolean = snap(before).missionIdx != snap(img).missionIdx

        override fun cardChanged(before: Img, img: Img, ax: Int): Boolean {
            val i = (ax - 46 - 104 - c) / 169
            val a = snap(before).cards.getOrNull(i)
            val b = snap(img).cards.getOrNull(i)
            return a?.first != b?.first || a?.third != b?.third
        }
    }

    companion object {
        /** The game re-sorts a bought card to the end after this long (< PANEL_HOLD). */
        const val RESORT_DELAY = 300L
    }
}
