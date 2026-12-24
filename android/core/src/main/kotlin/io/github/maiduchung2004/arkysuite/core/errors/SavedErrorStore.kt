package io.github.maiduchung2004.arkysuite.core.errors

interface SavedValues {
    fun read(key: String): Any?
    fun write(changes: Map<String, Any?>)
}

class SavedErrorStore(private val saved: SavedValues) : ErrorStore {
    override val enabled: Boolean
        get() = saved.read(ENABLED) == true

    override val queue: List<ErrorRecord>
        get() = ErrorReportsCore.decodeQueue(saved.read(QUEUE) as? String)

    override val countedDay: String?
        get() = saved.read(COUNTED_DAY) as? String

    override val countedKeys: Set<String>
        get() = (saved.read(COUNTED_KEYS) as? Set<*>)?.filterIsInstance<String>()?.toSet().orEmpty()

    override fun enable() = switchAndClear(true)

    override fun disableAndClear() = switchAndClear(false)

    private fun switchAndClear(enabled: Boolean) =
        saved.write(mapOf(ENABLED to enabled, QUEUE to null, COUNTED_DAY to null, COUNTED_KEYS to null))

    override fun saveRecorded(queue: List<ErrorRecord>, day: String, keys: Set<String>) =
        saved.write(mapOf(QUEUE to queueText(queue), COUNTED_DAY to day, COUNTED_KEYS to keys))

    override fun saveQueue(queue: List<ErrorRecord>) = saved.write(mapOf(QUEUE to queueText(queue)))

    private fun queueText(queue: List<ErrorRecord>): String? =
        ErrorReportsCore.encodeQueue(queue).takeIf(String::isNotEmpty)

    companion object {
        const val ENABLED = "send_errors_enabled"
        private const val QUEUE = "error_queue"
        private const val COUNTED_DAY = "error_counted_day"
        private const val COUNTED_KEYS = "error_counted_keys"
    }
}
