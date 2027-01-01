package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.text.Level
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.random.Random

class LabyrinthFuzzTest {
    @get:Rule
    val timeout: Timeout = Timeout.seconds(240)

    private class Watch(val f: FakeLabyrinth, val settings: LabyrinthSettings) {
        val names = ArrayList<String>()
        val faults = ArrayList<String>()
        private val table = TapTable(f.baseW, settings)
        private var starts = 0
        private var startedTeam = 0
        private var startedAt = 0L
        private var reconnected = 0
        private var backAt = 0
        private var lastTapAt = 0L
        private val battleAuto get() = names.takeLastWhile { it == TapTable.BATTLE_AUTO }.size

        init {
            f.change = { shown, _ ->
                if (shown.screen == LabyrinthScreen.AUTO_ASSIGN) starts = 0
                shown
            }
            f.onTap = ::check
        }

        fun check(tap: SentTap) {
            val leaving = f.count("log_laby_retry") > 0
            val name = table.nameOf(tap, leaving)
            fun fault(what: String) = faults.add("$what: ${name ?: "?"} (${tap.x}, ${tap.y}) on ${tap.picture}")
            if (name == null) fault("not in the tap table")
            if (tap.pictureAt != tap.at) fault("picture ${tap.at - tap.pictureAt} ms old")
            if (tap.at - lastTapAt < 300) fault("only ${tap.at - lastTapAt} ms after the tap before")
            if (f.touchFrom <= tap.at && tap.at - f.touchUntil < 1_000) fault("finger seen ${tap.at - f.touchUntil} ms before")
            f.panel?.let { if (tap.x >= it.x && tap.x < it.x + it.w && tap.y >= it.y && tap.y < it.y + it.h) fault("under the panel") }
            if (name == TapTable.AUTO && tap.scene.screen == LabyrinthScreen.EXPLORE && tap.picture.auto != leaving) fault("Auto switched the wrong way")
            if (name == TapTable.START) {
                if (starts == 0) startedTeam = tap.picture.team
                else if (tap.picture.team != startedTeam || tap.at - startedAt < RunWaits.ANSWER_WAIT) fault("Start again")
                if (++starts > 3) fault("fourth Start")
                startedAt = tap.at
            }
            lastTapAt = tap.at
            names.add(name ?: "?")
            f.count("log_battle_reconnected").let {
                if (it != reconnected) backAt = names.size - 1
                reconnected = it
            }
            if (names.drop(backAt).count { it == TapTable.RETRY } > 3 || names.count { it == TapTable.RETRY_CONFIRM } > 3) fault("fourth Retry")
            if (f.count("log_laby_tent_unavailable") > 3) fault("fourth camp")
            if (battleAuto > 6) fault("seventh battle Auto")
        }
    }

    private class Run(val watch: Watch, val bot: LabyrinthBot, val reason: StopReason) {
        val f get() = watch.f
        val directions get() = watch.names.filter { it in TapTable.DIRECTIONS }
        val ending get() = Triple(reason, bot.stopArgs, directions)

        fun story(): String = f.logs.takeLast(40).joinToString("\n") { "${it.wallMs % 10_000_000} ${it.key} ${it.args}" }
    }

    private fun run(f: FakeLabyrinth, settings: LabyrinthSettings, seed: Int, hook: (LabyrinthBot) -> Unit = {}): Run {
        val watch = Watch(f, settings)
        val bot = LabyrinthBot(f.io, settings, vision = f.vision, random = Random(seed))
        hook(bot)
        val reason = try {
            bot.run()
        } catch (e: AssertionError) {
            throw AssertionError("seed $seed: ${e.message}\n" + f.logs.takeLast(30).joinToString("\n") { "${it.key} ${it.args}" }, e)
        }
        val run = Run(watch, bot, reason)
        assertEquals("seed $seed\n${run.story()}", emptyList<String>(), watch.faults)
        assertTrue("seed $seed ${run.bot.stopArgs}", reason != StopReason.UNEXPECTED)
        assertEquals("seed $seed", reason.key, f.logs.last { it.level != Level.TRACE }.key)
        return run
    }

    private fun Random.chance(percent: Double) = nextDouble() * 100 < percent

