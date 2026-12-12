package io.github.maiduchung2004.arkysuite.core.geometry

/**
 * Tells a lasting problem from a passing one (a dark transition frame, a portrait frame during a rotation).
 * [seen] is called on every frame that shows the problem and returns true once it has been seen for longer than
 * [lastMs]; a gap of more than [gapMs] between two such frames starts the count again, and [reset] forgets it.
 */
class Lasting(private val lastMs: Long, private val gapMs: Long) {
    private var active = false
    private var since = 0L
    private var last = 0L

    fun seen(now: Long): Boolean {
        if (!active || now - last > gapMs) since = now
        active = true
        last = now
        return now - since > lastMs
    }

    fun reset() {
        active = false
    }
}
