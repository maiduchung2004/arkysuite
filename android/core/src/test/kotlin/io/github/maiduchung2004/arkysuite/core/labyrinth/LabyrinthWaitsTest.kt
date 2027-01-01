package io.github.maiduchung2004.arkysuite.core.labyrinth

import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.random.Random

class LabyrinthWaitsTest {
    @get:Rule
    val timeout: Timeout = Timeout.seconds(60)

    private class Site(
        val button: String, val reason: StopReason, val args: List<String>, val settings: LabyrinthSettings = PLAIN,
        val world: () -> FakeLabyrinth = { FakeLabyrinth() },
    )

    private class Cover(val button: String, val nth: Int, val scene: Scene, val ms: Long, val tapLands: Boolean = false)

    private class Blink(val button: String, val every: Long, val gap: Long, val name: String, val change: (Scene) -> Scene) {
        override fun toString() = "$button, $name for $gap of every $every ms"
    }

    private class Run(val f: FakeLabyrinth, val bot: LabyrinthBot, val reason: StopReason, val taps: List<Pair<String, Long>>) {
        fun at(button: String): List<Long> = taps.filter { it.first == button }.map { it.second }
        val endedAt: Long get() = f.clock.t
        val ending get() = reason to bot.stopArgs
    }

    private fun play(
        f: FakeLabyrinth, settings: LabyrinthSettings = PLAIN, ignored: Map<String, Int> = emptyMap(), late: Map<String, Long> = emptyMap(),
        cover: Cover? = null, blink: Blink? = null, watch: (LabyrinthBot, (String) -> List<Long>) -> Unit = { _, _ -> },
    ): Run {
        val table = TapTable(f.baseW, settings)
        val taps = ArrayList<Pair<String, Long>>()
        var over: Pair<Long, Scene>? = null
        var blinking: Scene? = null
        f.nextCover = { over.also { over = null } }
        if (blink != null) f.change = { scene, _ ->
            val from = taps.firstOrNull { it.first == blink.button }?.second
            val hidden = from != null && f.scene === blinking && (f.clock.t - from) % blink.every >= blink.every - blink.gap
            if (hidden) blink.change(scene) else scene
        }
        f.tapFate = { tap ->
            val name = listOfNotNull(tap.picture.kind?.id, table.nameOf(tap, f.count("log_laby_retry") > 0)).joinToString(" ")
            taps.add(name to tap.at)
            if (name == blink?.button && blinking == null) blinking = f.scene
            val nth = taps.count { it.first == name }
            val covered = cover?.takeIf { it.button == name && it.nth == nth }
            covered?.let { over = it.ms to it.scene }
            if (covered?.tapLands == false || nth <= (ignored[name] ?: 0)) TapFate.IGNORED else TapFate.LANDS
        }
        f.onTap = { tap ->
            val name = taps.last().first
            val nth = taps.count { it.first == name }
            late[name]?.takeIf { nth > (ignored[name] ?: 0) }?.let { f.answerLate(tap.scene, it) }
        }
        val bot = LabyrinthBot(f.io, settings, vision = f.vision, random = Random(7))
        watch(bot) { name -> taps.filter { it.first == name }.map { it.second } }
        val run = Run(f, bot, bot.run(), taps)
        assertEquals(emptyList<String>(), f.forbidden)
        return run
    }

    private fun play(site: Site, ignored: Int = 0, late: Long? = null, cover: Cover? = null, blink: Blink? = null): Run =
        play(site.world(), site.settings, mapOf(site.button to ignored), late?.let { mapOf(site.button to it) }.orEmpty(), cover, blink)

    private fun Run.story(): String =
        "$reason ${bot.stopArgs}\n" + f.logs.takeLast(25).joinToString("\n") { "${it.wallMs % 1_000_000} ${it.key} ${it.args}" }

    private fun assertApart(told: String, times: List<Long>, gap: Long = WAIT) =
        assertTrue("$told: $times", times.zipWithNext { a, b -> b - a }.all { it in gap..gap + SLACK })

    private fun assertOneWaitOrALittleMore(told: String, times: List<Long>, latest: Long = LATEST) =
        assertTrue("$told: $times", times.zipWithNext { a, b -> b - a }.all { it in WAIT..WAIT + latest })

    private fun assertTook(told: String, from: Long, to: Long, limit: Long) =
        assertTrue("$told: ${to - from}", to - from in limit..limit + SLACK)

    @Test fun ignoredTapIsRepeatedUntilItWorks() {
        for (site in SITES) for (lost in 1..2) {
            val normal = play(site)
            val run = play(site, ignored = lost)
            assertEquals("${site.button} $lost\n${run.story()}", normal.ending, run.ending)
            assertApart(site.button, run.at(site.button).take(lost + 1))
        }
    }

    @Test fun threeIgnoredTapsStopWithTheKnownReason() {
        for (site in SITES) {
            val run = play(site, ignored = NEVER)
            assertEquals("${site.button}\n${run.story()}", site.reason to site.args, run.ending)
            val taps = run.at(site.button)
            assertEquals(site.button, RunWaits.TAPS, taps.size)
            assertApart(site.button, taps + run.endedAt)
            assertEquals(site.button, run.taps.last().first)
        }
    }

