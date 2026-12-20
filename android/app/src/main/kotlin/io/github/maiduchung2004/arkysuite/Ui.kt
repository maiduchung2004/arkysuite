package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.content.res.ResourcesCompat
import androidx.core.view.ViewCompat
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat.AccessibilityActionCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.button.MaterialButtonToggleGroup
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.ui.Palette
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

/** Small helpers to build the screens in code (no layout XML, no Compose: the APK stays small). */
object Ui {
    fun dp(ctx: Context, v: Float): Int = (v * ctx.resources.displayMetrics.density).toInt()
    fun color(ctx: Context, resId: Int): Int = ContextCompat.getColor(ctx, resId)

    /** The soft fills, borders and selections of the current theme, mixed from the base colours of colors.xml
     *  (core Palette: change a base colour or a mix amount there, never a hex here). */
    fun tones(ctx: Context): Palette.Tones {
        return Palette.tones(Palette.Base(
            bg = color(ctx, R.color.arky_bg), card = color(ctx, R.color.arky_card), fg = color(ctx, R.color.arky_fg),
            muted = color(ctx, R.color.arky_muted), primary = color(ctx, R.color.arky_primary),
            warn = color(ctx, R.color.warn_amber), ok = color(ctx, R.color.ok_green), err = color(ctx, R.color.err_red),
        ), isDark(ctx))
    }

    /** True when [ctx] shows the dark theme (the app's own toggle in an activity, the system's in a service). */
    fun isDark(ctx: Context): Boolean =
        (ctx.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    /** Recolours a [card] or [pill] background (also inside a [tappableCard] ripple): [fill], and a 1 dp [line]
     *  border when given. Fails loudly on any other background instead of doing nothing. */
    fun recolor(v: View, fill: Int, line: Int? = null) {
        val bg = v.background
        val shape = bg as? GradientDrawable ?: (bg as? RippleDrawable)?.getDrawable(0) as? GradientDrawable
            ?: error("Ui.recolor: ${bg?.javaClass?.simpleName} is not a card or pill background")
        shape.setColor(fill)
        if (line != null) shape.setStroke(dp(v.context, 1f), line)
    }

    /** Medium weight (sans-serif-medium) for headings and titles: M3 titles use medium, not bold. */
    val medium: Typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)

