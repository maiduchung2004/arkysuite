package io.github.maiduchung2004.arkysuite.core.bot

object ToolRules {
    fun isShown(released: Boolean, debugBuild: Boolean, hasData: () -> Boolean): Boolean =
        (released || debugBuild) && hasData()

    fun <T> openTool(saved: T, shown: List<T>, first: T): T = if (saved in shown) saved else first

    fun mayRun(needsAccessibility: Boolean, connected: Boolean): Boolean = connected || !needsAccessibility
}
