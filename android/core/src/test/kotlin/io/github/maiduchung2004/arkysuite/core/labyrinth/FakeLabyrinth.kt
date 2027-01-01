package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.bot.BotIO
import io.github.maiduchung2004.arkysuite.core.bot.BotLog
import io.github.maiduchung2004.arkysuite.core.bot.DiagSink
import io.github.maiduchung2004.arkysuite.core.bot.FakeClock
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.bot.Tapper
import io.github.maiduchung2004.arkysuite.core.bot.TouchWatch
import io.github.maiduchung2004.arkysuite.core.geometry.FrameMode
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.Anchor
import io.github.maiduchung2004.arkysuite.core.vision.Rect
import kotlin.math.abs
import kotlin.math.max

data class Scene(
    val screen: LabyrinthScreen?,
    val compass: Set<LabyrinthDir> = emptySet(),
    val bubble: Pair<Int, Int>? = null,
    val portal: Pair<Int, Int>? = null,
    val morale: Int? = null,
    val kind: LabyrinthPopup? = null,
    val confirm: Boolean = false,
    val free: Boolean = false,
    val names: Boolean = true,
    val team: Int = 100,
    val heroes: List<Pair<Int, Int>> = emptyList(),
    val goodTopic: Boolean = false,
    val after: Scene? = null,
    val fading: Boolean = false,
    val moving: Boolean = false,
    val auto: Boolean = false,
    val battleAuto: Boolean = false,
    val battleAutoLooksOff: Boolean = false,
    val leave: Boolean = true,
    val topbar: Boolean = true,
    val shift: Pair<Int, Int> = Pair(0, 0),
    val dead: Boolean = false,
    val number: Int = 0,
)

data class SentTap(
    val x: Double, val y: Double, val scene: Scene, val at: Long, val holdMs: Long, val picture: Scene, val pictureAt: Long,
)

enum class TapFate(val result: TapResult, val lands: Boolean) {
    LANDS(TapResult.COMPLETED, true),
    IGNORED(TapResult.COMPLETED, false),
    CANCELLED_LANDS(TapResult.CANCELLED, true),
    CANCELLED_IGNORED(TapResult.CANCELLED, false),
    REFUSED(TapResult.NOT_SENT, false),
}

class FakeLabyrinth(start: LabyrinthScreen? = LabyrinthScreen.AREA_SELECT, val baseW: Int = LabyrinthLayout.PC_W) {
    val clock = FakeClock()
    val startedAt = clock.t
    val layout: LabyrinthLayout = LabyrinthLayout.forWidth(baseW)

    val taps = ArrayList<SentTap>()
    val refused = ArrayList<SentTap>()
    val forbidden = ArrayList<String>()
    val logs = ArrayList<LogEvent>()
    val diagTags = ArrayList<String>()
    val grabs = ArrayList<Long>()
    val battleAutoSeenOff = ArrayList<Long>()

    var sets: List<Set<LabyrinthDir>> = LabyrinthRoute.TIREL_AREA1.map { it.ways }
    var tutorial = false
    var assignFor: Long? = null
    var heroListFor = 0L
    var entry: List<Pair<Long, Scene>>? = null
    var losses = ArrayDeque<String>()
    var aitherBubble = true
    var bubbleStays = false
    var freeVanishes = false
    var questionFreeVanishes = false
    var questionFree = true
    var confirmIgnored = 0
    var afterConfirm: List<Pair<Long, Scene>>? = null
    var startPin = true
    var pinIgnored = false
    var waypointConfirm = true
    var campOpens = true
    var topicsGood: (Int) -> Boolean = { true }
    var storyAfter: Set<Int> = emptySet()
    var gapBeforeBoss = 0L
    var frozen: Set<LabyrinthScreen> = emptySet()
    var change: ((Scene, Long) -> Scene)? = null
    var afterStart: List<Pair<Long, Scene>>? = null

