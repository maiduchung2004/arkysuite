package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Rect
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
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.view.AccessibilityDelegateCompat
import androidx.core.view.ViewCompat
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat
import com.google.android.material.checkbox.MaterialCheckBox

object MenuPopup {
    class Row(val iconRes: Int, val textRes: Int, val checked: Boolean? = null, val onClick: () -> Unit)

    private const val EDGE_DP = 8f
    private const val BELOW_ANCHOR_DP = 4f
    private const val MIN_WIDTH_DP = 280f
    private const val ROW_DP = 48f
    private const val SIDE_DP = 16f
    private const val ICON_DP = 24f

    fun show(anchor: View, groups: List<List<Row>>) {
        val ctx = anchor.context
        val column = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }
        val popup = PopupWindow(ScrollView(ctx).apply { addView(column) }).apply {
            isFocusable = true
            elevation = Ui.dp(ctx, 3f).toFloat()
            setBackgroundDrawable(AppCompatResources.getDrawable(ctx, R.drawable.bg_menu))
        }
        groups.forEachIndexed { i, rows ->
            if (i > 0) column.addView(line(ctx))
            rows.forEach { row ->
                column.addView(rowView(ctx, row) { popup.dismiss(); row.onClick() }, Ui.matchWrap())
            }
        }
        val room = anchor.rootView.width - 2 * Ui.dp(ctx, EDGE_DP)
        column.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED)
        popup.width = column.measuredWidth.coerceIn(minOf(Ui.dp(ctx, MIN_WIDTH_DP), room), room)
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
        popup.setOnDismissListener { anchor.removeOnAttachStateChangeListener(closeWithAnchor) }
        popup.showAsDropDown(anchor, 0, gap, Gravity.END)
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
        }, LinearLayout.LayoutParams(Ui.dp(ctx, ICON_DP), Ui.dp(ctx, ICON_DP)).apply { marginEnd = side })
        addView(TextView(ctx).apply {
            setText(row.textRes)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(Ui.color(ctx, R.color.arky_fg))
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        if (row.checked != null) addView(mark(ctx, row.checked), LinearLayout.LayoutParams(Ui.dp(ctx, 32f), Ui.dp(ctx, 32f)).apply {
            marginStart = Ui.dp(ctx, 12f)
            marginEnd = -Ui.dp(ctx, 7f)
        })
        setOnClickListener { onClick() }
        ViewCompat.setAccessibilityDelegate(this, object : AccessibilityDelegateCompat() {
            override fun onInitializeAccessibilityNodeInfo(host: View, info: AccessibilityNodeInfoCompat) {
                super.onInitializeAccessibilityNodeInfo(host, info)
                info.className = (if (row.checked != null) CheckBox::class else Button::class).java.name
                info.isCheckable = row.checked != null
                info.setChecked(if (row.checked == true) CHECKED_STATE_TRUE else CHECKED_STATE_FALSE)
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
