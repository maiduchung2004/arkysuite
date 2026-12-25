package io.github.maiduchung2004.arkysuite

import android.content.Intent
import android.content.SharedPreferences
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.lifecycle.Lifecycle
import com.google.android.material.button.MaterialButton
import io.github.maiduchung2004.arkysuite.core.draft.ChoiceView
import io.github.maiduchung2004.arkysuite.core.draft.DraftAssets
import io.github.maiduchung2004.arkysuite.core.draft.DraftInfo
import io.github.maiduchung2004.arkysuite.core.draft.DraftSettings
import io.github.maiduchung2004.arkysuite.core.draft.DraftStartAnswer
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureCard
import io.github.maiduchung2004.arkysuite.core.draft.MatchChoices
import io.github.maiduchung2004.arkysuite.core.draft.MatchDataEnd
import io.github.maiduchung2004.arkysuite.core.draft.RowView
import io.github.maiduchung2004.arkysuite.core.draft.SuggestionsPage
import io.github.maiduchung2004.arkysuite.core.text.NumFmt
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

class DraftPages(
    private val a: AppCompatActivity,
    private val column: LinearLayout,
    private val otherToolRuns: () -> Boolean,
    private val openPanel: () -> Unit,
) {
    private val heroesPage = DraftHeroesPage(a)
    private var startAfterCheck = false
    private var shownData: DraftData.Loaded? = null

    fun addDraftTab() {
        startAfterCheck = false
        column.addView(Ui.note(a, a.getString(R.string.draft_hint)), Ui.matchWrap(Ui.dp(a, 4f)))
        val match = MatchCard()
        val preBans = PreBanCard()
        val pictures = DraftPicturesCard(a)
        val data = DataCard()
        fun showData() = DraftData.whenLoaded(a) { loaded ->
            shownData = loaded
            match.show(loaded?.assets)
            preBans.show(loaded?.beforeDraft)
            data.show(loaded?.assets?.info)
        }
        val panelIsOpen = Ui.note(a, a.getString(R.string.overlay_running)).apply { setTextColor(Ui.color(a, R.color.ok_green)) }
        listOf(match.view, preBans.view, pictures.view, data.view).forEach { column.addView(it, Ui.matchWrap(Ui.dp(a, 8f))) }
        column.addView(Ui.button(a, a.getString(R.string.btn_start_overlay)) { start() }.apply {
            minHeight = Ui.dp(a, 52f)
            textSize = 16f
        }, Ui.matchWrap(Ui.dp(a, 8f)))
        column.addView(panelIsOpen, Ui.matchWrap())
        pictures.view.whileShown(a) {
            match.refresh()
            pictures.refresh()
            preBans.refreshPictures()
            data.refresh()
            if (DraftData.loaded !== shownData) showData()
            panelIsOpen.visibility = if (OverlayService.panelAttached && !OverlayService.closing) View.VISIBLE else View.GONE
            continueStart()
        }
        DraftPictureStore.check(a)
        showData()
    }

    fun addHeroesTab() {
        val view = heroesPage.newView()
        column.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        DraftPictureStore.check(a)
    }

    fun start() {
        when (DraftStart.check(a, otherToolRuns())) {
            DraftStartAnswer.OTHER_TOOL_RUNS -> toast(a.getString(R.string.msg_tool_busy))
            DraftStartAnswer.ONBOARDING -> a.startActivity(Intent(a, OnboardingActivity::class.java))
            DraftStartAnswer.CHECKING_PICTURES -> {
                startAfterCheck = true
                toast(a.getString(R.string.draft_loading))
                DraftPictureStore.check(a)
            }
            DraftStartAnswer.DOWNLOADING_PICTURES -> HeroPictureCard.of(DraftPictureStore.work).progress?.let { toast(heroPictureText(a, it)) }
            DraftStartAnswer.PICTURES_LIMITED -> explain(R.string.draft_pics_limited)
            DraftStartAnswer.PICTURES_GONE -> explain(R.string.draft_pics_gone)
            DraftStartAnswer.ASK_FOR_PICTURES -> askForHeroPictures(a)
            DraftStartAnswer.READY -> openPanel()
        }
    }

    private fun continueStart() {
        if (!startAfterCheck || DraftPictureStore.work.stock == null || !a.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return
        startAfterCheck = false
        start()
    }

    private fun toast(text: String) = Toast.makeText(a, text, Toast.LENGTH_SHORT).show()

    private fun explain(textRes: Int) {
        AlertDialog.Builder(a).setMessage(textRes).setPositiveButton(R.string.btn_ok, null).show()
    }

    private inner class MatchCard {
        private var rules: List<String> = emptyList()
        private val myGrade = ChoiceRow { DraftPrefs.chooseMyGrade(a, it) }
        private val oppGrade = ChoiceRow { DraftPrefs.chooseOpponentGrade(a, it) }
        private val rule = ChoiceRow { DraftPrefs.chooseRule(a, it) }

        val view: View = Ui.card(a).apply {
            addView(Ui.sectionRow(a, a.getString(R.string.draft_card_match)))
            listOf(myGrade, oppGrade, rule).forEach { addView(it.view, Ui.matchWrap()) }
        }

        fun show(assets: DraftAssets?) {
            rules = assets?.model?.rules.orEmpty()
            refresh()
        }

        fun refresh() {
            val choices = MatchChoices.of(DraftPrefs.load(a), rules)
            myGrade.show(choices.myGrade)
            oppGrade.show(choices.oppGrade)
            rule.show(choices.rule)
        }
    }

    private inner class ChoiceRow(private val choose: (String?) -> Unit) {
        private var shown: ChoiceView? = null
        private val label = Ui.body(a, "")
        private val button: MaterialButton = Ui.fieldButton(a, "") { openMenu() }.apply { gravity = Gravity.START or Gravity.CENTER_VERTICAL }

        val view: View = Ui.row(a).apply {
            addView(label, Ui.weight())
            addView(button, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 2f))
        }

        fun show(choice: ChoiceView) {
            if (choice == shown) return
            shown = choice
            label.text = DraftWords.of(a, choice.label)
            val value = DraftWords.of(a, choice.chosen.text)
            button.text = value
            button.contentDescription = "${label.text}: $value"
            button.isEnabled = choice.enabled
            Ui.dim(choice.enabled, button)
        }

        private fun openMenu() {
            val choice = shown ?: return
            val names = choice.options.map { DraftWords.of(a, it.text) }
            MenuPopup.choose(button, names, names.indexOf(button.text.toString())) { choose(choice.options[it].value) }
        }
    }

    private inner class PreBanCard {
        private val content = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            addView(Ui.body(a, a.getString(R.string.msg_starting)), Ui.matchWrap())
        }
        private val pictures = ArrayList<Pair<ImageView, String>>()

        val view: LinearLayout = Ui.card(a).apply {
            addView(Ui.sectionRow(a, a.getString(R.string.draft_preban_title)))
            addView(content, Ui.matchWrap())
        }

        fun show(page: SuggestionsPage?) {
            content.removeAllViews()
            pictures.clear()
            view.visibility = if (page == null) View.GONE else View.VISIBLE
            if (page == null) return
            page.lead?.let { content.addView(Ui.note(a, DraftWords.of(a, it)), Ui.matchWrap()) }
            page.rows.forEach { content.addView(heroRow(it), Ui.matchWrap()) }
            refreshPictures()
        }

        fun refreshPictures() {
            val ready = DraftHeroPictures.available()
            pictures.forEach { (view, code) ->
                view.visibility = if (code in ready) View.VISIBLE else View.GONE
                if (code in ready) DraftHeroPictures.showRound(view, code)
            }
        }

        private fun heroRow(row: RowView): View = Ui.row(a).apply {
            minimumHeight = Ui.dp(a, 48f)
            ViewCompat.setScreenReaderFocusable(this, true)
            val picture = ImageView(a).apply {
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                visibility = View.GONE
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(Ui.color(a, R.color.arky_bg))
                }
            }
            pictures.add(picture to row.hero.code)
            addView(picture, LinearLayout.LayoutParams(Ui.dp(a, 40f), Ui.dp(a, 40f)).apply { marginEnd = Ui.dp(a, 12f) })
            addView(Ui.body(a, row.hero.name), Ui.weight())
            row.below.firstOrNull()?.let { share ->
                addView(Ui.body(a, DraftWords.of(a, share.text)).apply {
                    gravity = Gravity.END
                    typeface = Ui.medium
                }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                    .apply { marginStart = Ui.dp(a, 12f) })
            }
        }
    }

    private inner class DataCard {
        private var info: DraftInfo? = null
        private val matches: TextView = Ui.body(a, a.getString(R.string.msg_starting))
            .apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        private val problem: TextView = Ui.body(a, "").apply {
            setTextColor(Ui.color(a, R.color.warn_amber))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        private val update = Ui.headingButton(a, a.getString(R.string.draft_data_update)) { updateMatchData(a) }

        val view: View = Ui.card(a).apply {
            addView(Ui.sectionRow(a, a.getString(R.string.draft_card_data)).apply {
                setPadding(0, 0, 0, 0)
                minimumHeight = Ui.dp(a, 48f)
                addView(View(a), LinearLayout.LayoutParams(0, 1, 1f))
                addView(update)
            })
            addView(matches, Ui.matchWrap())
            addView(problem, Ui.matchWrap())
            addView(Ui.note(a, a.getString(R.string.draft_data_note)), Ui.matchWrap())
        }

        fun show(shown: DraftInfo?) {
            info = shown
            view.visibility = if (shown == null) View.GONE else View.VISIBLE
            refresh()
        }

        fun refresh() {
            val info = info ?: return
            val end = DraftData.problem
            problem.visibility = if (end == null) View.GONE else View.VISIBLE
            if (end != null) problem.text = matchDataText(a, end)
            update.isEnabled = DraftData.canUpdate
            Ui.dim(update.isEnabled, update)
            matches.text = if (DraftData.isUpdating) a.getString(R.string.draft_data_updating) else a.getString(R.string.draft_data_line, NumFmt.number(info.matches.toLong()), day(info.firstDay), day(info.lastDay))
        }

        private fun day(iso: String): String =
            LocalDate.parse(iso).format(DateTimeFormatter.ofPattern(a.getString(R.string.draft_day_pattern), Locale.ENGLISH))
    }
}

