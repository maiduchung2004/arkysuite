package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.os.LocaleList
import android.text.InputType
import android.text.Layout
import android.text.StaticLayout
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityNodeInfo.CHECKED_STATE_FALSE
import android.view.accessibility.AccessibilityNodeInfo.CHECKED_STATE_TRUE
import android.view.inputmethod.EditorInfo
import android.widget.BaseAdapter
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.GridView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.os.bundleOf
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat
import androidx.core.widget.doAfterTextChanged
import com.google.android.material.button.MaterialButton
import com.google.android.material.checkbox.MaterialCheckBox
import io.github.maiduchung2004.arkysuite.core.draft.HeroInfo
import io.github.maiduchung2004.arkysuite.core.draft.OwnedHeroes
import java.util.Locale

internal class DraftHeroesPage(private val a: AppCompatActivity) {
    private var typed = ""
    private var firstShown = 0
    private var grid: HeroGrid? = null

    init {
        a.savedStateRegistry.consumeRestoredStateForKey(STATE)?.let {
            typed = it.getString(STATE_TYPED).orEmpty()
            firstShown = it.getInt(STATE_FIRST)
        }
        a.savedStateRegistry.registerSavedStateProvider(STATE) {
            rememberPlace()
            bundleOf(STATE_TYPED to typed, STATE_FIRST to firstShown)
        }
    }

    private fun rememberPlace() {
        grid?.takeIf { it.count > 0 }?.let { firstShown = it.firstVisiblePosition }
    }

    fun newView(): View {
        val page = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        val loading = Ui.body(a, a.getString(R.string.msg_starting))
        page.addView(loading, Ui.matchWrap())
        page.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = Unit
            override fun onViewDetachedFromWindow(v: View) {
                rememberPlace()
                grid = null
            }
        })
        DraftData.whenLoaded(a) { data ->
            page.removeView(loading)
            if (data != null) fill(page, OwnedHeroes(data.assets.heroes))
        }
        return page
    }

    private fun fill(page: LinearLayout, heroes: OwnedHeroes) {
        val search = searchField()
        val count = Ui.note(a, "")
        val tick = tickButton()
        val untick = tickButton()
        val empty = Ui.body(a, a.getString(R.string.draft_no_such_hero)).apply { setTextColor(Ui.color(a, R.color.arky_muted)) }
        val heroesGrid = HeroGrid(a)
        val adapter = HeroAdapter(heroesGrid)
        var shown = heroes.shown(typed)

        fun owned(): Set<String> = heroes.listed(DraftPrefs.load(a).owned)

        fun refresh() {
            val owned = owned()
            count.text = if (owned.isEmpty()) a.getString(R.string.draft_owned_none)
            else a.getString(R.string.draft_owned_count, owned.size.toString(), heroes.total.toString())
            val searching = OwnedHeroes.isSearching(typed)
            tick.setText(if (searching) R.string.draft_tick_shown else R.string.draft_tick_all)
            untick.setText(if (searching) R.string.draft_untick_shown else R.string.draft_untick_all)
            enable(tick, shown.any { it.code !in owned })
            enable(untick, shown.any { it.code in owned })
            empty.visibility = if (shown.isEmpty()) View.VISIBLE else View.GONE
            adapter.show(shown, owned, DraftHeroPictures.available())
        }

        search.doAfterTextChanged {
            typed = it?.toString().orEmpty()
            shown = heroes.shown(typed)
            refresh()
            heroesGrid.setSelection(0)
        }
        tick.setOnClickListener { DraftPrefs.chooseHeroes(a, OwnedHeroes.tick(owned(), shown, true)) }
        untick.setOnClickListener { DraftPrefs.chooseHeroes(a, OwnedHeroes.tick(owned(), shown, false)) }
        heroesGrid.setOnItemClickListener { _, _, position, _ ->
            DraftPrefs.chooseHeroes(a, OwnedHeroes.toggle(owned(), adapter.getItem(position).code))
        }
        heroesGrid.adapter = adapter
        page.addView(search, Ui.matchWrap())
        page.addView(count, Ui.matchWrap(Ui.dp(a, 4f)))
        page.addView(Ui.row(a).apply {
            addView(tick, Ui.weight().apply { marginEnd = Ui.dp(a, 8f) })
            addView(untick, Ui.weight())
        }, Ui.matchWrap())
        page.addView(empty, Ui.matchWrap(Ui.dp(a, 8f)))
        page.addView(heroesGrid, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f).apply { topMargin = Ui.dp(a, 8f) })
        refresh()
        heroesGrid.setSelection(firstShown)
        grid = heroesGrid
        heroesGrid.whileShown(a, ::refresh)
    }

    private fun searchField() = EditText(a).apply {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
        typeface = Typeface.DEFAULT
        imeHintLocales = LocaleList(Locale.ENGLISH)
        importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        imeOptions = EditorInfo.IME_ACTION_SEARCH or EditorInfo.IME_FLAG_NO_EXTRACT_UI
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        setHintTextColor(Ui.hintColor(a))
        hint = a.getString(R.string.draft_search)
        background = Ui.FieldBox(a, Ui.FIELD_INSET_DP)
        minHeight = Ui.dp(a, 48f)
        maxLines = 1
        setPadding(Ui.dp(a, 12f), 0, Ui.dp(a, 12f), 0)
        compoundDrawablePadding = Ui.dp(a, 8f)
        val icon = AppCompatResources.getDrawable(a, R.drawable.ic_search)?.mutate()?.apply { setTint(Ui.color(a, R.color.arky_muted)) }
        setCompoundDrawablesRelativeWithIntrinsicBounds(icon, null, null, null)
        setText(typed)
        setSelection(length())
    }

    private fun tickButton(): MaterialButton = Ui.button(a, "", outlined = true) {}.apply {
        minHeight = Ui.dp(a, 48f)
        val side = Ui.dp(a, 8f)
        setPaddingRelative(side, paddingTop, side, paddingBottom)
    }

    private fun enable(button: MaterialButton, on: Boolean) {
        button.isEnabled = on
        Ui.dim(on, button)
    }

    private companion object {
        const val STATE = "draft_heroes_page"
        const val STATE_TYPED = "typed"
        const val STATE_FIRST = "first"
    }
}

