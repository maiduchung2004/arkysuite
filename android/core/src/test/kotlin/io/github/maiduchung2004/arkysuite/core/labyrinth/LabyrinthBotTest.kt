package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.TapPlan
import io.github.maiduchung2004.arkysuite.core.bot.TapResult
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.stats.UsageStatsCore
import io.github.maiduchung2004.arkysuite.core.text.Level
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.math.abs
import kotlin.random.Random

class LabyrinthBotTest {
    @get:Rule
    val timeout: Timeout = Timeout.seconds(60)

    private class Run(val f: FakeLabyrinth, val bot: LabyrinthBot, val reason: StopReason, val stats: List<LabyrinthStats>) {
        val directions get() = f.taps.mapNotNull(f::compassTap)
        val starts get() = f.tapsOn(LabyrinthScreen.TEAM)
    }

    private val noCamp = LabyrinthSettings(camp = false)

    private fun play(
        f: FakeLabyrinth = FakeLabyrinth(),
        settings: LabyrinthSettings = noCamp,
        seed: Int = 7,
        watch: (LabyrinthBot) -> Unit = {},
    ): Run {
        val stats = ArrayList<LabyrinthStats>()
        val bot = LabyrinthBot(f.io, settings, onStats = { stats.add(it) }, vision = f.vision, random = Random(seed))
        watch(bot)
        val run = Run(f, bot, bot.run(), stats)
        assertEquals(emptyList<String>(), f.forbidden)
        assertEquals(run.reason.key, f.logs.last { it.level != Level.TRACE }.key)
        return run
    }

    private fun Run.ends(reason: StopReason, vararg args: String): Run {
        val story = f.logs.takeLast(12).joinToString("\n") { "${it.level} ${it.key} ${it.args}" }
        assertEquals(story, reason, this.reason)
        assertEquals(args.toList(), bot.stopArgs)
        assertEquals(reason.isError, bot.failed)
        return this
    }

    private fun fake(start: LabyrinthScreen? = LabyrinthScreen.AREA_SELECT, set: FakeLabyrinth.() -> Unit = {}) =
        FakeLabyrinth(start).apply(set)

    private fun lost(vararg kinds: String, set: FakeLabyrinth.() -> Unit = {}) =
        fake(LabyrinthScreen.TEAM) {
            losses.addAll(kinds)
            set()
        }

    private fun maze(vararg scenes: Pair<Long, Scene>, set: FakeLabyrinth.() -> Unit = {}) =
        fake(LabyrinthScreen.TEAM) {
            entry = scenes.toList()
            set()
        }

    /** Shown 4 s after the start; the 60 s count from the last known picture, up to one gap of the Auto check (0.6 s) earlier. */
    private val UNKNOWN_ENDS = 63_400L..67_000L

    private val walking = Scene(LabyrinthScreen.EXPLORE, morale = 40)
    private val battle = Scene(LabyrinthScreen.BATTLE)
    private val unknown = Scene(null)

    @Test fun wholeRouteFromAreaSelectToDone() {
        for (width in listOf(960, 1200)) for (random in listOf(false, true)) {
            val f = FakeLabyrinth(baseW = width).apply { tutorial = true }
            val r = play(f, LabyrinthSettings(camp = false, tapDelay = random, tapOffset = random)).ends(StopReason.LABY_DONE, "1", "30")
            assertEquals(LabyrinthRoute.TIREL_AREA1.map { it.go }, r.directions)
            assertEquals(1, r.starts.size)
            assertTrue(f.auto && f.battleAuto)
            for (key in listOf(
                "log_laby_route_scope", "log_laby_wait_entry", "log_laby_entered", "log_laby_skip_tutorial", "log_laby_auto_on",
                "log_laby_talk_npc", "log_laby_battle", "log_battle_auto_on", "log_laby_battle_won", "log_laby_tap_portal",
                "log_laby_portal", "log_laby_cleared",
            )) assertEquals(key, 1, f.count(key))
            assertEquals(
                (1..7).map { listOf("$it", "7", LabyrinthRoute.TIREL_AREA1[it - 1].go.name) },
                f.logs.filter { it.key == "log_laby_route_step" }.map { it.args },
            )
            assertEquals(LabyrinthStats(1, 30, f.elapsed / 60_000.0), r.stats.last())
            assertTrue(f.taps.all { it.holdMs in if (random) TapPlan.TOOL_HOLD_MS else TapPlan.FIXED_HOLD_MS..TapPlan.FIXED_HOLD_MS })
            assertEquals(emptyList<String>(), f.diagTags)
            assertEquals(Level.DONE, f.logs.last().level)
        }
    }

    @Test fun everyRunTracesPlacesNamesAndProofs() {
        val f = play(fake()).f
        for (place in listOf("places area_select: area_select_team 0.960 (1, 0)", "places team: team_start 0.970 (0, 1)",
            "places explore: hud_potion 0.950 (0, 0), topbar 0.980 (1, 1)", "names area_select: title 0.970", "names team: title 0.970",
            "ms after Start (", "ms after Select Team (", "ms after N, try 1/3", "ms after Clear Portal (", "ms after CLEAR (")) {
            assertTrue(place, f.traces(place) >= 1)
        }
    }

    @Test fun aFailureStopSaysWhereItStoodAndWhy() {
        val f = play(fake { frozen = setOf(LabyrinthScreen.CLEAR) }).ends(StopReason.LABY_CLEAR_STUCK).f
        for (n in 1..3) assertEquals(1, f.logs.count { it.level == Level.TRACE && it.args.single().run { startsWith("no answer to CLEAR in ") && endsWith("try $n/3, picture still for 0.0 s") } })
        val stop = f.logs.single { it.level == Level.TRACE && it.args.single().startsWith("stop ") }.args.single()
        assertTrue(stop, stop.startsWith("stop code=${StopReason.LABY_CLEAR_STUCK.key} screen=clear last tap=CLEAR ") && "route done in battle=" in stop && "cause=clear_stuck" in stop)
    }

    @Test fun aRunCountsOnlyOnceTheMazeIsOpen() {
        fun counts(f: FakeLabyrinth): List<Long> {
            val at = ArrayList<Long>()
            LabyrinthBot(f.io, noCamp, vision = f.vision, random = Random(7), onActivity = { at.add(f.elapsed); error("ignored") }).run()
            return at
        }
        val done = counts(fake())
        assertTrue("$done", done.isNotEmpty() && done.zipWithNext().all { (a, b) -> b - a >= UsageStatsCore.RETRY_COOLDOWN_MS })
        assertEquals(emptyList<Long>(), counts(fake(LabyrinthScreen.MAP)))
        assertEquals(emptyList<Long>(), counts(fake(LabyrinthScreen.TEAM) { change = { s, _ -> s.copy(names = false) } }))
        assertEquals(emptyList<Long>(), counts(maze(0L to unknown)))
    }

    @Test fun moraleThatCannotBeReadIsSaidOnce() {
        val f = play(fake { change = { s, _ -> s.copy(morale = null) } }).f
        assertEquals(1, f.traces("Morale not read in 6 looks"))
    }

    @Test fun lookTimesAreTracedOnceJustBeforeTheReason() {
        for (r in listOf(play(fake()), play(fake(LabyrinthScreen.MAP)))) {
            assertEquals(1, r.f.traces("looks in battle "))
            assertEquals(listOf("trace", r.reason.key), r.f.logs.takeLast(2).map { it.key })
        }
        val summary = play(fake()).f.logs.last { it.level == Level.TRACE }.args.first()
        assertTrue(summary, Regex("looks in battle [1-9].*, look avg .* ms; other [1-9].*, look avg .* ms").matches(summary))
    }

