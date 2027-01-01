package io.github.maiduchung2004.arkysuite.core.forge

import io.github.maiduchung2004.arkysuite.core.bot.RunWaits
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.vision.VisionFixtures
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.io.File
import java.time.ZoneOffset
import kotlin.random.Random

class ForgeWaitsTest {
    @get:Rule
    val timeout: Timeout = Timeout.seconds(180)

    private class Step(
        val button: String, val counted: (ForgeStats) -> Int, val reason: StopReason = StopReason.FORGE_NO_EFFECT,
        val hiddenReason: StopReason? = null, val countedWithoutIt: Int = 0, val settings: ForgeSettings = PLAIN,
        val setup: (IdleForgeBot) -> Unit = {},
        val prepare: (FakeForge) -> Unit = {}, val game: (Boolean) -> FakeForge,
    )

    private class Hiding(val name: String, val screen: String, val ms: Long, val limit: Long, val reason: StopReason)

    private class Played(val g: FakeForge, val bot: IdleForgeBot, val reason: StopReason?, val broken: String?, val began: Long) {
        val taps: List<Pair<String, Long>> = g.acts().map { it.substringBefore(' ') }.zip(g.times)
        val lasted: Long = g.clock.t - began
        fun at(button: String): List<Long> = taps.filter { it.first == button }.map { it.second }
        fun fine(): Boolean = broken == null && g.violations.isEmpty() && g.bannerTaps.isEmpty()
        override fun toString() = "$reason ${bot.stopArgs} ${bot.stats} ${broken.orEmpty()} ${g.violations} " +
            taps.joinToString { (name, at) -> "$name ${(at - began) / 1000.0}" }
    }

    private fun play(g: FakeForge, settings: ForgeSettings = PLAIN, setup: (IdleForgeBot) -> Unit = {},
                     goal: (FakeForge) -> Boolean = { false }, each: (FakeForge, IdleForgeBot) -> Unit = { _, _ -> }): Played {
        lateinit var bot: IdleForgeBot
        val began = g.clock.t
        val before = g.onTime
        g.onTime = {
            before()
            each(g, bot)
            if (!bot.stopRequested && goal(g)) bot.stop()
            if (g.clock.t - began > RUN_LIMIT) throw AssertionError("the run did not end")
        }
        bot = IdleForgeBot(g.io, g.vision, settings, Random(7), dayStore = MemoryDayStore(), zone = ZoneOffset.UTC)
        setup(bot)
        return try {
            Played(g, bot, bot.run(), null, began)
        } catch (e: AssertionError) {
            Played(g, bot, null, e.message, began)
        }
    }

    private fun play(step: Step, wide: Boolean, goal: (FakeForge) -> Boolean = { false }, settings: ForgeSettings = step.settings,
                     prepare: (FakeForge) -> Unit = {}, each: (FakeForge, IdleForgeBot) -> Unit = { _, _ -> }): Played {
        val g = step.game(wide)
        step.prepare(g)
        prepare(g)
        return play(g, settings, step.setup, goal, each)
    }

    private fun tapped(g: FakeForge, button: String): List<Long> =
        g.clicks.indices.filter { g.clicks[it].second.substringBefore(' ') == button }.map { g.times[it] }

    private fun finished(button: String): (FakeForge) -> Boolean = { g ->
        g.state == "main" && g.cover == null && tapped(g, button).isNotEmpty() &&
            g.clock.t - maxOf(g.times.last(), g.shownAt) >= QUIET
    }

    private fun ignoring(button: String, times: Int): (FakeForge) -> Unit = { g ->
        g.ignores = { it == button && tapped(g, button).size < times }
    }

    private fun apart(times: List<Long>, gap: Long = RunWaits.ANSWER_WAIT): Boolean =
        times.zipWithNext().all { (a, b) -> b - a in gap until gap + SLACK }

    private class Report {
        private val wrong = ArrayList<String>()
        private var checks = 0
        fun check(ok: Boolean, what: String, played: Any) {
            checks++
            if (!ok) wrong.add("$what: $played")
        }
        fun close(atLeast: Int) {
            assertTrue("${wrong.size} of $checks\n" + wrong.joinToString("\n"), wrong.isEmpty())
            assertTrue("only $checks checks", checks >= atLeast)
        }
    }

    private fun everyStep(body: Report.(Step, Boolean, String) -> Unit) {
        val report = Report()
        for (wide in listOf(false, true)) for (step in STEPS) report.body(step, wide, "${step.button}${if (wide) " wide" else ""}")
        report.close(STEPS.size * 2)
    }

    @Test
    fun theCommonValues() = assertEquals(listOf(3L, 2_500L, 15_000L, 30_000L, 60_000L, 60_000L), listOf(RunWaits.TAPS.toLong(),
        RunWaits.ANSWER_WAIT, RunWaits.SAME_LOSS, RunWaits.STILL_WAIT, RunWaits.UNKNOWN_WAIT,
        RunWaits.CONNECTION_WAIT))

    @Test
    fun ignoredTaps_areRepeatedUntilOneWorks() = everyStep { step, wide, name ->
        for (ignored in 0 until RunWaits.TAPS) {
            val p = play(step, wide, finished(step.button), prepare = ignoring(step.button, ignored))
            val taps = p.at(step.button)
            check(p.reason == StopReason.USER && p.fine() && taps.size == ignored + 1 && apart(taps) && step.counted(p.bot.stats) == 1,
                "$name: $ignored ignored", p)
        }
    }

