package io.github.maiduchung2004.arkysuite.core.errors

class CrashHandler(
    private val previous: Thread.UncaughtExceptionHandler?,
    private val record: (Thread, Throwable) -> Unit,
) : Thread.UncaughtExceptionHandler {
    override fun uncaughtException(thread: Thread, error: Throwable) {
        try {
            record(thread, error)
        } catch (_: Throwable) {
        } finally {
            previous?.uncaughtException(thread, error)
        }
    }
}