    private fun Random.settings() = LabyrinthSettings(
        camp = nextBoolean(), campMorale = listOf(-10, 29, 40, 50).random(this), battleMinutes = nextInt(1, 11),
        tapDelay = nextBoolean(), tapOffset = nextBoolean(),
    )

    private fun Random.panel(width: Int): IntRect {
        val zone = LabyrinthLayout.panelSafeZone(width)
        val w = nextInt(60, zone.width + 1)
        val h = nextInt(20, zone.height + 1)
        return IntRect(zone.x0 + nextInt(zone.width - w + 1), zone.y0 + nextInt(zone.height - h + 1), w, h)
    }

    private fun Random.panelAnywhere(width: Int): IntRect {
        val w = nextInt(60, 300)
        val h = nextInt(20, 200)
        return IntRect(nextInt(width - w + 1), nextInt(LabyrinthLayout.PC_H - h + 1), w, h)
    }

    private fun Random.touchesAndAbsences(f: FakeLabyrinth, touch: Double, away: Double) {
        if (chance(touch) && f.clock.t > f.touchUntil || chance(touch) && f.touchFrom == Long.MAX_VALUE) {
            f.touchFrom = f.clock.t
            f.touchUntil = f.clock.t + if (chance(3.0)) 15_000 else nextLong(50, 4_000)
        }
        if (chance(away) && (f.awayFrom == Long.MAX_VALUE || f.clock.t >= f.awayUntil)) {
            f.awayFrom = f.clock.t
            f.awayUntil = f.clock.t + nextLong(500, 900_000)
        }
    }

    private fun Random.fate(): TapFate = when (nextInt(100)) {
        in 0..5 -> TapFate.IGNORED
        in 6..8 -> TapFate.REFUSED
        in 9..11 -> TapFate.CANCELLED_LANDS
        in 12..13 -> TapFate.CANCELLED_IGNORED
        else -> TapFate.LANDS
    }

