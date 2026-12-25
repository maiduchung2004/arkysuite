package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.image.Gray
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.image.ImgOps
import io.github.maiduchung2004.arkysuite.core.image.Resize
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import io.github.maiduchung2004.arkysuite.core.vision.Match
import io.github.maiduchung2004.arkysuite.core.vision.Ncc
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import io.github.maiduchung2004.arkysuite.core.vision.WhiteIcon
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

data class LabyrinthMark(val score: Double, val bright: Double, val x: Int, val y: Int) {
    val center: Pair<Int, Int> get() = Pair(x, y)
}

data class LabyrinthPlace(val name: String, val score: Double, val dx: Int, val dy: Int)

data class LabyrinthNameScores(val titleA: Double, val titleB: Double, val nameA: Double, val nameB: Double) {
    val confirmed: Boolean
        get() = max(titleA, titleB) >= LabyrinthLayout.NAME_MATCH && max(nameA, nameB) >= LabyrinthLayout.NAME_MATCH
}

interface LabyrinthVision {
    fun screen(img: Img): LabyrinthScreen?
    fun gameVisible(img: Img): Boolean
    fun isConnectionError(img: Img): Boolean
    fun namesConfirmed(img: Img, screen: LabyrinthScreen): Boolean
    fun nameScores(img: Img, screen: LabyrinthScreen): LabyrinthNameScores?
    fun popup(img: Img): LabyrinthPopup?
    fun waypointConfirm(img: Img): Boolean
    fun compass(img: Img): Map<LabyrinthDir, Pair<Int, Int>>
    fun portalLabel(img: Img): Pair<Int, Int>?
    fun npcBubble(img: Img): Pair<Int, Int>?
    fun morale(img: Img): Int?
    fun topbarOk(img: Img): Boolean
    fun autoIcon(img: Img): ShortArray
    fun battleAutoOffPoint(img: Img): Pair<Int, Int>?

    /** For the log only: what [battleAutoOffPoint] measured last. */
    val battleAutoSeen: String get() = ""
    fun startPin(img: Img): Pair<Int, Int>?
    fun campBubbles(img: Img): List<Pair<Int, Int>>
    fun campTopic(img: Img): Pair<Int, Int>?
    fun skipPoint(img: Img): Pair<Int, Int>?
    fun skipTutorialPoint(img: Img): Pair<Int, Int>?
    fun tapClosePoint(img: Img): Pair<Int, Int>?
    fun retryFree(img: Img): Boolean
    fun retryPopFree(img: Img): Boolean

    /** For the log only: the scores [retryFree] and [retryPopFree] judge by. */
    fun retryScores(img: Img): String = ""
    fun leaveOk(img: Img): Boolean
    fun teamPower(img: Img): ShortArray
    fun smallGray(img: Img): ShortArray
    fun meanAbsDiff(a: ShortArray, b: ShortArray): Double
    fun places(img: Img): List<LabyrinthPlace>
}

class RealLabyrinthVision(val assets: LabyrinthAssets) : LabyrinthVision {
    private inner class Looked(val img: Img, val exact: Boolean) {
        val marks = ConcurrentHashMap<String, LabyrinthMark>()
        val screen: LabyrinthScreen? by lazy { judge(img) }
    }

    @Volatile
    private var last: Looked? = null

    private val templateMeans = ConcurrentHashMap<String, Double>()

    private val moraleReader by lazy { MoraleReader(assets.digits) }

    private val battleAutoIcon by lazy { WhiteIcon(assets["battle_auto_off"]) }

    private val topbarMask: Img by lazy {
        val t = assets["topbar"]
        whiteMask(t, Rect(0, 0, t.width, t.height))
    }

    private fun looked(img: Img): Looked {
        val exact = Ncc.exact
        last?.let { if (it.img === img && it.exact == exact) return it }
        return Looked(img, exact).also { last = it }
    }

    private fun layout(img: Img): LabyrinthLayout = LabyrinthLayout.forWidth(img.width)

    private fun brightness(img: Img, name: String, m: Match): Double {
        val t = assets[name]
        val template = templateMeans.getOrPut(name) { max(1.0, t.mean()) }
        return ImgOps.meanInRect(img, m.x, m.y, m.x + t.width, m.y + t.height) / template
    }

