package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.view.children
import com.google.android.material.button.MaterialButton
import com.google.android.material.progressindicator.LinearProgressIndicator
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureCard
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureStock
import io.github.maiduchung2004.arkysuite.core.draft.PictureAction
import io.github.maiduchung2004.arkysuite.core.draft.PictureButton
import io.github.maiduchung2004.arkysuite.core.draft.PictureLine
import io.github.maiduchung2004.arkysuite.core.text.NumFmt

internal class DraftPicturesCard(private val a: Activity) {
    private val lines = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
    private val bar = LinearProgressIndicator(a).apply {
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        visibility = View.GONE
    }
    private val buttons = Ui.row(a).apply { gravity = Gravity.END or Gravity.CENTER_VERTICAL }
    private val complete = ImageView(a).apply {
        setImageDrawable(Ui.okDisc(a, COMPLETE_DP))
        contentDescription = a.getString(R.string.draft_pics_complete)
    }
    private val check = Ui.iconBtn(a, R.drawable.ic_refresh, a.getString(R.string.draft_pics_check), R.color.arky_primary) { checkHeroPictures(a) }
        .apply { tooltipText = contentDescription }
    private val state = LinearLayout(a)
    private var shown: HeroPictureCard? = null

    val view: View = Ui.card(a).apply {
        addView(Ui.sectionRow(a, a.getString(R.string.draft_card_pictures)).apply {
            setPadding(0, 0, 0, 0)
            minimumHeight = Ui.dp(a, 48f)
            addView(complete, LinearLayout.LayoutParams(Ui.dp(a, COMPLETE_DP), Ui.dp(a, COMPLETE_DP)).apply { marginStart = Ui.dp(a, 8f) })
            addView(View(a), LinearLayout.LayoutParams(0, 1, 1f))
            addView(check)
        })
        addView(state, Ui.matchWrap())
        addView(bar, Ui.matchWrap(Ui.dp(a, 8f)))
    }

    fun refresh() {
        val card = HeroPictureCard.of(DraftPictureStore.work)
        val before = shown
        if (card == before) return
        shown = card
        val progress = card.progress
        lines.accessibilityLiveRegion = if (progress == null) View.ACCESSIBILITY_LIVE_REGION_POLITE else View.ACCESSIBILITY_LIVE_REGION_NONE
        showLines(card.lines)
        bar.visibility = if (progress == null) View.GONE else View.VISIBLE
        if (progress != null) {
            bar.max = progress.total
            bar.setProgressCompat(progress.have, false)
        }
        if (card.buttons != before?.buttons || card.isComplete != before.isComplete) {
            showButtons(card.buttons)
            placeButtons(card.isComplete)
        }
        complete.visibility = if (card.isComplete) View.VISIBLE else View.GONE
        check.visibility = if (card.check == null) View.INVISIBLE else View.VISIBLE
        check.isEnabled = card.check?.enabled == true
        Ui.dim(check.isEnabled, check)
    }

    private fun placeButtons(besideTheText: Boolean) {
        state.removeAllViews()
        state.orientation = if (besideTheText) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        state.gravity = Gravity.CENTER_VERTICAL
        state.addView(lines, if (besideTheText) Ui.weight() else Ui.matchWrap())
        if (besideTheText) buttons.children.filterIsInstance<MaterialButton>().forEach {
            Ui.alignEnd(it)
        }
        state.addView(buttons, if (besideTheText) LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            else Ui.matchWrap(Ui.dp(a, 8f)))
    }

    private fun showLines(wanted: List<PictureLine>) {
        while (lines.childCount > wanted.size) lines.removeViewAt(lines.childCount - 1)
        while (lines.childCount < wanted.size) lines.addView(Ui.body(a, ""), Ui.matchWrap())
        wanted.forEachIndexed { i, line ->
            (lines.getChildAt(i) as TextView).apply {
                text = heroPictureText(a, line)
                setTextColor(Ui.color(a, if (line.isProblem) R.color.warn_amber else R.color.arky_fg))
            }
        }
    }

