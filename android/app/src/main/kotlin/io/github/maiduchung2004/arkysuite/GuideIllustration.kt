package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.text.TextUtils
import android.view.View
import android.view.ViewGroup
import androidx.core.content.ContextCompat
import androidx.core.graphics.toColorInt
import androidx.core.graphics.withClip
import androidx.core.graphics.withScale
import androidx.core.graphics.withTranslation

/**
 * A small drawing of an Android settings screen for the Accessibility guide (onboarding, SPEC 8.4). Drawn in code so
 * every label comes from the string resources (localized) and can be measured: text shrinks a little, then ends with
 * "…", so it never overflows. Brand-neutral, always a light phone screen (both app themes).
 *
 * The drawing uses a fixed 182 x 170 unit grid scaled to the view width (height follows the aspect ratio).
 * Highlights: a circle only around a small control (switch, OK, three dots); a text item gets a rounded outline that
 * hugs it with padding, so no outline crosses text.
 */
@SuppressLint("ViewConstructor") // built in code only (no layout XML)
class GuideIllustration(ctx: Context, private val kind: Kind) : View(ctx) {

    enum class Kind { A11Y_OFF, A11Y_DIALOG, APP_INFO, APP_INFO_MENU, A11Y_ON }

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val text = TextPaint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG or Paint.LINEAR_TEXT_FLAG)
    private val rect = RectF()
    private val path = Path()

    private fun s(id: Int) = context.getString(id)

    /** The app's own launcher icon (adaptive: drawn in the device's icon shape), as on the real settings screens. */
    private val icon = ContextCompat.getDrawable(ctx, R.mipmap.ic_launcher)

    /** Screen area inside the frame stroke: content is clipped to it, so no corner of the screen fill, a dialog dim
     *  or a row pokes out past the rounded frame (white specks at the corners). */
    private val screen = Path().apply {
        addRoundRect(RectF(FRAME_W, FRAME_W, W - FRAME_W, H - FRAME_W), SCREEN_R, SCREEN_R, Path.Direction.CW)
    }

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val w = MeasureSpec.getSize(widthMeasureSpec)
        setMeasuredDimension(w, (w * H / W).toInt())
    }

    override fun onDraw(canvas: Canvas) {
        if (width == 0) return
        canvas.withScale(width / W, width / W) {
            withClip(screen) {
                when (kind) {
                    Kind.A11Y_OFF -> a11y(this, on = false, dialog = false)
                    Kind.A11Y_DIALOG -> a11y(this, on = false, dialog = true)
                    Kind.A11Y_ON -> a11y(this, on = true, dialog = false)
                    Kind.APP_INFO -> appInfo(this, menu = false)
                    Kind.APP_INFO_MENU -> appInfo(this, menu = true)
                }
            }
            frame(this)                                 // on top, so the stroke covers the clipped edge
        }
    }

    // --- screens -------------------------------------------------------------------------------------------------

    private fun a11y(c: Canvas, on: Boolean, dialog: Boolean) {
        phone(c)
        topBar(c, s(R.string.mock_accessibility), 13f, W - 26f - 12f)
        label(c, s(R.string.mock_downloaded_apps), 14f, 53f, 10f, true, SUB, W - 28f)
        roundRect(c, 8f, 64f, W - 8f, 100f, 8f, Color.WHITE)
        val cy = 82f                                   // row centre: icon, the two text lines and the switch share it
        appIcon(c, 27f, cy, 11f)
        val nameMax = W - 61f - 4f - 46f               // ends before the switch highlight
        label(c, s(R.string.app_name), 46f, cy - 6f, 11f, true, TXT, nameMax)
        label(c, s(if (on) R.string.mock_on else R.string.mock_off), 46f, cy + 8f, 10f, false, SUB, nameMax)
        switch(c, W - 52f, cy - 9f, on)
        for (i in 0..1) roundRect(c, 8f, 108f + i * 30f, W - 8f, 132f + i * 30f, 8f, PLACEHOLDER)
        if (dialog) {
            c.drawColor(DIM)                            // clipped to the screen
            roundRect(c, 16f, 70f, W - 16f, 160f, 12f, Color.WHITE)
            label(c, s(R.string.mock_restricted_title), 28f, 88f, 12f, true, TXT, W - 56f)
            paragraph(c, s(R.string.mock_restricted_body), 28f, 98f, W - 56f, 34f, 10f, false, SUB, 3)
            label(c, s(R.string.btn_ok), W - 40f, 145f, 11f, true, LINK, 28f, centre = true)
            ring(c, W - 40f, 145f, 18f, 12f)
        } else if (!on) {
            ring(c, W - 35f, cy, 26f, 16f)
        }
    }

    private fun appInfo(c: Canvas, menu: Boolean) {
        phone(c)
        topBar(c, s(R.string.mock_app_info), 12f, W - 29f - 4f - 26f)   // ends before the three-dots highlight
        dots(c, W - 16f, 24f)
        appIcon(c, W / 2f, 72f, 20f)
        if (!menu) label(c, s(R.string.app_name), W / 2f, 104f, 12f, true, TXT, W - 28f, centre = true)
        for (i in 0..1) roundRect(c, 8f, 120f + i * 24f, W - 8f, 138f + i * 24f, 7f, PLACEHOLDER)
        if (menu) {
            roundRect(c, 30f, 34f, W - 6f, 106f, 8f, Color.WHITE)
            outline(c, 30f, 34f, W - 6f, 106f, 8f, LINE, 1f)
            label(c, s(R.string.mock_force_stop), 44f, 48f, 11f, false, SUB, W - 6f - 8f - 44f)
            // The highlight hugs the menu item, the text stays inside it with padding.
            roundRect(c, 36f, 62f, W - 12f, 100f, 6f, HIGHLIGHT_BG)
            outline(c, 36f, 62f, W - 12f, 100f, 6f, RED, 2f)
            paragraph(c, s(R.string.mock_allow_restricted), 44f, 64f, W - 12f - 8f - 44f, 34f, 11f, true, TXT, 2)
        } else {
            ring(c, W - 16f, 24f, 13f, 15f)
        }
    }

    // --- parts ---------------------------------------------------------------------------------------------------

    private fun phone(c: Canvas) = c.drawColor(SCREEN)    // clipped to the screen

    /** The frame: outer edge at the view edge, inner edge a little inside the screen clip, so the anti-aliased clip
     *  edge never shows a light seam. */
    private fun frame(c: Canvas) {
        val w = FRAME_W + 0.6f
        rect.set(w / 2f, w / 2f, W - w / 2f, H - w / 2f)
        stroke.color = FRAME; stroke.strokeWidth = w
        val r = SCREEN_R + w / 2f
        c.drawRoundRect(rect, r, r, stroke)
    }

    /** Back chevron + screen title, both centred on y = 25. */
    private fun topBar(c: Canvas, title: String, size: Float, maxW: Float) {
        val cy = 25f
        path.reset()
        path.moveTo(19f, cy - 4.5f); path.lineTo(15f, cy); path.lineTo(19f, cy + 4.5f)
        stroke.color = TXT; stroke.strokeWidth = 1.8f; stroke.strokeCap = Paint.Cap.ROUND
        stroke.strokeJoin = Paint.Join.ROUND
        c.drawPath(path, stroke)
        label(c, title, 26f, cy, size, true, TXT, maxW)
    }

    private fun appIcon(c: Canvas, cx: Float, cy: Float, half: Float) {
        val d = icon ?: return roundRect(c, cx - half, cy - half, cx + half, cy + half, half * 0.5f, FRAME)
        // Draw at 8x the unit size so the bitmap layers stay sharp after the canvas scale.
        c.withScale(1f / 8f, 1f / 8f, cx, cy) {
            d.setBounds(((cx - half * 8f)).toInt(), ((cy - half * 8f)).toInt(), ((cx + half * 8f)).toInt(),
                ((cy + half * 8f)).toInt())
            d.draw(this)
        }
    }

    private fun switch(c: Canvas, x: Float, y: Float, on: Boolean) {
        roundRect(c, x, y, x + 34f, y + 18f, 9f, if (on) SWITCH_ON else SWITCH_OFF)
        fill.color = Color.WHITE
        c.drawCircle(if (on) x + 25f else x + 9f, y + 9f, 7f, fill)
    }

    private fun dots(c: Canvas, cx: Float, cy: Float) {
        fill.color = TXT
        for (d in -1..1) c.drawCircle(cx, cy + d * 5f, 1.7f, fill)
    }

    private fun ring(c: Canvas, cx: Float, cy: Float, rx: Float, ry: Float) {
        rect.set(cx - rx, cy - ry, cx + rx, cy + ry)
        stroke.color = RED; stroke.strokeWidth = 2.5f
        c.drawOval(rect, stroke)
    }

    private fun roundRect(c: Canvas, l: Float, t: Float, r: Float, b: Float, rad: Float, color: Int) {
        rect.set(l, t, r, b)
        fill.color = color
        c.drawRoundRect(rect, rad, rad, fill)
    }

    private fun outline(c: Canvas, l: Float, t: Float, r: Float, b: Float, rad: Float, color: Int, width: Float) {
        val h = width / 2f
        rect.set(l + h, t + h, r - h, b - h)
        stroke.color = color; stroke.strokeWidth = width
        c.drawRoundRect(rect, rad, rad, stroke)
    }

    /** One line centred vertically on [cy] (left-aligned at [x], or centred on it). Shrinks to 80 % to fit
     *  [maxW], then ends with "…". */
    private fun label(c: Canvas, s: String, x: Float, cy: Float, size: Float, bold: Boolean, color: Int,
                      maxW: Float, centre: Boolean = false) {
        setText(size, bold, color)
        val full = text.measureText(s)
        if (full > maxW) text.textSize = maxOf(size * 0.8f, size * maxW / full)
        val line = TextUtils.ellipsize(s, text, maxW, TextUtils.TruncateAt.END).toString()
        val fm = text.fontMetrics
        val base = cy - (fm.ascent + fm.descent) / 2f
        val w = text.measureText(line)
        c.drawText(line, if (centre) x - w / 2f else x, base, text)
    }

    /** Wrapped text in the box (x, top, maxW, boxH), centred vertically. Shrinks to 75 % to fit [maxLines] lines and
     *  the box, then cuts the last line with "…". */
    private fun paragraph(c: Canvas, s: String, x: Float, top: Float, maxW: Float, boxH: Float, size: Float,
                          bold: Boolean, color: Int, maxLines: Int) {
        var sz = size
        var layout: StaticLayout
        while (true) {
            setText(sz, bold, color)
            layout = build(s, maxW, Int.MAX_VALUE)
            if ((layout.lineCount <= maxLines && layout.height <= boxH) || sz <= size * 0.75f) break
            sz -= size * 0.05f
        }
        if (layout.lineCount > maxLines || layout.height > boxH) layout = build(s, maxW, maxLines)
        c.withTranslation(x, top + maxOf(0f, (boxH - layout.height) / 2f)) { layout.draw(this) }
    }

    private fun build(s: String, maxW: Float, maxLines: Int): StaticLayout =
        StaticLayout.Builder.obtain(s, 0, s.length, text, maxW.toInt().coerceAtLeast(1))
            .setAlignment(Layout.Alignment.ALIGN_NORMAL)
            .setIncludePad(false)
            .setLineSpacing(0f, 1.05f)
            .setMaxLines(maxLines)
            .setEllipsize(TextUtils.TruncateAt.END)
            .build()

    private fun setText(size: Float, bold: Boolean, color: Int) {
        text.textSize = size
        text.typeface = if (bold) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        text.color = color
    }

    /**
     * The drawings of one guide card, laid out from the width the card really gets (not a guess from the screen
     * width, which ignores system-bar and cutout insets): side by side only when each can be [MIN_PAIR_DP] wide, so
     * the labels stay readable; otherwise stacked up to [MAX_STACKED_DP]. Both sizes grow with the font size setting
     * (never past the room there is). Always centred.
     */
    class Row(ctx: Context) : ViewGroup(ctx) {
        private val density = resources.displayMetrics.density
        private val font = resources.configuration.fontScale.coerceAtLeast(1f)
        private var side = false

        private fun px(dp: Float) = (dp * density).toInt()

        override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
            val room = if (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) Int.MAX_VALUE
            else MeasureSpec.getSize(widthMeasureSpec)
            val gap = px(GAP_DP)
            val n = childCount
            side = n > 1 && (room - gap) / 2 >= px(MIN_PAIR_DP * font)
            val w = if (side) minOf((room - gap) / 2, px(MAX_PAIR_DP * font)) else minOf(room, px(MAX_STACKED_DP * font))
            val spec = MeasureSpec.makeMeasureSpec(w, MeasureSpec.EXACTLY)
            var h = 0
            for (i in 0 until n) {
                val ch = getChildAt(i)
                ch.measure(spec, MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED))
                h = if (side) maxOf(h, ch.measuredHeight) else h + ch.measuredHeight + (if (i > 0) px(STACK_GAP_DP) else 0)
            }
            val content = if (side) n * w + (n - 1) * gap else w
            setMeasuredDimension(resolveSize(content, widthMeasureSpec), h)
        }

        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
            val width = r - l
            val gap = px(GAP_DP)
            if (side) {
                var total = 0
                for (i in 0 until childCount) total += getChildAt(i).measuredWidth + (if (i > 0) gap else 0)
                var x = (width - total) / 2
                for (i in 0 until childCount) {
                    val ch = getChildAt(i)
                    ch.layout(x, 0, x + ch.measuredWidth, ch.measuredHeight)
                    x += ch.measuredWidth + gap
                }
            } else {
                var y = 0
                for (i in 0 until childCount) {
                    val ch = getChildAt(i)
                    if (i > 0) y += px(STACK_GAP_DP)
                    val x = (width - ch.measuredWidth) / 2
                    ch.layout(x, y, x + ch.measuredWidth, y + ch.measuredHeight)
                    y += ch.measuredHeight
                }
            }
        }

        private companion object {
            const val GAP_DP = 16f
            const val STACK_GAP_DP = 12f
            // Side by side like the approved preview (12/12): on a 411 dp phone each picture is ~165 dp and the smallest
            // label (10 units of the 182-unit grid) ~9 dp. Narrower than 150 dp each: stacked.
            const val MIN_PAIR_DP = 150f
            const val MAX_PAIR_DP = 220f
            const val MAX_STACKED_DP = 260f
        }
    }

    private companion object {
        const val W = 182f
        const val H = 170f
        // Light, brand-neutral phone screen (the same in both app themes).
        val SCREEN = "#F5F6FA".toColorInt()
        val FRAME = "#3A3866".toColorInt()
        const val FRAME_W = 1.5f                        // frame width (thin, user choice 18/12); the screen sits inside it
        const val SCREEN_R = 12.5f                      // screen corner radius
        val TXT = "#1D1D24".toColorInt()
        val SUB = "#5E6273".toColorInt()
        val LINE = "#E1E3EA".toColorInt()
        val PLACEHOLDER = "#ECEEF4".toColorInt()
        val SWITCH_ON = "#4F7FE8".toColorInt()
        val SWITCH_OFF = "#C4C7D2".toColorInt()
        val LINK = "#3F6FE0".toColorInt()
        val RED = "#F04848".toColorInt()
        val HIGHLIGHT_BG = "#FFF1F1".toColorInt()
        val DIM = "#6E000000".toColorInt()
    }
}
