package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.RippleDrawable
import android.os.LocaleList
import android.text.InputType
import android.text.Layout
import android.text.StaticLayout
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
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
import android.widget.PopupWindow
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.os.bundleOf
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat
import androidx.core.widget.doAfterTextChanged
import com.google.android.material.button.MaterialButton
import io.github.maiduchung2004.arkysuite.core.draft.HeroElement
import io.github.maiduchung2004.arkysuite.core.draft.HeroFilter
import io.github.maiduchung2004.arkysuite.core.draft.HeroInfo
import io.github.maiduchung2004.arkysuite.core.draft.HeroRole
import io.github.maiduchung2004.arkysuite.core.draft.OwnedHeroes
import java.util.Locale

internal class DraftHeroesPage(private val a: AppCompatActivity) {
    private var typed = ""
    private var firstShown = 0
    private var filter = HeroFilter()
    private var grid: HeroGrid? = null
    private var icons: Map<String, Bitmap>? = null

    init {
        a.savedStateRegistry.consumeRestoredStateForKey(STATE)?.let {
            typed = it.getString(STATE_TYPED).orEmpty()
            firstShown = it.getInt(STATE_FIRST)
            filter = HeroFilter(
                elements = it.getStringArrayList(STATE_ELEMENTS).orEmpty()
                    .mapNotNull { key -> HeroElement.entries.firstOrNull { e -> e.key == key } }.toSet(),
                roles = it.getStringArrayList(STATE_ROLES).orEmpty()
                    .mapNotNull { key -> HeroRole.entries.firstOrNull { r -> r.key == key } }.toSet(),
                stars = it.getIntegerArrayList(STATE_STARS).orEmpty().filter { s -> s in HeroFilter.STARS }.toSet(),
            )
        }
        a.savedStateRegistry.registerSavedStateProvider(STATE) {
            rememberPlace()
            bundleOf(
                STATE_TYPED to typed,
                STATE_FIRST to firstShown,
                STATE_ELEMENTS to ArrayList(filter.elements.map { it.key }),
                STATE_ROLES to ArrayList(filter.roles.map { it.key }),
                STATE_STARS to ArrayList(filter.stars),
            )
        }
    }

    private fun rememberPlace() {
        grid?.takeIf { it.count > 0 }?.let { firstShown = it.firstVisiblePosition }
    }

