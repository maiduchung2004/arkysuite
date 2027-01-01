package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.vision.ColorChecks
import kotlin.math.max
import kotlin.math.min

/** What the tools share between two looks, with the values of specs/WAITS.md: Stop, the next picture, and the waits for the
 *  player and for the server. */
abstract class RunWaits(val io: BotIO, private val texts: WaitTexts) {
    class WaitTexts(val waitGame: String, val gameBack: String, val stopRequested: String)

    @Volatile protected var gracefulFlag = false
    @Volatile protected var nowFlag = false
    private var stopLogged = false
    protected val trace = RunTrace(io)

    protected var lastImg: Img? = null
    protected var lastGrabMs = 0L
    protected var pictureMs = 0L
    /** [gameTime] at which the last picture was asked for. */
    protected var frameAt = 0L

    protected var startMs = 0L
    protected var endMs: Long? = null
    /** Another app in front, or the player has to act: neither run time nor waiting time. */
    protected var awayMs = 0L
    /** [gameTime] of the last tap that was sent. */
    protected var pressedAt = 0L
    private var lastPressed: String? = null
    private var presses = 0
    private val spinner = ServerSpinner(trace)

    /** Start of the open loss in [lossTime]: the spinner shares its 60 s. */
    protected open val lossSince: Long? get() = null
    /** True hands out the picture under the spinner: after the first Stop the tool ends at a covered screen. */
    protected open val endsUnderSpinner: Boolean get() = false
    protected open fun onSpinner() {}

    protected abstract fun isGame(img: Img): Boolean
    protected abstract fun connectionLost(img: Img, seconds: String): BotError
    protected abstract fun noEffect(what: String, taps: Int): BotError
    /** [status]: "game", "touch" or null when the wait is over. */
    protected open fun onWait(status: String?) {}

    fun stop() {
        gracefulFlag = true
    }

    fun stopNow() {
        gracefulFlag = true
        nowFlag = true
    }

    protected fun now(): Long = io.clock.nowMs()

    /** The clock of every limit: it stands still while the game is away and while the server spinner turns. */
    protected fun gameTime(): Long = now() - awayMs - spinner.totalMs

    /** The clock of a lost connection: the spinner belongs to it. [at]: a time of [gameTime]. */
    protected fun lossTime(at: Long = gameTime()): Long = at + spinner.totalMs

    /** How long a tap, or a button in sight, has had no answer since [since]. The server may answer only after its spinner, so the
     *  time starts again there, for at most [UNKNOWN_WAIT] in all. */
    protected fun unanswered(since: Long, at: Long = gameTime()): Long =
        if (at - since >= UNKNOWN_WAIT) at - since else at - max(since, spinner.goneAt)

    /** After every tap that was sent, but not on the connection message: that has a rhythm of its own. */
    protected fun noteTap(what: String) {
        presses = if (what == lastPressed) presses + 1 else 1
        lastPressed = what
        pressedAt = gameTime()
    }

    /** The answer is sure: the next tap on the same button is a new one. */
    protected fun tapProven() {
        lastPressed = null
    }

    /** Right before a tap on a button in sight. True, after a short rest: the button was tapped before ([again], or it is the last
     *  one) and the server may still answer, so look again. */
    protected fun mayStillAnswer(what: String, again: Boolean = false): Boolean {
        val t = gameTime()
        if (!again && what != lastPressed || t - spinner.goneAt >= ANSWER_WAIT) return false
        if (t - max(pressedAt, spinner.blinksSince) >= UNKNOWN_WAIT) throw noEffect(what, presses)
        nap(WAIT_SLICE)
        return true
    }

    fun elapsedMs(): Long = if (startMs == 0L) 0L else max(0L, (endMs ?: now()) - startMs - awayMs)

    protected fun log(key: String, args: List<String> = emptyList(), level: Level = Level.INFO) =
        io.log.log(LogEvent(key, args, level, io.clock.wallMs()))

    protected open fun checkStop() {
        if (nowFlag) throw StopRequested()
    }

    private fun noticeStop() {
        if (stopLogged || !gracefulFlag || nowFlag) return
        stopLogged = true
        log(texts.stopRequested, level = Level.WARN)
    }

    protected fun nap(ms: Long) {
        var left = ms
        while (left > 0) {
            checkStop()
            val s = min(left, WAIT_SLICE)
            io.sleeper.sleep(s)
            left -= s
        }
    }