    @Test
    fun everyTapIgnored_stopsAfterTheLastWait() = everyStep { step, wide, name ->
        val p = play(step, wide, prepare = ignoring(step.button, NEVER))
        val taps = p.at(step.button)
        check(p.reason == step.reason && p.fine() && taps.size == RunWaits.TAPS && apart(taps + p.g.clock.t) &&
            p.taps.last().first == step.button && p.bot.stopArgs.lastOrNull() in listOf("${RunWaits.TAPS}", "@log_forge_scr_levelup") &&
            step.counted(p.bot.stats) == step.countedWithoutIt, name, p)
    }

    @Test
    fun leavingLateAfterTheLastTap_isASuccess() = everyStep { step, wide, name ->
        var worked = false
        val p = play(step, wide, finished(step.button), prepare = ignoring(step.button, NEVER)) { g, _ ->
            val taps = tapped(g, step.button)
            if (!worked && taps.size == RunWaits.TAPS && g.clock.t - taps.last() >= RunWaits.ANSWER_WAIT - 300L) {
                worked = true
                g.ignores = { false }
                g.answerLate()
            }
        }
        check(worked && p.reason == StopReason.USER && p.fine() && p.at(step.button).size == RunWaits.TAPS &&
            step.counted(p.bot.stats) == 1, name, p)
    }

    private fun hiddenAfterTheTap(step: Step, screen: String, ms: Long, works: Boolean): (FakeForge) -> Unit = { g ->
        var hidden = false
        g.ignores = { !works && it == step.button && !hidden }
        g.afterTap = {
            if (it == step.button && !hidden) {
                hidden = true
                g.hide(screen, ms)
            }
        }
    }

    @Test
    fun hiddenAfterTheTap_waitsWithoutTappingAndGoesOn() = everyStep { step, wide, name ->
        for (how in HIDINGS) for (works in listOf(true, false)) {
            val unknown = how.screen != "connection"
            val ms = if (step.button == "retry_confirm" && unknown) minOf(how.ms, IdleForgeBot.CHALLENGE_WAIT - 3_000) else how.ms
            val p = play(step, wide, finished(step.button), prepare = hiddenAfterTheTap(step, how.screen, ms, works))
            val taps = p.at(step.button)
            val early = p.taps.filter { (button, at) -> button != "connection" && at > taps.first() && at < taps.first() + ms }
            check(p.reason == StopReason.USER && p.fine() && early.isEmpty() && taps.size == (if (works) 1 else 2) &&
                step.counted(p.bot.stats) == 1, "$name: ${how.name}, the tap ${if (works) "worked" else "was lost"}", p)
        }
    }

    @Test
    fun hiddenForGood_stopsAtTheLimit() = everyStep { step, wide, name ->
        for (how in HIDINGS) {
            val p = play(step, wide, prepare = hiddenAfterTheTap(step, how.screen, FOR_GOOD, false))
            val taps = p.at(step.button)
            val again = p.at("connection")
            val reason = step.hiddenReason?.takeIf { how.screen != "connection" } ?: how.reason
            check(p.reason == reason && p.fine() && taps.size == 1 && p.g.clock.t - taps.first() in how.limit until how.limit + LATE &&
                again.size == (if (how.screen == "connection") 12 else 0) && apart(again, RunWaits.CONNECTION_TAP_EVERY), "$name: ${how.name} for good", p)
        }
    }

    @Test
    fun connectionLostAtEveryPicture_goesOnWhereItWas() = everyStep { step, wide, name ->
        val pictures = play(step, wide, finished(step.button)).g.grabs
        for (at in 2 until pictures) {
            var hidden = false
            val p = play(step, wide, finished(step.button), prepare = { g ->
                g.onGrab = {
                    if (it == at) {
                        hidden = true
                        g.hide("connection", 7_000)
                    }
                }
            })
            check(hidden && p.reason == StopReason.USER && p.fine() && step.counted(p.bot.stats) == 1 && p.at("connection").size == 2 &&
                p.at(step.button).size <= (if (step.button in OPENING) 2 else 1), "$name: picture $at of $pictures", p)
        }
    }

    @Test
    fun aTapInterruptedByTheMessage_isNoFailedTap() = everyStep { step, wide, name ->
        val p = play(step, wide, prepare = { g ->
            hiddenAfterTheTap(step, "connection", 7_000, false)(g)
            g.ignores = { it == step.button }
        })
        val spends = step.button == "sell_all" || step.button == "buy"
        check(p.reason == step.reason && p.fine() && step.counted(p.bot.stats) == step.countedWithoutIt &&
            p.at(step.button).size == (if (spends) RunWaits.TAPS else RunWaits.TAPS + 1), name, p)
    }

    private fun shows(g: FakeForge, screen: String?) = g.hide(screen ?: "unknown", if (screen == null) 0 else FOR_GOOD)

