package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.RippleDrawable
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.graphics.ColorUtils
import androidx.core.view.isVisible
import io.github.maiduchung2004.arkysuite.core.draft.CardContent
import io.github.maiduchung2004.arkysuite.core.draft.ChoiceView
import io.github.maiduchung2004.arkysuite.core.draft.DraftSlot
import io.github.maiduchung2004.arkysuite.core.draft.DraftView
import io.github.maiduchung2004.arkysuite.core.draft.HeroCell
import io.github.maiduchung2004.arkysuite.core.draft.HeroElement
import io.github.maiduchung2004.arkysuite.core.draft.HeroRole
import io.github.maiduchung2004.arkysuite.core.draft.IconChoice
import io.github.maiduchung2004.arkysuite.core.draft.LineStyle
import io.github.maiduchung2004.arkysuite.core.draft.LineTop
import io.github.maiduchung2004.arkysuite.core.draft.LineView
import io.github.maiduchung2004.arkysuite.core.draft.PanelBlock
import io.github.maiduchung2004.arkysuite.core.draft.PanelButton
import io.github.maiduchung2004.arkysuite.core.draft.PanelChoice
import io.github.maiduchung2004.arkysuite.core.draft.PanelText
import io.github.maiduchung2004.arkysuite.core.draft.PanelTone
import io.github.maiduchung2004.arkysuite.core.draft.Phrase
import io.github.maiduchung2004.arkysuite.core.draft.RowView
import io.github.maiduchung2004.arkysuite.core.draft.SlotView
import io.github.maiduchung2004.arkysuite.core.draft.StatusDot
import io.github.maiduchung2004.arkysuite.core.draft.ToneText
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.ui.Palette
import kotlin.math.abs

@SuppressLint("ViewConstructor")
class DraftPanelView(ctx: Context, private val icon: (String) -> Bitmap?, private val listener: Listener) : FrameLayout(ctx) {
    interface Listener {
        fun onOpen()
        fun onClose()
        fun onOutsideTouch()
        fun onCorrect()
        fun onBack()
        fun onStop()
        fun onSlot(slot: DraftSlot)
        fun onElement(element: HeroElement)
        fun onRole(role: HeroRole)
        fun onHero(code: String?)
        fun onChoice(what: PanelChoice, value: String?)
        fun onDrag(dx: Int, dy: Int)
        fun onDragEnd()
        fun onPanelLayout()
    }

    private val slop = ViewConfiguration.get(ctx).scaledTouchSlop
    private val bubble = FrameLayout(ctx)
    private val statusDot = View(ctx)
    private val ring = DraftProgressRing(ctx)
    private val line = LinearLayout(ctx)
    private val lineStrip = View(ctx)
    private val lineFace = DraftFace(ctx, LINE_FACE)
    private val lineTurn = text(SMALL, bold = true)
    private val lineClock = text(SMALL, bold = true)
    private val lineAdvice = text(LARGE, bold = true)
    private val card = LinearLayout(ctx)
    private val title = text(LARGE, bold = true)
    private val back = text(LARGE, bold = true)
    private val scroll = ScrollView(ctx)
    private val blocks = LinearLayout(ctx)

    private var shownBubble: Pair<StatusDot, Phrase?>? = null
    private var shownLine: LineView? = null
    private var shownCard: CardContent? = null
    private var placeWidth = 0
    private var tallest = 0
    private var draggable = false
    private var dragging = false
    private var downX = 0f
    private var downY = 0f
    private var lastX = 0f
    private var lastY = 0f

    private val isNarrow: Boolean get() = placeWidth < dp(NARROW_CARD)