    private fun showButtons(wanted: List<PictureButton>) {
        buttons.removeAllViews()
        buttons.visibility = if (wanted.isEmpty()) View.GONE else View.VISIBLE
        wanted.forEachIndexed { i, button ->
            buttons.addView(buttonFor(button), LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = if (i == 0) 0 else Ui.dp(a, 8f) })
        }
    }

    private fun buttonFor(button: PictureButton): MaterialButton = when (button.action) {
        PictureAction.DOWNLOAD -> Ui.button(a, a.getString(R.string.btn_download), outlined = true) { downloadHeroPictures(a) }
        PictureAction.RETRY -> Ui.button(a, a.getString(R.string.draft_btn_retry), outlined = true) { downloadHeroPictures(a) }
        PictureAction.STOP -> Ui.button(a, a.getString(R.string.btn_stop), outlined = true) { DraftPictureStore.stop() }
        PictureAction.DELETE -> Ui.button(a, a.getString(R.string.btn_delete), outlined = true) { confirmDeleteHeroPictures(a) }.apply {
            setTextColor(Ui.color(a, R.color.err_red))
            strokeWidth = 0
        }
        PictureAction.CHECK -> error("the check button is in the heading")
    }.apply {
        minHeight = Ui.dp(a, 48f)
        isEnabled = button.enabled
        Ui.dim(button.enabled, this)
    }

    private companion object {
        const val COMPLETE_DP = 20f
    }
}

internal fun heroPictureText(a: Activity, line: PictureLine): String = when (line) {
    PictureLine.Checking -> a.getString(R.string.draft_pics_checking)
    PictureLine.NotDownloaded -> a.getString(R.string.draft_pics_none)
    is PictureLine.ToDownload -> a.getString(R.string.draft_pics_to_download, line.files, NumFmt.megabytes(line.bytes))
    is PictureLine.Downloading -> a.getString(R.string.draft_pics_progress, line.have, line.total)
    is PictureLine.Partial -> a.getString(R.string.draft_pics_partial, line.have, line.total)
    is PictureLine.Failed -> a.getString(R.string.draft_pics_failed, line.files)
    PictureLine.Limited -> a.getString(R.string.draft_pics_limited)
    is PictureLine.NoSpace -> a.getString(R.string.draft_pics_space, NumFmt.megabytes(line.bytes))
    is PictureLine.Ready -> a.getString(R.string.draft_pics_ready, line.files, NumFmt.megabytes(line.bytes))
    is PictureLine.Gaps -> a.getString(R.string.draft_pics_missing, line.heroes)
    PictureLine.Gone -> a.getString(R.string.draft_pics_gone)
    PictureLine.PanelIsOpen -> a.getString(R.string.overlay_running)
}

internal fun downloadHeroPictures(a: Activity) {
    if (DraftPictureStore.isAllowed(a)) DraftPictureStore.download(a) else askForHeroPictures(a)
}

private fun checkHeroPictures(a: Activity) = DraftPictureStore.checkAgain(a) { stock ->
    val missing = stock.total - stock.present.size
    val answer = if (missing == 0) a.getString(R.string.draft_pics_checked, stock.total) else a.getString(R.string.draft_pics_checked_missing, missing)
    Toast.makeText(a, answer, Toast.LENGTH_SHORT).show()
}

internal fun askForHeroPictures(a: Activity) {
    val stock: HeroPictureStock = DraftPictureStore.work.stock ?: return
    AlertDialog.Builder(a)
        .setTitle(R.string.draft_pics_title)
        .setMessage(a.getString(R.string.draft_pics_body, stock.toDownload.size, NumFmt.megabytes(stock.toDownloadBytes)))
        .setPositiveButton(R.string.btn_download) { _, _ -> DraftPictureStore.allowAndDownload(a) }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
}

private fun confirmDeleteHeroPictures(a: Activity) {
    val dialog = AlertDialog.Builder(a)
        .setMessage(R.string.draft_pics_delete)
        .setPositiveButton(R.string.btn_delete) { _, _ -> DraftPictureStore.delete(a) }
        .setNegativeButton(R.string.btn_cancel, null)
        .show()
    dialog.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(a, R.color.err_red))
}