    @Test
    fun deadConnection_withTheForgeInSightAfterEveryTap_stops() {
        val report = Report()
        for (wide in listOf(false, true)) for (every in listOf(0.3, 15.0, 60.0)) for (spinner in listOf(0L, 8_000L, 16_000L)) {
            val hidden = if (spinner == 16_000L) "countdown" else "unknown"
            for ((clear, full) in listOf(0L, 300L, 1_000L, 5_000L).flatMap { listOf(it to false, it to true) }) {
                val g = FakeForge(full = full, wide = wide)
                val began = g.clock.t
                var first = 0L
                var answered = 0
                g.ignores = { true }
                g.onGrab = {
                    val taps = tapped(g, "connection")
                    val since = taps.lastOrNull()?.let { g.clock.t - it }
                    if (since == null) {
                        if (g.clock.t - began >= 1_000) {
                            if (first == 0L) first = g.clock.t
                            shows(g, "connection")
                        }
                    } else if (answered < taps.size) {
                        answered = taps.size
                        shows(g, null)
                    } else shows(g, if (since >= clear + spinner) "connection" else if (since >= clear) hidden else null)
                }
                val p = play(g, ForgeSettings(checkEverySec = every))
                report.check(p.reason == StopReason.FORGE_CONNECTION && p.fine() && g.clock.t - first in 60_000L..(if (spinner == 16_000L) 85_000L else 75_000L) &&
                    p.at("connection").zipWithNext().all { (a, b) -> b - a >= RunWaits.CONNECTION_TAP_EVERY },
                    "in sight for $clear ms, $hidden $spinner ms, storage full $full, look every $every s", p)
            }
        }
        report.close(144)
    }

    @Test
    fun twoLosses_withWorkInBetween_areNotOne() {
        val report = Report()
        for (every in listOf(0.3, 60.0)) {
            for ((away, spinner) in listOf(20_000L to 0L, 30_000L to 12_000L, 5_000L to 0L, 17_000L to 12_000L)) {
                val g = FakeForge()
                val began = g.clock.t
                g.onGrab = {
                    val at = g.clock.t - began
                    shows(g, when {
                        it > 1 && at < 41_000 || at in 41_000 + away until 81_000 + away -> "connection"
                        at in 43_000 until 43_000 + spinner -> "unknown"
                        else -> null
                    })
                }
                val p = play(g, ForgeSettings(checkEverySec = every), goal = { g.clock.t - began > 90_000 + away })
                val oneLoss = away - spinner < RunWaits.SAME_LOSS
                report.check(p.fine() && p.reason == (if (oneLoss) StopReason.FORGE_CONNECTION else StopReason.USER) &&
                    (!oneLoss || p.g.clock.t - p.taps.first().second in 59_000L..62_000L),
                    "${away - spinner} ms of forge and $spinner ms of spinner between two messages, look every $every s", p)
            }
        }
        report.close(8)
    }

    @Test
    fun afterTheMessage_theToolLooksEverySecondFor15Seconds() {
        val report = Report()
        val games = mapOf<String, (Boolean) -> FakeForge>("no work" to { w -> FakeForge(wide = w) },
            "mission" to { w -> FakeForge(missions = listOf(0L), wide = w) }, "fever" to { w -> FakeForge(fever = "100", wide = w) })
        for ((name, game) in games) for (wide in listOf(false, true)) {
            val g = game(wide)
            val began = g.clock.t
            val looks = ArrayList<Long>()
            g.onGrab = {
                looks += g.clock.t
                shows(g, if (it > 1 && g.count("connection") == 0) "connection" else null)
            }
            val p = play(g, ForgeSettings(checkEverySec = 60.0), goal = { g.clock.t - began > 100_000 })
            val lost = p.at("connection").single()
            val rests = looks.filter { it > lost }.zipWithNext { a, b -> a - lost to b - a }
            report.check(p.reason == StopReason.USER && p.fine() && rests.filter { it.first < 14_000 }.all { it.second < 1_200 } &&
                rests.any { it.second > 59_000 } && rests.size < 70, "$name wide $wide", "$rests $p")
        }
        report.close(6)
    }

    @Test
    fun aMessageGoneBeforeItsTap_isNoLoss() = everyStep { step, wide, name ->
        var before = 0
        play(step, wide, prepare = { g ->
            ignoring(step.button, NEVER)(g)
            g.afterTap = { if (it == step.button && before == 0) before = g.grabs }
        })
        for (shown in listOf(60L, 500L)) {
            var lost = false
            var blinked = false
            val p = play(step, wide, prepare = { g ->
                ignoring(step.button, NEVER)(g)
                g.onGrab = {
                    if (!lost && it == before - 1) {
                        lost = true
                        shows(g, "connection")
                    } else if (lost && g.cover == "connection" && !blinked && g.count("connection") == 1) shows(g, null)
                    else if (!blinked && tapped(g, step.button).any { at -> g.clock.t - at >= 300 }) {
                        blinked = true
                        g.hide("connection", shown)
                    }
                }
            })
            val taps = p.at(step.button)
            check(lost && blinked && p.reason == step.reason && p.fine() && taps.size == RunWaits.TAPS && apart(taps.drop(1)) &&
                p.at("connection").size == 1 && step.counted(p.bot.stats) == step.countedWithoutIt, "$name: shown for $shown ms", p)
        }
    }