    @Test fun startsOnlyFromAreaSelectTeamOrAutoAssign() {
        for (screen in listOf(null, LabyrinthScreen.EXPLORE, LabyrinthScreen.MAP, LabyrinthScreen.BATTLE, LabyrinthScreen.CLEAR)) {
            val r = play(fake(screen)).ends(StopReason.LABY_NOT_READY)
            assertTrue(r.f.taps.isEmpty())
            assertTrue(r.f.elapsed in 3_000..4_000)
        }
        play(fake { show(unknown, 2_000L to Scene(LabyrinthScreen.AREA_SELECT)) }).ends(StopReason.LABY_DONE, "1", "30")
    }

    @Test fun unconfirmedNameSendsNoTap() {
        for (screen in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            val r = play(fake(screen) { change = { s, _ -> s.copy(names = false) } }).ends(StopReason.LABY_NAME)
            assertTrue(r.f.taps.isEmpty())
            assertTrue(r.f.elapsed in 3_000..4_000)
            assertTrue(r.f.traces("title 0.310") >= 1)
        }
    }

    @Test fun nameHiddenForAMomentIsReadAgain() {
        for (screen in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            val r = play(fake { change = { s, ms -> s.copy(names = s.screen != screen || ms > 1_500) } }).ends(StopReason.LABY_DONE, "1", "30")
            assertEquals(1, r.starts.size)
        }
    }

    @Test fun nameHiddenThenAnotherScreenSendsNoTap() {
        for (next in listOf(LabyrinthScreen.MAP, LabyrinthScreen.AUTO_ASSIGN, null)) {
            val f = fake { show(Scene(LabyrinthScreen.AREA_SELECT, names = false), 1_000L to Scene(next)) }
            assertTrue(play(f).ends(StopReason.LABY_NOT_READY).f.taps.isEmpty())
        }
    }

    @Test fun nameThatNoLongerFitsOnTheFreshPictureSendsNoTap() {
        for (screen in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            val r = play(fake(screen) { change = { s, ms -> s.copy(names = ms < 150) } }).ends(StopReason.LABY_NAME)
            assertTrue(r.f.taps.isEmpty())
            assertEquals(1, r.f.traces("held back: other screen, or names not confirmed"))
        }
        val r = play(fake { change = { s, _ -> s.copy(names = s.screen != LabyrinthScreen.TEAM) } }).ends(StopReason.LABY_NAME)
        assertEquals(listOf(LabyrinthScreen.AREA_SELECT), r.f.taps.map { it.scene.screen })
    }

    @Test fun screenChangeBeforeSelectTeamOrStartSendsNoTap() {
        for (screen in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            val f = fake(screen) { show(Scene(screen), 200L to Scene(LabyrinthScreen.MAP)) }
            assertTrue(play(f).ends(StopReason.LABY_ENTRY_CHANGED).f.taps.isEmpty())
        }
    }

    @Test fun oneMazePictureAloneIsNotAnEntry() {
        val f = fake(LabyrinthScreen.TEAM) {
            afterStart = listOf(0L to unknown)
            change = { s, _ -> if (taps.isNotEmpty() && s.number % 2 == 0) walking else s }
        }
        assertEquals(1, play(f).ends(StopReason.LABY_ENTRY_TIMEOUT).f.taps.size)
        assertEquals(0, f.count("log_laby_entered"))
    }

    @Test fun startNotHandedOverIsTriedOnceMore() {
        val f = fake(LabyrinthScreen.TEAM) { tapResults.add(TapResult.NOT_SENT) }
        assertEquals(1, play(f).ends(StopReason.LABY_DONE, "1", "30").starts.size)
        assertEquals(1, f.refused.size)
        val twice = fake(LabyrinthScreen.TEAM) { tapResults.addAll(listOf(TapResult.NOT_SENT, TapResult.NOT_SENT)) }
        assertTrue(play(twice).ends(StopReason.TAP_FAILED).f.taps.isEmpty())
        assertEquals(2, twice.refused.size)
    }

    @Test fun startNotHandedOverChecksTheNameAgain() {
        val f = fake(LabyrinthScreen.TEAM) {
            tapResults.add(TapResult.NOT_SENT)
            change = { s, _ -> s.copy(names = refused.isEmpty()) }
        }
        assertTrue(play(f).ends(StopReason.LABY_NAME).f.taps.isEmpty())
        assertEquals(1, f.refused.size)
    }

    @Test fun cancelledStartCountsAsSent() {
        val f = fake(LabyrinthScreen.TEAM) {
            tapResults.addAll(List(3) { TapResult.CANCELLED })
            frozen = setOf(LabyrinthScreen.TEAM)
        }
        assertEquals(3, play(f).ends(StopReason.LABY_ENTRY_TIMEOUT).f.taps.size)
    }

    @Test fun autoAssignWaitsWithoutATap() {
        for (heroLists in listOf(0L, 200_000L)) {
            val f = fake {
                assignFor = 5_000L
                heroListFor = heroLists
            }
            assertEquals(2, play(f).ends(StopReason.LABY_DONE, "1", "30").starts.size)
            assertEquals(1, f.count("log_laby_set_team"))
        }
    }

