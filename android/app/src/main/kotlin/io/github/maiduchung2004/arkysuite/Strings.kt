package io.github.maiduchung2004.arkysuite

import android.app.LocaleManager
import android.content.Context
import android.content.res.Configuration
import android.os.Build
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import java.util.Locale

object Strings {
    private const val MAX_ARGS = 9

    fun appLang(ctx: Context): String {
        val lang = if (Build.VERSION.SDK_INT >= 33) {
            ctx.getSystemService(LocaleManager::class.java)?.applicationLocales?.get(0)?.language
        } else {
            Prefs.sp(ctx).getString(Prefs.LANGUAGE, "system")
        }
        return if (lang == "en" || lang == "vi") lang else "system"
    }

    fun localized(ctx: Context): Context {
        val lang = appLang(ctx)
        if (lang == "system") return ctx
        val conf = Configuration(ctx.resources.configuration)
        conf.setLocale(Locale.forLanguageTag(lang))
        return ctx.createConfigurationContext(conf)
    }

    fun byKey(ctx: Context, key: String, args: List<String>): String {
        if (key == "err_connection" && args.isNotEmpty() && idOf(ctx, args[0]) != 0) {
            return byKey(ctx, key, listOf(byKey(ctx, args[0], args.drop(1))))
        }
        if (key == "log_skip" && args.size >= 2 && idOf(ctx, args[1]) != 0) {
            return byKey(ctx, key, listOf(args[0], byKey(ctx, args[1], listOf(args[0]))))
        }
        val id = idOf(ctx, key)
        if (id == 0) return if (args.isEmpty()) key else "$key: ${args.joinToString(", ")}"
        val shown = if (key.startsWith("log_number_")) localizeResource(ctx, args) else args.map { resolveNames(ctx, it) }
        val padded: Array<Any> = Array(maxOf(MAX_ARGS, shown.size)) { i -> shown.getOrElse(i) { "-" } }
        return try {
            ctx.getString(id, *padded)
        } catch (e: java.util.IllegalFormatException) {
            ctx.getString(id) + " " + shown.joinToString(", ")
        }
    }

    private fun resolveNames(ctx: Context, arg: String): String {
        if (!arg.startsWith("@")) return arg
        return arg.split(", ").joinToString(", ") { part ->
            val id = if (part.startsWith("@")) idOf(ctx, part.substring(1)) else 0
            if (id != 0) ctx.getString(id) else part
        }
    }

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
        if (e.level == Level.TRACE) e.args.joinToString(" ") else byKey(ctx, e.key, e.args)

    fun englishName(ctx: Context, tool: Tool): String = ctx.createConfigurationContext(
        Configuration(ctx.resources.configuration).apply { setLocale(Locale.ENGLISH) },
    ).getString(tool.nameRes)

    fun stop(ctx: Context, reason: StopReason, args: List<String> = emptyList()): String = byKey(ctx, reason.key, args)

    fun summaryLine(parts: List<String>, duration: String): String = (parts + duration).joinToString(" · ")

    fun lastRunText(parts: List<String>, duration: String?, reason: String): String =
        (parts + listOfNotNull(duration, reason).joinToString(" · ")).joinToString("\n")

    fun duration(ctx: Context, ms: Long): String {
        val s = (ms / 1000).coerceAtLeast(0)
        return when {
            s >= 3600 -> ctx.getString(R.string.dur_hm, (s / 3600).toString(), ((s % 3600) / 60).toString())
            s >= 60 -> ctx.getString(R.string.dur_ms, (s / 60).toString(), (s % 60).toString())
            else -> ctx.getString(R.string.dur_s, s.toString())
        }
    }

    fun shortDuration(ctx: Context, ms: Long): String {
        val s = (ms / 1000).coerceAtLeast(0)
        return when {
            s >= 3600 -> ctx.getString(R.string.dur_short_hm, (s / 3600).toString(), ((s % 3600) / 60).toString())
            s >= 60 -> ctx.getString(R.string.dur_short_ms, (s / 60).toString(), (s % 60).toString())
            else -> ctx.getString(R.string.dur_short_s, s.toString())
        }
    }
}