    init {
        buildBubble()
        buildLine()
        buildCard()
        for (form in listOf(bubble, line, card)) form.isVisible = false
        addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or, ob -> if (r - l != or - ol || b - t != ob - ot) listener.onPanelLayout() }
    }

    fun show(view: DraftView, place: IntRect) {
        val content = CardContent.of(view)
        val wasNarrow = isNarrow
        val hasNewWidth = placeWidth != place.w
        placeWidth = place.w
        if (tallest != place.h) requestLayout()
        tallest = place.h
        draggable = view.canDrag
        val shownLineView = view.line.takeIf { content == null }
        card.isVisible = content != null
        line.isVisible = shownLineView != null
        bubble.isVisible = content == null && shownLineView == null
        showBubble(view.dot, view.status)
        if (shownLineView != null && (hasNewWidth || shownLineView != shownLine)) showLine(shownLineView)
        if (content == null || wasNarrow != isNarrow) forgetCard()
        if (content != null) showCard(content)
    }

    fun showProgress(percent: Int) {
        ring.percent = percent
    }

    fun showTop(top: LineTop?) {
        if (top == null) return
        val turn = words(top.words)
        val tone = if (top.low) PanelTone.WARNING else shownLine?.tone ?: PanelTone.TEXT
        if (lineTurn.text.toString() != turn) lineTurn.text = turn
        lineTurn.setTextColor(color(tone))
        lineClock.isVisible = top.clock != null
        if (top.clock != null && lineClock.text.toString() != top.clock) lineClock.text = top.clock
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val room = MeasureSpec.getSize(heightMeasureSpec).takeIf { MeasureSpec.getMode(heightMeasureSpec) != MeasureSpec.UNSPECIFIED } ?: tallest
        super.onMeasure(widthMeasureSpec, if (card.isVisible) MeasureSpec.makeMeasureSpec(minOf(room, tallest), MeasureSpec.AT_MOST) else heightMeasureSpec)
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_OUTSIDE) {
            listener.onOutsideTouch()
            return true
        }
        return super.dispatchTouchEvent(event)
    }

    override fun onInterceptTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> trackDown(event)
            MotionEvent.ACTION_MOVE -> if (draggable && isPastSlop(event)) dragging = true
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> dragging = false
        }
        return dragging
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> trackDown(event)
            MotionEvent.ACTION_MOVE -> {
                if (draggable && isPastSlop(event)) dragging = true
                if (dragging && draggable) {
                    listener.onDrag((event.rawX - lastX).toInt(), (event.rawY - lastY).toInt())
                    lastX = event.rawX
                    lastY = event.rawY
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                if (dragging) listener.onDragEnd()
                dragging = false
            }
        }
        return true
    }

    private fun trackDown(event: MotionEvent) {
        dragging = false
        downX = event.rawX
        downY = event.rawY
        lastX = downX
        lastY = downY
    }

    private fun isPastSlop(event: MotionEvent) = abs(event.rawX - downX) > slop || abs(event.rawY - downY) > slop

    private fun buildBubble() {
        bubble.background = ripple(shape(GradientDrawable.OVAL, 0f))
        val icon = ImageView(context).apply {
            setImageResource(R.drawable.ic_tool_draft)
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        bubble.addView(icon, LayoutParams(dp(30f), dp(30f), Gravity.CENTER))
        bubble.addView(ring, LayoutParams(MATCH, MATCH))
        bubble.addView(statusDot, LayoutParams(dp(12f), dp(12f), Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(3f), dp(3f)) })
        bubble.onTap { listener.onOpen() }
        addView(bubble, LayoutParams(MATCH, MATCH))
    }

    private fun showBubble(dot: StatusDot, status: Phrase?) {
        if (shownBubble == dot to status) return
        shownBubble = dot to status
        val colour = when (dot) {
            StatusDot.LOADING -> R.color.dot_idle
            StatusDot.WATCHING -> R.color.dot_run
        }
        statusDot.background = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(color(colour))
            setStroke(dp(2f), color(R.color.panel_bg))
        }
        ring.isVisible = dot == StatusDot.LOADING
        val state = status?.let(::words) ?: context.getString(R.string.log_draft_watch)
        bubble.contentDescription = context.getString(R.string.tool_draft_helper) + ". " + state
    }

    private fun buildLine() {
        line.orientation = LinearLayout.HORIZONTAL
        line.gravity = Gravity.CENTER_VERTICAL
        line.background = ripple(shape(GradientDrawable.RECTANGLE, LINE_CORNER))
        line.clipToOutline = true
        line.addView(lineStrip, LinearLayout.LayoutParams(dp(LINE_STRIP), MATCH))
        line.addView(lineFace, LinearLayout.LayoutParams(WRAP, WRAP).apply { marginStart = dp(LINE_GAP) })
        val top = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
        lineTurn.maxLines = 1
        lineTurn.gravity = Gravity.CENTER_VERTICAL
        lineTurn.setAutoSizeTextTypeUniformWithConfiguration(9, SMALL.toInt(), 1, TypedValue.COMPLEX_UNIT_SP)
        top.addView(lineTurn, LinearLayout.LayoutParams(0, sp(LINE_TOP).toInt(), 1f))
        top.addView(lineClock, LinearLayout.LayoutParams(WRAP, WRAP).apply { marginStart = dp(4f) })
        val texts = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        texts.addView(top, LinearLayout.LayoutParams(MATCH, WRAP))
        texts.addView(lineAdvice, LinearLayout.LayoutParams(MATCH, WRAP))
        line.addView(texts, LinearLayout.LayoutParams(0, WRAP, 1f).apply {
            marginStart = dp(LINE_GAP)
            marginEnd = dp(LINE_GAP)
        })
        line.onTap { listener.onOpen() }
        addView(line, LayoutParams(MATCH, MATCH))
    }

    private fun showLine(view: LineView) {
        val advice = words(view.advice)
        val style = LineStyle.fitting { rows(advice, it, view.hero != null) }
        lineFace.isVisible = view.hero != null && style.withPicture
        lineAdvice.setTextSize(TypedValue.COMPLEX_UNIT_SP, style.textSp)
        lineAdvice.text = advice
        lineStrip.setBackgroundColor(color(view.tone))
        if (view.hero != shownLine?.hero) view.hero?.let(lineFace::showHero)
        shownLine = view
    }

    @SuppressLint("WrongConstant")
    private fun rows(advice: String, style: LineStyle, hasHero: Boolean): Int {
        val face = if (hasHero && style.withPicture) dp(LINE_FACE) + dp(LINE_GAP) else 0
        val room = placeWidth - dp(LINE_STRIP) - 2 * dp(LINE_GAP) - face
        val paint = TextPaint(lineAdvice.paint).apply { textSize = sp(style.textSp) }
        return StaticLayout.Builder.obtain(advice, 0, advice.length, paint, maxOf(1, room))
            .setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY).setIncludePad(false).build().lineCount
    }

    private fun buildCard() {
        card.orientation = LinearLayout.VERTICAL
        card.background = shape(GradientDrawable.RECTANGLE, CARD_CORNER)
        card.clipToOutline = true
        card.setPadding(dp(1f), dp(1f), dp(1f), dp(1f))
        val header = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
        title.maxLines = 3
        title.setAutoSizeTextTypeUniformWithConfiguration(SMALL.toInt(), LARGE.toInt(), 1, TypedValue.COMPLEX_UNIT_SP)
        back.gravity = Gravity.CENTER_VERTICAL
        back.minHeight = dp(TOUCH)
        back.text = context.getString(R.string.draft_btn_back)
        back.setCompoundDrawablesRelativeWithIntrinsicBounds(backArrow(), null, null, null)
        back.setPadding(dp(4f), 0, dp(4f), 0)
        back.background = ripple(null)
        back.onTap { listener.onBack() }
        val close = text(CLOSE_MARK, PanelTone.MUTED).apply {
            text = "\u2715"
            gravity = Gravity.CENTER
            contentDescription = context.getString(R.string.a11y_close_panel)
            background = ripple(null, circle())
            onTap { listener.onClose() }
        }
        header.addView(title, LinearLayout.LayoutParams(0, dp(TOUCH), 1f).apply { marginStart = dp(EDGE) })
        header.addView(back, LinearLayout.LayoutParams(0, WRAP, 1f))
        header.addView(close, LinearLayout.LayoutParams(dp(TOUCH), dp(TOUCH)))
        title.gravity = Gravity.CENTER_VERTICAL
        blocks.orientation = LinearLayout.VERTICAL
        blocks.setPadding(0, 0, 0, dp(4f))
        scroll.isScrollbarFadingEnabled = false
        scroll.isVerticalFadingEdgeEnabled = true
        scroll.setFadingEdgeLength(dp(16f))
        scroll.overScrollMode = OVER_SCROLL_NEVER
        scroll.addView(blocks, LayoutParams(MATCH, WRAP))
        card.addView(header, LinearLayout.LayoutParams(MATCH, WRAP))
        card.addView(scroll, LinearLayout.LayoutParams(MATCH, 0, 1f))
        addView(card, LayoutParams(MATCH, WRAP))
    }

    private fun backArrow(): Drawable? = ContextCompat.getDrawable(context, R.drawable.ic_draft_back)?.mutate()?.apply { setTint(color(PanelTone.TEXT)) }

    private fun forgetCard() {
        shownCard = null
        blocks.removeAllViews()
    }

    private fun showCard(content: CardContent) {
        val before = shownCard
        if (content == before) return
        shownCard = content
        val startsOver = content.startsOverAfter(before)
        if (startsOver) {
            val words = content.header.title?.let(::words)
            title.isVisible = words != null
            back.isVisible = words == null
            title.text = words
            title.setTextColor(color(content.header.tone))
        }
        for (at in content.changedSince(before)) {
            if (at < blocks.childCount) blocks.removeViewAt(at)
            blocks.addView(viewOf(content.blocks[at]), at, LinearLayout.LayoutParams(MATCH, WRAP))
        }
        if (blocks.childCount > content.blocks.size) blocks.removeViews(content.blocks.size, blocks.childCount - content.blocks.size)
        if (startsOver) scroll.scrollTo(0, 0)
    }

    private fun viewOf(block: PanelBlock): View = when (block) {
        is PanelBlock.Heading -> paragraph(words(block.words), LARGE, PanelTone.TEXT, bold = true)
        is PanelBlock.Note -> paragraph(words(block.words), SMALL, PanelTone.MUTED)
        is PanelBlock.Rows -> column().apply {
            block.valueTitle?.let { title ->
                addView(paragraph(words(title), SMALL, PanelTone.MUTED).apply { gravity = if (isNarrow) Gravity.START else Gravity.END })
            }
            block.rows.forEach { addView(heroRow(it)) }
        }
        is PanelBlock.Names -> column().apply {
            addView(paragraph(words(block.names.title), SMALL, PanelTone.MUTED))
            block.names.heroes.forEach { addView(nameRow(it)) }
        }
        is PanelBlock.Choice -> choice(block.what, block.view)
        is PanelBlock.Slots -> column().apply {
            val name = words(block.title)
            addView(if (block.prebans) paragraph(name, SMALL, PanelTone.MUTED) else paragraph(name, LARGE, PanelTone.TEXT, bold = true))
            addView(grid(block.slots.map(::slotCell)))
        }
        is PanelBlock.Heroes -> column().apply {
            block.title?.let { addView(paragraph(words(it), SMALL, PanelTone.MUTED)) }
            addView(grid(block.heroes.map(::heroCell)))
        }
        is PanelBlock.Elements -> grid(block.icons.map { iconCell(it) { listener.onElement(it.value) } })
        is PanelBlock.Roles -> grid(block.icons.map { iconCell(it) { listener.onRole(it.value) } })
        is PanelBlock.Button -> when (block.button) {
            PanelButton.CORRECT -> button(R.string.draft_btn_correct, R.color.panel_btn_sec) { listener.onCorrect() }
            PanelButton.STOP -> button(R.string.btn_stop, R.color.stop_red) { listener.onStop() }
            PanelButton.CLEAR -> button(R.string.draft_btn_clear, R.color.panel_btn_sec) { listener.onHero(null) }
        }
    }

    private fun heroRow(row: RowView): View {
        val picture = DraftFace(context, ROW_FACE).apply { showHero(row.hero) }
        val value = row.value?.let { shown -> text(if (isNarrow) SMALL else LARGE, shown.tone, bold = true).apply { text = words(shown.text) } }
        val left = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            addView(picture)
            if (isNarrow && value != null) addView(value)
        }
        val texts = column().apply {
            addView(text(LARGE, bold = true).apply { text = row.hero.name })
            row.below.forEach { addView(toned(it)) }
        }
        return LinearLayout(context).apply {
            gravity = if (isNarrow) Gravity.TOP else Gravity.CENTER_VERTICAL
            setPadding(dp(EDGE), dp(4f), dp(EDGE), dp(4f))
            addView(left, LinearLayout.LayoutParams(dp(if (isNarrow) NARROW_LEFT else ROW_FACE), WRAP))
            addView(texts, LinearLayout.LayoutParams(0, WRAP, 1f).apply { marginStart = dp(EDGE) })
            if (!isNarrow && value != null) addView(value, LinearLayout.LayoutParams(WRAP, WRAP).apply { marginStart = dp(EDGE) })
        }
    }

    private fun toned(shown: ToneText) = text(SMALL, shown.tone).apply { text = words(shown.text) }

    private fun nameRow(hero: HeroCell) = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(EDGE), dp(2f), dp(EDGE), dp(2f))
        addView(DraftFace(context, NAME_FACE).apply { showHero(hero) })
        addView(text(MIDDLE).apply { text = hero.name }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { marginStart = dp(EDGE) })
    }

    private fun choice(what: PanelChoice, view: ChoiceView): View {
        val options = column().apply {
            isVisible = false
            for (option in view.options) {
                val chosen = option == view.chosen
                addView(text(LARGE, if (chosen) PanelTone.ACCENT else PanelTone.TEXT, bold = chosen).apply {
                    text = words(option.text)
                    gravity = Gravity.CENTER_VERTICAL
                    minHeight = dp(TOUCH)
                    setPadding(dp(2 * EDGE - CHOICE_GAP), dp(4f), dp(EDGE), dp(4f))
                    isSelected = chosen
                    background = ripple(if (chosen) chosenFrame() else null)
                    onTap { listener.onChoice(what, option.value) }
                }, LinearLayout.LayoutParams(MATCH, WRAP).apply {
                    marginStart = dp(CHOICE_GAP)
                    marginEnd = dp(CHOICE_GAP)
                })
            }
        }
        val arrow = ImageView(context).apply {
            setImageResource(R.drawable.ic_chevron_down)
            setColorFilter(color(PanelTone.MUTED))
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        val head = LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(TOUCH)
            setPadding(dp(EDGE), dp(4f), dp(4f), dp(4f))
            background = ripple(null)
            addView(column().apply {
                addView(text(SMALL, PanelTone.MUTED).apply { text = words(view.label) })
                addView(text(LARGE).apply { text = words(view.chosen.text) })
            }, LinearLayout.LayoutParams(0, WRAP, 1f))
            addView(arrow, LinearLayout.LayoutParams(dp(20f), dp(20f)))
            if (view.enabled) {
                onTap {
                    options.isVisible = !options.isVisible
                    arrow.setImageResource(if (options.isVisible) R.drawable.ic_chevron_up else R.drawable.ic_chevron_down)
                    if (options.isVisible) scrollToTop(this)
                }
            } else {
                alpha = Palette.DISABLED_ALPHA
                arrow.isVisible = false
            }
        }
        return column().apply {
            addView(head, LinearLayout.LayoutParams(MATCH, WRAP))
            addView(options, LinearLayout.LayoutParams(MATCH, WRAP))
        }
    }

    private fun scrollToTop(row: View) {
        scroll.post {
            val place = Rect()
            if (row.isAttachedToWindow) {
                row.getDrawingRect(place)
                blocks.offsetDescendantRectToMyCoords(row, place)
                scroll.smoothScrollTo(0, place.top)
            }
        }
    }

    private fun slotCell(shown: SlotView): View {
        val hero = shown.hero
        val unread = shown.unread?.let(::words)
        val face = DraftFace(context, CELL_FACE)
        if (hero != null) face.showHero(hero) else face.showEmpty(if (unread != null) UNREAD_MARK else "")
        val name = when (val slot = shown.slot) {
            is DraftSlot.Pick -> Phrase("card_${slot.side.key}", listOf("${slot.card + 1}"))
            is DraftSlot.Preban -> Phrase("preban_${slot.side.key}", listOf("${slot.place + 1}"))
        }
        val state = hero?.name ?: unread
        return cell(listOfNotNull(words(name), state).joinToString(": "), { listener.onSlot(shown.slot) }) {
            addView(face, cellFace())
            if (unread != null) addView(text(SMALL, PanelTone.WARNING).apply {
                text = unread
                gravity = Gravity.CENTER
            })
        }
    }

    private fun heroCell(hero: HeroCell): View = cell(hero.name, { listener.onHero(hero.code) }) {
        addView(DraftFace(context, CELL_FACE).apply { showHero(hero) }, cellFace())
    }

    private fun cellFace() = LinearLayout.LayoutParams(WRAP, WRAP).apply {
        topMargin = dp((TOUCH - CELL_FACE) / 2)
        bottomMargin = topMargin
    }

    private fun <T> iconCell(choice: IconChoice<T>, press: () -> Unit): View = cell(choice.spokenName, press) {
        val picture = ImageView(context).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            val space = dp(10f)
            setPadding(space, space, space, space)
            setImageBitmap(icon(choice.iconKey))
            if (choice.chosen) background = chosenFrame()
        }
        addView(picture, LinearLayout.LayoutParams(dp(TOUCH), dp(TOUCH)))
        isSelected = choice.chosen
    }

    private fun cell(name: String, press: () -> Unit, fill: LinearLayout.() -> Unit): View = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        minimumHeight = dp(TOUCH)
        contentDescription = name
        foreground = ripple(null, circle())
        fill()
        onTap(press)
    }

    private fun grid(cells: List<View>): View = DraftGrid(context, TOUCH).apply { cells.forEach(::addView) }

    private fun button(name: Int, fill: Int, press: () -> Unit): View = text(LARGE, bold = true).apply {
        setText(name)
        setTextColor(color(R.color.panel_on_btn))
        gravity = Gravity.CENTER
        minHeight = dp(TOUCH)
        val rounded = GradientDrawable().apply {
            cornerRadius = dp(8f).toFloat()
            setColor(color(fill))
        }
        background = InsetDrawable(ripple(rounded), dp(EDGE), dp(6f), dp(EDGE), dp(6f))
        setPadding(dp(2 * EDGE), dp(6f), dp(2 * EDGE), dp(6f))
        onTap(press)
    }

    private fun paragraph(words: String, size: Float, tone: PanelTone, bold: Boolean = false) = text(size, tone, bold).apply {
        text = words
        setPadding(dp(EDGE), dp(4f), dp(EDGE), dp(4f))
        layoutParams = LinearLayout.LayoutParams(MATCH, WRAP)
    }

    private fun column() = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }

    private fun text(size: Float, tone: PanelTone = PanelTone.TEXT, bold: Boolean = false) = TextView(context).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
        setTextColor(color(tone))
        typeface = if (bold) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        includeFontPadding = false
    }

    private fun words(phrase: Phrase): String = DraftWords.of(context, phrase)

    private fun words(text: PanelText): String = DraftWords.of(context, text)

    private fun color(tone: PanelTone): Int = color(
        when (tone) {
            PanelTone.TEXT -> R.color.panel_text
            PanelTone.MUTED -> R.color.panel_text_dim
            PanelTone.ACCENT -> R.color.dark_primary
            PanelTone.OPPONENT -> R.color.dark_err
            PanelTone.FINAL_BAN -> R.color.mustard
            PanelTone.GOOD -> R.color.dark_ok
            PanelTone.WARNING -> R.color.mustard
            PanelTone.BAD -> R.color.dark_err
        },
    )

    private fun color(id: Int): Int = ContextCompat.getColor(context, id)

    private fun dp(value: Float): Int = Ui.dp(context, value)

    private fun sp(value: Float): Float = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, value, resources.displayMetrics)

    private fun shape(kind: Int, corner: Float) = GradientDrawable().apply {
        shape = kind
        cornerRadius = dp(corner).toFloat()
        setColor(color(R.color.panel_bg))
        setStroke(dp(1f), ColorUtils.blendARGB(color(R.color.panel_bg), color(R.color.panel_stroke), EDGE_LINE))
    }

    private fun chosenFrame() = GradientDrawable().apply {
        cornerRadius = dp(8f).toFloat()
        setColor(color(R.color.panel_tile))
        setStroke(dp(1f), color(R.color.panel_stroke))
    }

    private fun circle() = GradientDrawable().apply {
        shape = GradientDrawable.OVAL
        setColor(color(R.color.panel_on_btn))
    }

    private fun ripple(content: Drawable?, mask: Drawable? = null) = RippleDrawable(
        ColorStateList.valueOf(ColorUtils.setAlphaComponent(color(R.color.panel_on_btn), RIPPLE_ALPHA)), content,
        mask ?: GradientDrawable().takeIf { content == null }?.apply { setColor(color(R.color.panel_on_btn)) },
    )

    private fun View.onTap(action: () -> Unit) = setOnClickListener {
        it.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
        action()
    }

    private companion object {
        const val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
        const val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT
        const val UNREAD_MARK = "?"
        const val SMALL = 11f
        const val MIDDLE = 12f
        const val LARGE = 13f
        const val CLOSE_MARK = 15f
        const val TOUCH = 48f
        const val EDGE = 8f
        const val CHOICE_GAP = 4f
        const val CELL_FACE = 42f
        const val ROW_FACE = 32f
        const val NARROW_LEFT = 38f
        const val NAME_FACE = 24f
        const val LINE_FACE = 36f
        const val LINE_GAP = 6f
        const val LINE_STRIP = 4f
        const val LINE_TOP = 14f
        const val LINE_CORNER = 10f
        const val CARD_CORNER = 14f
        const val NARROW_CARD = 220f
        const val EDGE_LINE = 0.4f
        const val RIPPLE_ALPHA = 0x40
    }
}
