package io.github.maiduchung2004.arkysuite

import android.app.LocaleManager
import android.content.Context
import android.content.res.Configuration
import android.os.Build
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import java.util.Locale

/** Texts for log keys and stop reasons (SPEC 5.8). Keys are string resource names looked up by name, so
 *  res/raw/keep.xml keeps their prefixes (log_, err_, stop_, buy_, hint_, wait_) through resource shrinking. */
object Strings {
    private const val MAX_ARGS = 9

    /** The app language: "en", "vi" or "system". On API 33+ it is the per-app language Android keeps (the app's
     *  menu writes it, and Android's own app-language setting can change it), the same one the activities show;
     *  below 33 it is the app's own setting. */
    fun appLang(ctx: Context): String {
        val lang = if (Build.VERSION.SDK_INT >= 33) {
            ctx.getSystemService(LocaleManager::class.java)?.applicationLocales?.get(0)?.language
        } else {
            Prefs.sp(ctx).getString(Prefs.LANGUAGE, "system")
        }
        return if (lang == "en" || lang == "vi") lang else "system"
    }

    /** A context in the app language ([appLang]) for services (panel, notification, logs): AppCompat applies the
     *  language only to activities, and a service context does not always follow a per-app language picked in
     *  Android's settings (the panel stayed English with a Vietnamese main screen). */
    fun localized(ctx: Context): Context {
        val lang = appLang(ctx)
        if (lang == "system") return ctx
        val conf = Configuration(ctx.resources.configuration)
        conf.setLocale(Locale.forLanguageTag(lang))
        return ctx.createConfigurationContext(conf)
    }

    /** The string named [key] formatted with [args]; unknown keys come back as "key: args". Missing arguments
     *  are shown as "-" so a short argument list never crashes the UI. */
    fun byKey(ctx: Context, key: String, args: List<String>): String {
        // Nested keys (ShopBot): err_connection carries the inner reason key + its arguments; log_skip carries the
        // item name + the reason key (buy_gold_short takes the item name).
        if (key == "err_connection" && args.isNotEmpty() && idOf(ctx, args[0]) != 0) {
            return byKey(ctx, key, listOf(byKey(ctx, args[0], args.drop(1))))
        }
        if (key == "log_skip" && args.size >= 2 && idOf(ctx, args[1]) != 0) {
            return byKey(ctx, key, listOf(args[0], byKey(ctx, args[1], listOf(args[0]))))
        }
        val id = idOf(ctx, key)
        if (id == 0) return if (args.isEmpty()) key else "$key: ${args.joinToString(", ")}"
        val shown = if (key == "err_resource_low") localizeResource(ctx, args) else args.map { resolveNames(ctx, it) }
        val padded: Array<Any> = Array(maxOf(MAX_ARGS, shown.size)) { i -> shown.getOrElse(i) { "-" } }
        return try {
            ctx.getString(id, *padded)
        } catch (e: java.util.IllegalFormatException) {
            ctx.getString(id) + " " + shown.joinToString(", ")
        }
    }

    /**
     * IdleForgeBot names screens, targets, no-tap areas and jobs by string resource: an argument (or each item of a
     * ", " list) written "@log_forge_..." is replaced by that string. Anything else, or a name that is not a string
     * resource, is shown as it is. Both bots also pass ForegroundGate.NO_SIGNAL ("@hint_no_signal_from_game") as the
     * foreground-check argument of wait_forge_game / log_gate_blocked.
     */
    private fun resolveNames(ctx: Context, arg: String): String {
        if (!arg.startsWith("@")) return arg
        return arg.split(", ").joinToString(", ") { part ->
            val id = if (part.startsWith("@")) idOf(ctx, part.substring(1)) else 0
            if (id != 0) ctx.getString(id) else part
        }
    }

    /** err_resource_low names the resource in English ("gold" / "Skystone"): show it in the app language. */
    private fun localizeResource(ctx: Context, args: List<String>): List<String> {
        val res = when (args.firstOrNull()?.lowercase()) {
            "gold" -> R.string.gold
            "skystone" -> R.string.skystone
            else -> return args
        }
        return listOf(ctx.getString(res)) + args.drop(1)
    }

    @Suppress("DiscouragedApi")
    private fun idOf(ctx: Context, key: String): Int =
        if (key.isEmpty() || !key.all { it.isLetterOrDigit() || it == '_' }) 0
        else ctx.resources.getIdentifier(key, "string", ctx.packageName)

    fun event(ctx: Context, e: LogEvent): String =
        if (e.level == Level.TRACE || e.key == "trace") "(trace) " + e.args.joinToString(" ") else byKey(ctx, e.key, e.args)

    fun stop(ctx: Context, reason: StopReason, args: List<String> = emptyList()): String = byKey(ctx, reason.key, args)

    /** A finished run in the log (DONE line): the summary parts (`summary_*` strings) and the running time on one line. */
    fun summaryLine(parts: List<String>, duration: String): String = (parts + duration).joinToString(" · ")

    /** The last run under Open floating panel (SPEC 6.5): each summary part on its own line, then the running time and
     *  the stop reason on the last line ([duration] null = not known: the reason alone). The parts are whole groups
     *  (spent / bought, work / events), so no line starts or ends with a " · " the way a wrapped line did. */
    fun lastRunText(parts: List<String>, duration: String?, reason: String): String =
        (parts + listOfNotNull(duration, reason).joinToString(" · ")).joinToString("\n")

    /** dur_hm / dur_ms / dur_s like the PC tool. */
    fun duration(ctx: Context, ms: Long): String {
        val s = (ms / 1000).coerceAtLeast(0)
        return when {
            s >= 3600 -> ctx.getString(R.string.dur_hm, (s / 3600).toString(), ((s % 3600) / 60).toString())
            s >= 60 -> ctx.getString(R.string.dur_ms, (s / 60).toString(), (s % 60).toString())
            else -> ctx.getString(R.string.dur_s, s.toString())
        }
    }
}
