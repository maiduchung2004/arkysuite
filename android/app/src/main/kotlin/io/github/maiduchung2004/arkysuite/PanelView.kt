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

@SuppressLint("ViewConstructor", "SetTextI18n")
class PanelView(ctx: Context, private val listener: Listener) : FrameLayout(ctx) {

    interface Listener {
        fun onStart()
        fun onSettings()
        fun onStop()
        fun onClose()
        fun onOutsideTouch()
        fun onDrag(dx: Int, dy: Int, done: Boolean)
        fun onPanelLayout()
    }

    enum class Form { FULL, COMPACT, BUBBLE }
    enum class Dot { IDLE, RUN, STOPPING, ERROR }

    private val density = resources.displayMetrics.density
    private fun dp(v: Float) = (v * density).toInt()

    var form = Form.FULL
        private set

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
    private val btnStart = button(R.string.btn_start_short, color(R.color.panel_start), touchInset = true,
        fg = color(R.color.panel_start_fg))
    private val btnStop = button(R.string.btn_stop, color(R.color.stop_red), touchInset = true)
    private val btnSettings = button(R.string.btn_settings_short, color(R.color.panel_btn_sec), touchInset = true)
    private val btnClose = TextView(ctx)
    private val forgeBox = LinearLayout(ctx)
    private val forgeSold = TextView(ctx)
    private val forgeUpgrades = TextView(ctx)
    private val forgeFevers = TextView(ctx)
    private val forgeMissions = TextView(ctx)
    private val forgeRequests = TextView(ctx)
    private val forgeChallenges = TextView(ctx)
    private val pairBox = LinearLayout(ctx)
    private val pairFirst = TextView(ctx)
    private val pairSecond = TextView(ctx)
    private var currentTool = Tool.SECRET_SHOP
    private var compactStacked = false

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
    private val compactForge = LinearLayout(ctx)
    private val compactForgeDot = View(ctx)
    private val compactForgeLines = listOf(TextView(ctx), TextView(ctx), TextView(ctx))
    private val compactPair = LinearLayout(ctx)
    private val compactPairDot = View(ctx)
    private val compactPairLine = TextView(ctx)
    private val compactStop = button(R.string.btn_stop, color(R.color.stop_red), touchInset = false)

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
        addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or, ob ->
            if (l != ol || t != ot || r != or || b != ob) listener.onPanelLayout()
        }
    }

    private fun color(id: Int) = ContextCompat.getColor(context, id)

    private fun panelFill() = ColorUtils.setAlphaComponent(color(R.color.panel_bg), 0xEB)
    private fun panelLine() = ColorUtils.setAlphaComponent(color(R.color.panel_stroke), 0x66)

    private fun panelBg() = GradientDrawable().apply {
        cornerRadius = Ui.corner(context, R.dimen.corner_card)
        setColor(panelFill())
        setStroke(dp(1f), panelLine())
    }

    private fun ripple(bg: Drawable?, mask: Drawable? = null) = RippleDrawable(ColorStateList.valueOf(RIPPLE), bg, mask)

    private fun View.onTap(action: () -> Unit) = setOnClickListener {
        it.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
        action()
    }

    private fun button(textId: Int, bg: Int, touchInset: Boolean, fg: Int = color(R.color.panel_on_btn)): TextView = TextView(context).apply {
        setText(textId)
        setTextColor(fg)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        typeface = Typeface.DEFAULT_BOLD
        includeFontPadding = false
        gravity = Gravity.CENTER
        val shape = ripple(GradientDrawable().apply { cornerRadius = Ui.corner(context, R.dimen.corner_control); setColor(bg) })
        val inset = if (touchInset) dp(6f) else 0
        background = if (touchInset) InsetDrawable(shape, 0, inset, 0, inset) else shape
        minHeight = dp(36f) + 2 * inset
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
        full.background = panelBg()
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
        title.setAutoSizeTextTypeUniformWithConfiguration(10, 13, 1, TypedValue.COMPLEX_UNIT_SP)
        btnClose.text = "✕"
        btnClose.setTextColor(color(R.color.panel_text_dim))
        btnClose.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        btnClose.gravity = Gravity.CENTER
        btnClose.minWidth = dp(34f)
        btnClose.setPadding(dp(4f), dp(2f), dp(2f), dp(2f))
        btnClose.background = ripple(null, GradientDrawable().apply { cornerRadius = Ui.corner(context, R.dimen.corner_control); setColor(Color.WHITE) })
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
        message.maxLines = 6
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
            val ic = smallIcon(iconRes, TILE_ICON_DP)
            if (iconTint != null) ic.setColorFilter(color(iconTint))
            return LinearLayout(ctx).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                setPadding(dp(6f), dp(4f), dp(6f), dp(4f))
                background = GradientDrawable().apply { cornerRadius = Ui.corner(ctx, R.dimen.corner_control); setColor(bg) }
                addView(ic)
                addView(tv)
            }
        }
        fun tileLp(last: Boolean) = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            if (!last) marginEnd = gap
        }

        val cRow1 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        cRow1.addView(tile(color(R.color.panel_tile), R.drawable.ic_refresh, R.color.panel_text, resRef, R.color.panel_text, true), tileLp(false))
        cRow1.addView(tile(color(R.color.panel_tile), GameIcon.SKYSTONE.res(ctx, TILE_ICON_DP), null, resSkySpent, R.color.panel_text, true), tileLp(true))

        val cRow2 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow2.addView(tile(color(R.color.panel_tile), GameIcon.COVENANT.res(ctx, TILE_ICON_DP), null, resCov, R.color.panel_text, true), tileLp(false))
        val mysTile = tile(color(R.color.panel_tile), GameIcon.MYSTIC.res(ctx, TILE_ICON_DP), null, resMys, R.color.panel_text, true)
        cRow2.addView(mysTile, tileLp(false))
        resFpTile = tile(color(R.color.panel_tile), GameIcon.FRIENDSHIP.res(ctx, TILE_ICON_DP), null, resFp, R.color.panel_text, true)
        cRow2.addView(resFpTile, tileLp(true))

        val cRow3 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow3.addView(tile(color(R.color.panel_tile_dim), GameIcon.GOLD.res(ctx, TILE_ICON_DP), null, resGold, R.color.panel_text_dim, false), tileLp(false))
        cRow3.addView(tile(color(R.color.panel_tile_dim), GameIcon.SKYSTONE.res(ctx, TILE_ICON_DP), null, resSkyBal, R.color.panel_text_dim, false), tileLp(true))

        countersBox.addView(cRow1, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow2, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow3, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(countersBox)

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
                background = GradientDrawable().apply { cornerRadius = Ui.corner(ctx, R.dimen.corner_control); setColor(color(R.color.panel_tile)) }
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

        pairBox.orientation = LinearLayout.VERTICAL
        pairBox.setPadding(0, dp(5f), 0, dp(7f))
        pairBox.visibility = GONE
        val bRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        bRow.addView(textTile(pairFirst), tileLp(false))
        bRow.addView(textTile(pairSecond), tileLp(true))
        pairBox.addView(bRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(pairBox)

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


    private fun smallIcon(resId: Int, sizeDp: Float = COMPACT_ICON_DP): ImageView = ImageView(context).apply {
        setImageResource(resId)
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(sizeDp)
        layoutParams = LinearLayout.LayoutParams(sz, sz).apply { marginEnd = dp(3f) }
    }

    private fun buildCompact(ctx: Context) {
        compact.orientation = LinearLayout.HORIZONTAL
        compact.gravity = Gravity.CENTER_VERTICAL
        compact.background = panelBg()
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
        compactRef.isSingleLine = true
        compactRef.setPadding(0, 0, dp(8f), 0)
        compactSky.setTextColor(color(R.color.panel_text))
        compactSky.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        compactSky.typeface = Typeface.DEFAULT_BOLD
        compactSky.maxLines = 1
        compactSky.isSingleLine = true
        topRow.addView(compactDot)
        topRow.addView(compactRef)
        topRow.addView(smallIcon(GameIcon.SKYSTONE.res(ctx, COMPACT_ICON_DP)))
        topRow.addView(compactSky)

        val botRow = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(2f), 0, 0)
        }
        compactBotRow = botRow
        compactCov.setTextColor(color(R.color.panel_text_dim))
        compactCov.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        compactCov.maxLines = 1
        compactCov.isSingleLine = true
        compactCov.setPadding(0, 0, dp(7f), 0)
        compactMys.setTextColor(color(R.color.panel_text_dim))
        compactMys.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        compactMys.maxLines = 1
        compactMys.isSingleLine = true
        compactMys.setPadding(0, 0, dp(7f), 0)
        compactFpIcon = smallIcon(GameIcon.FRIENDSHIP.res(ctx, COMPACT_ICON_DP))
        compactFp.setTextColor(color(R.color.panel_text_dim))
        compactFp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f)
        compactFp.maxLines = 1
        compactFp.isSingleLine = true
        botRow.addView(smallIcon(GameIcon.COVENANT.res(ctx, COMPACT_ICON_DP)))
        botRow.addView(compactCov)
        botRow.addView(smallIcon(GameIcon.MYSTIC.res(ctx, COMPACT_ICON_DP)))
        botRow.addView(compactMys)
        botRow.addView(compactFpIcon)
        botRow.addView(compactFp)

        compactTextCol.addView(topRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        compactTextCol.addView(botRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))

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

        compactPair.orientation = LinearLayout.HORIZONTAL
        compactPair.gravity = Gravity.CENTER_VERTICAL
        compactPair.visibility = GONE
        dot(compactPairDot, dp(7f))
        compactPairLine.setTextColor(color(R.color.panel_text))
        compactPairLine.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        compactPairLine.typeface = Typeface.DEFAULT_BOLD
        compactPairLine.maxLines = 1
        compactPairLine.isSingleLine = true
        compactPairLine.ellipsize = TextUtils.TruncateAt.END
        compactPair.addView(compactPairDot)
        compactPair.addView(compactPairLine)
        compactTextCol.addView(compactPair, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        compactStop.minHeight = dp(30f)
        compactStop.maxLines = 1
        compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
        compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))

        compact.addView(compactTextCol)
        compact.addView(compactStop)
        setCompactStacked(false)
        compactStop.onTap { listener.onStop() }
        compact.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            if (compactStop.width == 0) return@addOnLayoutChangeListener
            compact.touchDelegate = TouchDelegate(
                if (compactStacked) Rect(0, compactTextCol.bottom, compact.width, compact.height)
                else Rect(compactTextCol.right, 0, compact.width, compact.height), compactStop)
        }
    }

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

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> trackDown(e)
            MotionEvent.ACTION_MOVE -> {
                if (!dragging && pastSlop(e)) dragging = true
                if (dragging) {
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

    fun fitCompact(maxW: Int, maxH: Int) {
        if (currentTool == Tool.IDLE_FORGE) { fitForgeCompact(maxW, maxH); return }
        if (currentTool == Tool.REPEAT_BATTLE) { fitPairCompact(maxW, maxH); return }
        if (currentTool == Tool.LABYRINTH) { fitLabyrinthCompact(maxW, maxH); return }
        setCompactStacked(true)
        compact.setPadding(dp(8f), dp(4f), dp(8f), dp(5f))
        val savedRef = compactRef.text
        val savedSky = compactSky.text
        val savedCov = compactCov.text
        val savedMys = compactMys.text
        val savedFp = compactFp.text
        compactRef.text = WIDE_SHOP_REF
        compactSky.text = NumFmt.number(9_999)
        compactCov.text = WIDE_SHOP_ITEM
        compactMys.text = WIDE_SHOP_ITEM
        compactFp.text = WIDE_SHOP_FP
        try {
            var sp = 11f
            while (sp >= 8f) {
                compactRef.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                compactSky.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                val sub = (sp - 0.5f).coerceAtLeast(8f)
                compactCov.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
                compactMys.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
                compactFp.setTextSize(TypedValue.COMPLEX_UNIT_SP, sub)
                compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                compactStop.minHeight = 0
                compactStop.setPadding(dp(10f), dp(3f), dp(10f), dp(3f))
                fitStopLabels()
                compactTextCol.minimumWidth = compactStop.minWidth
                val (cw, ch) = measureForm(Form.COMPACT)
                if (cw <= maxW && ch <= maxH) return
                sp -= 0.5f
            }
        } finally {
            compactRef.text = savedRef
            compactSky.text = savedSky
            compactCov.text = savedCov
            compactMys.text = savedMys
            compactFp.text = savedFp
        }
    }

    private fun fitForgeCompact(maxW: Int, maxH: Int) {
        val shown = compactForgeLines.map { it.text }
        val wide = NumFmt.number(9_999)
        forgeCompactLines(wide, wide, wide, wide, wide, wide)
        compactForge.layoutParams = (compactForge.layoutParams as LinearLayout.LayoutParams).apply {
            width = ViewGroup.LayoutParams.WRAP_CONTENT
        }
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

    private fun fitPairCompact(maxW: Int, maxH: Int) {
        fit@ for (stacked in listOf(false, true)) {
            setCompactStacked(stacked)
            var sp = 11f
            while (sp >= 8f) {
                compactPairLine.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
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

    private fun fitLabyrinthCompact(maxW: Int, maxH: Int) {
        val shown = compactPairLine.text
        compactPairLine.text = pairLine(context.getString(R.string.laby_tile_battles, WIDE_BATTLES),
            context.getString(R.string.laby_tile_morale, WIDE_MORALE))
        setPairWidth(ViewGroup.LayoutParams.WRAP_CONTENT)
        fitPairCompact(maxW, maxH)
        setPairWidth(compactPair.measuredWidth)
        compactPairLine.text = shown
    }

    private fun setPairWidth(w: Int) {
        compactPair.layoutParams = (compactPair.layoutParams as LinearLayout.LayoutParams).apply { width = w }
    }

    private fun pairLine(first: String, second: CharSequence): CharSequence = TextUtils.concat(first, " · ", second)

    fun fitBubble(maxPx: Int) {
        val size = minOf(dp(48f), maxPx).coerceAtLeast(1)
        bubble.layoutParams = LayoutParams(size, size)
        bubbleScale = size / dp(48f).toFloat()
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, bubbleTextSp())
    }

    private var bubbleScale = 1f
    private var bubbleNow = false
    private fun bubbleTextSp() = (if (bubbleNow) 9.5f else 11f) * bubbleScale

    private fun fitStopLabels() {
        val p = compactStop.paint
        val w = maxOf(p.measureText(context.getString(R.string.btn_stop)),
            p.measureText(context.getString(R.string.btn_stop_now)))
        compactStop.minWidth = kotlin.math.ceil(w).toInt() + compactStop.paddingLeft + compactStop.paddingRight
    }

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
        (compactPairDot.background as GradientDrawable).setColor(c)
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
        pairBox.visibility = GONE
    }

    fun setTool(tool: Tool) {
        currentTool = tool
        title.setText(when (tool) {
            Tool.SECRET_SHOP -> R.string.panel_title
            Tool.IDLE_FORGE -> R.string.panel_title_forge
            Tool.REPEAT_BATTLE -> R.string.panel_title_battle
            Tool.LABYRINTH -> R.string.panel_title_labyrinth
            Tool.DRAFT_HELPER -> tool.nameRes
        })
        val hasPair = tool == Tool.REPEAT_BATTLE || tool == Tool.LABYRINTH
        compactTopRow.visibility = if (tool == Tool.SECRET_SHOP) VISIBLE else GONE
        compactBotRow.visibility = if (tool == Tool.SECRET_SHOP) VISIBLE else GONE
        compactForge.visibility = if (tool == Tool.IDLE_FORGE) VISIBLE else GONE
        compactPair.visibility = if (hasPair) VISIBLE else GONE
        if (tool != Tool.SECRET_SHOP) countersBox.visibility = GONE
        if (tool != Tool.IDLE_FORGE) forgeBox.visibility = GONE
        if (!hasPair) pairBox.visibility = GONE
        setPairWidth(ViewGroup.LayoutParams.WRAP_CONTENT)
        compactTextCol.minimumWidth = 0
        compact.setPadding(dp(8f), dp(5f), dp(6f), dp(5f))
        if (tool != Tool.IDLE_FORGE) {
            fitBubble(dp(48f))
            setCompactStacked(false)
            compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))
            compactForge.layoutParams = (compactForge.layoutParams as LinearLayout.LayoutParams).apply {
                width = ViewGroup.LayoutParams.WRAP_CONTENT
            }
        }
    }

    fun setBattleCounters(runs: String, leif: String) =
        setPairCounters(context.getString(R.string.battle_tile_runs, runs),
            leifCount(leif, TILE_ICON_DP), leifCount(leif, COMPACT_ICON_DP), context.getString(R.string.battle_tile_leif, leif))

    private fun leifCount(leif: String, iconDp: Float) =
        Ui.iconText(context, GameIcon.LEIF, leif, boxDp = iconDp, leadDp = 0f, gapDp = 3f)

    fun setLabyrinthCounters(battles: String, morale: String) =
        setPairCounters(context.getString(R.string.laby_tile_battles, battles), context.getString(R.string.laby_tile_morale, morale))

    private fun setPairCounters(first: String, second: CharSequence, secondCompact: CharSequence = second,
                                secondSpoken: String = second.toString()) {
        pairFirst.text = first
        pairSecond.text = second
        pairSecond.contentDescription = secondSpoken
        compactPairLine.text = pairLine(first, secondCompact)
        compactPairLine.contentDescription = pairLine(first, secondSpoken)
        pairBox.visibility = VISIBLE
        planRow.visibility = GONE
    }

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

    fun setPlan(items: List<Item>, capText: String?) {
        planIcons.removeAllViews()
        for (it in items) {
            planIcons.addView(smallIcon(Ui.itemIcon(it).res(context, 16f), 16f).apply {
                (layoutParams as LinearLayout.LayoutParams).marginEnd = dp(4f)
            })
        }
        plan.text = capText ?: ""
        planRow.visibility = if (countersBox.isVisible || forgeBox.isVisible ||
            pairBox.isVisible || (items.isEmpty() && capText.isNullOrEmpty())) GONE else VISIBLE
    }

    fun setPlanText(text: String) {
        planIcons.removeAllViews()
        plan.text = text
        planRow.visibility = if (countersBox.isVisible || forgeBox.isVisible ||
            pairBox.isVisible) GONE else VISIBLE
    }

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
        const val RIPPLE = 0x40FFFFFF
        const val CLOSE_TOUCH_DP = 44f
        const val TILE_ICON_DP = 14f
        const val COMPACT_ICON_DP = 13f
        const val WIDE_BATTLES = "99"
        const val WIDE_MORALE = "-50"
        const val WIDE_SHOP_REF = "9999/9999"
        const val WIDE_SHOP_ITEM = "99"
        const val WIDE_SHOP_FP = "999"
    }
}