    @Test fun screenThatLeavesLateAfterTheLastTapIsASuccess() {
        for (site in SITES) for (late in listOf(1_500L, WAIT - 800L)) {
            val run = play(site, ignored = 2, late = late)
            assertEquals("${site.button} $late\n${run.story()}", play(site).ending, run.ending)
        }
    }

    @Test fun thirdTapGetsItsAnswerWaitAfterAShortMessageOrALongCover() {
        for (site in SITES.filter { it.button in listOf("N", TapTable.PORTAL) }) for ((scene, ms) in listOf(LOST to GLIMPSE, DARK to 16_000L)) {
            val cover = Cover(site.button, 3, scene, ms, tapLands = true)
            val worked = play(site, ignored = 2, late = WAIT - 1_000L, cover = cover)
            assertEquals("${site.button} $ms\n${worked.story()}", play(site).ending, worked.ending)
            assertEquals(site.button, 3, worked.at(site.button).take(3).size)
            val lost = play(site, ignored = NEVER, cover = Cover(site.button, 3, scene, ms))
            assertEquals("${site.button} $ms\n${lost.story()}", site.reason to site.args, lost.ending)
            assertEquals(site.button, RunWaits.TAPS, lost.at(site.button).size)
            assertTrue(site.button, lost.endedAt - lost.at(site.button).last() >= WAIT)
        }
    }

    @Test fun slowAnswerWithinTheWaitGetsNoSecondTap() {
        for (site in SITES) {
            val run = play(site, late = WAIT - 600L)
            val normal = play(site)
            assertEquals("${site.button}\n${run.story()}", normal.ending, run.ending)
            assertEquals(site.button, normal.at(site.button).size, run.at(site.button).size)
        }
    }

    @Test fun selectTeamThatLeavesThroughAnUnknownPictureIsASuccess() {
        for (late in listOf(1_900L, WAIT - 50L)) {
            val f = FakeLabyrinth().apply { change = { s, ms -> if (s.screen == LabyrinthScreen.TEAM && ms < 1_500) DARK else s } }
            val run = play(f, late = mapOf(TapTable.SELECT_TEAM to late))
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            assertEquals(1, run.at(TapTable.SELECT_TEAM).size)
        }
    }

    @Test fun talkIsTriedThreeTimesThenTheRouteGoesOn() {
        for ((lost, talked) in listOf(0 to 1, 1 to 2, 2 to 3, NEVER to 3)) {
            val run = play(FakeLabyrinth(), ignored = mapOf(TapTable.NPC to lost))
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            assertEquals(talked, run.at(TapTable.NPC).size)
            val gaps = run.at(TapTable.NPC).zipWithNext { a, b -> b - a }
            assertTrue("$gaps", gaps.take(1).all { it >= LabyrinthBot.NPC_WAKE_WAIT + LabyrinthBot.SETTLE_DEFAULT && it < WAIT })
            assertTrue("$gaps", gaps.drop(1).all { it >= WAIT })
            assertEquals(1, run.f.count("log_laby_talk_npc"))
            assertEquals(if (lost == NEVER) 1 else 0, run.f.count("log_laby_npc_no_new_talk"))
        }
    }

    @Test fun secondTalkTapComesOnlyWithoutAnAnswerOnTheUncoveredBubbleAndNotAfterStop() {
        assertEquals(1, play(FakeLabyrinth(), late = mapOf(TapTable.NPC to 400L)).at(TapTable.NPC).size)

        val covered = play(FakeLabyrinth(), cover = Cover(TapTable.NPC, 1, WINDOW, 5_000L))
        assertEquals(covered.story(), StopReason.LABY_DONE, covered.reason)
        val (first, second) = covered.at(TapTable.NPC)
        assertTrue("${second - first}", second - first > 5_000L)

        val f = FakeLabyrinth()
        val stopped = play(f, ignored = mapOf(TapTable.NPC to NEVER)) { bot, at ->
            f.onSleep = { if (at(TapTable.NPC).isNotEmpty()) bot.stop() }
        }
        assertEquals(stopped.story(), StopReason.USER, stopped.reason)
        assertEquals(1, stopped.at(TapTable.NPC).size)
    }

    @Test fun campButtonIsTappedOncePerJunctionThreeTimesInAll() {
        for ((lost, tapped) in listOf(1 to 2, 2 to 3, NEVER to 3)) {
            val run = play(FakeLabyrinth(), CAMPING, ignored = mapOf(TapTable.CAMP to lost))
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            assertEquals(tapped, run.at(TapTable.CAMP).size)
            assertEquals(if (lost == NEVER) 0 else 1, run.at("camping ${TapTable.POPUP_CONFIRM}").size)
            assertEquals(minOf(lost, 3), run.f.count("log_laby_tent_unavailable"))
        }
    }

