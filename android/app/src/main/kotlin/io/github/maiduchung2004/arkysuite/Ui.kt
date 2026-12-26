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
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.view.isGone
import androidx.core.view.updatePaddingRelative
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
import kotlin.math.roundToInt

object Ui {
    private var shownToast: Toast? = null

    fun toast(ctx: Context, text: Int, long: Boolean = false) = toast(ctx, ctx.getString(text), long)

    /** The newest message replaces the one on screen: Android would queue it, and it would come after its moment. */
    fun toast(ctx: Context, text: CharSequence, long: Boolean = false) {
        shownToast?.cancel()
        shownToast = Toast.makeText(ctx.applicationContext, text, if (long) Toast.LENGTH_LONG else Toast.LENGTH_SHORT).also { it.show() }
    }

    fun dp(ctx: Context, v: Float): Int = (v * ctx.resources.displayMetrics.density).toInt()
    fun color(ctx: Context, resId: Int): Int = ContextCompat.getColor(ctx, resId)
    fun corner(ctx: Context, dimenId: Int): Float = ctx.resources.getDimension(dimenId)

    /** GradientDrawable cuts it to half the height. */
    const val PILL = 1000f

    fun tones(ctx: Context): Palette.Tones {
        return Palette.tones(Palette.Base(
            bg = color(ctx, R.color.arky_bg), card = color(ctx, R.color.arky_card), fg = color(ctx, R.color.arky_fg),
            muted = color(ctx, R.color.arky_muted), primary = color(ctx, R.color.arky_primary),
            warn = color(ctx, R.color.warn_amber), ok = color(ctx, R.color.ok_green), err = color(ctx, R.color.err_red),
            border = color(ctx, R.color.arky_border), field = color(ctx, R.color.arky_field),
        ), isDark(ctx))
    }

    fun hintColor(ctx: Context): Int = tones(ctx).hint

    fun isDark(ctx: Context): Boolean =
        (ctx.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    fun recolor(v: View, fill: Int, line: Int? = null) {
        val bg = v.background
        val shape = bg as? GradientDrawable ?: (bg as? RippleDrawable)?.getDrawable(0) as? GradientDrawable
            ?: error("Ui.recolor: ${bg?.javaClass?.simpleName} is not a card or pill background")
        shape.setColor(fill)
        if (line != null) shape.setStroke(dp(v.context, 1f), line)
    }

    val medium: Typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)

