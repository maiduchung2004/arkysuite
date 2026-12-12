package io.github.maiduchung2004.arkysuite

import android.Manifest
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.text.TextUtils
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import com.google.android.material.materialswitch.MaterialSwitch
import io.github.maiduchung2004.arkysuite.core.bot.DEFAULT_GAME_PACKAGES
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.forge.ForgeServers
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot

/** Permission checks shared by the main screen and onboarding (SPEC 5.3 step 1, 5.5). */
object Perms {
    fun overlay(ctx: Context) = Settings.canDrawOverlays(ctx)
    fun a11y(ctx: Context) = TapService.isEnabled(ctx)
    fun notifications(ctx: Context) = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    fun risk(ctx: Context) = Prefs.riskAccepted(ctx)

    /** Required ones only (notifications are optional). */
    fun ready(ctx: Context) = risk(ctx) && overlay(ctx) && a11y(ctx)
}

/** Main screen: Top Bar (tool picker + PC toolbar actions + Menu), update banner, 3-tab Bottom Bar (the tool's settings
 *  tab / Log / History). The settings, history and last run shown are those of the selected tool (pref "tool"). */
class MainActivity : AppCompatActivity() {

    private enum class Tab { SHOP, LOG, HISTORY }

    private var currentTab = Tab.SHOP
    private var permsExpanded = false
    private var advancedExpanded = false

    private lateinit var root: LinearLayout
    private lateinit var soundBtn: ImageView
    private lateinit var themeBtn: ImageView
    private lateinit var updateBanner: LinearLayout
    private lateinit var updateText: TextView
    private lateinit var contentScroll: ScrollView
    private lateinit var contentCol: LinearLayout
    private val tabViews = mutableMapOf<Tab, Pair<View, TextView>>()

    // Inline Shop settings references (kept while on SHOP tab)
    private var maxRefreshesField: EditText? = null
    private var budgetField: EditText? = null
    private var skyEquivView: TextView? = null
    private var topAppView: TextView? = null
    private lateinit var toolTitle: TextView

    /** A settings text field that saves itself (autosave): [check] gives the error text or null, [save] stores
     *  the value. A disabled field (item switched off, Sell items off) is not read and keeps its saved value. */
    private class AutoField(val edit: EditText, val check: () -> String?, val save: () -> Unit)

    /** The text fields of the settings tab on screen, in screen order (the first invalid one gets the focus). */
    private val autoFields = mutableListOf<AutoField>()

    // Log tab: one TextView updated in place (coalesced), instead of one view per line rebuilt per log line.
    private var logView: TextView? = null
    private var logLines: List<String> = emptyList()
    private var logRefreshPosted = false
    private val logRefresh = Runnable { logRefreshPosted = false; refreshLogView() }
    // Log tab: the run opened from a History card (null = the selected tool's latest run, live while it runs) and
    // LiveLog.runCount at that time (a session started since then brings the Log tab back to the live run).
    private var shownRunId: String? = null
    private var shownRunCount = 0