    @Test
    fun onePictureLikeTheMessage_changesNothing() {
        val g = FakeForge()
        val began = g.clock.t
        var last = 0L
        var seen = 0
        g.onGrab = {
            val turn = (g.clock.t - began) / 10_000
            if (turn > last) {
                last = turn
                seen++
                g.hide("connection", 60)
            }
        }
        val quiet = play(g, goal = { g.clock.t - began > 181_000 })
        assertEquals("$quiet", StopReason.USER, quiet.reason)
        assertTrue("$quiet", quiet.fine() && quiet.taps.isEmpty() && seen == 18 && !g.hasLog("log_battle_connection_lost"))
        everyStep { step, wide, name ->
            val normal = play(step, wide, finished(step.button))
            for (at in 2 until normal.g.grabs) {
                val p = play(step, wide, finished(step.button), prepare = { f -> f.onGrab = { if (it == at) f.hide("connection", 60) } })
                check(p.reason == StopReason.USER && p.fine() && step.counted(p.bot.stats) == 1 &&
                    p.taps.map { it.first } == normal.taps.map { it.first }, "$name: picture $at of ${normal.g.grabs}", p)
            }
        }
    }

    @Test
    fun anAnswerThatNeverComes_endsTheRun() = everyStep { step, wide, name ->
        val absent = if (step.button in RESULTS + "tap_close" + "retry_confirm" + "challenge_btn") 900L else 3_000L
        for ((hidden, clear) in listOf(10_000L to 140L, absent to 3_000L, 60L to 2_000L)) {
            val p = play(step, wide, prepare = { g ->
                ignoring(step.button, NEVER)(g)
                var hiddenTurn = -1L
                g.onGrab = {
                    tapped(g, step.button).firstOrNull()?.let {
                        val at = g.clock.t - it
                        if (at / (hidden + clear) > hiddenTurn) {
                            hiddenTurn = at / (hidden + clear)
                            g.hide("unknown", hidden)
                        }
                    }
                }
            })
            check(p.reason?.isError == true && p.fine() && p.at(step.button).size <= RunWaits.TAPS &&
                p.lasted <= RunWaits.TAPS * RunWaits.UNKNOWN_WAIT + 2 * IdleForgeBot.CHALLENGE_WAIT &&
                (step.button in RESULTS + "tap_close" || step.counted(p.bot.stats) == step.countedWithoutIt), "$name: hidden $hidden, seen $clear", p)
        }
    }

    @Test
    fun aButtonMissingOnOnePicture_doesNotStartTheTapsAgain() {
        val report = Report()
        for ((button, missing) in MISSING) for (wide in listOf(false, true)) for (number in 0..3) {
            val step = STEPS.single { it.button == button }
            val p = play(step, wide, prepare = { g ->
                ignoring(button, NEVER)(g)
                var back = {}
                var late = 0
                g.onGrab = {
                    back()
                    back = {}
                    if (tapped(g, button).lastOrNull()?.let { g.clock.t - it > RunWaits.ANSWER_WAIT - 100 } != true) late = 0
                    else if (late++ == number) back = missing(g)
                }
            })
            val taps = p.at(button)
            report.check(p.reason == step.reason && p.fine() && taps.size == RunWaits.TAPS && apart(taps),
                "$button missing on picture $number after the wait", p)
        }
        val step = STEPS.single { it.button == "request_card" }
        val p = play(step, false, prepare = { g ->
            ignoring(step.button, NEVER)(g)
            g.onGrab = { g.reqDone = if (tapped(g, step.button).isNotEmpty() && it % 14 < 3) 0 else 1 }
        })
        report.check(p.reason == step.reason && p.fine() && p.at(step.button).size == RunWaits.TAPS, "dots that blink", p)
        report.close(MISSING.size * 8 + 1)
    }

    @Test
    fun aPopupThatComesBack_keepsItsTaps() {
        val report = Report()
        for (button in listOf("tap_close") + RESULTS + "retry_confirm") for (wide in listOf(false, true))
        for ((times, dark) in listOf(1, 2, NEVER).flatMap { listOf(it to 100L, it to 900L) }) {
            val step = STEPS.single { it.button == button }
            val p = play(step, wide, finished(button), prepare = { g ->
                ignoring(button, times)(g)
                g.afterTap = { if (it == button && tapped(g, button).size <= times) g.hide("unknown", dark) }
            })
            val taps = p.at(button)
            val counted = step.counted(p.bot.stats)
            val ok = if (times < RunWaits.TAPS) p.reason == StopReason.USER && taps.size == times + 1 && counted == 1
                else p.reason == step.reason && taps.size == RunWaits.TAPS && p.g.clock.t - taps.last() >= RunWaits.ANSWER_WAIT &&
                    (counted == step.countedWithoutIt || button == "tap_close")
            report.check(ok && p.fine() && taps.zipWithNext().all { (a, b) -> b - a >= RunWaits.ANSWER_WAIT },
                "$button, $times times after $dark ms", p)
        }
        report.close(60)
    }

    @Test
    fun popupsInARow_eachGetTheirOwnTaps() {
        val report = Report()
        val popups = 4
        for (atTheStart in listOf(false, true)) for (dark in listOf("unknown", "moving")) for (lost in 0 until RunWaits.TAPS) {
            val g = FakeForge(state = if (atTheStart) "levelup" else "main", wide = atTheStart)
            if (!atTheStart) levelUpSoon(g)
            g.ignores = { it == "tap_close" && tapped(g, it).size % (lost + 1) != lost }
            g.afterTap = {
                val taps = tapped(g, it).size
                if (it == "tap_close" && taps % (lost + 1) == 0 && taps < popups * (lost + 1)) {
                    g.state = "levelup"
                    g.hide(dark, 2_500)
                }
            }
            val p = play(g, goal = finished("tap_close"))
            val each = p.at("tap_close").chunked(lost + 1)
            report.check(p.reason == StopReason.USER && p.fine() && each.size == popups && each.all { it.size == lost + 1 && apart(it) } &&
                each.zipWithNext().all { (a, b) -> b.first() - a.last() < RunWaits.ANSWER_WAIT + 500L + IdleForgeBot.POPUP_SETTLE },
                "$dark between, $lost taps lost on each, at the start $atTheStart", p)
        }
        report.close(12)
    }

