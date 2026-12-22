package io.github.maiduchung2004.arkysuite.core.geometry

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
