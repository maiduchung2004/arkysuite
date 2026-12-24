package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.os.Bundle
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AlertDialog
import com.google.android.material.checkbox.MaterialCheckBox
import io.github.maiduchung2004.arkysuite.core.errors.SavedErrorStore
import io.github.maiduchung2004.arkysuite.core.stats.SendingQuestion

internal class AskSending(private val activity: MainActivity, state: Bundle?) {
    private val ticks = state?.getBooleanArray(STATE) ?: booleanArrayOf(true, true)
    private var dialog: AlertDialog? = null

    fun saveState(out: Bundle) {
        if (dialog != null) out.putBooleanArray(STATE, ticks)
    }

    fun close() {
        dialog?.dismiss()
        dialog = null
    }

    fun showIfDue() {
        if (dialog != null || !question(activity).isDue) return
        val col = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(Ui.dp(activity, 24f), Ui.dp(activity, 12f), Ui.dp(activity, 24f), 0)
        }
        col.addView(Ui.body(activity, activity.getString(R.string.ask_sending_desc)), Ui.matchWrap())
        addChoice(col, 0, R.string.menu_usage_stats, R.string.ask_sending_stats)
        addChoice(col, 1, R.string.menu_send_errors, R.string.ask_sending_errors)
        col.addView(Ui.note(activity, activity.getString(R.string.ask_sending_end)), Ui.matchWrap(Ui.dp(activity, 12f)))
        dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.ask_sending_title)
            .setView(ScrollView(activity).apply { addView(col) })
            .setCancelable(false)
            .setPositiveButton(R.string.btn_agree) { _, _ -> answer(stats = ticks[0], errors = ticks[1]) }
            .setNegativeButton(R.string.btn_dont_send) { _, _ -> answer(stats = false, errors = false) }
            .show()
        dialog?.getButton(AlertDialog.BUTTON_NEGATIVE)?.setTextColor(Ui.color(activity, R.color.err_red))
    }

    private fun addChoice(col: LinearLayout, index: Int, name: Int, what: Int) {
        val tick: CheckBox = MaterialCheckBox(activity).apply {
            setText(name)
            setTextColor(Ui.color(activity, R.color.arky_fg))
            minHeight = Ui.dp(activity, 48f)
            isChecked = ticks[index]
            setOnCheckedChangeListener { _, on -> ticks[index] = on }
        }
        val note = Ui.note(activity, activity.getString(what)).apply { setOnClickListener { tick.toggle() } }
        col.addView(tick, Ui.alignCheckBox(activity, Ui.matchWrap(Ui.dp(activity, 4f))))
        col.addView(note, Ui.matchWrap(-Ui.dp(activity, 12f)).apply {
            marginStart = tick.compoundPaddingStart - Ui.dp(activity, Ui.CHECK_BOX_SIDE_DP)
        })
    }

    private fun answer(stats: Boolean, errors: Boolean) {
        UsageStats.setEnabled(activity, stats)
        ErrorReports.setEnabled(activity, errors)
        dialog = null
    }

    companion object {
        private const val STATE = "ask_sending_ticks"

        private fun question(ctx: Context) = SendingQuestion(
            ErrorReports.PrefsValues(ctx.applicationContext),
            listOf(Prefs.USAGE_STATS_ENABLED, SavedErrorStore.ENABLED),
        )

        fun runEnded(ctx: Context) = question(ctx).runEnded()
    }
}
