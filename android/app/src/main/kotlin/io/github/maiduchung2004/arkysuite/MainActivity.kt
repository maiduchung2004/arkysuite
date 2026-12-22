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
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.Drawable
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
import android.text.TextUtils
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.ReplacementSpan
import android.text.style.StyleSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.animation.PathInterpolator
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.graphics.withTranslation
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
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.forge.ForgeServers
import io.github.maiduchung2004.arkysuite.core.forge.ForgeSettings
import io.github.maiduchung2004.arkysuite.core.forge.IdleForgeBot
import io.github.maiduchung2004.arkysuite.core.text.NumFmt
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

    fun ready(ctx: Context) = risk(ctx) && overlay(ctx) && a11y()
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
    private lateinit var contentScroll: ScrollView
    private lateinit var contentCol: LinearLayout
    private val tabViews = mutableMapOf<Tab, Pair<View, TextView>>()

    private var topAppView: TextView? = null
    private lateinit var toolTitle: TextView

    private class AutoField(val edit: EditText, val check: () -> String?, val save: () -> Unit)

    private val autoFields = mutableListOf<AutoField>()

    private var logView: TextView? = null
    private var logEmptyView: TextView? = null
    private var logLines: List<String> = emptyList()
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
                Toast.makeText(this, R.string.overlay_closing, Toast.LENGTH_SHORT).show()
                return@registerForActivityResult
            }
            if (!Perms.overlay(this)) {
                if (currentTab == Tab.SHOP) renderPermissions()
                Toast.makeText(this, R.string.err_overlay_permission, Toast.LENGTH_LONG).show()
                return@registerForActivityResult
            }
            if (!TapService.connected(connection)) {
                Toast.makeText(this, R.string.msg_a11y_interrupted, Toast.LENGTH_LONG).show()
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
                Toast.makeText(this, R.string.err_overlay_open, Toast.LENGTH_LONG).show()
            }
        } else {
            Toast.makeText(this, R.string.capture_denied, Toast.LENGTH_LONG).show()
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
                runCatching { DocumentsContract.deleteDocument(contentResolver, uri) }
                BugReport.openIssue(this)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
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
        handleDebugExtras(intent)
        buildShell()
        setContentView(drawer)
        applyThemeFadeOverlay()
        onBackPressedDispatcher.addCallback(this, closeDrawerOnBack)
        savedInstanceState?.getBundle(STATE_REPORT_DIALOG)?.let { b ->
            val st = ReportDialog.State.fromBundle(b)
            showReportDialog(prefillError = st.prefillError, initialState = st)
        }
        checkUpdates(manual = false)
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

    private fun handleDebugExtras(i: Intent?) {
        if (!BuildConfig.DEBUG) return
        val pkg = i?.getStringExtra(EXTRA_TEST_PACKAGE) ?: return
        Prefs.addDebugTestPackage(this, pkg)
        Toast.makeText(this, "debug: allowed $pkg", Toast.LENGTH_SHORT).show()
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
        renderTab()
        maybeShowErrorPrompt()
    }

    override fun onPause() {
        TapService.changeListeners.remove(permissionsChanged)
        OverlayService.setStartListener(null)
        flushSettings(showErrors = false)
        LiveLog.onChange = null
        root.removeCallbacks(logRefresh)
        logRefreshPosted = false
        super.onPause()
    }

    private fun buildShell() {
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
                cornerRadius = Ui.dp(this@MainActivity, 8f).toFloat()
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
            val tv = TextView(this).apply {
                text = label
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                gravity = Gravity.CENTER
                setPadding(0, Ui.dp(this@MainActivity, 8f), 0, Ui.dp(this@MainActivity, 12f))
            }
            wrap.addView(indicator)
            wrap.addView(tv, Ui.matchWrap())
            tabViews[tab] = indicator to tv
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
            val r = Ui.dp(this@MainActivity, 16f).toFloat()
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
        val width = minOf(Ui.dp(this, 360f), resources.displayMetrics.widthPixels - Ui.dp(this, 56f))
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
            val tools = Tool.entries.filter { it.group == group }
            if (tools.isEmpty()) continue
            drawerCol.addView(TextView(this).apply {
                setText(group.titleRes)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
                typeface = Ui.medium
                setPadding(Ui.dp(this@MainActivity, 28f), Ui.dp(this@MainActivity, 16f),
                    Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 8f))
                ViewCompat.setAccessibilityHeading(this, true)
            }, Ui.matchWrap())
            for (tool in tools) drawerCol.addView(drawerItem(tool, tool == current, tool == running))
        }
        drawerCol.addView(Ui.spacer(this, 12f))
    }

    private fun drawerItem(tool: Tool, selected: Boolean, running: Boolean): View {
        val item = Ui.row(this).apply {
            minimumHeight = Ui.dp(this@MainActivity, 56f)
            setPadding(Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 8f),
                Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 8f))
            val pill = { color: Int -> GradientDrawable().apply {
                cornerRadius = Ui.dp(this@MainActivity, 28f).toFloat()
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
            setOnClickListener { pickTool(tool) }
        }
        item.addView(ImageView(this).apply {
            setImageResource(tool.iconRes)
            setColorFilter(Ui.color(this@MainActivity, if (selected) R.color.arky_primary else R.color.arky_muted))
            layoutParams = LinearLayout.LayoutParams(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 24f))
                .apply { marginEnd = Ui.dp(this@MainActivity, 12f) }
        })
        val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        texts.addView(TextView(this).apply {
            setText(tool.nameRes)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            typeface = if (selected) Ui.medium else Typeface.DEFAULT
        })
        texts.addView(Ui.note(this, getString(tool.descRes)))
        item.addView(texts, Ui.weight())
        if (running) {
            item.addView(View(this).apply {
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
        if (OverlayService.sessionActive) {
            Toast.makeText(this, R.string.msg_tool_busy, Toast.LENGTH_SHORT).show()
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
        tabViews[Tab.SHOP]?.second?.setText(when (tool) {
            Tool.IDLE_FORGE -> R.string.tab_forge
            Tool.REPEAT_BATTLE -> R.string.tab_battle
            Tool.SECRET_SHOP -> R.string.tab_shop
        })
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
    }

    private fun updateBottomBar() {
        val activeColor = Ui.color(this, R.color.arky_primary)
        val idleColor = Ui.color(this, R.color.arky_muted)
        for ((tab, pair) in tabViews) {
            val active = tab == currentTab
            pair.first.setBackgroundColor(if (active) activeColor else 0x00000000)
            pair.second.setTextColor(if (active) activeColor else idleColor)
            pair.second.typeface = if (active) Ui.medium else Typeface.DEFAULT
            (pair.first.parent as? View)?.isSelected = active
        }
    }

    private fun toggleSound() {
        val next = !Prefs.load(this).soundEnabled
        Prefs.setSoundEnabled(this, next)
        refreshTopBar()
        Toast.makeText(this, if (next) R.string.btn_sound_on else R.string.btn_sound_off, Toast.LENGTH_SHORT).show()
        if (next) SoundAlert.play(this, false)
    }

    private fun toggleTheme() {
        val next = if (Ui.isDark(this)) "light" else "dark"
        val decor = window.decorView
        if (ValueAnimator.areAnimatorsEnabled() && decor.width > 0 && decor.height > 0) {
            themeTransitionBitmap?.takeUnless { it.isRecycled }?.recycle()
            themeTransitionBitmap = runCatching {
                Bitmap.createBitmap(decor.width, decor.height, Bitmap.Config.ARGB_8888).also { bmp ->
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
        rootView.addView(overlay, ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        overlay.animate()
            .alpha(0f)
            .setDuration(250L)
            .setInterpolator(PathInterpolator(0.2f, 0f, 0f, 1f))
            .withEndAction {
                (overlay.parent as? ViewGroup)?.removeView(overlay)
                if (!snap.isRecycled) snap.recycle()
            }
            .start()
    }

    private var errorPrompt: AlertDialog? = null
    private var activeReport: ReportDialog? = null

    private fun showReportDialog(prefillError: String? = null, initialState: ReportDialog.State? = null) {
        lateinit var ref: ReportDialog
        ref = BugReport.show(this, saveAs = { zip ->
            pendingZip = zip
            runCatching { saveZipLauncher.launch(zip.name) }.onFailure { pendingZip = null; BugReport.openIssue(this) }
        }, prefillError = prefillError, initialState = initialState, onClosed = {
            if (activeReport === ref) activeReport = null
        })
        activeReport = ref
    }

    private fun maybeShowErrorPrompt() {
        if (errorPrompt?.isShowing == true) return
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
        errorPrompt = AlertDialog.Builder(this)
            .setTitle(R.string.title_something_went_wrong)
            .setView(box)
            .setPositiveButton(R.string.btn_report_problem) { _, _ ->
                if (mute.isChecked) Prefs.muteErrorPromptToday(this, tool)
                showReportDialog(prefillError = err)
            }
            .setNegativeButton(R.string.btn_close) { _, _ ->
                if (mute.isChecked) Prefs.muteErrorPromptToday(this, tool)
            }
            .setOnDismissListener { errorPrompt = null }
            .show()
    }

    private fun showOverflowMenu(anchor: View) {
        val s = Prefs.load(this)
        val pm = PopupMenu(this, anchor)
        val m = pm.menu
        m.add(0, 1, 0, R.string.menu_check_updates)
        m.add(0, 2, 1, R.string.menu_notify_updates).apply { isCheckable = true; isChecked = s.checkUpdates }
        m.add(0, 6, 2, R.string.menu_usage_stats).apply { isCheckable = true; isChecked = UsageStats.isEnabled(this@MainActivity) }
        m.add(0, 3, 3, R.string.menu_download_page)
        m.add(0, 4, 4, R.string.menu_language)
        m.add(0, 5, 5, R.string.menu_support)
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
                5 -> showSupportDialog()
                6 -> {
                    if (UsageStats.isEnabled(this)) {
                        UsageStats.setEnabled(this, false)
                        item.isChecked = false
                    } else {
                        showUsageStatsDialog()
                    }
                }
            }
            true
        }
        pm.show()
    }

    private fun showLanguageDialog() {
        val cur = Strings.appLang(this)
        val codes = arrayOf("system", "en", "vi")
        val labels = arrayOf(getString(R.string.lang_system), getString(R.string.lang_en), getString(R.string.lang_vi))
        val idx = codes.indexOf(cur).coerceAtLeast(0)
        val dlg = AlertDialog.Builder(this)
            .setTitle(R.string.menu_language)
            .setSingleChoiceItems(labels, idx) { d, which ->
                d.dismiss()
                Prefs.setLanguage(this, codes[which])
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .create()
        dlg.create()
        dlg.findViewById<View>(androidx.appcompat.R.id.titleDividerNoCustom)?.visibility = View.GONE
        dlg.listView?.let {
            it.setPadding(it.paddingLeft, it.paddingTop, it.paddingRight, -Ui.dp(this, 6f))
            it.overScrollMode = View.OVER_SCROLL_NEVER
        }
        dlg.show()
        dlg.listView?.scrollIndicators = 0
    }

    private fun showUsageStatsDialog() {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 16f), Ui.dp(this@MainActivity, 24f), 0)
        }
        col.addView(Ui.body(this, getString(R.string.usage_stats_desc)), Ui.matchWrap())
        col.addView(Ui.note(this, getString(R.string.usage_stats_details)), Ui.matchWrap(Ui.dp(this, 12f)))
        scroll.addView(col)
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_usage_stats)
            .setView(scroll)
            .setPositiveButton(R.string.btn_turn_on) { _, _ -> UsageStats.setEnabled(this, true) }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    private fun showSupportDialog() {
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(Ui.dp(this@MainActivity, 24f), Ui.dp(this@MainActivity, 14f), Ui.dp(this@MainActivity, 24f), 0)
        }
        col.addView(ImageView(this).apply {
            setImageResource(R.drawable.donate_qr)
            adjustViewBounds = true
            contentDescription = getString(R.string.menu_support)
        }, LinearLayout.LayoutParams(Ui.dp(this, 240f), ViewGroup.LayoutParams.WRAP_CONTENT))
        col.addView(Ui.note(this, getString(R.string.support_qr_hint)).apply { gravity = Gravity.CENTER_HORIZONTAL },
            Ui.matchWrap(Ui.dp(this, 12f)))
        AlertDialog.Builder(this)
            .setTitle(R.string.menu_support)
            .setView(col)
            .setNegativeButton(R.string.btn_close, null)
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

    private fun offerUpdate() {
        val found = Prefs.foundUpdate(this)
        AlertDialog.Builder(this)
            .setTitle(getString(R.string.update_available, found?.first ?: ""))
            .setMessage(R.string.update_install_note)
            .setPositiveButton(R.string.btn_download) { _, _ ->
                UpdateChecker.openUrl(this, found?.second ?: UpdateChecker.RELEASES_URL)
            }
            .setNeutralButton(R.string.btn_install_help) { _, _ ->
                UpdateChecker.openUrl(this, getString(R.string.install_help_url))
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
    }

    private fun offerDownloadPage(msgRes: Int) {
        AlertDialog.Builder(this)
            .setMessage(msgRes)
            .setPositiveButton(R.string.btn_download) { _, _ -> UpdateChecker.openUrl(this, UpdateChecker.RELEASES_URL) }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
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
        val reconnect = state == AccessibilityState.DISCONNECTED || state == AccessibilityState.UNKNOWN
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
            val status = when (state) {
                AccessibilityState.OFF -> R.string.state_a11y_off
                AccessibilityState.CONNECTED -> R.string.state_a11y_connected
                AccessibilityState.DISCONNECTED -> R.string.state_a11y_disconnected
                AccessibilityState.UNKNOWN -> R.string.hint_a11y_disconnected
            }
            permRow(card, R.string.perm_a11y, state == AccessibilityState.CONNECTED, OnboardingActivity.STEP_A11Y, status)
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
        val hero = Ui.card(this)
        val start = Ui.button(this, getString(R.string.btn_start_overlay)) { onStartTapped() }
        start.minHeight = Ui.dp(this, 52f)
        start.textSize = 16f
        hero.addView(start, Ui.matchWrap())
        overlayNote = if (!OverlayService.panelAttached || OverlayService.closing) null else Ui.note(this, getString(R.string.overlay_running)).apply {
            setTextColor(Ui.color(this@MainActivity, R.color.ok_green))
        }
        val lastRun = lastRunLocalized()?.let { text -> Ui.note(this, "").also { it.text = fitAtDots(it, text) } }
        listOfNotNull(overlayNote, lastRun).forEach { hero.addView(it, Ui.matchWrap(Ui.dp(this, 4f))) }
        contentCol.addView(hero, Ui.matchWrap(Ui.dp(this, 8f)))

        val tool = Prefs.tool(this)
        val cfg = when (tool) {
            Tool.IDLE_FORGE -> forgeSettingsCard()
            Tool.REPEAT_BATTLE -> battleSettingsCard()
            Tool.SECRET_SHOP -> shopSettingsCard(s)
        }
        cfg.addView(Ui.divider(this), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            Ui.dp(this, 1f)).apply { topMargin = Ui.dp(this@MainActivity, 12f) })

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
            iconTint = ColorStateList.valueOf(Ui.chevronTint(this@MainActivity))
            setIconResource(Ui.chevron(advancedExpanded))
            val stateRes = if (advancedExpanded) R.string.state_expanded else R.string.state_collapsed
            ViewCompat.setStateDescription(this, getString(stateRes))
        }
        cfg.addView(advHead, Ui.matchWrap())

        if (advancedExpanded) {
            cfg.addView(Ui.body(this, getString(R.string.game_packages)), Ui.matchWrap())
            val packagesField = EditText(this).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                setText(s.gamePackages.joinToString("\n"))
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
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
                setText(R.string.opt_auto_dnd)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                isChecked = Prefs.autoDnd(this@MainActivity) && Perms.dnd(this@MainActivity)
                setOnCheckedChangeListener { sw, on ->
                    if (on && !Perms.dnd(this@MainActivity)) {
                        sw.isChecked = false
                        if (runCatching { startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)) }.isSuccess) {
                            Prefs.setAutoDnd(this@MainActivity, true)
                        } else {
                            runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }
                        }
                    } else {
                        Prefs.setAutoDnd(this@MainActivity, on)
                    }
                }
            }
            cfg.addView(dndSwitch, Ui.matchWrap(Ui.dp(this, 8f)))
            cfg.addView(Ui.note(this, getString(R.string.tip_auto_dnd)))

            val dimSwitch = MaterialSwitch(this).apply {
                setText(R.string.opt_dim_screen)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
                isChecked = Prefs.dimScreen(this@MainActivity)
                setOnCheckedChangeListener { _, on -> Prefs.setDimScreen(this@MainActivity, on) }
            }
            cfg.addView(dimSwitch, Ui.matchWrap(Ui.dp(this, 8f)))
            cfg.addView(Ui.note(this, getString(R.string.tip_dim_screen)))

            val risk = Ui.button(this, getString(R.string.btn_risk_notice), outlined = true) { Screens.showRisk(this) }
            risk.strokeWidth = 0
            risk.minHeight = Ui.dp(this, 48f)
            risk.gravity = Gravity.START or Gravity.CENTER_VERTICAL
            risk.setPaddingRelative(0, risk.paddingTop, 0, risk.paddingBottom)
            cfg.addView(risk, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = Ui.dp(this@MainActivity, 8f) })
        }
        contentCol.addView(cfg, Ui.matchWrap(Ui.dp(this, 8f)))
    }

    private fun confirmClearHistory(tool: Tool) {
        val dlg = AlertDialog.Builder(this)
            .setMessage(R.string.msg_clear_history)
            .setPositiveButton(R.string.btn_delete) { _, _ ->
                RunFiles.clearHistory(this, tool)
                shownRunId = null
                Toast.makeText(this, R.string.history_cleared, Toast.LENGTH_SHORT).show()
                renderTab()
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
        dlg.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(this, R.color.err_red))
    }

    private fun confirmDeleteDiagnostics() {
        val dlg = AlertDialog.Builder(this)
            .setMessage(R.string.msg_delete_diag)
            .setPositiveButton(R.string.btn_delete) { _, _ ->
                RunFiles.deleteDiagnostics(this)
                BugReport.deleteSavedCopies(this)
                shownRunId = null
                Toast.makeText(this, R.string.diag_deleted, Toast.LENGTH_SHORT).show()
                renderTab()
            }
            .setNegativeButton(R.string.btn_cancel, null)
            .show()
        dlg.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(Ui.color(this, R.color.err_red))
    }

    private fun shopSettingsCard(s: io.github.maiduchung2004.arkysuite.core.bot.Settings): LinearLayout {
        val cfg = Ui.card(this)
        val itemsHead = Ui.sectionRow(this, getString(R.string.box_items), firstInCard = true)
        itemsHead.gravity = Gravity.TOP
        itemsHead.addView(View(this), Ui.weight())
        itemsHead.addView(Ui.note(this, getString(R.string.max_buys)).apply {
            setPaddingRelative(0, paddingTop, Ui.dp(this@MainActivity, 4f), paddingBottom)
        })
        cfg.addView(itemsHead)
        val names = mapOf(Item.COVENANT to R.string.target_covenant, Item.MYSTIC to R.string.target_mystic,
            Item.FRIENDSHIP to R.string.target_friendship)
        val caps = mapOf(Item.COVENANT to R.string.lim_max_covenant, Item.MYSTIC to R.string.lim_max_mystic,
            Item.FRIENDSHIP to R.string.lim_max_friendship)
        val maxFields = mutableListOf<Pair<LinearLayout, EditText>>()
        for (item in Item.entries) {
            val cb = checkBox(iconText(Ui.itemIconRes(item), getString(names.getValue(item))), item in s.targets)
                .apply { contentDescription = getString(names.getValue(item)) }
            val f = numberField(s.limits.maxFor(item)).apply { contentDescription = getString(caps.getValue(item)) }
            enableLimitField(f, cb.isChecked)
            autoField(f, check = { badLimitText(f) }) {
                val v = parseCount(f) ?: return@autoField
                saveShop { st -> st.copy(limits = st.limits.withMax(item, v)) }
            }
            cb.setOnCheckedChangeListener { _, checked ->
                enableLimitField(f, checked)
                if (!checked) markField(f, null)
                saveShop { st -> st.copy(targets = if (checked) st.targets + item else st.targets - item) }
            }
            val r = Ui.row(this)
            r.addView(cb, Ui.weight())
            maxFields.add(r to f)
            cfg.addView(r, Ui.matchWrap())
        }

        cfg.addView(Ui.section(this, getString(R.string.sec_limits)))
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
        for ((r, f) in maxFields) {
            r.addView(f, LinearLayout.LayoutParams(fieldW, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
        }
        val refreshRow = Ui.row(this)
        refreshRow.addView(Ui.body(this, getString(R.string.lim_max_refreshes)), Ui.weight())
        val estimate = Ui.note(this, "").apply {
            getDrawable(R.drawable.ic_item_skystone)?.let { icon ->
                val height = Ui.dp(this@MainActivity, 18f)
                val width = (height.toFloat() * icon.intrinsicWidth / icon.intrinsicHeight).roundToInt()
                icon.setBounds(0, 0, width, height)
                setCompoundDrawablesRelative(icon, null, null, null)
            }
            compoundDrawablePadding = Ui.dp(this@MainActivity, 4f)
        }
        refreshRow.addView(estimate)
        refreshRow.addView(refreshes, LinearLayout.LayoutParams(fieldW, ViewGroup.LayoutParams.WRAP_CONTENT)
            .apply { marginStart = Ui.dp(this@MainActivity, 8f) })
        cfg.addView(refreshRow, Ui.matchWrap())
        fun showEstimate() {
            val cost = readRefresh()?.takeIf { it > 0 || retainedBudget() > 0 }?.let { it.toLong() * REFRESH_COST }
            updateSkyEquiv(estimate, cost)
        }
        refreshes.doAfterTextChanged { showEstimate() }
        showEstimate()
        cfg.addView(labeledField(getString(R.string.lim_shop_minutes), minutes, fieldW), Ui.matchWrap())

        cfg.addView(Ui.sectionRow(this, getString(R.string.sec_options), firstInCard = false) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tap_help)
        })
        cfg.addView(checkBox(getString(R.string.opt_random_delay), s.randomDelay) { on ->
            saveShop { it.copy(randomDelay = on) }
        }, Ui.matchWrap())
        cfg.addView(checkBox(getString(R.string.opt_random_offset), s.randomOffset) { on ->
            saveShop { it.copy(randomOffset = on) }
        }, Ui.matchWrap())

        cfg.addView(Ui.note(this, getString(R.string.hint_autosave)), Ui.matchWrap(Ui.dp(this, 8f)))
        return cfg
    }

    private fun battleSettingsCard(): LinearLayout {
        val bs = Prefs.loadBattle(this)
        val cfg = Ui.card(this)
        cfg.addView(Ui.note(this, getString(R.string.battle_hint)), Ui.matchWrap())

        cfg.addView(Ui.section(this, getString(R.string.sec_modes)))
        val runsLabel = Ui.body(this, getString(if (bs.story) R.string.lbl_battle_stages else R.string.lbl_battle_runs))
        val storyTip = Ui.note(this, getString(R.string.tip_battle_story)).apply { visibility = if (bs.story) View.VISIBLE else View.GONE }
        val modes = Ui.segmented(this, listOf(R.string.battle_mode_repeat, R.string.battle_mode_story),
            if (bs.story) 1 else 0) { index ->
            val story = index == 1
            runsLabel.setText(if (story) R.string.lbl_battle_stages else R.string.lbl_battle_runs)
            storyTip.visibility = if (story) View.VISIBLE else View.GONE
            saveBattleChange { it.copy(story = story) }
        }
        cfg.addView(modes, Ui.matchWrap())
        cfg.addView(storyTip, Ui.matchWrap())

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
        cfg.addView(Ui.row(this).apply {
            addView(runsLabel, Ui.weight())
            addView(runsField, LinearLayout.LayoutParams(battleW, ViewGroup.LayoutParams.WRAP_CONTENT))
        }, Ui.matchWrap())
        cfg.addView(checkBox(getString(R.string.opt_battle_auto_on), bs.autoOn) { on ->
            saveBattleChange { it.copy(autoOn = on) }
        }, Ui.matchWrap())

        cfg.addView(Ui.section(this, getString(R.string.sec_limits)))
        val leifRow = labeledField(getString(R.string.lbl_battle_max_leif), maxLeifField, battleW)
        fun enableMaxLeif(on: Boolean) {
            enableLimitField(maxLeifField, on)
            leifRow.alpha = if (on) 1f else 0.5f
            if (!on) markField(maxLeifField, null)
        }
        enableMaxLeif(bs.buyLeif)
        val buyLeif = checkBox(getString(R.string.opt_battle_buy_leif), bs.buyLeif) { on ->
            enableMaxLeif(on)
            saveBattleChange { it.copy(buyLeif = on) }
        }
        cfg.addView(withInfo(buyLeif) {
            Screens.helpDialog(this, R.string.title_energy_help, R.string.msg_energy_help)
        }, Ui.matchWrap())
        cfg.addView(leifRow, Ui.matchWrap())
        cfg.addView(labeledField(getString(R.string.lbl_battle_max_minutes), maxMinsField, battleW), Ui.matchWrap())
        cfg.addView(labeledField(getString(R.string.lbl_battle_minutes), battleMinsField, battleW), Ui.matchWrap())

        cfg.addView(Ui.sectionRow(this, getString(R.string.sec_options), firstInCard = false) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_tap_help)
        })
        cfg.addView(checkBox(getString(R.string.opt_random_delay), bs.tapDelay) { on ->
            saveBattleChange { it.copy(tapDelay = on) }
        }, Ui.matchWrap())
        cfg.addView(checkBox(getString(R.string.opt_random_offset), bs.tapOffset) { on ->
            saveBattleChange { it.copy(tapOffset = on) }
        }, Ui.matchWrap())

        cfg.addView(Ui.note(this, getString(R.string.hint_autosave)), Ui.matchWrap(Ui.dp(this, 8f)))
        return cfg
    }

    private fun forgeSettingsCard(): LinearLayout {
        val f = Prefs.loadForge(this)
        val fs = f.settings
        val cfg = Ui.card(this)
        lateinit var serverBtn: android.widget.Button
        serverBtn = Ui.button(this, getString(R.string.dropdown_value, fs.server), outlined = true) {
            val pm = PopupMenu(this, serverBtn)
            val names = ForgeServers.RESET_HOURS.keys.toList()
            names.forEachIndexed { i, name -> pm.menu.add(0, i, i, name) }
            pm.setOnMenuItemClickListener { item ->
                val name = names[item.itemId]
                serverBtn.text = getString(R.string.dropdown_value, name)
                saveForgeChange { it.copy(settings = it.settings.copy(server = name)) }
                true
            }
            pm.show()
        }.apply {
            minHeight = Ui.dp(this@MainActivity, 48f)
        }
        val serverRow = Ui.row(this)
        serverRow.addView(Ui.body(this, getString(R.string.lbl_server)), Ui.weight())
        serverRow.addView(serverBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        cfg.addView(serverRow, Ui.matchWrap())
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
        lateinit var sellBox: MaterialCheckBox
        for (pair in tasks.chunked(2)) {
            val r = Ui.row(this)
            pair.forEachIndexed { i, (label, on, set) ->
                val cb = checkBox(getString(label), on)
                if (label == R.string.opt_sell) sellBox = cb
                else cb.setOnCheckedChangeListener { _, checked -> saveForgeChange { it.copy(settings = set(it.settings, checked)) } }
                r.addView(cb, Ui.weight().apply { if (i == 0) marginEnd = Ui.dp(this@MainActivity, 8f) })
            }
            cfg.addView(r, Ui.matchWrap())
        }
        val sellField = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            styleNumberField(this)
            setText(if (fs.sellAt > 0) fs.sellAt.toString() else "")
            setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
            setHintTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
            hint = "0"
            maxLines = 1
            setHorizontallyScrolling(true)
            gravity = Gravity.END or Gravity.CENTER_VERTICAL
        }
        autoField(sellField, check = { if (Prefs.parseSellAt(sellField.text.toString()) == null) getString(R.string.err_sell_at) else null }) {
            val v = Prefs.parseSellAt(sellField.text.toString()) ?: return@autoField
            saveForgeChange { it.copy(settings = it.settings.copy(sellAt = v)) }
        }
        val sellRow = Ui.row(this)
        val sellNote = Ui.note(this, getString(R.string.tip_sell_at))
        fun enableSellAt(on: Boolean) {
            sellField.isEnabled = on
            sellRow.alpha = if (on) 1f else 0.5f
            sellNote.alpha = if (on) 1f else 0.5f
            if (!on) markField(sellField, null)
        }
        enableSellAt(sellBox.isChecked)
        sellBox.setOnCheckedChangeListener { _, checked ->
            enableSellAt(checked)
            saveForgeChange { it.copy(settings = it.settings.copy(sell = checked)) }
        }
        cfg.addView(sellRow, Ui.matchWrap(Ui.dp(this, 4f)))
        cfg.addView(sellNote, Ui.matchWrap())

        cfg.addView(Ui.sectionRow(this, getString(R.string.sec_limits), firstInCard = false) {
            Screens.helpDialog(this, R.string.sec_limits, R.string.msg_forge_limits_help)
        })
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
        fillLabeledField(sellRow, getString(R.string.lbl_sell_at), sellField, forgeW)
        cfg.addView(labeledField(getString(R.string.lbl_check_every), every, forgeW), Ui.matchWrap())
        cfg.addView(labeledField(getString(R.string.lbl_max_minutes), mins, forgeW), Ui.matchWrap())

        cfg.addView(Ui.sectionRow(this, getString(R.string.sec_options), firstInCard = false) {
            Screens.helpDialog(this, R.string.title_tap_help, R.string.msg_forge_tap_help)
        })
        cfg.addView(checkBox(getString(R.string.opt_random_delay), f.randomDelay) { on ->
            saveForgeChange { it.copy(randomDelay = on) }
        }, Ui.matchWrap())
        cfg.addView(checkBox(getString(R.string.opt_random_offset), f.randomOffset) { on ->
            saveForgeChange { it.copy(randomOffset = on) }
        }, Ui.matchWrap())

        cfg.addView(Ui.note(this, getString(R.string.hint_autosave)), Ui.matchWrap(Ui.dp(this, 8f)))
        return cfg
    }


    private fun decimalField(value: Double, blankHint: String?): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL
        styleNumberField(this)
        setText(if (value <= 0 && blankHint != null) "" else IdleForgeBot.g(value))
        setTextColor(Ui.color(this@MainActivity, R.color.arky_fg))
        setHintTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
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
        e.backgroundTintList = if (err != null) ColorStateList.valueOf(Ui.color(this, R.color.err_red)) else fieldTint
    }

    private fun isMarked(e: EditText): Boolean =
        e.error != null || e.backgroundTintList.let { it != null && it !== fieldTint }

    private val fieldTint: ColorStateList by lazy { Ui.fieldTint(this) }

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

    private fun onStartTapped() {
        val bad = flushSettings(showErrors = true)
        if (bad != null) {
            focusField(bad)
            Toast.makeText(this, R.string.err_field_focus, Toast.LENGTH_SHORT).show()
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
                Toast.makeText(this, R.string.log_empty, Toast.LENGTH_SHORT).show()
            } else {
                val cm = getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText("Arkysuite log", logLines.joinToString("\n")))
                Toast.makeText(this, R.string.log_copied, Toast.LENGTH_SHORT).show()
            }
        }, Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 8f) })
        actions.addView(Ui.button(this, getString(if (runId != null) R.string.btn_share_run else R.string.btn_share_diag),
            outlined = true) {
            val id = shownRun() ?: RunFiles.latestRunId(this, Prefs.tool(this))
            if (id == null) Toast.makeText(this, R.string.nothing_to_share, Toast.LENGTH_SHORT).show()
            else Screens.shareRun(this, id)
        }, Ui.weight())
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
        val sb = SpannableStringBuilder()
        for ((i, line) in logLines.withIndex()) {
            if (i > 0) sb.append('\n')
            val start = sb.length
            sb.append(line)
            if (line.contains("[BUY]")) {
                sb.setSpan(StyleSpan(Typeface.BOLD), start, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                continue
            }
            val colorRes = when {
                line.contains("[ERROR]") -> R.color.err_red
                line.contains("[WARN]") -> R.color.warn_amber
                line.contains("[DONE]") -> R.color.ok_green
                else -> continue
            }
            sb.setSpan(ForegroundColorSpan(Ui.color(this, colorRes)), start, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        v.text = sb
        if (runId == null) contentScroll.post { contentScroll.fullScroll(View.FOCUS_DOWN) }
        else contentScroll.post { contentScroll.scrollTo(0, 0) }
    }

    private fun renderHistoryTab() {
        val tool = Prefs.tool(this)
        val rows = RunFiles.readHistory(this, 20, tool)
        contentCol.addView(Ui.section(this, "${getString(R.string.sec_history)} (${rows.size})").apply {
            setPadding(0, 0, 0, paddingBottom)
        }, Ui.matchWrap())
        val actions = Ui.row(this)
        if (rows.isNotEmpty()) {
            actions.addView(dangerButton(getString(R.string.btn_clear_history)) { confirmClearHistory(tool) },
                Ui.weight().apply { marginEnd = Ui.dp(this@MainActivity, 8f) })
        }
        actions.addView(dangerButton(getString(R.string.btn_delete_diag)) { confirmDeleteDiagnostics() }, Ui.weight())
        for (i in 0 until actions.childCount) actions.getChildAt(i).apply {
            setPaddingRelative(Ui.dp(this@MainActivity, 12f), paddingTop, Ui.dp(this@MainActivity, 12f), paddingBottom)
        }
        contentCol.addView(actions, Ui.matchWrap(Ui.dp(this, 4f)))

        if (rows.isEmpty()) {
            contentCol.addView(emptyText(getString(R.string.hist_empty)), Ui.matchWrap(Ui.dp(this, 8f)))
            return
        }
        for (r in rows) {
            contentCol.addView(historyCard(r), Ui.matchWrap(Ui.dp(this, 8f)))
        }
    }

    private fun formatStopReason(r: Map<String, String>): Pair<String, Boolean> {
        val reasonKey = r["stop_reason"] ?: ""
        val rs = StopReason.entries.firstOrNull { it.key == reasonKey }
        val pill = when (rs) {
            StopReason.A11Y_DISCONNECTED -> R.string.hint_a11y_disconnected
            StopReason.BUY_UNVERIFIED -> R.string.hist_buy_unverified
            StopReason.UNCERTAIN_BUY -> R.string.hist_uncertain_buy
            StopReason.WRONG_ITEM, StopReason.WRONG_ITEM_OPEN -> R.string.hist_wrong_item
            StopReason.RESOURCE_LOW -> R.string.hist_resource_low
            StopReason.TOUCH_BUSY -> R.string.hist_touch_busy
            StopReason.FORGE_SCREEN_CHANGED -> R.string.hist_forge_screen_changed
            StopReason.FORGE_FORBIDDEN_TAP -> R.string.hist_forge_forbidden_tap
            StopReason.FORGE_UNEXPECTED -> R.string.hist_forge_unexpected
            StopReason.FORGE_NO_EFFECT -> R.string.hist_forge_no_effect
            StopReason.FORGE_POPUP_STUCK -> R.string.hist_forge_popup_stuck
            StopReason.FORGE_SELL_NOT_LESS -> R.string.hist_forge_sell_not_less
            else -> 0
        }
        val args = when (rs) {
            StopReason.MAX_REFRESHES -> listOf(r["refreshes"]?.toLongOrNull()?.let { NumFmt.number(it) } ?: "-")
            StopReason.FORGE_TIME_UP -> listOf(r["minutes"]?.toDoubleOrNull()?.let { IdleForgeBot.g(it) } ?: "-")
            StopReason.FORGE_UNKNOWN_SCREEN -> listOf(IdleForgeBot.g(IdleForgeBot.UNKNOWN_WAIT / 1000.0))
            StopReason.FORGE_CHALLENGE_STUCK -> listOf(IdleForgeBot.g(IdleForgeBot.CHALLENGE_RUN_MAX / 1000.0))
            StopReason.FORGE_CHALLENGE_LOST_STREAK -> listOf(IdleForgeBot.LOSS_STREAK_MAX.toString())
            StopReason.FORGE_FEVER_IGNORED_TIRED -> listOf(IdleForgeBot.FEVER_TIRED_MISSES.toString())
            StopReason.FORGE_UPGRADE_NO_CHANGE, StopReason.FORGE_FEVER_NO_EFFECT -> listOf(IdleForgeBot.MAX_TAP_TRIES.toString())
            else -> emptyList()
        }
        val text = runCatching {
            if (pill != 0) getString(pill)
            else if (rs != null) Strings.stop(this, rs, args).substringBefore(" (").substringBefore(":").take(54) else reasonKey
        }.getOrDefault(reasonKey)
        return text to (rs?.isError == true)
    }

    private fun runDuration(r: Map<String, String>): String {
        val raw = r["minutes"] ?: return "-"
        val mins = raw.toDoubleOrNull() ?: return raw
        return Strings.duration(this, (mins * 60_000).toLong())
    }

    private fun fitAtDots(note: TextView, text: String): String {
        val col = if (contentCol.width > 0) contentCol.width - contentCol.paddingLeft - contentCol.paddingRight
            else resources.displayMetrics.widthPixels - Ui.dp(this, 32f)
        val room = col - Ui.dp(this, 32f)
        fun fit(line: String): List<String> {
            val parts = line.split(" · ")
            if (parts.size < 2 || note.paint.measureText(line) <= room) return listOf(line)
            val k = (1 until parts.size).minBy { i ->
                maxOf(note.paint.measureText(parts.take(i).joinToString(" · ")),
                    note.paint.measureText(parts.drop(i).joinToString(" · ")))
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
            Tool.SECRET_SHOP -> listOf(
                getString(R.string.summary_refreshes_skystone_gold, n("refreshes"), n("skystone_spent"), n("gold_spent")),
                getString(R.string.summary_covenant_mystic_friendship, n("covenant"), n("mystic"), n("friendship")))
        }
        return Strings.lastRunText(parts, runDuration(r).takeIf { it != "-" }, reason)
    }

    private fun historyCard(r: Map<String, String>): View {
        fun n(k: String) = r[k]?.toLongOrNull()?.let { NumFmt.number(it) } ?: (r[k]?.takeIf { it.isNotBlank() } ?: "-")
        val (reason, isErr) = formatStopReason(r)
        val runId = r["started"]
        val started = runId?.let { RunLogs.shortTime(it) } ?: "-"

        val card = Ui.card(this)
        val top = Ui.row(this)
        top.addView(Ui.body(this, "$started · ${runDuration(r)}").apply {
            typeface = Ui.medium
        }, Ui.weight())
        top.addView(Ui.pill(this, reason,
            R.color.arky_card, if (isErr) R.color.err_red else R.color.ok_green).also { pill ->
                Ui.tones(this).let { Ui.recolor(pill, if (isErr) it.errFill else it.okFill) }
            })
        card.addView(top, Ui.matchWrap())

        val metrics = when (Tool.of(r["tool"])) {
            Tool.IDLE_FORGE -> getString(R.string.hist_row_forge, n("sold"), n("upgrades"), n("fevers"), n("challenges"),
                n("missions"), n("requests"))
            Tool.REPEAT_BATTLE -> getString(R.string.hist_row_battle, n("battle_runs"), n("battle_leif"))
            Tool.SECRET_SHOP -> getString(R.string.hist_row, n("refreshes"), n("skystone_spent"), n("covenant"),
                n("mystic"), n("friendship"))
        }
        card.addView(Ui.note(this, metrics), Ui.matchWrap(Ui.dp(this, 4f)))
        val unv = r["unverified"]?.toIntOrNull() ?: 0
        if (unv > 0) {
            card.addView(Ui.note(this, getString(R.string.hist_unverified, unv.toString())).apply {
                setTextColor(Ui.color(this@MainActivity, R.color.warn_amber))
            })
        }
        val hasLog = RunFiles.hasLog(this, runId)
        if (hasLog) {
            card.addView(TextView(this).apply {
                setText(R.string.hist_view_log)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                setTextColor(Ui.color(this@MainActivity, R.color.arky_primary))
                typeface = Ui.medium
                gravity = Gravity.END
            }, Ui.matchWrap(Ui.dp(this, 4f)))
        }
        Ui.tappableCard(card, if (hasLog) getString(R.string.hist_view_log) else null) { openRunLog(runId) }
        return card
    }

    private fun numberField(value: Int): EditText = EditText(this).apply {
        inputType = InputType.TYPE_CLASS_PHONE
        styleNumberField(this)
        setText(if (value > 0) NumFmt.number(value.toLong()) else "")
        setTextColor(dimWhenDisabled(Ui.color(this@MainActivity, R.color.arky_fg)))
        setHintTextColor(dimWhenDisabled(Ui.color(this@MainActivity, R.color.arky_muted)))
        hint = getString(R.string.ph_no_limit)
        maxLines = 1
        setHorizontallyScrolling(true)
        gravity = Gravity.END or Gravity.CENTER_VERTICAL
    }

    private fun enableLimitField(f: EditText, on: Boolean) {
        f.isEnabled = on
        f.hint = if (on) getString(R.string.ph_no_limit) else null
    }

    private fun styleNumberField(e: EditText) {
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
        e.backgroundTintList = fieldTint
    }

    private fun dimWhenDisabled(color: Int): ColorStateList = ColorStateList(
        arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf()),
        intArrayOf((color and 0x00FFFFFF) or 0x61000000, color))

    private fun labeledField(label: String, field: View, width: Int): LinearLayout =
        Ui.row(this).also { fillLabeledField(it, label, field, width) }

    private fun fillLabeledField(row: LinearLayout, label: String, field: View, width: Int) {
        row.addView(Ui.body(this, label), Ui.weight())
        row.addView(field, LinearLayout.LayoutParams(width, ViewGroup.LayoutParams.WRAP_CONTENT))
    }

    private fun fitWidth(longest: String, vararg fields: EditText): Int = fields.maxOf { f ->
        val p = f.paint
        val text = maxOf(p.measureText(longest), p.measureText(f.hint?.toString() ?: ""))
        ceil(text + p.measureText("0")).toInt() + f.paddingLeft + f.paddingRight
    }

    private fun updateSkyEquiv(view: TextView, cost: Long?) {
        view.visibility = if (cost != null) View.VISIBLE else View.GONE
        if (cost == null) return
        val (text, rounded) = NumFmt.compactNumber(cost)
        view.text = if (rounded) getString(R.string.refresh_input_rounded, text) else text
        val exact = getString(R.string.sky_equiv, NumFmt.number(cost))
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
            if (onChange != null) setOnCheckedChangeListener { _, on -> onChange(on) }
        }

    private fun iconText(iconRes: Int, text: String): CharSequence {
        val d = ContextCompat.getDrawable(this, iconRes)?.mutate() ?: return text
        val box = Ui.dp(this, 24f)
        val scale = box.toFloat() / maxOf(d.intrinsicWidth, d.intrinsicHeight, 1)
        d.setBounds(0, 0, (d.intrinsicWidth * scale).roundToInt(), (d.intrinsicHeight * scale).roundToInt())
        return SpannableStringBuilder("\uFFFC").append(text).apply {
            setSpan(CenteredIconSpan(d, box, Ui.dp(this@MainActivity, 8f), Ui.dp(this@MainActivity, 4f)), 0, 1,
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
    }

    private fun withInfo(label: TextView, onInfo: () -> Unit): LinearLayout {
        val row = Ui.row(this).apply {
            clipChildren = false
            clipToPadding = false
            gravity = Gravity.CENTER_VERTICAL
        }
        label.setPadding(label.paddingLeft, 0, 0, 0)
        label.gravity = Gravity.CENTER_VERTICAL
        val info = Ui.infoBtn(this, onInfo)
        row.addView(label, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))
        row.addView(info)
        row.addOnLayoutChangeListener { v, left, _, right, _, _, _, _, _ ->
            val lp = info.layoutParams as ViewGroup.MarginLayoutParams
            val max = right - left - v.paddingLeft - v.paddingRight - (lp.width + lp.marginStart)
            if (max > 0 && label.maxWidth != max) label.post { label.maxWidth = max }
        }
        return row
    }

    private fun emptyText(text: String): TextView = Ui.body(this, text).apply {
        setTextColor(Ui.color(this@MainActivity, R.color.arky_muted))
    }

    private fun dangerButton(text: String, onClick: () -> Unit): MaterialButton =
        Ui.button(this, text, outlined = true, onClick = onClick).apply {
            val red = Ui.color(this@MainActivity, R.color.err_red)
            setTextColor(red)
            strokeColor = ColorStateList.valueOf(red)
            rippleColor = ColorStateList.valueOf((red and 0x00FFFFFF) or 0x1F000000)
        }

    private fun showGame() {
        val launch = Prefs.lastGamePackage(this)?.let { runCatching { packageManager.getLaunchIntentForPackage(it) }.getOrNull() }
        if (launch != null && runCatching { startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.isSuccess) return
        moveTaskToBack(true)
    }

    private fun checkPermissions(): Boolean {
        if (OverlayService.closing) {
            Toast.makeText(this, R.string.overlay_closing, Toast.LENGTH_SHORT).show()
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
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_LONG).show()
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
            Toast.makeText(this, R.string.overlay_running, Toast.LENGTH_SHORT).show()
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
        private const val STATE_PENDING_ZIP = "pending_zip"
        private const val STATE_TAB = "tab"
        private const val STATE_PERMS_OPEN = "perms_open"
        private const val STATE_ADVANCED_OPEN = "advanced_open"
        private const val STATE_SHOWN_RUN = "shown_run"
        private const val STATE_SHOWN_RUN_COUNT = "shown_run_count"
        private const val STATE_REPORT_DIALOG = "report_dialog"
        private const val STATE_PENDING_START = "pending_start_request"
        private const val START_WAIT_MS = 5_000L
        private const val MAX_BUYS_SAMPLE = "9,999"
        private const val FORGE_SAMPLE = "999.5"
        @Volatile
        private var themeTransitionBitmap: Bitmap? = null
    }
}

private class CenteredIconSpan(private val icon: Drawable, private val box: Int, private val lead: Int,
                               private val gap: Int) : ReplacementSpan() {
    override fun getSize(paint: Paint, text: CharSequence?, start: Int, end: Int, fm: Paint.FontMetricsInt?): Int {
        if (fm != null) {
            val p = paint.fontMetricsInt
            val extra = (icon.bounds.height() - (p.descent - p.ascent)).coerceAtLeast(0)
            fm.ascent = p.ascent - extra / 2
            fm.descent = p.descent + (extra - extra / 2)
            fm.top = minOf(p.top, fm.ascent)
            fm.bottom = maxOf(p.bottom, fm.descent)
        }
        return lead + box + gap
    }

    override fun draw(canvas: Canvas, text: CharSequence?, start: Int, end: Int, x: Float, top: Int, y: Int,
                      bottom: Int, paint: Paint) {
        val p = paint.fontMetricsInt
        val centerY = y + (p.ascent + p.descent) / 2f
        canvas.withTranslation(x + lead + (box - icon.bounds.width()) / 2f, centerY - icon.bounds.height() / 2f) {
            icon.draw(this)
        }
    }
}