    fun applyInsets(view: View) {
        ViewCompat.setOnApplyWindowInsetsListener(view) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or
                WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            insets
        }
    }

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

    fun section(ctx: Context, text: CharSequence): TextView = TextView(ctx).apply {
        this.text = text
        styleSectionHeading(this)
        setPadding(0, 0, 0, dp(ctx, 8f))
    }

    fun styleSectionHeading(view: TextView) {
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
        view.typeface = runCatching { ResourcesCompat.getFont(view.context, R.font.be_vietnam_pro_semibold) }.getOrNull()
            ?: Typeface.create("sans-serif", Typeface.BOLD)
        view.setTextColor(color(view.context, R.color.arky_primary))
    }

    fun sectionRow(ctx: Context, text: CharSequence, onInfo: (() -> Unit)? = null): LinearLayout =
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
            layoutParams = matchWrap()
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

    /** The one wide button of a page: squarer than the other buttons. */
    fun mainButton(ctx: Context, text: CharSequence, onClick: () -> Unit): MaterialButton = button(ctx, text, onClick = onClick).apply {
        cornerRadius = corner(ctx, R.dimen.corner_action).toInt()
        minHeight = dp(ctx, 52f)
        textSize = 16f
    }

    fun headingButton(ctx: Context, text: CharSequence, onClick: () -> Unit): MaterialButton = button(ctx, text, outlined = true, onClick).apply {
        strokeWidth = 0
        minHeight = dp(ctx, 48f)
        alignEnd(this)
    }

    fun alignEnd(button: MaterialButton) {
        button.gravity = Gravity.END or Gravity.CENTER_VERTICAL
        button.updatePaddingRelative(end = dp(button.context, ICON_INSET_DP))
    }

    fun ripple(v: View) {
        val tv = TypedValue()
        if (v.context.theme.resolveAttribute(android.R.attr.selectableItemBackground, tv, true)) {
            v.setBackgroundResource(tv.resourceId)
        }
    }

    private fun highlight(ctx: Context): Int {
        val tv = TypedValue()
        return if (ctx.theme.resolveAttribute(android.R.attr.colorControlHighlight, tv, true)) {
            if (tv.resourceId != 0) color(ctx, tv.resourceId) else tv.data
        } else 0x1F000000
    }

    private fun circleRipple(v: View) {
        val ctx = v.context
        val mask = InsetDrawable(GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(0xFFFFFFFF.toInt())
        }, dp(ctx, 4f))
        v.background = RippleDrawable(ColorStateList.valueOf(highlight(ctx)), null, mask)
    }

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

    fun iconBtn(ctx: Context, iconRes: Int, contentDesc: String, tintRes: Int = R.color.arky_fg,
                onClick: () -> Unit): ImageView = ImageView(ctx).apply {
        setImageResource(iconRes)
        setColorFilter(color(ctx, tintRes))
        this.contentDescription = contentDesc
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(ctx, 48f)
        circleRipple(this)
        val pad = dp(ctx, ICON_INSET_DP)
        setPadding(pad, pad, pad, pad)
        layoutParams = LinearLayout.LayoutParams(sz, sz)
        isClickable = true
        isFocusable = true
        setOnClickListener { onClick() }
    }

    const val INFO_BTN_NEG_START_DP = 10f

    fun infoBtn(ctx: Context, onClick: () -> Unit): ImageView = ImageView(ctx).apply {
        setImageResource(R.drawable.ic_info)
        setColorFilter(color(ctx, R.color.arky_muted))
        contentDescription = ctx.getString(R.string.cd_info)
        scaleType = ImageView.ScaleType.FIT_CENTER
        val sz = dp(ctx, 48f)
        circleRipple(this)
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
            cornerRadius = corner(ctx, R.dimen.corner_control)
            setColor(color(ctx, bgRes))
        }
    }

    const val FIELD_INSET_DP = 4f

    class FieldBox private constructor(private val ctx: Context, private val shape: GradientDrawable, insetY: Int) :
        InsetDrawable(shape, 0, insetY, 0, insetY) {
        constructor(ctx: Context, insetYDp: Float = 0f) : this(ctx, GradientDrawable().apply {
            cornerRadius = corner(ctx, R.dimen.corner_control)
            setColor(color(ctx, R.color.arky_bg))
        }, dp(ctx, insetYDp))

        private var focused = false
        var error = false
            set(value) {
                field = value
                drawOutline()
            }

        init { drawOutline() }

        private fun drawOutline() {
            val (widthDp, colorRes) = when {
                error -> 1.5f to R.color.err_red
                focused -> 1.5f to R.color.arky_primary
                else -> 1f to R.color.arky_field
            }
            shape.setStroke(dp(ctx, widthDp), color(ctx, colorRes))
        }

        override fun isStateful() = true

        override fun onStateChange(state: IntArray): Boolean {
            val changed = super.onStateChange(state)
            val now = android.R.attr.state_focused in state
            if (now == focused) return changed
            focused = now
            drawOutline()
            return true
        }
    }

    fun fieldButton(ctx: Context, text: CharSequence, onClick: () -> Unit): MaterialButton =
        button(ctx, text, outlined = true, onClick = onClick).apply {
            styleFieldShape(this)
            strokeColor = ColorStateList.valueOf(color(ctx, R.color.arky_field))
            backgroundTintList = ColorStateList.valueOf(color(ctx, R.color.arky_bg))
            setTextColor(color(ctx, R.color.arky_fg))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            typeface = Typeface.DEFAULT
            letterSpacing = 0f
            setPaddingRelative(dp(ctx, 12f), paddingTop, dp(ctx, 12f), paddingBottom)
            setIconResource(chevron(open = false))
            iconTint = ColorStateList.valueOf(chevronTint(ctx))
            iconSize = dp(ctx, 18f)
            iconPadding = dp(ctx, 8f)
            iconGravity = MaterialButton.ICON_GRAVITY_END
        }

    private fun styleFieldShape(b: MaterialButton) {
        val inset = dp(b.context, FIELD_INSET_DP)
        b.cornerRadius = corner(b.context, R.dimen.corner_control).roundToInt()
        b.insetTop = inset
        b.insetBottom = inset
        b.minHeight = dp(b.context, 48f)
        b.strokeWidth = dp(b.context, 1f)
    }

    const val CHECK_BOX_SIDE_DP = 7f

    fun alignCheckBox(ctx: Context, lp: LinearLayout.LayoutParams) = lp.apply { marginStart = -dp(ctx, CHECK_BOX_SIDE_DP) }

    fun dim(on: Boolean, vararg views: View) = views.forEach { it.alpha = if (on) 1f else Palette.DISABLED_ALPHA }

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
                maxLines = 2
                setPaddingRelative(dp(ctx, 8f), paddingTop, dp(ctx, 8f), paddingBottom)
                styleFieldShape(this)
                backgroundTintList = ColorStateList(states, intArrayOf(tones(ctx).select, color(ctx, R.color.arky_bg)))
                strokeColor = csl(R.color.arky_primary, R.color.arky_field)
                setTextColor(csl(R.color.arky_fg, R.color.arky_muted))
            }
            group.addView(b, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            b.id
        }
        group.check(ids[selected])
        group.addOnButtonCheckedListener { _, id, isChecked -> if (isChecked) onPick(ids.indexOf(id)) }
        return group
    }

    fun row(ctx: Context): LinearLayout = LinearLayout(ctx).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }

    fun card(ctx: Context, bgRes: Int = R.color.arky_card): LinearLayout =
        LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            clipChildren = false
            clipToPadding = false
            val p = dp(ctx, 16f)
            setPadding(p, p, p, p)
            background = GradientDrawable().apply {
                cornerRadius = corner(ctx, R.dimen.corner_card)
                setColor(color(ctx, bgRes))
                setStroke(dp(ctx, 1f), tones(ctx).cardLine)
            }
            evenTextInsets(this)
        }

    const val TEXT_INSET_DP = 20f

    const val END_CELL_DP = 48f
    private const val ICON_INSET_DP = 13f

    fun endIcon(ctx: Context, d: Drawable, heightDp: Float = 24f) = ImageView(ctx).apply {
        setImageDrawable(d)
        scaleType = ImageView.ScaleType.CENTER
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        layoutParams = LinearLayout.LayoutParams(dp(ctx, END_CELL_DP), dp(ctx, heightDp))
    }

    fun chevron(open: Boolean) = if (open) R.drawable.ic_chevron_up else R.drawable.ic_chevron_down
    fun chevronTint(ctx: Context) = color(ctx, R.color.arky_muted)
    fun chevronIcon(ctx: Context, open: Boolean) =
        endIcon(ctx, ContextCompat.getDrawable(ctx, chevron(open))!!.mutate().apply { setTint(chevronTint(ctx)) })

    fun okDisc(ctx: Context, sizeDp: Float = 24f): Drawable =
        OkDisc(dp(ctx, sizeDp), color(ctx, R.color.ok_green), color(ctx, R.color.arky_card))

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

    fun endCellPadding(ctx: Context, iconDp: Float = 24f) = dp(ctx, (END_CELL_DP - iconDp) / 2)

    private fun edgeText(v: View): TextView? = when (v) {
        is android.widget.EditText, is android.widget.CompoundButton -> null
        is MaterialButton -> v.takeIf { textLike(it) }
        is android.widget.Button -> null
        is TextView -> v.takeIf { it.background == null }
        is FrameLayout -> v.getChildAt(0)?.let { edgeText(it) }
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
            if (c.isGone) continue
            if (c is TextView && c.background == null) return c
            if (c is ViewGroup) firstText(c)?.let { return it }
        }
        return null
    }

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
            for (i in idx) card.getChildAt(i).takeIf { !it.isGone }?.let { return it }
            return null
        }
        fun badges(v: View, out: MutableList<View>) {
            if (v.isGone) return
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
                top.paint.getTextBounds("H", 0, 1, bounds)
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
            if (padTop == card.paddingTop && padBottom == card.paddingBottom) true
            else {
                card.setPadding(card.paddingLeft, padTop, card.paddingRight, padBottom)
                false
            }
        }
        card.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = v.viewTreeObserver.addOnPreDrawListener(check)
            override fun onViewDetachedFromWindow(v: View) = v.viewTreeObserver.removeOnPreDrawListener(check)
        })
    }

    fun divider(ctx: Context): View = View(ctx).apply {
        setBackgroundColor(color(ctx, R.color.arky_border))
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(ctx, 1f))
    }

    fun iconText(ctx: Context, icon: GameIcon, text: String, boxDp: Float = 24f, leadDp: Float = 8f, gapDp: Float = 4f): CharSequence =
        iconText(ctx, ContextCompat.getDrawable(ctx, icon.res(ctx, boxDp)), text, boxDp, leadDp, gapDp)

    fun taskText(ctx: Context, iconRes: Int, text: String): CharSequence =
        iconText(ctx, ContextCompat.getDrawable(ctx, iconRes)?.mutate()?.apply { setTint(color(ctx, R.color.arky_primary)) },
            text, boxDp = 20f, leadDp = 4f, gapDp = 6f)

    private fun iconText(ctx: Context, icon: Drawable?, text: String, boxDp: Float, leadDp: Float, gapDp: Float): CharSequence {
        val d = icon?.mutate() ?: return text
        val box = dp(ctx, boxDp)
        val scale = box.toFloat() / maxOf(d.intrinsicWidth, d.intrinsicHeight, 1)
        d.setBounds(0, 0, (d.intrinsicWidth * scale).roundToInt(), (d.intrinsicHeight * scale).roundToInt())
        return SpannableStringBuilder("\uFFFC").append(text).apply {
            setSpan(CenteredIconSpan(d, box, dp(ctx, leadDp), dp(ctx, gapDp)), 0, 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
    }

    fun itemIcon(item: Item): GameIcon = when (item) {
        Item.COVENANT -> GameIcon.COVENANT
        Item.MYSTIC -> GameIcon.MYSTIC
        Item.FRIENDSHIP -> GameIcon.FRIENDSHIP
    }

    fun matchWrap(topMargin: Int = 0) = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT).apply { this.topMargin = topMargin }

    fun weight() = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)

    fun spacer(ctx: Context, h: Float): View = View(ctx).apply {
        layoutParams = LinearLayout.LayoutParams(1, dp(ctx, h))
    }
}