private class HeroGrid(ctx: Context) : GridView(ctx) {
    init {
        numColumns = AUTO_FIT
        columnWidth = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, COLUMN_SP, resources.displayMetrics).toInt()
        stretchMode = STRETCH_COLUMN_WIDTH
        horizontalSpacing = Ui.dp(ctx, GAP_DP)
        verticalSpacing = Ui.dp(ctx, GAP_DP)
        isNestedScrollingEnabled = true
        isDrawSelectorOnTop = true
        clipToPadding = false
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val leastHeight = Ui.dp(context, LEAST_HEIGHT_DP)
        val height = if (MeasureSpec.getMode(heightMeasureSpec) == MeasureSpec.UNSPECIFIED) {
            MeasureSpec.makeMeasureSpec(leastHeight, MeasureSpec.EXACTLY)
        } else heightMeasureSpec
        super.onMeasure(widthMeasureSpec, height)
    }

    private companion object {
        const val COLUMN_SP = 88f
        const val GAP_DP = 8f
        const val LEAST_HEIGHT_DP = 240f
    }
}

private class HeroAdapter(private val grid: GridView) : BaseAdapter() {
    private var heroes: List<HeroInfo> = emptyList()
    private var owned: Set<String> = emptySet()
    private var pictures: Set<String> = emptySet()
    private val linesOfName = HashMap<String, Int>()
    private var measuredWidth = 0

    fun show(heroes: List<HeroInfo>, owned: Set<String>, pictures: Set<String>) {
        if (heroes == this.heroes && owned == this.owned && pictures == this.pictures) return
        this.heroes = heroes
        this.owned = owned
        this.pictures = pictures
        notifyDataSetChanged()
    }

    override fun getCount(): Int = heroes.size
    override fun getItem(position: Int): HeroInfo = heroes[position]
    override fun getItemId(position: Int): Long = position.toLong()

    override fun getView(position: Int, old: View?, parent: ViewGroup): View {
        val cell = old as? HeroCellView ?: HeroCellView(parent.context)
        val hero = heroes[position]
        cell.show(hero, hero.code in owned, hero.code in pictures, linesOfRow(cell, position))
        return cell
    }