    @Test fun exitPinIsTappedThreeTimesWithALookForThePortalBetween() {
        for ((lost, tapped) in listOf(1 to 2, 2 to 3, NEVER to 3)) {
            val run = play(lostWorld(), ignored = mapOf(TapTable.PIN to lost))
            assertEquals(run.story(), if (lost == NEVER) StopReason.LABY_NO_EXIT else StopReason.LABY_LOST_LEFT, run.reason)
            assertEquals(tapped, run.at(TapTable.PIN).size)
            assertEquals(minOf(lost, 3), run.f.count("log_laby_pin_no_popup"))
        }
    }

    @Test fun nothingIsTappedWhileAWindowCoversTheScreenAndTheRunGoesOn() {
        for (site in SITES) {
            val run = play(site, cover = Cover(site.button, 1, WINDOW, 14_000L))
            val first = run.at(site.button).first()
            assertEquals(site.button, emptyList<Pair<String, Long>>(), run.taps.filter { it.second in first + 1..first + 14_000 })
            if (site.button != TapTable.RETRY_CONFIRM) assertEquals("${site.button}\n${run.story()}", play(site).ending, run.ending)
        }
    }

    @Test fun windowOverTheRetryQuestionCountsAsAUsedRetry() {
        val run = play(lostWorld(), cover = Cover(TapTable.RETRY_CONFIRM, 1, WINDOW, 14_000L))
        assertEquals(1, run.f.count("log_laby_retry"))
        assertEquals(1, run.at(TapTable.RETRY_CONFIRM).size)
    }

    @Test fun unknownWindowStopsAfter60Seconds() {
        val run = play(FakeLabyrinth(), cover = Cover("N", 2, WINDOW, FOREVER))
        assertEquals(StopReason.LABY_UNKNOWN_POPUP to emptyList<String>(), run.ending)
        assertTook("window", run.at("N")[1], run.endedAt, RunWaits.UNKNOWN_WAIT)
        assertEquals("N", run.taps.last().first)
    }

    @Test fun unknownPictureAfterSkipTutorialMayStayFor30Seconds() {
        val short = play(tutorialWorld(), cover = Cover(TapTable.SKIP_TUTORIAL, 1, DARK, 28_000L, tapLands = true))
        assertEquals(short.story(), StopReason.LABY_DONE, short.reason)
        assertEquals(1, short.at(TapTable.SKIP_TUTORIAL).size)
        val long = play(tutorialWorld(), cover = Cover(TapTable.SKIP_TUTORIAL, 1, DARK, FOREVER))
        assertEquals(StopReason.LABY_UNKNOWN_POPUP, long.reason)
        assertTook("tutorial", long.at(TapTable.SKIP_TUTORIAL).single(), long.endedAt, 30_000)
    }

    @Test fun unknownScreenStopsAfter60SecondsStillOrMoving() {
        val limit = RunWaits.UNKNOWN_WAIT
        for (scene in listOf(DARK, DARK.copy(moving = true))) {
            val short = play(FakeLabyrinth(), cover = Cover(TapTable.SKIP, 1, scene, limit - 3_000))
            assertEquals(short.story(), StopReason.LABY_DONE, short.reason)
            val long = play(FakeLabyrinth(), cover = Cover(TapTable.SKIP, 1, scene, FOREVER))
            assertEquals(StopReason.LABY_UNKNOWN_SCREEN to listOf("60"), long.ending)
            assertTook("$scene", long.at(TapTable.SKIP).single(), long.endedAt, limit)
        }
    }

    private fun shortBlinks(site: Site): List<Blink> {
        val changes = listOf(
            "dark" to { _: Scene -> DARK }, "unknown window" to { _: Scene -> WINDOW }, "message" to { _: Scene -> LOST },
        ) + when (site.button) {
            "N" -> listOf("no compass" to { s: Scene -> s.copy(compass = emptySet()) })
            TapTable.PORTAL -> listOf("no label" to { s: Scene -> s.copy(portal = null) })
            else -> emptyList()
        }
        val periods = if (site.button == TapTable.NPC) listOf(4_000L) else listOf(2_000L, 4_000L)
        return changes.flatMap { (name, change) -> periods.map { Blink(site.button, it, GLIMPSE, name, change) } }
    }

    @Test fun buttonThatVanishesForAMomentGetsItsSecondTapAfterTheAnswerWait() {
        for (site in SITES + GOES_ON) for (blink in shortBlinks(site)) {
            val lost = if (site.button == TapTable.NPC) 2 else 1
            val run = play(site, ignored = lost, blink = blink)
            assertEquals("$blink\n${run.story()}", play(site).ending, run.ending)
            val latest = if (site.button == TapTable.PIN) LATEST + AUTO_CHECK else LATEST
            if (site.button != TapTable.CAMP) assertOneWaitOrALittleMore("$blink", run.at(site.button).drop(lost - 1).take(2), latest)
        }
    }

