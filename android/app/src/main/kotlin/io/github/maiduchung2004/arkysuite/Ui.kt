package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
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
     *  given. The 48 dp button sets the row height, so the row's top margin ([firstInCard] false) is 24 dp minus the
     *  room the button already adds above the text; without the button the row keeps [section]'s 8 dp below. */
    fun sectionRow(ctx: Context, text: CharSequence, firstInCard: Boolean, onInfo: (() -> Unit)? = null): LinearLayout =
        row(ctx).apply {
            addView(section(ctx, text).apply { setPadding(0, 0, 0, 0) })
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
        layoutParams = LinearLayout.LayoutParams(sz, sz)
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

    fun row(ctx: Context): LinearLayout = LinearLayout(ctx).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }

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
            .setMessage(a.getString(R.string.risk_short) + "\n\n" + a.getString(R.string.risk_body))
            .setPositiveButton(R.string.btn_ok, null)
            .show()
    }

    /** Zips one run ([runId] null = history.csv only) on a background thread (it can hold many JPEGs), then calls
     *  [then] on the UI thread with the zip (null = nothing to zip), unless the screen is gone. A second call while
     *  zipping only says so (a short message). */
    fun zipRunAsync(a: Activity, runId: String?, then: (File?) -> Unit) {
        if (!sharing.compareAndSet(false, true)) {
            Toast.makeText(a, R.string.msg_zip_busy, Toast.LENGTH_SHORT).show()
            return
        }
        val app = a.applicationContext
        Thread({
            val zip = try { runCatching { RunFiles.zipRun(app, runId) }.getOrNull() } finally { sharing.set(false) }
            a.runOnUiThread { if (!a.isFinishing && !a.isDestroyed) then(zip) }
        }, "arkysuite-zip").apply { isDaemon = true }.start()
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
