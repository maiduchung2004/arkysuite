package io.github.maiduchung2004.arkysuite.core.forge

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

/**
 * Game servers and their daily reset (the Idle Forge "Server" setting; Requests start again at the reset).
 * Same table and arithmetic as shared/checklist.py SERVERS and period(): the value is the reset's offset in hours from
 * 00:00 UTC of the in-game date (Asia/Korea/Japan -6 = 18:00 UTC the day before, Europe 03:00 UTC, Global and
 * Foundry 10:00 UTC). Keep both tables the same.
 */
object ForgeServers {
    /** Server name (shown untranslated) -> reset offset in hours; the order is the order of the dropdown. */
    val RESET_HOURS: Map<String, Int> = linkedMapOf(
        "Asia" to -6, "Korea" to -6, "Japan" to -6, "Europe" to 3, "Global" to 10, "Foundry" to 10,
    )
    const val DEFAULT = "Global"

    /** [name] when it is a known server, else [DEFAULT] (an unknown saved value). */
    fun normalize(name: String?): String = if (name != null && name in RESET_HOURS) name else DEFAULT

    /** The daily period of [server] at wall time [wallMs] (UTC epoch ms): the in-game date (ISO yyyy-mm-dd) and the
     *  next reset (UTC epoch ms). checklist.py period(server, 'daily', now). */
    fun period(server: String, wallMs: Long): Pair<String, Long> {
        val hours = RESET_HOURS.getValue(normalize(server)).toLong()
        val date: LocalDate = Instant.ofEpochMilli(wallMs).atOffset(ZoneOffset.UTC).minusHours(hours).toLocalDate()
        val reset = date.plusDays(1).atStartOfDay().toInstant(ZoneOffset.UTC).plusSeconds(hours * 3600).toEpochMilli()
        return Pair(date.toString(), reset)
    }
}

/** Where the Request day mark ("<server>|<game date>", set after a claim) is kept between runs. :app keeps it in its
 *  preferences; the default keeps it for the bot's lifetime only. */
interface ForgeDayStore {
    fun requestDay(): String?
    fun setRequestDay(value: String)
}

/** A [ForgeDayStore] in memory (tests, and the default). */
class MemoryDayStore(@Volatile var value: String? = null) : ForgeDayStore {
    override fun requestDay(): String? = value
    override fun setRequestDay(value: String) {
        this.value = value
    }
}
