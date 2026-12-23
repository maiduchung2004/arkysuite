package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.drawable.BitmapDrawable
import android.util.TypedValue
import android.view.View
import android.view.ViewGroup
import androidx.appcompat.widget.AppCompatImageView
import androidx.core.content.ContextCompat
import io.github.maiduchung2004.arkysuite.core.draft.HeroCell

@SuppressLint("ViewConstructor")
class DraftFace(ctx: Context, private val sizeDp: Float) : AppCompatImageView(ctx) {
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ContextCompat.getColor(ctx, R.color.panel_btn_sec) }
    private val outline = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = Ui.dp(ctx, 1f).toFloat()
        color = ContextCompat.getColor(ctx, R.color.panel_text_dim)
    }
    private val letters = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = ContextCompat.getColor(ctx, R.color.panel_text)
        textAlign = Paint.Align.CENTER
        typeface = Typeface.DEFAULT_BOLD
        textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 13f, resources.displayMetrics)
    }
    private var mark = ""
    private var isEmpty = true

    fun showHero(hero: HeroCell) {
        mark = hero.name.take(1)
        isEmpty = false
        DraftHeroPictures.showRound(this, hero.code)
    }

    fun showEmpty(mark: String) {
        this.mark = mark
        isEmpty = true
        invalidate()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val size = Ui.dp(context, sizeDp)
        setMeasuredDimension(size, size)
    }

    override fun onDraw(canvas: Canvas) {
        val radius = width / 2f
        if (isEmpty) {
            canvas.drawCircle(radius, radius, radius - outline.strokeWidth, outline)
        } else {
            canvas.drawCircle(radius, radius, radius, fill)
            super.onDraw(canvas)
        }
        if (isEmpty || (drawable as? BitmapDrawable)?.bitmap == null) {
            canvas.drawText(mark, radius, radius - (letters.ascent() + letters.descent()) / 2, letters)
        }
    }
}

@SuppressLint("ViewConstructor")
class DraftProgressRing(ctx: Context) : View(ctx) {
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = Ui.dp(ctx, 3f).toFloat()
        strokeCap = Paint.Cap.ROUND
        color = ContextCompat.getColor(ctx, R.color.panel_stroke)
    }

    var percent = 0
        set(value) {
            field = value
            invalidate()
        }

    override fun onDraw(canvas: Canvas) {
        val edge = line.strokeWidth
        canvas.drawArc(edge, edge, width - edge, height - edge, TOP, FULL * percent / 100f, false, line)
    }

    private companion object {
        const val TOP = -90f
        const val FULL = 360f
    }
}

@SuppressLint("ViewConstructor")
class DraftGrid(ctx: Context, cellDp: Float) : ViewGroup(ctx) {
    private val cellSize = Ui.dp(ctx, cellDp)
    private val widestInset = Ui.dp(ctx, INSET)

    private fun columns(width: Int): Int = maxOf(1, width / cellSize)

    private fun inset(width: Int): Int = ((width - columns(width) * cellSize) / 2).coerceIn(0, widestInset)

    private fun cellWidth(width: Int): Int = (width - 2 * inset(width)) / columns(width)

    private fun rowHeights(columns: Int): List<Int> =
        (0 until childCount).chunked(columns).map { row -> row.maxOf { getChildAt(it).measuredHeight } }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val width = MeasureSpec.getSize(widthMeasureSpec)
        val cell = MeasureSpec.makeMeasureSpec(cellWidth(width), MeasureSpec.EXACTLY)
        for (at in 0 until childCount) getChildAt(at).measure(cell, MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED))
        setMeasuredDimension(width, rowHeights(columns(width)).sum())
    }

    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        val columns = columns(r - l)
        val cell = cellWidth(r - l)
        val left = inset(r - l)
        val heights = rowHeights(columns)
        var top = 0
        for ((row, height) in heights.withIndex()) {
            for (column in 0 until columns) {
                val child = getChildAt(row * columns + column) ?: break
                child.layout(left + column * cell, top, left + (column + 1) * cell, top + height)
            }
            top += height
        }
    }

    private companion object {
        const val INSET = 5f
    }
}