    private val captureLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        val data = res.data
        if (res.resultCode == Activity.RESULT_OK && data != null) {
            val i = Intent(this, OverlayService::class.java)
                .setAction(OverlayService.ACTION_START)
                .putExtra(OverlayService.EXTRA_CODE, res.resultCode)
                .putExtra(OverlayService.EXTRA_DATA, data)
            ContextCompat.startForegroundService(this, i)
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_LONG).show()
            showGame()
        } else {
            Toast.makeText(this, R.string.capture_denied, Toast.LENGTH_LONG).show()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        handleDebugExtras(intent)
        buildShell()
        setContentView(root)
        checkUpdates(manual = false)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleDebugExtras(intent)
        if (intent.action == ACTION_SETTINGS) {
            // The panel's settings button: show the settings (first tab) from the top; onResume renders it.
            currentTab = Tab.SHOP
            updateBottomBar()
            contentScroll.scrollTo(0, 0)
        }
    }

    override fun onStart() {
        super.onStart()
        // The floating panel hides while this screen is visible and re-reads the saved settings when it closes.
        OverlayService.settingsVisibility?.invoke(true)
    }

    override fun onStop() {
        OverlayService.settingsVisibility?.invoke(false)
        super.onStop()
    }

    private fun handleDebugExtras(i: Intent?) {
        if (!BuildConfig.DEBUG) return
        val pkg = i?.getStringExtra(EXTRA_TEST_PACKAGE) ?: return
        Prefs.addDebugTestPackage(this, pkg)
        Toast.makeText(this, "debug: allowed $pkg", Toast.LENGTH_SHORT).show()
    }

    override fun onResume() {
        super.onResume()
        LiveLog.onChange = {
            runOnUiThread {
                // a run opened from History does not change with live lines, only when a new session starts
                if (currentTab == Tab.LOG && !logRefreshPosted &&
                    (shownRunId == null || LiveLog.runCount != shownRunCount)) {
                    logRefreshPosted = true
                    root.postDelayed(logRefresh, LOG_REFRESH_MS)
                }
            }
        }
        refreshTopBar()
        renderTab()
    }

    override fun onPause() {
        // Autosave: a field still being typed in is saved too (when valid) before the panel re-reads the settings.
        flushSettings(showErrors = false)
        LiveLog.onChange = null
        root.removeCallbacks(logRefresh)
        logRefreshPosted = false
        super.onPause()
    }

    // ------------------------------------------------------------------ Shell: Top Bar + Update Banner + Content + Bottom Bar
    private fun buildShell() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bg))
        }
        Ui.applyInsets(root)

        // Top App Bar
        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bar))
            // 4 dp + the 48 dp icon buttons = the former 56 dp bar (8 dp + 40 dp buttons)
            setPadding(Ui.dp(this@MainActivity, 12f), Ui.dp(this@MainActivity, 4f),
                Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 4f))
        }
        toolTitle = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = Typeface.DEFAULT_BOLD
            setPadding(Ui.dp(this@MainActivity, 4f), Ui.dp(this@MainActivity, 6f),
                Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 6f))
            minHeight = Ui.dp(this@MainActivity, 48f)   // touch target
            gravity = Gravity.CENTER_VERTICAL
            contentDescription = getString(R.string.title_pick_tool)
            setOnClickListener { showToolPicker() }
            // "Artena's Idle Forge ▾" on a narrow phone: one line, shrinks to 12 sp, then "…"
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setAutoSizeTextTypeUniformWithConfiguration(12, 16, 1, TypedValue.COMPLEX_UNIT_SP)
        }
        // the title takes the room left of the icons (wrap_content would push them out on a narrow screen)
        topBar.addView(toolTitle, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        soundBtn = Ui.iconBtn(this, R.drawable.ic_sound_on, getString(R.string.cd_sound)) { toggleSound() }
        themeBtn = Ui.iconBtn(this, R.drawable.ic_theme_dark, getString(R.string.cd_theme)) { toggleTheme() }
        val reportBtn = Ui.iconBtn(this, R.drawable.ic_report, getString(R.string.cd_report)) { showReportDialog() }
        lateinit var menuBtn: ImageView
        menuBtn = Ui.iconBtn(this, R.drawable.ic_more, getString(R.string.cd_menu)) { showOverflowMenu(menuBtn) }
        topBar.addView(soundBtn)
        topBar.addView(themeBtn)
        topBar.addView(reportBtn)
        topBar.addView(menuBtn)
        root.addView(topBar, Ui.matchWrap())
        root.addView(Ui.divider(this))

        // Update Banner (shown only when a newer release is found)
        updateBanner = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_gold))
            // no vertical padding: the 48 dp Download button sets the height
            setPadding(Ui.dp(this@MainActivity, 14f), 0, Ui.dp(this@MainActivity, 10f), 0)
            visibility = View.GONE
        }
        updateText = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_gold_fg))
            typeface = Typeface.DEFAULT_BOLD
        }
        val dlBtn = TextView(this).apply {
            setText(R.string.btn_download)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_gold_fg))
            typeface = Typeface.DEFAULT_BOLD
            // 48 dp touch target; the outlined box keeps its size (inset 11 dp, so 4 dp around the text as before)
            val inset = Ui.dp(this@MainActivity, 11f)
            setPadding(Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 4f) + inset,
                Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 4f) + inset)
            minHeight = Ui.dp(this@MainActivity, 48f)
            gravity = Gravity.CENTER
            background = InsetDrawable(GradientDrawable().apply {
                cornerRadius = Ui.dp(this@MainActivity, 8f).toFloat()
                setStroke(Ui.dp(this@MainActivity, 1f), Ui.color(this@MainActivity, R.color.arky_gold_fg))
            }, 0, inset, 0, inset)
            setOnClickListener {
                UpdateChecker.openUrl(this@MainActivity,
                    Prefs.foundUpdate(this@MainActivity)?.second ?: UpdateChecker.RELEASES_URL)
            }
        }
        updateBanner.addView(updateText, Ui.weight())
        updateBanner.addView(dlBtn)
        root.addView(updateBanner, Ui.matchWrap())

        // Scrollable Tab Content
        contentScroll = ScrollView(this).apply { isFillViewport = true }
        contentCol = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = Ui.dp(this@MainActivity, 14f)
            setPadding(p, p, p, p)
        }
        contentScroll.addView(contentCol, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(contentScroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        // Bottom Navigation Bar (3 tabs: Shop / Log / History)
        root.addView(Ui.divider(this))
        val bottomBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bar))
        }
        listOf(
            Tab.SHOP to getString(R.string.tab_shop),
            Tab.LOG to getString(R.string.tab_log),
            Tab.HISTORY to getString(R.string.tab_history),
        ).forEach { (tab, label) ->
            val wrap = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_HORIZONTAL
                minimumHeight = Ui.dp(this@MainActivity, 48f)   // touch target
                Ui.ripple(this, borderless = false)
                isClickable = true
                isFocusable = true
                setOnClickListener {
                    if (currentTab != tab) {
                        currentTab = tab
                        updateBottomBar()
                        renderTab()
                    }
                }
            }
            val indicator = View(this).apply {
                layoutParams = LinearLayout.LayoutParams(Ui.dp(this@MainActivity, 36f), Ui.dp(this@MainActivity, 3f))
            }
            val tv = TextView(this).apply {
                text = label
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f)
                gravity = Gravity.CENTER
                setPadding(0, Ui.dp(this@MainActivity, 10f), 0, Ui.dp(this@MainActivity, 12f))
            }
            wrap.addView(indicator)
            wrap.addView(tv, Ui.matchWrap())
            tabViews[tab] = indicator to tv
            bottomBar.addView(wrap, Ui.weight())
        }
        root.addView(bottomBar, Ui.matchWrap())
        updateBottomBar()
    }

    private fun refreshTopBar() {
        val tool = Prefs.tool(this)
        toolTitle.text = getString(R.string.tool_picker, getString(tool.nameRes))
        tabViews[Tab.SHOP]?.second?.setText(if (tool == Tool.IDLE_FORGE) R.string.tab_forge else R.string.tab_shop)
        val s = Prefs.load(this)
        soundBtn.setImageResource(if (s.soundEnabled) R.drawable.ic_sound_on else R.drawable.ic_sound_off)
        themeBtn.setImageResource(if (isDarkActive()) R.drawable.ic_theme_light else R.drawable.ic_theme_dark)
        // Stored by UpdateChecker, so the banner survives theme/language change and rotation; hidden once installed.
        val tag = Prefs.foundUpdate(this)?.first?.takeIf { UpdateChecker.isNewer(it) }
        if (tag != null) {
            updateText.text = getString(R.string.update_available, tag)
            updateBanner.visibility = View.VISIBLE
        } else {
            updateBanner.visibility = View.GONE
        }
    }

    private fun isDarkActive(): Boolean =
        (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    private fun updateBottomBar() {
        val activeColor = Ui.color(this, R.color.arky_primary)
        val idleColor = Ui.color(this, R.color.arky_muted)
        for ((tab, pair) in tabViews) {
            val active = tab == currentTab
            pair.first.setBackgroundColor(if (active) activeColor else 0x00000000)
            pair.second.setTextColor(if (active) activeColor else idleColor)
            pair.second.typeface = if (active) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
        }
    }

    // ------------------------------------------------------------------ Top Bar Actions
    private fun toggleSound() {
        val next = !Prefs.load(this).soundEnabled
        Prefs.setSoundEnabled(this, next)
        refreshTopBar()
        Toast.makeText(this, if (next) R.string.btn_sound_on else R.string.btn_sound_off, Toast.LENGTH_SHORT).show()
        if (next) SoundAlert.play(this, false)      // vừa bật: nghe thử âm chạy xong (như bản PC)
    }

    private fun toggleTheme() {
        val next = if (isDarkActive()) "light" else "dark"
        Prefs.setTheme(this, next)
    }

    private fun showReportDialog() {
        val items = arrayOf(getString(R.string.report_share_diag), getString(R.string.report_open_issues))
        AlertDialog.Builder(this)
            .setTitle(R.string.report_title)
            .setItems(items) { _, which ->
                if (which == 0) Screens.shareRun(this) else UpdateChecker.openUrl(this, UpdateChecker.ISSUES_URL)
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    private fun showOverflowMenu(anchor: View) {
        val s = Prefs.load(this)
        val pm = PopupMenu(this, anchor)
        val m = pm.menu
        m.add(0, 1, 0, R.string.menu_check_updates)
        m.add(0, 2, 1, R.string.menu_notify_updates).apply { isCheckable = true; isChecked = s.checkUpdates }
        m.add(0, 3, 2, R.string.menu_download_page)
        m.add(0, 4, 3, R.string.menu_language)
        pm.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                1 -> checkUpdates(manual = true)
                2 -> {
                    val next = !s.checkUpdates
                    Prefs.setCheckUpdates(this, next)
                    if (!next) {
                        Prefs.setFoundUpdate(this, null, null)
                        refreshTopBar()
                    }
                    item.isChecked = next
                }
                3 -> UpdateChecker.openUrl(this, UpdateChecker.RELEASES_URL)
                4 -> showLanguageDialog()
            }
            true
        }
        pm.show()
    }

    /** Secret Shop / Idle Forge. Not while a run is going on (the panel and the bot belong to the running tool). */
    private fun showToolPicker() {
        if (OverlayService.sessionActive) {
            Toast.makeText(this, R.string.msg_tool_busy, Toast.LENGTH_SHORT).show()
            return
        }
        val tools = Tool.entries
        val labels = tools.map { getString(it.nameRes) }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle(R.string.title_pick_tool)
            .setSingleChoiceItems(labels, tools.indexOf(Prefs.tool(this))) { dlg, which ->
                dlg.dismiss()
                if (tools[which] != Prefs.tool(this)) {
                    Prefs.setTool(this, tools[which])
                    shownRunId = null
                    refreshTopBar()
                    renderTab()
                }
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    private fun showLanguageDialog() {
        val cur = Prefs.load(this).language
        val codes = arrayOf("system", "en", "vi")
        val labels = arrayOf(getString(R.string.lang_system), getString(R.string.lang_en), getString(R.string.lang_vi))
        val idx = codes.indexOf(cur).coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_language)
            .setSingleChoiceItems(labels, idx) { dlg, which ->
                dlg.dismiss()
                Prefs.setLanguage(this, codes[which])
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    private fun checkUpdates(manual: Boolean) {
        if (manual) Toast.makeText(this, R.string.update_checking, Toast.LENGTH_SHORT).show()
        UpdateChecker.checkAsync(this, manual) { res ->
            if (isFinishing || isDestroyed) return@checkAsync
            refreshTopBar()
            if (!manual) return@checkAsync
            when {
                res.outcome == UpdateChecker.Outcome.ERROR -> offerDownloadPage(R.string.update_failed)
                res.outcome == UpdateChecker.Outcome.NO_APK -> offerDownloadPage(R.string.update_unknown)
                UpdateChecker.isNewer(res.tag) ->
                    Toast.makeText(this, getString(R.string.update_available, res.tag), Toast.LENGTH_LONG).show()
                else -> Toast.makeText(this, getString(R.string.update_up_to_date, BuildConfig.VERSION_NAME),
                    Toast.LENGTH_SHORT).show()
            }
        }
    }

    private fun offerDownloadPage(msgRes: Int) {
        AlertDialog.Builder(this)
            .setMessage(msgRes)
            .setPositiveButton(R.string.btn_download) { _, _ -> UpdateChecker.openUrl(this, UpdateChecker.RELEASES_URL) }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    // ------------------------------------------------------------------ Tab Rendering
    private fun renderTab() {
        // Autosave: keep what was typed in a field that still has the focus (tab, tool or section change).
        flushSettings(showErrors = false)
        autoFields.clear()
        maxRefreshesField = null
        budgetField = null
        contentCol.removeAllViews()
        logView = null
        when (currentTab) {
            Tab.SHOP -> renderShopTab()
            Tab.LOG -> renderLogTab()
            Tab.HISTORY -> renderHistoryTab()
        }
    }

    private fun renderShopTab() {
        val s = Prefs.load(this)
        val ready = Perms.ready(this)

        // 1. Permission banner / collapsible card
        if (ready && !permsExpanded) {
            val bar = Ui.card(this, R.color.arky_ok_bg, R.color.ok_green)
            bar.setPadding(Ui.dp(this, 12f), Ui.dp(this, 8f), Ui.dp(this, 12f), Ui.dp(this, 8f))
            bar.minimumHeight = Ui.dp(this, 48f)   // touch target
            bar.gravity = Gravity.CENTER_VERTICAL
            val r = Ui.row(this)
            r.addView(TextView(this).apply {
                text = "✓  ${getString(R.string.perm_all_ready)}"
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f)
                setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
                typeface = Typeface.DEFAULT_BOLD
            }, Ui.weight())
            r.addView(TextView(this).apply {
                text = "▾"
                setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
            })
            bar.addView(r, Ui.matchWrap())
            bar.setOnClickListener { permsExpanded = true; renderTab() }
            contentCol.addView(bar, Ui.matchWrap())
        } else {
            val bg = if (ready) R.color.arky_card else R.color.arky_warn_bg
            val stroke = if (ready) R.color.arky_border else R.color.warn_amber
            val card = Ui.card(this, bg, stroke)
            val head = Ui.row(this)
            head.addView(TextView(this).apply {
                text = getString(if (ready) R.string.sec_permissions else R.string.perm_missing_title)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                setTextColor(Ui.color(this@MainActivity, if (ready) R.color.arky_fg else R.color.warn_amber))
                typeface = Typeface.DEFAULT_BOLD
            }, Ui.weight())
            if (ready) {
                head.addView(TextView(this).apply {
                    text = "▴"
                    setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
                })
                head.setOnClickListener { permsExpanded = false; renderTab() }
                head.minimumHeight = Ui.dp(this, 48f)   // touch target
            }
            card.addView(head, Ui.matchWrap())
            permRow(card, R.string.perm_risk, Perms.risk(this))
            permRow(card, R.string.perm_overlay, Perms.overlay(this))
            permRow(card, R.string.perm_a11y, Perms.a11y(this))
            if (Build.VERSION.SDK_INT >= 33) permRow(card, R.string.perm_notif, Perms.notifications(this))
            contentCol.addView(card, Ui.matchWrap())
        }

        // 2. Hero card: Start Overlay + plan + last run
        val hero = Ui.card(this)
        val start = Ui.button(this, getString(R.string.btn_start_overlay)) { onStartTapped() }
        start.minHeight = Ui.dp(this, 52f)
        start.textSize = 16.5f
        hero.addView(start, Ui.matchWrap())
        if (OverlayService.running) {
            hero.addView(Ui.note(this, getString(R.string.overlay_running)).apply {
                setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
            }, Ui.matchWrap(Ui.dp(this, 4f)))
        }
        lastRunLocalized()?.let { lr ->
            hero.addView(Ui.divider(this), Ui.matchWrap(Ui.dp(this, 10f)))
            hero.addView(Ui.note(this, lr), Ui.matchWrap(Ui.dp(this, 6f)))
        }
        contentCol.addView(hero, Ui.matchWrap(Ui.dp(this, 10f)))

        // 3. Inline settings card of the selected tool
        val cfg = if (Prefs.tool(this) == Tool.IDLE_FORGE) forgeSettingsCard() else shopSettingsCard(s)
        contentCol.addView(cfg, Ui.matchWrap(Ui.dp(this, 10f)))

        // 4. Collapsible Advanced, Diagnostics & About card
        val adv = Ui.card(this)
        val advHead = Ui.row(this)
        advHead.addView(TextView(this).apply {
            text = "${getString(R.string.sec_advanced)} · ${getString(R.string.sec_about)}"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = Typeface.DEFAULT_BOLD
        }, Ui.weight())
        advHead.addView(TextView(this).apply {
            text = if (advancedExpanded) "▴" else "▾"
            setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
        })
        advHead.setOnClickListener { advancedExpanded = !advancedExpanded; renderTab() }
        advHead.minimumHeight = Ui.dp(this, 48f)   // touch target
        adv.addView(advHead, Ui.matchWrap())

        if (advancedExpanded) {
            adv.addView(Ui.body(this, getString(R.string.game_packages)), Ui.matchWrap(Ui.dp(this, 10f)))
            val packagesField = EditText(this).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                setText(s.gamePackages.joinToString("\n"))
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                minLines = 2
                hint = DEFAULT_GAME_PACKAGES.joinToString("\n")
            }
            // Shared by both tools; blank = the default packages.
            autoField(packagesField, check = { null }) {
                val pkgs = GamePackages.parse(packagesField.text.toString()).ifEmpty { DEFAULT_GAME_PACKAGES }
                saveShop { it.copy(gamePackages = pkgs) }
            }
            adv.addView(packagesField, Ui.matchWrap())
            adv.addView(Ui.note(this, getString(R.string.game_packages_hint)))
            topAppView = Ui.note(this, "")
            adv.addView(Ui.button(this, getString(R.string.btn_show_top_app), outlined = true) {
                // No package while the service is off or has seen no window yet (the gate's NO_SIGNAL marker)
                val top = if (TapService.topPackage == null) getString(R.string.top_app_none)
                    else A11yForegroundGate.topPackage()
                topAppView?.text = getString(R.string.look_top_app, top)
            }, Ui.matchWrap(Ui.dp(this, 6f)))
            adv.addView(topAppView)

            adv.addView(Ui.section(this, getString(R.string.sec_diag)))
            val diagRow = Ui.row(this)
            diagRow.addView(Ui.button(this, getString(R.string.btn_share_diag), outlined = true) { Screens.shareRun(this) },
                Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 6f) })
            diagRow.addView(Ui.button(this, getString(R.string.btn_delete_diag), outlined = true) {
                confirmDeleteDiagnostics()
            }, Ui.weight())
            adv.addView(diagRow, Ui.matchWrap())

            adv.addView(Ui.section(this, getString(R.string.sec_about)))
            adv.addView(Ui.body(this, "${getString(R.string.app_name)} · ${getString(R.string.about_version, BuildConfig.VERSION_NAME)}"))
            adv.addView(Ui.note(this, getString(R.string.about_tools)))
            adv.addView(Ui.note(this, getString(R.string.about_unofficial)))
            adv.addView(Ui.note(this, getString(R.string.about_license)))
            adv.addView(Ui.button(this, getString(R.string.btn_risk_notice), outlined = true) { Screens.showRisk(this) },
                Ui.matchWrap(Ui.dp(this, 6f)))
        }
        contentCol.addView(adv, Ui.matchWrap(Ui.dp(this, 10f)))
    }

    /** Asks first, like Clear history; the Delete button is red (it cannot be undone). */
    private fun confirmDeleteDiagnostics() {
        val dlg = AlertDialog.Builder(this)
            .setMessage(R.string.msg_delete_diag)
            .setPositiveButton(R.string.btn_delete) { _, _ ->
                RunFiles.deleteDiagnostics(this)
                Toast.makeText(this, R.string.diag_deleted, Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
        dlg.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(this, R.color.err_red))
    }

    /** Secret Shop: items, limits and random timing. Every change saves itself (autosave). */
    private fun shopSettingsCard(s: io.github.maiduchung2004.arkysuite.core.bot.Settings): LinearLayout {
        val cfg = Ui.card(this)
        val itemsHead = Ui.row(this)
        itemsHead.addView(Ui.section(this, getString(R.string.box_items)).apply { setPadding(0, 0, 0, 0) })
        itemsHead.addView(Ui.infoBtn(this) { Screens.helpDialog(this, R.string.title_limits_help, R.string.msg_limits_help) })
        itemsHead.addView(View(this), Ui.weight())
        itemsHead.addView(Ui.note(this, getString(R.string.max_buys)))
        cfg.addView(itemsHead, Ui.matchWrap())
        val names = mapOf(Item.COVENANT to R.string.target_covenant, Item.MYSTIC to R.string.target_mystic,
            Item.FRIENDSHIP to R.string.target_friendship)
        val caps = mapOf(Item.COVENANT to R.string.lim_max_covenant, Item.MYSTIC to R.string.lim_max_mystic,
            Item.FRIENDSHIP to R.string.lim_max_friendship)
        for (item in Item.entries) {
            val sw = MaterialSwitch(this).apply {
                setText(names.getValue(item))
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                isChecked = item in s.targets
            }
            val f = numberField(s.limits.maxFor(item)).apply {
                contentDescription = getString(caps.getValue(item))
                isEnabled = sw.isChecked
            }
            // A switched-off item keeps its stored limit: its field is disabled and not read.
            autoField(f, check = { badLimitText(f) }) {
                val v = parseCount(f) ?: return@autoField
                saveShop { st -> st.copy(limits = st.limits.withMax(item, v)) }
            }
            sw.setOnCheckedChangeListener { _, checked ->
                f.isEnabled = checked
                if (!checked) markField(f, null)
                saveShop { st -> st.copy(targets = if (checked) st.targets + item else st.targets - item) }
            }
            val r = Ui.row(this)
            r.addView(Ui.itemIcon(this, Ui.itemIconRes(item), 24f, 8f))
            r.addView(sw, Ui.weight())
            r.addView(f, LinearLayout.LayoutParams(Ui.dp(this, 100f), ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
            cfg.addView(r, Ui.matchWrap())
        }

        cfg.addView(Ui.section(this, getString(R.string.sec_refresh)))
        val refreshes = numberField(s.limits.maxRefreshes)
        maxRefreshesField = refreshes
        autoField(refreshes, check = { badLimitText(refreshes) }) {
            val v = parseCount(refreshes) ?: return@autoField
            saveShop { st -> st.copy(limits = st.limits.copy(maxRefreshes = v)) }
        }
        cfg.addView(labeledField(getString(R.string.lim_max_refreshes), refreshes), Ui.matchWrap())
        val budget = numberField(s.limits.skystoneBudget)
        budgetField = budget
        autoField(budget, check = { badLimitText(budget) }) {
            val v = parseCount(budget) ?: return@autoField
            saveShop { st -> st.copy(limits = st.limits.copy(skystoneBudget = v)) }
        }
        cfg.addView(labeledField(getString(R.string.skystone_budget), budget), Ui.matchWrap())
        skyEquivView = Ui.note(this, "")
        cfg.addView(skyEquivView)
        refreshes.doAfterTextChanged { updateSkyEquiv() }
        budget.doAfterTextChanged { updateSkyEquiv() }
        updateSkyEquiv()

        val tapHead = Ui.row(this)
        tapHead.addView(Ui.section(this, getString(R.string.sec_random)).apply { setPadding(0, 0, 0, 0) })
        tapHead.addView(Ui.infoBtn(this) { Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tap_help) })
        // 4 dp (was 14 dp): the 48 dp info button already adds the room above the heading
        cfg.addView(tapHead, Ui.matchWrap(Ui.dp(this, 4f)))
        cfg.addView(MaterialSwitch(this).apply {
            setText(R.string.opt_random_delay)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = s.randomDelay
            setOnCheckedChangeListener { _, on -> saveShop { it.copy(randomDelay = on) } }
        }, Ui.matchWrap())
        cfg.addView(MaterialSwitch(this).apply {
            setText(R.string.opt_random_offset)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = s.randomOffset
            setOnCheckedChangeListener { _, on -> saveShop { it.copy(randomOffset = on) } }
        }, Ui.matchWrap())

        cfg.addView(Ui.note(this, getString(R.string.hint_autosave)), Ui.matchWrap(Ui.dp(this, 8f)))
        return cfg
    }

    /** Idle Forge: tasks, "look again every" / "stop after", random timing (PC defaults; SPEC 11).
     *  Every change saves itself (autosave). */
    private fun forgeSettingsCard(): LinearLayout {
        val f = Prefs.loadForge(this)
        val fs = f.settings
        val cfg = Ui.card(this)
        // "Server" dropdown first: its daily reset tells when the Requests start again (SPEC 11.1); the button shows
        // "<server> ▾" with the tool picker's format
        lateinit var serverBtn: android.widget.Button
        serverBtn = Ui.button(this, getString(R.string.tool_picker, fs.server), outlined = true) {
            val pm = PopupMenu(this, serverBtn)
            val names = ForgeServers.RESET_HOURS.keys.toList()
            names.forEachIndexed { i, name -> pm.menu.add(0, i, i, name) }
            pm.setOnMenuItemClickListener { item ->
                val name = names[item.itemId]
                serverBtn.text = getString(R.string.tool_picker, name)
                saveForgeChange { it.copy(settings = it.settings.copy(server = name)) }
                true
            }
            pm.show()
        }.apply {
            minHeight = Ui.dp(this@MainActivity, 48f)       // touch target
        }
        val serverRow = Ui.row(this)
        serverRow.addView(Ui.body(this, getString(R.string.lbl_server)), Ui.weight())
        serverRow.addView(serverBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        cfg.addView(serverRow, Ui.matchWrap())
        cfg.addView(Ui.note(this, getString(R.string.tip_server)), Ui.matchWrap())
        cfg.addView(Ui.note(this, getString(R.string.forge_hint)), Ui.matchWrap(Ui.dp(this, 8f)))
        cfg.addView(Ui.section(this, getString(R.string.sec_tasks)))
        val tasks = listOf<Triple<Int, Boolean, (ForgeSettings, Boolean) -> ForgeSettings>>(
            Triple(R.string.opt_sell, fs.sell) { x, on -> x.copy(sell = on) },
            Triple(R.string.opt_upgrade, fs.upgrade) { x, on -> x.copy(upgrade = on) },
            Triple(R.string.opt_challenge, fs.challenge) { x, on -> x.copy(challenge = on) },
            Triple(R.string.opt_fever, fs.fever) { x, on -> x.copy(fever = on) },
            Triple(R.string.opt_missions, fs.missions) { x, on -> x.copy(missions = on) },
            Triple(R.string.opt_requests, fs.requests) { x, on -> x.copy(requests = on) },
        )
        for ((label, on, set) in tasks) {
            val sw = MaterialSwitch(this).apply {
                setText(label)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                isChecked = on
            }
            cfg.addView(sw, Ui.matchWrap())
            if (label == R.string.opt_sell) {
                // "Sell at (items)" under "Sell items": blank / 0 = only when the storage is full (SPEC 11.1)
                val field = EditText(this).apply {
                    inputType = InputType.TYPE_CLASS_NUMBER
                    setText(if (fs.sellAt > 0) fs.sellAt.toString() else "")
                    setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                    setHintTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
                    hint = "0"
                    maxLines = 1
                    gravity = Gravity.END or Gravity.CENTER_VERTICAL      // number fields are right-aligned
                }
                // whole number of items, blank = 0; greyed out (Sell items off): not read, the saved value stays
                autoField(field, check = { if (Prefs.parseSellAt(field.text.toString()) == null) getString(R.string.err_sell_at) else null }) {
                    val v = Prefs.parseSellAt(field.text.toString()) ?: return@autoField
                    saveForgeChange { it.copy(settings = it.settings.copy(sellAt = v)) }
                }
                val row = labeledField(getString(R.string.lbl_sell_at), field)
                val note = Ui.note(this, getString(R.string.tip_sell_at))
                fun enable(on: Boolean) {
                    field.isEnabled = on
                    row.alpha = if (on) 1f else 0.5f
                    note.alpha = if (on) 1f else 0.5f
                    if (!on) markField(field, null)
                }
                enable(sw.isChecked)
                sw.setOnCheckedChangeListener { _, checked ->
                    enable(checked)
                    saveForgeChange { it.copy(settings = set(it.settings, checked)) }
                }
                cfg.addView(row, Ui.matchWrap())
                cfg.addView(note, Ui.matchWrap())
            } else {
                sw.setOnCheckedChangeListener { _, checked -> saveForgeChange { it.copy(settings = set(it.settings, checked)) } }
            }
        }

        cfg.addView(Ui.section(this, getString(R.string.sec_forge_limits)))
        val every = decimalField(fs.checkEverySec, blankHint = null)
        autoField(every, check = {
            val v = readDecimal(every)
            if (v == null || v < Prefs.FORGE_MIN_CHECK_EVERY) getString(R.string.err_check_every) else null
        }) {
            val v = readDecimal(every)?.takeIf { it >= Prefs.FORGE_MIN_CHECK_EVERY } ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(checkEverySec = v)) }
        }
        cfg.addView(labeledField(getString(R.string.lbl_check_every), every), Ui.matchWrap())
        val mins = decimalField(fs.maxMinutes, blankHint = getString(R.string.ph_no_limit))
        autoField(mins, check = {
            val v = readDecimal(mins)
            if (v == null || v < 0) getString(R.string.err_minutes) else null
        }) {
            val v = readDecimal(mins)?.takeIf { it >= 0 } ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(maxMinutes = v)) }
        }
        cfg.addView(labeledField(getString(R.string.lbl_max_minutes), mins), Ui.matchWrap())

        val tapHead = Ui.row(this)
        tapHead.addView(Ui.section(this, getString(R.string.sec_random)).apply { setPadding(0, 0, 0, 0) })
        tapHead.addView(Ui.infoBtn(this) { Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_forge_tap_help) })
        // 4 dp (was 14 dp): the 48 dp info button already adds the room above the heading
        cfg.addView(tapHead, Ui.matchWrap(Ui.dp(this, 4f)))
        cfg.addView(MaterialSwitch(this).apply {
            setText(R.string.opt_random_delay)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = f.randomDelay
            setOnCheckedChangeListener { _, on -> saveForgeChange { it.copy(randomDelay = on) } }
        }, Ui.matchWrap())
        cfg.addView(MaterialSwitch(this).apply {
            setText(R.string.opt_random_offset)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = f.randomOffset
            setOnCheckedChangeListener { _, on -> saveForgeChange { it.copy(randomOffset = on) } }
        }, Ui.matchWrap())

        cfg.addView(Ui.note(this, getString(R.string.hint_autosave)), Ui.matchWrap(Ui.dp(this, 8f)))
        return cfg
    }

    /** A number field for seconds / minutes (decimals allowed, "," or "."); 0 shows as blank when [blankHint] is set. */
    private fun decimalField(value: Double, blankHint: String?): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        setText(if (value <= 0 && blankHint != null) "" else IdleForgeBot.g(value))
        setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
        setHintTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
        if (blankHint != null) hint = blankHint
        maxLines = 1
        gravity = Gravity.END or Gravity.CENTER_VERTICAL      // number fields are right-aligned
    }

    /** Seconds / minutes typed in [f]: blank = 0, "," or "." as the decimal mark; null when not a number. */
    private fun readDecimal(f: EditText): Double? {
        val t = f.text.toString().trim().replace(',', '.')
        return if (t.isEmpty()) 0.0 else t.toDoubleOrNull()?.takeIf { it.isFinite() }
    }

    // ------------------------------------------------------------------ Autosave (settings tab)
    /** Registers [edit] for autosave: checked and saved when it loses the focus or on IME Done, on Start, on a tab /
     *  tool / section change and when the screen is left. */
    private fun autoField(edit: EditText, check: () -> String?, save: () -> Unit) {
        val f = AutoField(edit, check, save)
        autoFields.add(f)
        edit.setOnFocusChangeListener { _, hasFocus -> if (!hasFocus) commitField(f, showError = true) }
        edit.setOnEditorActionListener { _, action, _ ->
            if (action == EditorInfo.IME_ACTION_DONE) commitField(f, showError = true)
            false   // the IME still closes as usual
        }
        // typing again removes the red mark; it comes back on the next check if still wrong
        edit.doAfterTextChanged { if (edit.error != null || edit.backgroundTintList != null) markField(edit, null) }
    }

    /** Checks and saves one field; false when it is invalid (then not saved, red when [showError]). */
    private fun commitField(f: AutoField, showError: Boolean): Boolean {
        if (!f.edit.isEnabled) return true
        val err = f.check()
        if (err != null) {
            if (showError) markField(f.edit, err)
            return false
        }
        if (f.edit.error != null) markField(f.edit, null)
        f.save()
        return true
    }

    /** Saves every valid field on screen; returns the first invalid one (screen order), or null when all are valid. */
    private fun flushSettings(showErrors: Boolean): EditText? {
        var first: EditText? = null
        for (f in autoFields.toList()) {
            if (!commitField(f, showErrors) && first == null) first = f.edit
        }
        return first
    }

    /** The error look of a field: its error text and a red underline ([err] null = normal again). */
    private fun markField(e: EditText, err: String?) {
        e.error = err
        e.backgroundTintList = if (err != null) ColorStateList.valueOf(Ui.color(this, R.color.err_red)) else null
    }

    /** Scrolls to [e], focuses it (its error shows) and opens the keyboard. */
    private fun focusField(e: EditText) {
        e.requestFocus()
        contentScroll.post {
            val r = Rect()
            e.getDrawingRect(r)
            contentScroll.offsetDescendantRectToMyCoords(e, r)
            contentScroll.smoothScrollTo(0, (r.top - Ui.dp(this, 48f)).coerceAtLeast(0))
            getSystemService(InputMethodManager::class.java)?.showSoftInput(e, InputMethodManager.SHOW_IMPLICIT)
        }
    }

    /** The inline error of a count field (item Max, Max refreshes, Skystone budget), or null when valid. */
    private fun badLimitText(f: EditText): String? =
        if (parseCount(f) == null) getString(R.string.err_count) else null

    /** A count typed in [f] (commas allowed, blank = 0 = no limit); null when invalid. */
    private fun parseCount(f: EditText): Int? =
        Fmt.parseNumber(f.text.toString())?.takeIf { it in 0..Int.MAX_VALUE.toLong() }?.toInt()

    private fun Limits.withMax(item: Item, v: Int): Limits = when (item) {
        Item.COVENANT -> copy(maxCovenant = v)
        Item.MYSTIC -> copy(maxMystic = v)
        Item.FRIENDSHIP -> copy(maxFriendship = v)
    }

    /** Saves one Secret Shop change on top of the stored settings (theme, sound, language... stay as stored).
     *  A changed refresh / Skystone limit needs the "no limit" question again (asked on Start). */
    private fun saveShop(change: (io.github.maiduchung2004.arkysuite.core.bot.Settings) ->
            io.github.maiduchung2004.arkysuite.core.bot.Settings) {
        val prev = Prefs.load(this)
        val next = change(prev)
        if (next == prev) return
        Prefs.save(this, next)
        if (next.limits.maxRefreshes != prev.limits.maxRefreshes || next.limits.skystoneBudget != prev.limits.skystoneBudget) {
            Prefs.setNoLimitConfirmed(this, false)
        }
    }

    /** Saves one Idle Forge change on top of the stored Idle Forge settings. */
    private fun saveForgeChange(change: (Prefs.Forge) -> Prefs.Forge) {
        val prev = Prefs.loadForge(this)
        val next = change(prev)
        if (next != prev) Prefs.saveForge(this, next)
    }

    /** Start: every field is checked and saved first; an invalid one gets the focus and Start stops there. Secret
     *  Shop without any refresh / Skystone limit asks msg_no_limit once (stored as no_limit_confirmed). */
    private fun onStartTapped() {
        val bad = flushSettings(showErrors = true)
        if (bad != null) {
            focusField(bad)
            Toast.makeText(this, R.string.err_field_focus, Toast.LENGTH_SHORT).show()
            return
        }
        if (Prefs.tool(this) == Tool.SECRET_SHOP && !Prefs.load(this).limits.hasRefreshLimit &&
            !Prefs.noLimitConfirmed(this)) {
            AlertDialog.Builder(this)
                .setTitle(R.string.title_no_limit)
                .setMessage(R.string.msg_no_limit)
                .setPositiveButton(R.string.btn_continue) { _, _ ->
                    Prefs.setNoLimitConfirmed(this, true)
                    startOverlay()
                }
                .setNegativeButton(R.string.btn_cancel, null)
                .show()
            return
        }
        startOverlay()
    }

    private fun renderLogTab() {
        val runId = shownRun()
        if (runId != null) {
            // An older run opened from History: say which one, with a way back to the latest run.
            val bar = Ui.row(this)
            bar.addView(Ui.body(this, getString(R.string.log_viewing_run, RunLogs.shortTime(runId)), 13.5f).apply {
                typeface = Typeface.DEFAULT_BOLD
            }, Ui.weight())
            bar.addView(Ui.button(this, getString(R.string.btn_latest_run), outlined = true) {
                shownRunId = null
                renderTab()
            })
            contentCol.addView(bar, Ui.matchWrap())
        }
        val actions = Ui.row(this)
        actions.addView(Ui.button(this, getString(R.string.btn_copy_log), outlined = true) {
            if (logLines.isEmpty()) {
                Toast.makeText(this, R.string.log_empty, Toast.LENGTH_SHORT).show()
            } else {
                val cm = getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText("Arkysuite log", logLines.joinToString("\n")))
                Toast.makeText(this, R.string.log_copied, Toast.LENGTH_SHORT).show()
            }
        }, Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 8f) })
        actions.addView(Ui.button(this, getString(if (runId != null) R.string.btn_share_run else R.string.btn_share_diag),
            outlined = true) {
            // the run shown: the pick, else this tool's latest run (never the other tool's)
            val id = shownRun() ?: RunFiles.latestRunId(this, Prefs.tool(this))
            if (id == null) Toast.makeText(this, R.string.nothing_to_share, Toast.LENGTH_SHORT).show()
            else Screens.shareRun(this, id)
        }, Ui.weight())
        contentCol.addView(actions, Ui.matchWrap(if (runId != null) Ui.dp(this, 4f) else 0))

        val card = Ui.card(this)
        logView = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f)
            typeface = Typeface.MONOSPACE
            setLineSpacing(Ui.dp(this@MainActivity, 4f).toFloat(), 1f)
        }
        card.addView(logView, Ui.matchWrap())
        contentCol.addView(card, Ui.matchWrap(Ui.dp(this, 10f)))
        refreshLogView()
    }

    /** The run picked from History (null = the selected tool's latest run). A pick from History is dropped once a new session has
     *  started or its log is gone (pruned, or diagnostics deleted). */
    private fun shownRun(): String? {
        val id = shownRunId ?: return null
        if (LiveLog.runCount != shownRunCount || !RunFiles.hasLog(this, id)) shownRunId = null
        return shownRunId
    }

    /** Opens the Log tab on [runId] (a History card); a run whose log was pruned only shows log_run_deleted. */
    private fun openRunLog(runId: String?) {
        if (!RunFiles.hasLog(this, runId)) {
            Toast.makeText(this, getString(R.string.log_run_deleted,
                RunFiles.LOG_KEEP_RUNS.toString()), Toast.LENGTH_LONG).show()
            return
        }
        shownRunId = RunLogs.shownRun(runId, RunFiles.latestRunId(this, Prefs.tool(this)))
        shownRunCount = LiveLog.runCount
        currentTab = Tab.LOG
        updateBottomBar()
        renderTab()
    }

    /** Fills the Log tab's single TextView: the run opened from History, else the selected tool's latest run (its
     *  live lines while that run is the one in [LiveLog], else its log file). Another tool's run is never shown. */
    private fun refreshLogView() {
        val v = logView ?: return
        val picked = shownRunId
        val runId = shownRun()
        if (picked != null && runId == null) {      // the pick was dropped: draw the tab again without its header
            renderTab()
            return
        }
        val id = runId ?: RunFiles.latestRunId(this, Prefs.tool(this))
        val live = if (runId == null) LiveLog.snapshot(id) else emptyList()
        logLines = if (live.isNotEmpty()) live else RunFiles.readLog(this, id, 200)
        if (logLines.isEmpty()) {
            v.text = getString(R.string.log_empty)
            v.typeface = Typeface.DEFAULT
            v.setTextColor(Ui.color(this, R.color.arky_muted))
            return
        }
        v.typeface = Typeface.MONOSPACE
        v.setTextColor(Ui.color(this, R.color.arky_fg))
        val sb = SpannableStringBuilder()
        for ((i, line) in logLines.withIndex()) {
            if (i > 0) sb.append('\n')
            val start = sb.length
            sb.append(line)
            val colorRes = when {
                line.contains("[ERROR]") -> R.color.err_red
                line.contains("[WARN]") -> R.color.warn_amber
                line.contains("[BUY]") -> R.color.arky_primary
                line.contains("[DONE]") -> R.color.ok_green
                else -> continue
            }
            sb.setSpan(ForegroundColorSpan(Ui.color(this, colorRes)), start, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        v.text = sb
        // the live / latest log follows its newest line; a run opened from History starts at the top, where its
        // "Run of ..." header and the Latest run button are
        if (runId == null) contentScroll.post { contentScroll.fullScroll(View.FOCUS_DOWN) }
        else contentScroll.post { contentScroll.scrollTo(0, 0) }
    }

    private fun renderHistoryTab() {
        val tool = Prefs.tool(this)
        val rows = RunFiles.readHistory(this, 20, tool)
        val head = Ui.row(this)
        head.addView(Ui.body(this, "${getString(R.string.sec_history)} (${rows.size})", 15f).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, Ui.weight())
        if (rows.isNotEmpty()) {
            head.addView(Ui.button(this, getString(R.string.btn_clear_history), outlined = true) {
                AlertDialog.Builder(this)
                    .setMessage(R.string.msg_clear_history)
                    .setPositiveButton(R.string.btn_ok) { _, _ ->
                        RunFiles.clearHistory(this, tool)
                        shownRunId = null
                        Toast.makeText(this, R.string.history_cleared, Toast.LENGTH_SHORT).show()
                        renderTab()
                    }
                    .setNegativeButton(R.string.btn_cancel, null)
                    .show()
            })
        }
        contentCol.addView(head, Ui.matchWrap())

        if (rows.isEmpty()) {
            val empty = Ui.card(this)
            empty.addView(Ui.note(this, getString(R.string.hist_empty)))
            contentCol.addView(empty, Ui.matchWrap(Ui.dp(this, 8f)))
            return
        }
        for (r in rows) {
            contentCol.addView(historyCard(r), Ui.matchWrap(Ui.dp(this, 8f)))
        }
    }

    private fun formatStopReason(r: Map<String, String>): Pair<String, Boolean> {
        val reasonKey = r["stop_reason"] ?: ""
        val rs = StopReason.entries.firstOrNull { it.key == reasonKey }
        // A row keeps only the reason key: Idle Forge reasons whose text names a button / screen / zone get a short
        // pill text without it; the others get the arguments the row (or the bot's constants) still knows.
        val pill = when (rs) {
            StopReason.FORGE_SCREEN_CHANGED -> R.string.hist_forge_screen_changed
            StopReason.FORGE_FORBIDDEN_TAP -> R.string.hist_forge_forbidden_tap
            StopReason.FORGE_UNEXPECTED -> R.string.hist_forge_unexpected
            StopReason.FORGE_NO_EFFECT -> R.string.hist_forge_no_effect
            StopReason.FORGE_POPUP_STUCK -> R.string.hist_forge_popup_stuck
            StopReason.FORGE_SELL_NOT_LESS -> R.string.hist_forge_sell_not_less
            else -> 0
        }
        val args = when (rs) {
            StopReason.MAX_REFRESHES -> listOf(r["refreshes"]?.toLongOrNull()?.let { Fmt.number(it) } ?: "-")
            // the running time of the row (0.1 min), not cut to whole minutes ("Stop after" 0.5 -> 0.5, not 0)
            StopReason.FORGE_TIME_UP -> listOf(r["minutes"]?.toDoubleOrNull()?.let { IdleForgeBot.g(it) } ?: "-")
            StopReason.FORGE_UNKNOWN_SCREEN -> listOf(IdleForgeBot.g(IdleForgeBot.UNKNOWN_WAIT / 1000.0))
            StopReason.FORGE_CHALLENGE_STUCK -> listOf(IdleForgeBot.g(IdleForgeBot.CHALLENGE_RUN_MAX / 1000.0))
            StopReason.FORGE_FEVER_IGNORED_TIRED -> listOf(IdleForgeBot.FEVER_TIRED_MISSES.toString())
            else -> emptyList()
        }
        val text = runCatching {
            if (pill != 0) getString(pill)
            else if (rs != null) Strings.stop(this, rs, args).substringBefore(" (").substringBefore(":").take(54) else reasonKey
        }.getOrDefault(reasonKey)
        return text to (rs?.isError == true)
    }

    /** The history "minutes" column ("12.5") as a localized duration (dur_hm / dur_ms / dur_s); raw text if odd. */
    private fun runDuration(r: Map<String, String>): String {
        val raw = r["minutes"] ?: return "-"
        val mins = raw.toDoubleOrNull() ?: return raw
        return Strings.duration(this, (mins * 60_000).toLong())
    }

    private fun lastRunLocalized(): String? {
        val tool = Prefs.tool(this)
        val r = RunFiles.readHistory(this, 1, tool).firstOrNull() ?: return Prefs.lastRun(this, tool)
        // a column older rows do not have (e.g. "requests") reads as "": shown as 0
        fun n(k: String) = r[k]?.toLongOrNull()?.let { Fmt.number(it) } ?: (r[k]?.takeIf { it.isNotBlank() } ?: "0")
        val (reason, _) = formatStopReason(r)
        if (tool == Tool.IDLE_FORGE) {
            return getString(R.string.log_forge_summary, n("sold"), n("upgrades"), n("fevers"), n("challenges"),
                n("challenge_fails"), n("missions"), n("requests"), runDuration(r)) + "\n" + reason
        }
        val summary = getString(R.string.log_summary, n("refreshes"), n("skystone_spent"), n("gold_spent"),
            n("covenant"), n("mystic"), n("friendship"), runDuration(r))
        return "$summary\n$reason"
    }

    private fun historyCard(r: Map<String, String>): View {
        fun n(k: String) = r[k]?.toLongOrNull()?.let { Fmt.number(it) } ?: (r[k]?.takeIf { it.isNotBlank() } ?: "-")
        val (reason, isErr) = formatStopReason(r)
        val runId = r["started"]
        val started = runId?.let { RunLogs.shortTime(it) } ?: "-"

        val card = Ui.card(this)
        val top = Ui.row(this)
        top.addView(Ui.body(this, "$started · ${runDuration(r)}", 13.5f).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, Ui.weight())
        top.addView(Ui.pill(this, reason,
            if (isErr) R.color.arky_warn_bg else R.color.arky_ok_bg,
            if (isErr) R.color.err_red else R.color.ok_green))
        card.addView(top, Ui.matchWrap())

        val metrics = if (Tool.of(r["tool"]) == Tool.IDLE_FORGE) {
            getString(R.string.hist_row_forge, n("sold"), n("upgrades"), n("fevers"), n("challenges"), n("missions"),
                n("requests"))
        } else getString(R.string.hist_row, n("refreshes"), n("skystone_spent"), n("covenant"), n("mystic"),
            n("friendship"))
        card.addView(Ui.note(this, metrics), Ui.matchWrap(Ui.dp(this, 4f)))
        val unv = r["unverified"]?.toIntOrNull() ?: 0
        if (unv > 0) {
            card.addView(Ui.note(this, getString(R.string.hist_unverified, unv.toString())).apply {
                setTextColor(Ui.color(this@MainActivity, R.color.warn_amber))
            })
        }
        // Tap: this run's log on the Log tab. Only the last LOG_KEEP_RUNS logs are kept; an older card still answers
        // the tap (log_run_deleted) but has no "View log" text.
        val hasLog = RunFiles.hasLog(this, runId)
        if (hasLog) {
            card.addView(TextView(this).apply {
                setText(R.string.hist_view_log)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_primary))
                typeface = Typeface.DEFAULT_BOLD
                gravity = Gravity.END
            }, Ui.matchWrap(Ui.dp(this, 2f)))
        }
        Ui.tappableCard(card, if (hasLog) getString(R.string.hist_view_log) else null) { openRunLog(runId) }
        return card
    }

    // ------------------------------------------------------------------ Helpers
    private fun numberField(value: Int): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_PHONE
        setText(if (value > 0) Fmt.number(value.toLong()) else "")
        setTextColor(dimWhenDisabled(Ui.color(this@MainActivity, R.color.arky_fg)))
        setHintTextColor(dimWhenDisabled(Ui.color(this@MainActivity, R.color.arky_muted)))
        hint = getString(R.string.ph_no_limit)
        maxLines = 1
        gravity = Gravity.END or Gravity.CENTER_VERTICAL      // a column of numbers lines up on the right
    }

    /** [color] while enabled, 38 % of it while disabled (a field of an item switched off looks greyed out). */
    private fun dimWhenDisabled(color: Int): ColorStateList = ColorStateList(
        arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf()),
        intArrayOf((color and 0x00FFFFFF) or 0x61000000, color))

    private fun labeledField(label: String, field: View): LinearLayout = Ui.row(this).apply {
        addView(Ui.body(this@MainActivity, label), Ui.weight())
        addView(field, LinearLayout.LayoutParams(Ui.dp(this@MainActivity, 120f), ViewGroup.LayoutParams.WRAP_CONTENT))
    }

    private fun updateSkyEquiv() {
        val text = Screens.skyEquiv(this, maxRefreshesField?.text?.toString() ?: "", budgetField?.text?.toString() ?: "")
        skyEquivView?.text = text ?: ""
        skyEquivView?.visibility = if (text != null) View.VISIBLE else View.GONE
    }

    private fun permRow(card: LinearLayout, label: Int, ok: Boolean) {
        val row = Ui.row(this)
        row.addView(Ui.body(this, getString(label)), Ui.weight())
        if (ok) {
            row.addView(TextView(this).apply {
                text = getString(R.string.perm_ok)
                textSize = 17f
                setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
            })
        } else {
            row.addView(Ui.button(this, getString(R.string.btn_fix), outlined = true) {
                startActivity(Intent(this, OnboardingActivity::class.java))
            })
        }
        card.addView(row, Ui.matchWrap())
    }

    /** Bring the game back in front after the panel opens. Its launch intent resumes the existing game task and makes
     *  the game send a window event, so the foreground gate sees it at once; moveTaskToBack alone would show the game
     *  with no event and the gate would keep our own screen (or the consent dialog) as the top window. */
    private fun showGame() {
        val launch = Prefs.lastGamePackage(this)?.let { runCatching { packageManager.getLaunchIntentForPackage(it) }.getOrNull() }
        if (launch != null && runCatching { startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.isSuccess) return
        moveTaskToBack(true)
    }

    private fun startOverlay() {
        if (!Perms.ready(this)) {
            startActivity(Intent(this, OnboardingActivity::class.java))
            return
        }
        if (OverlayService.running) {
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_SHORT).show()
            showGame()
            return
        }
        val mpm = getSystemService(MediaProjectionManager::class.java)
        val i = if (Build.VERSION.SDK_INT >= 34) {
            mpm.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
        } else mpm.createScreenCaptureIntent()
        captureLauncher.launch(i)
    }

    companion object {
        const val EXTRA_TEST_PACKAGE = "test_package"
        /** Intent action of the floating panel's settings button: open on the settings (Shop) tab. */
        const val ACTION_SETTINGS = "io.github.maiduchung2004.arkysuite.SETTINGS"
        private const val LOG_REFRESH_MS = 150L
    }
}
