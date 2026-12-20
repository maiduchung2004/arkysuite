package io.github.maiduchung2004.arkysuite.core.ui

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** Reads the app's colors.xml (light) and values-night/colors.xml (dark), mixes the tones like the app does and
 *  checks every pair the app draws: text >= 4.5:1, rings and outlines >= 3:1 (WCAG 2.1 1.4.3 / 1.4.11). A colour
 *  change that makes something hard to read fails here, with the pair and its ratio. */
class PaletteTest {
    private val res = File("../app/src/main/res")

    /** name -> raw value of one file, comments left out; any attributes besides name are allowed. */
    private fun entries(file: String): Map<String, String> {
        val text = File(res, file).readText().replace(Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL), "")
        val entry = Regex("""<color\b[^>]*\bname=["'](\w+)["'][^>]*>\s*([^<]*?)\s*</color>""")
        return entry.findAll(text).associate { it.groupValues[1] to it.groupValues[2] }
    }

    /** name -> ARGB of one theme: the light file, then the night file on top; `@color/x` follows x. */
    private fun colors(dark: Boolean): Map<String, Int> {
        val raw = LinkedHashMap(entries("values/colors.xml"))
        if (dark) raw.putAll(entries("values-night/colors.xml"))
        fun resolve(name: String, v: String, depth: Int = 0): Int {
            require(depth < 8) { "$name: alias loop at $v" }
            if (v.startsWith("@color/")) {
                val to = v.removePrefix("@color/")
                return resolve(name, requireNotNull(raw[to]) { "$name: $v is not in colors.xml" }, depth + 1)
            }
            val hex = v.removePrefix("#")
            require(v.startsWith("#") && (hex.length == 6 || hex.length == 8) && hex.all { it.isLetterOrDigit() }) {
                "$name: write $v as #RRGGBB or #AARRGGBB (only these are checked)"
            }
            return (if (hex.length == 6) "FF$hex" else hex).toLong(16).toInt()
        }
        return raw.mapValues { (k, v) -> resolve(k, v) }
    }

    /** The BASE names: the light arky_* names, the dark_* names and mustard. */
    private fun isBase(name: String) = name.startsWith("arky_") || name.startsWith("dark_") || name == "mustard"

    private fun base(c: Map<String, Int>) = Palette.Base(
        bg = c.getValue("arky_bg"), card = c.getValue("arky_card"), fg = c.getValue("arky_fg"),
        muted = c.getValue("arky_muted"), primary = c.getValue("arky_primary"), warn = c.getValue("warn_amber"),
        ok = c.getValue("ok_green"), err = c.getValue("err_red"),
    )

    private fun hex(c: Int) = "#%06X".format(c and 0xFFFFFF)

    private fun check(dark: Boolean) {
        val c = colors(dark)
        // contrast and mix ignore alpha, so the base colours must be opaque
        val seeThrough = c.filter { (k, v) -> isBase(k) && (v ushr 24) != 0xFF }.keys
        assertTrue(seeThrough.isEmpty(), "base colours with alpha: $seeThrough")
        val b = base(c)
        val t = Palette.tones(b, dark)
        val theme = if (dark) "dark" else "light"
        // (what, foreground, background, minimum)
        val text = 4.5
        val part = 3.0
        val pairs = listOf(
            Triple("text on card", b.fg to b.card, text),
            Triple("text on page", b.fg to b.bg, text),
            Triple("muted text on card", b.muted to b.card, text),
            Triple("muted text on page", b.muted to b.bg, text),
            Triple("muted tab label on bar", b.muted to c.getValue("arky_bar"), text),
            Triple("picked tab label on bar", b.primary to c.getValue("arky_bar"), text),
            Triple("heading / link on card", b.primary to b.card, text),
            Triple("heading on page", b.primary to b.bg, text),
            Triple("main button text", c.getValue("arky_on_primary") to b.primary, text),
            Triple("drawer pill text", b.fg to t.navActive, text),
            Triple("drawer pill muted text", b.muted to t.navActive, text),
            Triple("drawer pill icon", b.primary to t.navActive, part),
            Triple("picked segment text", b.fg to t.select, text),
            Triple("warning text on card", b.warn to b.card, text),
            Triple("permissions title on its card", b.warn to t.warnFill, text),
            Triple("permission row text", b.fg to t.warnFill, text),
            Triple("ok text on card", b.ok to b.card, text),
            Triple("done pill", b.ok to t.okFill, text),
            Triple("ready bar text", b.fg to t.okFill, text),
            Triple("ready bar arrow", b.muted to t.okFill, text),
            Triple("error text on card", b.err to b.card, text),
            Triple("error pill", b.err to t.errFill, text),
            Triple("update banner text", c.getValue("arky_on_accent") to c.getValue("arky_accent"), text),
            Triple("outlines and segment edges (muted) on card", b.muted to b.card, part),
            // the green disc (Ui.okDisc: permission rows, ready bar, guide step done): the check is knocked out in the card
            // colour, the disc sits on the card or on the ready bar
            Triple("ok disc check", b.card to b.ok, part),
            Triple("ok disc on card", b.ok to b.card, part),
            Triple("ok disc on ready bar", b.ok to t.okFill, part),
            Triple("guide step later", b.fg to c.getValue("arky_border"), text),
            // floating panel (one set for both themes; its fill alpha left out)
            Triple("panel text", c.getValue("panel_text") to c.getValue("panel_bg"), text),
            Triple("panel dim text", c.getValue("panel_text_dim") to c.getValue("panel_bg"), text),
            Triple("panel Start text", c.getValue("panel_start_fg") to c.getValue("panel_start"), text),
            Triple("panel Start on panel", c.getValue("panel_start") to c.getValue("panel_bg"), part),
            Triple("panel Settings text", c.getValue("panel_on_btn") to c.getValue("panel_btn_sec"), text),
            Triple("panel Stop text", c.getValue("panel_on_btn") to c.getValue("stop_red"), text),
        )
        val bad = pairs.mapNotNull { (what, p, min) ->
            val r = Palette.contrast(p.first, p.second)
            if (r < min) "$theme: $what ${hex(p.first)} on ${hex(p.second)} = ${"%.2f".format(r)} < $min" else null
        }
        assertTrue(bad.isEmpty(), bad.joinToString("\n"))
    }

    @Test fun lightThemeContrast() = check(dark = false)

    @Test fun darkThemeContrast() = check(dark = true)

    @Test fun darkThemeSetsEveryBaseName() {
        // a name the night file misses silently falls back to the light colour; only the accent is shared
        val shared = setOf("arky_accent")
        val light = entries("values/colors.xml").keys.filter { it.startsWith("arky_") }
        val missing = light - entries("values-night/colors.xml").keys - shared
        assertTrue(missing.isEmpty(), "values-night/colors.xml misses $missing")
    }

    @Test fun panelIsTheSameInBothThemes() {
        // the panel is drawn from a service, whose night mode is the system's, not the app's toggle
        val light = colors(dark = false)
        val dark = colors(dark = true)
        val differ = light.keys.filter { it.startsWith("panel_") && light[it] != dark[it] }
        assertTrue(differ.isEmpty(), "panel colours differ between themes: $differ")
    }

    @Test fun mixMatchesHandValues() {
        // 10% mustard on the dark card, the value first checked on the emulator (18/12)
        assertEquals(0xFF422F43.toInt(), Palette.mix(0xFF312243.toInt(), 0xFFD9A846.toInt(), 0.10f))
        assertEquals(0xFFFFFFFF.toInt(), Palette.mix(0xFFFFFFFF.toInt(), 0xFF000000.toInt(), 0f))
    }
}