    fun applyInsets(view: View) {
        ViewCompat.setOnApplyWindowInsetsListener(view) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or
                WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            insets
        }
    }

    /** Edge to edge for one bar: pads [view] by the [types] insets on the sides asked for, on top of the padding it
     *  has now (set its own padding first), so the bar draws under the system bar in its own colour. */
    fun padForInsets(view: View, types: Int, left: Boolean = false, top: Boolean = false, right: Boolean = false,
                     bottom: Boolean = false) {
        val base = intArrayOf(view.paddingLeft, view.paddingTop, view.paddingRight, view.paddingBottom)
        ViewCompat.setOnApplyWindowInsetsListener(view) { v, insets ->
            val b = insets.getInsets(types)
            v.setPadding(base[0] + (if (left) b.left else 0), base[1] + (if (top) b.top else 0),
                base[2] + (if (right) b.right else 0), base[3] + (if (bottom) b.bottom else 0))
            insets
        }
    }

    /** A vertical page inside a ScrollView that pads itself for the system bars (edge-to-edge on API 35+). */
    fun page(a: Activity): Pair<View, LinearLayout> {
        val scroll = ScrollView(a).apply {
            isFillViewport = true
            setBackgroundColor(color(a, R.color.arky_bg))
        }
        val col = LinearLayout(a)
        col.orientation = LinearLayout.VERTICAL
        val pad = dp(a, 16f)
        col.setPadding(pad, pad, pad, pad)
        scroll.addView(col, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        applyInsets(scroll)
        return scroll to col
    }

    fun title(ctx: Context, text: CharSequence): TextView = TextView(ctx).apply {
        this.text = text
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f)
        setTextColor(color(ctx, R.color.arky_fg))
        typeface = Typeface.DEFAULT_BOLD
        setPadding(0, 0, 0, dp(ctx, 8f))
    }

    /** A section heading ("Tasks", "Limits"...): 17 sp Be Vietnam Pro SemiBold in the primary colour (user choice 18/12:
     *  coloured, a different typeface and larger than the 12 / 14 / 16 sp text; 18 -> 17 sp with PC 16 -> 15 px, 19/12), above the 14 sp options, with
     *  24 dp above and 8 dp below it. One style in every tool. */
    fun section(ctx: Context, text: CharSequence): TextView = TextView(ctx).apply {
        this.text = text
        styleSectionHeading(this)
        setPadding(0, dp(ctx, 24f), 0, dp(ctx, 8f))
    }

    /** Section heading: Be Vietnam Pro SemiBold in the primary purple, like PC (Đại ca 18/12). The font ships in
     *  res/font (OFL, licence in res/raw/license_be_vietnam_pro.txt); if it cannot load, bold sans-serif. */
    fun styleSectionHeading(view: TextView) {
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
        view.typeface = runCatching { ResourcesCompat.getFont(view.context, R.font.be_vietnam_pro_semibold) }.getOrNull()
            ?: Typeface.create("sans-serif", Typeface.BOLD)
        view.setTextColor(color(view.context, R.color.arky_primary))
    }

    /** A [section] heading in a row (room for a note at its end), with an "i" button after it when [onInfo] is
     *  given. Both heading and button centre on the text midline; negative start margin keeps the visual gap ~6 dp
     *  while preserving the 48 dp touch target (UX.md §5). */
    fun sectionRow(ctx: Context, text: CharSequence, firstInCard: Boolean, onInfo: (() -> Unit)? = null): LinearLayout =
        row(ctx).apply {
            clipChildren = false
            clipToPadding = false
            gravity = Gravity.CENTER_VERTICAL
            addView(section(ctx, text).apply {
                setPadding(0, 0, 0, 0)
                includeFontPadding = false
                gravity = Gravity.CENTER_VERTICAL
            })
            if (onInfo != null) addView(infoBtn(ctx, onInfo)) else setPadding(0, 0, 0, dp(ctx, 8f))
            layoutParams = matchWrap(if (firstInCard) 0 else dp(ctx, 12f))
        }

    fun body(ctx: Context, text: CharSequence, sp: Float = 14f): TextView = TextView(ctx).apply {
        this.text = text
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        setTextColor(color(ctx, R.color.arky_fg))
        setLineSpacing(0f, 1.18f)
        setPadding(0, dp(ctx, 4f), 0, dp(ctx, 4f))
    }

    fun note(ctx: Context, text: CharSequence): TextView = TextView(ctx).apply {
        this.text = text
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        setTextColor(color(ctx, R.color.arky_muted))
        setLineSpacing(0f, 1.15f)
        setPadding(0, dp(ctx, 4f), 0, dp(ctx, 4f))
    }

    fun button(ctx: Context, text: CharSequence, outlined: Boolean = false, onClick: () -> Unit): MaterialButton {
        val b = if (outlined) MaterialButton(ctx, null, com.google.android.material.R.attr.materialButtonOutlinedStyle)
        else MaterialButton(ctx)
        b.text = text
        b.isAllCaps = false
        b.setOnClickListener { onClick() }
        return b
    }

    /** The theme's touch ripple as [v]'s background (selectableItemBackground). */
    fun ripple(v: View) {
        val tv = TypedValue()
        if (v.context.theme.resolveAttribute(android.R.attr.selectableItemBackground, tv, true)) {
            v.setBackgroundResource(tv.resourceId)
        }
    }

    /** The theme's ripple colour (colorControlHighlight). */
    private fun highlight(ctx: Context): Int {
        val tv = TypedValue()
        return if (ctx.theme.resolveAttribute(android.R.attr.colorControlHighlight, tv, true)) {
            if (tv.resourceId != 0) color(ctx, tv.resourceId) else tv.data
        } else 0x1F000000
    }

    /** The press feedback of a 48 dp icon button: a 40 dp circle centred on the icon (the M3 icon button's state
     *  layer), drawn inside the button. The borderless ripple spread far past the button and the top bar. */
    private fun circleRipple(v: View) {
        val ctx = v.context
        val mask = InsetDrawable(GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(0xFFFFFFFF.toInt())
        }, dp(ctx, 4f))
        v.background = RippleDrawable(ColorStateList.valueOf(highlight(ctx)), null, mask)
    }

    /** Makes a [card] tappable: the theme's ripple drawn inside its rounded background, at least 48 dp tall, and
     *  [actionLabel] (when set) read by TalkBack as what a double tap does ("double tap to View log"); the card's
     *  own texts are still read. */
    fun tappableCard(card: View, actionLabel: CharSequence?, onClick: () -> Unit) {
        val ctx = card.context
        card.background = RippleDrawable(ColorStateList.valueOf(highlight(ctx)), card.background, null)
        card.minimumHeight = dp(ctx, 48f)
        card.isClickable = true
        card.isFocusable = true
        card.setOnClickListener { onClick() }
        if (actionLabel != null) {
            ViewCompat.replaceAccessibilityAction(card, AccessibilityActionCompat.ACTION_CLICK, actionLabel, null)
        }
    }

    /** A 48 dp touch target (Material minimum) around a 22 dp icon; pressed, a 40 dp circle. */
    fun iconBtn(ctx: Context, iconRes: Int, contentDesc: String, tintRes: Int = R.color.arky_fg,
                onClick: () -> Unit): ImageView = ImageView(ctx).apply {
        setImageResource(iconRes)
        setColorFilter(color(ctx, tintRes))
        this.contentDescription = contentDesc
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(ctx, 48f)
        circleRipple(this)      // first: a background with padding (the mask's inset) replaces the view's padding
        val pad = dp(ctx, 13f)
        setPadding(pad, pad, pad, pad)
        layoutParams = LinearLayout.LayoutParams(sz, sz)
        isClickable = true
        isFocusable = true
        setOnClickListener { onClick() }
    }

    /** Negative start margin pulling the 48 dp [infoBtn] close to its label (~6 dp visual gap, UX.md §5). */
    const val INFO_BTN_NEG_START_DP = 10f

    /** A 48 dp touch target (Material minimum) around an 18 dp "i" icon; pressed, a 40 dp circle. */
    fun infoBtn(ctx: Context, onClick: () -> Unit): ImageView = ImageView(ctx).apply {
        setImageResource(R.drawable.ic_info)
        setColorFilter(color(ctx, R.color.arky_muted))
        contentDescription = ctx.getString(R.string.cd_info)
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(ctx, 48f)
        circleRipple(this)      // first: a background with padding (the mask's inset) replaces the view's padding
        val pad = dp(ctx, 15f)
        setPadding(pad, pad, pad, pad)
        layoutParams = LinearLayout.LayoutParams(sz, sz).apply {
            marginStart = -dp(ctx, INFO_BTN_NEG_START_DP)
        }
        isClickable = true
        isFocusable = true
        setOnClickListener { onClick() }
    }

    fun pill(ctx: Context, text: CharSequence, bgRes: Int, fgRes: Int): TextView = TextView(ctx).apply {
        this.text = text
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        setTextColor(color(ctx, fgRes))
        typeface = medium
        setPadding(dp(ctx, 8f), dp(ctx, 4f), dp(ctx, 8f), dp(ctx, 4f))
        background = GradientDrawable().apply {
            cornerRadius = dp(ctx, 8f).toFloat()
            setColor(color(ctx, bgRes))
        }
    }

    /** The underline of a text field, as the theme draws it: arky_muted (>= 3:1 on the card, WCAG 1.4.11),
     *  arky_primary while focused or pressed. A disabled field keeps arky_muted: the platform drawable dims it. */
    fun fieldTint(ctx: Context): ColorStateList {
        val muted = color(ctx, R.color.arky_muted)
        val active = color(ctx, R.color.arky_primary)
        return ColorStateList(
            arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf(android.R.attr.state_focused),
                intArrayOf(android.R.attr.state_pressed), intArrayOf()),
            intArrayOf(muted, active, active, muted))
    }

    /** A segmented choice (MDC toggle button group, one always picked; Đại ca 18/12): the picked segment has a light
     *  primary tint (14 % over the card), a 2 dp outline and text in the text colour; the others stay card-coloured
     *  with a 1 dp border-colour outline and muted text. [onPick] gets the index of a newly picked segment. */
    fun segmented(ctx: Context, labels: List<Int>, selected: Int, onPick: (Int) -> Unit): MaterialButtonToggleGroup {
        val group = MaterialButtonToggleGroup(ctx).apply {
            isSingleSelection = true
            isSelectionRequired = true
        }
        val states = arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf())
        fun csl(on: Int, off: Int) = ColorStateList(states, intArrayOf(color(ctx, on), color(ctx, off)))
        val ids = labels.map { res ->
            val b = MaterialButton(ctx, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                id = View.generateViewId()
                setText(res)
                isAllCaps = false
                // 8 dp sides (24 dp by default) and up to 2 lines: "Lặp một bàn" fits half of a 360 dp phone at
                // font scale 1.3 without being cut
                maxLines = 2
                setPaddingRelative(dp(ctx, 8f), paddingTop, dp(ctx, 8f), paddingBottom)
                minHeight = dp(ctx, 48f)
                backgroundTintList = ColorStateList(states, intArrayOf(tones(ctx).select, color(ctx, R.color.arky_card)))
                strokeColor = csl(R.color.arky_fg, R.color.arky_muted)
                setTextColor(csl(R.color.arky_fg, R.color.arky_muted))
            }
            group.addView(b, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            b.id
        }
        fun outline(b: MaterialButton) { b.strokeWidth = dp(ctx, if (b.isChecked) 2f else 1f) }
        group.check(ids[selected])
        ids.forEach { outline(group.findViewById(it)) }
        group.addOnButtonCheckedListener { _, id, isChecked ->
            outline(group.findViewById(id))
            if (isChecked) onPick(ids.indexOf(id))
        }
        return group
    }

    fun row(ctx: Context): LinearLayout = LinearLayout(ctx).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }

    /** A framed box: card colour, 1 dp border, 12 dp corners (UX.md 5), 16 dp at the sides. Its top and bottom
     *  padding follow the text-in-a-frame rule ([evenTextInsets]). */
    fun card(ctx: Context, bgRes: Int = R.color.arky_card, strokeRes: Int = R.color.arky_border): LinearLayout =
        LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            val p = dp(ctx, 16f)       // M3 / UX.md 5: 16 dp inside a card, 12 dp corners
            setPadding(p, p, p, p)
            background = GradientDrawable().apply {
                cornerRadius = dp(ctx, 12f).toFloat()
                setColor(color(ctx, bgRes))
                setStroke(dp(ctx, 1f), color(ctx, strokeRes))
            }
            evenTextInsets(this)
        }

    /** Text in a frame (UX.md 5): from the frame to the cap top of the first line and from the last baseline to the
     *  frame. One value for top and bottom, a multiple of 4; 20 dp is the least a 48 dp touch row at the edge allows
     *  (its 14 sp label sits ~20 dp from the row's own edges). */
    const val TEXT_INSET_DP = 20f

    /** Trailing icons of a card row (the ! / check permission marks, the open/close chevrons of the permissions card
     *  and the Advanced row) share one centre column: each sits in the middle of a cell this wide at the row's end
     *  (UX.md 5). */
    const val END_CELL_DP = 48f

    /** [d] centred in the [END_CELL_DP] cell at a row's end, [heightDp] tall; not read on its own (the row it is in is
     *  the touch target or carries the state, and says what it does). */
    fun endIcon(ctx: Context, d: Drawable, heightDp: Float = 24f) = ImageView(ctx).apply {
        setImageDrawable(d)
        scaleType = ImageView.ScaleType.CENTER
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        layoutParams = LinearLayout.LayoutParams(dp(ctx, END_CELL_DP), dp(ctx, heightDp))
    }

    /** Open/close arrows (permissions card, Advanced row) share one look: the ic_chevron_* pair (24 dp, 2.25 stroke)
     *  in the muted colour; down = closed (a tap opens), up = open (UX.md 5). */
    fun chevron(open: Boolean) = if (open) R.drawable.ic_chevron_up else R.drawable.ic_chevron_down
    fun chevronTint(ctx: Context) = color(ctx, R.color.arky_muted)
    /** A [chevron] in the [END_CELL_DP] cell at a row's end. */
    fun chevronIcon(ctx: Context, open: Boolean) =
        endIcon(ctx, ContextCompat.getDrawable(ctx, chevron(open))!!.mutate().apply { setTint(chevronTint(ctx)) })

    /** The "allowed / done" mark (Đại ca chose E, 20/12): a solid ok_green disc with the check knocked out in the card
     *  colour (white on light, the card's violet on dark), drawn as a shape: a font's check mark looks different on
     *  every phone. [sizeDp] is the disc; as a view background it fills the view. Passive: never a button. */
    fun okDisc(ctx: Context, sizeDp: Float = 24f): Drawable =
        OkDisc(dp(ctx, sizeDp), color(ctx, R.color.ok_green), color(ctx, R.color.arky_card))

    /** The Material check ((5,12.5) (9.5,17) (19,7.5) on a 24 grid) at 2/3 of the disc, stroke 1/10 of the disc
     *  (2.4 dp on 24 dp), round ends and corner. */
    private class OkDisc(private val size: Int, fill: Int, knock: Int) : Drawable() {
        private val disc = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = fill }
        private val check = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = knock
            style = Paint.Style.STROKE
            strokeCap = Paint.Cap.ROUND
            strokeJoin = Paint.Join.ROUND
        }
        private val path = Path()

        override fun draw(canvas: Canvas) {
            val s = minOf(bounds.width(), bounds.height()).toFloat()
            val cx = bounds.exactCenterX()
            val cy = bounds.exactCenterY()
            canvas.drawCircle(cx, cy, s / 2, disc)
            val k = s * (16f / 24f) / 24f
            fun x(v: Float) = cx + (v - 12f) * k
            fun y(v: Float) = cy + (v - 12.25f) * k
            path.reset()
            path.moveTo(x(5f), y(12.5f))
            path.lineTo(x(9.5f), y(17f))
            path.lineTo(x(19f), y(7.5f))
            check.strokeWidth = s / 10f
            canvas.drawPath(path, check)
        }

        override fun getIntrinsicWidth() = size
        override fun getIntrinsicHeight() = size
        override fun setAlpha(alpha: Int) {
            disc.alpha = alpha
            check.alpha = alpha
        }
        override fun setColorFilter(colorFilter: ColorFilter?) {
            disc.colorFilter = colorFilter
            check.colorFilter = colorFilter
        }
        @Deprecated("Deprecated in Java")
        override fun getOpacity() = PixelFormat.TRANSLUCENT
    }

    /** End padding of a full-width button whose [iconDp] end icon sits in the [END_CELL_DP] cell. */
    fun endCellPadding(ctx: Context, iconDp: Float = 24f) = dp(ctx, (END_CELL_DP - iconDp) / 2)

    /** The text an edge child of a card is measured on, or null when that edge is a control (a filled or outlined
     *  button, a field, a checkbox or switch: the card keeps 16 dp there). A row counts as text when it holds no such
     *  control; its text is its first TextView without a background (a pill, the ! ring or a step circle sits beside
     *  the text, it is not the text). A button drawn as plain text (no fill, no outline: Advanced, Risk notice) is text. */
    private fun edgeText(v: View): TextView? = when (v) {
        is android.widget.EditText, is android.widget.CompoundButton -> null
        is MaterialButton -> v.takeIf { textLike(it) }
        is android.widget.Button -> null
        is TextView -> v.takeIf { it.background == null }
        is ViewGroup -> if (hasControl(v)) null else firstText(v)
        else -> null
    }

    private fun textLike(b: MaterialButton) =
        b.strokeWidth == 0 && android.graphics.Color.alpha(b.backgroundTintList?.defaultColor ?: 0) == 0

    private fun hasControl(g: ViewGroup): Boolean = (0 until g.childCount).any { i ->
        val c = g.getChildAt(i)
        c.visibility != View.GONE && when (c) {
            is android.widget.EditText, is android.widget.CompoundButton -> true
            is MaterialButton -> !textLike(c)
            is android.widget.Button -> true
            is ViewGroup -> hasControl(c)
            else -> false
        }
    }

    private fun firstText(g: ViewGroup): TextView? {
        for (i in 0 until g.childCount) {
            val c = g.getChildAt(i)
            if (c.visibility == View.GONE) continue
            if (c is TextView && c.background == null) return c
            if (c is ViewGroup) firstText(c)?.let { return it }
        }
        return null
    }

    /** Sets [card]'s top and bottom padding so that the first line of its first child and the last line of its last
     *  child sit [TEXT_INSET_DP] from the frame, measured on the laid-out letters ([edgeText]): a TextView's box does
     *  not show where they are (font padding, line spacing, view padding, and the extra room a 48 dp touch row leaves
     *  around its label all differ). A padding never goes below 0: a 48 dp row then reaches into it and keeps its whole
     *  touch target. An edge that is a control keeps 16 dp, and so does a badge beside the edge text (a view with its own
     *  background that is not tapped: the step number circle, a status pill). Checked after each layout, before the card is drawn: a new
     *  padding skips that frame and lays the card out again (a layout listener cannot do it: a layout asked for from
     *  there is dropped). */
    private fun evenTextInsets(card: ViewGroup) {
        val inset = dp(card.context, TEXT_INSET_DP)
        val base = dp(card.context, 16f)
        val bounds = android.graphics.Rect()
        fun yIn(v: View): Int {
            var y = 0
            var c: View = v
            while (c !== card) {
                y += c.top
                c = c.parent as? View ?: return y
            }
            return y
        }
        fun edgeChild(first: Boolean): View? {
            val idx = if (first) 0 until card.childCount else (card.childCount - 1 downTo 0)
            for (i in idx) card.getChildAt(i).takeIf { it.visibility != View.GONE }?.let { return it }
            return null
        }
        // a badge beside the edge text (step number circle, status pill) is not text: it keeps the 16 dp side padding
        fun badges(v: View, out: MutableList<View>) {
            if (v.visibility == View.GONE) return
            if (v is ViewGroup) for (i in 0 until v.childCount) badges(v.getChildAt(i), out)
            else if (v.background != null && !v.isClickable && v !is android.widget.Button) out.add(v)
        }
        val check = ViewTreeObserver.OnPreDrawListener {
            val first = edgeChild(true)
            val last = edgeChild(false)
            val top = first?.let { edgeText(it) }
            val bottom = last?.let { edgeText(it) }
            var padTop = base
            var padBottom = base
            val contentBottom = card.height - card.paddingBottom
            top?.layout?.let { l ->
                top.paint.getTextBounds("H", 0, 1, bounds)   // bounds.top = -cap height
                val capTop = yIn(top) + top.totalPaddingTop + l.getLineBaseline(0) + bounds.top
                padTop = maxOf(0, inset - (capTop - card.paddingTop))
                mutableListOf<View>().also { badges(first, it) }.forEach { b ->
                    padTop = maxOf(padTop, base - (yIn(b) - card.paddingTop))
                }
            }
            bottom?.layout?.let { l ->
                val baseline = yIn(bottom) + bottom.totalPaddingTop + l.getLineBaseline(l.lineCount - 1)
                padBottom = maxOf(0, inset - (contentBottom - baseline))
                mutableListOf<View>().also { badges(last, it) }.forEach { b ->
                    padBottom = maxOf(padBottom, base - (contentBottom - (yIn(b) + b.height)))
                }
            }
            // the next layout finds the same values (they do not depend on the padding) and draws
            if (padTop == card.paddingTop && padBottom == card.paddingBottom) true
            else {
                card.setPadding(card.paddingLeft, padTop, card.paddingRight, padBottom)
                false
            }
        }
        // on the window's observer only while the card is on screen, so a card a redraw dropped leaves nothing behind
        card.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = v.viewTreeObserver.addOnPreDrawListener(check)
            override fun onViewDetachedFromWindow(v: View) = v.viewTreeObserver.removeOnPreDrawListener(check)
        })
    }

    fun divider(ctx: Context): View = View(ctx).apply {
        setBackgroundColor(color(ctx, R.color.arky_border))
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(ctx, 1f))
    }

    fun itemIconRes(item: Item): Int = when (item) {
        Item.COVENANT -> R.drawable.ic_item_covenant
        Item.MYSTIC -> R.drawable.ic_item_mystic
        Item.FRIENDSHIP -> R.drawable.ic_item_friendship
    }

    fun matchWrap(topMargin: Int = 0) = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT).apply { this.topMargin = topMargin }

    fun weight() = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)

    fun spacer(ctx: Context, h: Float): View = View(ctx).apply {
        layoutParams = LinearLayout.LayoutParams(1, dp(ctx, h))
    }
}

