package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.ItemHit
import io.github.maiduchung2004.arkysuite.core.vision.ListPos
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.Resources
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.ShopVision
import java.util.IdentityHashMap
import kotlin.math.abs

/** Fake monotonic clock: only sleeps, grabs and gestures move it. */
/** [wallBase] + [t] is the wall time (UTC epoch ms; 2025-12-06 05:46:40 UTC at t = 0 by default). */
class FakeClock(var t: Long = 1_000_000L, var wallBase: Long = 1_765_000_000_000L) : Clock {
    override fun nowMs(): Long = t
    override fun wallMs(): Long = wallBase + t
}

/**
 * A scripted model of the Secret Shop (SPEC 6.2). It is the FrameSource (frames are 1x1 stubs mapped to a state
 * snapshot), the ShopVision (answers from the snapshot), the Tapper (hit-tests the PC button boxes and changes the
 * state), the ForegroundGate, the TouchWatch, the Sleeper, the BotLog and the DiagSink.
 *
 * List model: 6 rows. TOP shows rows 0..3 with Buy y [TOP_BUY_Y]; BOTTOM shows rows 2..5 with Buy y [BOTTOM_BUY_Y]
 * (coin y + COIN_TO_BUY 51 on the native 960 x 540 frames: coins 71 / 180 / 289 / 397-398 at the top, 126 / 235 / 343 /
 * 452 at the bottom).
 */
class FakeGame(items: List<Item?> = List(6) { null }, var gold: Long = 10_000_000, var stone: Long = 1_000) {
    class Row(val item: Item?, var sold: Boolean, val icon: Int)

    sealed class Popup {
        data class Buy(val row: Int, val item: Item) : Popup()
        object Refresh : Popup()
        object Unknown : Popup()
    }

    data class Snap(
        val pos: ListPos, val rows: List<Triple<Int, Item?, Boolean>>, val icons: Map<Int, Int>,
        val popup: Popup?, val gold: Long?, val stone: Long?, val conn: Boolean, val covered: Boolean,
        val notShop: Boolean, val popupScore: Double, val popupItem: Item?, val version: Int, val barCovered: Boolean,
    )

    data class TapRec(val name: String, val x: Float, val y: Float, val ms: Long, val at: Long)

    val clock = FakeClock()
    private var iconSeq = 1
    var rows: MutableList<Row> = items.map { Row(it, false, iconSeq++) }.toMutableList()
    var pos = ListPos.TOP
    var popup: Popup? = null
    var connErr = false
    var covered = false
    var notShop = false
    var goldUnreadable = false
    var stoneUnreadable = false
    /** A heads-up banner over the top bar: the shop still shows but the Gold / Skystone icons are not found
     *  ([ShopVision.resourceBoxes] null) and neither number reads. */
    var topBarCovered = false
    /** Per-frame overrides of the shown value (null entry = unreadable that frame); used before the real value. */
    val goldShow = ArrayDeque<Long?>()
    val stoneShow = ArrayDeque<Long?>()
    /** Per-frame popup item scores while a Buy popup is open (fading in); default 0.92 / 0.30. */
    val popupScores = ArrayDeque<Double>()
    /** The Buy popup shows this item instead of the row's item. */
    var popupItemOverride: Item? = null
    /** Rows that look sold (button grey) until clock time [flashUntil]. */
    var flashRows = emptySet<Int>()
    var flashUntil = 0L
    var version = 0
    val nextLists = ArrayDeque<List<Item?>>()
    var connTapsToClear = 2
    var connTaps = 0

    // gate / touch
    var onTop = true
    var topPkg: String? = "com.stove.epic7.google"
    var touchFrom: Long? = null
    var touchUntil: Long = 0
    var touchActive = true

    // effects and hooks
    var buyConfirmEffect: (FakeGame, Popup.Buy) -> Unit = { g, p ->
        g.popup = null; g.gold -= p.item.price; g.rows[p.row].sold = true; g.version++
    }
    var refreshConfirmEffect: (FakeGame) -> Unit = { g -> g.popup = null; g.stone -= REFRESH_COST; g.newList() }
    var tapResult: (String) -> TapResult = { TapResult.COMPLETED }
    var onSleep: (Long) -> Unit = {}
    var onGrab: (Int) -> Unit = {}
    var onTap: (TapRec) -> Unit = {}
    var onDrag: (Boolean) -> Unit = {}

    // records
    val taps = mutableListOf<TapRec>()
    var tapperCalls = 0
    val diagTags = mutableListOf<String>()
    val logs = mutableListOf<LogEvent>()
    var grabs = 0
    var frameNull = false

    val geometry = Geometry(ShopLayout.PC_W, ShopLayout.PC_H, 1.0, IntRect(0, 0, ShopLayout.PC_W, ShopLayout.PC_H), FrameMode.FULL_16_9)
    private val snaps = IdentityHashMap<Img, Snap>()

    fun newList() {
        val items = nextLists.removeFirstOrNull() ?: List(6) { null }
        rows = items.map { Row(it, false, iconSeq++) }.toMutableList()
        pos = ListPos.TOP
        version++
    }