    fun mark(img: Img, name: String): LabyrinthMark = looked(img).marks.getOrPut(name) {
        val t = assets[name]
        val region = layout(img).region(LabyrinthLayout.MARKS.getValue(name))
        val m = Ncc.best(img, t, region, floorOf(name), greyFirst = name == "tap_close")
        val bright = if (m.score == Ncc.REJECTED) 0.0 else brightness(img, name, m)
        LabyrinthMark(m.score, bright, m.x + t.width / 2, m.y + t.height / 2)
    }

    private fun match(img: Img, name: String): Boolean =
        mark(img, name).score >= LabyrinthLayout.SCREEN_THRESHOLD

    private fun brightMatch(img: Img, name: String): Boolean =
        brightPoint(img, name, LabyrinthLayout.SCREEN_THRESHOLD) != null

    private fun brightPoint(img: Img, name: String, threshold: Double): Pair<Int, Int>? {
        val m = mark(img, name)
        return if (m.score >= threshold && m.bright > LabyrinthLayout.COVERED_BRIGHT) m.center else null
    }

    override fun screen(img: Img): LabyrinthScreen? = looked(img).screen

    /** The best scores of the marks [screen] looks for. Slow: only when a run has already failed. */
    fun bestScores(img: Img, count: Int = 5): String {
        screen(img)
        return looked(img).marks.entries.sortedByDescending { it.value.score }.take(count)
            .joinToString(" ") { String.format(Locale.ROOT, "%s=%.2f/b%.2f", it.key, it.value.score, it.value.bright) }
    }

    private fun judge(img: Img): LabyrinthScreen? = when {
        isConnectionError(img) -> LabyrinthScreen.CONNECTION
        match(img, "skip_text") && match(img, "skip_buttons") -> LabyrinthScreen.STORY_SKIP
        skipPoint(img) != null -> LabyrinthScreen.SKIP
        match(img, "retry_title") && match(img, "retry_pop_cancel") -> LabyrinthScreen.RETRY_POPUP
        match(img, "auto_assign_title") -> LabyrinthScreen.AUTO_ASSIGN
        popup(img) != null -> LabyrinthScreen.POPUP
        skipTutorialPoint(img) != null -> LabyrinthScreen.TUTORIAL
        tapClosePoint(img) != null -> LabyrinthScreen.TAP_CLOSE
        brightMatch(img, "map_close") -> LabyrinthScreen.MAP
        match(img, "camp_topic_title") -> LabyrinthScreen.CAMP_TOPIC
        brightMatch(img, "camp_back") && match(img, "camp_left") -> LabyrinthScreen.CAMP_SCENE
        match(img, "dialog_mark") && !match(img, "hud_potion") -> LabyrinthScreen.CAMP_DIALOG
        brightMatch(img, "hud_potion") -> LabyrinthScreen.EXPLORE
        match(img, "defeat_failed") && (brightMatch(img, "retry_btn") || brightMatch(img, "leave_btn")) ->
            LabyrinthScreen.DEFEAT
        match(img, "battle_glass") -> LabyrinthScreen.BATTLE
        brightMatch(img, "mvp_results") -> LabyrinthScreen.MVP
        brightMatch(img, "team_start") && match(img, "team_title") -> LabyrinthScreen.TEAM
        brightMatch(img, "area_select_team") -> LabyrinthScreen.AREA_SELECT
        match(img, "clear_text") -> LabyrinthScreen.CLEAR
        else -> null
    }

    override fun gameVisible(img: Img): Boolean {
        if (img.width < LabyrinthLayout.PC_W || img.height < LabyrinthLayout.PC_H) return false
        return screen(img) in LabyrinthScreen.SURE_SCREENS
    }

    override fun isConnectionError(img: Img): Boolean {
        val dxC = layout(img).dxC
        return ColorChecks.connectionBand(img, ShopLayout.PC, dxC) &&
            ColorChecks.connectionPlain(img, ShopLayout.PC, dxC)
    }

