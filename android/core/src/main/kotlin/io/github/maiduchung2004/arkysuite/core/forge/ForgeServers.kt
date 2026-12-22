package io.github.maiduchung2004.arkysuite.core.forge

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

object ForgeServers {
    val RESET_HOURS: Map<String, Int> = linkedMapOf(
        "Asia" to -6, "Korea" to -6, "Japan" to -6, "Europe" to 3, "Global" to 10, "Foundry" to 10,
    )
    const val DEFAULT = "Global"

    fun normalize(name: String?): String = if (name != null && name in RESET_HOURS) name else DEFAULT

    fun period(server: String, wallMs: Long): Pair<String, Long> {
        val hours = RESET_HOURS.getValue(normalize(server)).toLong()
        val date: LocalDate = Instant.ofEpochMilli(wallMs).atOffset(ZoneOffset.UTC).minusHours(hours).toLocalDate()
        val reset = date.plusDays(1).atStartOfDay().toInstant(ZoneOffset.UTC).plusSeconds(hours * 3600).toEpochMilli()
        return Pair(date.toString(), reset)
    }
}

interface ForgeDayStore {
    fun requestDay(): String?
    fun setRequestDay(value: String)
}

class MemoryDayStore(@Volatile var value: String? = null) : ForgeDayStore {
    override fun requestDay(): String? = value
    override fun setRequestDay(value: String) {
        this.value = value
    }
}
