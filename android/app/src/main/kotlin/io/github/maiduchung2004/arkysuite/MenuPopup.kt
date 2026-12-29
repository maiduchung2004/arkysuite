package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Rect
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.accessibility.AccessibilityNodeInfo.CHECKED_STATE_FALSE
import android.view.accessibility.AccessibilityNodeInfo.CHECKED_STATE_TRUE
import android.widget.Button
import android.widget.CheckBox
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.PopupWindow
import android.widget.RadioButton
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.view.AccessibilityDelegateCompat
import androidx.core.view.ViewCompat
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.checkbox.MaterialCheckBox

object MenuPopup {
    class Row(val iconRes: Int, val textRes: Int, val checked: Boolean? = null, val onClick: () -> Unit)

    private const val EDGE_DP = 8f
    private const val BELOW_ANCHOR_DP = 4f
    private const val ROW_DP = 48f
    private const val SIDE_DP = 16f
    private const val CHOICE_SIDE_DP = 12f
    private const val ICON_GAP_DP = 12f
    private const val MARK_GAP_DP = 4f
    private const val ICON_DP = 24f

    fun show(anchor: View, groups: List<List<Row>>) {
        val ctx = anchor.context
        open(anchor) { column, close ->
            groups.forEachIndexed { i, rows ->
                if (i > 0) column.addView(line(ctx))
                rows.forEach { row ->
                    column.addView(rowView(ctx, row) { close(); row.onClick() }, Ui.matchWrap())
                }
            }
        }
    }

    fun choose(
        field: MaterialButton,
        names: List<String>,
        chosen: Int,
        matchWidth: Boolean = false,
        textSp: Float = 16f,
        onPick: (Int) -> Unit,
    ) {
        val ctx = field.context
        field.setIconResource(Ui.chevron(open = true))
        open(
            field,
            leastWidth = field.width,
            exactWidth = if (matchWidth) field.width else 0,
            backgroundRes = R.drawable.bg_dropdown,
            onClose = { field.setIconResource(Ui.chevron(open = false)) },
        ) { column, close ->
            names.forEachIndexed { i, name ->
                column.addView(choiceView(ctx, name, i == chosen, textSp, singleLine = matchWidth) { close(); onPick(i) }, Ui.matchWrap())
            }
        }
    }