    override fun nameScores(img: Img, screen: LabyrinthScreen): LabyrinthNameScores? {
        val (prefix, title, name) = when (screen) {
            LabyrinthScreen.AREA_SELECT ->
                Triple("area", LabyrinthLayout.AREA_SELECT_TITLE_REGION, LabyrinthLayout.AREA_SELECT_NAME_REGION)
            LabyrinthScreen.TEAM ->
                Triple("team", LabyrinthLayout.TEAM_LABYRINTH_REGION, LabyrinthLayout.TEAM_AREA_REGION)
            else -> return null
        }
        val l = layout(img)
        fun score(picture: String, zone: LabyrinthZone) = Ncc.best(img, assets["${prefix}_$picture"], l.region(zone)).score
        return LabyrinthNameScores(
            titleA = score("title_a", title),
            titleB = score("title_b", title),
            nameA = score("name_a", name),
            nameB = score("name_b", name),
        )
    }

    override fun namesConfirmed(img: Img, screen: LabyrinthScreen): Boolean = nameScores(img, screen)?.confirmed == true

    override fun popup(img: Img): LabyrinthPopup? = when {
        !match(img, "pop_cancel") -> null
        match(img, "pop_camping") -> LabyrinthPopup.CAMPING
        match(img, "pop_waypoint") -> LabyrinthPopup.WAYPOINT
        match(img, "pop_portal") -> LabyrinthPopup.PORTAL
        else -> LabyrinthPopup.OTHER
    }

    override fun waypointConfirm(img: Img): Boolean = match(img, "pop_confirm")

    override fun compass(img: Img): Map<LabyrinthDir, Pair<Int, Int>> {
        val out = LinkedHashMap<LabyrinthDir, Pair<Int, Int>>()
        for (dir in LabyrinthDir.entries) {
            brightPoint(img, compassName(dir), LabyrinthLayout.COMPASS_THRESHOLD)?.let { out[dir] = it }
        }
        return out
    }

    override fun portalLabel(img: Img): Pair<Int, Int>? =
        brightPoint(img, "lbl_portal", LabyrinthLayout.SCREEN_THRESHOLD)

    override fun npcBubble(img: Img): Pair<Int, Int>? = brightPoint(img, "npc_bubble", LabyrinthLayout.NPC_BUBBLE_MATCH)

    override fun morale(img: Img): Int? = moraleReader.read(img)

    private fun topbarMatch(img: Img): Match {
        val r = layout(img).region(LabyrinthLayout.TOPBAR_REGION)
        val area = whiteMask(img, r)
        val map = Ncc.matchMap(area, topbarMask, Rect(0, 0, area.width, area.height))
        if (map.data.isEmpty()) return Match(0.0, r.x0, r.y0)
        val (score, x, y) = Ncc.argmax(map)
        return Match(score.toDouble(), x + r.x0, y + r.y0)
    }

    override fun topbarOk(img: Img): Boolean {
        val m = topbarMatch(img)
        val (x, y) = layout(img).point(LabyrinthLayout.TOPBAR_AT)
        return m.score >= LabyrinthLayout.TOPBAR_MATCH &&
            abs(m.x - x) <= LabyrinthLayout.TOPBAR_NEAR && abs(m.y - y) <= LabyrinthLayout.TOPBAR_NEAR
    }

    override fun autoIcon(img: Img): ShortArray {
        val mask = whiteMask(img, layout(img).region(LabyrinthLayout.AUTO_ICON))
        return ShortArray(mask.data.size) { mask.data[it].toShort() }
    }

    fun battleAuto(img: Img): WhiteIcon.Look = battleAutoIcon.find(img, layout(img).region(LabyrinthLayout.BATTLE_AUTO_REGION))

    override var battleAutoSeen = ""
        private set

    override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? = battleAuto(img).let { icon ->
        battleAutoSeen = "$icon"
        icon.center.takeIf { icon.score >= LabyrinthLayout.BATTLE_AUTO_THRESHOLD && icon.white > LabyrinthLayout.BATTLE_AUTO_WHITE }
    }