    @Test fun buttonThatVanishesForAMomentGetsThreeTapsThenTheKnownReason() {
        for (site in SITES) for (blink in shortBlinks(site)) {
            val run = play(site, ignored = NEVER, blink = blink)
            assertEquals("$blink\n${run.story()}", site.reason to site.args, run.ending)
            assertEquals("$blink", RunWaits.TAPS, run.at(site.button).size)
            assertOneWaitOrALittleMore("$blink", run.at(site.button) + run.endedAt)
        }
        for (site in GOES_ON) for (blink in shortBlinks(site)) {
            val run = play(site, ignored = NEVER, blink = blink)
            assertEquals("$blink\n${run.story()}", site.reason, run.reason)
            assertEquals("$blink", RunWaits.TAPS, run.at(site.button).size)
        }
    }

    @Test fun buttonThatKeepsVanishingForLongerStopsAfter60Seconds() {
        val noLabel = { s: Scene -> s.copy(portal = null) }
        val reasons = mapOf(
            "N" to StopReason.LABY_JUNCTION_UNSETTLED, TapTable.PORTAL to StopReason.LABY_TARGET_MOVING,
            TapTable.CLEAR to StopReason.LABY_CLEAR_STUCK, TapTable.TAP_CLOSE to StopReason.LABY_POPUP_STUCK,
        )
        for (site in SITES) {
            val dark = Blink(site.button, 3_000L, 1_000L, "dark") { DARK }
            val blinks = if (site.button == TapTable.PORTAL) listOf(dark, Blink(site.button, 3_000L, 1_000L, "no label", noLabel)) else listOf(dark)
            for (blink in blinks) {
                val run = play(site, ignored = NEVER, blink = blink)
                val took = run.endedAt - run.at(site.button).first()
                val told = "$blink: $took ms\n${run.story()}"
                when (site.button) {
                    TapTable.START -> assertEquals(told, StopReason.LABY_ENTRY_TIMEOUT, run.reason)
                    TapTable.SKIP_TUTORIAL -> assertEquals(told, StopReason.LABY_UNKNOWN_POPUP, run.reason)
                    "camping ${TapTable.POPUP_CONFIRM}" -> assertEquals(told, StopReason.LABY_DONE, run.reason)
                    TapTable.RETRY, TapTable.RETRY_CONFIRM, "waypoint ${TapTable.POPUP_CONFIRM}" -> assertTrue(told, run.reason.isError)
                    else -> {
                        assertEquals(told, reasons[site.button] ?: StopReason.LABY_STATIC, run.reason)
                        assertTrue(told, took >= 57_000)
                    }
                }
                assertTrue(told, took < 60_000 + LATEST)
            }
        }
    }

    @Test fun backButtonOfTheCampThatKeepsVanishingStopsAfter60Seconds() {
        for (lost in listOf(0, NEVER)) {
            val f = FakeLabyrinth().apply { topicsGood = { false } }
            val blink = Blink(TapTable.CAMP_BACK, 3_000L, 1_000L, "dark") { DARK }
            val run = play(f, CAMPING, ignored = mapOf(TapTable.CAMP_BACK to lost), blink = blink)
            assertEquals(run.story(), if (lost == 0) StopReason.LABY_DONE else StopReason.LABY_STATIC, run.reason)
            if (lost != 0) assertTrue(run.endedAt - run.at(TapTable.CAMP_BACK).first() < 60_000 + LATEST)
        }
    }

    @Test fun talkCampAndPinGoOnAfter60SecondsOfAButtonThatKeepsVanishing() {
        for (site in GOES_ON) {
            val run = play(site, ignored = NEVER, blink = Blink(site.button, 5_000L, 1_000L, "dark") { DARK })
            assertEquals("${site.button}\n${run.story()}", site.reason, run.reason)
            assertEquals(site.button, RunWaits.TAPS, run.at(site.button).size)
            assertTrue(site.button, run.at(site.button).zipWithNext { a, b -> b - a }.all { it < 90_000 })
        }
    }

    @Test fun unknownWindowThatLetsTheButtonThroughForAMomentStillStops() {
        for (button in listOf("N", TapTable.PORTAL, TapTable.SKIP, TapTable.CLEAR)) {
            val run = play(SITES.first { it.button == button }, ignored = NEVER, blink = Blink(button, 4_000L, 3_800L, "window") { WINDOW })
            assertTrue("$button\n${run.story()}", run.reason.isError)
            assertTrue("$button ${run.at(button)} ${run.endedAt}", run.endedAt - run.at(button).first() < RunWaits.UNKNOWN_WAIT + 35_000)
        }
    }

    @Test fun stopDuringAWaitForABlinkingButtonEndsTheRunSoon() {
        for (button in listOf("N", TapTable.PORTAL)) for ((gap, limit) in listOf(200L to 5_000L, 1_000L to 15_000L)) {
            val f = FakeLabyrinth()
            var pressed = 0L
            val run = play(f, ignored = mapOf(button to NEVER), blink = Blink(button, 3_000L, gap, "dark") { DARK }) { bot, at ->
                f.onSleep = {
                    if (pressed == 0L && at(button).any { f.clock.t - it > 1_000 }) {
                        pressed = f.clock.t
                        bot.stop()
                    }
                }
            }
            assertEquals("$button $gap\n${run.story()}", StopReason.USER, run.reason)
            assertEquals(button, 1, run.at(button).size)
            assertTrue("$button $gap: ${run.endedAt - pressed}", run.endedAt - pressed < limit)
        }
    }