    @Test
    fun aPopupThatAlwaysComesBack_endsTheRunAfterAMinute() {
        val report = Report()
        for (button in listOf("tap_close") + RESULTS + "retry_confirm") for (dark in listOf("unknown", "moving")) {
            val step = STEPS.single { it.button == button }
            val p = play(step, false, prepare = { g ->
                ignoring(button, NEVER)(g)
                g.afterTap = { if (it == button) g.hide(dark, 2_500) }
            })
            report.check(p.reason == step.reason && p.fine() && p.g.clock.t - p.at(button).first() in 59_000L..70_000L, "$button, $dark", p)
        }
        report.close(10)
    }

    @Test
    fun aResultPopupBackForAMoment_isCountedOnce() {
        val report = Report()
        for (step in STEPS.filter { it.button in RESULTS }) for (wide in listOf(false, true)) for (shown in 40L..1_500L step 40L) {
            var backAt: Long? = null
            val p = play(step, wide, finished(step.button), prepare = { g ->
                ignoring(step.button, 1)(g)
                g.afterTap = { if (it == step.button && tapped(g, it).size == 1) g.hide("unknown", 3_000) }
                g.onGrab = {
                    if (tapped(g, step.button).size == 1 && g.cover == null) {
                        val back = backAt ?: g.clock.t.also { at -> backAt = at }
                        if (g.clock.t - back >= shown) g.answerLate()
                    }
                }
            })
            report.check(p.reason == StopReason.USER && p.fine() && step.counted(p.bot.stats) == 1, "${step.button}, back for $shown ms", p)
        }
        report.close(200)
    }

    @Test
    fun aChallengeCutByALoss_isNoChallengeWithoutAFight() {
        val g = FakeForge(dots = 4, lit = true)
        val cuts = RunWaits.TAPS + 1
        var darkSince: Long? = null
        g.ignores = { it == "challenge_btn" && tapped(g, it).size < cuts }
        g.afterTap = {
            if (it == "challenge_btn" && tapped(g, it).size <= cuts) {
                darkSince = g.clock.t
                g.hide("unknown", 8_000)
            }
        }
        g.onGrab = {
            if (darkSince?.let { g.clock.t - it >= 8_000 } == true) {
                darkSince = null
                g.hide("connection", 1_000)
            }
        }
        val p = play(g, goal = finished("confirm"))
        assertTrue("$p", p.reason == StopReason.USER && p.fine() && p.bot.stats.challenges == 1 &&
            p.at("challenge_btn").size == cuts + 1 && p.at("connection").size == cuts)
    }

    private fun fight(secs: Long, unknownNowAndThen: Boolean, wide: Boolean) = FakeForge(state = "run", wide = wide).also { g ->
        val began = g.clock.t
        var turn = 0L
        g.onGrab = {
            val at = g.clock.t - began
            if (at >= secs) g.state = "main"
            else if (unknownNowAndThen && at / 7_000 > turn) {
                turn = at / 7_000
                g.hide("moving", 1_000)
            }
        }
    }

    @Test
    fun aFightWithoutAnEnd_stops() {
        val report = Report()
        for (wide in listOf(false, true)) {
            val whole = play(fight(FOR_GOOD, false, wide))
            report.check(whole.reason == StopReason.FORGE_CHALLENGE_STUCK && whole.fine() && whole.lasted in 40_000L..42_000L, "whole", whole)
            val broken = play(fight(FOR_GOOD, true, wide))
            report.check(broken.reason == StopReason.FORGE_CHALLENGE_STUCK && broken.fine() && broken.lasted in 100_000L..103_000L,
                "with an unknown picture now and then", broken)
            val ends = play(fight(90_000, true, wide), goal = { it.state == "main" && it.cover == null && it.clock.t - it.shownAt > 12_000 })
            report.check(ends.reason == StopReason.USER && ends.fine(), "the same for 90 s", ends)
        }
        val step = STEPS.single { it.button == "challenge_btn" }
        val p = play(step, false, prepare = { g ->
            ignoring(step.button, NEVER)(g)
            g.afterTap = { if (it == step.button) g.hide("unknown", 100) }
        })
        report.check(p.reason == step.reason && p.fine() && p.at(step.button).size == RunWaits.TAPS && p.bot.stats.challenges == 0,
            "Challenge without a fight three times in a row", p)
        val fought = play(FakeForge(dots = 4, lit = true, outcomes = listOf("success", "success"), winRearm = true).also { g ->
            g.ignores = { it == step.button && tapped(g, it).size % RunWaits.TAPS != RunWaits.TAPS - 1 }
            g.afterTap = { if (it == step.button && tapped(g, it).size % RunWaits.TAPS != 0) g.hide("unknown", 100) }
        }, goal = { tapped(it, "confirm").size == 2 && it.state == "main" })
        report.check(fought.reason == StopReason.USER && fought.fine() && fought.at(step.button).size == 2 * RunWaits.TAPS &&
            fought.bot.stats.challenges == 2, "a fight starts the count of Challenges without a fight again", fought)
        report.close(8)
    }