private fun updateMatchData(a: AppCompatActivity) = DraftData.update(a) { end, pictures ->
    val missing = pictures?.takeIf { end == MatchDataEnd.UPDATED && it.present.isNotEmpty() && !it.canStart }?.toDownload?.size
    val answer = if (missing == null) matchDataText(a, end) else a.getString(R.string.draft_data_updated_pics, missing)
    if (!end.isProblem) Toast.makeText(a, answer, Toast.LENGTH_LONG).show()
}

private fun matchDataText(a: AppCompatActivity, end: MatchDataEnd): String = a.getString(
    when (end) {
        MatchDataEnd.UPDATED -> R.string.draft_data_updated
        MatchDataEnd.NOTHING_NEW -> R.string.draft_data_same
        MatchDataEnd.LIMITED -> R.string.draft_data_limited
        MatchDataEnd.FAILED -> R.string.draft_data_failed
        MatchDataEnd.NO_SPACE -> R.string.draft_data_space
        MatchDataEnd.BUSY -> R.string.draft_data_busy
    },
)

internal fun View.whileShown(a: AppCompatActivity, refresh: () -> Unit) {
    val prefs = Prefs.sp(a)
    val onPrefs = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        if (key == null || key.startsWith(DraftSettings.PREFIX)) refresh()
    }
    val onFocus = ViewTreeObserver.OnWindowFocusChangeListener { hasFocus -> if (hasFocus) refresh() }
    val listener = object : View.OnAttachStateChangeListener {
        override fun onViewAttachedToWindow(v: View) {
            DraftPictureStore.addListener(refresh)
            prefs.registerOnSharedPreferenceChangeListener(onPrefs)
            v.viewTreeObserver.addOnWindowFocusChangeListener(onFocus)
            refresh()
        }

        override fun onViewDetachedFromWindow(v: View) {
            DraftPictureStore.removeListener(refresh)
            prefs.unregisterOnSharedPreferenceChangeListener(onPrefs)
            v.viewTreeObserver.removeOnWindowFocusChangeListener(onFocus)
        }
    }
    addOnAttachStateChangeListener(listener)
    // A page built while the app is on screen (tool or tab changed) is already attached: the callback does not come.
    if (isAttachedToWindow) listener.onViewAttachedToWindow(this)
}