    fun panel(anchor: View, content: View, onClose: () -> Unit = {}): PopupWindow {
        val ctx = anchor.context
        val popup = PopupWindow(ScrollView(ctx).apply { addView(content) }).apply {
            isFocusable = true
            elevation = Ui.dp(ctx, 3f).toFloat()
            setBackgroundDrawable(AppCompatResources.getDrawable(ctx, R.drawable.bg_menu))
        }
        val room = anchor.rootView.width - 2 * Ui.dp(ctx, EDGE_DP)
        val chrome = popup.background?.let { bg -> Rect().also(bg::getPadding) }
        val chromeX = chrome?.let { it.left + it.right } ?: 0
        val chromeY = chrome?.let { it.top + it.bottom } ?: 0
        val innerRoom = (room - chromeX).coerceAtLeast(0)
        content.measure(View.MeasureSpec.makeMeasureSpec(innerRoom, View.MeasureSpec.AT_MOST), View.MeasureSpec.UNSPECIFIED)
        popup.width = (content.measuredWidth + chromeX).coerceAtMost(room)
        content.measure(
            View.MeasureSpec.makeMeasureSpec((popup.width - chromeX).coerceAtLeast(0), View.MeasureSpec.EXACTLY),
            View.MeasureSpec.UNSPECIFIED,
        )
        val gap = Ui.dp(ctx, BELOW_ANCHOR_DP)
        popup.height = minOf(content.measuredHeight + chromeY, popup.getMaxAvailableHeight(anchor, gap))
        val closeWithAnchor = object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = Unit
            override fun onViewDetachedFromWindow(v: View) = popup.dismiss()
        }
        anchor.addOnAttachStateChangeListener(closeWithAnchor)
        popup.setOnDismissListener {
            anchor.removeOnAttachStateChangeListener(closeWithAnchor)
            onClose()
        }
        popup.showAsDropDown(anchor, 0, gap, Gravity.END)
        return popup
    }

    private fun open(
        anchor: View,
        leastWidth: Int = 0,
        exactWidth: Int = 0,
        backgroundRes: Int = R.drawable.bg_menu,
        onClose: () -> Unit = {},
        fill: (LinearLayout, () -> Unit) -> Unit,
    ) {
        val ctx = anchor.context
        val column = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(ctx).apply {
            addView(column)
            scrollBarStyle = View.SCROLLBARS_INSIDE_OVERLAY
            scrollBarSize = Ui.dp(ctx, 4f)
            isScrollbarFadingEnabled = true
        }
        val popup = PopupWindow(scroll).apply {
            isFocusable = true
            elevation = Ui.dp(ctx, 3f).toFloat()
            setBackgroundDrawable(AppCompatResources.getDrawable(ctx, backgroundRes))
        }
        fill(column, popup::dismiss)
        val room = anchor.rootView.width - 2 * Ui.dp(ctx, EDGE_DP)
        column.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED)
        popup.width = if (exactWidth > 0) {
            exactWidth.coerceAtMost(room)
        } else {
            maxOf(column.measuredWidth, leastWidth).coerceAtMost(room)
        }
        column.measure(View.MeasureSpec.makeMeasureSpec(popup.width, View.MeasureSpec.EXACTLY), View.MeasureSpec.UNSPECIFIED)
        val gap = Ui.dp(ctx, BELOW_ANCHOR_DP)
        val chrome = popup.background?.let { bg -> Rect().also(bg::getPadding) }
        val wanted = column.measuredHeight + (chrome?.let { it.top + it.bottom } ?: 0)
        popup.height = minOf(wanted, popup.getMaxAvailableHeight(anchor, gap))
        val closeWithAnchor = object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = Unit
            override fun onViewDetachedFromWindow(v: View) = popup.dismiss()
        }
        anchor.addOnAttachStateChangeListener(closeWithAnchor)
        popup.setOnDismissListener {
            anchor.removeOnAttachStateChangeListener(closeWithAnchor)
            onClose()
        }
        popup.showAsDropDown(anchor, 0, gap, if (exactWidth > 0) Gravity.START else Gravity.END)
    }

    private fun line(ctx: Context): View = View(ctx).apply {
        setBackgroundColor(Ui.color(ctx, R.color.arky_border))
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(ctx, 1f)).apply {
            topMargin = Ui.dp(ctx, 4f)
            bottomMargin = topMargin
        }
    }

    private fun rowView(ctx: Context, row: Row, onClick: () -> Unit): View = Ui.row(ctx).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = Ui.dp(ctx, ROW_DP)
        val side = Ui.dp(ctx, SIDE_DP)
        Ui.ripple(this)
        setPadding(side, 0, side, 0)
        addView(ImageView(ctx).apply {
            setImageResource(row.iconRes)
            imageTintList = ColorStateList.valueOf(Ui.color(ctx, R.color.arky_primary))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(Ui.dp(ctx, ICON_DP), Ui.dp(ctx, ICON_DP)).apply { marginEnd = Ui.dp(ctx, ICON_GAP_DP) })
        addView(rowText(ctx, ctx.getString(row.textRes)), textLp())
        if (row.checked != null) addView(mark(ctx, row.checked), markLp(ctx))
        setOnClickListener { onClick() }
        speakAs(this, if (row.checked != null) CheckBox::class.java else Button::class.java, row.checked)
    }

    private fun choiceView(
        ctx: Context,
        name: String,
        chosen: Boolean,
        textSp: Float = 16f,
        singleLine: Boolean = false,
        onClick: () -> Unit,
    ): View = Ui.row(ctx).apply {
        minimumHeight = Ui.dp(ctx, ROW_DP)
        val side = Ui.dp(ctx, CHOICE_SIDE_DP)
        Ui.ripple(this)
        setPadding(side, 0, side, 0)
        addView(rowText(ctx, name, textSp, singleLine), textLp(singleLine))
        addView(mark(ctx, chosen).apply { visibility = if (chosen) View.VISIBLE else View.INVISIBLE }, markLp(ctx))
        setOnClickListener { onClick() }
        speakAs(this, RadioButton::class.java, chosen)
    }

    private fun rowText(ctx: Context, words: String, textSp: Float = 16f, singleLine: Boolean = false) = TextView(ctx).apply {
        text = words
        setTextSize(TypedValue.COMPLEX_UNIT_SP, textSp)
        setTextColor(Ui.color(ctx, R.color.arky_fg))
        if (singleLine) {
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        }
    }

    private fun textLp(singleLine: Boolean = false) = LinearLayout.LayoutParams(
        if (singleLine) 0 else ViewGroup.LayoutParams.WRAP_CONTENT,
        ViewGroup.LayoutParams.WRAP_CONTENT,
        1f,
    )

    private fun markLp(ctx: Context) = LinearLayout.LayoutParams(Ui.dp(ctx, 32f), Ui.dp(ctx, 32f)).apply {
        marginStart = Ui.dp(ctx, MARK_GAP_DP)
        marginEnd = -Ui.dp(ctx, 7f)
    }

    private fun speakAs(view: View, kind: Class<out View>, checked: Boolean?) {
        ViewCompat.setAccessibilityDelegate(view, object : AccessibilityDelegateCompat() {
            override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfoCompat) {
                super.onInitializeAccessibilityNodeInfo(host, info)
                info.className = kind.name
                info.isCheckable = checked != null
                info.setChecked(if (checked == true) CHECKED_STATE_TRUE else CHECKED_STATE_FALSE)
            }
        })
    }

    private fun mark(ctx: Context, on: Boolean): View = MaterialCheckBox(ctx).apply {
        isChecked = on
        isClickable = false
        isFocusable = false
        background = null
        minWidth = 0
        minimumWidth = 0
        minHeight = 0
        minimumHeight = 0
        setPadding(0, 0, 0, 0)
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }
}