    @Test fun corridorWithDarkMomentsStillStopsAfter60Seconds() {
        val run = play(started(CORRIDOR, FOREVER), blink = Blink(TapTable.AUTO, 2_000L, 200L, "dark") { DARK })
        assertEquals(run.story(), StopReason.LABY_NO_JUNCTION, run.reason)
        assertTrue(run.endedAt - run.at(TapTable.AUTO).first() < 60_000 + LATEST)
    }

    @Test fun tapToCloseAtAnotherPlaceIsAnotherWindowAndIsTappedAtOnce() {
        for (dy in listOf(0, -30)) {
            val site = SITES.first { it.button == TapTable.TAP_CLOSE }
            val elsewhere = Blink(site.button, 1, 1, "moved") { if (it.screen == LabyrinthScreen.TAP_CLOSE) it.copy(shift = Pair(0, dy)) else it }
            val run = play(site, cover = Cover(site.button, 1, DARK, 400L), blink = elsewhere)
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            val (first, second) = run.at(site.button)
            if (dy == 0) assertTook("same place", first, second, WAIT) else assertTrue("${second - first}", second - first < 2_000)
        }
    }

    @Test fun shortFlashesOfAnotherWindowKeepTheTapCountOfTapToClose() {
        val site = SITES.first { it.button == TapTable.TAP_CLOSE }
        for (gap in listOf(600L, 700L)) {
            val run = play(site, ignored = NEVER, blink = Blink(site.button, 1_500L, gap, "window") { WINDOW })
            assertEquals("$gap\n${run.story()}", site.reason, run.reason)
            assertEquals("$gap", RunWaits.TAPS, run.at(site.button).size)
        }
    }

    @Test fun deadConnectionThatShowsTheGameAfterEveryTapStopsAfter60Seconds() {
        for (button in listOf("N", TapTable.PORTAL, TapTable.CLEAR, TapTable.RESULT_CONFIRM)) for (shows in listOf(500L, 2_000L, 5_000L, 8_000L)) {
            val f = FakeLabyrinth()
            val run = play(f, ignored = mapOf(button to NEVER, TapTable.RECONNECT to NEVER)) { _, at ->
                f.change = { scene, _ ->
                    val back = at(TapTable.RECONNECT).lastOrNull()?.let { it + shows } ?: at(button).firstOrNull()?.let { it + 500 }
                    if (back != null && f.clock.t >= back) LOST else scene
                }
            }
            assertEquals("$button $shows\n${run.story()}", StopReason.LABY_CONNECTION, run.reason)
            val taps = run.at(TapTable.RECONNECT)
            assertTrue("$button $shows $taps", taps.zipWithNext { a, b -> b - a }.all { it >= WAIT })
            assertTrue("$button $shows: ${run.endedAt - taps.first()}", run.endedAt - taps.first() - 60_000 in 0..shows + LATEST)
        }
    }

    @Test fun timeUnderTheSpinnerDoesNotEndTheLoss() {
        val f = FakeLabyrinth(LabyrinthScreen.TEAM)
        f.entry = listOf(1_000L to CORRIDOR, 2_000L to LOST) +
            (1..8).flatMap { listOf(2_000L to DARK, 8_000L to CORRIDOR, 10_000L to LOST) } + (2_000L to f.junction())
        val run = play(f)
        assertEquals(run.story(), StopReason.LABY_CONNECTION, run.reason)
        assertTrue(run.story(), run.endedAt - run.at(TapTable.RECONNECT).first() < 60_000 + 20_000 + LATEST)
    }

    @Test fun oneLongRestCountsAsOneSecondWithoutTheMessage() {
        val loss = LabyrinthBot.Loss(0, 0)
        for (second in 1..14) loss.look(second * 4_000L, inSight = true)
        assertFalse(loss.over)
        loss.look(60_000L, inSight = true)
        assertTrue(loss.over)
    }

    @Test fun messageTooShortToTapRestartsNoLimit() {
        val pictures = listOf(
            Triple(DARK, StopReason.LABY_UNKNOWN_SCREEN, 60_000L), Triple(DARK.copy(moving = true), StopReason.LABY_UNKNOWN_SCREEN, 60_000L),
            Triple(CORRIDOR, StopReason.LABY_NO_JUNCTION, 60_000L),
        )
        for ((picture, reason, limit) in pictures) {
            val f = FakeLabyrinth(LabyrinthScreen.TEAM)
            f.entry = listOf(1_000L to CORRIDOR, 3_000L to picture) + (1..60).flatMap { listOf(2_000L to LOST, GLIMPSE to picture) }
            val run = play(f)
            assertEquals("$picture\n${run.story()}", reason to listOf("${limit / 1000}"), run.ending)
            assertTrue(run.story(), run.endedAt - run.at(TapTable.START).single() < 4_000 + limit + LATEST)
            assertEquals(emptyList<Long>(), run.at(TapTable.RECONNECT))
            assertEquals(0, f.count("log_battle_connection_lost"))
        }
    }