/** Actions shared by the main screen and the Settings screen. */
object Screens {
    private val sharing = AtomicBoolean(false)

    fun helpDialog(ctx: Context, titleRes: Int, msgRes: Int) {
        AlertDialog.Builder(ctx).setTitle(titleRes).setMessage(msgRes).setPositiveButton(R.string.btn_ok, null).show()
    }

    fun showRisk(a: Activity) {
        AlertDialog.Builder(a)
            .setTitle(R.string.risk_title)
            // getText, not getString: keeps the <b> key phrases of risk_body
            .setMessage(TextUtils.concat(a.getText(R.string.risk_short), "\n\n", a.getText(R.string.risk_body)))
            .setPositiveButton(R.string.btn_ok, null)
            .show()
    }

    /** Zips one run ([runId] null = history.csv only) on a background thread (it can hold many JPEGs), then calls
     *  [then] on the UI thread with the zip (null = nothing to zip), unless the screen is gone. A second call while
     *  zipping only says so (a short message). */
    fun zipRunAsync(a: Activity, runId: String?, includePictures: Boolean = true, maxBytes: Long = Long.MAX_VALUE,
                    then: (File?) -> Unit) {
        if (!sharing.compareAndSet(false, true)) {
            Toast.makeText(a, R.string.msg_zip_busy, Toast.LENGTH_SHORT).show()
            return
        }
        val app = a.applicationContext
        Thread({
            val zip = try { runCatching { RunFiles.zipRun(app, runId, includePictures, maxBytes) }.getOrNull() }
            finally { sharing.set(false) }
            a.runOnUiThread { if (!a.isFinishing && !a.isDestroyed) then(zip) }
        }, "arkysuite-zip").apply { isDaemon = true }.start()
    }

