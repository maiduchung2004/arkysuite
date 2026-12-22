package io.github.maiduchung2004.arkysuite

internal inline fun ignoreErrors(block: () -> Unit) {
    try {
        block()
    } catch (_: Throwable) {
    }
}
