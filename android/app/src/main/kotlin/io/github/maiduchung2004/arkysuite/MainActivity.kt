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
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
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
import io.github.maiduchung2004.arkysuite.core.bot.StopReason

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

/** Main screen: Top Bar (tool name + PC toolbar actions + Menu), update banner, 3-tab Bottom Bar (Shop / Log / History). */
class MainActivity : AppCompatActivity() {

    private enum class Tab { SHOP, LOG, HISTORY }

    private var currentTab = Tab.SHOP
    private var permsExpanded = false
    private var advancedExpanded = false
    /** Opened by the floating panel's settings button: Save returns to the game, as the panel expects. */
    private var openedFromPanel = false

    private lateinit var root: LinearLayout
    private lateinit var soundBtn: ImageView
    private lateinit var themeBtn: ImageView
    private lateinit var updateBanner: LinearLayout
    private lateinit var updateText: TextView
    private lateinit var contentScroll: ScrollView
    private lateinit var contentCol: LinearLayout
    private val tabViews = mutableMapOf<Tab, Pair<View, TextView>>()

    // Inline Shop settings references (kept while on SHOP tab)
    private val itemSwitches = mutableMapOf<Item, MaterialSwitch>()
    private val itemMaxFields = mutableMapOf<Item, EditText>()
    private var maxRefreshesField: EditText? = null
    private var budgetField: EditText? = null
    private var skyEquivView: TextView? = null
    private var randomDelaySwitch: MaterialSwitch? = null
    private var randomOffsetSwitch: MaterialSwitch? = null
    private var packagesField: EditText? = null
    private var topAppView: TextView? = null

    // Log tab: one TextView updated in place (coalesced), instead of one view per line rebuilt per log line.
    private var logView: TextView? = null
    private var logLines: List<String> = emptyList()
    private var logRefreshPosted = false
    private val logRefresh = Runnable { logRefreshPosted = false; refreshLogView() }