    internal fun startPinArea(img: Img): Rect? {
        val label = mark(img, "map_area2_label")
        if (label.score < LabyrinthLayout.MAP_LABEL_MATCH) return null
        val x = label.x + LabyrinthLayout.AREA2_PIN_DX + LabyrinthLayout.START_PIN_DX
        val y = label.y + LabyrinthLayout.AREA2_PIN_DY + LabyrinthLayout.START_PIN_DY
        val t = assets["map_pin"]
        val x0 = x - t.width / 2 - LabyrinthLayout.PIN_SEARCH
        val y0 = y - t.height / 2 - LabyrinthLayout.PIN_SEARCH
        return Rect(x0, y0, x0 + t.width + 2 * LabyrinthLayout.PIN_SEARCH, y0 + t.height + 2 * LabyrinthLayout.PIN_SEARCH)
    }

    fun whitePinNearStart(img: Img): Pair<Int, Int>? {
        val area = startPinArea(img) ?: return null
        val t = assets["map_pin"]
        val m = Ncc.best(img, t, area, floor = LabyrinthLayout.START_PIN_MATCH)
        if (m.score < LabyrinthLayout.START_PIN_MATCH || brightness(img, "map_pin", m) < LabyrinthLayout.PIN_BRIGHT) return null
        return Pair(m.x + t.width / 2, m.y + t.height / 2)
    }

    internal fun compassAreaAround(pin: Pair<Int, Int>): Rect {
        val reach = LabyrinthLayout.PIN_COVER + LabyrinthLayout.COMPASS_HALF
        return Rect(pin.first - reach, pin.second - reach, pin.first + reach, pin.second + reach)
    }

    fun pinCovered(img: Img, pin: Pair<Int, Int>): Boolean {
        val (nx, ny) = layout(img).point(LabyrinthLayout.MAP_N_BUTTON)
        if (abs(pin.first - nx) <= LabyrinthLayout.PIN_COVER && abs(pin.second - ny) <= LabyrinthLayout.PIN_COVER) return true
        val area = compassAreaAround(pin)
        return LabyrinthDir.entries.any { dir ->
            val name = compassName(dir)
            val m = Ncc.best(img, assets[name], area, floor = LabyrinthLayout.COMPASS_THRESHOLD)
            m.score >= LabyrinthLayout.COMPASS_THRESHOLD && brightness(img, name, m) > LabyrinthLayout.COVERED_BRIGHT
        }
    }

    override fun startPin(img: Img): Pair<Int, Int>? = whitePinNearStart(img)?.takeUnless { pinCovered(img, it) }

    override fun campBubbles(img: Img): List<Pair<Int, Int>> {
        val t = assets["camp_bubble"]
        return Ncc.findAll(
            img, t, layout(img).region(LabyrinthLayout.CAMP_BUBBLE_REGION), LabyrinthLayout.SCREEN_THRESHOLD,
            LabyrinthLayout.CAMP_BUBBLE_LIMIT, Ncc.Reach.WHOLE_TEMPLATE,
        ).map { Pair(it.x + t.width / 2, it.y + t.height / 2) }
            .sortedWith(compareBy({ it.first }, { it.second }))
    }

    fun upArrows(img: Img, topic: Pair<Int, Int>): Int {
        val dx = layout(img).dxR
        val y = topic.second + LabyrinthLayout.TOPIC_ARROW_DY
        return LabyrinthLayout.TOPIC_ARROW_X.count { isUpArrow(img, it + dx, y) }
    }

    private fun isUpArrow(img: Img, cx: Int, cy: Int): Boolean {
        val rows = ArrayList<Int>()
        for (y in max(0, cy - LabyrinthLayout.TOPIC_ARROW_HALF_H) until min(img.height, cy + LabyrinthLayout.TOPIC_ARROW_HALF_H)) {
            var points = 0
            for (x in max(0, cx - LabyrinthLayout.TOPIC_ARROW_HALF_W) until min(img.width, cx + LabyrinthLayout.TOPIC_ARROW_HALF_W)) {
                val b = img.get(x, y, 0)
                val g = img.get(x, y, 1)
                val r = img.get(x, y, 2)
                if (r > 180 && g > 70 && g < 190 && b < 90) points++
            }
            if (points > 0) rows.add(points)
        }
        return rows.sum() >= LabyrinthLayout.TOPIC_ARROW_MIN && rows.last() > rows.first()
    }

