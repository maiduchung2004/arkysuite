package io.github.maiduchung2004.arkysuite

import android.Manifest
import android.animation.ValueAnimator
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import io.github.maiduchung2004.arkysuite.core.bot.AccessibilityState
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.graphics.drawable.RippleDrawable
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.DocumentsContract
import android.provider.Settings
import android.text.InputType
import android.text.Layout
import android.text.TextUtils
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.AbsoluteSizeSpan
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.animation.PathInterpolator
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.content.ContextCompat
import androidx.core.graphics.createBitmap
import androidx.core.view.GravityCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isNotEmpty
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat.AccessibilityActionCompat
import androidx.core.widget.doAfterTextChanged
import androidx.drawerlayout.widget.DrawerLayout
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.button.MaterialButton
import com.google.android.material.materialswitch.MaterialSwitch
import io.github.maiduchung2004.arkysuite.core.battle.BattleSettings
import io.github.maiduchung2004.arkysuite.core.bot.DEFAULT_GAME_PACKAGES
import io.github.maiduchung2004.arkysuite.core.bot.ForegroundGate
import io.github.maiduchung2004.arkysuite.core.bot.GamePackages
import io.github.maiduchung2004.arkysuite.core.bot.Item
import io.github.maiduchung2004.arkysuite.core.bot.Limits
import io.github.maiduchung2004.arkysuite.core.bot.OverlayStartOutcome
import io.github.maiduchung2004.arkysuite.core.bot.REFRESH_COST
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.ToolRules
import io.github.maiduchung2004.arkysuite.core.forge.ForgeServers
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthBot
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthSettings
import io.github.maiduchung2004.arkysuite.core.labyrinth.LabyrinthStats
import io.github.maiduchung2004.arkysuite.core.text.LastRunText
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.NumFmt
import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import java.io.File
import kotlin.math.ceil
import kotlin.math.roundToInt

object Perms {
    fun overlay(ctx: Context) = Settings.canDrawOverlays(ctx)
    fun a11y() = TapService.current() != null
    fun notifications(ctx: Context) = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    fun risk(ctx: Context) = Prefs.riskAccepted(ctx)
    fun dnd(ctx: Context) = ctx.getSystemService(android.app.NotificationManager::class.java)
        ?.isNotificationPolicyAccessGranted == true

    fun ready(ctx: Context) = risk(ctx) && overlay(ctx) && ToolRules.mayRun(Prefs.tool(ctx).needsAccessibility, a11y())
}

class MainActivity : AppCompatActivity() {

    private enum class Tab { SHOP, LOG, HISTORY }

    private var currentTab = Tab.SHOP
    private var permsExpanded = false
    private var captureConnection = 0L
    private var pendingStartRequest = 0L
    private var pendingStartAt = 0L
    private var overlayNote: TextView? = null
    private val permissionsChanged = Runnable {
        if (currentTab == Tab.SHOP) {
            renderPermissions()
            if (OverlayService.closing || !OverlayService.panelAttached) overlayNote?.visibility = View.GONE
        }
    }
    private var advancedExpanded = false