object Screens {
    private val sharing = AtomicBoolean(false)

    fun helpDialog(ctx: Context, titleRes: Int, msgRes: Int) {
        AlertDialog.Builder(ctx).setTitle(titleRes).setMessage(msgRes).setPositiveButton(R.string.btn_ok, null).show()
    }

    fun showRisk(a: Activity) {
        AlertDialog.Builder(a)
            .setTitle(R.string.risk_title)
            .setMessage(TextUtils.concat(a.getText(R.string.risk_short), "\n\n", a.getText(R.string.risk_body)))
            .setPositiveButton(R.string.btn_ok, null)
            .show()
    }

    private fun zipRunAsync(a: Activity, runId: String, then: (File?) -> Unit) {
        if (!sharing.compareAndSet(false, true)) {
            Ui.toast(a, R.string.msg_zip_busy)
            return
        }
        val app = a.applicationContext
        Thread({
            val zip = try { runCatching { RunFiles.zipRuns(app, listOf(runId), RunFiles.pictures(app, runId)) }.getOrNull() }
            finally { sharing.set(false) }
            a.runOnUiThread { if (!a.isFinishing && !a.isDestroyed) then(zip) }
        }, "arkysuite-zip").apply { isDaemon = true }.start()
    }

    fun zipReportBlocking(ctx: Context, runIds: List<String>, pictures: List<File>): Result<File?> {
        while (!sharing.compareAndSet(false, true)) Thread.sleep(100)
        return try { runCatching { RunFiles.zipRuns(ctx.applicationContext, runIds, pictures) } }
        finally { sharing.set(false) }
    }

    fun zipUri(ctx: Context, zip: File): Uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", zip)

    fun shareRun(a: Activity, runId: String) {
        zipRunAsync(a, runId) { zip ->
            if (zip == null) {
                Ui.toast(a, R.string.nothing_to_share)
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