    private val captureLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        val data = res.data
        if (res.resultCode == Activity.RESULT_OK && data != null) {
            val i = Intent(this, OverlayService::class.java)
                .setAction(OverlayService.ACTION_START)
                .putExtra(OverlayService.EXTRA_CODE, res.resultCode)
                .putExtra(OverlayService.EXTRA_DATA, data)
            ContextCompat.startForegroundService(this, i)
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_LONG).show()
            moveTaskToBack(true)
        } else {
            Toast.makeText(this, R.string.capture_denied, Toast.LENGTH_LONG).show()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        handleDebugExtras(intent)
        // A recreate (theme or language change) keeps the intent: restore the flag instead of reading it again,
        // or a later Save would send the app to the background unasked.
        openedFromPanel = savedInstanceState?.getBoolean(STATE_FROM_PANEL) ?: (intent?.action == ACTION_SETTINGS)
        buildShell()
        setContentView(root)
        checkUpdates(manual = false)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_FROM_PANEL, openedFromPanel)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleDebugExtras(intent)
        openedFromPanel = intent.action == ACTION_SETTINGS
        if (openedFromPanel) {
            // The panel's settings button: show the settings (Shop tab) from the top; onResume renders it.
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
                if (currentTab == Tab.LOG && !logRefreshPosted) {
                    logRefreshPosted = true
                    root.postDelayed(logRefresh, LOG_REFRESH_MS)
                }
            }
        }
        refreshTopBar()
        renderTab()
    }

    override fun onPause() {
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
            setPadding(Ui.dp(this@MainActivity, 12f), Ui.dp(this@MainActivity, 8f),
                Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 8f))
        }
        topBar.addView(TextView(this).apply {
            setText(R.string.tool_secret_shop)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = Typeface.DEFAULT_BOLD
            setPadding(Ui.dp(this@MainActivity, 4f), Ui.dp(this@MainActivity, 6f),
                Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 6f))
        })
        topBar.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))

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
            setPadding(Ui.dp(this@MainActivity, 14f), Ui.dp(this@MainActivity, 8f),
                Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 8f))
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
            setPadding(Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 4f),
                Ui.dp(this@MainActivity, 10f), Ui.dp(this@MainActivity, 4f))
            background = GradientDrawable().apply {
                cornerRadius = Ui.dp(this@MainActivity, 8f).toFloat()
                setStroke(Ui.dp(this@MainActivity, 1f), Ui.color(this@MainActivity, R.color.arky_gold_fg))
            }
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
                isClickable = true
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
                if (which == 0) Screens.shareLastRun(this) else UpdateChecker.openUrl(this, UpdateChecker.ISSUES_URL)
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
        val start = Ui.button(this, getString(R.string.btn_start_overlay)) { startOverlay() }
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

        // 3. Inline Items, Limits & Random Timing card
        val cfg = Ui.card(this)
        val itemsHead = Ui.row(this)
        itemsHead.addView(Ui.section(this, getString(R.string.box_items)).apply { setPadding(0, 0, 0, 0) })
        itemsHead.addView(Ui.infoBtn(this) { Screens.helpDialog(this, R.string.title_limits_help, R.string.msg_limits_help) })
        itemsHead.addView(View(this), Ui.weight())
        itemsHead.addView(Ui.note(this, getString(R.string.max_buys)))
        cfg.addView(itemsHead, Ui.matchWrap())
        itemSwitches.clear(); itemMaxFields.clear()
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
            itemSwitches[item] = sw
            val f = numberField(s.limits.maxFor(item)).apply {
                contentDescription = getString(caps.getValue(item))
                isEnabled = sw.isChecked
            }
            itemMaxFields[item] = f
            sw.setOnCheckedChangeListener { _, checked -> f.isEnabled = checked }
            val r = Ui.row(this)
            r.addView(Ui.itemIcon(this, Ui.itemIconRes(item), 24f, 8f))
            r.addView(sw, Ui.weight())
            r.addView(f, LinearLayout.LayoutParams(Ui.dp(this, 100f), ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
            cfg.addView(r, Ui.matchWrap())
        }

        cfg.addView(Ui.section(this, getString(R.string.sec_refresh)))
        maxRefreshesField = numberField(s.limits.maxRefreshes)
        cfg.addView(labeledField(getString(R.string.lim_max_refreshes), maxRefreshesField!!), Ui.matchWrap())
        budgetField = numberField(s.limits.skystoneBudget)
        cfg.addView(labeledField(getString(R.string.skystone_budget), budgetField!!), Ui.matchWrap())
        skyEquivView = Ui.note(this, "")
        cfg.addView(skyEquivView)
        maxRefreshesField!!.doAfterTextChanged { updateSkyEquiv() }
        budgetField!!.doAfterTextChanged { updateSkyEquiv() }
        updateSkyEquiv()

        val tapHead = Ui.row(this)
        tapHead.addView(Ui.section(this, getString(R.string.sec_random)).apply { setPadding(0, 0, 0, 0) })
        tapHead.addView(Ui.infoBtn(this) { Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tap_help) })
        cfg.addView(tapHead, Ui.matchWrap(Ui.dp(this, 14f)))
        randomDelaySwitch = MaterialSwitch(this).apply {
            setText(R.string.opt_random_delay)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = s.randomDelay
        }
        randomOffsetSwitch = MaterialSwitch(this).apply {
            setText(R.string.opt_random_offset)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = s.randomOffset
        }
        cfg.addView(randomDelaySwitch, Ui.matchWrap())
        cfg.addView(randomOffsetSwitch, Ui.matchWrap())

        cfg.addView(Ui.button(this, getString(R.string.btn_save)) { saveInlineSettings() },
            Ui.matchWrap(Ui.dp(this, 10f)))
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
        adv.addView(advHead, Ui.matchWrap())

        if (advancedExpanded) {
            adv.addView(Ui.body(this, getString(R.string.game_packages)), Ui.matchWrap(Ui.dp(this, 10f)))
            packagesField = EditText(this).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                setText(s.gamePackages.joinToString("\n"))
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                minLines = 2
                hint = DEFAULT_GAME_PACKAGES.joinToString("\n")
            }
            adv.addView(packagesField, Ui.matchWrap())
            adv.addView(Ui.note(this, getString(R.string.game_packages_hint)))
            topAppView = Ui.note(this, "")
            adv.addView(Ui.button(this, getString(R.string.btn_show_top_app), outlined = true) {
                topAppView?.text = getString(R.string.look_top_app,
                    A11yForegroundGate.topPackage() ?: getString(R.string.top_app_none))
            }, Ui.matchWrap(Ui.dp(this, 6f)))
            adv.addView(topAppView)

            adv.addView(Ui.section(this, getString(R.string.sec_diag)))
            val diagRow = Ui.row(this)
            diagRow.addView(Ui.button(this, getString(R.string.btn_share_diag), outlined = true) { Screens.shareLastRun(this) },
                Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 6f) })
            diagRow.addView(Ui.button(this, getString(R.string.btn_delete_diag), outlined = true) {
                RunFiles.deleteDiagnostics(this)
                Toast.makeText(this, R.string.diag_deleted, Toast.LENGTH_SHORT).show()
            }, Ui.weight())
            adv.addView(diagRow, Ui.matchWrap())

            adv.addView(Ui.section(this, getString(R.string.sec_about)))
            adv.addView(Ui.body(this, "${getString(R.string.app_name)} · ${getString(R.string.about_version, BuildConfig.VERSION_NAME)}"))
            adv.addView(Ui.note(this, getString(R.string.about_unofficial)))
            adv.addView(Ui.note(this, getString(R.string.about_license)))
            adv.addView(Ui.button(this, getString(R.string.btn_risk_notice), outlined = true) { Screens.showRisk(this) },
                Ui.matchWrap(Ui.dp(this, 6f)))
        } else {
            packagesField = null
        }
        contentCol.addView(adv, Ui.matchWrap(Ui.dp(this, 10f)))
    }

    private fun renderLogTab() {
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
        actions.addView(Ui.button(this, getString(R.string.btn_share_diag), outlined = true) { Screens.shareLastRun(this) },
            Ui.weight())
        contentCol.addView(actions, Ui.matchWrap())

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

    /** Fills the Log tab's single TextView: the live lines of the running session, else the last run's log file. */
    private fun refreshLogView() {
        val v = logView ?: return
        val live = LiveLog.snapshot()
        logLines = if (live.isNotEmpty()) live else RunFiles.readLatestLog(this, 200)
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
        contentScroll.post { contentScroll.fullScroll(View.FOCUS_DOWN) }
    }

    private fun renderHistoryTab() {
        val rows = RunFiles.readHistory(this, 20)
        val head = Ui.row(this)
        head.addView(Ui.body(this, "${getString(R.string.sec_history)} (${rows.size})", 15f).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, Ui.weight())
        if (rows.isNotEmpty()) {
            head.addView(Ui.button(this, getString(R.string.btn_clear_history), outlined = true) {
                AlertDialog.Builder(this)
                    .setMessage(R.string.msg_clear_history)
                    .setPositiveButton(R.string.btn_ok) { _, _ ->
                        RunFiles.clearHistory(this)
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
        val args = if (rs == StopReason.MAX_REFRESHES) {
            listOf(r["refreshes"]?.toLongOrNull()?.let { Fmt.number(it) } ?: "-")
        } else emptyList()
        val text = runCatching {
            if (rs != null) Strings.stop(this, rs, args).substringBefore(" (").substringBefore(":").take(54) else reasonKey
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
        val r = RunFiles.readHistory(this, 1).firstOrNull() ?: return Prefs.lastRun(this)
        fun n(k: String) = r[k]?.toLongOrNull()?.let { Fmt.number(it) } ?: (r[k] ?: "0")
        val (reason, _) = formatStopReason(r)
        val summary = getString(R.string.log_summary, n("refreshes"), n("skystone_spent"), n("gold_spent"),
            n("covenant"), n("mystic"), n("friendship"), runDuration(r))
        return "$summary\n$reason"
    }

    private fun historyCard(r: Map<String, String>): View {
        fun n(k: String) = r[k]?.toLongOrNull()?.let { Fmt.number(it) } ?: (r[k] ?: "-")
        val (reason, isErr) = formatStopReason(r)
        val started = r["started"]?.let { s ->
            if (s.length >= 13) "${s.substring(6, 8)}/${s.substring(4, 6)} ${s.substring(9, 11)}:${s.substring(11, 13)}" else s
        } ?: "-"

        val card = Ui.card(this)
        val top = Ui.row(this)
        top.addView(Ui.body(this, "$started · ${runDuration(r)}", 13.5f).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, Ui.weight())
        top.addView(Ui.pill(this, reason,
            if (isErr) R.color.arky_warn_bg else R.color.arky_ok_bg,
            if (isErr) R.color.err_red else R.color.ok_green))
        card.addView(top, Ui.matchWrap())

        val metrics = getString(R.string.hist_row, n("refreshes"), n("skystone_spent"), n("covenant"), n("mystic"),
            n("friendship"))
        card.addView(Ui.note(this, metrics), Ui.matchWrap(Ui.dp(this, 4f)))
        val unv = r["unverified"]?.toIntOrNull() ?: 0
        if (unv > 0) {
            card.addView(Ui.note(this, getString(R.string.hist_unverified, unv.toString())).apply {
                setTextColor(Ui.color(this@MainActivity, R.color.warn_amber))
            })
        }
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

    private fun saveInlineSettings() {
        val bad = mutableListOf<String>()
        fun parse(f: EditText?, label: Int): Int {
            val v = Fmt.parseNumber(f?.text?.toString() ?: "")
            if (v == null || v !in 0..Int.MAX_VALUE.toLong()) { bad.add(getString(label)); return 0 }
            return v.toInt()
        }
        val prev = Prefs.load(this)
        val targets = Item.entries.filter { itemSwitches[it]?.isChecked == true }.toSet()
        // A switched-off item keeps its stored limit: its Max field is not read, so bad or blank text there
        // neither blocks Save nor turns into 0 (no limit).
        fun cap(item: Item, label: Int): Int =
            if (item in targets) parse(itemMaxFields[item], label) else prev.limits.maxFor(item)
        val limits = Limits(
            maxCovenant = cap(Item.COVENANT, R.string.lim_max_covenant),
            maxMystic = cap(Item.MYSTIC, R.string.lim_max_mystic),
            maxFriendship = cap(Item.FRIENDSHIP, R.string.lim_max_friendship),
            maxRefreshes = parse(maxRefreshesField, R.string.lim_max_refreshes),
            skystoneBudget = parse(budgetField, R.string.skystone_budget),
        )
        if (bad.isNotEmpty()) {
            AlertDialog.Builder(this)
                .setTitle(R.string.title_bad_limits)
                .setMessage(getString(R.string.msg_bad_limits) + "\n• " + bad.joinToString("\n• "))
                .setPositiveButton(R.string.btn_ok, null)
                .show()
            return
        }
        val pkgs = packagesField?.let { GamePackages.parse(it.text.toString()).ifEmpty { DEFAULT_GAME_PACKAGES } }
            ?: prev.gamePackages
        val updated = prev.copy(
            targets = targets,
            limits = limits,
            randomDelay = randomDelaySwitch?.isChecked ?: prev.randomDelay,
            randomOffset = randomOffsetSwitch?.isChecked ?: prev.randomOffset,
            gamePackages = pkgs,
        )
        if (!limits.hasRefreshLimit) {
            AlertDialog.Builder(this)
                .setTitle(R.string.title_no_limit)
                .setMessage(R.string.msg_no_limit)
                .setPositiveButton(R.string.btn_continue) { _, _ -> commitSettings(updated, noLimitConfirmed = true) }
                .setNegativeButton(R.string.btn_cancel, null)
                .show()
            return
        }
        commitSettings(updated, noLimitConfirmed = false)
    }

    private fun commitSettings(s: io.github.maiduchung2004.arkysuite.core.bot.Settings, noLimitConfirmed: Boolean) {
        Prefs.save(this, s)
        Prefs.setNoLimitConfirmed(this, noLimitConfirmed)
        Toast.makeText(this, R.string.saved, Toast.LENGTH_SHORT).show()
        if (openedFromPanel) {
            openedFromPanel = false
            moveTaskToBack(true)   // back to the game, where the panel waits
        }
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

    private fun startOverlay() {
        if (!Perms.ready(this)) {
            startActivity(Intent(this, OnboardingActivity::class.java))
            return
        }
        if (OverlayService.running) {
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_SHORT).show()
            moveTaskToBack(true)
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
        private const val STATE_FROM_PANEL = "opened_from_panel"
        private const val LOG_REFRESH_MS = 150L
    }
}