    var awayFrom = Long.MAX_VALUE
    var awayUntil = Long.MAX_VALUE
    var awayPackage = "com.android.launcher"
    var pausesWhileAway = false
    var awayScene: Scene? = null
    var touchFrom = Long.MAX_VALUE
    var touchUntil = Long.MAX_VALUE
    var panel: IntRect? = null
    var staleGate = false
    var tapResults = ArrayDeque<TapResult>()
    var tapFate: ((SentTap) -> TapFate)? = null
    var onTap: ((SentTap) -> Unit)? = null
    var onSleep: (() -> Unit)? = null
    var onGrab: (() -> Unit)? = null
    var onTouchLook: (() -> Unit)? = null
    var nextCover: (() -> Pair<Long, Scene>?)? = null
    var nextScene: (() -> Pair<Long, Scene>)? = null

    var auto = false
    var battleAuto = false
    var iconTurn = 450L
    var iconSteps: (Int) -> Int = { it % 2 }
    var iconStill: (Int) -> Int = { 0 }
    var turningIconAt: ((Long) -> ShortArray)? = null
    var step = 0
        private set
    var freeRetries = 0
        private set
    var leaves = 0
        private set
    private var leaving = false
    private var frames = 0
    private var hero = 0
    private var shownAt = clock.t
    private var queue = ArrayDeque<Pair<Long, Scene>>()
    private var cover: Scene? = null
    private var coverFrom = 0L
    private var coverUntil = 0L
    private var picture = Scene(start)
    private var pictureAt = 0L
    private var pausedFor = Long.MAX_VALUE
    var scene: Scene = when (start) {
        LabyrinthScreen.EXPLORE -> junction()
        else -> Scene(start)
    }
        private set

    val elapsed: Long get() = clock.t - startedAt
    private var sleptAway = 0L

    fun show(scene: Scene, vararg next: Pair<Long, Scene>) = play(listOf(0L to scene) + next)

    fun answerLate(shown: Scene, ms: Long) = play(listOf(0L to shown, ms to scene) + queue)

    private fun play(scenes: List<Pair<Long, Scene>>) {
        queue = ArrayDeque(scenes)
        scene = queue.removeFirst().second
        shownAt = clock.t
    }

    fun junction(): Scene {
        if (step >= sets.size) return portalRoom(30)
        val bubble = if (step == 2 && aitherBubble) center(AITHER) else null
        return Scene(LabyrinthScreen.EXPLORE, sets[step], bubble = bubble, morale = 40)
    }

    fun portalRoom(morale: Int) = Scene(
        LabyrinthScreen.EXPLORE, setOf(LabyrinthDir.N, LabyrinthDir.S), portal = center(PORTAL), morale = morale,
    )

    fun center(p: Pair<Int, Int>) = Pair(p.first + layout.dxC, p.second)

    private fun right(p: Pair<Int, Int>) = Pair(p.first + layout.dxR, p.second)

    fun inside(tap: SentTap, zone: LabyrinthZone): Boolean {
        val r = layout.region(zone)
        return tap.x >= r.x0 && tap.x <= r.x1 && tap.y >= r.y0 && tap.y <= r.y1
    }

    fun tapsOn(screen: LabyrinthScreen) = taps.filter { it.scene.screen == screen }

    fun compassTap(tap: SentTap): LabyrinthDir? =
        if (tap.scene.screen != LabyrinthScreen.EXPLORE) null
        else LabyrinthLayout.COMPASS.entries.firstOrNull { (_, p) ->
            abs(tap.x - p.first - layout.dxC) <= LabyrinthLayout.COMPASS_HALF && abs(tap.y - p.second) <= LabyrinthLayout.COMPASS_HALF
        }?.key

    fun count(key: String) = logs.count { it.key == key }

    fun traces(text: String) = logs.count { it.level == Level.TRACE && text in it.args.first() }

    private fun guard() {
        if (elapsed - sleptAway > LIMIT) throw AssertionError("the run is still going after an hour in the game, on ${scene.screen}")
    }

    private class Frame(baseW: Int, val scene: Scene) : Img(baseW, 1, 1, ByteArray(baseW))

    private fun uncover() {
        cover = null
        shownAt += clock.t - coverFrom
    }

    private fun updateCover() {
        if (cover != null && clock.t >= coverUntil) uncover()
        if (cover != null) return
        val (ms, over) = nextCover?.invoke() ?: return
        cover = over
        coverFrom = clock.t
        coverUntil = clock.t + ms
    }

