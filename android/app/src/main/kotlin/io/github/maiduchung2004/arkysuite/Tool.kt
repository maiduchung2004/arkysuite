package io.github.maiduchung2004.arkysuite

/** The tools the app runs (pref "tool", SPEC 8.8). [key] is stored in the prefs and in history.csv's "tool" column. */
enum class Tool(val key: String, val nameRes: Int) {
    SECRET_SHOP("secret_shop", R.string.tool_secret_shop),
    IDLE_FORGE("idle_forge", R.string.tool_idle_forge);

    companion object {
        /** Unknown or missing keys (older prefs, history rows written before the tool column) are Secret Shop. */
        fun of(key: String?): Tool = entries.firstOrNull { it.key == key } ?: SECRET_SHOP
    }
}