    @Test fun messageAfterCancelOfAPaidRetryStillEndsWithThatReason() {
        val f = lostWorld().apply { questionFree = false }
        val run = play(f, cover = Cover(TapTable.RETRY_CANCEL, 1, LOST, 20_000L))
        assertEquals(run.story(), StopReason.LABY_RETRY_NOT_FREE, run.reason)
        assertEquals(emptyList<Long>(), run.at(TapTable.RECONNECT))
    }

    @Test fun messageAfterStopIsNotTapped() {
        for (button in listOf("N", TapTable.PORTAL, TapTable.CLEAR)) {
            val f = SITES.first { it.button == button }.world()
            val run = play(f, ignored = mapOf(button to NEVER)) { bot, at ->
                f.onSleep = { if (at(button).any { f.clock.t - it > 1_000 }) bot.stop() }
                f.change = { scene, _ -> if (at(button).any { f.clock.t - it > 1_200 }) LOST else scene }
            }
            assertEquals("$button\n${run.story()}", StopReason.USER, run.reason)
            assertEquals(button, emptyList<Long>(), run.at(TapTable.RECONNECT))
        }
    }

    @Test fun messageThatKeepsComingBackIsTappedEvery5SecondsFor60Seconds() {
        for (away in listOf(300L, 500L)) {
            val f = FakeLabyrinth(LabyrinthScreen.TEAM)
            f.entry = listOf(1_000L to f.junction()) + (1..60).flatMap { listOf(away to LOST, 3_000L to f.junction()) }
            val run = play(f)
            assertEquals(run.story(), StopReason.LABY_CONNECTION, run.reason)
            val taps = run.at(TapTable.RECONNECT)
            assertTrue("$taps", taps.zipWithNext { a, b -> b - a }.all { it >= WAIT })
            assertTrue("${run.endedAt - taps.first()}", run.endedAt - taps.first() < 60_000 + 2 * LATEST)
        }
    }

    @Test fun messageThatComesBackWithin15SecondsIsTheSameLoss() {
        for ((away, reason) in listOf(14_000L to StopReason.LABY_CONNECTION, 16_000L to StopReason.LABY_DONE)) {
            val f = FakeLabyrinth(LabyrinthScreen.TEAM)
            val battle = Scene(LabyrinthScreen.BATTLE)
            f.entry = listOf(1_000L to battle, 2_000L to LOST) + (1..5).flatMap { listOf(3_000L to battle, away to LOST) } +
                listOf(3_000L to battle, away to f.junction())
            val run = play(f)
            assertEquals("$away\n${run.story()}", reason, run.reason)
            val taps = run.at(TapTable.RECONNECT)
            if (reason == StopReason.LABY_DONE) assertEquals(6, taps.size)
            else assertTrue("${run.endedAt - taps.first()}", run.endedAt - taps.first() - 4 * (away + 3_000) in -LATEST..LATEST)
        }
    }

    @Test fun messageThatGoesAwayBeforeTheTapIsNoLoss() {
        val f = FakeLabyrinth(LabyrinthScreen.TEAM)
        f.entry = listOf(1_000L to CORRIDOR, 10_000L to LOST, 300L to CORRIDOR, 2_000L to LOST, 8_000L to f.junction())
        val run = play(f)
        assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
        assertEquals(1, f.count("log_battle_connection_lost"))
        val taps = run.at(TapTable.RECONNECT)
        assertEquals("$taps", 2, taps.size)
        assertTook("message", taps[0], taps[1], RunWaits.CONNECTION_TAP_EVERY)
        assertTrue(run.story(), taps[0] - run.at(TapTable.START).first() < 13_300 + LATEST)
    }

    @Test fun lostConnectionIsTappedEvery5SecondsAndTheRunGoesOn() {
        for (site in SITES) {
            val run = play(site, cover = Cover(site.button, 1, LOST, 48_000L))
            assertEquals("${site.button}\n${run.story()}", play(site).ending, run.ending)
            val taps = run.at(TapTable.RECONNECT)
            assertTrue("${site.button} $taps", taps.size in 9..10)
            assertTrue(site.button, taps.first() - run.at(site.button).first() < 1_000)
            assertApart(site.button, taps, RunWaits.CONNECTION_TAP_EVERY)
            assertEquals(1, run.f.count("log_battle_reconnected"))
        }
    }

    @Test fun connectionThatStaysLostStopsAfter60Seconds() {
        for (site in SITES) {
            val run = play(site, cover = Cover(site.button, 1, LOST, FOREVER))
            assertEquals("${site.button}\n${run.story()}", StopReason.LABY_CONNECTION to emptyList<String>(), run.ending)
            assertTook(site.button, run.at(site.button).first(), run.endedAt, 60_000)
        }
    }