    private fun linesOfRow(cell: HeroCellView, position: Int): Int {
        val columns = grid.numColumns.coerceAtLeast(1)
        val width = (grid.columnWidth - cell.sidePadding).coerceAtLeast(1)
        if (width != measuredWidth) {
            linesOfName.clear()
            measuredWidth = width
        }
        val first = position / columns * columns
        return (first until minOf(first + columns, heroes.size)).maxOf { i ->
            linesOfName.getOrPut(heroes[i].name) { cell.linesOf(heroes[i].name, width) }
        }
    }
}

private class HeroCellView(ctx: Context) : LinearLayout(ctx) {
    private val shape = GradientDrawable().apply { cornerRadius = Ui.dp(ctx, 8f).toFloat() }
    private val picture = ImageView(ctx)
    private val mark = MaterialCheckBox(ctx).apply {
        isClickable = false
        isFocusable = false
        background = InsetDrawable(GradientDrawable().apply {
            cornerRadius = Ui.dp(ctx, 3f).toFloat()
            setColor(Ui.color(ctx, R.color.arky_card))
        }, Ui.dp(ctx, 7f))
        minWidth = 0
        minimumWidth = 0
        minHeight = 0
        minimumHeight = 0
        setPadding(0, 0, 0, 0)
    }
    @SuppressLint("WrongConstant")
    private val name = TextView(ctx).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        setTextColor(Ui.color(ctx, R.color.arky_fg))
        gravity = Gravity.CENTER_HORIZONTAL
        breakStrategy = Layout.BREAK_STRATEGY_SIMPLE
        hyphenationFrequency = Layout.HYPHENATION_FREQUENCY_NONE
    }
    private val select = Ui.tones(ctx).select
    private val plain = Ui.color(ctx, R.color.arky_card)
    private val selectLine = Ui.color(ctx, R.color.arky_primary)
    private val plainLine = Ui.tones(ctx).cardLine
    private var ticked = false

    val sidePadding: Int get() = paddingLeft + paddingRight

    init {
        orientation = VERTICAL
        val pad = Ui.dp(ctx, 4f)
        setPadding(pad, pad, pad, Ui.dp(ctx, 8f))
        minimumHeight = Ui.dp(ctx, 48f)
        background = shape
        val top = FrameLayout(ctx)
        val side = Ui.dp(ctx, 56f)
        top.addView(picture, FrameLayout.LayoutParams(side, side, Gravity.CENTER_HORIZONTAL).apply { topMargin = pad })
        val box = Ui.dp(ctx, 32f)
        top.addView(mark, FrameLayout.LayoutParams(box, box, Gravity.TOP or Gravity.END))
        addView(top, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        addView(name, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = pad })
        for (part in listOf(top, name)) part.importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
    }

    fun show(hero: HeroInfo, isOwned: Boolean, hasPicture: Boolean, lines: Int) {
        ticked = isOwned
        contentDescription = hero.name
        name.text = hero.name
        name.setLines(lines)
        mark.isChecked = isOwned
        mark.jumpDrawablesToCurrentState()
        shape.setColor(if (isOwned) select else plain)
        shape.setStroke(Ui.dp(context, 1f), if (isOwned) selectLine else plainLine)
        picture.visibility = if (hasPicture) VISIBLE else GONE
        if (hasPicture) DraftHeroPictures.showRound(picture, hero.code)
    }

    @SuppressLint("WrongConstant")
    fun linesOf(text: String, width: Int): Int = StaticLayout.Builder.obtain(text, 0, text.length, name.paint, width)
        .setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE)
        .setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE)
        .build().lineCount

    override fun onInitializeAccessibilityNodeInfo(info: AccessibilityNodeInfo) {
        super.onInitializeAccessibilityNodeInfo(info)
        info.className = CheckBox::class.java.name
        AccessibilityNodeInfoCompat.wrap(info).apply {
            isCheckable = true
            setChecked(if (ticked) CHECKED_STATE_TRUE else CHECKED_STATE_FALSE)
        }
    }
}