    private fun frame(): Img {
        clock.t += GRAB_MS
        onGrab?.invoke()
        guard()
        grabs.add(clock.t)
        if (pausesWhileAway && clock.t >= awayUntil && pausedFor != awayFrom) {
            pausedFor = awayFrom
            shownAt += awayUntil - max(awayFrom, shownAt)
        }
        updateCover()
        val drifting = nextScene
        if (drifting != null && queue.isEmpty()) queue.add(drifting())
        if (cover == null) queue.firstOrNull()?.let { (delay, next) ->
            if (clock.t - shownAt >= delay) {
                queue.removeFirst()
                scene = next
                shownAt = clock.t
            }
        }
        frames++
        val shown = lastShown().copy(number = frames)
        if (scene.screen == LabyrinthScreen.DEFEAT && freeVanishes) scene = scene.copy(free = false)
        if (scene.screen == LabyrinthScreen.RETRY_POPUP && questionFreeVanishes) scene = scene.copy(free = false)
        picture = awayScene?.takeIf { !onTop() } ?: change?.invoke(shown, clock.t - shownAt) ?: shown
        pictureAt = clock.t
        return Frame(baseW, picture)
    }

    private fun land(tap: SentTap) {
        if (nextScene != null || tap.scene.dead) return
        if (cover == null) return tap(tap)
        if (tap.scene.screen == null) forbidden.add("tap on an unknown screen")
        if (tap.scene.screen == LabyrinthScreen.TAP_CLOSE) uncover()
    }

    private fun tap(tap: SentTap) {
        val s = tap.scene.screen
        if (tap.scene.fading) {
            forbidden.add("tap on a screen fading out: ${s?.id}")
            return
        }
        if (s in frozen) return
        when (s) {
            LabyrinthScreen.AREA_SELECT -> if (inside(tap, SELECT_TEAM_BOX)) show(Scene(LabyrinthScreen.TEAM))
            LabyrinthScreen.TEAM -> tapStart(tap)
            LabyrinthScreen.AUTO_ASSIGN -> forbidden.add("tap on Auto Assign")
            LabyrinthScreen.TUTORIAL -> if (inside(tap, SKIP_TUTORIAL_BOX)) show(tap.scene.after ?: Scene(LabyrinthScreen.STORY_SKIP))
            LabyrinthScreen.STORY_SKIP -> if (inside(tap, STORY_CONFIRM_BOX)) show(tap.scene.after ?: junction())
            LabyrinthScreen.SKIP ->
                if (tap.x > 860 + layout.dxR && tap.y < 60) show(Scene(LabyrinthScreen.STORY_SKIP, after = tap.scene.after))
            LabyrinthScreen.POPUP -> tapPopup(tap)
            LabyrinthScreen.EXPLORE -> tapMaze(tap)
            LabyrinthScreen.BATTLE -> if (inside(tap, AUTO_BOX)) {
                if (battleAuto) forbidden.add("battle Auto tapped off")
                battleAuto = !battleAuto
            }
            LabyrinthScreen.DEFEAT -> tapDefeat(tap)
            LabyrinthScreen.RETRY_POPUP -> tapQuestion(tap)
            LabyrinthScreen.MAP -> tapMap(tap)
            LabyrinthScreen.CLEAR -> show(Scene(LabyrinthScreen.MVP))
            LabyrinthScreen.MVP ->
                if (inside(tap, MVP_CONFIRM_BOX)) show(Scene(null), 1_000L to Scene(LabyrinthScreen.AREA_SELECT))
            LabyrinthScreen.CAMP_SCENE -> tapCamp(tap)
            LabyrinthScreen.CAMP_TOPIC -> tapTopic(tap)
            LabyrinthScreen.CAMP_DIALOG -> show(tap.scene.after ?: Scene(LabyrinthScreen.TAP_CLOSE))
            LabyrinthScreen.TAP_CLOSE -> show(junction())
            LabyrinthScreen.CONNECTION -> tap.scene.after?.let { show(it) }
            null -> forbidden.add("tap on an unknown screen")
        }
    }