    @Test
    fun onePictureLikeTheMessage_beforeTheScreenIsMeasured_isNoLoss() {
        val report = Report()
        val pictures = play(FakeForge(state = "levelup", wide = true), goal = finished("tap_close")).g.grabs
        for (at in 1 until pictures) {
            val p = play(FakeForge(state = "levelup", wide = true).also { g -> g.onGrab = { if (it == at) g.hide("connection", 60) } },
                goal = finished("tap_close"))
            report.check(p.reason == StopReason.USER && p.fine() && p.taps.map { it.first } == listOf("tap_close"), "picture $at", p)
        }
        report.close(10)
    }

    @Test
    fun changedStorage_isNotSoldAgain() = everySpending("sell_all") { g ->
        g.sells = 1
        g.full = false
    }

    @Test
    fun changedCard_isNotBoughtAgain() = everySpending("buy") { it.answerLate() }

    private fun everySpending(button: String, change: (FakeForge) -> Unit) {
        val step = STEPS.single { it.button == button }
        val report = Report()
        for (wide in listOf(false, true)) {
            var changed = false
            val p = play(step, wide, finished(button), prepare = ignoring(button, NEVER)) { g, _ ->
                if (!changed && tapped(g, button).any { g.clock.t - it >= 2_000 }) {
                    changed = true
                    change(g)
                }
            }
            report.check(p.reason == StopReason.USER && p.fine() && p.at(button).size == 1 && step.counted(p.bot.stats) == 1, "changed", p)
            val stopped = play(step, wide, prepare = ignoring(button, NEVER)) { g, bot ->
                if (tapped(g, button).any { g.clock.t - it >= 2_000 }) bot.stop()
            }
            report.check(stopped.reason == step.reason && stopped.fine() && stopped.at(button).size == 1 &&
                step.counted(stopped.bot.stats) == 0, "Stop during the wait", stopped)
            val late = play(step, wide, settings = step.settings.copy(maxMinutes = 0.05), prepare = ignoring(button, NEVER))
            report.check(late.reason == step.reason && late.fine() && late.at(button).size == 1 && step.counted(late.bot.stats) == 0,
                "time is up during the wait", late)
        }
        report.close(6)
    }

    @Test
    fun aCardThatMovedBeforeTheTap_isNoPurchase() {
        val step = STEPS.single { it.button == "buy" }
        var arrowsSeen = false
        val p = play(step, false, prepare = { g ->
            ignoring("buy", NEVER)(g)
            g.onPriceArrows = { arrowsSeen = true }
            g.onGrab = { if (arrowsSeen && tapped(g, "buy").isEmpty()) g.cards[0] = FakeForge.Card(7, 1) }
        })
        assertEquals("$p", StopReason.FORGE_UPGRADE_NO_CHANGE, p.reason)
        assertEquals("$p", listOf(1, 0), listOf(p.at("buy").size, p.bot.stats.upgrades))
    }

    @Test
    fun oneDifferentPicture_orALostConnection_doesNotEndTheSale() {
        val step = STEPS.single { it.button == "sell_all" }
        val report = Report()
        for ((differs, message, ignored) in listOf(Triple(0, null, 1), Triple(1, null, 1), Triple(0, 1, 2), Triple(1, 2, 1),
                Triple(null, 1, 2))) {
            var picture = 0
            var soldTheChangedStorage = false
            val p = play(step, false, finished(step.button), prepare = { g ->
                ignoring(step.button, ignored)(g)
                g.afterTap = { if (it == step.button && g.cards.isNotEmpty()) soldTheChangedStorage = true }
                g.onGrab = {
                    if (g.state == "storage" && tapped(g, step.button).any { g.clock.t - it > RunWaits.ANSWER_WAIT }) {
                        g.cards = if (picture == differs) mutableListOf(FakeForge.Card(99, 0)) else mutableListOf()
                        if (picture == message) g.hide("connection", 3_000)
                        picture++
                    }
                }
            })
            report.check(!soldTheChangedStorage && p.reason == StopReason.USER && p.fine() && p.bot.stats.sold == 1 &&
                p.at(step.button).size == ignored + 1 &&
                p.at("connection").size == (if (message == null) 0 else 1), "picture $differs differs, message at $message", p)
        }
        report.close(5)
    }

    private fun hideOnceAt(startMs: Long, screen: String, ms: Long): (FakeForge) -> Unit = { g ->
        val at = g.clock.t + startMs
        g.onGrab = { if (g.hiddenAt == null && g.clock.t >= at) g.hide(screen, ms) }
    }