    /** Zips one run on the calling (background) thread, waiting while a share or another zip is being made (each
     *  zip rewrites diag/share/). The failure is kept, so a report can say why it has no file. */
    fun zipRunBlocking(ctx: Context, runId: String?, includePictures: Boolean = true,
                       maxBytes: Long = Long.MAX_VALUE): Result<File?> {
        while (!sharing.compareAndSet(false, true)) Thread.sleep(100)
        return try { runCatching { RunFiles.zipRun(ctx.applicationContext, runId, includePictures, maxBytes) } }
        finally { sharing.set(false) }
    }

    /** The content:// URI of a zip in diag/ for another app (FileProvider; Uri.fromFile fails on Gmail). */
    fun zipUri(ctx: Context, zip: File): Uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", zip)

    /** Zips run [runId] (the Log tab's run), then opens the share sheet. */
    fun shareRun(a: Activity, runId: String) {
        zipRunAsync(a, runId) { zip ->
            if (zip == null) {
                Toast.makeText(a, R.string.nothing_to_share, Toast.LENGTH_SHORT).show()
                return@zipRunAsync
            }
            val send = Intent(Intent.ACTION_SEND)
                .setType("application/zip")
                .putExtra(Intent.EXTRA_STREAM, zipUri(a, zip))
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            a.startActivity(Intent.createChooser(send, a.getString(R.string.share_title)))
        }
    }
}
