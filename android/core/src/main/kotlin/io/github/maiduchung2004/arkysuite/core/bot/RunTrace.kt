package io.github.maiduchung2004.arkysuite.core.bot

import io.github.maiduchung2004.arkysuite.core.image.Img
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * The developer's lines of one run, in the form of specs/LOGS.md, section 2: what was tapped, which screen it led to, and
 * both once more when the run stops. Nothing here may take a picture, read a screen or wait.
 */
class RunTrace(private val io: BotIO) {
    private var screen = "none"
    private var screenMs = 0L
    private var tapped = "none"
    private var tappedMs = 0L
    private var isUnanswered = false
    private var missingSince: Long? = null
    private var isMissingLogged = false
    private var held = ""
    private var isNoAnswerSaid = false
    private var lastPicture: Img? = null
    private var changedMs = 0L
    private var lookedMs = 0L

    operator fun invoke(text: () -> String) = io.log.trace(io.clock, text)

    /** [pictureMs]: when the picture the tap was aimed on was taken. [sentMs]: just before the tap was sent. */
    fun tap(
        button: String, x: Double, y: Double, device: Pair<Float, Float>?, pictureMs: Long, sentMs: Long, holdMs: Long, result: TapResult,
        attempt: String? = null,
    ) {
        val doneMs = io.clock.nowMs()
        invoke {
            val moved = device?.takeIf { abs(it.first - x) >= 1 || abs(it.second - y) >= 1 }
            "tap $button (${x.roundToInt()}, ${y.roundToInt()})" +
                (moved?.let { " device (${it.first.roundToInt()}, ${it.second.roundToInt()})" } ?: "") +
                (attempt?.let { " try $it" } ?: "") +
                " picture=${sentMs - pictureMs} ms: ${RESULT.getValue(result)}, hold=$holdMs ms took ${doneMs - sentMs} ms"
        }
        tapped = button
        tappedMs = doneMs
        held = ""
        isNoAnswerSaid = false
        isUnanswered = result != TapResult.NOT_SENT
    }

    /** Said once until the next tap or the next reason: a button that moves is looked at many times a second. */
    fun heldBack(button: String, why: String) {
        val line = "tap $button held back: $why"
        if (line == held) return
        held = line
        invoke { line }
    }

    /** For a tap that is not expected to lead to another screen: the next screen must not count as its answer. */
    fun expectNoScreen() {
        isUnanswered = false
    }

    /** What a tap did when no other screen says it, such as a step in the maze. */
    fun took(button: String, attempt: String) {
        if (!isUnanswered) return
        isUnanswered = false
        val ms = io.clock.nowMs() - tappedMs
        invoke { "$button took effect after $ms ms, try $attempt" }
    }

    /** One line when the screen is another one than before. The first change after a tap counts as the answer to it. */
    fun screen(id: String, detail: String = "") {
        if (id == screen) return
        val now = io.clock.nowMs()
        val since = if (isUnanswered) "${now - tappedMs} ms after $tapped" else if (screenMs == 0L) "" else "after ${now - screenMs} ms"
        invoke { listOf("screen $id", since, detail).filter { it.isNotEmpty() }.joinToString(" ") }
        screen = id
        screenMs = now
        isUnanswered = false
    }

    /** Said once for each tap. */
    fun noAnswer(button: String, waitedMs: Long, attempt: String?) {
        if (isNoAnswerSaid) return
        isNoAnswerSaid = true
        invoke {
            "no answer to $button in ${seconds(waitedMs)} s" + (attempt?.let { ", try $it" } ?: "") +
                (if (lastPicture == null) "" else ", picture still for ${seconds(lookedMs - changedMs)} s")
        }
    }

    /** A fade to black is no fault: only a picture missing for longer than [MISSING_MS] is written down. */
    fun noPicture(problem: String?) {
        val now = io.clock.nowMs()
        val since = missingSince ?: now.also { missingSince = it }
        if (isMissingLogged || now - since < MISSING_MS) return
        isMissingLogged = true
        invoke { "no picture for ${seconds(now - since)} s: ${problem ?: "no cause given"}" }
    }

    /** The frame source hands out the same [Img] as long as the phone delivers no new frame: that is the still time. */
    fun picture(img: Img) {
        lookedMs = io.clock.nowMs()
        if (img !== lastPicture) changedMs = lookedMs
        lastPicture = img
        val since = missingSince ?: return
        if (isMissingLogged) invoke { "picture back after ${seconds(io.clock.nowMs() - since)} s" }
        missingSince = null
        isMissingLogged = false
    }

    fun stop(code: String, detail: String = "") {
        val now = io.clock.nowMs()
        invoke {
            val tap = if (tappedMs == 0L) tapped else "$tapped ${seconds(now - tappedMs)} s ago"
            "stop code=$code screen=$screen last tap=$tap $detail".trimEnd()
        }
    }

    companion object {
        const val UNKNOWN = "unknown"
        const val MISSING_MS = 1_000L

        /** Many different checks end in the same "no": the line must not name a cause that was not looked at. */
        const val NOT_ALLOWED = "the last picture does not allow it"
        const val STOPPED = "stop asked or time is up"
        private val RESULT = mapOf(TapResult.COMPLETED to "sent", TapResult.CANCELLED to "cancelled", TapResult.NOT_SENT to "not sent")

        fun seconds(ms: Long): String = "${ms / 1000}.${ms % 1000 / 100}"
    }
}