    @Test fun aWindowOverTheHeroListsHasItsOwnMinute() {
        for ((shown, reason) in listOf(50_000L to StopReason.LABY_DONE, 70_000L to StopReason.LABY_UNKNOWN_POPUP)) {
            val f = fake {
                assignFor = 5_000L
                heroListFor = 200_000L
            }
            var since: Long? = null
            f.change = { s, _ ->
                if (s.screen == null && since == null) since = f.elapsed + 90_000
                val from = since
                if (from != null && f.elapsed in from until from + shown) Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.OTHER) else s
            }
            assertEquals("$shown", reason, play(f).reason)
        }
    }

    @Test fun autoAssignGivesUpAfterTenMinutes() {
        for (heroLists in listOf(0L, 900_000L)) {
            val f = fake(LabyrinthScreen.TEAM) {
                assignFor = if (heroLists > 0) 5_000L else 900_000L
                heroListFor = heroLists
            }
            assertEquals(1, play(f).ends(StopReason.LABY_ASSIGN_TIMEOUT, "600").f.taps.size)
            assertTrue(f.elapsed in 600_000..605_000)
        }
    }

    @Test fun startingOnAutoAssignChecksTheNameOnTeamSetup() {
        val ready = { fake(LabyrinthScreen.AUTO_ASSIGN) { show(Scene(LabyrinthScreen.AUTO_ASSIGN), 4_000L to Scene(LabyrinthScreen.TEAM)) } }
        assertEquals(1, play(ready()).ends(StopReason.LABY_DONE, "1", "30").starts.size)
        val other = ready().apply { change = { s, _ -> s.copy(names = false) } }
        assertTrue(play(other).ends(StopReason.LABY_NAME).f.taps.isEmpty())
    }

    @Test fun teamSetupAfterTheMazeNeverStartsAgain() {
        val r = play(maze(1_000L to walking, 3_000L to Scene(LabyrinthScreen.TEAM))).ends(StopReason.LABY_TEAM_AGAIN)
        assertEquals(1, r.starts.size)
    }

    @Test fun areaSelectBeforeTheEndOfTheRouteIsNotDone() {
        val r = play(maze(1_000L to walking, 3_000L to Scene(LabyrinthScreen.AREA_SELECT))).ends(StopReason.LABY_NOT_FINISHED)
        assertEquals(1, r.starts.size)
        assertEquals(listOf("dump:error"), r.f.diagTags)
    }

    @Test fun unexpectedCompassStopsWithoutATapOnIt() {
        val f = fake { sets = listOf(setOf(LabyrinthDir.N, LabyrinthDir.E)) }
        assertTrue(play(f).ends(StopReason.LABY_ROUTE, "NE", "NW").directions.isEmpty())
    }

    @Test fun compassThatChangesRightBeforeTheTapIsNotTapped() {
        val other = setOf(LabyrinthDir.N, LabyrinthDir.E)
        val f = fake { change = { s, _ -> if (traces("compass NEWS stable") > 0) s.copy(compass = other) else s } }
        assertEquals(listOf(LabyrinthDir.N), play(f).ends(StopReason.LABY_ROUTE, "NE", "NEWS").directions)
    }

    @Test fun oneButtonAloneIsWatchedLonger() {
        val f = fake {
            change = { s, ms -> if (step == 1 && s.compass.isNotEmpty() && ms < 1_200) s.copy(compass = setOf(LabyrinthDir.N)) else s }
        }
        assertEquals(7, play(f).ends(StopReason.LABY_DONE, "1", "30").directions.size)
    }

    @Test fun portalRoomWithoutALabelStops() {
        val f = fake { change = { s, _ -> s.copy(portal = null) } }
        assertEquals(7, play(f).ends(StopReason.LABY_ROUTE, "NS", "Clear Portal").directions.size)
    }

    @Test fun directionThatDoesNothingIsTappedThreeTimes() {
        val f = fake(LabyrinthScreen.TEAM) { tapFate = { if (compassTap(it) != null) TapFate.IGNORED else TapFate.LANDS } }
        val r = play(f)
        assertEquals(StopReason.LABY_STUCK, r.reason)
        assertEquals(listOf("N", "3"), r.bot.stopArgs)
        assertEquals(1, f.count("log_laby_route_step"))
        assertEquals(1, f.count("log_laby_auto_on"))
    }

    @Test fun storyAfterADirectionStillAdvances() {
        val f = fake { storyAfter = setOf(0, 3) }
        assertEquals(7, play(f).ends(StopReason.LABY_DONE, "1", "30").directions.size)
    }

    @Test fun sameJunctionAfterAnInterruptedMoveIsNotAStep() {
        val here = Scene(LabyrinthScreen.EXPLORE, LabyrinthRoute.TIREL_AREA1.first().ways, morale = 40)
        val f = maze(1_000L to here) {
            frozen = setOf(LabyrinthScreen.EXPLORE)
            onTap = {
                if (compassTap(it) != null && LabyrinthScreen.EXPLORE in frozen) show(Scene(LabyrinthScreen.SKIP))
                if (it.scene.screen == LabyrinthScreen.STORY_SKIP && frozen.isNotEmpty()) {
                    frozen = emptySet()
                    show(here)
                    onTouchLook = {
                        onTouchLook = null
                        show(battle, 3_000L to here)
                    }
                }
            }
        }
        val r = play(f).ends(StopReason.LABY_DONE, "2", "30")
        assertEquals(listOf(LabyrinthDir.N) + LabyrinthRoute.TIREL_AREA1.map { it.go }, r.directions)
        assertEquals(0, f.traces("proven by=the next junction") + f.traces("proven by=a battle") + f.traces("proven by=the Clear Portal"))
    }

    @Test fun battleAfterAnInterruptedMoveIsAStep() {
        val f = fake(LabyrinthScreen.TEAM) {
            storyAfter = setOf(0)
            onTap = { if (it.scene.screen == LabyrinthScreen.STORY_SKIP && step == 1) show(battle, 3_000L to junction()) }
        }
        assertEquals(LabyrinthRoute.TIREL_AREA1.map { it.go }, play(f).ends(StopReason.LABY_DONE, "2", "30").directions)
        assertEquals(1, f.traces("step 1/7 done, proven by=a battle"))
    }

    @Test fun unreadablePicturesBeforeTheBossBattle() {
        val f = fake { gapBeforeBoss = 3_000L }
        assertEquals(7, play(f).ends(StopReason.LABY_DONE, "1", "30").directions.size)
    }

    @Test fun talkGivesUpAfterThreeTries() {
        val f = fake { bubbleStays = true }
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(1, f.count("log_laby_talk_npc"))
        assertEquals(listOf(listOf("Aither", "3")), f.logs.filter { it.key == "log_laby_npc_no_new_talk" }.map { it.args })
    }

    @Test fun firstTalkTapWaitsNoLongerThanAnyOther() {
        var shown: Long? = null
        val f = fake { bubbleStays = true }
        f.change = { s, _ -> s.also { if (it.bubble != null && shown == null) shown = f.clock.t } }
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        val first = f.taps.first { it.picture.bubble != null }.at - shown!!
        assertTrue("$first", first < 3_000L)
    }

    @Test fun bubbleThatBobsIsNotHeldBack() {
        val f = fake { change = { s, _ -> s.copy(bubble = s.bubble?.let { Pair(it.first, it.second + s.number % 2 * 13) }) } }
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(0, f.traces("tap Aither held back"))
        assertEquals(1, f.taps.count { it.picture.bubble != null && f.compassTap(it) == null })
    }

    @Test fun noBubbleGoesStraightOn() {
        val f = fake { aitherBubble = false }
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(0, f.count("log_laby_talk_npc"))
    }

    @Test fun bubbleMovingBeforeTheTapUsesNoTry() {
        for ((dx, dy) in listOf(12 to 0, 0 to 20)) {
            val f = fake {
                change = { s, _ ->
                    val moved = if (traces("tap Aither held back") == 0) s.number % 2 else 0
                    s.copy(bubble = s.bubble?.let { Pair(it.first + moved * dx, it.second + moved * dy) })
                }
            }
            play(f).ends(StopReason.LABY_DONE, "1", "30")
            assertEquals(1, f.traces("tap Aither held back: moved, gone or covered"))
            assertEquals(1, f.count("log_laby_talk_npc"))
            assertEquals(0, f.count("log_laby_npc_no_new_talk"))
        }
    }

    @Test fun firstLossUsesTheFreeRetryThenLeavesThroughThePortal() {
        val f = lost("free")
        val r = play(f).ends(StopReason.LABY_LOST_LEFT)
        for (key in listOf("log_laby_battle_lost", "log_laby_retry", "log_laby_open_map", "log_laby_waypoint", "log_laby_portal")) {
            assertEquals(key, 1, f.count(key))
        }
        assertEquals(1, f.tapsOn(LabyrinthScreen.RETRY_POPUP).size)
        val names = f.taps.map { it.scene.kind?.id ?: it.scene.screen?.id }
        assertEquals(
            listOf("map", "waypoint", "explore", "portal", "clear", "mvp"),
            names.drop(names.indexOf("map")).let { tail -> tail.filterIndexed { i, s -> i == 0 || s != tail[i - 1] } },
        )
        assertFalse(f.auto)
        assertEquals(Level.WARN, f.logs.last().level)
        assertEquals(emptyList<String>(), f.diagTags)
        assertEquals(0, r.stats.last().battles)
    }

    @Test fun secondLossNeverPaysForARetry() {
        for (second in listOf("paid", "free")) for (seed in 1..5) {
            val f = lost("free", second)
            val r = play(f, LabyrinthSettings(camp = false, tapOffset = true), seed).ends(StopReason.LABY_LOST_TWICE)
            val defeat = f.tapsOn(LabyrinthScreen.DEFEAT)
            assertEquals(1, defeat.count { f.inside(it, LabyrinthLayout.RETRY_BOX) })
            assertEquals(1, defeat.count { f.inside(it, FakeLabyrinth.LEAVE_BOX) })
            assertEquals(1, f.count("log_laby_leave_paid"))
            assertEquals(0, f.count("log_laby_leave_no_free_retry"))
            assertEquals(Level.ERROR, f.logs.last().level)
            assertEquals(listOf("retry_not_free"), f.diagTags)
            assertEquals(StopReason.LABY_LOST_TWICE, r.reason)
        }
    }

    @Test fun paidRetryIsNeverTapped() {
        for (seed in 1..5) {
            val f = lost("paid")
            play(f, LabyrinthSettings(camp = false, tapOffset = true), seed).ends(StopReason.LABY_LOST_NO_RETRY)
            assertEquals(listOf("retry_not_free"), f.diagTags)
            assertEquals(1, f.logs.count { it.level == Level.TRACE && it.args.first().startsWith("Retry not taken: ") })
            assertEquals(1, f.count("log_laby_leave_no_free_retry"))
            assertEquals(0, f.tapsOn(LabyrinthScreen.DEFEAT).count { f.inside(it, LabyrinthLayout.RETRY_BOX) })
        }
    }

    @Test fun freeGoneBeforeTheTapIsNotRetried() {
        val f = lost("free") { freeVanishes = true }
        play(f).ends(StopReason.LABY_LOST_NO_RETRY)
        assertEquals(0, f.tapsOn(LabyrinthScreen.DEFEAT).count { f.inside(it, LabyrinthLayout.RETRY_BOX) })
    }

    @Test fun defeatWithoutAButtonToTapStops() {
        fun hidden(until: Long) = lost("paid") {
            change = { s, ms -> s.copy(leave = s.screen != LabyrinthScreen.DEFEAT || ms > until) }
        }
        val never = hidden(Long.MAX_VALUE)
        play(never).ends(StopReason.LABY_STATIC, "60")
        assertEquals(0, never.tapsOn(LabyrinthScreen.DEFEAT).size)
        assertTrue(never.logs.last().wallMs - never.logs.first { it.key == "log_laby_battle_lost" }.wallMs in 60_000..63_000)
        play(hidden(28_000)).ends(StopReason.LABY_LOST_NO_RETRY)
    }

    @Test fun questionWithoutFreeIsCancelled() {
        for (vanishes in listOf(false, true)) {
            val f = lost("free") {
                questionFree = vanishes
                questionFreeVanishes = vanishes
            }
            play(f).ends(StopReason.LABY_RETRY_NOT_FREE)
            assertTrue(f.tapsOn(LabyrinthScreen.RETRY_POPUP).all { f.inside(it, FakeLabyrinth.RETRY_POP_CANCEL_BOX) })
            assertEquals(1, f.tapsOn(LabyrinthScreen.RETRY_POPUP).size)
        }
    }

    @Test fun freeGoneFromTheQuestionRightBeforeTheTapIsNotConfirmed() {
        val f = lost("free") {
            change = { s, ms -> if (s.screen == LabyrinthScreen.RETRY_POPUP) s.copy(free = s.free && ms < 300) else s }
        }
        play(f).ends(StopReason.LABY_RETRY_NOT_FREE)
        val taps = f.tapsOn(LabyrinthScreen.RETRY_POPUP)
        assertEquals(1, taps.size)
        assertTrue(f.inside(taps.single(), FakeLabyrinth.RETRY_POP_CANCEL_BOX))
        assertTrue(taps.single().at - f.tapsOn(LabyrinthScreen.DEFEAT).last().at > 700)
    }

    @Test fun questionTheToolDidNotOpenIsCancelled() {
        val f = maze(1_000L to battle, 3_000L to Scene(LabyrinthScreen.RETRY_POPUP, free = true))
        play(f).ends(StopReason.LABY_RETRY_NOT_FREE)
        assertTrue(f.tapsOn(LabyrinthScreen.RETRY_POPUP).all { f.inside(it, FakeLabyrinth.RETRY_POP_CANCEL_BOX) })
    }

    @Test fun confirmMissedOnceIsTappedAgainWhileFree() {
        val f = lost("free") { confirmIgnored = 1 }
        play(f).ends(StopReason.LABY_LOST_LEFT)
        assertEquals(2, f.tapsOn(LabyrinthScreen.RETRY_POPUP).size)
        assertEquals(1, f.count("log_laby_retry"))
        val never = lost("free") { confirmIgnored = 9 }
        assertEquals(3, play(never).ends(StopReason.LABY_STUCK, "Confirm (Free)", "3").f.tapsOn(LabyrinthScreen.RETRY_POPUP).size)
    }

    @Test fun defeatFadingAfterConfirmIsNotTapped() {
        val f = lost("free")
        f.afterConfirm = listOf(0L to Scene(LabyrinthScreen.DEFEAT, free = true, fading = true), 1_400L to f.lostRoom())
        play(f).ends(StopReason.LABY_LOST_LEFT)
        assertEquals(0, f.count("log_laby_leave_paid") + f.count("log_laby_popup_cancel"))
    }

    @Test fun questionGoneLateStillMeansLeaving() {
        val question = Scene(LabyrinthScreen.RETRY_POPUP, free = true)
        for (middle in listOf(emptyList(), listOf(1L to unknown), listOf(1L to Scene(LabyrinthScreen.DEFEAT, free = true, fading = true)))) {
            val f = lost("free")
            val rest = if (middle.isEmpty()) listOf(2_800L to f.lostRoom())
            else listOf(2_800L to middle.first().second, 1_200L to f.lostRoom())
            f.afterConfirm = listOf(0L to question) + rest
            play(f).ends(StopReason.LABY_LOST_LEFT)
            assertEquals(1, f.count("log_laby_retry"))
            assertEquals(1, f.tapsOn(LabyrinthScreen.RETRY_POPUP).size)
        }
    }

    @Test fun connectionLostOverTheQuestionDoesNotCountAsRetried() {
        val question = Scene(LabyrinthScreen.RETRY_POPUP, free = true)
        val f = lost("free")
        f.afterConfirm = listOf(0L to Scene(LabyrinthScreen.CONNECTION, after = question), 4_000L to question)
        play(f).ends(StopReason.LABY_STUCK, "Confirm (Free)", "3")
        assertEquals(0, f.count("log_laby_retry"))
    }

    @Test fun mapWithoutTheStartingPinIsNotTapped() {
        val f = lost("free") { startPin = false }
        play(f).ends(StopReason.LABY_NO_EXIT)
        assertEquals(1, f.count("log_laby_open_map"))
        assertTrue(f.tapsOn(LabyrinthScreen.MAP).isEmpty())
    }

    @Test fun waypointWithoutConfirmIsCancelled() {
        for (vanishes in listOf(false, true)) {
            val f = lost("free") {
                waypointConfirm = vanishes
                change = { s, ms -> if (s.kind == LabyrinthPopup.WAYPOINT) s.copy(confirm = s.confirm && ms < 250) else s }
            }
            play(f).ends(StopReason.LABY_NO_EXIT)
            val popups = f.tapsOn(LabyrinthScreen.POPUP)
            assertEquals(3, popups.size)
            assertTrue(popups.all { f.inside(it, FakeLabyrinth.POPUP_CANCEL_BOX) })
            assertEquals(3, f.count("log_laby_popup_cancel"))
            assertEquals(0, f.count("log_laby_waypoint"))
        }
    }

    @Test fun waypointTheToolDidNotOpenIsCancelledEvenWithConfirm() {
        val f = lost("free")
        f.afterConfirm = listOf(0L to Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.WAYPOINT, confirm = true))
        play(f).ends(StopReason.LABY_LOST_LEFT)
        val popups = f.taps.filter { it.scene.kind == LabyrinthPopup.WAYPOINT }
        assertEquals(2, popups.size)
        assertTrue(f.inside(popups[0], FakeLabyrinth.POPUP_CANCEL_BOX))
        assertTrue(f.inside(popups[1], FakeLabyrinth.POPUP_CONFIRM_BOX))
        assertEquals(1, f.tapsOn(LabyrinthScreen.MAP).size)
    }

    @Test fun pinWithoutAPopupClosesTheMapAndLooksForThePortal() {
        val f = lost("free") { pinIgnored = true }
        play(f).ends(StopReason.LABY_NO_EXIT)
        assertEquals(3, f.count("log_laby_pin_no_popup"))
        assertEquals(4, f.count("log_laby_open_map"))
    }

    @Test fun lostWithThePortalInSightTapsItWithoutTheMap() {
        val f = lost("free")
        f.afterConfirm = listOf(0L to f.portalRoom(30))
        play(f).ends(StopReason.LABY_LOST_LEFT)
        assertEquals(0, f.count("log_laby_open_map"))
    }

    @Test fun unknownPopupStopsWithoutATap() {
        val popup = Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.OTHER)
        val seen = play(maze(1_000L to walking, 3_000L to popup)).ends(StopReason.LABY_UNKNOWN_POPUP).f.elapsed
        assertTrue("$seen", seen in UNKNOWN_ENDS)
        for ((after, limit) in listOf(popup to 60_000L, unknown to 30_000L)) {
            val f = maze(1_000L to Scene(LabyrinthScreen.TUTORIAL, after = after))
            val tap = play(f).ends(StopReason.LABY_UNKNOWN_POPUP).f.tapsOn(LabyrinthScreen.TUTORIAL).single()
            assertTrue(f.clock.t - tap.at in limit..limit + 1_000)
        }
    }

    @Test fun popupNotWantedNowIsCancelledOnlyWhenItStays() {
        val stays = maze(1_000L to walking, 3_000L to Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.PORTAL))
        play(stays).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(listOf(listOf("portal")), stays.logs.filter { it.key == "log_laby_popup_cancel" }.map { it.args })
        val fades = maze(1_000L to walking, 3_000L to Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.WAYPOINT, fading = true))
        fades.entry = fades.entry!! + (1_000L to fades.junction())
        play(fades).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(0, fades.count("log_laby_popup_cancel"))
    }

    @Test fun stillAndMovingUnknownScreensStop() {
        val still = play(maze(1_000L to walking, 3_000L to unknown)).ends(StopReason.LABY_UNKNOWN_SCREEN, "60")
        assertTrue("${still.f.elapsed}", still.f.elapsed in UNKNOWN_ENDS)
        val moving = play(maze(1_000L to walking, 3_000L to Scene(null, moving = true))).ends(StopReason.LABY_UNKNOWN_SCREEN, "60")
        assertTrue("${moving.f.elapsed}", moving.f.elapsed in UNKNOWN_ENDS)
        assertEquals(listOf("unknown_screen", "dump:error"), moving.f.diagTags)
    }

    @Test fun unknownPicturesInABattleUseOnlyTheBattleClock() {
        val f = maze(1_000L to battle, 3_000L to Scene(null, moving = true))
        play(f, LabyrinthSettings(camp = false, battleMinutes = 3)).ends(StopReason.BATTLE_TIMEOUT)
        assertTrue(f.elapsed in 180_000..184_000)
        val looks = f.grabs.takeLast(100).zipWithNext { a, b -> b - a }
        assertTrue(looks.toString(), looks.all { it in 800..850 })
        play(maze(1_000L to battle, 3_000L to unknown)).ends(StopReason.LABY_STATIC, "60")
    }

    @Test fun mazeWithoutAJunctionStops() {
        assertTrue(play(maze(1_000L to walking)).ends(StopReason.LABY_NO_JUNCTION, "60").f.elapsed in 60_000..71_000)
    }

    @Test fun junctionThatNeverSettlesStops() {
        val f = maze(1_000L to Scene(LabyrinthScreen.EXPLORE, setOf(LabyrinthDir.N, LabyrinthDir.E), morale = 40)) {
            change = { s, _ -> if (s.number % 2 == 0) s.copy(compass = emptySet()) else s }
        }
        assertTrue(play(f).ends(StopReason.LABY_JUNCTION_UNSETTLED, "60").directions.isEmpty())
    }

    @Test fun portalLabelMayBobButNotDrift() {
        fun moved(s: Scene, dx: Int, dy: Int) = s.copy(portal = s.portal?.let { Pair(it.first + dx, it.second + dy) })
        val bobs = fake { change = { s, _ -> moved(s, 0, s.number % 2 * 24) } }
        play(bobs).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(0, bobs.traces("tap Clear Portal held back"))
        val drifts = fake { change = { s, _ -> moved(s, if (traces("tap Clear Portal held back") == 0) s.number % 2 * 16 else 0, 0) } }
        play(drifts).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(1, drifts.traces("tap Clear Portal held back"))
        assertEquals(1, drifts.count("log_laby_tap_portal"))
    }

    @Test fun targetsThatNeverHoldStillAreBounded() {
        val f = fake {
            change = { s, _ ->
                val dx = s.number % 2 * 12
                s.copy(bubble = s.bubble?.let { Pair(it.first + dx, it.second) }, portal = s.portal?.let { Pair(it.first + dx, it.second) })
            }
        }
        assertEquals(7, play(f).ends(StopReason.LABY_TARGET_MOVING, "60").directions.size)
        assertEquals(0, f.count("log_laby_talk_npc") + f.count("log_laby_npc_no_new_talk") + f.count("log_laby_tap_portal"))
        assertTrue(f.elapsed in 225_000..295_000)
    }

    @Test fun campingTakesOnlyATopicThatRaisesAllThree() {
        val f = fake { topicsGood = { it == 2 } }
        play(f, LabyrinthSettings(campMorale = 40)).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(1, f.count("log_laby_camp"))
        assertEquals(1, f.traces("ms after Camp ("))
        assertEquals(1, f.traces("screen popup camping "))
        assertEquals(2, f.count("log_laby_no_good_topic"))
        assertEquals(0, f.count("log_laby_camp_leave") + f.count("log_laby_tent_unavailable"))
        assertEquals(7, f.taps.mapNotNull(f::compassTap).size)
    }

    @Test fun campWithoutAGoodTopicIsLeft() {
        for (width in listOf(960, 1200)) {
            val f = FakeLabyrinth(baseW = width).apply { topicsGood = { false } }
            play(f, LabyrinthSettings(campMorale = 40)).ends(StopReason.LABY_DONE, "1", "30")
            assertEquals(4, f.count("log_laby_no_good_topic"))
            assertEquals(1, f.count("log_laby_camp_leave"))
            assertEquals(1, f.count("log_laby_camp"))
        }
    }

    @Test fun campThatDoesNotOpenIsTriedAtThreeJunctions() {
        val f = fake { campOpens = false }
        play(f, LabyrinthSettings(campMorale = 40)).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(3, f.count("log_laby_tent_unavailable"))
        assertEquals(3, f.taps.count { f.inside(it, FakeLabyrinth.TENT_BOX) })
    }

    @Test fun campNeedsTheSwitchAndAReadMoraleAtTheLimit() {
        val unread = fake { change = { s, _ -> s.copy(morale = null) } }
        assertNull(play(unread, LabyrinthSettings(campMorale = 50)).ends(StopReason.LABY_DONE, "1", "—").stats.last().morale)
        val runs = listOf(unread, play(fake(), LabyrinthSettings(campMorale = 29)).f, play(fake(), LabyrinthSettings(camp = false, campMorale = 50)).f)
        for (f in runs) assertEquals(0, f.taps.count { f.inside(it, FakeLabyrinth.TENT_BOX) })
    }

    @Test fun emptyCampStops() {
        val f = maze(1_000L to battle, 3_000L to Scene(LabyrinthScreen.CAMP_SCENE))
        play(f).ends(StopReason.LABY_CAMP_NO_TALK, "30")
        assertTrue(f.tapsOn(LabyrinthScreen.CAMP_SCENE).isEmpty())
    }

    @Test fun screensThatIgnoreEveryTapAreBounded() {
        fun check(screen: LabyrinthScreen, reason: StopReason, taps: Int, vararg args: String, set: FakeLabyrinth.() -> Unit = {}) {
            val f = fake {
                frozen = setOf(screen)
                set()
            }
            assertEquals(taps, play(f).ends(reason, *args).f.tapsOn(screen).size)
        }
        check(LabyrinthScreen.AREA_SELECT, StopReason.LABY_STUCK, 3, "Select Team", "3")
        check(LabyrinthScreen.TUTORIAL, StopReason.LABY_STUCK, 3, "Skip Tutorial", "3") { tutorial = true }
        check(LabyrinthScreen.STORY_SKIP, StopReason.LABY_STUCK, 3, "Confirm", "3")
        check(LabyrinthScreen.SKIP, StopReason.LABY_STUCK, 3, "Skip", "3")
        check(LabyrinthScreen.POPUP, StopReason.LABY_STUCK, 3, "Stop Exploring", "3")
        check(LabyrinthScreen.CLEAR, StopReason.LABY_CLEAR_STUCK, 3)
        check(LabyrinthScreen.MVP, StopReason.LABY_STUCK, 3, "Confirm", "3")
        check(LabyrinthScreen.DEFEAT, StopReason.LABY_STUCK, 3, "Retry", "3") { losses.add("free") }
        check(LabyrinthScreen.DEFEAT, StopReason.LABY_STUCK, 3, "Leave", "3") { losses.add("paid") }
        val popups = maze(1_000L to Scene(LabyrinthScreen.TAP_CLOSE)) { frozen = setOf(LabyrinthScreen.TAP_CLOSE) }
        assertEquals(3, play(popups).ends(StopReason.LABY_POPUP_STUCK).f.tapsOn(LabyrinthScreen.TAP_CLOSE).size)
        val map = lost("free") {
            onTap = { if (scene.screen == LabyrinthScreen.MAP) show(lostRoom()) }
        }
        play(map).ends(StopReason.LABY_STUCK, "@what_laby_minimap", "3")
        val portal = fake { onTap = { if (scene.kind == LabyrinthPopup.PORTAL) show(portalRoom(30)) } }
        play(portal).ends(StopReason.LABY_STUCK, "Clear Portal", "3")
    }

    @Test fun clearIsTappedSlowlyAndOnlyWhileItIsThere() {
        val f = fake()
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(1, f.tapsOn(LabyrinthScreen.CLEAR).size)
        val frozen = fake { frozen = setOf(LabyrinthScreen.CLEAR) }
        play(frozen).ends(StopReason.LABY_CLEAR_STUCK)
        val taps = frozen.tapsOn(LabyrinthScreen.CLEAR).map { it.at }
        assertTrue(taps.zipWithNext { a, b -> b - a }.all { it in 2_500..2_800 })
        assertTrue(taps.first() - frozen.tapsOn(LabyrinthScreen.POPUP).last().at >= 2_100)
    }

    @Test fun lostConnectionIsTappedFromTheSecondPicture() {
        val connection = Scene(LabyrinthScreen.CONNECTION)
        val f = maze(1_000L to walking, 3_000L to connection, 12_000L to unknown)
        f.entry = f.entry!! + (45_000L to f.junction())
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        val taps = f.tapsOn(LabyrinthScreen.CONNECTION)
        assertEquals(3, taps.size)
        assertTrue(taps.zipWithNext { a, b -> b.at - a.at }.all { it in 5_000..5_600 })
        assertEquals(1, f.count("log_battle_connection_lost"))
        assertEquals(1, f.count("log_battle_reconnected"))
        val flash = maze(1_000L to walking) {
            change = { s, _ -> if (s.number in setOf(100, 130, 160)) connection else s }
        }
        play(flash).ends(StopReason.LABY_NO_JUNCTION, "60")
        assertEquals(3, flash.traces("screen connection"))
        assertTrue(flash.tapsOn(LabyrinthScreen.CONNECTION).isEmpty())
        assertEquals(0, flash.count("log_battle_connection_lost"))
    }

    @Test fun connectionThatNeverComesBackStops() {
        val connection = Scene(LabyrinthScreen.CONNECTION)
        play(maze(1_000L to walking, 3_000L to connection)).ends(StopReason.LABY_CONNECTION)
        play(maze(1_000L to walking, 3_000L to connection, 5_000L to unknown)).ends(StopReason.LABY_CONNECTION)
    }

    @Test fun fingerOnTheScreenHoldsTheTapBack() {
        val f = fake()
        f.touchFrom = f.startedAt + 100
        f.touchUntil = f.startedAt + 6_000
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertTrue(f.taps.first().at >= f.touchUntil + 1_000)
        assertEquals(1, f.count("wait_touch"))
        assertEquals(1, f.count("log_touch_back"))
        val held = fake { touchFrom = startedAt }
        assertTrue(play(held).ends(StopReason.TOUCH_BUSY, "10").f.taps.isEmpty())
    }

    @Test fun nameIsReadForThreeSecondsAfterAFinger() {
        fun held(nameBack: Long) = fake(LabyrinthScreen.TEAM) {
            touchFrom = startedAt + 100
            touchUntil = startedAt + 5_000
            change = { s, ms -> s.copy(names = s.screen != LabyrinthScreen.TEAM || ms !in 1_000..nameBack) }
        }
        val back = held(8_000)
        assertEquals(1, play(back).ends(StopReason.LABY_DONE, "1", "30").starts.size)
        val gone = held(60_000)
        play(gone).ends(StopReason.LABY_NAME)
        assertTrue(gone.taps.isEmpty() && gone.elapsed in 9_000..10_000)
    }

    @Test fun lateWindowEventIsUndoneByThreeSurePictures() {
        fun stale(scene: Scene) = maze(1_000L to scene) {
            staleGate = true
            awayFrom = startedAt + 10_000
            entry = entry!! + (30_000L to junction())
        }
        val f = stale(walking)
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(1, f.traces("reopened"))
        assertTrue(f.awayUntil - f.awayFrom in 1_800..2_500)
        val unsure = stale(unknown)
        play(unsure) { bot -> unsure.onSleep = { if (unsure.elapsed > 25_000) bot.stop() } }.ends(StopReason.USER)
        assertEquals(0, unsure.traces("reopened"))
    }

    @Test fun leavingTheGameMovesEveryClock() {
        fun away(f: FakeLabyrinth, from: Long, ms: Long) = f.apply {
            awayFrom = startedAt + from
            awayUntil = startedAt + from + ms
        }
        val done = arrayOf("1", "30")
        val entering = away(fake(LabyrinthScreen.TEAM), 700, 60_000)
        play(entering).ends(StopReason.LABY_DONE, *done)
        val assign = away(fake(LabyrinthScreen.TEAM) { assignFor = 900_000 }, 100_000, 400_000)
        play(assign).ends(StopReason.LABY_DONE, *done)
        for (scene in listOf(walking, Scene(null, moving = true), unknown, battle, Scene(LabyrinthScreen.CONNECTION))) {
            val limit = when (scene.screen) {
                LabyrinthScreen.EXPLORE -> 40_000L
                LabyrinthScreen.BATTLE -> 50_000L
                LabyrinthScreen.CONNECTION -> 50_000L
                else -> if (scene.moving) 50_000L else 20_000L
            }
            val f = maze(1_000L to walking, 500L to scene)
            f.entry = f.entry!! + (limit + 200_000 to f.junction())
            away(f, 10_000, 200_000)
            play(f, LabyrinthSettings(camp = false, battleMinutes = 1)).ends(StopReason.LABY_DONE, if (scene == battle) "2" else "1", "30")
            assertEquals(1, f.count("wait_battle_game"))
            assertEquals(1, f.count("log_battle_game_back"))
            assertTrue(f.elapsed > 200_000)
        }
        val twice = maze(1_000L to walking)
        twice.entry = twice.entry!! + (270_000L to twice.junction())
        away(twice, 40_000, 200_000)
        assertTrue(play(twice).ends(StopReason.LABY_DONE, *done).stats.last().minutes < twice.elapsed / 60_000.0 - 3.3)
    }

    @Test fun leavingDuringAPictureOrRightBeforeATapSendsNoTap() {
        fun left(at: Int, hook: FakeLabyrinth.(() -> Unit) -> Unit): FakeLabyrinth {
            val f = lost("free") {
                pausesWhileAway = true
                awayScene = Scene(LabyrinthScreen.CAMP_TOPIC)
                var looks = 0
                hook {
                    if (++looks == at) {
                        awayFrom = clock.t
                        awayUntil = clock.t + 5_000
                    }
                }
            }
            play(f).ends(StopReason.LABY_LOST_LEFT)
            assertEquals(0, f.traces("screen camp_topic"))
            assertEquals(1, f.count("wait_battle_game"))
            return f
        }
        for (at in 1..60) left(at) { onGrab = it }
        for (at in 1..30) left(at) { onTouchLook = it }
    }

    @Test fun stopDuringTheLastPictureBeforeATapSendsNoTap() {
        val calm = lost("free")
        play(calm).ends(StopReason.LABY_LOST_LEFT)
        for (tapAt in calm.taps.map { it.at }) {
            val f = lost("free")
            play(f) { bot -> f.onGrab = { if (f.clock.t == tapAt) bot.stop() } }.ends(StopReason.USER)
            assertEquals(calm.taps.count { it.at < tapAt }, f.taps.size)
        }
    }

    @Test fun lostAccessibilityEndsWithoutPictures() {
        val f = fake {
            awayFrom = startedAt + 5_000
            awayPackage = ForegroundGate.NO_SERVICE
        }
        play(f).ends(StopReason.A11Y_DISCONNECTED)
        assertEquals(emptyList<String>(), f.diagTags)
    }

    @Test fun oneStopInABattleEndsAtOnce() {
        for (twice in listOf(false, true)) {
            val f = maze(1_000L to battle)
            var stoppedAt = 0L
            val r = play(f) { bot ->
                f.onSleep = {
                    if (f.elapsed > 8_000 && stoppedAt == 0L) {
                        stoppedAt = f.clock.t
                        if (twice) bot.stopNow() else bot.stop()
                    }
                }
            }.ends(StopReason.USER)
            assertTrue(f.clock.t - stoppedAt <= 200)
            assertTrue(r.f.taps.all { it.at <= stoppedAt })
        }
    }

    @Test fun oneStopAfterATapWaitsForItsProofAndTapsNothingMore() {
        val f = fake { onTap = { if (it.scene.screen == LabyrinthScreen.AREA_SELECT) show(it.scene, 1_000L to Scene(LabyrinthScreen.TEAM)) } }
        val run = play(f) { bot ->
            val slow = f.onTap!!
            f.onTap = {
                slow(it)
                bot.stop()
            }
        }.ends(StopReason.USER)
        assertEquals(1, run.f.taps.size)
        assertTrue(f.clock.t - f.taps.single().at in 1_000..1_300)
        assertEquals(1, f.count("log_forge_stop_requested"))
        assertEquals(1, f.traces("ms after Select Team ("))
    }

    @Test fun oneStopAfterStartWaitsUntilTheLabyrinthIsLoaded() {
        val f = fake(LabyrinthScreen.TEAM)
        play(f) { bot -> f.onTap = { bot.stop() } }.ends(StopReason.USER)
        assertEquals(1, f.taps.size)
        assertEquals(1, f.count("log_laby_entered"))
    }

    @Test fun twoStopsAfterATapEndAtOnce() {
        for (start in listOf(LabyrinthScreen.AREA_SELECT, LabyrinthScreen.TEAM)) {
            val f = fake(start) { frozen = setOf(LabyrinthScreen.AREA_SELECT) }
            play(f) { bot -> f.onTap = { bot.stopNow() } }.ends(StopReason.USER)
            assertEquals(1, f.taps.size)
            assertTrue(f.clock.t - f.taps.single().at <= 200)
        }
    }

    @Test fun stopWhileThePlayerSetsTheTeamOrTheGameIsAway() {
        for (away in listOf(false, true)) for (twice in listOf(false, true)) {
            val f = fake(LabyrinthScreen.TEAM) {
                assignFor = 900_000
                if (away) awayFrom = startedAt + 50_000
            }
            play(f) { bot -> f.onSleep = { if (f.elapsed > 100_000) if (twice) bot.stopNow() else bot.stop() } }.ends(StopReason.USER)
            assertEquals(1, f.taps.size)
            assertTrue(f.elapsed <= 100_400)
        }
    }

    @Test fun tapPlaceUnderThePanelStops() {
        val f = fake { panel = IntRect(780, 470, 120, 60) }
        assertTrue(play(f).ends(StopReason.TAP_FAILED).f.taps.isEmpty())
        val beside = fake { panel = LabyrinthLayout.panelSafeZone(baseW).let { IntRect(it.x0, it.y0, it.x1 - it.x0, it.y1 - it.y0) } }
        play(beside, LabyrinthSettings(camp = false, tapOffset = true)).ends(StopReason.LABY_DONE, "1", "30")
    }

    @Test fun randomOffsetStaysInsideTheScatterAndOffMeansExact() {
        val exact = fake()
        play(exact).ends(StopReason.LABY_DONE, "1", "30")
        val select = LabyrinthLayout.SELECT_TEAM
        assertEquals(Pair(820.0, 496.0), exact.taps.first().let { Pair(it.x, it.y) })
        assertEquals(Pair(475.0, 265.0), exact.taps.first { it.scene.bubble != null && exact.compassTap(it) == null }.let { Pair(it.x, it.y) })
        assertEquals(Pair(478.0, 288.0), exact.taps.first { it.scene.portal != null }.let { Pair(it.x, it.y) })
        val places = (1..20).map { seed ->
            val f = fake()
            play(f, LabyrinthSettings(camp = false, tapOffset = true), seed)
            f.taps.first().let { Pair(it.x, it.y) }
        }
        assertTrue(places.toSet().size > 10)
        assertTrue(places.all { abs(it.first - select.x) <= select.spread.first && abs(it.second - select.y) <= select.spread.second })
    }

    @Test fun autoIsCheckedAgainAndTurnedBackOn() {
        val f = maze(1_000L to walking)
        f.entry = f.entry!! + (40_000L to f.junction())
        var switched = false
        f.onSleep = {
            if (f.elapsed > 10_000 && !switched) {
                switched = true
                f.auto = false
            }
        }
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertEquals(2, f.count("log_laby_auto_on"))
    }

    @Test fun autoIconThatLooksStillForAMomentIsNotTapped() {
        for (same in 1..2) for (every in 4..9) {
            val f = maze(1_000L to walking) {
                auto = true
                iconSteps = { n -> n - n / every * same - minOf(n % every, same) }
            }
            f.entry = f.entry!! + (40_000L to f.junction())
            play(f).ends(StopReason.LABY_DONE, "1", "30")
            assertTrue(f.auto)
            assertEquals(0, f.count("log_laby_auto_on"))
        }
    }

    @Test fun autoIsTurnedOnOnlyOnceEveryPictureOfItsIconIsTheSame() {
        for (phase in 0..5) {
            val f = maze(1_000L to walking) { iconStill = { if (it < 40) (it + phase) / 6 else 9 } }
            f.entry = f.entry!! + (40_000L to f.junction())
            play(f).ends(StopReason.LABY_DONE, "1", "30")
            assertEquals(1, f.count("log_laby_auto_on"))
            assertTrue(f.taps.first { f.inside(it, FakeLabyrinth.AUTO_BOX) }.picture.number > 40)
        }
    }

    /** The turning icon looks the same again about every 0.5 s: seen as off, the tap would turn Auto off. */
    @Test fun turningAutoIconIsNeverReadAsOffWithSlowCaptures() {
        fun ring(at: Long, turnMs: Int) = ShortArray(400).also { cells ->
            val first = (at % turnMs * 100 / turnMs).toInt()
            for (i in 0 until 15) cells[(first + i) % 100] = 1
        }
        for (captureMs in listOf(10, 100, 200, 350, 600)) for (turnMs in listOf(450, 500, 550)) {
            val what = "capture $captureMs ms, turn $turnMs ms"
            var on = 0
            for (seed in 0 until 40) {
                val f = maze(1_000L to walking) {
                    auto = true
                    onGrab = { clock.t += captureMs * (100L + seed % 7 * 3) / 100 }
                    turningIconAt = { ring(it + seed * 13, turnMs) }
                }
                play(f, seed = seed) { bot -> f.onSleep = { if (f.elapsed > 35_000) bot.stop() } }.ends(StopReason.USER)
                assertEquals("$what, seed $seed", 0, f.traces("stands still: off") + f.count("log_laby_auto_on"))
                assertTrue("$what, seed $seed", f.auto)
                if (f.traces("turns: on") > 0) on++
            }
            assertTrue("$what: on in $on of 40", on > 36)
        }
    }

    @Test fun autoIconThatIsNeitherTurningNorStillIsNotTapped() {
        val f = maze(1_000L to walking) { iconSteps = { it / 6 } }
        f.entry = f.entry!! + (40_000L to f.junction())
        f.auto = true
        play(f).ends(StopReason.LABY_DONE, "1", "30")
        assertTrue(f.auto)
        assertEquals(0, f.count("log_laby_auto_on"))
        assertTrue(f.traces("Auto button unsure") > 0)
    }

    /** No neighbouring pictures differ enough, but the last one is far from the first. */
    @Test fun autoIconThatTurnsTooSlowlyForNeighbouringPicturesIsNotReadAsOff() {
        for (seed in 0 until 20) {
            val f = maze(1_000L to walking) {
                auto = true
                onGrab = { clock.t += 200 }
                turningIconAt = { at -> ShortArray(400) { i -> if ((i - at / 200).mod(100L) < 15 && i < 100) 1 else 0 } }
            }
            play(f, seed = seed) { bot -> f.onSleep = { if (f.elapsed > 35_000) bot.stop() } }.ends(StopReason.USER)
            assertEquals("seed $seed", 0, f.traces("stands still: off") + f.traces("turns: on") + f.count("log_laby_auto_on"))
            assertTrue("seed $seed", f.auto && f.traces("Auto button unsure") > 0)
        }
    }

    @Test fun turningBattleAutoIconIsNeverTapped() {
        for (seed in 1..60) {
            val f = maze(1_000L to battle, 400_000L + seed * 50 to walking) {
                battleAuto = true
                iconTurn = 300L + seed * 10
            }
            f.entry = f.entry!! + (1_000L to f.junction())
            play(f, seed = seed)
            assertEquals(emptyList<SentTap>(), f.tapsOn(LabyrinthScreen.BATTLE).filter { it.scene.battleAuto })
        }
    }

    @Test fun battleAutoIsTappedOnlyAfterItStayedOffForAWhile() {
        val f = maze(1_000L to battle, 20_000L to walking)
        f.entry = f.entry!! + (1_000L to f.junction())
        play(f).ends(StopReason.LABY_DONE, "2", "30")
        val tapAt = f.tapsOn(LabyrinthScreen.BATTLE).first().at
        val looks = f.grabs.filter { it in tapAt - 1_500..tapAt }.zipWithNext().filter { (a, b) -> b - a <= 170 }
        assertTrue("$looks", looks.size >= 5 && looks.last().second - looks.first().first >= 600)
        val (seenFirst, seenAgain) = f.battleAutoSeenOff
        assertTrue("$seenFirst $seenAgain", seenAgain - seenFirst >= 1_200)
    }

    @Test fun battleAutoTurnedOnByThePlayerDuringTheLooksIsNotTappedOff() {
        for (turn in 300L..700L step 40L) for (afterMs in 1_000L..3_000L step 40L) {
            var firstLook: Long? = null
            var turnedOnAt: Long? = null
            val f = maze(1_000L to battle, 20_000L to walking) { iconTurn = turn }
            f.entry = f.entry!! + (1_000L to f.junction())
            f.onGrab = {
                if (f.scene.screen == LabyrinthScreen.BATTLE && !f.battleAuto) {
                    val first = firstLook ?: f.clock.t.also { firstLook = it }
                    if (turnedOnAt == null && f.clock.t - first in afterMs..18_000) {
                        f.battleAuto = true
                        turnedOnAt = f.clock.t
                        f.touchFrom = f.clock.t
                        f.touchUntil = f.clock.t
                    }
                }
            }
            play(f).ends(StopReason.LABY_DONE, "2", "30")
            val firstBattleTaps = f.tapsOn(LabyrinthScreen.BATTLE).count { it.at - firstLook!! < 18_000 }
            assertEquals("$afterMs ms, $turn ms", if (turnedOnAt == null) 1 else 0, firstBattleTaps)
        }
    }

    @Test fun battleAutoTurnedOffByThePlayerComesBackWithin15Seconds() {
        val waits = (5_000L..15_000L step 500L).map { offAfterMs ->
            var battleSeen: Long? = null
            var offAt: Long? = null
            val f = maze(1_000L to battle, 40_000L to walking) { battleAuto = true }
            f.entry = f.entry!! + (1_000L to f.junction())
            f.onGrab = {
                if (f.scene.screen == LabyrinthScreen.BATTLE) {
                    val seen = battleSeen ?: f.clock.t.also { battleSeen = it }
                    if (offAt == null && f.clock.t - seen >= offAfterMs) {
                        f.battleAuto = false
                        offAt = f.clock.t
                    }
                }
            }
            play(f).ends(StopReason.LABY_DONE, "2", "30")
            f.tapsOn(LabyrinthScreen.BATTLE).first().at - offAt!!
        }
        assertTrue("$waits", waits.max() in 9_000L..15_000L)
    }

    @Test fun moraleIsReadAgainBeforeTheClearPortal() {
        val left = play(lost("free")).ends(StopReason.LABY_LOST_LEFT)
        assertEquals(27, left.stats.last().morale)
        val unread = lost("free") { change = { s, _ -> if (s.portal != null) s.copy(morale = null) else s } }
        val before = play(unread).ends(StopReason.LABY_LOST_LEFT)
        assertEquals(40, before.stats.last().morale)
    }

    @Test fun unexpectedErrorIsReportedOnce() {
        val f = fake { change = { _, ms -> if (ms > 500) error("broken picture") else Scene(LabyrinthScreen.AREA_SELECT, names = false) } }
        val errors = ArrayList<Throwable>()
        val bot = LabyrinthBot(f.io, noCamp, vision = f.vision, onError = { errors.add(it) })
        assertEquals(StopReason.UNEXPECTED, bot.run())
        assertTrue(bot.failed)
        assertEquals(1, errors.size)
        assertEquals(listOf("dump:error"), f.diagTags)
    }

    @Test fun reasonsThatMeanAnErrorAreMarkedSo() {
        val good = setOf(StopReason.LABY_DONE, StopReason.LABY_LOST_LEFT)
        assertEquals(good, StopReason.entries.filter { it.name.startsWith("LABY_") && !it.isError }.toSet())
    }
}