    private fun tapStart(tap: SentTap) {
        if (!inside(tap, START_BOX)) return
        val assign = assignFor
        val after = afterStart
        if (assign != null) {
            assignFor = null
            val team = Scene(LabyrinthScreen.TEAM)
            if (heroListFor > 0) {
                show(Scene(LabyrinthScreen.AUTO_ASSIGN), assign to Scene(null), heroListFor to team)
            } else {
                show(Scene(LabyrinthScreen.AUTO_ASSIGN), assign to team)
            }
        } else if (after != null) {
            play(after)
        } else {
            val first = entry ?: listOf(1_000L to if (tutorial) Scene(LabyrinthScreen.TUTORIAL) else junction())
            play(listOf(0L to Scene(null)) + first)
        }
    }

    private fun tapPopup(tap: SentTap) {
        val confirm = inside(tap, POPUP_CONFIRM_BOX)
        val cancel = inside(tap, POPUP_CANCEL_BOX)
        when (tap.scene.kind) {
            LabyrinthPopup.PORTAL -> if (confirm) show(Scene(LabyrinthScreen.CLEAR)) else if (cancel) show(junction())
            LabyrinthPopup.WAYPOINT -> {
                if (cancel) show(Scene(LabyrinthScreen.MAP))
                if (!confirm) return
                if (!tap.scene.confirm) forbidden.add("Waypoint confirmed without Confirm")
                show(tap.scene.copy(confirm = false, fading = true), 600L to Scene(null), 400L to portalRoom(27))
            }
            LabyrinthPopup.CAMPING ->
                if (confirm) show(Scene(LabyrinthScreen.CAMP_SCENE, heroes = HEROES.map(::center))) else if (cancel) show(junction())
            else -> forbidden.add("tap on an unknown popup")
        }
    }