    @Test fun afterTheMessageAMovingBattleGoesOnAndAStillOneStopsAfter30Seconds() {
        val pictures = listOf(
            Triple(DARK.copy(moving = true), 200_000L, StopReason.LABY_DONE), Triple(DARK.copy(moving = true), FOREVER, StopReason.BATTLE_TIMEOUT),
            Triple(DARK, 28_000L, StopReason.LABY_DONE), Triple(DARK, FOREVER, StopReason.LABY_CONNECTION),
        )
        for ((picture, ms, reason) in pictures) {
            val f = FakeLabyrinth(LabyrinthScreen.TEAM)
            f.entry = listOf(1_000L to Scene(LabyrinthScreen.BATTLE), 5_000L to LOST, 4_000L to picture, ms to f.junction())
            val run = play(f)
            assertEquals("$picture $ms\n${run.story()}", reason, run.reason)
            assertEquals(if (reason == StopReason.LABY_CONNECTION) 0 else 1, f.count("log_battle_reconnected"))
            assertEquals(1, run.at(TapTable.RECONNECT).size)
            if (reason == StopReason.LABY_CONNECTION) assertTook("still", run.at(TapTable.RECONNECT).single() + 3_000, run.endedAt, 30_000)
        }
    }

    @Test fun tapsLostBeforeTheMessageDoNotCountAfterIt() {
        for (site in SITES.filter { it.button !in SPENDING }) {
            val run = play(site, ignored = 2, cover = Cover(site.button, 3, LOST, 20_000L))
            assertEquals("${site.button}\n${run.story()}", play(site).ending, run.ending)
        }
    }

    @Test fun tapThatWorkedBeforeTheMessageIsNotSentAgain() {
        for (site in SITES.filter { it.button in listOf("N", TapTable.SELECT_TEAM) }) for (late in listOf(300L, 1_500L, WAIT - 500L)) {
            val run = play(site, late = late, cover = Cover(site.button, 1, LOST, 8_000L, tapLands = true))
            assertEquals("${site.button} $late\n${run.story()}", play(site).ending, run.ending)
            if (site.button == "N") assertEquals(run.story(), play(site).at("N").size, run.at("N").size)
        }
    }

    @Test fun spendingTapsAreCountedAcrossTheMessage() {
        for (site in SITES.filter { it.button in SPENDING }) {
            val run = play(site, ignored = NEVER, cover = Cover(site.button, 2, LOST, 20_000L))
            assertEquals("${site.button}\n${run.story()}", site.reason to site.args, run.ending)
            assertEquals(site.button, 3, run.at(site.button).size)
        }
    }

    @Test fun freeRetryCountsWhenTheQuestionIsGoneAfterTheMessage() {
        val run = play(lostWorld(), cover = Cover(TapTable.RETRY_CONFIRM, 1, LOST, 10_000L, tapLands = true))
        assertEquals(run.story(), StopReason.LABY_LOST_LEFT, run.reason)
        assertEquals(1, run.at(TapTable.RETRY_CONFIRM).size)
        assertEquals(1, run.f.count("log_laby_retry"))
    }

    @Test fun dimTeamSetupIsLoadingAndNeverTapped() {
        val dim = Scene(LabyrinthScreen.TEAM, team = 95)
        val short = play(started(dim, 28_000L))
        assertEquals(short.story(), StopReason.LABY_DONE, short.reason)
        val long = play(started(dim, FOREVER))
        for (run in listOf(short, long)) assertEquals(1, run.at(TapTable.START).size)
        assertEquals(StopReason.LABY_ENTRY_TIMEOUT, long.reason)
        assertTook("dim", long.at(TapTable.START).single(), long.endedAt, RunWaits.UNKNOWN_WAIT)
    }

    @Test fun otherTeamOrUnreadNamesAreNeverStarted() {
        for (scene in listOf(Scene(LabyrinthScreen.TEAM, team = 140), Scene(LabyrinthScreen.TEAM, names = false), DARK)) {
            val run = play(started(scene, FOREVER))
            assertEquals(StopReason.LABY_ENTRY_TIMEOUT, run.reason)
            assertEquals(1, run.at(TapTable.START).size)
            assertTook("$scene", run.at(TapTable.START).single(), run.endedAt, RunWaits.UNKNOWN_WAIT)
        }
    }

    @Test fun brightTeamSetupThatLoadsLateGetsOneTap() {
        for (ms in listOf(500L, 1_800L, WAIT - 300L)) {
            val run = play(started(Scene(LabyrinthScreen.TEAM), ms))
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            assertEquals(1, run.at(TapTable.START).size)
        }
    }

    @Test fun windowOverTheTeamSetupStopsAfter60Seconds() {
        val run = play(started(WINDOW, FOREVER))
        assertEquals(StopReason.LABY_ENTRY_TIMEOUT, run.reason)
        assertEquals(1, run.at(TapTable.START).size)
        assertTook("window", run.at(TapTable.START).single(), run.endedAt, RunWaits.UNKNOWN_WAIT)
    }

