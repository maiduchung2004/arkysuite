package io.github.maiduchung2004.arkysuite

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.CheckBox
import android.widget.LinearLayout
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

/** One screen per step (SPEC 5.5), each with "Open settings" and "Check again". Starts at the first missing step. */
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
        index = savedInstanceState?.getInt(KEY_INDEX) ?: firstMissing()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(KEY_INDEX, index)
    }

    override fun onResume() {
        super.onResume()
        render()
    }

    private fun done(s: Step): Boolean = when (s) {
        Step.RISK -> Perms.risk(this)
        Step.OVERLAY -> Perms.overlay(this)
        Step.A11Y -> Perms.a11y(this)
        Step.NOTIF -> Perms.notifications(this) || Prefs.sp(this).getBoolean(Prefs.NOTIF_ASKED, false)
        Step.CAPTURE, Step.DONE -> false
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
                col.addView(Ui.body(this, getString(R.string.risk_body)))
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
                col.addView(Ui.title(this, getString(R.string.onb_title_a11y)))
                col.addView(Ui.body(this, getString(R.string.onb_a11y)))
                status(done(step))
                col.addView(Ui.button(this, getString(R.string.btn_open_settings)) {
                    open(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                }, Ui.matchWrap(gap))
                col.addView(Ui.note(this, getString(R.string.onb_restricted)), Ui.matchWrap(gap))
                col.addView(Ui.button(this, getString(R.string.btn_app_info), outlined = true) {
                    open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
                }, Ui.matchWrap())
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
                    col.addView(Ui.body(this, getString(R.string.buy_locked_hint)))
                }
                col.addView(Ui.button(this, getString(R.string.btn_finish)) {
                    if (missing.isNotEmpty()) { index = steps.indexOf(missing.first()); render() } else finish()
                }, Ui.matchWrap(gap))
            }
        }
    }

    private fun status(ok: Boolean) {
        col.addView(Ui.body(this, if (ok) getString(R.string.perm_ok) else "—").apply {
            setTextColor(ContextCompat.getColor(this@OnboardingActivity, if (ok) R.color.ok_green else R.color.warn_amber))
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
    }
}