    @Test
    fun hiddenInTheMainLoop_waitsAndStopsAtTheLimit() {
        val report = Report()
        for (how in HIDINGS) for (wide in listOf(false, true)) {
            val back = FakeForge(wide = wide).also(hideOnceAt(1_000, how.screen, how.ms))
            val p = play(back, goal = { it.hiddenAt != null && it.cover == null && it.clock.t - it.shownAt >= QUIET })
            report.check(p.reason == StopReason.USER && p.fine() && p.taps.all { it.first == "connection" }, "${how.name} for ${how.ms} ms", p)
            val gone = FakeForge(wide = wide).also(hideOnceAt(1_000, how.screen, FOR_GOOD))
            val q = play(gone)
            report.check(q.reason == how.reason && q.fine() && q.g.clock.t - gone.hiddenAt!! in how.limit until how.limit + LATE &&
                q.at("connection").size == (if (how.screen == "connection") 12 else 0) && apart(q.at("connection"), RunWaits.CONNECTION_TAP_EVERY) &&
                (how.reason != StopReason.FORGE_UNKNOWN_SCREEN || q.bot.stopArgs == listOf("${how.limit / 1000}")), "${how.name} for good", q)
        }
        report.close(16)
    }

    @Test
    fun lostConnection_endsWithStopAndWithTheTimeLimit() {
        val stopped = play(FakeForge().also(hideOnceAt(1_000, "connection", FOR_GOOD))) { g, bot ->
            if (g.hiddenAt?.let { g.clock.t - it >= 7_000 } == true) bot.stop()
        }
        assertEquals("$stopped", StopReason.USER, stopped.reason)
        assertTrue("$stopped", stopped.fine() && stopped.at("connection").size == 2 && stopped.lasted < 8_500)
        val late = play(FakeForge().also(hideOnceAt(1_000, "connection", FOR_GOOD)), PLAIN.copy(maxMinutes = 0.2))
        assertEquals("$late", StopReason.FORGE_TIME_UP, late.reason)
        assertTrue("$late", late.fine() && late.lasted in 12_000L..13_000L)
    }

    @Test
    fun timeAwayFromTheGame_isNotCounted() {
        val g = FakeForge().also(hideOnceAt(1_000, "unknown", 113_000))
        val began = g.clock.t
        g.onSleep = { if (g.offTopUntil == 0L && g.clock.t - began >= 5_000) g.offTopUntil = g.clock.t + 100_000 }
        val p = play(g, goal = { it.clock.t - began >= 120_000 })
        assertEquals("$p", StopReason.USER, p.reason)
        assertTrue("$p", p.fine() && p.taps.isEmpty() && p.lasted < 121_000)
    }

    @Test
    fun anotherPopupBeforeTheClaim_doesNotDelayIt() {
        val step = STEPS.single { it.button == "request_card" }
        val report = Report()
        for (at in 2..60) {
            var replaced = false
            val p = play(step, false, finished(step.button), prepare = { g ->
                g.onGrab = {
                    if (it == at && g.state == "request" && tapped(g, step.button).isEmpty()) {
                        replaced = true
                        g.state = "levelup"
                    }
                }
            }) { g, bot -> if (g.times.isNotEmpty() && g.clock.t - g.times.first() > 60_000) bot.stop() }
            if (replaced) report.check(p.reason == StopReason.USER && p.fine() && p.bot.stats.requests == 1, "picture $at", p)
        }
        report.close(6)
    }

    @Test
    fun rewardBanner_isWaitedForAndClaimedOnce() {
        val step = STEPS.single { it.button == "request_card" }
        val under = { FakeForge(reqDone = 1, reqComplete = true, bannerFor = 14_000) }
        val closed = play(under(), goal = finished(step.button))
        assertTrue("$closed", closed.reason == StopReason.USER && closed.fine() && closed.at("tap_close").single() - closed.at(step.button).single() < 2_500)
        val gone = play(under().also { ignoring("tap_close", 1)(it) }, goal = finished(step.button))
        assertEquals("$gone", StopReason.USER, gone.reason)
        assertTrue("$gone", gone.fine() && gone.at(step.button).size == 1 && gone.at("tap_close").size == 2 && gone.bot.stats.requests == 1)
        val stays = play(FakeForge(reqDone = 1, reqComplete = true, bannerFor = FOR_GOOD).also { ignoring("tap_close", NEVER)(it) })
        assertEquals("$stays", StopReason.FORGE_UNKNOWN_POPUP, stays.reason)
        assertTrue("$stays", stays.fine() && stays.g.clock.t - stays.at(step.button).single() in
            RunWaits.UNKNOWN_WAIT until RunWaits.ANSWER_WAIT + RunWaits.UNKNOWN_WAIT + 2 * LATE)
    }

    @Test
    fun connectionTap_landsOnAnEmptyPartOfTheMessage() {
        val images = File(VisionFixtures.fixturesDir, "images")
        val found = MESSAGES.filter { File(images, it).isFile }
        assumeTrue("local pictures of the connection message are missing", found.isNotEmpty())
        for (name in found) {
            val img = ForgeCalib.toBase(VisionFixtures.png("images/$name"))
            val layout = ForgeLayout.provisional(img.width)
            val (x, y) = layout.CONNECTION_TAP
            val (dx, dy) = ForgeLayout.SPREAD.getValue("connection")
            for (px in x - dx..x + dx) for (py in y - dy..y + dy) {
                val (b, g, r) = (0..2).map { img.get(px, py, it) }
                assertTrue("$name ($px, $py) is $b $g $r", maxOf(b, g, r) < 60 && b - r >= 15)
            }
            if ("retry" !in name) {
                assertEquals(name, ForgeScreen.CONNECTION, RealForgeVision(ForgeAssets.shared, layout).screen(img))
            }
        }
    }

