package io.github.maiduchung2004.arkysuite

import androidx.core.view.isVisible
import android.annotation.SuppressLint
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.LayerDrawable
import android.graphics.drawable.RippleDrawable
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.TouchDelegate
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.graphics.ColorUtils
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.text.NumFmt
import kotlin.math.abs

/**
 * The floating panel (SPEC 5.4). Built in code (no Compose) to keep the APK small. Three forms:
 * - FULL: title, status, message, counters, Start / Stop; shown while nothing runs;
 * - COMPACT: one row (status dot, refreshes, Covenant, Mystic, Stop) for the panel safe zone during a run;
 *   Idle Forge: three short lines (sold / upgrades, FEVER / Mission, Challenge won / Request) and Stop;
 * - BUBBLE: a Stop button of at most 48 dp when even the compact row does not fit.
 * [setTool] switches the title, the settings button and the counters between Secret Shop and Idle Forge.
 * The app name is always visible in FULL and COMPACT ("A" badge) form; the bubble shows "Stop".
 */
@SuppressLint("ViewConstructor", "SetTextI18n")
class PanelView(ctx: Context, private val listener: Listener) : FrameLayout(ctx) {

    interface Listener {
        fun onStart()
        fun onSettings()
        fun onStop()
        fun onClose()
        fun onOutsideTouch()
        /** Drag of the panel by [dx], [dy] px; [done] at the end of the drag. */
        fun onDrag(dx: Int, dy: Int, done: Boolean)
        /** The panel was laid out again (its size may have changed). */
        fun onPanelLayout()
    }

    enum class Form { FULL, COMPACT, BUBBLE }
    /** Status dot: grey idle, green running, amber stopping (after the first Stop), red error. */
    enum class Dot { IDLE, RUN, STOPPING, ERROR }

    private val density = resources.displayMetrics.density
    private fun dp(v: Float) = (v * density).toInt()

    var form = Form.FULL
        private set

    // FULL
    private val full = LinearLayout(ctx)
    private val title = TextView(ctx)
    private val statusDot = View(ctx)
    private val statusText = TextView(ctx)
    private val message = TextView(ctx)
    private val countersBox = LinearLayout(ctx)
    private val resRef = TextView(ctx)
    private val resSkySpent = TextView(ctx)
    private val resCov = TextView(ctx)
    private val resMys = TextView(ctx)
    private lateinit var resFpTile: LinearLayout
    private val resFp = TextView(ctx)
    private val resGold = TextView(ctx)
    private val resSkyBal = TextView(ctx)
    private val planRow = LinearLayout(ctx)
    private val planIcons = LinearLayout(ctx)
    private val plan = TextView(ctx)
    // The only gold button of the app, like PC's Start: mustard panel_start, dark text (ratios: core PaletteTest)
    private val btnStart = button(R.string.btn_start_short, color(R.color.panel_start), touchInset = true,
        fg = color(R.color.panel_start_fg))
    private val btnStop = button(R.string.btn_stop, color(R.color.stop_red), touchInset = true)
    private val btnSettings = button(R.string.btn_settings_short, color(R.color.panel_btn_sec), touchInset = true)
    private val btnClose = TextView(ctx)
    // Idle Forge counters (FULL)
    private val forgeBox = LinearLayout(ctx)
    private val forgeSold = TextView(ctx)
    private val forgeUpgrades = TextView(ctx)
    private val forgeFevers = TextView(ctx)
    private val forgeMissions = TextView(ctx)
    private val forgeRequests = TextView(ctx)
    private val forgeChallenges = TextView(ctx)
    // Repeat Battle counters (FULL)
    private val battleBox = LinearLayout(ctx)
    private val battleRuns = TextView(ctx)
    private val battleLeif = TextView(ctx)
    private var currentTool = Tool.SECRET_SHOP
    private var compactStacked = false

    // COMPACT (2-line icon strip that fits PANEL_SAFE_ZONE on small phones & 1280x720)
    private val compact = LinearLayout(ctx)
    private val compactDot = View(ctx)
    private val compactRef = TextView(ctx)
    private val compactSky = TextView(ctx)
    private val compactCov = TextView(ctx)
    private val compactMys = TextView(ctx)
    private lateinit var compactFpIcon: ImageView
    private val compactFp = TextView(ctx)
    private val compactTextCol = LinearLayout(ctx)
    private lateinit var compactTopRow: LinearLayout
    private lateinit var compactBotRow: LinearLayout
    // Idle Forge compact lines
    private val compactForge = LinearLayout(ctx)
    private val compactForgeDot = View(ctx)
    private val compactForgeLines = listOf(TextView(ctx), TextView(ctx), TextView(ctx))
    // Repeat Battle compact line
    private val compactBattle = LinearLayout(ctx)
    private val compactBattleDot = View(ctx)
    private val compactBattleLine = TextView(ctx)
    private val compactStop = button(R.string.btn_stop, color(R.color.stop_red), touchInset = false)