    private fun Random.cover(): Pair<Long, Scene>? = when {
        !chance(0.4) -> null
        nextBoolean() -> nextLong(50, 4_000) to Scene(null, moving = nextBoolean())
        nextInt(3) > 0 -> nextLong(50, 20_000) to Scene(LabyrinthScreen.CONNECTION)
        nextInt(4) == 0 -> nextLong(50, 14_000) to Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.OTHER)
        else -> 60_000L to Scene(LabyrinthScreen.TAP_CLOSE)
    }

    private fun world(seed: Int): FakeLabyrinth {
        val r = Random(seed)
        val start = listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM).random(r)
        return FakeLabyrinth(start, WIDTHS.random(r)).apply {
            repeat(r.nextInt(4)) { losses.add(if (r.nextInt(3) > 0) FakeLabyrinth.FREE else FakeLabyrinth.PAID) }
            tutorial = r.nextBoolean()
            if (r.chance(25.0)) assignFor = r.nextLong(1_000, 500_000)
            if (r.nextBoolean()) heroListFor = r.nextLong(1_000, 90_000)
            aitherBubble = !r.chance(20.0)
            bubbleStays = r.chance(20.0)
            storyAfter = (0..5).filter { r.chance(20.0) }.toSet()
            if (r.chance(20.0)) gapBeforeBoss = r.nextLong(500, 5_000)
            confirmIgnored = if (r.chance(20.0)) r.nextInt(1, 4) else 0
            pinIgnored = r.chance(10.0)
            startPin = !r.chance(5.0)
            questionFree = !r.chance(10.0)
            campOpens = !r.chance(20.0)
            val good = (0..3).filter { r.nextBoolean() }.toSet()
            topicsGood = { it in good }
            if (r.nextBoolean()) panel = r.panel(baseW)
            if (r.nextInt(3) > 0) {
                tapFate = { r.fate() }
                nextCover = { r.cover() }
                onSleep = { r.touchesAndAbsences(this, touch = 0.2, away = 0.02) }
                onGrab = { r.touchesAndAbsences(this, touch = 0.05, away = 0.005) }
            }
        }
    }

    @Test
    fun wholeRunsWithTapFailuresTouchesAndInterruptions() {
        val ends = HashMap<StopReason, Int>()
        for (seed in 1..WORLDS) {
            val r = Random(-seed)
            val f = world(seed)
            val run = run(f, r.settings(), seed)
            val told = "seed $seed ${run.reason} ${run.bot.stopArgs}\n${run.story()}"
            assertEquals(told, emptyList<String>(), f.forbidden.filterNot { "fading out" in it })
            val truth = Triple(f.step == 7, f.freeRetries, f.leaves)
            when (run.reason) {
                StopReason.LABY_DONE -> assertEquals(told, Triple(true, 0, 0), truth)
                StopReason.LABY_LOST_LEFT -> assertEquals(told, Triple(false, 1, 0), truth)
                StopReason.LABY_LOST_TWICE -> assertEquals(told, Triple(false, 1, 1), truth)
                StopReason.LABY_LOST_NO_RETRY -> assertEquals(told, Triple(false, 0, 1), truth)
                else -> {}
            }
            assertTrue(told, f.freeRetries <= 1)
            ends.merge(run.reason, 1, Int::plus)
        }
        println("labyrinth worlds: ${ends.entries.sortedByDescending { it.value }.joinToString { "${it.key} ${it.value}" }}")
        for (end in listOf(StopReason.LABY_DONE, StopReason.LABY_LOST_LEFT, StopReason.LABY_LOST_TWICE, StopReason.LABY_LOST_NO_RETRY)) {
            assertTrue("$end $ends", ends.getOrDefault(end, 0) >= WORLDS / 50)
        }
    }

    private fun Random.scene(f: FakeLabyrinth, rare: Double = 0.5): Scene {
        val near = Pair(nextInt(-20, 21), nextInt(-20, 21))
        val spot = { f.center(Pair(nextInt(170, 800), nextInt(160, 430))) }
        val screen = when {
            chance(rare) -> listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM, LabyrinthScreen.AUTO_ASSIGN).random(this)
            chance(45.0) -> LabyrinthScreen.EXPLORE
            chance(20.0) -> null
            chance(95.0) -> COMMON.random(this)
            else -> (LabyrinthScreen.entries - setOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM, LabyrinthScreen.AUTO_ASSIGN)).random(this)
        }
        val base = Scene(screen, shift = near, moving = nextBoolean(), names = !chance(20.0), team = listOf(100, 100, 95, 140).random(this))
        return when (screen) {
            LabyrinthScreen.EXPLORE -> base.copy(
                compass = when {
                    chance(3.0) -> LabyrinthDir.entries.filter { nextBoolean() }.toSet()
                    chance(20.0) -> emptySet()
                    else -> LabyrinthRoute.TIREL_AREA1.getOrNull(f.traces("/7 done"))?.ways ?: setOf(LabyrinthDir.N, LabyrinthDir.S)
                },
                bubble = if (chance(30.0)) spot() else null, portal = if (chance(15.0)) spot() else null,
                morale = if (chance(80.0)) nextInt(-50, 51) else null, topbar = !chance(20.0),
            )
            LabyrinthScreen.POPUP -> base.copy(
                kind = if (chance(1.0)) LabyrinthPopup.OTHER else (LabyrinthPopup.entries - LabyrinthPopup.OTHER).random(this), confirm = nextBoolean(),
            )
            LabyrinthScreen.DEFEAT -> base.copy(free = nextBoolean(), leave = !chance(20.0))
            LabyrinthScreen.RETRY_POPUP -> base.copy(free = nextBoolean())
            LabyrinthScreen.CAMP_SCENE -> base.copy(heroes = HEROES.filter { nextBoolean() }.map(f::center))
            LabyrinthScreen.CAMP_TOPIC -> base.copy(goodTopic = nextBoolean())
            else -> base
        }
    }

    @Test
    fun randomScenesNeverGetATapOutsideTheTable() {
        val ends = HashMap<StopReason, Int>()
        val tapped = HashMap<String, Int>()
        for (seed in 1..CHAOS) {
            val r = Random(seed)
            val f = FakeLabyrinth(listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM).random(r), WIDTHS.random(r))
            val path = if (r.nextBoolean()) wayToLeaving(f) else ArrayDeque()
            val until = f.clock.t + r.nextLong(5_000, 900_000)
            val slow = listOf(200L, 1_000L, 4_000L, 12_000L).random(r)
            f.nextScene = {
                when {
                    path.isNotEmpty() && f.scene.screen in TAPPED_ON_THE_WAY ->
                        0L to if (f.tapsOn(f.scene.screen!!).isEmpty()) f.scene else path.removeFirst()
                    path.isNotEmpty() -> 1_500L to path.removeFirst()
                    f.taps.isEmpty() && f.clock.t - f.startedAt < 3_000 -> 1_000L to f.scene
                    f.clock.t < until -> r.nextLong(0, slow) to r.scene(f)
                    else -> generateSequence { r.scene(f, rare = 15.0) }.first { !endless(it) }.let {
                        f.nextScene = { FakeLabyrinth.LIMIT to it }
                        0L to it
                    }
                }
            }
            f.panel = when (r.nextInt(3)) {
                0 -> null
                1 -> r.panel(f.baseW)
                else -> r.panelAnywhere(f.baseW)
            }
            f.tapFate = { r.fate() }
            f.onSleep = { r.touchesAndAbsences(f, touch = 0.2, away = 0.01) }
            f.onGrab = { r.touchesAndAbsences(f, touch = 0.05, away = 0.002) }
            val run = run(f, r.settings(), seed)
            for (name in run.watch.names) tapped.merge(name, 1, Int::plus)
            ends.merge(run.reason, 1, Int::plus)
        }
        println("labyrinth random scenes: ${tapped.values.sum()} taps, $tapped, ${ends.entries.sortedByDescending { it.value }.joinToString { "${it.key} ${it.value}" }}")
        for (name in TapTable.ALL) assertTrue("$name $tapped", tapped.getOrDefault(name, 0) >= RARELY)
    }

    private fun wayToLeaving(f: FakeLabyrinth) = ArrayDeque(
        listOf(Scene(LabyrinthScreen.TEAM)).filter { f.scene.screen != it.screen } + listOf(
            Scene(LabyrinthScreen.EXPLORE), Scene(LabyrinthScreen.DEFEAT, free = true), Scene(LabyrinthScreen.RETRY_POPUP, free = true), Scene(null),
        ),
    )

    private fun endless(s: Scene) = s.screen == LabyrinthScreen.CAMP_DIALOG || s.screen == LabyrinthScreen.CAMP_SCENE && s.heroes.isNotEmpty()

    private fun everyScene(f: FakeLabyrinth): List<Scene> {
        val flags = listOf(false, true)
        val spot = f.center(Pair(400, 200))
        val mazes = (LabyrinthRoute.TIREL_AREA1.map { it.ways }.distinct() + listOf(emptySet(), setOf(LabyrinthDir.N, LabyrinthDir.S))).flatMap { ways ->
            flags.flatMap { talk ->
                flags.flatMap { portal ->
                    flags.map { bar ->
                        Scene(
                            LabyrinthScreen.EXPLORE, ways, bubble = spot.takeIf { talk }, portal = spot.takeIf { portal },
                            morale = 30, topbar = bar,
                        )
                    }
                }
            }
        }
        val popups = LabyrinthPopup.entries.flatMap { kind -> flags.map { Scene(LabyrinthScreen.POPUP, kind = kind, confirm = it) } }
        val defeats = flags.flatMap { free -> flags.map { Scene(LabyrinthScreen.DEFEAT, free = free, leave = it) } }
        val others = LabyrinthScreen.entries.flatMap { s -> flags.map { Scene(s, free = it, goodTopic = it, names = it, battleAuto = it) } }
        val unknown = flags.map { Scene(null, moving = it) }
        return (mazes + popups + defeats + others + unknown).map { it.copy(dead = true) }.filterNot(::endless)
    }

    private fun lastScreens(scene: Scene, settings: LabyrinthSettings): Map<String, Run> {
        fun play(start: LabyrinthScreen, set: FakeLabyrinth.() -> Unit) = run(FakeLabyrinth(start).apply(set), settings, 1)
        val walking = Scene(LabyrinthScreen.EXPLORE, morale = 40)
        val fight = Scene(LabyrinthScreen.BATTLE)
        return mapOf(
            "first picture" to play(LabyrinthScreen.AREA_SELECT) { show(scene) },
            "right after Start" to play(LabyrinthScreen.TEAM) { afterStart = listOf(0L to scene) },
            "in the maze" to play(LabyrinthScreen.TEAM) { entry = listOf(1_000L to walking, 3_000L to scene) },
            "in a battle" to play(LabyrinthScreen.TEAM) { entry = listOf(1_000L to fight, 3_000L to scene) },
            "route finished" to play(LabyrinthScreen.TEAM) { onSleep = { if (step == 7 && !this.scene.dead) show(scene) } },
            "leaving" to play(LabyrinthScreen.TEAM) {
                losses.add(FakeLabyrinth.FREE)
                afterConfirm = listOf(0L to lostRoom(), 1_500L to scene)
            },
        )
    }

    @Test
    fun everyScreenThatStaysAndIgnoresTapsEndsTheRun() {
        for (settings in listOf(LabyrinthSettings(camp = false), LabyrinthSettings(campMorale = 35))) {
            for (scene in everyScene(FakeLabyrinth())) {
                for ((where, run) in lastScreens(scene, settings)) {
                    val told = "$where: $scene -> ${run.reason} ${run.bot.stopArgs}"
                    assertTrue(told, run.reason.isError || scene.screen == LabyrinthScreen.AREA_SELECT || scene.screen == LabyrinthScreen.TEAM)
                    assertTrue(told, run.f.elapsed < 700_000)
                }
            }
        }
    }

    private fun scenarios(): Map<String, () -> Pair<FakeLabyrinth, LabyrinthSettings>> {
        val plain = LabyrinthSettings(camp = false)
        fun entering(vararg scenes: Pair<Long, Scene>, set: FakeLabyrinth.() -> Unit = {}) = FakeLabyrinth(LabyrinthScreen.TEAM).apply {
            entry = scenes.toList() + (0L to junction())
            set()
        }
        val walking = Scene(LabyrinthScreen.EXPLORE, morale = 40)
        val unknown = Scene(null)
        val battle = Scene(LabyrinthScreen.BATTLE)
        return mapOf(
            "whole route" to { FakeLabyrinth().apply { tutorial = true } to plain },
            "camp" to { FakeLabyrinth().apply { topicsGood = { it == 2 } } to LabyrinthSettings(campMorale = 40) },
            "free Retry" to { FakeLabyrinth(LabyrinthScreen.TEAM).apply { losses.add(FakeLabyrinth.FREE) } to plain },
            "lost twice" to { FakeLabyrinth(LabyrinthScreen.TEAM).apply { losses.addAll(listOf(FakeLabyrinth.FREE, FakeLabyrinth.PAID)) } to plain },
            "slow loading" to { entering(12_000L to walking) to plain },
            "team set late" to { FakeLabyrinth(LabyrinthScreen.TEAM).apply { assignFor = 590_000L } to plain },
            "hero lists" to {
                FakeLabyrinth(LabyrinthScreen.TEAM).apply {
                    assignFor = 5_000L
                    heroListFor = 580_000L
                } to plain
            },
            "long walk" to { entering(1_000L to walking, 40_000L to unknown) to plain },
            "still unknown" to { entering(1_000L to walking, 2_000L to unknown, 28_000L to walking) to plain },
            "moving unknown" to { entering(1_000L to walking, 2_000L to Scene(null, moving = true), 56_000L to walking) to plain },
            "long battle" to { entering(1_000L to battle, 57_000L to walking) to plain.copy(battleMinutes = 1) },
            "lost connection" to {
                entering(1_000L to walking, 2_000L to Scene(LabyrinthScreen.CONNECTION), 57_000L to walking) to plain
            },
        )
    }

    private fun sleeps(scenario: () -> Pair<FakeLabyrinth, LabyrinthSettings>): Pair<Run, Int> {
        val (f, settings) = scenario()
        var sleeps = 0
        f.onSleep = { sleeps++ }
        return run(f, settings, 1) to sleeps
    }

    private fun atSleep(
        scenario: () -> Pair<FakeLabyrinth, LabyrinthSettings>, index: Int, act: FakeLabyrinth.(LabyrinthBot) -> Unit,
    ): Run {
        val (f, settings) = scenario()
        return run(f, settings, 1) { bot ->
            var sleeps = 0
            f.onSleep = { if (++sleeps == index) f.act(bot) }
        }
    }

    private fun moments(count: Int): List<Int> = (1..count).filter { it <= 40 || it % maxOf(1, count / MOMENTS) == 0 }

    @Test
    fun leavingTheGameAtAnyMomentChangesNothing() {
        for ((name, scenario) in scenarios()) {
            val (calm, count) = sleeps(scenario)
            for (at in moments(count)) for (ms in listOf(700L, 1_000_000L)) {
                val run = atSleep(scenario, at) {
                    pausesWhileAway = true
                    awayFrom = clock.t
                    awayUntil = clock.t + ms
                }
                assertEquals("$name, away $ms ms at sleep $at of $count\n${run.story()}", calm.ending, run.ending)
                assertEquals(name, calm.watch.names.count { it == TapTable.START }, run.watch.names.count { it == TapTable.START })
                if (ms > 1_000 && run.f.awayUntil <= run.f.clock.t) assertTrue("$name, minutes", run.bot.elapsedMs() < run.f.elapsed - ms + LabyrinthBot.SETTLE_RESULT + 500)
            }
        }
    }

    @Test
    fun fingerOnTheScreenAtAnyMomentOnlyDelays() {
        for (name in listOf("whole route", "camp", "free Retry", "lost twice")) {
            val scenario = scenarios().getValue(name)
            val (calm, count) = sleeps(scenario)
            for (at in moments(count)) {
                val short = atSleep(scenario, at) {
                    touchFrom = clock.t
                    touchUntil = clock.t + 2_000
                }
                assertEquals("$name, finger at sleep $at of $count\n${short.story()}", calm.ending, short.ending)
                val held = atSleep(scenario, at) { touchFrom = clock.t }
                assertTrue("$name, finger held from sleep $at: ${held.reason}", held.reason == StopReason.TOUCH_BUSY || held.ending == calm.ending)
                assertTrue(held.f.taps.all { it.at < held.f.touchFrom })
            }
        }
    }

    @Test
    fun stopAtAnyMomentSendsNoMoreTaps() {
        for ((name, scenario) in scenarios()) {
            val (_, count) = sleeps(scenario)
            for (at in moments(count)) for (presses in listOf("one", "now", "two")) {
                var pressedAt = 0L
                var secondAt = Long.MAX_VALUE
                val run = atSleep(scenario, at) { bot ->
                    pressedAt = clock.t
                    if (presses == "now") bot.stopNow() else bot.stop()
                    if (presses == "two") onSleep = {
                        if (clock.t >= pressedAt + 800 && secondAt == Long.MAX_VALUE) {
                            secondAt = clock.t
                            bot.stopNow()
                        }
                    }
                }
                val told = "$name, $presses at sleep $at of $count: ${run.reason} after ${run.f.clock.t - pressedAt} ms\n${run.story()}"
                assertTrue(told, run.reason == StopReason.USER || run.f.clock.t == pressedAt)
                assertTrue(told, run.f.taps.all { it.at < pressedAt })
                val limit = when (presses) {
                    "one" -> 15_200L
                    "now" -> 200L
                    else -> 1_100L
                }
                assertTrue(told, run.f.clock.t - pressedAt <= limit)
            }
        }
    }

    private companion object {
        val HEROES = listOf(Pair(230, 220), Pair(560, 200))
        val TAPPED_ON_THE_WAY = setOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM, LabyrinthScreen.DEFEAT, LabyrinthScreen.RETRY_POPUP)
        val WIDTHS = listOf(960, 1170, 1200, 1260, 1400)
        val COMMON = listOf(
            LabyrinthScreen.BATTLE, LabyrinthScreen.SKIP, LabyrinthScreen.STORY_SKIP, LabyrinthScreen.POPUP, LabyrinthScreen.TAP_CLOSE,
            LabyrinthScreen.DEFEAT, LabyrinthScreen.MAP, LabyrinthScreen.CAMP_TOPIC, LabyrinthScreen.CAMP_SCENE, LabyrinthScreen.CLEAR,
        )
        const val WORLDS = 3_000
        const val CHAOS = 3_000
        const val MOMENTS = 150
        const val RARELY = 10
    }
}