    private fun tapMaze(tap: SentTap) {
        val now = tap.scene
        if (inside(tap, AUTO_BOX)) {
            auto = !auto
            return
        }
        if (inside(tap, TENT_BOX)) {
            if (campOpens) show(Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.CAMPING))
            return
        }
        if (leaving && inside(tap, MINIMAP_BOX)) {
            show(Scene(LabyrinthScreen.MAP))
            return
        }
        val dir = compassTap(tap)
        if (dir != null && dir in now.compass) return walk(dir)
        val bubble = now.bubble
        if (bubble != null && abs(tap.x - bubble.first - 40) <= 20 && tap.y - bubble.second in 40.0..90.0) {
            if (!bubbleStays) show(Scene(LabyrinthScreen.SKIP, after = scene.copy(bubble = null)))
            return
        }
        val portal = now.portal
        if (portal != null && abs(tap.x - portal.first) <= 40 && tap.y - portal.second in 40.0..140.0) {
            show(Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.PORTAL))
            return
        }
        forbidden.add("tap on nothing in the maze (${tap.x}, ${tap.y})")
    }

    private fun walk(dir: LabyrinthDir) {
        if (step >= sets.size) {
            forbidden.add("direction tapped in the portal room")
            return
        }
        if (dir != LabyrinthRoute.TIREL_AREA1[step].go) forbidden.add("wrong direction $dir at step ${step + 1}")
        val from = step++
        val walking = Scene(LabyrinthScreen.EXPLORE, morale = 40)
        val fight = Scene(LabyrinthScreen.BATTLE)
        battleAuto = false
        if (losses.isNotEmpty() && step == 2) {
            show(walking, WALK to fight, BATTLE to defeat())
        } else if (step == sets.size) {
            val story = Scene(LabyrinthScreen.SKIP, after = junction())
            if (gapBeforeBoss > 0) show(Scene(null), gapBeforeBoss to fight, BATTLE to story)
            else show(walking, WALK to fight, BATTLE to story)
        } else if (from in storyAfter) {
            show(Scene(LabyrinthScreen.SKIP, after = junction()))
        } else {
            show(walking, WALK to junction())
        }
    }

    private fun defeat() = Scene(LabyrinthScreen.DEFEAT, free = losses.removeFirst() == FREE)

    private fun tapDefeat(tap: SentTap) {
        if (inside(tap, LabyrinthLayout.RETRY_BOX)) {
            if (!tap.scene.free) forbidden.add("paid Retry")
            show(Scene(LabyrinthScreen.RETRY_POPUP, free = tap.scene.free && questionFree))
        } else if (inside(tap, LEAVE_BOX)) {
            leaving = true
            leaves++
            show(Scene(null), 1_000L to Scene(LabyrinthScreen.AREA_SELECT))
        } else {
            forbidden.add("tap beside Retry and Leave")
        }
    }

    private fun tapQuestion(tap: SentTap) {
        if (inside(tap, RETRY_POP_CANCEL_BOX)) return show(Scene(LabyrinthScreen.DEFEAT))
        if (!inside(tap, RETRY_POP_CONFIRM_BOX)) return
        if (!tap.scene.free) {
            forbidden.add("Confirm without Free")
            return
        }
        if (confirmIgnored > 0) {
            confirmIgnored--
            return
        }
        leaving = true
        freeRetries++
        battleAuto = false
        val back = afterConfirm
        if (back != null) play(back)
        else if (losses.isNotEmpty()) show(Scene(LabyrinthScreen.BATTLE), BATTLE to defeat())
        else show(lostRoom())
    }

    fun lostRoom() = Scene(LabyrinthScreen.EXPLORE, sets[1], morale = 30)

    private fun tapMap(tap: SentTap) {
        val pin = center(PIN)
        if (abs(tap.x - pin.first) <= 16 && abs(tap.y - pin.second) <= 20) {
            if (!startPin) forbidden.add("tap on a hidden pin")
            if (!pinIgnored) show(Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.WAYPOINT, confirm = waypointConfirm))
        } else if (inside(tap, MAP_CLOSE_BOX)) {
            show(lostRoom())
        }
    }

    private fun tapCamp(tap: SentTap) {
        if (inside(tap, CAMP_BACK_BOX)) return show(junction())
        val at = tap.scene.heroes.indexOfFirst { abs(tap.x - it.first) <= 20 && tap.y - it.second in 20.0..70.0 }
        if (at < 0) {
            forbidden.add("tap beside the camp heroes")
            return
        }
        hero = at
        show(Scene(LabyrinthScreen.CAMP_TOPIC, goodTopic = topicsGood(at)))
    }

    private fun tapTopic(tap: SentTap) {
        if (inside(tap, TOPIC_BACK_BOX)) return show(Scene(LabyrinthScreen.CAMP_SCENE, heroes = HEROES.map(::center)))
        if (!tap.scene.goodTopic) forbidden.add("tap on a topic that is not good (hero $hero)")
        val last = Scene(LabyrinthScreen.CAMP_DIALOG)
        show(Scene(LabyrinthScreen.CAMP_DIALOG, after = last))
    }

    val vision = object : LabyrinthVision {
        /** A picture from outside this fake is an unknown one. */
        private fun Img.scene() = (this as? Frame)?.scene ?: Scene(null)
        private fun moved(img: Img, at: Pair<Int, Int>) = img.scene().shift.let { Pair(at.first + it.first, at.second + it.second) }

        override fun screen(img: Img) = img.scene().screen
        override fun gameVisible(img: Img) = img.scene().screen in LabyrinthScreen.SURE_SCREENS
        override fun isConnectionError(img: Img) = img.scene().screen == LabyrinthScreen.CONNECTION
        override fun namesConfirmed(img: Img, screen: LabyrinthScreen) = img.scene().screen == screen && img.scene().names
        override fun nameScores(img: Img, screen: LabyrinthScreen) =
            (if (img.scene().names) 0.97 else 0.31).let { LabyrinthNameScores(it, 0.2, it, 0.2) }

        override fun popup(img: Img) = img.scene().kind
        override fun waypointConfirm(img: Img) = img.scene().confirm && img.scene().kind == LabyrinthPopup.WAYPOINT
        override fun compass(img: Img) =
            img.scene().compass.associateWith { moved(img, center(LabyrinthLayout.COMPASS.getValue(it))) }

        override fun portalLabel(img: Img) = img.scene().portal
        override fun npcBubble(img: Img) = img.scene().bubble
        override fun morale(img: Img) = img.scene().morale
        override fun topbarOk(img: Img) = img.scene().screen == LabyrinthScreen.EXPLORE && img.scene().topbar
        override fun autoIcon(img: Img): ShortArray {
            val turning = img.scene().auto && img.scene().screen == LabyrinthScreen.EXPLORE
            if (turning) turningIconAt?.let { return it(pictureAt) }
            return (if (turning) iconSteps else iconStill)(img.scene().number).toShort().let { step -> ShortArray(16) { step } }
        }

        override fun battleAutoOffPoint(img: Img): Pair<Int, Int>? {
            if (img.scene().screen != LabyrinthScreen.BATTLE || !img.scene().battleAutoLooksOff) return null
            battleAutoSeenOff.add(clock.t)
            return moved(img, right(Pair(845, 25)))
        }

        override fun startPin(img: Img) =
            if (img.scene().screen == LabyrinthScreen.MAP && startPin) moved(img, center(PIN)) else null

        override fun campBubbles(img: Img) = img.scene().heroes
        override fun campTopic(img: Img) =
            if (img.scene().goodTopic) layout.point(LabyrinthLayout.CAMP_TOPICS.last()) else null

        override fun skipPoint(img: Img) =
            if (img.scene().screen == LabyrinthScreen.SKIP) moved(img, right(Pair(915, 29))) else null

        override fun skipTutorialPoint(img: Img) =
            if (img.scene().screen == LabyrinthScreen.TUTORIAL) moved(img, right(Pair(871, 25))) else null

        override fun tapClosePoint(img: Img) =
            if (img.scene().screen == LabyrinthScreen.TAP_CLOSE) moved(img, center(Pair(479, 430))) else null

        override fun retryFree(img: Img) = img.scene().screen == LabyrinthScreen.DEFEAT && img.scene().free
        override fun retryPopFree(img: Img) = img.scene().screen == LabyrinthScreen.RETRY_POPUP && img.scene().free
        override fun leaveOk(img: Img) = img.scene().screen == LabyrinthScreen.DEFEAT && img.scene().leave
        override fun teamPower(img: Img) = ShortArray(16) { img.scene().team.toShort() }
        override fun smallGray(img: Img) =
            ShortArray(16) { if (img.scene().moving) (img.scene().number % 2 * 200).toShort() else 10 }

        override fun meanAbsDiff(a: ShortArray, b: ShortArray) = a.indices.sumOf { abs(a[it] - b[it]) } / a.size.toDouble()
        override fun places(img: Img) = listOf(
            LabyrinthPlace("hud_potion", 0.95, 0, 0), LabyrinthPlace("area_select_team", 0.96, 1, 0),
            LabyrinthPlace("team_start", 0.97, 0, 1), LabyrinthPlace("topbar", 0.98, 1, 1),
        )
    }

    private fun onTop(): Boolean = clock.t < awayFrom || clock.t >= awayUntil

    val io = BotIO(
        frames = object : FrameSource {
            override val geometry = Geometry(
                captureW = baseW, captureH = LabyrinthLayout.PC_H, captureScale = 1.0,
                content = IntRect(0, 0, baseW, LabyrinthLayout.PC_H),
                mode = if (baseW == LabyrinthLayout.PC_W) FrameMode.FULL_16_9 else FrameMode.WIDE,
                baseW = baseW, baseH = LabyrinthLayout.PC_H,
            )
            override val panelRect: IntRect? get() = panel
            override fun grab(): Img = frame()
        },
        tapper = object : Tapper {
            override fun tap(x: Float, y: Float, durationMs: Long): TapResult {
                if (!onTop()) forbidden.add("tap while the game is not in front")
                if (fingerDown()) forbidden.add("tap while the finger is on the screen")
                val sent = SentTap(x.toDouble(), y.toDouble(), lastShown(), clock.t, durationMs, picture, pictureAt)
                val fate = tapFate?.invoke(sent) ?: TapFate.LANDS
                val result = tapResults.removeFirstOrNull() ?: fate.result
                if (result == TapResult.NOT_SENT) {
                    refused.add(sent)
                    return result
                }
                clock.t += durationMs
                taps.add(sent)
                if (fate.lands) land(sent)
                onTap?.invoke(sent)
                return result
            }

            override fun drag(x: Float, y0: Float, y1: Float, durationMs: Long): TapResult =
                throw AssertionError("a drag is never used in the labyrinth")
        },
        gate = object : ForegroundGate {
            override fun gameOnTop(): Boolean = onTop()
            override fun topPackage(): String = if (onTop()) "com.stove.epic7.google" else awayPackage
            override fun staleToken(): Long? = if (staleGate) awayFrom else null
            override fun confirmGame(token: Long): Boolean {
                awayUntil = clock.t
                return staleGate
            }
        },
        touch = object : TouchWatch {
            override fun active(): Boolean = fingerDown()
            override fun lastUserTouchMs(): Long? {
                onTouchLook?.invoke()
                return if (clock.t < touchFrom) null else minOf(clock.t, touchUntil)
            }
        },
        clock = clock,
        sleeper = object : Sleeper {
            override fun sleep(ms: Long) {
                if (!onTop()) sleptAway += ms
                clock.t += ms
                guard()
                onSleep?.invoke()
            }
        },
        log = object : BotLog {
            override fun log(e: LogEvent) {
                logs.add(e)
            }
        },
        diag = object : DiagSink {
            override fun remember(img: Img) {}

            override fun save(img: Img?, tag: String): String {
                diagTags.add(tag)
                return "diag/$tag.jpg"
            }

            override fun dumpRecent(tag: String) {
                diagTags.add("dump:$tag")
            }
        },
    )

    private fun lastShown(): Scene = (cover ?: scene).copy(
        auto = auto, battleAuto = battleAuto, battleAutoLooksOff = !battleAuto || elapsed % iconTurn < iconTurn * 4 / 9,
    )

    private fun fingerDown(): Boolean = clock.t in touchFrom..touchUntil

    companion object {
        const val FREE = "free"
        const val PAID = "paid"
        const val WALK = 1_000L
        const val BATTLE = 3_000L
        const val GRAB_MS = 20L
        const val LIMIT = 3_600_000L

        val AITHER = Pair(435, 205)
        val PORTAL = Pair(478, 198)
        val PIN = Pair(321, 260)
        val HEROES = listOf(Pair(230, 220), Pair(380, 200), Pair(560, 200), Pair(700, 230))

        private fun box(x0: Int, y0: Int, x1: Int, y1: Int, anchor: Anchor) = LabyrinthZone(Rect(x0, y0, x1, y1), anchor)

        val LEAVE_BOX = box(20, 473, 144, 520, Anchor.LEFT)
        val RETRY_POP_CONFIRM_BOX = box(442, 370, 640, 416, Anchor.CENTER)
        val RETRY_POP_CANCEL_BOX = box(318, 370, 436, 416, Anchor.CENTER)
        val POPUP_CONFIRM_BOX = box(487, 350, 635, 393, Anchor.CENTER)
        val POPUP_CANCEL_BOX = box(326, 350, 474, 393, Anchor.CENTER)
        val STORY_CONFIRM_BOX = box(487, 322, 635, 367, Anchor.CENTER)
        val SELECT_TEAM_BOX = box(700, 472, 940, 520, Anchor.RIGHT)
        val START_BOX = box(694, 472, 940, 520, Anchor.RIGHT)
        val MVP_CONFIRM_BOX = box(813, 472, 940, 518, Anchor.RIGHT)
        val SKIP_TUTORIAL_BOX = box(812, 8, 952, 42, Anchor.RIGHT)
        val AUTO_BOX = box(825, 5, 865, 45, Anchor.RIGHT)
        val MINIMAP_BOX = box(0, 0, 165, 96, Anchor.LEFT)
        val TENT_BOX = box(95, 485, 135, 525, Anchor.LEFT)
        val MAP_CLOSE_BOX = box(700, 474, 938, 520, Anchor.RIGHT)
        val CAMP_BACK_BOX = box(35, 10, 80, 40, Anchor.LEFT)
        val TOPIC_BACK_BOX = box(35, 10, 80, 40, Anchor.LEFT)
    }
}