    fun visible(): List<Pair<Int, Int>> =   // (row index, buy y)
        if (pos == ListPos.TOP) (0..3).map { it to TOP_BUY_Y[it] } else (2..5).map { it to BOTTOM_BUY_Y[it - 2] }

    fun count(name: String) = taps.count { it.name == name }
    fun logKeys() = logs.map { it.key }

    fun snap(img: Img): Snap = snaps[img] ?: error("unknown frame")

    // ------------------------------------------------------------------ BotIO parts
    val frames = object : FrameSource {
        override fun grab(): Img? {
            grabs++
            onGrab(grabs)
            clock.t += 40
            if (frameNull) return null
            val img = Img(1, 1, 1, ByteArray(1))
            val b = popup as? Popup.Buy
            val score = if (b != null) popupScores.removeFirstOrNull()
                ?: (if ((popupItemOverride ?: b.item) == b.item) 0.92 else 0.30) else 0.0
            val shownGold = if (goldShow.isNotEmpty()) goldShow.removeFirst() else if (goldUnreadable || topBarCovered) null else gold
            val shownStone = if (stoneShow.isNotEmpty()) stoneShow.removeFirst() else if (stoneUnreadable || topBarCovered) null else stone
            val vis = visible().map { (i, y) ->
                val flash = i in flashRows && clock.t < flashUntil
                Triple(y, rows[i].item, rows[i].sold || flash)
            }
            snaps[img] = Snap(pos, vis, visible().associate { (i, y) -> (y - 51) to rows[i].icon }, popup, shownGold,
                shownStone, connErr, covered, notShop, score, b?.let { popupItemOverride ?: it.item }, version, topBarCovered)
            return img
        }

        override val geometry: Geometry? get() = this@FakeGame.geometry
    }

    val tapper = object : Tapper {
        override fun tap(x: Float, y: Float, durationMs: Long): TapResult {
            tapperCalls++
            val name = hit(x.toDouble(), y.toDouble())
            val rec = TapRec(name, x, y, durationMs, clock.t)
            taps.add(rec)
            clock.t += durationMs
            val r = tapResult(name)
            if (r == TapResult.COMPLETED) apply(name, y.toDouble())
            onTap(rec)
            return r
        }

        override fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult {
            tapperCalls++
            val toTop = y1 > y0
            taps.add(TapRec(if (toTop) "swipe_top" else "swipe_bottom", x, y0, durationMs, clock.t))
            clock.t += durationMs
            if (popup == null && !connErr) pos = if (toTop) ListPos.TOP else ListPos.BOTTOM
            version++
            onDrag(toTop)
            return TapResult.COMPLETED
        }
    }

    private fun inBox(x: Double, y: Double, cx: Double, cy: Double, w: Double, h: Double) =
        abs(x - cx) <= w / 2 && abs(y - cy) <= h / 2

    fun hit(x: Double, y: Double): String {
        if (connErr) return "connection"
        when (val p = popup) {
            is Popup.Buy -> return when {
                inBox(x, y, 561.0, 382.0, 226.0, 44.0) -> "buy_confirm"
                inBox(x, y, 361.0, 382.0, 147.0, 44.0) -> "buy_cancel"
                else -> "miss"
            }
            Popup.Refresh -> return when {
                inBox(x, y, 560.0, 345.0, 148.0, 45.0) -> "refresh_confirm"
                inBox(x, y, 400.0, 345.0, 148.0, 45.0) -> "refresh_cancel"
                else -> "miss"
            }
            Popup.Unknown -> return "miss"
            null -> {}
        }
        if (inBox(x, y, 163.0, 496.0, 224.0, 46.0)) return "refresh"
        for ((_, by) in visible()) if (inBox(x, y, 865.0, by + 1.0, 136.0, 38.0)) return "buy_row"
        return "miss"
    }

    private fun apply(name: String, y: Double) {
        when (name) {
            "buy_row" -> {
                val (i, _) = visible().first { (_, by) -> abs(y - (by + 1)) <= 19.5 }
                val it = rows[i].item
                if (!rows[i].sold && it != null) popup = Popup.Buy(i, it)
                else if (!rows[i].sold) popup = Popup.Buy(i, Item.FRIENDSHIP)
            }
            "buy_confirm" -> buyConfirmEffect(this, popup as Popup.Buy)
            "buy_cancel", "refresh_cancel" -> popup = null
            "refresh" -> popup = Popup.Refresh
            "refresh_confirm" -> refreshConfirmEffect(this)
            "connection" -> {
                connTaps++
                if (connTaps >= connTapsToClear) connErr = false
            }
        }
        version++
    }

    val gate = object : ForegroundGate {
        override fun gameOnTop(): Boolean = onTop
        override fun topPackage(): String? = topPkg
        override fun staleToken(): Long? = if (!onTop && staleAway) staleSeq else null
        override fun confirmGame(token: Long): Boolean {
            confirmCalls++
            if (onTop || !staleAway || token != staleSeq) return false
            onTop = true
            staleAway = false
            staleSeq++
            return true
        }
    }

