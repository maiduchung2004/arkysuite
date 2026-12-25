package io.github.maiduchung2004.arkysuite.core.bot

object ToolRules {
    fun <T> openTool(saved: T, shown: List<T>, first: T): T = if (saved in shown) saved else first

    fun mayRun(needsAccessibility: Boolean, connected: Boolean): Boolean = connected || !needsAccessibility
}