    override fun campTopic(img: Img): Pair<Int, Int>? {
        val l = layout(img)
        return LabyrinthLayout.CAMP_TOPICS.map { l.point(it) }
            .firstOrNull { upArrows(img, it) == LabyrinthLayout.TOPIC_ARROW_X.size }
    }

    override fun skipPoint(img: Img): Pair<Int, Int>? = brightPoint(img, "skip_btn", LabyrinthLayout.SCREEN_THRESHOLD)

    override fun skipTutorialPoint(img: Img): Pair<Int, Int>? =
        brightPoint(img, "skip_tutorial", LabyrinthLayout.SCREEN_THRESHOLD)

    override fun tapClosePoint(img: Img): Pair<Int, Int>? {
        val m = mark(img, "tap_close")
        if (m.score < LabyrinthLayout.SCREEN_THRESHOLD) return null
        val h = assets["tap_close"].height
        return Pair(m.x, m.y - h / 2 + h / 3)
    }

    override fun retryFree(img: Img): Boolean = match(img, "retry_free")

    override fun retryPopFree(img: Img): Boolean = match(img, "retry_pop_free")

    override fun retryScores(img: Img): String = listOf("retry_free", "retry_pop_free").joinToString(" ") {
        String.format(Locale.ROOT, "%s=%.2f", it, mark(img, it).score)
    } + " limit=${LabyrinthLayout.SCREEN_THRESHOLD}"

    override fun leaveOk(img: Img): Boolean = match(img, "defeat_failed") && brightMatch(img, "leave_btn")

    override fun teamPower(img: Img): ShortArray =
        layout(img).region(LabyrinthLayout.TEAM_POWER_REGION).let { shorts(Gray.bgr2grayRect(img, it.x0, it.y0, it.x1, it.y1)) }

    override fun smallGray(img: Img): ShortArray =
        if (img.width < SMALL_W || img.height < SMALL_H) ShortArray(0)
        else shorts(Resize.areaU8(Gray.bgr2gray(img), SMALL_W, SMALL_H))

    private fun shorts(grey: Img): ShortArray = ShortArray(grey.data.size) { (grey.data[it].toInt() and 0xFF).toShort() }

    override fun meanAbsDiff(a: ShortArray, b: ShortArray): Double = ImgOps.meanAbsDiff(a, b)

    override fun places(img: Img): List<LabyrinthPlace> {
        val l = layout(img)
        val bar = topbarMatch(img)
        val (barX, barY) = l.point(LabyrinthLayout.TOPBAR_AT)
        return LabyrinthLayout.MARK_CENTERS.map { (name, at) ->
            val m = mark(img, name)
            val (x, y) = l.point(at)
            LabyrinthPlace(name, m.score, m.x - x, m.y - y)
        } + LabyrinthPlace("topbar", bar.score, bar.x - barX, bar.y - barY)
    }

    companion object {
        private const val SMALL_W = 240
        private const val SMALL_H = 135

        private const val COMPASS_PREFIX = "cmp_"

        private fun compassName(dir: LabyrinthDir): String = COMPASS_PREFIX + dir.name.lowercase()

        fun floorOf(name: String): Double = when {
            name.startsWith(COMPASS_PREFIX) -> LabyrinthLayout.COMPASS_THRESHOLD
            name == "map_area2_label" -> LabyrinthLayout.MAP_LABEL_MATCH
            name == "npc_bubble" -> LabyrinthLayout.NPC_BUBBLE_MATCH
            else -> LabyrinthLayout.SCREEN_THRESHOLD
        }

        private fun whiteMask(img: Img, area: Rect): Img {
            val x0 = area.x0.coerceIn(0, img.width)
            val x1 = area.x1.coerceIn(x0, img.width)
            val y0 = area.y0.coerceIn(0, img.height)
            val y1 = area.y1.coerceIn(y0, img.height)
            val w = x1 - x0
            val out = ByteArray(w * (y1 - y0))
            for (y in y0 until y1) for (x in x0 until x1) {
                val dark = min(img.get(x, y, 0), min(img.get(x, y, 1), img.get(x, y, 2)))
                if (dark > LabyrinthLayout.TOPBAR_WHITE) out[(y - y0) * w + x - x0] = 1
            }
            return Img(w, y1 - y0, 1, out)
        }
    }
}