    fun newView(): View {
        val page = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        val loading = Ui.body(a, a.getString(R.string.msg_starting))
        page.addView(loading, Ui.matchWrap())
        var left = false
        page.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = Unit
            override fun onViewDetachedFromWindow(v: View) {
                left = true
                rememberPlace()
                grid = null
            }
        })
        DraftData.whenLoaded(a) { data ->
            if (data == null) {
                page.removeView(loading)
                return@whenLoaded
            }
            fun show(icons: Map<String, Bitmap>) {
                page.removeView(loading)
                fill(page, OwnedHeroes(data.assets.heroes), icons)
            }
            icons?.let { return@whenLoaded show(it) }
            Thread({
                val decoded = DraftBitmaps.icons()
                a.runOnUiThread {
                    icons = decoded
                    if (!a.isFinishing && !a.isDestroyed && !left) show(decoded)
                }
            }, "arkysuite-filter-icons").apply { isDaemon = true }.start()
        }
        return page
    }

    private fun fill(page: LinearLayout, heroes: OwnedHeroes, icons: Map<String, Bitmap>) {
        val search = searchField()
        val count = Ui.note(a, "")
        val tick = tickButton()
        val untick = tickButton()
        val empty = Ui.body(a, a.getString(R.string.draft_no_such_hero)).apply { setTextColor(Ui.color(a, R.color.arky_muted)) }
        val heroesGrid = HeroGrid(a)
        val adapter = HeroAdapter(heroesGrid)
        var shown = heroes.shown(typed, filter)
        var filterPopup: PopupWindow? = null
        var filterPanel: HeroFilterPanel? = null
        lateinit var filterBtn: FilterButton

        fun owned(): Set<String> = heroes.listed(DraftPrefs.load(a).owned)

        fun refresh() {
            val owned = owned()
            count.text = if (owned.isEmpty()) a.getString(R.string.draft_owned_none)
            else a.getString(R.string.draft_owned_count, owned.size.toString(), heroes.total.toString())
            val searching = OwnedHeroes.isSearching(typed, filter)
            tick.setText(if (searching) R.string.draft_tick_shown else R.string.draft_tick_all)
            untick.setText(if (searching) R.string.draft_untick_shown else R.string.draft_untick_all)
            enable(tick, shown.any { it.code !in owned })
            enable(untick, shown.any { it.code in owned })
            empty.visibility = if (shown.isEmpty()) View.VISIBLE else View.GONE
            filterBtn.show(filter.count)
            filterPanel?.show(filter)
            adapter.show(shown, owned, DraftHeroPictures.available())
        }

        filterBtn = FilterButton(a) {
            if (filterPopup?.isShowing == true) {
                filterPopup?.dismiss()
            } else {
                val panel = HeroFilterPanel(a, icons) { update ->
                    filter = update(filter)
                    shown = heroes.shown(typed, filter)
                    refresh()
                    heroesGrid.setSelection(0)
                }.apply { show(filter) }
                filterPanel = panel
                filterPopup = MenuPopup.panel(filterBtn, panel) {
                    filterPopup = null
                    filterPanel = null
                }
            }
        }
        search.doAfterTextChanged {
            typed = it?.toString().orEmpty()
            shown = heroes.shown(typed, filter)
            refresh()
            heroesGrid.setSelection(0)
        }
        tick.setOnClickListener { DraftPrefs.chooseHeroes(a, OwnedHeroes.tick(owned(), shown, true)) }
        untick.setOnClickListener { DraftPrefs.chooseHeroes(a, OwnedHeroes.tick(owned(), shown, false)) }
        heroesGrid.setOnItemClickListener { _, _, position, _ ->
            DraftPrefs.chooseHeroes(a, OwnedHeroes.toggle(owned(), adapter.getItem(position).code))
        }
        heroesGrid.adapter = adapter
        page.addView(Ui.row(a).apply {
            addView(search, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginEnd = Ui.dp(a, 8f) })
            addView(filterBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }, Ui.matchWrap())
        page.addView(count, Ui.matchWrap(Ui.dp(a, 4f)))
        page.addView(Ui.row(a).apply {
            addView(tick, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f).apply { marginEnd = Ui.dp(a, 8f) })
            addView(untick, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f))
        }, Ui.matchWrap(Ui.dp(a, 2f)))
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
        const val STATE_ELEMENTS = "elements"
        const val STATE_ROLES = "roles"
        const val STATE_STARS = "stars"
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
    private val picture = ImageView(ctx)
    private val disc = GradientDrawable().apply { shape = GradientDrawable.OVAL }
    private val initial = TextView(ctx).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
        typeface = Ui.medium
        gravity = Gravity.CENTER
        includeFontPadding = false
        background = disc
    }
    @SuppressLint("WrongConstant")
    private val name = TextView(ctx).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        gravity = Gravity.CENTER_HORIZONTAL
        breakStrategy = Layout.BREAK_STRATEGY_SIMPLE
        hyphenationFrequency = Layout.HYPHENATION_FREQUENCY_NONE
    }
    private val fg = Ui.color(ctx, R.color.arky_fg)
    private val muted = Ui.color(ctx, R.color.arky_muted)
    private val primary = Ui.color(ctx, R.color.arky_primary)
    private val onPrimary = Ui.color(ctx, R.color.arky_on_primary)
    private val field = Ui.color(ctx, R.color.arky_field)
    private val outlineWidth = Ui.dp(ctx, 1f)
    private var ticked = false

    val sidePadding: Int get() = paddingLeft + paddingRight

    init {
        orientation = VERTICAL
        val pad = Ui.dp(ctx, 4f)
        setPadding(pad, pad, pad, Ui.dp(ctx, 8f))
        minimumHeight = Ui.dp(ctx, 48f)
        val top = FrameLayout(ctx)
        val side = Ui.dp(ctx, 56f)
        top.addView(picture, FrameLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        top.addView(initial, FrameLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        addView(top, LayoutParams(side, side).apply {
            gravity = Gravity.CENTER_HORIZONTAL
            topMargin = pad
        })
        addView(name, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = pad })
        for (part in listOf(top, name)) part.importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
    }

    fun show(hero: HeroInfo, isOwned: Boolean, hasPicture: Boolean, lines: Int) {
        ticked = isOwned
        contentDescription = hero.name
        name.text = hero.name
        name.setLines(lines)
        name.setTextColor(if (isOwned) fg else muted)
        if (hasPicture) {
            picture.visibility = VISIBLE
            initial.visibility = GONE
            picture.colorFilter = if (isOwned) null else DIM_PICTURE
            DraftHeroPictures.showRound(picture, hero.code)
        } else {
            picture.visibility = GONE
            initial.visibility = VISIBLE
            initial.text = hero.name.firstOrNull()?.uppercaseChar()?.toString().orEmpty()
            if (isOwned) {
                disc.setColor(primary)
                disc.setStroke(0, Color.TRANSPARENT)
                initial.setTextColor(onPrimary)
            } else {
                disc.setColor(Color.TRANSPARENT)
                disc.setStroke(outlineWidth, field)
                initial.setTextColor(muted)
            }
        }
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

    private companion object {
        // Matches PC Pictures.icon(dim=True): r=g=b=0.55*(r+g+b)/3, alpha*0.6.
        val DIM_PICTURE = ColorMatrixColorFilter(
            ColorMatrix(
                floatArrayOf(
                    0.55f / 3f, 0.55f / 3f, 0.55f / 3f, 0f, 0f,
                    0.55f / 3f, 0.55f / 3f, 0.55f / 3f, 0f, 0f,
                    0.55f / 3f, 0.55f / 3f, 0.55f / 3f, 0f, 0f,
                    0f, 0f, 0f, 0.6f, 0f,
                ),
            ),
        )
    }
}

private fun rippleHighlight(ctx: Context): Int {
    val tv = TypedValue()
    return if (ctx.theme.resolveAttribute(android.R.attr.colorControlHighlight, tv, true)) {
        if (tv.resourceId != 0) Ui.color(ctx, tv.resourceId) else tv.data
    } else Ui.tones(ctx).select
}

private class FilterButton(
    ctx: Context,
    onClick: () -> Unit,
) : LinearLayout(ctx) {
    private val pill = GradientDrawable().apply { cornerRadius = Ui.corner(ctx, R.dimen.corner_control) }
    private val icon = ImageView(ctx)
    private val badge = TextView(ctx)
    private val idleFill = Ui.color(ctx, R.color.arky_bg)
    private val idleLine = Ui.color(ctx, R.color.arky_field)
    private val idleInk = Ui.color(ctx, R.color.arky_muted)
    private val activeFill = Ui.tones(ctx).select
    private val activeInk = Ui.color(ctx, R.color.arky_primary)
    private val lineWidth = Ui.dp(ctx, 1f)

    init {
        orientation = HORIZONTAL
        gravity = Gravity.CENTER
        minimumWidth = Ui.dp(ctx, 48f)
        minimumHeight = Ui.dp(ctx, 48f)
        val side = Ui.dp(ctx, 12f)
        setPadding(side, 0, side, 0)
        isClickable = true
        isFocusable = true
        val insetY = Ui.dp(ctx, Ui.FIELD_INSET_DP)
        val mask = GradientDrawable().apply {
            cornerRadius = Ui.corner(ctx, R.dimen.corner_control)
            setColor(Color.WHITE)
        }
        background = RippleDrawable(
            ColorStateList.valueOf(rippleHighlight(ctx)),
            InsetDrawable(pill, 0, insetY, 0, insetY),
            InsetDrawable(mask, 0, insetY, 0, insetY),
        )
        val iconSize = Ui.dp(ctx, 20f)
        addView(icon.apply {
            setImageResource(R.drawable.ic_filter)
            scaleType = ImageView.ScaleType.FIT_CENTER
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LayoutParams(iconSize, iconSize))
        addView(badge.apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            typeface = Ui.medium
            includeFontPadding = false
            visibility = GONE
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
            marginStart = Ui.dp(ctx, 4f)
        })
        setOnClickListener {
            it.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
            onClick()
        }
        show(0)
    }

    fun show(count: Int) {
        val active = count > 0
        isSelected = active
        if (active) {
            pill.setColor(activeFill)
            pill.setStroke(lineWidth, activeInk)
            icon.setColorFilter(activeInk)
            badge.setTextColor(activeInk)
            badge.text = count.toString()
            badge.visibility = VISIBLE
            contentDescription = context.getString(R.string.draft_filter_count, count)
        } else {
            pill.setColor(idleFill)
            pill.setStroke(lineWidth, idleLine)
            icon.setColorFilter(idleInk)
            badge.visibility = GONE
            contentDescription = context.getString(R.string.draft_filter)
        }
    }
}

private class HeroFilterPanel(
    ctx: Context,
    icons: Map<String, Bitmap>,
    onToggle: ((HeroFilter) -> HeroFilter) -> Unit,
) : LinearLayout(ctx) {
    private val allElementChip: FilterChip
    private val allRoleChip: FilterChip
    private val allStarChip: FilterChip
    private val elementChips: Map<HeroElement, FilterChip>
    private val roleChips: Map<HeroRole, FilterChip>
    private val starChips: Map<Int, FilterChip>

    init {
        orientation = VERTICAL
        val side = Ui.dp(ctx, 12f)
        val vert = Ui.dp(ctx, 4f)
        setPadding(side, vert, side, vert)
        val invertRoles = !Ui.isDark(ctx)

        allElementChip = allChip(ctx) { onToggle { it.clearElements() } }
        elementChips = HeroElement.entries.associateWith { element ->
            iconChip(ctx, icons[element.key], element.label, invert = false) { onToggle { it.toggle(element) } }
        }
        allRoleChip = allChip(ctx) { onToggle { it.clearRoles() } }
        roleChips = HeroRole.entries.associateWith { role ->
            iconChip(ctx, icons[role.key], role.label, invert = invertRoles) { onToggle { it.toggle(role) } }
        }
        allStarChip = allChip(ctx) { onToggle { it.clearStars() } }
        starChips = HeroFilter.STARS.associateWith { star ->
            starChip(ctx, star) { onToggle { it.toggle(star) } }
        }

        addGroup(ctx, R.string.draft_filter_element, allElementChip, elementChips.values, topGap = false)
        addGroup(ctx, R.string.draft_filter_class, allRoleChip, roleChips.values, topGap = true)
        addGroup(ctx, R.string.draft_filter_grade, allStarChip, starChips.values, topGap = true)
    }

    fun show(filter: HeroFilter) {
        allElementChip.show(chosen = filter.elements.isEmpty(), dim = filter.elements.isNotEmpty())
        for ((element, chip) in elementChips) {
            val chosen = element in filter.elements
            chip.show(chosen, dim = filter.elements.isNotEmpty() && !chosen)
        }
        allRoleChip.show(chosen = filter.roles.isEmpty(), dim = filter.roles.isNotEmpty())
        for ((role, chip) in roleChips) {
            val chosen = role in filter.roles
            chip.show(chosen, dim = filter.roles.isNotEmpty() && !chosen)
        }
        allStarChip.show(chosen = filter.stars.isEmpty(), dim = filter.stars.isNotEmpty())
        for ((star, chip) in starChips) {
            val chosen = star in filter.stars
            chip.show(chosen, dim = filter.stars.isNotEmpty() && !chosen)
        }
    }

    private fun addGroup(ctx: Context, headingRes: Int, all: FilterChip, chips: Collection<FilterChip>, topGap: Boolean) {
        addView(TextView(ctx).apply {
            setText(headingRes)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            typeface = Ui.medium
            setTextColor(Ui.color(ctx, R.color.arky_muted))
            setPadding(Ui.dp(ctx, 4f), 0, 0, Ui.dp(ctx, 2f))
        }, Ui.matchWrap(if (topGap) Ui.dp(ctx, 8f) else 0))
        addView(ChipFlow(ctx).apply {
            addView(all, LayoutParams(LayoutParams.WRAP_CONTENT, Ui.dp(ctx, 48f)))
            for (chip in chips) addView(chip, LayoutParams(LayoutParams.WRAP_CONTENT, Ui.dp(ctx, 48f)))
        }, Ui.matchWrap())
    }

    private fun allChip(ctx: Context, press: () -> Unit): FilterChip {
        val label = ctx.getString(R.string.draft_filter_all)
        val text = TextView(ctx).apply {
            this.text = label
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            typeface = Ui.medium
            includeFontPadding = false
            val sidePad = Ui.dp(ctx, 10f)
            setPadding(sidePad, 0, sidePad, 0)
        }
        return FilterChip(ctx, label, text, FrameLayout.LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT, Gravity.CENTER), press) { dim ->
            text.setTextColor(Ui.color(ctx, if (dim) R.color.arky_muted else R.color.arky_fg))
        }
    }

    private fun iconChip(ctx: Context, bitmap: Bitmap?, label: String, invert: Boolean, press: () -> Unit): FilterChip {
        val icon = ImageView(ctx).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            setImageBitmap(bitmap)
            if (invert) colorFilter = INVERT_RGB
        }
        val iconSize = Ui.dp(ctx, 24f)
        return FilterChip(ctx, label, icon, FrameLayout.LayoutParams(iconSize, iconSize, Gravity.CENTER), press) { dim ->
            icon.imageAlpha = if (dim) DIM_ALPHA else 255
        }
    }

    private fun starChip(ctx: Context, star: Int, press: () -> Unit): FilterChip {
        val digit = TextView(ctx)
        val picture = ImageView(ctx)
        val content = LinearLayout(ctx).apply {
            orientation = HORIZONTAL
            gravity = Gravity.CENTER
            val sidePad = Ui.dp(ctx, 10f)
            setPadding(sidePad, 0, sidePad, 0)
            addView(digit.apply {
                text = star.toString()
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                typeface = Ui.medium
                includeFontPadding = false
            })
            val starSize = Ui.dp(ctx, 16f)
            addView(picture.apply {
                setImageResource(R.drawable.ic_star)
                setColorFilter(Ui.color(ctx, R.color.warn_amber))
                scaleType = ImageView.ScaleType.FIT_CENTER
            }, LayoutParams(starSize, starSize).apply { marginStart = Ui.dp(ctx, 2f) })
        }
        val label = ctx.getString(R.string.draft_tip_stars, star.toString())
        return FilterChip(ctx, label, content, FrameLayout.LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT, Gravity.CENTER), press) { dim ->
            digit.setTextColor(Ui.color(ctx, if (dim) R.color.arky_muted else R.color.arky_fg))
            picture.imageAlpha = if (dim) DIM_ALPHA else 255
        }
    }

    private class ChipFlow(ctx: Context) : ViewGroup(ctx) {
        override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
            val maxWidth = if (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) Int.MAX_VALUE
            else (MeasureSpec.getSize(widthMeasureSpec) - paddingLeft - paddingRight).coerceAtLeast(0)
            val childWidthSpec = if (maxWidth == Int.MAX_VALUE) MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
            else MeasureSpec.makeMeasureSpec(maxWidth, MeasureSpec.AT_MOST)
            val childHeightSpec = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
            var x = 0
            var y = 0
            var rowHeight = 0
            var usedWidth = 0
            for (i in 0 until childCount) {
                val child = getChildAt(i)
                if (child.visibility == GONE) continue
                child.measure(childWidthSpec, childHeightSpec)
                val w = child.measuredWidth
                val h = child.measuredHeight
                if (x > 0 && x + w > maxWidth) {
                    y += rowHeight
                    x = 0
                    rowHeight = 0
                }
                x += w
                usedWidth = maxOf(usedWidth, x)
                rowHeight = maxOf(rowHeight, h)
            }
            setMeasuredDimension(
                resolveSize(usedWidth + paddingLeft + paddingRight, widthMeasureSpec),
                resolveSize(y + rowHeight + paddingTop + paddingBottom, heightMeasureSpec),
            )
        }

        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
            val maxWidth = (r - l) - paddingLeft - paddingRight
            var x = 0
            var y = paddingTop
            var rowHeight = 0
            for (i in 0 until childCount) {
                val child = getChildAt(i)
                if (child.visibility == GONE) continue
                val w = child.measuredWidth
                val h = child.measuredHeight
                if (x > 0 && x + w > maxWidth) {
                    y += rowHeight
                    x = 0
                    rowHeight = 0
                }
                child.layout(paddingLeft + x, y, paddingLeft + x + w, y + h)
                x += w
                rowHeight = maxOf(rowHeight, h)
            }
        }
    }

    private class FilterChip(
        ctx: Context,
        label: String,
        content: View,
        contentParams: FrameLayout.LayoutParams,
        press: () -> Unit,
        private val applyDim: (Boolean) -> Unit,
    ) : FrameLayout(ctx) {
        private val tile = GradientDrawable().apply { cornerRadius = Ui.corner(ctx, R.dimen.corner_control) }
        private val selectFill = Ui.tones(ctx).select
        private val selectLine = Ui.color(ctx, R.color.arky_primary)
        private val lineWidth = Ui.dp(ctx, 1f)

        init {
            minimumWidth = Ui.dp(ctx, 48f)
            minimumHeight = Ui.dp(ctx, 48f)
            contentDescription = label
            isClickable = true
            isFocusable = true
            val inset = Ui.dp(ctx, 4f)
            val mask = GradientDrawable().apply {
                cornerRadius = Ui.corner(ctx, R.dimen.corner_control)
                setColor(Color.WHITE)
            }
            background = RippleDrawable(ColorStateList.valueOf(rippleHighlight(ctx)), InsetDrawable(tile, inset), InsetDrawable(mask, inset))
            content.importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            addView(content, contentParams)
            setOnClickListener {
                it.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
                press()
            }
        }

        fun show(chosen: Boolean, dim: Boolean) {
            isSelected = chosen
            if (chosen) {
                tile.setColor(selectFill)
                tile.setStroke(lineWidth, selectLine)
            } else {
                tile.setColor(Color.TRANSPARENT)
                tile.setStroke(0, Color.TRANSPARENT)
            }
            applyDim(dim)
        }
    }

    private companion object {
        const val DIM_ALPHA = 110

        val INVERT_RGB = ColorMatrixColorFilter(
            ColorMatrix(
                floatArrayOf(
                    -1f, 0f, 0f, 0f, 255f,
                    0f, -1f, 0f, 0f, 255f,
                    0f, 0f, -1f, 0f, 255f,
                    0f, 0f, 0f, 1f, 0f,
                ),
            ),
        )
    }
}