    private companion object {
        val PLAIN = ForgeSettings(checkEverySec = 0.3)
        const val NEVER = 99
        const val FOR_GOOD = 1_000_000L
        const val RUN_LIMIT = 400_000L
        const val QUIET = 7_000L
        const val SLACK = 700L
        const val LATE = 900L
        val OPENING = setOf("storage", "request_btn", "challenge_label")
        val RESULTS = listOf("confirm", "back", "retry")
        val MISSING = mapOf<String, (FakeForge) -> () -> Unit>(
            "storage" to { g -> g.full = false; { g.full = true } },
            "fever" to { g -> g.fever = "0"; { g.fever = "100" } },
            "mission" to { g -> g.missionAt.let { at -> g.missionAt = null; { g.missionAt = at } } },
            "request_btn" to { g -> g.reqDot = false; { g.reqDot = true } },
            "request_card" to { g -> g.reqDone = 0; { g.reqDone = 1 } },
            "upgrade_btn" to { g -> g.cards.let { all -> g.cards = mutableListOf(); { g.cards = all } } },
            "challenge_label" to { g -> g.dots = 3; { g.dots = 4 } },
        )
        val HIDINGS = listOf(
            Hiding("covered", "unknown", 45_000, RunWaits.UNKNOWN_WAIT, StopReason.FORGE_UNKNOWN_POPUP),
            Hiding("connection lost", "connection", 40_000, RunWaits.CONNECTION_WAIT, StopReason.FORGE_CONNECTION),
            Hiding("unknown and moving", "moving", 45_000, RunWaits.UNKNOWN_WAIT, StopReason.FORGE_UNKNOWN_SCREEN),
            Hiding("unknown and still", "countdown", 45_000, RunWaits.UNKNOWN_WAIT, StopReason.FORGE_UNKNOWN_SCREEN),
        )
        val MESSAGES = listOf(
            "arb/secret_shop_20261115/connection_error.base.png",
            "arb/steam_scaled_960x540/connection_error_countdown2_960x540.png",
            "ss/steam_scaled_960x540/connection_error_countdown3_960x540.png",
            "ss/live_20261130_conn/connection_error_countdown3.base.png",
            "ss/steam_scaled_960x540/connection_error_retry_2340x1080.png",
            "ss/steam_scaled_960x540/connection_error_retry_2400x1080.png",
        )
        val LOCKED = IdleForgeBotTest.LOCKED

        fun fightAgain(bot: IdleForgeBot) {
            bot.afterLoss = true
            bot.verdict = IdleForgeBot.UpgradeVerdict.BOUGHT
        }

        fun afterALoss(g: FakeForge) {
            g.lostSinceWin = true
            g.checkedSinceBack = true
        }

        fun levelUpSoon(g: FakeForge) {
            val at = g.clock.t + 1_000
            var shown = false
            g.onTime = {
                if (!shown && g.clock.t >= at) {
                    shown = true
                    g.state = "levelup"
                }
            }
        }

        fun storage(wide: Boolean) = FakeForge(full = true, wide = wide)
        fun request(wide: Boolean) = FakeForge(reqDone = 1, reqComplete = true, wide = wide)
        fun upgrade(wide: Boolean) = FakeForge(cards = listOf(1 to 1), wide = wide)
        fun fight(wide: Boolean) = FakeForge(dots = 4, lit = true, wide = wide)
        fun lostFight(wide: Boolean) = FakeForge(dots = 4, lit = true, outcomes = listOf("failed"), wide = wide)
        fun retry(wide: Boolean, dialog: String?) = FakeForge(dots = 4, lit = true, outcomes = listOf("failed", "success"),
            cards = LOCKED, retryDialog = dialog, wide = wide)

        val STEPS = listOf(
            Step("storage", { it.sold }, game = ::storage),
            Step("sell_all", { it.sold }, hiddenReason = StopReason.FORGE_UNEXPECTED, game = ::storage),
            Step("fever", { it.fevers }, StopReason.FORGE_FEVER_NO_EFFECT) { FakeForge(fever = "100", wide = it) },
            Step("mission", { it.missions }) { FakeForge(missions = listOf(0L), wide = it) },
            Step("request_btn", { it.requests }, game = ::request),
            Step("request_card", { it.requests }, game = ::request),
            Step("tap_close", { minOf(it.popupsClosed, 1) }, StopReason.FORGE_POPUP_STUCK, prepare = ::levelUpSoon) { FakeForge(wide = it) },
            Step("upgrade_btn", { it.upgrades }, game = ::upgrade),
            Step("buy", { it.upgrades }, StopReason.FORGE_UPGRADE_NO_CHANGE, StopReason.FORGE_UPGRADE_NO_CHANGE, game = ::upgrade),
            Step("close_upgrade", { it.upgrades }, countedWithoutIt = 1, game = ::upgrade),
            Step("challenge_label", { it.challenges }, game = ::fight),
            Step("challenge_btn", { it.challenges }, game = ::fight),
            Step("confirm", { it.challenges }, game = ::fight),
            Step("back", { it.challengeFails }, settings = PLAIN.copy(upgrade = false), game = ::lostFight),
            Step("retry", { it.challengeFails }, setup = ::fightAgain, prepare = ::afterALoss) { retry(it, null) },
            Step("retry_confirm", { it.challengeFails }, countedWithoutIt = 1, setup = ::fightAgain, prepare = ::afterALoss) { retry(it, "lit") },
        )
    }
}