    @Test fun stopDuringTheWaitMeansNoSecondTap() {
        for (button in listOf(TapTable.START, TapTable.RETRY, TapTable.RETRY_CONFIRM, TapTable.PORTAL)) {
            val f = SITES.first { it.button == button }.world()
            val run = play(f, ignored = mapOf(button to NEVER)) { bot, at ->
                f.onSleep = { if (at(button).any { f.clock.t - it > WAIT - 1_000L }) bot.stop() }
            }
            assertEquals("$button\n${run.story()}", StopReason.USER, run.reason)
            assertEquals(button, 1, run.at(button).size)
        }
    }

    @Test fun gameAwayUsesUpNoWait() {
        for (leaves in listOf(500L, 1_500L, WAIT - 500L)) {
            val f = started(Scene(LabyrinthScreen.TEAM), WAIT - 300L)
            f.pausesWhileAway = true
            val run = play(f) { _, at ->
                f.onSleep = {
                    at(TapTable.START).firstOrNull()?.takeIf { f.awayFrom == Long.MAX_VALUE && f.clock.t - it > leaves }?.let {
                        f.awayFrom = f.clock.t
                        f.awayUntil = f.clock.t + 80_000
                    }
                }
            }
            assertEquals(run.story(), StopReason.LABY_DONE, run.reason)
            assertEquals(1, run.at(TapTable.START).size)
        }
    }

    private companion object {
        const val NEVER = 99
        const val FOREVER = 900_000L
        const val WAIT = RunWaits.ANSWER_WAIT
        const val SLACK = 2_000L
        const val LATEST = 4_000L
        /** Before the second tap on the pin the map is closed, the Auto icon read (6 gaps of 0.6 s at most) and the map opened again. */
        const val AUTO_CHECK = 3_600L
        const val GLIMPSE = 200L
        val SPENDING = setOf(TapTable.START, TapTable.RETRY_CONFIRM)
        val PLAIN = LabyrinthSettings(camp = false)
        val CAMPING = LabyrinthSettings(campMorale = 40)
        val DARK = Scene(null)
        val LOST = Scene(LabyrinthScreen.CONNECTION)
        val CORRIDOR = Scene(LabyrinthScreen.EXPLORE, morale = 40)
        val WINDOW = Scene(LabyrinthScreen.POPUP, kind = LabyrinthPopup.OTHER)

        fun lostWorld(kind: String = FakeLabyrinth.FREE) = FakeLabyrinth(LabyrinthScreen.TEAM).apply { losses.add(kind) }

        fun tutorialWorld() = FakeLabyrinth().apply { tutorial = true }

        fun started(shown: Scene, ms: Long) = FakeLabyrinth(LabyrinthScreen.TEAM).apply {
            afterStart = listOf(0L to shown, ms to DARK, 1_000L to junction())
        }

        fun stuck(button: String, what: String, settings: LabyrinthSettings = PLAIN, world: () -> FakeLabyrinth = { FakeLabyrinth() }) =
            Site(button, StopReason.LABY_STUCK, listOf(what, "3"), settings, world)

        val SITES = listOf(
            stuck(TapTable.SELECT_TEAM, "Select Team"),
            Site(TapTable.START, StopReason.LABY_ENTRY_TIMEOUT, emptyList()),
            stuck(TapTable.SKIP_TUTORIAL, "Skip Tutorial", world = ::tutorialWorld),
            stuck(TapTable.SKIP, "Skip"),
            stuck(TapTable.SKIP_CONFIRM, "Confirm"),
            Site(TapTable.TAP_CLOSE, StopReason.LABY_POPUP_STUCK, emptyList()) {
                FakeLabyrinth(LabyrinthScreen.TEAM).apply { entry = listOf(1_000L to Scene(LabyrinthScreen.TAP_CLOSE)) }
            },
            stuck("N", "N"),
            stuck(TapTable.PORTAL, "Clear Portal"),
            stuck("portal ${TapTable.POPUP_CONFIRM}", "Stop Exploring"),
            Site(TapTable.CLEAR, StopReason.LABY_CLEAR_STUCK, emptyList()),
            stuck(TapTable.RESULT_CONFIRM, "Confirm"),
            stuck(TapTable.RETRY, "Retry", world = ::lostWorld),
            stuck(TapTable.RETRY_CONFIRM, "Confirm (Free)", world = ::lostWorld),
            stuck(TapTable.MINIMAP, "@what_laby_minimap", world = ::lostWorld),
            stuck("waypoint ${TapTable.POPUP_CONFIRM}", "Confirm", world = ::lostWorld),
            stuck(TapTable.LEAVE, "Leave") { lostWorld(FakeLabyrinth.PAID) },
            stuck("camping ${TapTable.POPUP_CONFIRM}", "Confirm", CAMPING),
        )
        val GOES_ON = listOf(
            Site(TapTable.NPC, StopReason.LABY_DONE, emptyList()),
            Site(TapTable.CAMP, StopReason.LABY_DONE, emptyList(), CAMPING),
            Site(TapTable.PIN, StopReason.LABY_NO_EXIT, emptyList(), world = ::lostWorld),
        )
    }
}
