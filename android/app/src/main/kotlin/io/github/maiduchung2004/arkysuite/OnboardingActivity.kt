package io.github.maiduchung2004.arkysuite

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import io.github.maiduchung2004.arkysuite.core.bot.AccessibilityState
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup
import android.widget.CheckBox
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import androidx.core.net.toUri
import io.github.maiduchung2004.arkysuite.GuideIllustration.Kind

/** One screen per step (SPEC 8.4), starting at the first missing step. Most steps have one settings button and
 *  "Check again"; the Accessibility step shows the step-card guide. */
class OnboardingActivity : AppCompatActivity() {

    private enum class Step { RISK, OVERLAY, A11Y, NOTIF, CAPTURE, DONE }

    private lateinit var col: LinearLayout
    private val steps = Step.entries.filter { it != Step.NOTIF || Build.VERSION.SDK_INT >= 33 }
    private var index = 0

    private val notifLauncher = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        Prefs.sp(this).edit().putBoolean(Prefs.NOTIF_ASKED, true).apply()
        next()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        val (scroll, c) = Ui.page(this)
        col = c
        setContentView(scroll)
        index = savedInstanceState?.getInt(KEY_INDEX) ?: requestedStep() ?: firstMissing()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(KEY_INDEX, index)
    }

    override fun onResume() {
        super.onResume()
        TapService.changeListeners.addIfAbsent(permissionsChanged)
        render()
    }

    private val permissionsChanged = Runnable {
        if (steps[index] == Step.A11Y) render()
    }

    override fun onPause() {
        TapService.changeListeners.remove(permissionsChanged)
        super.onPause()
    }

    private fun done(s: Step): Boolean = when (s) {
        Step.RISK -> Perms.risk(this)
        Step.OVERLAY -> Perms.overlay(this)
        Step.A11Y -> Perms.a11y()
        Step.NOTIF -> Perms.notifications(this) || Prefs.sp(this).getBoolean(Prefs.NOTIF_ASKED, false)
        Step.CAPTURE, Step.DONE -> false
    }

    /** The step a permission row's ! button asked for ([EXTRA_STEP]), when it is still missing. */
    private fun requestedStep(): Int? {
        val name = intent.getStringExtra(EXTRA_STEP) ?: return null
        val i = steps.indexOfFirst { it.name == name }
        return i.takeIf { it >= 0 && !done(steps[it]) }
    }

    private fun firstMissing(): Int {
        val i = steps.indexOfFirst { it != Step.CAPTURE && it != Step.DONE && !done(it) }
        return if (i < 0) steps.indexOf(Step.CAPTURE) else i
    }

    private fun next() {
        // Skip steps that are already fine.
        var i = index + 1
        while (i < steps.size && steps[i] != Step.CAPTURE && steps[i] != Step.DONE && done(steps[i])) i++
        index = minOf(i, steps.size - 1)
        render()
    }

    private fun open(i: Intent) {
        try { startActivity(i) } catch (e: ActivityNotFoundException) {
            startActivity(Intent(Settings.ACTION_SETTINGS))
        }
    }

    private fun render() {
        col.removeAllViews()
        val step = steps[index]
        col.addView(Ui.note(this, getString(R.string.onb_step, (index + 1).toString(), steps.size.toString())))
        val gap = Ui.dp(this, 12f)
        when (step) {
            Step.RISK -> {
                col.addView(Ui.title(this, getString(R.string.risk_title)))
                col.addView(Ui.body(this, getString(R.string.risk_short)).apply { setTypeface(typeface, android.graphics.Typeface.BOLD) })
                col.addView(Ui.body(this, getText(R.string.risk_body)))   // getText keeps the <b> key phrases
                val box = CheckBox(this).apply {
                    setText(R.string.risk_accept)
                    isChecked = Perms.risk(this@OnboardingActivity)
                }
                col.addView(box, Ui.matchWrap(gap))
                val nextBtn = Ui.button(this, getString(R.string.btn_next)) {
                    if (box.isChecked) { Prefs.acceptRisk(this); next() }
                }
                nextBtn.isEnabled = box.isChecked
                box.setOnCheckedChangeListener { _, c -> nextBtn.isEnabled = c }
                col.addView(nextBtn, Ui.matchWrap(gap))
            }
            Step.OVERLAY -> {
                col.addView(Ui.title(this, getString(R.string.onb_title_overlay)))
                col.addView(Ui.body(this, getString(R.string.onb_overlay)))
                status(done(step))
                col.addView(Ui.button(this, getString(R.string.btn_open_settings)) {
                    open(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                }, Ui.matchWrap(gap))
                checkAndNext(step)
            }
            Step.A11Y -> {
                when (TapService.state(this)) {
                    AccessibilityState.OFF -> {
                        col.addView(Ui.title(this, getString(R.string.onb_title_a11y)))
                        col.addView(Ui.body(this, getString(R.string.onb_a11y)).apply { setTextColor(Ui.color(context, R.color.arky_muted)) })
                        a11yGuide()
                    }
                    AccessibilityState.CONNECTED -> {
                        col.addView(Ui.title(this, getString(R.string.state_a11y_connected)))
                        col.addView(Ui.body(this, getString(R.string.perm_a11y)))
                        status(true)
                    }
                    else -> {
                        col.addView(Ui.title(this, getString(R.string.hint_a11y_disconnected)))
                        col.addView(Ui.body(this, getString(R.string.guide_a11y_reconnect)))
                        col.addView(Ui.button(this, getString(R.string.btn_open_a11y)) { openA11y() }, Ui.matchWrap(gap))
                    }
                }
                checkAndNext(step)
            }
            Step.NOTIF -> {
                col.addView(Ui.title(this, getString(R.string.onb_title_notif)))
                col.addView(Ui.body(this, getString(R.string.onb_notif)))
                status(Perms.notifications(this))
                col.addView(Ui.button(this, getString(R.string.btn_allow)) {
                    if (Build.VERSION.SDK_INT >= 33 && !Perms.notifications(this)) {
                        notifLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                    } else next()
                }, Ui.matchWrap(gap))
                col.addView(Ui.button(this, getString(R.string.btn_skip), outlined = true) {
                    Prefs.sp(this).edit().putBoolean(Prefs.NOTIF_ASKED, true).apply()
                    next()
                }, Ui.matchWrap())
            }
            Step.CAPTURE -> {
                col.addView(Ui.title(this, getString(R.string.onb_title_capture)))
                col.addView(Ui.body(this, getString(R.string.onb_capture)))
                col.addView(Ui.button(this, getString(R.string.btn_next)) { next() }, Ui.matchWrap(gap))
            }
            Step.DONE -> {
                col.addView(Ui.title(this, getString(R.string.onb_title_done)))
                val missing = steps.filter { it != Step.CAPTURE && it != Step.DONE && it != Step.NOTIF && !done(it) }
                if (missing.isEmpty()) {
                    col.addView(Ui.body(this, getString(R.string.onb_finish)))
                } else {
                    col.addView(Ui.body(this, getString(R.string.onb_missing)))
                }
                col.addView(Ui.button(this, getString(R.string.btn_finish)) {
                    if (missing.isNotEmpty()) { index = steps.indexOf(missing.first()); render() } else finish()
                }, Ui.matchWrap(gap))
            }
        }
    }

    private enum class Mark { DONE, NOW, LATER }

    private fun a11yGuide() {
        if (Build.VERSION.SDK_INT < 33) {
            col.addView(guideCard(1, Mark.NOW, R.string.guide_step_on_title,
                R.string.guide_step_on_body, listOf(Kind.A11Y_ON), R.string.btn_open_a11y) { openA11y() },
                Ui.matchWrap(Ui.dp(this, 12f)))
            return
        }
        val sp = Prefs.sp(this)
        val tried = sp.getBoolean(Prefs.A11Y_GUIDE_TRIED, false)
        val unblocked = tried && sp.getBoolean(Prefs.A11Y_GUIDE_UNBLOCKED, false)
        val marks = listOf(tried, unblocked, false)
        val now = marks.indexOfFirst { !it }
        fun mark(i: Int) = if (marks[i]) Mark.DONE else if (i == now) Mark.NOW else Mark.LATER
        val top = Ui.dp(this, 12f)
        col.addView(guideCard(1, mark(0), R.string.guide_step_try_title, R.string.guide_step_try_body,
            listOf(Kind.A11Y_OFF, Kind.A11Y_DIALOG), R.string.btn_open_a11y) { openA11y() }, Ui.matchWrap(top))
        col.addView(guideCard(2, mark(1), R.string.guide_step_unblock_title, R.string.guide_step_unblock_body,
            listOf(Kind.APP_INFO, Kind.APP_INFO_MENU), R.string.btn_app_info) {
            if (Prefs.sp(this).getBoolean(Prefs.A11Y_GUIDE_TRIED, false)) {
                Prefs.sp(this).edit { putBoolean(Prefs.A11Y_GUIDE_UNBLOCKED, true) }
            }
            open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:$packageName".toUri()))
        }, Ui.matchWrap(top))
        col.addView(guideCard(3, mark(2), R.string.guide_step_again_title, R.string.guide_step_again_body,
            listOf(Kind.A11Y_ON), R.string.btn_open_a11y) { openA11y() }, Ui.matchWrap(top))
        col.addView(Ui.note(this, getString(R.string.guide_no_dots)), Ui.matchWrap(top))
    }

    /** Opens Accessibility settings, asking (best effort, some phones ignore it) to scroll to Arkysuite's row.
     *  Marks step 1 of the guide as tried. */
    private fun openA11y() {
        Prefs.sp(this).edit { putBoolean(Prefs.A11Y_GUIDE_TRIED, true) }
        val key = ComponentName(this, TapService::class.java).flattenToString()
        open(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
            .putExtra(EXTRA_FRAGMENT_ARG_KEY, key)
            .putExtra(EXTRA_SHOW_FRAGMENT_ARGS, Bundle().apply { putString(EXTRA_FRAGMENT_ARG_KEY, key) }))
    }

    /** One step card: status circle + title, short text, the drawn screens, one full-width button. */
    private fun guideCard(n: Int, mark: Mark, titleRes: Int, bodyRes: Int, pictures: List<Kind>,
                          buttonRes: Int, onClick: () -> Unit): LinearLayout {
        val card = Ui.card(this)
        val circleSize = Ui.dp(this, 26f)
        val circle = TextView(this).apply {
            gravity = Gravity.CENTER
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            typeface = Ui.medium
            if (mark == Mark.DONE) {
                background = Ui.okDisc(context, 26f)   // the green disc of the permissions card, at this circle's size
                contentDescription = getString(R.string.state_granted)
            } else {
                val (bg, fg) = if (mark == Mark.NOW) R.color.arky_primary to R.color.arky_on_primary
                    else R.color.arky_border to R.color.arky_fg
                text = n.toString()
                setTextColor(Ui.color(context, fg))
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Ui.color(context, bg)) }
            }
        }
        val head = Ui.row(this)
        head.addView(circle, LinearLayout.LayoutParams(circleSize, circleSize))
        val titleGap = Ui.dp(this, 12f)
        head.addView(Ui.body(this, getString(titleRes), 16f).apply { typeface = Ui.medium },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginStart = titleGap })
        card.addView(head)
        // The text lines up with the title, under the circle's column.
        val body = Ui.body(this, getText(bodyRes)).apply { setTextColor(Ui.color(context, R.color.arky_muted)) }
        card.addView(body, Ui.matchWrap(Ui.dp(this, 4f)).apply { marginStart = circleSize + titleGap })
        card.addView(guidePictures(pictures), Ui.matchWrap(Ui.dp(this, 12f)))
        card.addView(Ui.button(this, getString(buttonRes), onClick = onClick), Ui.matchWrap(Ui.dp(this, 12f)))
        return card
    }

    /** The drawn screens of a card, laid out from the width the card really gets (see [GuideIllustration.Row]). */
    private fun guidePictures(kinds: List<Kind>): GuideIllustration.Row {
        val box = GuideIllustration.Row(this)
        kinds.forEach { box.addView(GuideIllustration(this, it)) }
        return box
    }

    /** Allowed: the green disc ([Ui.okDisc]); not yet: an amber dash. */
    private fun status(ok: Boolean) {
        if (ok) {
            col.addView(ImageView(this).apply {
                setImageDrawable(Ui.okDisc(this@OnboardingActivity))
                contentDescription = getString(R.string.state_granted)
            }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
            return
        }
        col.addView(Ui.body(this, "—").apply {
            setTextColor(ContextCompat.getColor(this@OnboardingActivity, R.color.warn_amber))
            textSize = 20f
        })
    }

    private fun checkAndNext(step: Step) {
        val row = Ui.row(this)
        row.addView(Ui.button(this, getString(R.string.btn_check_again), outlined = true) { render() }, Ui.weight())
        row.addView(Ui.spacer(this, 1f).apply { layoutParams = LinearLayout.LayoutParams(Ui.dp(this@OnboardingActivity, 8f), 1) })
        val n = Ui.button(this, getString(R.string.btn_next)) { if (done(step)) next() }
        n.isEnabled = done(step)
        row.addView(n, Ui.weight())
        col.addView(row, Ui.matchWrap(Ui.dp(this, 12f)))
    }

    companion object {
        private const val KEY_INDEX = "step"
        /** Start at this step (a [Step] name) when it is still missing: the permission rows' ! buttons. */
        const val EXTRA_STEP = "start_step"
        const val STEP_RISK = "RISK"
        const val STEP_OVERLAY = "OVERLAY"
        const val STEP_A11Y = "A11Y"
        const val STEP_NOTIF = "NOTIF"
        private const val EXTRA_FRAGMENT_ARG_KEY = ":settings:fragment_args_key"
        private const val EXTRA_SHOW_FRAGMENT_ARGS = ":settings:show_fragment_args"
    }
}