    /** The next picture without the server spinner. A spinner is how a lost connection starts: nothing is tapped until it is
     *  gone, at most [CONNECTION_WAIT] with the open loss it belongs to. */
    protected fun picture(timeout: Long = GRAB_TIMEOUT): Img {
        var deadline = now() + timeout
        while (true) {
            checkStop()
            noticeStop()
            if (!io.gate.gameOnTop()) {
                waitForGame()
                spinner.forget(now() - awayMs)
                deadline = now() + timeout
                continue
            }
            val askedAt = now()
            val img = io.frames.grab()
            pictureMs = now()
            lastGrabMs = pictureMs - askedAt
            if (!io.gate.gameOnTop()) continue
            if (img == null) {
                trace.noPicture(io.frames.problem)
                if (now() > deadline) throw BotError(StopReason.NO_CAPTURE)
                io.sleeper.sleep(GRAB_RETRY)
                continue
            }
            trace.picture(img)
            io.diag.remember(img)
            lastImg = img
            val turned = spinner.look(!endsUnderSpinner && ColorChecks.connectionLoading(img), now() - awayMs)
            if (turned == null) {
                frameAt = askedAt - awayMs - spinner.totalMs
                return img
            }
            onSpinner()
            val lost = lossSince?.let { lossTime() - it } ?: turned
            if (lost >= CONNECTION_WAIT) throw connectionLost(img, RunTrace.seconds(lost))
            nap(SPINNER_POLL)
            deadline = now() + timeout
        }
    }

    private fun waitForGame() {
        val top = io.gate.requireService()
        val since = now()
        onWait("game")
        log(texts.waitGame, listOf(top ?: "none"), Level.WARN)
        traceWindowEvents()
        var token: Long? = null
        var seen = 0
        var nextLook = since + GAME_SEEN_EVERY
        try {
            while (!io.gate.gameOnTop()) {
                io.gate.requireService()
                if (gracefulFlag) throw StopRequested()
                if (now() >= nextLook) {
                    nextLook = now() + GAME_SEEN_EVERY
                    val t = io.gate.staleToken()
                    if (t != token) {
                        token = t
                        seen = 0
                    }
                    if (t != null) {
                        val img = try { io.frames.peek() } catch (_: BotError) { null }
                        seen = if (img != null && isGame(img)) seen + 1 else 0
                        if (seen >= GAME_SEEN_FRAMES) {
                            seen = 0
                            io.gate.requireService()
                            if (io.gate.confirmGame(t)) {
                                trace { "gate: the game shows in $GAME_SEEN_FRAMES frames under a late window event: reopened" }
                                traceWindowEvents()
                            }
                        }
                    }
                }
                io.sleeper.sleep(GATE_POLL)
            }
        } finally {
            awayMs += now() - since
            onWait(null)
        }
        log(texts.gameBack)
        nap(GAME_BACK_SETTLE)
    }

    private fun traceWindowEvents() {
        for (e in io.gate.recentEvents()) trace { "window $e" }
    }

    protected fun touchBusy(): Boolean {
        val t = io.touch.lastUserTouchMs() ?: return false
        return now() - t < POINTER_STILL
    }

    protected fun waitPointer() {
        if (!touchBusy()) return
        onWait("touch")
        log("wait_touch", level = Level.WARN)
        val since = now()
        try {
            while (touchBusy()) {
                checkStop()
                if (now() - since > POINTER_TIMEOUT) {
                    throw BotError(StopReason.TOUCH_BUSY, listOf((POINTER_TIMEOUT / 1000).toString()))
                }
                io.sleeper.sleep(POINTER_POLL)
            }
        } finally {
            onWait(null)
        }
        log("log_touch_back")
    }

    companion object {
        const val RECONNECT = "Reconnect"
        const val ANSWER_WAIT = 2_500L
        const val TAPS = 3
        /** No known screen: covered, still or moving. */
        const val UNKNOWN_WAIT = 60_000L
        const val CONNECTION_WAIT = 60_000L
        const val CONNECTION_TAP_EVERY = 5_000L
        /** A connection message back within this time belongs to the same loss. */
        const val SAME_LOSS = 15_000L
        const val STILL_WAIT = 30_000L
        const val SPINNER_POLL = 250L

        const val POINTER_STILL = 1_000L
        const val POINTER_TIMEOUT = 10_000L
        const val POINTER_POLL = 50L
        const val GRAB_TIMEOUT = 15_000L
        const val GRAB_RETRY = 300L
        const val WAIT_SLICE = 100L
        const val GATE_POLL = 200L
        const val GAME_BACK_SETTLE = 1_000L
        const val GAME_SEEN_FRAMES = 3
        const val GAME_SEEN_EVERY = 600L
    }
}

/** The spinner of the server: nothing is tapped under it, and [totalMs] is left out of every limit but the one of a lost connection. */
internal class ServerSpinner(private val trace: RunTrace) {
    var totalMs = 0L
        private set
    /** When the last one went away, on the clock without [totalMs]. */
    var goneAt = -RunWaits.ANSWER_WAIT
        private set
    /** Start of the spinners with less than an answer wait between them. */
    var blinksSince = 0L
        private set
    private var since: Long? = null
    private var before = 0L

    /** How long it has turned; null when it is not in sight. */
    fun look(inSight: Boolean, at: Long): Long? {
        if (inSight && since == null) {
            since = at
            before = totalMs
            if (at - totalMs - goneAt >= RunWaits.ANSWER_WAIT) blinksSince = at - totalMs
            trace { "spinner of the server in sight" }
        }
        val turned = at - (since ?: return null)
        totalMs = before + turned
        if (inSight) return turned
        forget(at)
        trace { "spinner of the server gone after ${RunTrace.seconds(turned)} s" }
        return null
    }

    fun forget(at: Long) {
        if (since != null) goneAt = at - totalMs
        since = null
    }
}
