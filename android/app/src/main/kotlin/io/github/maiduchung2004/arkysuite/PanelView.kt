package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import io.github.maiduchung2004.arkysuite.core.bot.Item
import kotlin.math.abs

/**
 * The floating panel (SPEC 5.4). Built in code (no Compose) to keep the APK small. Three forms:
 * - FULL: title, status, message, counters, Start / Stop; shown while nothing runs;
 * - COMPACT: one row (status dot, refreshes, Covenant, Mystic, Stop) for the panel safe zone during a run;
 * - BUBBLE: a 48 dp Stop button when even the compact row does not fit.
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
    enum class Dot { IDLE, RUN, ERROR }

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
    private val btnStart = button(R.string.btn_start_short, R.color.arky_primary)
    private val btnStop = button(R.string.btn_stop, R.color.stop_red)
    private val btnSettings = button(R.string.btn_limits_short, R.color.panel_btn_sec)
    private val btnClose = TextView(ctx)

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
    private val compactStop = button(R.string.btn_stop, R.color.stop_red)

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

    private fun panelBg(radius: Float) = GradientDrawable().apply {
        cornerRadius = radius
        setColor(color(R.color.panel_bg))
        setStroke(dp(1f), color(R.color.panel_stroke))
    }

    private fun button(textId: Int, colorId: Int): TextView = TextView(context).apply {
        setText(textId)
        setTextColor(Color.WHITE)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        typeface = Typeface.DEFAULT_BOLD
        includeFontPadding = false
        gravity = Gravity.CENTER
        minHeight = dp(36f)
        setPadding(dp(10f), dp(6f), dp(10f), dp(6f))
        background = GradientDrawable().apply { cornerRadius = dp(8f).toFloat(); setColor(color(colorId)) }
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
        btnClose.text = "✕"
        btnClose.setTextColor(color(R.color.panel_text_dim))
        btnClose.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        btnClose.setPadding(dp(8f), dp(2f), dp(2f), dp(2f))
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
        message.maxLines = 3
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
        cRow1.addView(tile(0x1CFFFFFF, R.drawable.ic_refresh, R.color.panel_text, resRef, R.color.panel_text, true), tileLp(false))
        cRow1.addView(tile(0x1CFFFFFF, R.drawable.ic_item_skystone, null, resSkySpent, R.color.panel_text, true), tileLp(true))

        // Row 2: Bought items (3 equal tiles; 2 when Friendship is off)
        val cRow2 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow2.addView(tile(0x1CFFFFFF, R.drawable.ic_item_covenant, null, resCov, R.color.panel_text, true), tileLp(false))
        val mysTile = tile(0x1CFFFFFF, R.drawable.ic_item_mystic, null, resMys, R.color.panel_text, true)
        cRow2.addView(mysTile, tileLp(false))
        resFpTile = tile(0x1CFFFFFF, R.drawable.ic_item_friendship, null, resFp, R.color.panel_text, true)
        cRow2.addView(resFpTile, tileLp(true))

        // Row 3: Current balances (2 equal subtle tiles)
        val cRow3 = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, gap, 0, 0) }
        cRow3.addView(tile(0x10FFFFFF, R.drawable.ic_item_gold, null, resGold, R.color.panel_text_dim, false), tileLp(false))
        cRow3.addView(tile(0x10FFFFFF, R.drawable.ic_item_skystone, null, resSkyBal, R.color.panel_text_dim, false), tileLp(true))

        countersBox.addView(cRow1, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow2, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        countersBox.addView(cRow3, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        full.addView(countersBox)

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

        btnSettings.setOnClickListener { listener.onSettings() }
        btnStart.setOnClickListener { listener.onStart() }
        btnStop.setOnClickListener { listener.onStop() }
        btnClose.setOnClickListener { listener.onClose() }
        attachDrag(header)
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

        compactStop.minHeight = dp(30f)
        compactStop.maxLines = 1
        compactStop.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f)
        compactStop.setPadding(dp(10f), dp(4f), dp(10f), dp(4f))

        compact.addView(compactTextCol, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply { marginEnd = dp(8f) })
        compact.addView(compactStop)
        compactStop.setOnClickListener { listener.onStop() }
        attachDrag(compact)
    }

    private fun buildBubble() {
        val size = dp(48f)
        bubble.layoutParams = LayoutParams(size, size)
        bubble.setText(R.string.btn_stop)
        bubble.setTextColor(Color.WHITE)
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        bubble.typeface = Typeface.DEFAULT_BOLD
        bubble.includeFontPadding = false
        bubble.gravity = Gravity.CENTER
        bubble.maxLines = 2
        bubble.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(color(R.color.stop_red)) }
        bubble.contentDescription = context.getString(R.string.app_name) + " " + context.getString(R.string.btn_stop)
        bubble.setOnClickListener { listener.onStop() }
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun attachDrag(v: View) {
        var lastX = 0f; var lastY = 0f; var moved = 0f
        v.setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { lastX = e.rawX; lastY = e.rawY; moved = 0f; true }
                MotionEvent.ACTION_MOVE -> {
                    val dx = e.rawX - lastX; val dy = e.rawY - lastY
                    lastX = e.rawX; lastY = e.rawY
                    moved += abs(dx) + abs(dy)
                    listener.onDrag(dx.toInt(), dy.toInt(), false)
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> { listener.onDrag(0, 0, true); moved > 0f }
                else -> false
            }
        }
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
        bubble.setTextSize(TypedValue.COMPLEX_UNIT_SP, if (now) 9.5f else 11f)
        bubble.contentDescription = context.getString(R.string.app_name) + " " + context.getString(id)
    }

    fun setDot(d: Dot) {
        val c = color(when (d) {
            Dot.IDLE -> R.color.dot_idle; Dot.RUN -> R.color.dot_run; Dot.ERROR -> R.color.dot_error
        })
        (statusDot.background as GradientDrawable).setColor(c)
        (compactDot.background as GradientDrawable).setColor(c)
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
        plan.text = if (capText.isNullOrEmpty()) "" else "· $capText"
        planRow.visibility = if (countersBox.visibility == VISIBLE || (items.isEmpty() && capText.isNullOrEmpty())) GONE else VISIBLE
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
}