    // BUBBLE
    private val bubble = TextView(ctx)

    private var startEnabled = false

    init {
        buildFull(ctx)
        buildCompact(ctx)
        buildBubble()
        addView(full)
        addView(compact)
        addView(bubble)
        setForm(Form.FULL)
        // Every size change (text growing, form switch) refreshes the panel rect the bot must never tap into.
        addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or, ob ->
            if (l != ol || t != ot || r != or || b != ob) listener.onPanelLayout()
        }
    }

    private fun color(id: Int) = ContextCompat.getColor(context, id)

    /** The panel fill and border: the dark base colours of colors.xml (an alias there cannot carry alpha). */
    private fun panelFill() = ColorUtils.setAlphaComponent(color(R.color.panel_bg), 0xEB)
    private fun panelLine() = ColorUtils.setAlphaComponent(color(R.color.panel_stroke), 0x66)

    private fun panelBg(radius: Float) = GradientDrawable().apply {
        cornerRadius = radius
        setColor(panelFill())
        setStroke(dp(1f), panelLine())
    }

    /** [bg] with a pressed ripple (white, as the panel's buttons and text are white on colour). */
    private fun ripple(bg: Drawable?, mask: Drawable? = null) = RippleDrawable(ColorStateList.valueOf(RIPPLE), bg, mask)

    /** A tap on a panel control: short key haptic (no VIBRATE permission needed), then [action]. */
    private fun View.onTap(action: () -> Unit) = setOnClickListener {
        it.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
        action()
    }

    /**
     * A panel button on [bg]. [touchInset]: a 48 dp tall touch target around the same 36 dp coloured shape (the
     * transparent 6 dp above and below belongs to the button); the compact Stop has no inset (its height must fit the
     * panel safe zone) and gets a TouchDelegate instead. [fg]: the text colour (white on the red / dark buttons).
     */
    private fun button(textId: Int, bg: Int, touchInset: Boolean, fg: Int = color(R.color.panel_on_btn)): TextView = TextView(context).apply {
        setText(textId)
        setTextColor(fg)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        typeface = Typeface.DEFAULT_BOLD
        includeFontPadding = false
        gravity = Gravity.CENTER
        val shape = ripple(GradientDrawable().apply { cornerRadius = dp(8f).toFloat(); setColor(bg) })
        val inset = if (touchInset) dp(6f) else 0
        background = if (touchInset) InsetDrawable(shape, 0, inset, 0, inset) else shape
        minHeight = dp(36f) + 2 * inset
        // After the background: an InsetDrawable's insets would otherwise replace this padding.
        setPadding(dp(10f), dp(6f) + inset, dp(10f), dp(6f) + inset)
        isClickable = true
        isFocusable = false
    }

    private fun dot(v: View, size: Int) {
        v.layoutParams = LinearLayout.LayoutParams(size, size).apply { marginEnd = dp(6f) }
        v.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(color(R.color.dot_idle)) }
    }

    private fun buildFull(ctx: Context) {
        full.orientation = LinearLayout.VERTICAL
        full.background = panelBg(dp(14f).toFloat())
        full.setPadding(dp(10f), dp(8f), dp(10f), dp(10f))
        full.layoutParams = LayoutParams(dp(228f), ViewGroup.LayoutParams.WRAP_CONTENT)

        val header = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val handle = TextView(ctx).apply {
            text = "⠿"
            setTextColor(color(R.color.panel_text_dim))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            setPadding(0, 0, dp(5f), 0)
        }
        title.setText(R.string.panel_title)
        title.setTextColor(color(R.color.panel_text))
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        title.typeface = Typeface.DEFAULT_BOLD
        title.maxLines = 1
        title.ellipsize = TextUtils.TruncateAt.END
        // "Arkysuite · Artena's Idle Forge" is about 180 dp at 13 sp bold, the header leaves about 170 dp: shrink to
        // fit (down to 10 sp), then "…"
        title.setAutoSizeTextTypeUniformWithConfiguration(10, 13, 1, TypedValue.COMPLEX_UNIT_SP)
        btnClose.text = "✕"
        btnClose.setTextColor(color(R.color.panel_text_dim))
        btnClose.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        btnClose.gravity = Gravity.CENTER
        btnClose.minWidth = dp(34f)
        btnClose.setPadding(dp(4f), dp(2f), dp(2f), dp(2f))
        btnClose.background = ripple(null, GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Color.WHITE) })
        btnClose.contentDescription = context.getString(R.string.a11y_close_panel)
        header.addView(handle)
        header.addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        header.addView(btnClose)
        full.addView(header)

        val statusRow = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(3f), 0, 0)
        }
        dot(statusDot, dp(8f))
        statusText.setTextColor(color(R.color.panel_text))
        statusText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f)
        statusRow.addView(statusDot)
        statusRow.addView(statusText)
        full.addView(statusRow)

        message.setTextColor(color(R.color.panel_text_dim))
        message.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
        message.maxLines = 6  // the longest panel text (risk notice + locked hint) needs about 5 lines at 228 dp
        message.ellipsize = TextUtils.TruncateAt.END
        message.setPadding(0, dp(2f), 0, 0)
        full.addView(message)

        countersBox.orientation = LinearLayout.VERTICAL
        countersBox.setPadding(0, dp(5f), 0, dp(7f))
        countersBox.visibility = GONE
        val gap = dp(5f)
        fun tile(bg: Int, iconRes: Int, iconTint: Int?, tv: TextView, textColorRes: Int, bold: Boolean): LinearLayout {
            tv.setTextColor(color(textColorRes))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
            tv.typeface = if (bold) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
            tv.maxLines = 1
            tv.isSingleLine = true
            val ic = smallIcon(iconRes, 14f)
            if (iconTint != null) ic.setColorFilter(color(iconTint))
            return LinearLayout(ctx).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                setPadding(dp(6f), dp(4f), dp(6f), dp(4f))
                background = GradientDrawable().apply { cornerRadius = dp(7f).toFloat(); setColor(bg) }
                addView(ic)
                addView(tv)
            }
        }
        fun tileLp(last: Boolean) = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            if (!last) marginEnd = gap
        }

        // Row 1: Refresh count | Skystone spent (2 equal tiles)
        val cRow1 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        cRow1.addView(tile(color(R.color.panel_tile), R.drawable.ic_refresh, R.color.panel_text, resRef, R.color.panel_text, true), tileLp(false))
        cRow1.addView(tile(color(R.color.panel_tile), R.drawable.ic_item_skystone, null, resSkySpent, R.color.panel_text, true), tileLp(true))

        // Row 2: Bought items (3 equal tiles; 2 when Friendship is off)
        val cRow2 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow2.addView(tile(color(R.color.panel_tile), R.drawable.ic_item_covenant, null, resCov, R.color.panel_text, true), tileLp(false))
        val mysTile = tile(color(R.color.panel_tile), R.drawable.ic_item_mystic, null, resMys, R.color.panel_text, true)
        cRow2.addView(mysTile, tileLp(false))
        resFpTile = tile(color(R.color.panel_tile), R.drawable.ic_item_friendship, null, resFp, R.color.panel_text, true)
        cRow2.addView(resFpTile, tileLp(true))

        // Row 3: Current balances (2 equal subtle tiles)
        val cRow3 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow3.addView(tile(color(R.color.panel_tile_dim), R.drawable.ic_item_gold, null, resGold, R.color.panel_text_dim, false), tileLp(false))
        cRow3.addView(tile(color(R.color.panel_tile_dim), R.drawable.ic_item_skystone, null, resSkyBal, R.color.panel_text_dim, false), tileLp(true))

        countersBox.addView(cRow1, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow2, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow3, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(countersBox)

        // Idle Forge: Sold | Upgrades, FEVER | Mission, Challenge won | Request
        forgeBox.orientation = LinearLayout.VERTICAL
        forgeBox.setPadding(0, dp(5f), 0, dp(7f))
        forgeBox.visibility = GONE
        fun textTile(tv: TextView): LinearLayout {
            tv.setTextColor(color(R.color.panel_text))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
            tv.typeface = Typeface.DEFAULT_BOLD
            tv.maxLines = 1
            tv.isSingleLine = true
            tv.ellipsize = TextUtils.TruncateAt.END
            return LinearLayout(ctx).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                setPadding(dp(6f), dp(4f), dp(6f), dp(4f))
                background = GradientDrawable().apply { cornerRadius = dp(7f).toFloat(); setColor(color(R.color.panel_tile)) }
                addView(tv)
            }
        }
        val fRow1 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        fRow1.addView(textTile(forgeSold), tileLp(false))
        fRow1.addView(textTile(forgeUpgrades), tileLp(true))
        val fRow2 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        fRow2.addView(textTile(forgeFevers), tileLp(false))
        fRow2.addView(textTile(forgeMissions), tileLp(true))
        val fRow3 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        fRow3.addView(textTile(forgeChallenges), tileLp(false))
        fRow3.addView(textTile(forgeRequests), tileLp(true))
        for (r in listOf(fRow1, fRow2, fRow3)) {
            forgeBox.addView(r, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        full.addView(forgeBox)

        // Repeat Battle: Runs | Leif
        battleBox.orientation = LinearLayout.VERTICAL
        battleBox.setPadding(0, dp(5f), 0, dp(7f))
        battleBox.visibility = GONE
        val bRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        bRow.addView(textTile(battleRuns), tileLp(false))
        bRow.addView(textTile(battleLeif), tileLp(true))
        battleBox.addView(bRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(battleBox)

        planRow.orientation = LinearLayout.HORIZONTAL
        planRow.gravity = Gravity.CENTER_VERTICAL
        planRow.setPadding(0, 0, 0, dp(6f))
        planIcons.orientation = LinearLayout.HORIZONTAL
        planIcons.gravity = Gravity.CENTER_VERTICAL
        plan.setTextColor(color(R.color.panel_text_dim))
        plan.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        plan.maxLines = 2
        plan.ellipsize = TextUtils.TruncateAt.END
        planRow.addView(planIcons)
        planRow.addView(plan, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        planRow.visibility = GONE
        full.addView(planRow)

        val row = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        row.addView(btnSettings, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f).apply {
            marginEnd = dp(6f)
        })
        row.addView(btnStart, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.1f))
        row.addView(btnStop, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(row)

        btnSettings.onTap { listener.onSettings() }
        btnStart.onTap { listener.onStart() }
        btnStop.onTap { listener.onStop() }
        btnClose.onTap { listener.onClose() }
        // The ✕ is small to keep the header short: touches in the panel's top-right corner around it (the top and
        // right padding and the start of the status row, at least CLOSE_TOUCH_DP high) also close the panel.
        full.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            if (btnClose.visibility != VISIBLE || btnClose.width == 0) { full.touchDelegate = null; return@addOnLayoutChangeListener }
            val r = Rect(0, 0, btnClose.width, btnClose.height)
            full.offsetDescendantRectToMyCoords(btnClose, r)
            r.top = 0
            r.right = full.width
            r.bottom = maxOf(r.bottom, dp(CLOSE_TOUCH_DP))
            full.touchDelegate = TouchDelegate(r, btnClose)
        }
    }


    private fun smallIcon(resId: Int, sizeDp: Float = 13f): ImageView = ImageView(context).apply {
        setImageResource(resId)
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(sizeDp)
        layoutParams = LinearLayout.LayoutParams(sz, sz).apply { marginEnd = dp(3f) }
    }

    private fun buildCompact(ctx: Context) {
        compact.orientation = LinearLayout.HORIZONTAL
        compact.gravity = Gravity.CENTER_VERTICAL
        compact.background = panelBg(dp(11f).toFloat())
        compact.setPadding(dp(8f), dp(5f), dp(6f), dp(5f))
        compact.layoutParams = LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)

        compactTextCol.orientation = LinearLayout.VERTICAL
        val topRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        compactTopRow = topRow
        dot(compactDot, dp(7f))
        compactRef.setTextColor(color(R.color.panel_text))
        compactRef.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        compactRef.typeface = Typeface.DEFAULT_BOLD
        compactRef.maxLines = 1
        compactRef.setPadding(0, 0, dp(6f), 0)
        compactSky.setTextColor(color(R.color.panel_text))
        compactSky.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        compactSky.typeface = Typeface.DEFAULT_BOLD
        compactSky.maxLines = 1
        topRow.addView(compactDot)
        topRow.addView(compactRef)
        topRow.addView(View(ctx), LinearLayout.LayoutParams(dp(6f), 1, 1f))
        topRow.addView(smallIcon(R.drawable.ic_item_skystone, 13f))
        topRow.addView(compactSky)

        val botRow = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(2f), 0, 0)
        }
        compactBotRow = botRow
        compactCov.setTextColor(color(R.color.panel_text_dim))
        compactCov.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        compactCov.setPadding(0, 0, dp(7f), 0)
        compactMys.setTextColor(color(R.color.panel_text_dim))
        compactMys.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        compactMys.setPadding(0, 0, dp(7f), 0)
        compactFpIcon = smallIcon(R.drawable.ic_item_friendship, 13f)
        compactFp.setTextColor(color(R.color.panel_text_dim))
        compactFp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        botRow.addView(smallIcon(R.drawable.ic_item_covenant, 13f))
        botRow.addView(compactCov)
        botRow.addView(smallIcon(R.drawable.ic_item_mystic, 13f))
        botRow.addView(compactMys)
        botRow.addView(compactFpIcon)
        botRow.addView(compactFp)

        compactTextCol.addView(topRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        compactTextCol.addView(botRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        // Idle Forge: three short lines, the status dot on the first
        compactForge.orientation = LinearLayout.VERTICAL
        compactForge.visibility = GONE
        dot(compactForgeDot, dp(7f))
        for ((i, tv) in compactForgeLines.withIndex()) {
            tv.setTextColor(color(if (i == 0) R.color.panel_text else R.color.panel_text_dim))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
            if (i == 0) tv.typeface = Typeface.DEFAULT_BOLD
            tv.maxLines = 1
            tv.isSingleLine = true
            tv.ellipsize = TextUtils.TruncateAt.END
            val line = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            if (i == 0) line.addView(compactForgeDot)
            line.addView(tv)
            compactForge.addView(line, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        compactTextCol.addView(compactForge, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        // Repeat Battle: one short line with status dot
        compactBattle.orientation = LinearLayout.HORIZONTAL
        compactBattle.gravity = Gravity.CENTER_VERTICAL
        compactBattle.visibility = GONE
        dot(compactBattleDot, dp(7f))
        compactBattleLine.setTextColor(color(R.color.panel_text))
        compactBattleLine.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        compactBattleLine.typeface = Typeface.DEFAULT_BOLD
        compactBattleLine.maxLines = 1
        compactBattleLine.isSingleLine = true
        compactBattleLine.ellipsize = TextUtils.TruncateAt.END
        compactBattle.addView(compactBattleDot)
        compactBattle.addView(compactBattleLine)
        compactTextCol.addView(compactBattle, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        compactStop.minHeight = dp(30f)
        compactStop.maxLines = 1
        compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
        compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))

        compact.addView(compactTextCol)
        compact.addView(compactStop)
        setCompactStacked(false)
        compactStop.onTap { listener.onStop() }
        // The compact form's size is capped by the panel safe zone, so the Stop button cannot grow to 48 dp: touches
        // in the whole height of the row to the right of the text (stacked: the whole width below the text) go to Stop.
        compact.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            if (compactStop.width == 0) return@addOnLayoutChangeListener
            compact.touchDelegate = TouchDelegate(
                if (compactStacked) Rect(0, compactTextCol.bottom, compact.width, compact.height)
                else Rect(compactTextCol.right, 0, compact.width, compact.height), compactStop)
        }
    }

    /**
     * Compact form layout: the lines with Stop on their right (a row), or, when the row is too wide for a narrow
     * Idle Forge safe zone (16:9 and 4:3 screens), the lines with a full-width Stop below them (stacked).
     */
    private fun setCompactStacked(stacked: Boolean) {
        compactStacked = stacked
        compact.orientation = if (stacked) LinearLayout.VERTICAL else LinearLayout.HORIZONTAL
        compact.gravity = if (stacked) Gravity.START else Gravity.CENTER_VERTICAL
        compactTextCol.layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply { if (stacked) bottomMargin = dp(3f) else marginEnd = dp(8f) }
        compactStop.layoutParams = LinearLayout.LayoutParams(
            if (stacked) ViewGroup.LayoutParams.MATCH_PARENT else ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    private fun buildBubble() {
        val size = dp(48f)
        bubble.layoutParams = LayoutParams(size, size)
        bubble.setText(R.string.btn_stop)
        bubble.setTextColor(color(R.color.panel_on_btn))
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        bubble.typeface = Typeface.DEFAULT_BOLD
        bubble.includeFontPadding = false
        bubble.gravity = Gravity.CENTER
        bubble.maxLines = 2
        // A red Stop disc inside a thin ring in the panel's colours, so the bubble reads as the Arkysuite panel
        val ring = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(panelFill())
            setStroke(dp(1f), panelLine())
        }
        val disc = InsetDrawable(GradientDrawable().apply {
            shape = GradientDrawable.OVAL; setColor(color(R.color.stop_red))
        }, dp(3f))
        bubble.background = ripple(LayerDrawable(arrayOf(ring, disc)),
            GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Color.WHITE) })
        bubble.contentDescription = context.getString(R.string.app_name) + " " + context.getString(R.string.btn_stop)
        bubble.onTap { listener.onStop() }
    }

    // ------------------------------------------------------------------ drag from anywhere
    // The panel moves when a finger drags anywhere on it (not only the header): a touch that moves past the touch slop
    // is taken from the button under it (the button gets CANCEL, so no tap) and moves the panel; a touch that stays
    // still is a normal tap. The bubble works the same way (drag it, or tap it to Stop).
    private val slop = ViewConfiguration.get(ctx).scaledTouchSlop
    private var downX = 0f
    private var downY = 0f
    private var lastX = 0f
    private var lastY = 0f
    private var dragging = false

    private fun trackDown(e: MotionEvent) {
        downX = e.rawX; downY = e.rawY; lastX = downX; lastY = downY; dragging = false
    }

    private fun pastSlop(e: MotionEvent) = abs(e.rawX - downX) > slop || abs(e.rawY - downY) > slop

    override fun onInterceptTouchEvent(ev: MotionEvent): Boolean {
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> trackDown(ev)
            MotionEvent.ACTION_MOVE -> if (!dragging && pastSlop(ev)) dragging = true
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> dragging = false
        }
        return dragging
    }

    @SuppressLint("ClickableViewAccessibility")      // the panel itself has no click action, only drag
    override fun onTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> trackDown(e)                      // touch on a part with no button
            MotionEvent.ACTION_MOVE -> {
                if (!dragging && pastSlop(e)) dragging = true
                if (dragging) {
                    // from the down point, so the panel keeps the same spot under the finger
                    val dx = e.rawX - lastX; val dy = e.rawY - lastY
                    lastX = e.rawX; lastY = e.rawY
                    listener.onDrag(dx.toInt(), dy.toInt(), false)
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                if (dragging) listener.onDrag(0, 0, true)
                dragging = false
            }
        }
        return true
    }

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_OUTSIDE) {
            listener.onOutsideTouch()
            return true
        }
        return super.dispatchTouchEvent(ev)
    }

    fun setForm(f: Form) {
        form = f
        full.visibility = if (f == Form.FULL) VISIBLE else GONE
        compact.visibility = if (f == Form.COMPACT) VISIBLE else GONE
        bubble.visibility = if (f == Form.BUBBLE) VISIBLE else GONE
    }

    /** Measure the given form at WRAP_CONTENT (px), without changing the current form. */
    fun measureForm(f: Form): Pair<Int, Int> {
        val v = when (f) { Form.FULL -> full; Form.COMPACT -> compact; Form.BUBBLE -> bubble }
        val old = v.visibility
        v.visibility = VISIBLE
        val lp = v.layoutParams
        val ws = if (lp.width > 0) MeasureSpec.makeMeasureSpec(lp.width, MeasureSpec.EXACTLY)
        else MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
        val hs = if (lp.height > 0) MeasureSpec.makeMeasureSpec(lp.height, MeasureSpec.EXACTLY)
        else MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
        v.measure(ws, hs)
        v.visibility = old
        return Pair(v.measuredWidth, v.measuredHeight)
    }

    /** Shrink the compact 2-line icon strip to fit both [maxW] and [maxH] px (PANEL_SAFE_ZONE). */
    fun fitCompact(maxW: Int, maxH: Int) {
        if (currentTool == Tool.IDLE_FORGE) { fitForgeCompact(maxW, maxH); return }
        if (currentTool == Tool.REPEAT_BATTLE) { fitBattleCompact(maxW, maxH); return }
        var sp = 11f
        while (sp >= 8.5f) {
            compactRef.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
            compactSky.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
            val sub = (sp - 0.5f).coerceAtLeast(8f)
            compactCov.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
            compactMys.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
            compactFp.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
            compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
            compactStop.minHeight = minOf(dp(30f), (maxH * 0.72f).toInt())
            fitStopLabels()
            val (cw, ch) = measureForm(Form.COMPACT)
            if (cw <= maxW && ch <= maxH) return
            sp -= 0.5f
        }
    }

    /**
     * Idle Forge compact lines: shrink to fit [maxW] x [maxH] px (the forge panel safe zone), measured with 4-digit
     * counters, then pin the lines to that width (longer text is cut with "…"), so the row never grows during a run
     * (a panel outside the forge safe zone ends the session, SPEC 11.3).
     */
    private fun fitForgeCompact(maxW: Int, maxH: Int) {
        val shown = compactForgeLines.map { it.text }
        val wide = NumFmt.number(9_999)
        forgeCompactLines(wide, wide, wide, wide, wide, wide)
        compactForge.layoutParams = (compactForge.layoutParams as LinearLayout.LayoutParams).apply {
            width = ViewGroup.LayoutParams.WRAP_CONTENT
        }
        // First the row (Stop on the right); if it does not fit even at 8 sp, the stacked form (Stop below).
        fit@ for (stacked in listOf(false, true)) {
            setCompactStacked(stacked)
            var sp = 11f
            while (sp >= 8f) {
                for ((i, tv) in compactForgeLines.withIndex()) {
                    tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, if (i == 0) sp else (sp - 0.5f).coerceAtLeast(8f))
                }
                compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                compactStop.minHeight = if (stacked) 0 else minOf(dp(30f), (maxH * 0.72f).toInt())
                if (stacked) compactStop.setPadding(dp(10f), dp(3f), dp(10f), dp(3f))
                else compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))
                fitStopLabels()
                val (cw, ch) = measureForm(Form.COMPACT)
                if (cw <= maxW && ch <= maxH) break@fit
                sp -= 0.5f
            }
        }
        val w = compactForge.measuredWidth
        compactForge.layoutParams = (compactForge.layoutParams as LinearLayout.LayoutParams).apply { width = w }
        for ((i, tv) in compactForgeLines.withIndex()) tv.text = shown[i]
    }

    private fun fitBattleCompact(maxW: Int, maxH: Int) {
        fit@ for (stacked in listOf(false, true)) {
            setCompactStacked(stacked)
            var sp = 11f
            while (sp >= 8f) {
                compactBattleLine.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                compactStop.minHeight = if (stacked) 0 else minOf(dp(30f), (maxH * 0.72f).toInt())
                if (stacked) compactStop.setPadding(dp(10f), dp(3f), dp(10f), dp(3f))
                else compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))
                fitStopLabels()
                val (cw, ch) = measureForm(Form.COMPACT)
                if (cw <= maxW && ch <= maxH) break@fit
                sp -= 0.5f
            }
        }
    }

    /** The Stop bubble at most [maxPx] wide and high (48 dp normally); a small forge safe zone gets a smaller one. */
    fun fitBubble(maxPx: Int) {
        val size = minOf(dp(48f), maxPx).coerceAtLeast(1)
        bubble.layoutParams = LayoutParams(size, size)
        bubbleScale = size / dp(48f).toFloat()       // the label shrinks with a smaller bubble, so it stays inside the disc
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, bubbleTextSp())
    }

    private var bubbleScale = 1f
    private var bubbleNow = false
    private fun bubbleTextSp() = (if (bubbleNow) 9.5f else 11f) * bubbleScale

    /**
     * Give the compact Stop button the width of its longest label ("Stop" / "Stop now") so the row keeps its size
     * when the label changes during a run (a wider row could reach a shop region and end the session).
     */
    private fun fitStopLabels() {
        val p = compactStop.paint
        val w = maxOf(p.measureText(context.getString(R.string.btn_stop)),
            p.measureText(context.getString(R.string.btn_stop_now)))
        compactStop.minWidth = kotlin.math.ceil(w).toInt() + compactStop.paddingLeft + compactStop.paddingRight
    }

    /** Stop buttons read "Stop now" after a first (graceful) Stop: a second press stops at once. */
    fun setStopNow(now: Boolean) {
        val id = if (now) R.string.btn_stop_now else R.string.btn_stop
        btnStop.setText(id)
        compactStop.setText(id)
        bubble.setText(id)
        bubbleNow = now
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, bubbleTextSp())
        bubble.contentDescription = context.getString(R.string.app_name) + " " + context.getString(id)
    }

    fun setDot(d: Dot) {
        val c = when (d) {
            Dot.IDLE -> color(R.color.dot_idle); Dot.RUN -> color(R.color.dot_run); Dot.ERROR -> color(R.color.dot_error)
            Dot.STOPPING -> color(R.color.dot_stopping)
        }
        (statusDot.background as GradientDrawable).setColor(c)
        (compactDot.background as GradientDrawable).setColor(c)
        (compactForgeDot.background as GradientDrawable).setColor(c)
        (compactBattleDot.background as GradientDrawable).setColor(c)
    }

    fun setStatus(text: String) { statusText.text = text }

    fun setStatusAndMessage(status: String, msg: String?) {
        if (!msg.isNullOrEmpty() && !msg.contains('\n') && msg.length <= 32) {
            statusText.text = "$status · $msg"
            message.text = ""
            message.visibility = GONE
        } else {
            statusText.text = status
            setMessage(msg)
        }
    }

    fun setMessage(text: String?) {
        message.text = text ?: ""
        message.visibility = if (text.isNullOrEmpty()) GONE else VISIBLE
    }

    fun clearCounters() {
        countersBox.visibility = GONE
        forgeBox.visibility = GONE
        battleBox.visibility = GONE
    }

    /** Switch title, compact layout and counters for [tool]. */
    fun setTool(tool: Tool) {
        currentTool = tool
        title.setText(when (tool) {
            Tool.SECRET_SHOP -> R.string.panel_title
            Tool.IDLE_FORGE -> R.string.panel_title_forge
            Tool.REPEAT_BATTLE -> R.string.panel_title_battle
        })
        compactTopRow.visibility = if (tool == Tool.SECRET_SHOP) VISIBLE else GONE
        compactBotRow.visibility = if (tool == Tool.SECRET_SHOP) VISIBLE else GONE
        compactForge.visibility = if (tool == Tool.IDLE_FORGE) VISIBLE else GONE
        compactBattle.visibility = if (tool == Tool.REPEAT_BATTLE) VISIBLE else GONE
        if (tool != Tool.SECRET_SHOP) countersBox.visibility = GONE
        if (tool != Tool.IDLE_FORGE) forgeBox.visibility = GONE
        if (tool != Tool.REPEAT_BATTLE) battleBox.visibility = GONE
        if (tool != Tool.IDLE_FORGE) {
            fitBubble(dp(48f))      // a Forge run may have shrunk it, stacked the compact form and pinned its width
            setCompactStacked(false)
            compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))
            compactForge.layoutParams = (compactForge.layoutParams as LinearLayout.LayoutParams).apply {
                width = ViewGroup.LayoutParams.WRAP_CONTENT
            }
        }
    }

    /** Repeat Battle counters (FULL tiles and compact line). */
    fun setBattleCounters(runs: String, leif: String) {
        val c = context
        val runsText = c.getString(R.string.battle_tile_runs, runs)
        val leifText = c.getString(R.string.battle_tile_leif, leif)
        battleRuns.text = runsText
        battleLeif.text = leifText
        compactBattleLine.text = "$runsText · $leifText"
        battleBox.visibility = VISIBLE
        planRow.visibility = GONE
    }

    /** Idle Forge counters (FULL tiles and the compact lines). */
    fun setForgeCounters(sold: String, upgrades: String, fevers: String, challenges: String, missions: String,
                         requests: String) {
        val c = context
        forgeSold.text = c.getString(R.string.forge_tile_sold, sold)
        forgeUpgrades.text = c.getString(R.string.forge_tile_upgrades, upgrades)
        forgeFevers.text = c.getString(R.string.forge_tile_fevers, fevers)
        forgeMissions.text = c.getString(R.string.forge_tile_missions, missions)
        forgeChallenges.text = c.getString(R.string.forge_tile_challenges, challenges)
        forgeRequests.text = c.getString(R.string.forge_tile_requests, requests)
        forgeCompactLines(sold, upgrades, fevers, challenges, missions, requests)
        forgeBox.visibility = VISIBLE
        planRow.visibility = GONE
    }

    private fun forgeCompactLines(sold: String, upgrades: String, fevers: String, challenges: String, missions: String,
                                  requests: String) {
        val c = context
        compactForgeLines[0].text = c.getString(R.string.forge_tile_sold, sold) + " · " +
            c.getString(R.string.forge_tile_upgrades, upgrades)
        compactForgeLines[1].text = c.getString(R.string.forge_tile_fevers, fevers) + " · " +
            c.getString(R.string.forge_tile_missions, missions)
        compactForgeLines[2].text = c.getString(R.string.forge_tile_challenges, challenges) + " · " +
            c.getString(R.string.forge_tile_requests, requests)
    }

    fun setCounters(refLine: String, skySpent: String, cov: String, mys: String, fp: String?, gold: String, skyBal: String) {
        resRef.text = refLine
        resSkySpent.text = skySpent
        resCov.text = cov
        resMys.text = mys
        val showFp = fp != null
        resFpTile.visibility = if (showFp) VISIBLE else GONE
        ((resMys.parent as View).layoutParams as LinearLayout.LayoutParams).marginEnd = if (showFp) dp(5f) else 0
        resFp.text = fp ?: ""
        resGold.text = gold
        resSkyBal.text = skyBal
        countersBox.visibility = VISIBLE
        planRow.visibility = GONE
    }

    fun setCompact(refText: String, skyText: String, cov: String, mys: String, fp: String?) {
        compactRef.text = refText
        compactSky.text = skyText
        compactCov.text = cov
        compactMys.text = mys
        val showFp = fp != null
        compactFpIcon.visibility = if (showFp) VISIBLE else GONE
        compactFp.visibility = if (showFp) VISIBLE else GONE
        compactFp.text = fp ?: ""
    }

    /** What a Start would buy (item icons + cap text, idle only; null hides it). */
    fun setPlan(items: List<Item>, capText: String?) {
        planIcons.removeAllViews()
        for (it in items) {
            planIcons.addView(smallIcon(Ui.itemIconRes(it), 16f).apply {
                (layoutParams as LinearLayout.LayoutParams).marginEnd = dp(4f)
            })
        }
        plan.text = capText ?: ""   // right after the icons, no "·" between (user choice 18/12)
        planRow.visibility = if (countersBox.isVisible || forgeBox.isVisible ||
            battleBox.isVisible || (items.isEmpty() && capText.isNullOrEmpty())) GONE else VISIBLE
    }

    /** Idle Forge / Repeat Battle idle plan: one line of text, no icons. */
    fun setPlanText(text: String) {
        planIcons.removeAllViews()
        plan.text = text
        planRow.visibility = if (countersBox.isVisible || forgeBox.isVisible ||
            battleBox.isVisible) GONE else VISIBLE
    }

    /** Buttons for the idle / running states. Start stays tappable when locked so a tap explains why. */
    fun setButtons(running: Boolean, startOk: Boolean) {
        startEnabled = startOk
        btnStart.visibility = if (running) GONE else VISIBLE
        btnSettings.visibility = if (running) GONE else VISIBLE
        btnStart.alpha = if (startOk) 1f else 0.4f
        btnStop.visibility = if (running) VISIBLE else GONE
        btnClose.visibility = if (running) GONE else VISIBLE
        if (running) planRow.visibility = GONE
    }

    private companion object {
        /** Pressed ripple over the coloured buttons. */
        const val RIPPLE = 0x40FFFFFF
        /** Smallest height of the ✕ touch area (dp). */
        const val CLOSE_TOUCH_DP = 44f
    }
}