    /** The gate is shut by a late window event (home screen, our own screen): staleToken() = [staleSeq]. */
    var staleAway = false
    var staleSeq = 1L
    var confirmCalls = 0

    val touch = object : TouchWatch {
        override fun active(): Boolean = touchActive
        override fun lastUserTouchMs(): Long? {
            val f = touchFrom ?: return null
            return if (clock.t < f) null else minOf(clock.t, touchUntil)
        }
    }

    val sleeper = object : Sleeper {
        override fun sleep(ms: Long) {
            onSleep(ms)
            clock.t += ms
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

    // ------------------------------------------------------------------ ShopVision from the snapshot
    val vision = object : ShopVision {
        override val layout: ShopLayout = ShopLayout.PC
        private fun shopVisible(s: Snap) = !s.notShop
        override fun shopMark(img: Img): Pair<Double, Double> =
            if (isShop(img)) Pair(0.9, 1.0) else if (isShopCovered(img)) Pair(0.9, 0.4) else Pair(0.2, 0.2)
        override fun isShop(img: Img): Boolean = snap(img).let { shopVisible(it) && it.popup == null && !it.covered && !it.conn }
        override fun isShopCovered(img: Img): Boolean = snap(img).let { shopVisible(it) && (it.popup != null || it.covered || it.conn) }
        override fun isConnectionError(img: Img): Boolean = snap(img).conn
        override fun isBuyPopup(img: Img): Boolean = snap(img).popup is Popup.Buy
        override fun isRefreshPopup(img: Img): Boolean = snap(img).popup == Popup.Refresh
        override fun findItem(img: Img, item: Item): List<ItemHit> =
            snap(img).rows.filter { it.second == item }.map { ItemHit(0.9, it.first, !it.third) }
        override fun buyAvailable(img: Img, buyY: Int): Boolean =
            snap(img).rows.firstOrNull { abs(it.first - buyY) <= 8 }?.let { !it.third } ?: false
        override fun listPosition(img: Img): ListPos = snap(img).pos
        override fun rowIcons(img: Img): Map<Int, Img> =
            snap(img).icons.mapValues { Img(1, 1, 1, byteArrayOf(it.value.toByte())) }
        override fun iconsChanged(old: Map<Int, Img>, new: Map<Int, Img>): Boolean {
            for ((y, im) in new) {
                val oy = old.keys.filter { abs(it - y) <= 4 }.minByOrNull { abs(it - y) } ?: continue
                if (old.getValue(oy).data[0] != im.data[0]) return true
            }
            return false
        }
        override fun rowStates(img: Img): Map<Int, Boolean> =
            snap(img).rows.filter { it.first + 12 < ShopLayout.PC_H }.associate { it.first to !it.third }
        override fun popupItemScore(img: Img, item: Item): Double = snap(img).let {
            if (it.popup !is Popup.Buy) 0.1 else if (it.popupItem == item) it.popupScore else minOf(it.popupScore, 0.30)
        }
        override fun resourceBoxes(img: Img): Pair<Rect, Rect>? = snap(img).let {
            if (it.notShop || it.barCovered) null else Pair(Rect(542, 28, 637, 48), Rect(661, 28, 780, 48))
        }
        override fun readResources(img: Img, expectGold: Long?, expectStone: Long?): Resources =
            snap(img).let { if (it.notShop) Resources(null, null) else Resources(it.gold, it.stone) }
        override fun motionSignature(img: Img): ShortArray = snap(img).let {
            shortArrayOf(it.pos.ordinal.toShort(), it.version.toShort(), (if (it.conn) 1 else 0).toShort())
        }
        override fun motionDiff(a: ShortArray, b: ShortArray): Double = if (a.contentEquals(b)) 0.0 else 50.0
        override fun settleDiff(prev: Img, cur: Img, point: Pair<Int, Int>): Double = 0.0
        override fun settleRegion(img: Img, point: Pair<Int, Int>): Img = img
    }

    /** A bot with random delay and offset ON (the widest timing and position spread) unless told otherwise. */
    fun bot(limits: Limits, targets: List<Item>, seed: Int = 7,
            noLimitConfirmed: Boolean = false, randomDelay: Boolean = true, randomOffset: Boolean = true): ShopBot =
        ShopBot(io, vision, limits, targets, kotlin.random.Random(seed), noLimitConfirmed = noLimitConfirmed,
            randomDelay = randomDelay, randomOffset = randomOffset)

    /** A bot with the constructor defaults, i.e. the settings a new user gets (random delay and offset OFF). */
    fun defaultBot(limits: Limits, targets: List<Item>): ShopBot = ShopBot(io, vision, limits, targets)

    companion object {
        /** Buy y of the 4 visible rows with the list at the top / at the bottom (see the class comment). */
        val TOP_BUY_Y = listOf(122, 231, 340, 448)
        val BOTTOM_BUY_Y = listOf(177, 286, 394, 503)
    }
}