    private lateinit var root: LinearLayout
    private lateinit var drawer: DrawerLayout
    private lateinit var drawerCol: LinearLayout
    private val closeDrawerOnBack = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() = drawer.closeDrawer(GravityCompat.START)
    }
    private lateinit var soundBtn: ImageView
    private lateinit var themeBtn: ImageView
    private lateinit var updateBanner: LinearLayout
    private lateinit var updateText: TextView
    private lateinit var noticeStrip: NoticeStrip
    private lateinit var contentScroll: ScrollView
    private lateinit var contentCol: LinearLayout
    private class TabButton(val indicator: View, val icon: ImageView, val label: TextView)
    private val tabViews = mutableMapOf<Tab, TabButton>()

    private var topAppView: TextView? = null
    private lateinit var toolTitle: TextView

    private class AutoField(val edit: EditText, val check: () -> String?, val save: () -> Unit)

    private val autoFields = mutableListOf<AutoField>()

    private var draftPagesCache: DraftPages? = null
    private val draftPages: DraftPages
        get() = draftPagesCache ?: DraftPages(
            this,
            contentCol,
            { OverlayService.runningTool.let { it != null && it != Tool.DRAFT_HELPER } },
            { startOverlay() },
        ).also { draftPagesCache = it }
    private var appliedLocale = ""

    private var logView: TextView? = null
    private var logEmptyView: TextView? = null
    private var logLines: List<String> = emptyList()
    private var logViewRun: String? = null
    private var logRefreshPosted = false
    private val logRefresh = Runnable { logRefreshPosted = false; refreshLogView() }
    private var shownRunId: String? = null
    private var shownRunCount = 0

    private val captureLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        val connection = captureConnection
        captureConnection = 0L
        val data = res.data
        if (res.resultCode == Activity.RESULT_OK && data != null) {
            if (OverlayService.closing) {
                Ui.toast(this, R.string.overlay_closing)
                return@registerForActivityResult
            }
            if (!Perms.overlay(this)) {
                if (currentTab == Tab.SHOP) renderPermissions()
                Ui.toast(this, R.string.err_overlay_permission, long = true)
                return@registerForActivityResult
            }
            if (!ToolRules.mayRun(Prefs.tool(this).needsAccessibility, TapService.connected(connection))) {
                Ui.toast(this, R.string.msg_a11y_interrupted, long = true)
                return@registerForActivityResult
            }
            val reqId = OverlayService.nextStartRequest()
            pendingStartRequest = reqId
            pendingStartAt = SystemClock.uptimeMillis()
            val i = Intent(this, OverlayService::class.java)
                .putExtra(OverlayService.EXTRA_CONNECTION, connection)
                .putExtra(OverlayService.EXTRA_START_REQUEST, reqId)
                .setAction(OverlayService.ACTION_START)
                .putExtra(OverlayService.EXTRA_CODE, res.resultCode)
                .putExtra(OverlayService.EXTRA_DATA, data)
            try {
                ContextCompat.startForegroundService(this, i)
            } catch (_: Exception) {
                pendingStartRequest = 0L
                Ui.toast(this, R.string.err_overlay_open, long = true)
            }
        } else {
            Ui.toast(this, R.string.capture_denied, long = true)
        }
    }

    private var pendingZip: File? = null
    private val saveZipLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        val zip = pendingZip?.takeIf { it.isFile }
        pendingZip = null
        when {
            uri == null -> BugReport.openIssue(this)
            zip != null -> BugReport.saveTo(this, zip, uri)
            else -> {
                ignoreErrors { DocumentsContract.deleteDocument(contentResolver, uri) }
                BugReport.openIssue(this)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        appliedLocale = resources.configuration.locales.toLanguageTags()
        captureConnection = savedInstanceState?.getLong("capture_connection") ?: 0L
        pendingStartRequest = savedInstanceState?.getLong(STATE_PENDING_START) ?: 0L
        if (pendingStartRequest != 0L) pendingStartAt = SystemClock.uptimeMillis()
        pendingZip = savedInstanceState?.getString(STATE_PENDING_ZIP)?.let(::File)
        savedInstanceState?.let { s ->
            currentTab = s.getString(STATE_TAB)?.let { n -> Tab.entries.firstOrNull { it.name == n } } ?: Tab.SHOP
            permsExpanded = s.getBoolean(STATE_PERMS_OPEN)
            advancedExpanded = s.getBoolean(STATE_ADVANCED_OPEN)
            shownRunId = s.getString(STATE_SHOWN_RUN)
            shownRunCount = s.getInt(STATE_SHOWN_RUN_COUNT)
        }
        askSending = AskSending(this, savedInstanceState)
        handleDebugExtras(intent)
        buildShell()
        setContentView(drawer)
        applyThemeFadeOverlay()
        onBackPressedDispatcher.addCallback(this, closeDrawerOnBack)
        savedInstanceState?.getBundle(STATE_REPORT_DIALOG)?.let { b ->
            val st = ReportDialog.State.fromBundle(b)
            showReportDialog(st)
        }
        checkUpdates(manual = false)
        ErrorReports.sendQueued(this)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        pendingZip?.let { outState.putString(STATE_PENDING_ZIP, it.path) }
        outState.putString(STATE_TAB, currentTab.name)
        outState.putLong("capture_connection", captureConnection)
        outState.putLong(STATE_PENDING_START, pendingStartRequest)
        outState.putBoolean(STATE_PERMS_OPEN, permsExpanded)
        outState.putBoolean(STATE_ADVANCED_OPEN, advancedExpanded)
        shownRunId?.let { outState.putString(STATE_SHOWN_RUN, it) }
        outState.putInt(STATE_SHOWN_RUN_COUNT, shownRunCount)
        activeReport?.saveState()?.let { outState.putBundle(STATE_REPORT_DIALOG, it.toBundle()) }
        askSending.saveState(outState)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleDebugExtras(intent)
        if (intent.action == ACTION_SETTINGS) {
            currentTab = Tab.SHOP
            updateBottomBar()
            contentScroll.scrollTo(0, 0)
        }
    }

    override fun onStart() {
        super.onStart()
        OverlayService.settingsVisibility?.invoke(true)
    }

    override fun onStop() {
        if (!isChangingConfigurations) pendingStartRequest = 0L
        OverlayService.settingsVisibility?.invoke(false)
        super.onStop()
    }

    override fun onDestroy() {
        clearThemeFadeOverlay()
        askSending.close()
        if (isChangingConfigurations) askedToReport?.let { (tool, message) -> Prefs.setPendingErrorReport(this, tool, message) }
        errorPrompt?.dismiss()
        super.onDestroy()
    }

    private fun handleDebugExtras(i: Intent?) {
        if (!BuildConfig.DEBUG) return
        val pkg = i?.getStringExtra(EXTRA_TEST_PACKAGE) ?: return
        Prefs.addDebugTestPackage(this, pkg)
        Ui.toast(this, "debug: allowed $pkg")
    }

    override fun onResume() {
        super.onResume()
        TapService.changeListeners.addIfAbsent(permissionsChanged)
        OverlayService.setStartListener { id, out -> runOnUiThread { onOverlayStartOutcome(id, out) } }
        OverlayService.takeStartOutcome(pendingStartRequest)?.let { onOverlayStartOutcome(pendingStartRequest, it) }
        LiveLog.onChange = {
            runOnUiThread {
                if (currentTab == Tab.LOG && !logRefreshPosted &&
                    (shownRunId == null || LiveLog.runCount != shownRunCount)) {
                    logRefreshPosted = true
                    root.postDelayed(logRefresh, LOG_REFRESH_MS)
                }
            }
        }
        refreshTopBar()
        noticeStrip.resume()
        renderTab()
        if (OverlayService.sessionActive) askSending.close()
        maybeShowErrorPrompt()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && !OverlayService.sessionActive && !wasAskedToReport && activeReport == null) {
            askSending.showIfDue()
        }
    }

    override fun onPause() {
        TapService.changeListeners.remove(permissionsChanged)
        OverlayService.setStartListener(null)
        flushSettings(showErrors = false)
        LiveLog.onChange = null
        noticeStrip.pause()
        root.removeCallbacks(logRefresh)
        logRefreshPosted = false
        super.onPause()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        val tags = newConfig.locales.toLanguageTags()
        if (tags == appliedLocale) return
        appliedLocale = tags
        rebuildForLocale()
    }

    private fun rebuildForLocale() {
        val scrollY = contentScroll.scrollY
        flushSettings(showErrors = false)
        noticeStrip.pause()
        root.removeCallbacks(logRefresh)
        logRefreshPosted = false
        closeDrawerOnBack.isEnabled = false
        buildShell()
        setContentView(drawer)
        ViewCompat.requestApplyInsets(drawer)
        refreshTopBar()
        noticeStrip.resume()
        renderTab()
        contentScroll.post { contentScroll.scrollTo(0, scrollY) }
    }

    private fun buildShell() {
        draftPagesCache = null
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bg))
        }
        val bars = WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()

        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bar))
            setPadding(Ui.dp(this@MainActivity, 4f), Ui.dp(this@MainActivity, 4f),
                Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 4f))
        }
        Ui.padForInsets(topBar, bars, left = true, top = true, right = true)
        topBar.addView(Ui.iconBtn(this, R.drawable.ic_menu, getString(R.string.cd_open_tool_list)) { openToolDrawer() })
        toolTitle = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = Ui.medium
            setPadding(Ui.dp(this@MainActivity, 4f), Ui.dp(this@MainActivity, 4f),
                Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 4f))
            minHeight = Ui.dp(this@MainActivity, 48f)
            gravity = Gravity.CENTER_VERTICAL
            setOnClickListener { openToolDrawer() }
            ViewCompat.replaceAccessibilityAction(this, AccessibilityActionCompat.ACTION_CLICK,
                getString(R.string.cd_open_tool_list), null)
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setAutoSizeTextTypeUniformWithConfiguration(12, 16, 1, TypedValue.COMPLEX_UNIT_SP)
        }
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

        updateBanner = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_accent))
            setPadding(Ui.dp(this@MainActivity, 16f), 0, Ui.dp(this@MainActivity, 16f), 0)
            visibility = View.GONE
        }
        Ui.padForInsets(updateBanner, bars, left = true, right = true)
        updateText = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_on_accent))
            typeface = Ui.medium
        }
        val dlBtn = TextView(this).apply {
            setText(R.string.btn_download)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_on_accent))
            typeface = Ui.medium
            val inset = Ui.dp(this@MainActivity, 10f)
            background = InsetDrawable(GradientDrawable().apply {
                cornerRadius = Ui.PILL
                setStroke(Ui.dp(this@MainActivity, 1f), Ui.color(this@MainActivity, R.color.arky_on_accent))
            }, 0, inset, 0, inset)
            setPadding(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 4f) + inset,
                Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 4f) + inset)
            minHeight = Ui.dp(this@MainActivity, 48f)
            gravity = Gravity.CENTER
            setOnClickListener { offerUpdate() }
        }
        updateBanner.addView(updateText, Ui.weight())
        updateBanner.addView(dlBtn)
        root.addView(updateBanner, Ui.matchWrap())
        noticeStrip = NoticeStrip(this, bars)
        root.addView(noticeStrip.view, Ui.matchWrap())

        contentScroll = ScrollView(this).apply { isFillViewport = true }
        contentCol = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = Ui.dp(this@MainActivity, 16f)
            setPadding(p, p, p, p)
        }
        contentScroll.addView(contentCol, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(contentScroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        ViewCompat.setOnApplyWindowInsetsListener(contentScroll) { v, insets ->
            val side = insets.getInsets(bars)
            v.setPadding(side.left, 0, side.right, 0)
            if (!v.isLaidOut) v.post { ViewCompat.requestApplyInsets(v) }
            val lp = v.layoutParams as LinearLayout.LayoutParams
            val below = (root.height - v.bottom - lp.bottomMargin).coerceAtLeast(0)
            val margin = (insets.getInsets(WindowInsetsCompat.Type.ime()).bottom - below).coerceAtLeast(0)
            if (margin != lp.bottomMargin) {
                lp.bottomMargin = margin
                v.layoutParams = lp
            }
            insets
        }

        root.addView(Ui.divider(this))
        val bottomBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Ui.color(this@MainActivity, R.color.arky_bar))
        }
        Ui.padForInsets(bottomBar, bars, left = true, right = true, bottom = true)
        // Beside the label when the phone is held sideways, so the bar stays low.
        val sideways = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        listOf(
            Tab.SHOP to getString(R.string.tab_shop),
            Tab.LOG to getString(R.string.tab_log),
            Tab.HISTORY to getString(R.string.tab_history),
        ).forEach { (tab, label) ->
            val wrap = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_HORIZONTAL
                minimumHeight = Ui.dp(this@MainActivity, 48f)
                Ui.ripple(this)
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
            val icon = ImageView(this).apply { importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
            val tv = TextView(this).apply {
                text = label
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                gravity = Gravity.CENTER
            }
            val content = LinearLayout(this).apply {
                orientation = if (sideways) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(0, Ui.dp(this@MainActivity, 4f), 0, Ui.dp(this@MainActivity, 8f))
            }
            content.addView(icon, LinearLayout.LayoutParams(Ui.dp(this, 24f), Ui.dp(this, 24f)))
            content.addView(tv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                if (sideways) marginStart = Ui.dp(this@MainActivity, 8f) else topMargin = Ui.dp(this@MainActivity, 4f)
            })
            wrap.addView(indicator)
            wrap.addView(content, Ui.matchWrap())
            tabViews[tab] = TabButton(indicator, icon, tv)
            bottomBar.addView(wrap, Ui.weight())
        }
        root.addView(bottomBar, Ui.matchWrap())
        updateBottomBar()
        buildDrawer()
    }

    private fun buildDrawer() {
        drawer = DrawerLayout(this).apply { id = R.id.tool_drawer }
        drawer.addView(root, DrawerLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT))
        val sheet = ScrollView(this).apply {
            val r = Ui.corner(this@MainActivity, R.dimen.corner_drawer)
            background = GradientDrawable().apply {
                cornerRadii = floatArrayOf(0f, 0f, r, r, r, r, 0f, 0f)
                setColor(Ui.color(this@MainActivity, R.color.arky_card))
            }
        }
        drawerCol = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        sheet.addView(drawerCol, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))
        ViewCompat.setOnApplyWindowInsetsListener(sheet) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(b.left, b.top, 0, b.bottom)
            insets
        }
        val width = minOf(Ui.dp(this, DRAWER_DP), resources.displayMetrics.widthPixels - Ui.dp(this, 56f))
        drawer.addView(sheet, DrawerLayout.LayoutParams(width, ViewGroup.LayoutParams.MATCH_PARENT)
            .apply { gravity = GravityCompat.START })
        drawer.setDrawerTitle(GravityCompat.START, getString(R.string.title_tools))
        drawer.addDrawerListener(object : DrawerLayout.SimpleDrawerListener() {
            override fun onDrawerStateChanged(newState: Int) {
                if (newState != DrawerLayout.STATE_IDLE && !drawer.isDrawerVisible(GravityCompat.START)) renderDrawer()
            }
            override fun onDrawerOpened(drawerView: View) { closeDrawerOnBack.isEnabled = true }
            override fun onDrawerClosed(drawerView: View) { closeDrawerOnBack.isEnabled = false }
        })
    }

    private fun openToolDrawer() {
        renderDrawer()
        drawer.openDrawer(GravityCompat.START)
    }

    private fun renderDrawer() {
        drawerCol.removeAllViews()
        val header = Ui.row(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 20f),
                Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 4f))
        }
        header.addView(ImageView(this).apply {
            setImageResource(R.mipmap.ic_launcher)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(Ui.dp(this, 44f), Ui.dp(this, 44f)))
        val titles = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        titles.addView(Ui.title(this, getString(R.string.app_name)).apply {
            setPadding(0, 0, 0, 0)
            includeFontPadding = false
        }, Ui.matchWrap())
        titles.addView(Ui.note(this, getString(R.string.about_version, BuildConfig.VERSION_NAME)).apply {
            setPadding(0, 0, 0, 0)
            includeFontPadding = false
        }, Ui.matchWrap(Ui.dp(this, 2f)))
        header.addView(titles, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginStart = Ui.dp(this@MainActivity, 16f)
        })
        drawerCol.addView(header, Ui.matchWrap())
        val current = Prefs.tool(this)
        val running = if (OverlayService.sessionActive) current else null
        for (group in ToolGroup.entries) {
            val tools = Tool.shown.filter { it.group == group }
            val planned = PLANNED_TOOLS.filter { it.group == group }
            if (tools.isEmpty() && planned.isEmpty()) continue
            drawerCol.addView(TextView(this).apply {
                setText(group.titleRes)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
                typeface = Ui.medium
                setPadding(Ui.dp(this@MainActivity, 28f), Ui.dp(this@MainActivity, 16f),
                    Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 8f))
                ViewCompat.setAccessibilityHeading(this, true)
            }, Ui.matchWrap())
            val rows = (tools.map { it.nameRes to { drawerItem(it, it == current, it == running) } } +
                planned.map { it.nameRes to { plannedDrawerItem(it) } })
                .sortedBy { getString(it.first) }
            for ((_, makeRow) in rows) drawerCol.addView(makeRow())
        }
        drawerCol.addView(Ui.spacer(this, 12f))
    }

    private fun drawerItem(tool: Tool, selected: Boolean, running: Boolean): View =
        drawerRow(tool.iconRes, tool.nameRes, tool.descRes, tool.isInDevelopment, selected, running) {
            pickTool(tool)
        }

    private fun plannedDrawerItem(tool: PlannedTool): View =
        drawerRow(tool.iconRes, tool.nameRes, R.string.laby_wip, inDevelopment = true, selected = false, running = false) {
            showPlannedTool(tool)
        }

    private fun showPlannedTool(tool: PlannedTool) {
        AlertDialog.Builder(this)
            .setTitle(tool.nameRes)
            .setMessage(R.string.msg_tool_wip)
            .setPositiveButton(R.string.btn_ok, null)
            .show()
    }

    private fun drawerRow(
        iconRes: Int,
        nameRes: Int,
        descRes: Int,
        inDevelopment: Boolean,
        selected: Boolean,
        running: Boolean,
        onClick: () -> Unit,
    ): View {
        val item = Ui.row(this).apply {
            minimumHeight = Ui.dp(this@MainActivity, 56f)
            setPadding(Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 8f),
                Ui.dp(this@MainActivity, 12f), Ui.dp(this@MainActivity, 8f))
            val pill = { color: Int -> GradientDrawable().apply {
                cornerRadius = Ui.PILL
                setColor(color)
            } }
            background = RippleDrawable(ColorStateList.valueOf(Ui.color(this@MainActivity, R.color.arky_border)),
                if (selected) pill(Ui.tones(this@MainActivity).navActive) else null,
                pill(0xFFFFFFFF.toInt()))
            isClickable = true
            isFocusable = true
            isSelected = selected
            if (running) ViewCompat.setStateDescription(this, getString(R.string.cd_tool_running))
            layoutParams = Ui.matchWrap().apply {
                marginStart = Ui.dp(this@MainActivity, 12f)
                marginEnd = Ui.dp(this@MainActivity, 12f)
            }
            setOnClickListener { onClick() }
        }
        item.addView(ImageView(this).apply {
            setImageResource(iconRes)
            setColorFilter(Ui.color(this@MainActivity, if (selected) R.color.arky_primary else R.color.arky_muted))
            layoutParams = LinearLayout.LayoutParams(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 24f))
                .apply { marginEnd = Ui.dp(this@MainActivity, 12f) }
        })
        val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val nameRow = Ui.row(this)
        nameRow.addView(TextView(this).apply {
            setText(nameRes)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = if (selected) Ui.medium else Typeface.DEFAULT
        }, Ui.weight())
        texts.addView(nameRow, Ui.matchWrap())
        texts.addView(Ui.note(this, getString(descRes)).apply {
            if (inDevelopment) setTextColor(Ui.color(this@MainActivity, R.color.warn_amber))
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setAutoSizeTextTypeUniformWithConfiguration((textSize * DRAWER_NOTE_MIN_SCALE).toInt(), textSize.toInt(), 1,
                TypedValue.COMPLEX_UNIT_PX)
        }, Ui.matchWrap())
        item.addView(texts, Ui.weight())
        if (running) {
            nameRow.addView(View(this).apply {
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(Ui.color(this@MainActivity, R.color.ok_green))
                }
                layoutParams = LinearLayout.LayoutParams(Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 8f))
                    .apply { marginStart = Ui.dp(this@MainActivity, 8f) }
            })
        }
        return item
    }

    private fun pickTool(tool: Tool) {
        if (tool == Prefs.tool(this)) {
            drawer.closeDrawer(GravityCompat.START)
            return
        }
        val refusal = when {
            OverlayService.sessionActive -> R.string.msg_tool_busy
            OverlayService.running && tool == Tool.DRAFT_HELPER -> R.string.msg_close_panel_first
            else -> null
        }
        if (refusal != null) {
            Ui.toast(this, refusal)
            return
        }
        Prefs.setTool(this, tool)
        shownRunId = null
        refreshTopBar()
        renderTab()
        drawer.closeDrawer(GravityCompat.START)
    }

    private fun refreshTopBar() {
        val tool = Prefs.tool(this)
        toolTitle.setText(tool.nameRes)
        if (drawer.isDrawerVisible(GravityCompat.START)) renderDrawer()
        closeDrawerOnBack.isEnabled = drawer.isDrawerOpen(GravityCompat.START)
        tabViews[Tab.SHOP]?.label?.setText(when (tool) {
            Tool.IDLE_FORGE -> R.string.tab_forge
            Tool.REPEAT_BATTLE -> R.string.tab_battle
            Tool.LABYRINTH -> R.string.tab_laby
            Tool.DRAFT_HELPER -> R.string.draft_tab_draft
            Tool.SECRET_SHOP -> R.string.tab_shop
        })
        tabViews[Tab.HISTORY]?.label?.setText(if (tool == Tool.DRAFT_HELPER) R.string.draft_tab_heroes else R.string.tab_history)
        val s = Prefs.load(this)
        soundBtn.setImageResource(if (s.soundEnabled) R.drawable.ic_sound_on else R.drawable.ic_sound_off)
        ViewCompat.setStateDescription(soundBtn, getString(if (s.soundEnabled) R.string.state_on else R.string.state_off))
        themeBtn.setImageResource(if (Ui.isDark(this)) R.drawable.ic_theme_light else R.drawable.ic_theme_dark)
        val tag = Prefs.foundUpdate(this)?.first?.takeIf { UpdateChecker.isNewer(it) }
        if (tag != null) {
            updateText.text = getString(R.string.update_available, tag)
            updateBanner.visibility = View.VISIBLE
        } else {
            updateBanner.visibility = View.GONE
        }
        noticeStrip.render()
        updateBottomBar()
    }

    private fun updateBottomBar() {
        val activeColor = Ui.color(this, R.color.arky_primary)
        val idleColor = Ui.color(this, R.color.arky_muted)
        val tool = Prefs.tool(this)
        for ((tab, button) in tabViews) {
            val active = tab == currentTab
            button.indicator.setBackgroundColor(if (active) activeColor else 0x00000000)
            button.icon.setImageResource(tabIcon(tab, tool, active))
            button.icon.setColorFilter(if (active) activeColor else idleColor)
            button.label.setTextColor(if (active) activeColor else idleColor)
            button.label.typeface = if (active) Ui.medium else Typeface.DEFAULT
            (button.indicator.parent as? View)?.isSelected = active
        }
    }

    // The chosen tab has the filled drawing. The first tab of a tool other than Secret Shop has the tool's own icon.
    private fun tabIcon(tab: Tab, tool: Tool, active: Boolean): Int = when (tab) {
        Tab.SHOP -> when {
            tool != Tool.SECRET_SHOP -> tool.iconRes
            active -> R.drawable.ic_tab_cart_on
            else -> R.drawable.ic_tab_cart
        }
        Tab.LOG -> if (active) R.drawable.ic_tab_log_on else R.drawable.ic_tab_log
        Tab.HISTORY -> when {
            tool != Tool.DRAFT_HELPER -> R.drawable.ic_tab_history
            active -> R.drawable.ic_tab_heroes_on
            else -> R.drawable.ic_tab_heroes
        }
    }

    private fun toggleSound() {
        val next = !Prefs.load(this).soundEnabled
        Prefs.setSoundEnabled(this, next)
        refreshTopBar()
        Ui.toast(this, if (next) R.string.btn_sound_on else R.string.btn_sound_off)
        if (next) SoundAlert.play(this, false)
    }

    private var themeFadeOverlay: ImageView? = null
    private var themeFadeBitmap: Bitmap? = null
    private var themeSwitching = false

    private fun clearThemeFadeOverlay() {
        themeFadeOverlay?.let { v ->
            v.animate().cancel()
            (v.parent as? ViewGroup)?.removeView(v)
        }
        themeFadeOverlay = null
        themeFadeBitmap?.takeUnless { it.isRecycled }?.recycle()
        themeFadeBitmap = null
    }

    private fun toggleTheme() {
        if (themeSwitching) return
        themeSwitching = true
        clearThemeFadeOverlay()
        val next = if (Ui.isDark(this)) "light" else "dark"
        val decor = window.decorView
        if (ValueAnimator.areAnimatorsEnabled() && decor.width > 0 && decor.height > 0) {
            themeTransitionBitmap?.takeUnless { it.isRecycled }?.recycle()
            themeTransitionBitmap = runCatching {
                createBitmap(decor.width, decor.height).also { bmp ->
                    decor.draw(Canvas(bmp))
                }
            }.getOrNull()
        }
        Prefs.setTheme(this, next)
        if (Build.VERSION.SDK_INT >= 34) {
            overrideActivityTransition(OVERRIDE_TRANSITION_OPEN, 0, 0)
            overrideActivityTransition(OVERRIDE_TRANSITION_CLOSE, 0, 0)
        } else {
            @Suppress("DEPRECATION")
            overridePendingTransition(0, 0)
        }
    }

    private fun applyThemeFadeOverlay() {
        val snap = themeTransitionBitmap ?: return
        themeTransitionBitmap = null
        clearThemeFadeOverlay()
        if (snap.isRecycled || !ValueAnimator.areAnimatorsEnabled()) {
            if (!snap.isRecycled) snap.recycle()
            return
        }
        val rootView = window.decorView as? ViewGroup ?: run {
            snap.recycle()
            return
        }
        val overlay = ImageView(this).apply {
            setImageBitmap(snap)
            scaleType = ImageView.ScaleType.FIT_XY
            isClickable = false
            isFocusable = false
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        themeFadeOverlay = overlay
        themeFadeBitmap = snap
        rootView.addView(overlay, ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        overlay.animate()
            .alpha(0f)
            .setDuration(250L)
            .setInterpolator(PathInterpolator(0.2f, 0f, 0f, 1f))
            .withEndAction { clearThemeFadeOverlay() }
            .start()
    }

    private var errorPrompt: AlertDialog? = null
    private var askedToReport: Pair<Tool, String>? = null
    private var wasAskedToReport = false
    private lateinit var askSending: AskSending
    private var activeReport: ReportDialog? = null

    private fun showReportDialog(initialState: ReportDialog.State? = null) {
        lateinit var ref: ReportDialog
        ref = BugReport.show(this, saveAs = { zip ->
            pendingZip = zip
            runCatching { saveZipLauncher.launch(zip.name) }.onFailure { pendingZip = null; BugReport.openIssue(this) }
        }, initialState = initialState, onClosed = {
            if (activeReport === ref) activeReport = null
        })
        activeReport = ref
    }

    private fun maybeShowErrorPrompt() {
        if (errorPrompt?.isShowing == true) return
        wasAskedToReport = false
        val tool = Prefs.tool(this)
        val err = Prefs.takePendingErrorReport(this, tool) ?: return
        if (Prefs.isErrorPromptMutedToday(this, tool)) return
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val side = Ui.dp(this@MainActivity, 24f)
            setPadding(side, Ui.dp(this@MainActivity, 12f), side, 0)
        }
        box.addView(Ui.body(this, getString(R.string.msg_ask_report_error, err)), Ui.matchWrap())
        val mute = com.google.android.material.checkbox.MaterialCheckBox(this).apply {
            setText(R.string.opt_dont_ask_today)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            minHeight = Ui.dp(this@MainActivity, 48f)
        }
        box.addView(mute, Ui.matchWrap(Ui.dp(this, 8f)))
        askSending.close()
        wasAskedToReport = true
        askedToReport = tool to err
        errorPrompt = AlertDialog.Builder(this)
            .setTitle(R.string.title_something_went_wrong)
            .setView(box)
            .setPositiveButton(R.string.btn_report_problem) { _, _ ->
                if (mute.isChecked) Prefs.muteErrorPromptToday(this, tool)
                showReportDialog()
            }
            .setNegativeButton(R.string.btn_close) { _, _ ->
                if (mute.isChecked) Prefs.muteErrorPromptToday(this, tool)
            }
            .setOnDismissListener {
                errorPrompt = null
                askedToReport = null
            }
            .show()
    }

    private fun showOverflowMenu(anchor: View) {
        val updates = Prefs.load(this).checkUpdates
        val stats = UsageStats.isEnabled(this)
        val errors = ErrorReports.isEnabled(this)
        MenuPopup.show(anchor, listOf(
            listOf(
                MenuPopup.Row(R.drawable.ic_language, R.string.menu_language) { showLanguageDialog() },
                MenuPopup.Row(R.drawable.ic_bell, R.string.menu_notify_updates, updates) { showUpdatesAndNotices(!updates) },
            ),
            listOf(
                MenuPopup.Row(R.drawable.ic_refresh, R.string.menu_check_updates) { checkUpdates(manual = true) },
                MenuPopup.Row(R.drawable.ic_download, R.string.menu_download_page) {
                    UpdateChecker.openUrl(this, UpdateChecker.RELEASES_URL)
                },
            ),
            listOf(MenuPopup.Row(R.drawable.ic_search, R.string.menu_check_report) { openReportStatus(this) }),
            listOf(
                MenuPopup.Row(R.drawable.ic_stats, R.string.menu_usage_stats, stats) {
                    if (stats) UsageStats.setEnabled(this, false) else showUsageStatsDialog()
                },
                MenuPopup.Row(R.drawable.ic_send, R.string.menu_send_errors, errors) {
                    if (errors) ErrorReports.setEnabled(this, false) else showSendErrorsDialog()
                },
            ),
            listOf(MenuPopup.Row(R.drawable.ic_heart, R.string.menu_support) { showSupportDialog() }),
        ))
    }

    private fun showUpdatesAndNotices(on: Boolean) {
        Prefs.setCheckUpdates(this, on)
        if (!on) Prefs.setFoundUpdate(this, null, null)
        refreshTopBar()
        noticeStrip.fetchIfDue()
    }

    private fun checkUpdates(manual: Boolean) {
        if (manual) Ui.toast(this, R.string.update_checking)
        UpdateChecker.checkAsync(this, manual) { res ->
            if (isFinishing || isDestroyed) return@checkAsync
            refreshTopBar()
            if (!manual) return@checkAsync
            when {
                res.outcome == UpdateChecker.Outcome.ERROR -> offerDownloadPage(R.string.update_failed)
                res.outcome == UpdateChecker.Outcome.NO_APK -> offerDownloadPage(R.string.update_unknown)
                UpdateChecker.isNewer(res.tag) ->
                    Ui.toast(this, getString(R.string.update_available, res.tag), long = true)
                else -> Ui.toast(this, getString(R.string.update_up_to_date, BuildConfig.VERSION_NAME))
            }
        }
    }

    private fun renderTab() {
        flushSettings(showErrors = false)
        autoFields.clear()
        contentCol.removeAllViews()
        overlayNote = null
        logView = null
        logEmptyView = null
        when (currentTab) {
            Tab.SHOP -> renderShopTab()
            Tab.LOG -> renderLogTab()
            Tab.HISTORY -> renderHistoryTab()
        }
    }

    private fun renderPermissions() {
        val state = TapService.state(this)
        val ready = Perms.ready(this)
        val needsAccessibility = Prefs.tool(this).needsAccessibility
        val reconnect = needsAccessibility &&
            (state == AccessibilityState.DISCONNECTED || state == AccessibilityState.UNKNOWN)
        if (contentCol.isNotEmpty()) contentCol.removeViewAt(0)

        if (ready && !permsExpanded) {
            val bar = Ui.card(this)
            Ui.tones(this).let { Ui.recolor(bar, it.okFill, it.okLine) }
            bar.minimumHeight = Ui.dp(this, 48f)
            bar.gravity = Gravity.CENTER_VERTICAL
            val r = Ui.row(this)
            r.addView(TextView(this).apply {
                text = getString(R.string.perm_all_ready)
                setCompoundDrawablesRelativeWithIntrinsicBounds(Ui.okDisc(this@MainActivity), null, null, null)
                compoundDrawablePadding = Ui.dp(this@MainActivity, 12f)
                gravity = Gravity.START or Gravity.CENTER_VERTICAL
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                typeface = Ui.medium
            }, Ui.weight())
            r.addView(Ui.chevronIcon(this, open = false))
            bar.addView(r, Ui.matchWrap())
            bar.setOnClickListener { permsExpanded = true; renderPermissions() }
            contentCol.addView(bar, 0, Ui.matchWrap())
        } else {
            val card = Ui.card(this)
            if (!ready) Ui.tones(this).let { Ui.recolor(card, it.warnFill, it.warnLine) }
            val head = Ui.row(this)
            head.addView(TextView(this).apply {
                text = getString(when {
                    ready -> R.string.sec_permissions
                    reconnect && Perms.risk(context) && Perms.overlay(context) -> R.string.hint_a11y_disconnected
                    else -> R.string.perm_missing_title
                })
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
                setTextColor(Ui.color(this@MainActivity, if (ready) R.color.arky_fg else R.color.warn_amber))
                typeface = Ui.medium
            }, Ui.weight())
            if (ready) {
                head.addView(Ui.chevronIcon(this, open = true))
                head.setOnClickListener { permsExpanded = false; renderPermissions() }
                head.minimumHeight = Ui.dp(this, 48f)
            }
            card.addView(head, Ui.matchWrap())
            permRow(card, R.string.perm_risk, Perms.risk(this), OnboardingActivity.STEP_RISK)
            permRow(card, R.string.perm_overlay, Perms.overlay(this), OnboardingActivity.STEP_OVERLAY)
            if (needsAccessibility) {
                val status = when (state) {
                    AccessibilityState.OFF -> R.string.state_a11y_off
                    AccessibilityState.CONNECTED -> R.string.state_a11y_connected
                    AccessibilityState.DISCONNECTED -> R.string.state_a11y_disconnected
                    AccessibilityState.UNKNOWN -> R.string.hint_a11y_disconnected
                }
                permRow(card, R.string.perm_a11y, state == AccessibilityState.CONNECTED, OnboardingActivity.STEP_A11Y, status)
            }
            if (reconnect) {
                card.addView(Ui.body(this, getString(R.string.guide_a11y_reconnect)))
                val actions = Ui.row(this)
                val gap = Ui.dp(this, 8f)
                actions.addView(Ui.button(this, getString(R.string.btn_open_a11y)) {
                    try { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
                    catch (_: android.content.ActivityNotFoundException) { startActivity(Intent(Settings.ACTION_SETTINGS)) }
                }, Ui.weight().apply { marginEnd = gap })
                actions.addView(Ui.button(this, getString(R.string.btn_check_again), outlined = true) {
                    renderPermissions()
                }, Ui.weight())
                for (i in 0 until actions.childCount) actions.getChildAt(i).apply {
                    setPaddingRelative(gap, paddingTop, gap, paddingBottom)
                }
                card.addView(actions, Ui.matchWrap(gap))
            }
            if (Build.VERSION.SDK_INT >= 33) {
                permRow(card, R.string.perm_notif, Perms.notifications(this), OnboardingActivity.STEP_NOTIF)
            }
            contentCol.addView(card, 0, Ui.matchWrap())
        }
    }

    private fun renderShopTab() {
        val s = Prefs.load(this)
        renderPermissions()
        if (Prefs.tool(this) == Tool.DRAFT_HELPER) {
            draftPages.addDraftTab()
            return
        }
        val start = Ui.mainButton(this, getString(R.string.btn_start_overlay)) { onStartTapped() }
        contentCol.addView(start, Ui.matchWrap(Ui.dp(this, 8f)))
        overlayNote = if (!OverlayService.panelAttached || OverlayService.closing) null else Ui.pageNote(this, getString(R.string.overlay_running)).apply {
            setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
        }
        val tool = Prefs.tool(this)
        val route = if (tool == Tool.LABYRINTH) labyrinthRoute() else null
        val howToStart = when (tool) {
            Tool.IDLE_FORGE -> R.string.forge_hint
            Tool.REPEAT_BATTLE -> R.string.battle_hint
            Tool.LABYRINTH -> R.string.laby_hint
            Tool.SECRET_SHOP, Tool.DRAFT_HELPER -> null
        }?.let { Ui.pageNote(this, getString(it)) }
        val lastRun = lastRunLocalized()?.let { text -> Ui.pageNote(this, "").also { it.text = lastRunStyled(it, text) } }
        listOfNotNull(overlayNote, route, howToStart, lastRun).forEach { contentCol.addView(it, Ui.matchWrap()) }

        when (tool) {
            Tool.IDLE_FORGE -> addForgeCards()
            Tool.REPEAT_BATTLE -> addBattleCards()
            Tool.LABYRINTH -> addLabyrinthCards()
            Tool.DRAFT_HELPER -> Unit
            Tool.SECRET_SHOP -> addShopCards(s)
        }
        addAdvancedCard(s)
    }

    private fun topicCard(titleRes: Int, onInfo: (() -> Unit)? = null): LinearLayout = Ui.card(this).also { card ->
        card.addView(Ui.sectionRow(this, getString(titleRes), onInfo))
        contentCol.addView(card, Ui.matchWrap(Ui.dp(this, 8f)))
    }

    private fun addAdvancedCard(s: io.github.maiduchung2004.arkysuite.core.bot.Settings) {
        val cfg = Ui.card(this)
        val advancedTitle = getString(R.string.sec_advanced)
        val advHead = Ui.button(this, advancedTitle, outlined = true) {
            advancedExpanded = !advancedExpanded
            renderTab()
        }.apply {
            minHeight = Ui.dp(this@MainActivity, 48f)
            iconSize = Ui.dp(this@MainActivity, 24f)
            iconPadding = Ui.dp(this@MainActivity, 8f)
            iconGravity = MaterialButton.ICON_GRAVITY_END
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            strokeWidth = 0
            setPaddingRelative(0, paddingTop, Ui.endCellPadding(this@MainActivity), paddingBottom)
            Ui.styleSectionHeading(this)
            includeFontPadding = false
            iconTint = ColorStateList.valueOf(Ui.chevronTint(this@MainActivity))
            setIconResource(Ui.chevron(advancedExpanded))
            val stateRes = if (advancedExpanded) R.string.state_expanded else R.string.state_collapsed
            ViewCompat.setStateDescription(this, getString(stateRes))
        }
        val heading = FrameLayout(this).apply { addView(advHead, Ui.matchWrap()) }
        if (advancedExpanded) {
            val info = Ui.infoBtn(this) { Screens.helpDialog(this, R.string.sec_advanced, R.string.msg_advanced_help) }
            val besideTitle = (info.layoutParams as ViewGroup.MarginLayoutParams).marginStart +
                advHead.paint.measureText(advancedTitle).roundToInt()
            heading.addView(info, FrameLayout.LayoutParams(info.layoutParams.width, info.layoutParams.height,
                Gravity.START or Gravity.CENTER_VERTICAL).apply { marginStart = besideTitle })
        }
        cfg.addView(heading, Ui.matchWrap())

        if (advancedExpanded) {
            cfg.addView(Ui.body(this, getString(R.string.game_packages)), Ui.matchWrap())
            val packagesField = EditText(this).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                setText(s.gamePackages.joinToString("\n"))
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                setHintTextColor(Ui.hintColor(this@MainActivity))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                background = Ui.FieldBox(this@MainActivity)
                val hp = Ui.dp(this@MainActivity, 12f)
                val vp = Ui.dp(this@MainActivity, 8f)
                setPadding(hp, vp, hp, vp)
                minLines = 2
                hint = DEFAULT_GAME_PACKAGES.joinToString("\n")
            }
            autoField(packagesField, check = { null }) {
                val pkgs = GamePackages.parse(packagesField.text.toString()).ifEmpty { DEFAULT_GAME_PACKAGES }
                saveShop { it.copy(gamePackages = pkgs) }
            }
            cfg.addView(packagesField, Ui.matchWrap())
            cfg.addView(Ui.note(this, getString(R.string.game_packages_hint)))
            topAppView = Ui.note(this, "").apply { visibility = View.GONE }
            cfg.addView(Ui.button(this, getString(R.string.btn_show_top_app), outlined = true) {
                val top = when (val raw = A11yForegroundGate.topPackage()) {
                    ForegroundGate.NO_SERVICE -> getString(R.string.hint_a11y_disconnected)
                    ForegroundGate.NO_SIGNAL, null -> getString(R.string.top_app_none)
                    else -> raw
                }
                topAppView?.apply { text = getString(R.string.look_top_app, top); visibility = View.VISIBLE }
            }, Ui.matchWrap(Ui.dp(this, 8f)))
            cfg.addView(topAppView)

            val dndSwitch = MaterialSwitch(this).apply {
                isChecked = Prefs.autoDnd(this@MainActivity) && Perms.dnd(this@MainActivity)
                setOnCheckedChangeListener { sw, on ->
                    if (on && !Perms.dnd(this@MainActivity)) {
                        sw.isChecked = false
                        if (runCatching { startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)) }.isSuccess) {
                            Prefs.setAutoDnd(this@MainActivity, true)
                        } else {
                            ignoreErrors { startActivity(Intent(Settings.ACTION_SETTINGS)) }
                        }
                    } else {
                        Prefs.setAutoDnd(this@MainActivity, on)
                    }
                }
            }
            cfg.addView(switchRow(R.string.opt_auto_dnd, dndSwitch), Ui.matchWrap(Ui.dp(this, 8f)))

            val dimSwitch = MaterialSwitch(this).apply {
                isChecked = Prefs.dimScreen(this@MainActivity)
                setOnCheckedChangeListener { _, on -> Prefs.setDimScreen(this@MainActivity, on) }
            }
            cfg.addView(switchRow(R.string.opt_dim_screen, dimSwitch), Ui.matchWrap())

            val risk = Ui.button(this, getString(R.string.btn_risk_notice), outlined = true) { Screens.showRisk(this) }
            risk.strokeWidth = 0
            risk.minHeight = Ui.dp(this, 48f)
            risk.gravity = Gravity.START or Gravity.CENTER_VERTICAL
            risk.setPaddingRelative(0, risk.paddingTop, 0, risk.paddingBottom)
            cfg.addView(risk, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        contentCol.addView(cfg, Ui.matchWrap(Ui.dp(this, 8f)))
    }

    private fun clearHistoryAction(tool: Tool) = confirmClearHistory(tool) {
        shownRunId = null
        renderTab()
    }

    private fun deleteDiagnosticsAction() = confirmDeleteDiagnostics {
        shownRunId = null
        renderTab()
    }

    private fun addShopCards(s: io.github.maiduchung2004.arkysuite.core.bot.Settings) {
        val items = topicCard(R.string.box_items)
        val itemsHead = items.getChildAt(0) as LinearLayout
        itemsHead.gravity = Gravity.TOP
        itemsHead.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
        val maxBuys = Ui.note(this, getString(R.string.max_buys)).apply { gravity = Gravity.CENTER_HORIZONTAL }
        itemsHead.addView(maxBuys)
        val names = mapOf(Item.COVENANT to R.string.target_covenant, Item.MYSTIC to R.string.target_mystic,
            Item.FRIENDSHIP to R.string.target_friendship)
        val caps = mapOf(Item.COVENANT to R.string.lim_max_covenant, Item.MYSTIC to R.string.lim_max_mystic,
            Item.FRIENDSHIP to R.string.lim_max_friendship)
        val maxFields = mutableListOf<Pair<LinearLayout, EditText>>()
        for (item in Item.entries) {
            val cb = checkBox(Ui.iconText(this, Ui.itemIcon(item), getString(names.getValue(item))), item in s.targets)
                .apply { contentDescription = getString(names.getValue(item)) }
            val f = numberField(s.limits.maxFor(item)).apply { contentDescription = getString(caps.getValue(item)) }
            enableLimitField(f, cb.isChecked)
            Ui.dim(cb.isChecked, f)
            autoField(f, check = { badLimitText(f) }) {
                val v = parseCount(f) ?: return@autoField
                saveShop { st -> st.copy(limits = st.limits.withMax(item, v)) }
            }
            cb.setOnCheckedChangeListener { _, checked ->
                enableLimitField(f, checked)
                Ui.dim(checked, f)
                if (!checked) markField(f, null)
                saveShop { st -> st.copy(targets = if (checked) st.targets + item else st.targets - item) }
            }
            val r = Ui.row(this)
            r.addView(cb, Ui.alignCheckBox(this, Ui.weight()))
            maxFields.add(r to f)
            items.addView(r, Ui.matchWrap())
        }

        val limits = topicCard(R.string.sec_limits)
        val refreshes = numberField(s.limits.refreshCap)
        var legacyZeroBudget = s.limits.skystoneBudget
        if (legacyZeroBudget > 0) refreshes.setText("0")
        fun retainedBudget(): Int = if (refreshes.text.toString().trim() == "0") legacyZeroBudget else 0
        var compactRefresh: Pair<String, Int>? = null
        fun readRefresh(): Int? {
            val text = refreshes.text.toString()
            val compact = compactRefresh
            return if (compact != null && text == compact.first) compact.second else parseCount(refreshes)
        }
        fun showRefresh(editing: Boolean) {
            val value = readRefresh() ?: return
            if (editing) {
                if (compactRefresh?.first == refreshes.text.toString()) {
                    refreshes.setText(NumFmt.number(value.toLong()))
                    refreshes.setSelection(refreshes.length())
                }
                compactRefresh = null
            } else if (value >= 1_000_000) {
                val (short, rounded) = NumFmt.compactNumber(value.toLong())
                val label = if (rounded) getString(R.string.refresh_input_rounded, short) else short
                compactRefresh = label to value
                refreshes.setText(label)
            }
        }
        autoField(refreshes, check = { if (readRefresh() == null) getString(R.string.err_count) else null },
            onFocusChanged = ::showRefresh) {
            val v = readRefresh() ?: return@autoField
            val budget = retainedBudget()
            legacyZeroBudget = budget
            saveShop { st -> st.copy(limits = st.limits.copy(maxRefreshes = v, skystoneBudget = budget)) }
        }
        showRefresh(editing = false)
        val minutes = numberField(s.limits.maxMinutes)
        autoField(minutes, check = { badLimitText(minutes) }) {
            val v = parseCount(minutes) ?: return@autoField
            saveShop { st -> st.copy(limits = st.limits.copy(maxMinutes = v)) }
        }
        val fieldW = fitWidth(MAX_BUYS_SAMPLE, *maxFields.map { it.second }.toTypedArray(), refreshes, minutes)
        maxBuys.minWidth = fieldW
        for ((r, f) in maxFields) {
            r.addView(f, LinearLayout.LayoutParams(fieldW, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
        }
        val refreshRow = Ui.row(this)
        refreshRow.addView(Ui.body(this, getString(R.string.lim_max_refreshes)), Ui.weight())
        val estimate = itemEstimate(GameIcon.SKYSTONE)
        refreshRow.addView(estimate)
        refreshRow.addView(refreshes, LinearLayout.LayoutParams(fieldW, ViewGroup.LayoutParams.WRAP_CONTENT)
            .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
        limits.addView(refreshRow, Ui.matchWrap())
        fun showEstimate() {
            val cost = readRefresh()?.takeIf { it > 0 || retainedBudget() > 0 }?.let { it.toLong() * REFRESH_COST }
            updateEstimate(estimate, cost, R.string.sky_equiv)
        }
        refreshes.doAfterTextChanged { showEstimate() }
        showEstimate()
        limits.addView(labeledField(getString(R.string.lim_shop_minutes), minutes, fieldW), Ui.matchWrap())

        val options = topicCard(R.string.sec_options) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tap_help)
        }
        options.addView(checkBox(getString(R.string.opt_random_delay), s.randomDelay) { on ->
            saveShop { it.copy(randomDelay = on) }
        })
        options.addView(checkBox(getString(R.string.opt_random_offset), s.randomOffset) { on ->
            saveShop { it.copy(randomOffset = on) }
        })
    }

    private fun addBattleCards() {
        val bs = Prefs.loadBattle(this)
        val modesCard = topicCard(R.string.sec_modes) {
            Screens.helpDialog(this, R.string.sec_modes, R.string.msg_battle_modes_help)
        }
        val runsLabel = Ui.body(this, getString(if (bs.story) R.string.lbl_battle_stages else R.string.lbl_battle_runs))
        val modes = Ui.segmented(this, listOf(R.string.battle_mode_repeat, R.string.battle_mode_story),
            if (bs.story) 1 else 0) { index ->
            val story = index == 1
            runsLabel.setText(if (story) R.string.lbl_battle_stages else R.string.lbl_battle_runs)
            saveBattleChange { it.copy(story = story) }
        }
        modesCard.addView(modes, Ui.matchWrap())

        val runsField = numberField(bs.runs)
        autoField(runsField, check = { if (parseCount(runsField) == null) getString(R.string.err_battle_runs) else null }) {
            val v = parseCount(runsField) ?: return@autoField
            saveBattleChange { it.copy(runs = v) }
        }
        val maxLeifField = numberField(bs.maxLeif)
        autoField(maxLeifField, check = { if (parseCount(maxLeifField) == null) getString(R.string.err_battle_max_leif) else null }) {
            val v = parseCount(maxLeifField) ?: return@autoField
            saveBattleChange { it.copy(maxLeif = v) }
        }
        val maxMinsField = numberField(bs.maxMinutes)
        autoField(maxMinsField, check = { if (parseCount(maxMinsField) == null) getString(R.string.err_battle_max_minutes) else null }) {
            val v = parseCount(maxMinsField) ?: return@autoField
            saveBattleChange { it.copy(maxMinutes = v) }
        }
        val battleMinsField = numberField(bs.battleMinutes).apply { hint = null }
        fun battleMinutes() = parseCount(battleMinsField)?.takeIf { it > 0 }
        autoField(battleMinsField, check = { if (battleMinutes() == null) getString(R.string.err_battle_minutes) else null }) {
            val v = battleMinutes() ?: return@autoField
            saveBattleChange { it.copy(battleMinutes = v) }
        }
        val battleW = fitWidth(MAX_BUYS_SAMPLE, runsField, maxLeifField, maxMinsField, battleMinsField)
        modesCard.addView(Ui.row(this).apply {
            addView(runsLabel, Ui.weight())
            addView(runsField, LinearLayout.LayoutParams(battleW, ViewGroup.LayoutParams.WRAP_CONTENT))
        }, Ui.matchWrap())
        modesCard.addView(checkBox(getString(R.string.opt_battle_auto_on), bs.autoOn) { on ->
            saveBattleChange { it.copy(autoOn = on) }
        })

        val limits = topicCard(R.string.sec_limits) {
            Screens.helpDialog(this, R.string.sec_limits, R.string.msg_battle_limits_help)
        }
        val leifLabel = TextUtils.concat(getString(R.string.lbl_battle_max_leif),
            Ui.iconText(this, GameIcon.LEIF, "", leadDp = 4f, gapDp = 0f))
        val stamina = itemEstimate(GameIcon.STAMINA)
        val leifRow = labeledField(leifLabel, maxLeifField, battleW, stamina)
        fun showStamina() {
            val leif = parseCount(maxLeifField)?.takeIf { maxLeifField.text.isNotBlank() }
            updateEstimate(stamina, leif?.let { it * 80L }, R.string.stamina_equiv)
        }
        maxLeifField.doAfterTextChanged { showStamina() }
        showStamina()
        fun enableMaxLeif(on: Boolean) {
            enableLimitField(maxLeifField, on)
            Ui.dim(on, leifRow)
            if (!on) markField(maxLeifField, null)
        }
        enableMaxLeif(bs.buyLeif)
        limits.addView(checkBox(getString(R.string.opt_battle_buy_leif), bs.buyLeif) { on ->
            enableMaxLeif(on)
            saveBattleChange { it.copy(buyLeif = on) }
        }.apply { contentDescription = getString(R.string.opt_battle_buy_leif) })
        limits.addView(leifRow, Ui.matchWrap())
        limits.addView(labeledField(getString(R.string.lbl_battle_max_minutes), maxMinsField, battleW), Ui.matchWrap())
        limits.addView(labeledField(getString(R.string.lbl_battle_minutes), battleMinsField, battleW), Ui.matchWrap())

        val options = topicCard(R.string.sec_options) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tool_tap_help)
        }
        options.addView(checkBox(getString(R.string.opt_random_delay), bs.tapDelay) { on ->
            saveBattleChange { it.copy(tapDelay = on) }
        })
        options.addView(checkBox(getString(R.string.opt_random_offset), bs.tapOffset) { on ->
            saveBattleChange { it.copy(tapOffset = on) }
        })
    }

    private fun labyrinthRoute(): View = Ui.row(this).apply {
        val inset = Ui.dp(context, 8f)
        setPaddingRelative(inset, paddingTop, inset, paddingBottom)
        addView(Ui.body(context, getString(R.string.laby_route_scope)), Ui.weight())
        addView(Ui.pill(context, getString(R.string.laby_wip), R.color.arky_card, R.color.arky_muted),
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(context, 8f) })
    }

    private fun addLabyrinthCards() {
        val ls = Prefs.loadLabyrinth(this)
        val campLabel = getString(R.string.opt_laby_camp)
        val moraleField = signedField(ls.campMorale).apply { contentDescription = campLabel }
        fun campMorale() = NumFmt.parseWhole(moraleField.text.toString(), LabyrinthSettings.CAMP_MORALE_RANGE)
        autoField(moraleField, check = { if (campMorale() == null) getString(R.string.err_laby_camp_morale) else null }) {
            val v = campMorale() ?: return@autoField
            saveLabyrinthChange { it.copy(campMorale = v) }
        }
        val minutesField = numberField(ls.battleMinutes).apply { hint = null }
        fun battleMinutes() = parseCount(minutesField)?.takeIf { it > 0 }
        autoField(minutesField, check = { if (battleMinutes() == null) getString(R.string.err_battle_minutes) else null }) {
            val v = battleMinutes() ?: return@autoField
            saveLabyrinthChange { it.copy(battleMinutes = v) }
        }
        val fieldW = fitWidth(MAX_BUYS_SAMPLE, moraleField, minutesField)

        val exploration = topicCard(R.string.sec_laby) {
            Screens.helpDialog(this, R.string.title_laby_help, R.string.msg_laby_help)
        }
        fun enableMorale(on: Boolean) {
            moraleField.isEnabled = on
            Ui.dim(on, moraleField)
            if (!on) markField(moraleField, null)
        }
        enableMorale(ls.camp)
        val camp = checkBox(campLabel, ls.camp) { on ->
            enableMorale(on)
            saveLabyrinthChange { it.copy(camp = on) }
        }
        exploration.addView(Ui.row(this).apply {
            addView(camp, Ui.alignCheckBox(context, Ui.weight()))
            addView(moraleField, LinearLayout.LayoutParams(fieldW, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(context, 8f) })
        }, Ui.matchWrap())

        val limits = topicCard(R.string.sec_limits) {
            Screens.helpDialog(this, R.string.sec_limits, R.string.msg_laby_limits_help)
        }
        limits.addView(labeledField(getString(R.string.lbl_battle_minutes), minutesField, fieldW), Ui.matchWrap())

        val options = topicCard(R.string.sec_options) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tool_tap_help)
        }
        options.addView(checkBox(getString(R.string.opt_random_delay), ls.tapDelay) { on ->
            saveLabyrinthChange { it.copy(tapDelay = on) }
        })
        options.addView(checkBox(getString(R.string.opt_random_offset), ls.tapOffset) { on ->
            saveLabyrinthChange { it.copy(tapOffset = on) }
        })
    }

    private fun addForgeCards() {
        val f = Prefs.loadForge(this)
        val fs = f.settings
        val tasksCard = topicCard(R.string.sec_tasks) {
            Screens.helpDialog(this, R.string.sec_tasks, R.string.msg_forge_tasks_help)
        }
        val sellField = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            styleNumberField(this)
            setText(if (fs.sellAt > 0) fs.sellAt.toString() else "")
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            setHintTextColor(Ui.hintColor(this@MainActivity))
            maxLines = 1
            setHorizontallyScrolling(true)
            gravity = Gravity.END or Gravity.CENTER_VERTICAL
        }
        autoField(sellField, check = { if (Prefs.parseSellAt(sellField.text.toString()) == null) getString(R.string.err_sell_at) else null }) {
            val v = Prefs.parseSellAt(sellField.text.toString()) ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(sellAt = v)) }
        }
        val sellRow = Ui.row(this)
        fun enableSellAt(on: Boolean) {
            sellField.isEnabled = on
            sellField.hint = if (on) getString(R.string.ph_full) else null
            Ui.dim(on, sellField)
            if (!on) markField(sellField, null)
        }
        enableSellAt(fs.sell)
        sellRow.addView(taskBox(R.string.lbl_sell_at, R.drawable.ic_task_sell, fs.sell) { on ->
            enableSellAt(on)
            saveForgeChange { it.copy(settings = it.settings.copy(sell = on)) }
        }, Ui.alignCheckBox(this, Ui.weight()))
        tasksCard.addView(sellRow, Ui.matchWrap())

        fun task(label: Int, icon: Int, on: Boolean, set: (ForgeSettings, Boolean) -> ForgeSettings) =
            taskBox(label, icon, on) { checked -> saveForgeChange { it.copy(settings = set(it.settings, checked)) } }
        val tasks = listOf(
            task(R.string.opt_upgrade, R.drawable.ic_task_upgrade, fs.upgrade) { x, on -> x.copy(upgrade = on) },
            task(R.string.opt_challenge, R.drawable.ic_task_challenge, fs.challenge) { x, on -> x.copy(challenge = on) },
            task(R.string.opt_fever, R.drawable.ic_task_fever, fs.fever) { x, on -> x.copy(fever = on) },
            task(R.string.opt_missions, R.drawable.ic_task_missions, fs.missions) { x, on -> x.copy(missions = on) },
            task(R.string.opt_requests, R.drawable.ic_task_requests, fs.requests) { x, on -> x.copy(requests = on) },
        )
        val serverNames = ForgeServers.RESET_HOURS.keys.toList()
        lateinit var serverBtn: MaterialButton
        serverBtn = Ui.fieldButton(this, fs.server) {
            MenuPopup.choose(serverBtn, serverNames, serverNames.indexOf(serverBtn.text.toString())) { i ->
                serverBtn.text = serverNames[i]
                saveForgeChange { it.copy(settings = it.settings.copy(server = serverNames[i])) }
            }
        }
        serverBtn.gravity = Gravity.START or Gravity.CENTER_VERTICAL
        val boxWidth = ceil(serverNames.maxOf { serverBtn.paint.measureText(it) }).toInt() + serverBtn.paddingLeft +
            serverBtn.paddingRight + serverBtn.iconSize + serverBtn.iconPadding
        val serverLabel = Ui.body(this, getString(R.string.lbl_server))
        val serverRow = Ui.row(this).apply {
            addView(serverLabel, Ui.weight())
            addView(serverBtn, LinearLayout.LayoutParams(boxWidth, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        val columnGap = Ui.dp(this, 8f)
        val checkBoxSide = Ui.dp(this, Ui.CHECK_BOX_SIDE_DP)
        val columnsWidth = pageWidth() - tasksCard.paddingLeft - tasksCard.paddingRight - columnGap
        val serverWidth = ceil(serverLabel.paint.measureText(serverLabel.text.toString())).toInt() + columnGap + boxWidth
        val leftTaskWidths = tasks.filterIndexed { i, _ -> i % 2 == 0 }.map {
            it.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED)
            it.measuredWidth - checkBoxSide
        }
        val serverFitsRightColumn = leftTaskWidths.max() + serverWidth <= columnsWidth
        val serverFitsLastRow = leftTaskWidths.last() + serverWidth <= columnsWidth
        val rightColumnWidth = if (serverFitsRightColumn) maxOf(columnsWidth / 2, serverWidth) else columnsWidth / 2
        fun rightColumn(width: Int = rightColumnWidth) = Ui.alignCheckBox(this,
            LinearLayout.LayoutParams(width + checkBoxSide, ViewGroup.LayoutParams.WRAP_CONTENT))
        val rows = tasks.chunked(2).map { pair ->
            Ui.row(this).also { r ->
                r.addView(pair[0], Ui.alignCheckBox(this, Ui.weight()).apply { marginEnd = columnGap })
                pair.getOrNull(1)?.let { r.addView(it, rightColumn()) }
                tasksCard.addView(r, Ui.matchWrap())
            }
        }
        if (serverFitsLastRow) {
            serverRow.setPaddingRelative(checkBoxSide, 0, 0, 0)
            rows.last().addView(serverRow, rightColumn(maxOf(rightColumnWidth, serverWidth)))
        } else tasksCard.addView(serverRow, Ui.matchWrap())

        val limits = topicCard(R.string.sec_limits) {
            Screens.helpDialog(this, R.string.sec_limits, R.string.msg_forge_limits_help)
        }
        val every = decimalField(fs.checkEverySec, blankHint = null)
        autoField(every, check = {
            val v = readDecimal(every)
            if (v == null || v < Prefs.FORGE_MIN_CHECK_EVERY) getString(R.string.err_check_every) else null
        }) {
            val v = readDecimal(every)?.takeIf { it >= Prefs.FORGE_MIN_CHECK_EVERY } ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(checkEverySec = v)) }
        }
        val mins = decimalField(fs.maxMinutes, blankHint = getString(R.string.ph_no_limit))
        autoField(mins, check = {
            val v = readDecimal(mins)
            if (v == null || v < 0) getString(R.string.err_minutes) else null
        }) {
            val v = readDecimal(mins)?.takeIf { it >= 0 } ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(maxMinutes = v)) }
        }
        val forgeW = fitWidth(FORGE_SAMPLE, sellField, every, mins)
        sellRow.addView(sellField, LinearLayout.LayoutParams(forgeW, ViewGroup.LayoutParams.WRAP_CONTENT))
        limits.addView(labeledField(getString(R.string.lbl_check_every), every, forgeW), Ui.matchWrap())
        limits.addView(labeledField(getString(R.string.lbl_max_minutes), mins, forgeW), Ui.matchWrap())

        val options = topicCard(R.string.sec_options) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_forge_tap_help)
        }
        options.addView(checkBox(getString(R.string.opt_random_delay), f.randomDelay) { on ->
            saveForgeChange { it.copy(randomDelay = on) }
        })
        options.addView(checkBox(getString(R.string.opt_random_offset), f.randomOffset) { on ->
            saveForgeChange { it.copy(randomOffset = on) }
        })
    }

    private fun taskBox(label: Int, icon: Int, on: Boolean, onChange: (Boolean) -> Unit): MaterialCheckBox =
        checkBox(Ui.taskText(this, icon, getString(label)), on, onChange).apply { contentDescription = getString(label) }

    private fun decimalField(value: Double, blankHint: String?): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        styleNumberField(this)
        setText(if (value <= 0 && blankHint != null) "" else IdleForgeBot.g(value))
        setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
        setHintTextColor(Ui.hintColor(this@MainActivity))
        if (blankHint != null) hint = blankHint
        maxLines = 1
        setHorizontallyScrolling(true)
        gravity = Gravity.END or Gravity.CENTER_VERTICAL
    }

    private fun readDecimal(f: EditText): Double? {
        val t = f.text.toString().trim().replace(',', '.')
        return if (t.isEmpty()) 0.0 else t.toDoubleOrNull()?.takeIf { it.isFinite() }
    }

    private fun autoField(edit: EditText, check: () -> String?, onFocusChanged: ((Boolean) -> Unit)? = null,
                          save: () -> Unit) {
        val f = AutoField(edit, check, save)
        autoFields.add(f)
        edit.setOnFocusChangeListener { _, hasFocus ->
            if (!hasFocus) commitField(f, showError = true)
            onFocusChanged?.invoke(hasFocus)
        }
        edit.setOnEditorActionListener { _, action, _ ->
            if (action == EditorInfo.IME_ACTION_DONE) commitField(f, showError = true)
            false
        }
        edit.doAfterTextChanged { if (isMarked(edit)) markField(edit, null) }
    }

    private fun commitField(f: AutoField, showError: Boolean): Boolean {
        if (!f.edit.isEnabled) return true
        val err = f.check()
        if (err != null) {
            if (showError) markField(f.edit, err)
            return false
        }
        if (isMarked(f.edit)) markField(f.edit, null)
        f.save()
        return true
    }

    private fun flushSettings(showErrors: Boolean): EditText? {
        var first: EditText? = null
        for (f in autoFields.toList()) {
            if (!commitField(f, showErrors) && first == null) first = f.edit
        }
        return first
    }

    private fun markField(e: EditText, err: String?) {
        e.error = err
        (e.background as Ui.FieldBox).error = err != null
    }

    private fun isMarked(e: EditText): Boolean = e.error != null || (e.background as Ui.FieldBox).error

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

    private fun badLimitText(f: EditText): String? =
        if (parseCount(f) == null) getString(R.string.err_count) else null

    private fun parseCount(f: EditText): Int? =
        NumFmt.parseNumber(f.text.toString())?.takeIf { it in 0..Int.MAX_VALUE.toLong() }?.toInt()

    private fun Limits.withMax(item: Item, v: Int): Limits = when (item) {
        Item.COVENANT -> copy(maxCovenant = v)
        Item.MYSTIC -> copy(maxMystic = v)
        Item.FRIENDSHIP -> copy(maxFriendship = v)
    }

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

    private fun saveForgeChange(change: (Prefs.Forge) -> Prefs.Forge) {
        val prev = Prefs.loadForge(this)
        val next = change(prev)
        if (next != prev) Prefs.saveForge(this, next)
    }

    private fun saveBattleChange(change: (BattleSettings) -> BattleSettings) {
        val prev = Prefs.loadBattle(this)
        val next = change(prev)
        if (next != prev) Prefs.saveBattle(this, next)
    }

    private fun saveLabyrinthChange(change: (LabyrinthSettings) -> LabyrinthSettings) {
        val prev = Prefs.loadLabyrinth(this)
        val next = change(prev)
        if (next != prev) Prefs.saveLabyrinth(this, next)
    }

    private fun onStartTapped() {
        val bad = flushSettings(showErrors = true)
        if (bad != null) {
            focusField(bad)
            Ui.toast(this, R.string.err_field_focus)
            return
        }
        if (!checkPermissions()) return
        if (Prefs.tool(this) == Tool.SECRET_SHOP && !Prefs.load(this).limits.hasRefreshLimit &&
            !Prefs.noLimitConfirmed(this)) {
            AlertDialog.Builder(this)
                .setTitle(R.string.title_no_limit)
                .setMessage(R.string.msg_no_limit)
                .setPositiveButton(R.string.btn_continue) { _, _ ->
                    startOverlay(confirmUnlimited = true)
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
            val bar = Ui.row(this)
            bar.addView(Ui.body(this, getString(R.string.log_viewing_run, RunLogs.shortTime(runId))).apply {
                typeface = Ui.medium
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
                Ui.toast(this, R.string.log_empty)
            } else {
                val cm = getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText("Arkysuite log", logLines.joinToString("\n")))
                Ui.toast(this, R.string.log_copied)
            }
        }.apply { cornerRadius = Ui.corner(this@MainActivity, R.dimen.corner_control).roundToInt() }, Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 8f) })
        actions.addView(Ui.button(this, getString(R.string.btn_share_report), outlined = true) {
            val id = shownRun() ?: RunFiles.latestRunId(this, Prefs.tool(this))
            showReportDialog(id?.let { ReportDialog.State(selectedRunId = it) })
        }.apply { cornerRadius = Ui.corner(this@MainActivity, R.dimen.corner_control).roundToInt() }, Ui.weight())
        for (i in 0 until actions.childCount) actions.getChildAt(i).apply {
            setPaddingRelative(Ui.dp(this@MainActivity, 12f), paddingTop, Ui.dp(this@MainActivity, 12f), paddingBottom)
        }
        contentCol.addView(actions, Ui.matchWrap(if (runId != null) Ui.dp(this, 4f) else 0))

        val card = Ui.card(this)
        logView = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            typeface = Typeface.MONOSPACE
            setLineSpacing(Ui.dp(this@MainActivity, 4f).toFloat(), 1f)
        }
        logViewRun = null
        card.addView(logView, Ui.matchWrap())
        contentCol.addView(card, Ui.matchWrap(Ui.dp(this, 8f)))
        logEmptyView = emptyText(getString(R.string.log_empty)).apply { visibility = View.GONE }
        contentCol.addView(logEmptyView, Ui.matchWrap(Ui.dp(this, 8f)))
        refreshLogView()
    }

    private fun shownRun(): String? {
        val id = shownRunId ?: return null
        if (LiveLog.runCount != shownRunCount || !RunFiles.hasLog(this, id)) shownRunId = null
        return shownRunId
    }

    private fun openRunLog(runId: String?) {
        if (!RunFiles.hasLog(this, runId)) {
            Ui.toast(this, getString(R.string.log_run_deleted,
                RunFiles.LOG_KEEP_RUNS.toString()), long = true)
            return
        }
        shownRunId = RunLogs.shownRun(runId, RunFiles.latestRunId(this, Prefs.tool(this)))
        shownRunCount = LiveLog.runCount
        currentTab = Tab.LOG
        updateBottomBar()
        renderTab()
    }

    private fun refreshLogView() {
        val v = logView ?: return
        val picked = shownRunId
        val runId = shownRun()
        if (picked != null && runId == null) {
            renderTab()
            return
        }
        val id = runId ?: RunFiles.latestRunId(this, Prefs.tool(this))
        val live = if (runId == null) LiveLog.snapshot(id) else emptyList()
        logLines = if (live.isNotEmpty()) live else RunFiles.readLog(this, id, 200)
        val empty = logLines.isEmpty()
        (v.parent as? View)?.visibility = if (empty) View.GONE else View.VISIBLE
        logEmptyView?.visibility = if (empty) View.VISIBLE else View.GONE
        if (empty) return
        v.setTextColor(Ui.color(this, R.color.arky_fg))
        val isNewRun = id != logViewRun
        val content = contentScroll.getChildAt(0)
        val isAtEnd = content.height - contentScroll.scrollY - contentScroll.height <= Ui.dp(this, LOG_END_DP)
        logViewRun = id
        v.text = coloured(RunLogLines.shown(logLines))
        if (runId != null) contentScroll.post { contentScroll.scrollTo(0, 0) }
        else if (isNewRun || isAtEnd) contentScroll.post { contentScroll.scrollTo(0, content.height) }
    }

    private fun coloured(lines: List<RunLogLines.Shown>): CharSequence {
        val sb = SpannableStringBuilder()
        for ((i, line) in lines.withIndex()) {
            if (i > 0) sb.append('\n')
            val start = sb.length
            sb.append(line.time).append("  ").append(line.label)
            val look: Any = when (line.level) {
                Level.BUY -> StyleSpan(Typeface.BOLD)
                Level.ERROR -> ForegroundColorSpan(Ui.color(this, R.color.err_red))
                Level.WARN -> ForegroundColorSpan(Ui.color(this, R.color.warn_amber))
                Level.DONE -> ForegroundColorSpan(Ui.color(this, R.color.ok_green))
                else -> continue
            }
            sb.setSpan(look, start, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return sb
    }

    private fun renderHistoryTab() {
        val tool = Prefs.tool(this)
        if (tool == Tool.DRAFT_HELPER) {
            draftPages.addHeroesTab()
            return
        }
        val rows = RunFiles.readHistory(this, 20, tool)
        contentCol.addView(Ui.section(this, "${getString(R.string.sec_history)} (${rows.size})"), Ui.matchWrap())
        if (rows.isEmpty()) contentCol.addView(emptyText(getString(R.string.hist_empty)), Ui.matchWrap())
        rows.forEachIndexed { i, r -> contentCol.addView(historyCard(r), Ui.matchWrap(if (i == 0) 0 else Ui.dp(this, 8f))) }

        val actions = Ui.row(this).apply { gravity = Gravity.CENTER }
        if (rows.isNotEmpty()) {
            actions.addView(dangerText(getString(R.string.btn_clear_history)) { clearHistoryAction(tool) },
                LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                    .apply { marginEnd = Ui.dp(this@MainActivity, 24f) })
        }
        actions.addView(dangerText(getString(R.string.btn_delete_diag)) { deleteDiagnosticsAction() })
        contentCol.addView(actions, Ui.matchWrap(Ui.dp(this, 8f)))
    }

    private fun formatStopReason(r: Map<String, String>): Pair<String, RunResult> {
        val reasonKey = r["stop_reason"] ?: ""
        val rs = StopReason.entries.firstOrNull { it.key == reasonKey }
        val pill = when (rs) {
            StopReason.A11Y_DISCONNECTED -> R.string.hint_a11y_disconnected
            StopReason.BUY_UNVERIFIED -> R.string.hist_buy_unverified
            StopReason.UNCERTAIN_BUY -> R.string.hist_uncertain_buy
            StopReason.UNCERTAIN_REFRESH -> R.string.hist_uncertain_refresh
            StopReason.REFRESH_POPUP_STUCK -> R.string.hist_refresh_popup_stuck
            StopReason.GOLD_SHORT -> R.string.hist_gold_short
            StopReason.WRONG_ITEM, StopReason.WRONG_ITEM_OPEN -> R.string.hist_wrong_item
            StopReason.RESOURCE_LOW -> R.string.hist_resource_low
            StopReason.TOUCH_BUSY -> R.string.hist_touch_busy
            StopReason.FORGE_SCREEN_CHANGED -> R.string.hist_forge_screen_changed
            StopReason.FORGE_FORBIDDEN_TAP -> R.string.hist_forge_forbidden_tap
            StopReason.FORGE_UNEXPECTED -> R.string.hist_forge_unexpected
            StopReason.FORGE_NO_EFFECT -> R.string.hist_forge_no_effect
            StopReason.FORGE_UNKNOWN_SCREEN -> R.string.hist_forge_unknown_screen
            StopReason.FORGE_POPUP_STUCK -> R.string.hist_forge_popup_stuck
            StopReason.FORGE_SELL_NOT_LESS -> R.string.hist_forge_sell_not_less
            StopReason.LABY_STUCK -> R.string.hist_forge_no_effect
            StopReason.LABY_ROUTE -> R.string.hist_laby_route
            else -> 0
        }
        val args = when (rs) {
            StopReason.MAX_REFRESHES -> listOf(r["refreshes"]?.toLongOrNull()?.let { NumFmt.number(it) } ?: "-")
            StopReason.FORGE_TIME_UP -> listOf(r["minutes"]?.toDoubleOrNull()?.let { IdleForgeBot.g(it) } ?: "-")
            StopReason.FORGE_CHALLENGE_STUCK -> listOf(IdleForgeBot.g(IdleForgeBot.CHALLENGE_RUN_MAX / 1000.0))
            StopReason.FORGE_CHALLENGE_LOST_STREAK -> listOf(IdleForgeBot.LOSS_STREAK_MAX.toString())
            StopReason.FORGE_FEVER_IGNORED_TIRED -> listOf(IdleForgeBot.FEVER_TIRED_MISSES.toString())
            StopReason.FORGE_UPGRADE_NO_CHANGE, StopReason.FORGE_FEVER_NO_EFFECT -> listOf(IdleForgeBot.TAPS.toString())
            StopReason.LABY_DONE -> listOf(r["laby_battles"].orEmpty().ifBlank { "0" }, lastMorale(r))
            StopReason.LABY_ASSIGN_TIMEOUT -> listOf(LabyrinthBot.seconds(LabyrinthBot.AUTO_ASSIGN_WAIT))
            StopReason.LABY_CAMP_NO_TALK, StopReason.LABY_STATIC -> listOf(LabyrinthBot.seconds(LabyrinthBot.STATIC_LIMIT))
            StopReason.LABY_NO_JUNCTION, StopReason.LABY_JUNCTION_UNSETTLED, StopReason.LABY_TARGET_MOVING, StopReason.LABY_UNKNOWN_SCREEN ->
                listOf(LabyrinthBot.seconds(LabyrinthBot.UNKNOWN_LIMIT))
            else -> emptyList()
        }
        val text = runCatching {
            if (pill != 0) getString(pill)
            else if (rs != null) LastRunText.shortReason(Strings.stop(this, rs, args)) else reasonKey
        }.getOrDefault(reasonKey)
        return text to RunResult.of(rs)
    }

    private fun lastMorale(r: Map<String, String>): String = r["laby_morale"].orEmpty().ifBlank { LabyrinthStats.NO_DATA }

    private fun runDuration(r: Map<String, String>): String {
        val raw = r["minutes"] ?: return "-"
        val mins = raw.toDoubleOrNull() ?: return raw
        return Strings.duration(this, (mins * 60_000).toLong())
    }

    private fun brightNumbers(text: String, until: Int = text.length): CharSequence = SpannableStringBuilder(text).apply {
        val size = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 16f, resources.displayMetrics).roundToInt()
        for (r in LastRunText.numbers(text, until)) {
            for (span in listOf(AbsoluteSizeSpan(size), TypefaceSpan("sans-serif-medium"),
                ForegroundColorSpan(Ui.color(this@MainActivity, R.color.arky_fg)))) {
                setSpan(span, r.first, r.last + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
        }
    }

    private fun lastRunStyled(note: TextView, text: String): CharSequence =
        fitAtDots(note, text).let { brightNumbers(it, LastRunText.reasonStart(it)) }

    private fun pageWidth(): Int =
        if (contentCol.width > 0) contentCol.width - contentCol.paddingLeft - contentCol.paddingRight
        else resources.displayMetrics.widthPixels - Ui.dp(this, 32f)

    private fun fitAtDots(note: TextView, text: String): String {
        val room = pageWidth()
        fun width(line: String) = Layout.getDesiredWidth(brightNumbers(line), note.paint)
        fun fit(line: String): List<String> {
            val parts = line.split(" · ")
            if (parts.size < 2 || width(line) <= room) return listOf(line)
            val k = (1 until parts.size).minBy { i ->
                maxOf(width(parts.take(i).joinToString(" · ")), width(parts.drop(i).joinToString(" · ")))
            }
            return fit(parts.take(k).joinToString(" · ")) + fit(parts.drop(k).joinToString(" · "))
        }
        return text.lines().flatMap { fit(it) }.joinToString("\n")
    }

    private fun lastRunLocalized(): String? {
        val tool = Prefs.tool(this)
        val r = RunFiles.readHistory(this, 1, tool).firstOrNull() ?: return Prefs.lastRun(this, tool)
        fun n(k: String) = r[k]?.toLongOrNull()?.let { NumFmt.number(it) } ?: (r[k]?.takeIf { it.isNotBlank() } ?: "0")
        val (reason, _) = formatStopReason(r)
        val parts = when (tool) {
            Tool.IDLE_FORGE -> listOf(
                getString(R.string.summary_sold_upgrades_fever, n("sold"), n("upgrades"), n("fevers")),
                getString(R.string.summary_challenge_mission_request, n("challenges"), n("challenge_fails"),
                    n("missions"), n("requests")))
            Tool.REPEAT_BATTLE -> listOf(getString(R.string.summary_runs_leif, n("battle_runs"), n("battle_leif")))
            Tool.LABYRINTH -> listOf(getString(R.string.summary_laby, n("laby_battles"), lastMorale(r)))
            Tool.DRAFT_HELPER -> return null
            Tool.SECRET_SHOP -> listOf(
                getString(R.string.summary_refreshes_skystone_gold, n("refreshes"), n("skystone_spent"), n("gold_spent")),
                getString(R.string.summary_covenant_mystic_friendship, n("covenant"), n("mystic"), n("friendship")))
        }
        return Strings.lastRunText(parts, runDuration(r).takeIf { it != "-" }, reason)
    }

    private fun historyCard(r: Map<String, String>): View {
        fun n(k: String) = r[k]?.toLongOrNull()?.let { NumFmt.number(it) } ?: (r[k]?.takeIf { it.isNotBlank() } ?: "-")
        val (reason, result) = formatStopReason(r)
        val runId = r["started"]
        val started = runId?.let { RunLogs.shortTime(it) } ?: "-"

        val card = Ui.card(this)
        val top = Ui.row(this)
        top.addView(Ui.body(this, "$started · ${runDuration(r)}").apply {
            typeface = Ui.medium
        }, Ui.weight())
        top.addView(resultPill(result))
        card.addView(top, Ui.matchWrap())
        card.addView(Ui.note(this, reason).apply { setTextColor(Ui.color(this@MainActivity, R.color.arky_fg)) }, Ui.matchWrap())

        val metrics = when (Tool.of(r["tool"])) {
            Tool.IDLE_FORGE -> getString(R.string.hist_row_forge, n("sold"), n("upgrades"), n("fevers"), n("challenges"),
                n("missions"), n("requests"))
            Tool.REPEAT_BATTLE -> getString(R.string.hist_row_battle, n("battle_runs"), n("battle_leif"))
            Tool.LABYRINTH -> getString(R.string.hist_row_laby, n("laby_battles"), lastMorale(r))
            Tool.DRAFT_HELPER -> ""
            Tool.SECRET_SHOP -> getString(R.string.hist_row, n("refreshes"), n("skystone_spent"), n("covenant"),
                n("mystic"), n("friendship"))
        }
        card.addView(Ui.note(this, metrics), Ui.matchWrap())
        val unv = r["unverified"]?.toIntOrNull() ?: 0
        if (unv > 0) {
            card.addView(Ui.note(this, getString(R.string.hist_unverified, unv.toString())).apply {
                setTextColor(Ui.color(this@MainActivity, R.color.warn_amber))
            })
        }
        val hasLog = RunFiles.hasLog(this, runId)
        val footer = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.END or Gravity.CENTER_VERTICAL
        }
        val hp = Ui.dp(this, 12f)
        fun cardAction(label: CharSequence, onClick: () -> Unit) = Ui.button(this, label, outlined = true, onClick = onClick).apply {
            strokeWidth = 0
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            minHeight = Ui.dp(this@MainActivity, 48f)
            minWidth = 0
            minimumWidth = 0
            insetTop = 0
            insetBottom = 0
            setPaddingRelative(hp, 0, hp, 0)
        }
        if (runId != null) {
            footer.addView(cardAction(getString(R.string.btn_report_problem)) {
                showReportDialog(ReportDialog.State(selectedRunId = runId))
            })
        }
        if (hasLog) {
            footer.addView(cardAction("${getString(R.string.hist_view_log)} ›") { openRunLog(runId) })
        }
        if (footer.childCount > 0) {
            card.addView(footer, Ui.matchWrap().apply {
                topMargin = -Ui.dp(this@MainActivity, 6f)
                marginEnd = -hp
            })
        }
        Ui.tappableCard(card, if (hasLog) getString(R.string.hist_view_log) else null) { openRunLog(runId) }
        return card
    }

    private fun resultPill(result: RunResult): TextView = when (result) {
        RunResult.DONE -> Ui.pill(this, getString(R.string.status_done), R.color.arky_bg, R.color.ok_green)
            .also { Ui.recolor(it, Ui.tones(this).okFill) }
        RunResult.STOPPED -> Ui.pill(this, getString(R.string.status_stopped), R.color.arky_bg, R.color.arky_muted)
        RunResult.FAILED -> Ui.pill(this, getString(R.string.hist_error), R.color.arky_bg, R.color.err_red)
            .also { Ui.recolor(it, Ui.tones(this).errFill) }
    }

    private fun numberField(value: Int): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_PHONE
        styleNumberField(this)
        setText(if (value > 0) NumFmt.number(value.toLong()) else "")
        setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
        setHintTextColor(Ui.hintColor(this@MainActivity))
        hint = getString(R.string.ph_no_limit)
        maxLines = 1
        setHorizontallyScrolling(true)
        gravity = Gravity.END or Gravity.CENTER_VERTICAL
    }

    private fun signedField(value: Int): EditText = numberField(0).apply {
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED
        hint = null
        setText(NumFmt.number(value.toLong()))
    }

    private fun enableLimitField(f: EditText, on: Boolean) {
        f.isEnabled = on
        f.hint = if (on) getString(R.string.ph_no_limit) else null
    }

    private fun styleNumberField(e: EditText) {
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
        e.background = Ui.FieldBox(this, Ui.FIELD_INSET_DP)
        e.setPadding(Ui.dp(this, 12f), 0, Ui.dp(this, 12f), 0)
        e.compoundDrawablePadding = Ui.dp(this, 4f)
        e.minHeight = Ui.dp(this, 48f)
    }

    private fun labeledField(label: CharSequence, field: View, width: Int, estimate: TextView? = null): LinearLayout =
        Ui.row(this).apply {
            addView(Ui.body(context, label), Ui.weight())
            if (estimate != null) addView(estimate)
            addView(field, LinearLayout.LayoutParams(width, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                if (estimate != null) marginStart = Ui.dp(context, 8f)
            })
        }

    private fun fitWidth(longest: String, vararg fields: EditText): Int = fields.maxOf { f ->
        val p = f.paint
        val text = maxOf(p.measureText(longest), p.measureText(f.hint?.toString() ?: ""))
        ceil(text + p.measureText("0")).toInt() + f.paddingLeft + f.paddingRight
    }

    private fun itemEstimate(item: GameIcon): TextView = Ui.note(this, "").apply {
        AppCompatResources.getDrawable(this@MainActivity, item.res(this@MainActivity, 18f))?.let { icon ->
            val height = Ui.dp(this@MainActivity, 18f)
            val width = (height.toFloat() * icon.intrinsicWidth / icon.intrinsicHeight).roundToInt()
            icon.setBounds(0, 0, width, height)
            setCompoundDrawablesRelative(icon, null, null, null)
        }
        compoundDrawablePadding = Ui.dp(this@MainActivity, 4f)
    }

    private fun updateEstimate(view: TextView, amount: Long?, description: Int) {
        view.visibility = if (amount != null) View.VISIBLE else View.GONE
        if (amount == null) return
        val (text, rounded) = NumFmt.compactNumber(amount)
        view.text = if (rounded) getString(R.string.refresh_input_rounded, text) else text
        val exact = getString(description, NumFmt.number(amount))
        view.contentDescription = exact
        view.tooltipText = exact
    }

    private fun permRow(card: LinearLayout, label: Int, ok: Boolean, step: String, status: Int? = null) {
        val row = Ui.row(this)
        val title = getString(label) + (status?.let { "\n" + getString(it) } ?: "")
        row.addView(Ui.body(this, title), Ui.weight())
        if (ok) {
            row.addView(Ui.endIcon(this, Ui.okDisc(this), heightDp = 48f))
            ViewCompat.setScreenReaderFocusable(row, true)
            ViewCompat.setStateDescription(row, getString(status ?: R.string.state_granted))
        } else {
            val amber = Ui.color(this, R.color.warn_amber)
            val mark = TextView(this).apply {
                text = getString(R.string.perm_todo)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
                typeface = Typeface.DEFAULT_BOLD
                gravity = Gravity.CENTER
                setTextColor(amber)
            }
            val ring = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setStroke(Ui.dp(this@MainActivity, 2f), amber)
            }
            val inset = Ui.dp(this, 10f)
            mark.background = RippleDrawable(ColorStateList.valueOf((amber and 0x00FFFFFF) or 0x33000000),
                InsetDrawable(ring, inset), InsetDrawable(GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(0xFFFFFFFF.toInt())
                }, inset))
            mark.setPadding(0, 0, 0, 0)
            mark.includeFontPadding = false
            mark.contentDescription = "${getString(R.string.btn_fix)}: $title"
            mark.isClickable = true
            mark.isFocusable = true
            mark.setOnClickListener {
                startActivity(Intent(this, OnboardingActivity::class.java).putExtra(OnboardingActivity.EXTRA_STEP, step))
            }
            val sz = Ui.dp(this, Ui.END_CELL_DP)
            row.addView(mark, LinearLayout.LayoutParams(sz, sz))
        }
        card.addView(row, Ui.matchWrap())
    }

    private fun checkBox(text: CharSequence, checked: Boolean, onChange: ((Boolean) -> Unit)? = null): MaterialCheckBox =
        MaterialCheckBox(this).apply {
            this.text = text
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            isChecked = checked
            minHeight = Ui.dp(this@MainActivity, 48f)
            layoutParams = Ui.alignCheckBox(this@MainActivity, Ui.matchWrap())
            if (onChange != null) setOnCheckedChangeListener { _, on -> onChange(on) }
        }

    private fun switchRow(labelRes: Int, switch: MaterialSwitch): LinearLayout {
        switch.contentDescription = getString(labelRes)
        switch.minHeight = Ui.dp(this, 48f)
        val label = Ui.body(this, getString(labelRes)).apply {
            minHeight = Ui.dp(this@MainActivity, 48f)
            gravity = Gravity.CENTER_VERTICAL
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            setOnClickListener { switch.toggle() }
        }
        return Ui.row(this).apply {
            addView(label, Ui.weight())
            addView(switch)
        }
    }

    private fun emptyText(text: String): TextView = Ui.body(this, text).apply {
        setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
    }

    private fun dangerText(text: String, onClick: () -> Unit): MaterialButton =
        Ui.button(this, text, outlined = true, onClick = onClick).apply {
            val red = Ui.color(this@MainActivity, R.color.err_red)
            setTextColor(red)
            strokeWidth = 0
            minWidth = 0
            minimumWidth = 0
            minHeight = Ui.dp(this@MainActivity, 48f)
            setPaddingRelative(0, paddingTop, 0, paddingBottom)
            rippleColor = ColorStateList.valueOf((red and 0x00FFFFFF) or 0x1F000000)
        }

    private fun showGame() {
        val launch = Prefs.lastGamePackage(this)?.let { runCatching { packageManager.getLaunchIntentForPackage(it) }.getOrNull() }
        if (launch != null && runCatching { startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.isSuccess) return
        moveTaskToBack(true)
    }

    private fun checkPermissions(): Boolean {
        if (OverlayService.closing) {
            Ui.toast(this, R.string.overlay_closing)
            return false
        }
        if (Perms.ready(this)) return true
        startActivity(Intent(this, OnboardingActivity::class.java))
        return false
    }

    private fun onOverlayStartOutcome(reqId: Long, outcome: OverlayStartOutcome) {
        if (reqId == 0L || reqId != pendingStartRequest) return
        pendingStartRequest = 0L
        if (isFinishing || isDestroyed) return
        if (outcome == OverlayStartOutcome.OPENED && OverlayService.panelAttached && !OverlayService.closing) {
            Ui.toast(this, R.string.overlay_running, long = true)
            showGame()
        } else if (currentTab == Tab.SHOP) {
            renderPermissions()
            overlayNote?.visibility = View.GONE
        }
    }

    private fun startOverlay(confirmUnlimited: Boolean = false) {
        if (!checkPermissions()) return
        if (confirmUnlimited) Prefs.setNoLimitConfirmed(this, true)
        if (OverlayService.panelAttached) {
            Ui.toast(this, R.string.overlay_running)
            showGame()
            return
        }
        if (pendingStartRequest != 0L && SystemClock.uptimeMillis() - pendingStartAt > START_WAIT_MS &&
            !OverlayService.running) {
            pendingStartRequest = 0L
        }
        if (OverlayService.running || pendingStartRequest != 0L) return
        val mpm = getSystemService(MediaProjectionManager::class.java)
        val i = if (Build.VERSION.SDK_INT >= 34) {
            mpm.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
        } else mpm.createScreenCaptureIntent()
        captureConnection = TapService.connectionId
        captureLauncher.launch(i)
    }

    companion object {
        const val EXTRA_TEST_PACKAGE = "test_package"
        const val ACTION_SETTINGS = "io.github.maiduchung2004.arkysuite.SETTINGS"
        private const val LOG_REFRESH_MS = 150L
        private const val LOG_END_DP = 24f
        private const val STATE_PENDING_ZIP = "pending_zip"
        private const val STATE_TAB = "tab"
        private const val STATE_PERMS_OPEN = "perms_open"
        private const val STATE_ADVANCED_OPEN = "advanced_open"
        private const val STATE_SHOWN_RUN = "shown_run"
        private const val STATE_SHOWN_RUN_COUNT = "shown_run_count"
        private const val STATE_REPORT_DIALOG = "report_dialog"
        private const val STATE_PENDING_START = "pending_start_request"
        private const val START_WAIT_MS = 5_000L
        private const val MAX_BUYS_SAMPLE = "999,999"
        private const val DRAWER_DP = 268f
        private const val DRAWER_NOTE_MIN_SCALE = 0.75f
        private const val FORGE_SAMPLE = "999.5"
        @Volatile
        private var themeTransitionBitmap: Bitmap? = null
    }
}
