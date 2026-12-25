package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.content.SharedPreferences
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Toast
import io.github.maiduchung2004.arkysuite.core.bot.FrameSource
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.Settings
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.bot.StopRequested
import io.github.maiduchung2004.arkysuite.core.draft.DraftAdvisor
import io.github.maiduchung2004.arkysuite.core.draft.DraftEnd
import io.github.maiduchung2004.arkysuite.core.draft.DraftEnds
import io.github.maiduchung2004.arkysuite.core.draft.DraftGeometry
import io.github.maiduchung2004.arkysuite.core.draft.DraftLayout
import io.github.maiduchung2004.arkysuite.core.draft.DraftScreens
import io.github.maiduchung2004.arkysuite.core.draft.DraftSettings
import io.github.maiduchung2004.arkysuite.core.draft.DraftSlot
import io.github.maiduchung2004.arkysuite.core.draft.DraftSound
import io.github.maiduchung2004.arkysuite.core.draft.DraftTemplates
import io.github.maiduchung2004.arkysuite.core.draft.DraftView
import io.github.maiduchung2004.arkysuite.core.draft.DraftVision
import io.github.maiduchung2004.arkysuite.core.draft.DraftWatch
import io.github.maiduchung2004.arkysuite.core.draft.DraftWatchListener
import io.github.maiduchung2004.arkysuite.core.draft.GeometrySearch
import io.github.maiduchung2004.arkysuite.core.draft.HeroElement
import io.github.maiduchung2004.arkysuite.core.draft.HeroRole
import io.github.maiduchung2004.arkysuite.core.draft.MatchContext
import io.github.maiduchung2004.arkysuite.core.draft.PanelChoice
import io.github.maiduchung2004.arkysuite.core.draft.PanelPlacer
import io.github.maiduchung2004.arkysuite.core.draft.ScreenSize
import io.github.maiduchung2004.arkysuite.core.draft.Side
import io.github.maiduchung2004.arkysuite.core.draft.msToNextSecond
import io.github.maiduchung2004.arkysuite.core.draft.withChanges
import io.github.maiduchung2004.arkysuite.core.draft.words
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.feedback.RunEnd
import io.github.maiduchung2004.arkysuite.core.geometry.Geometry
import io.github.maiduchung2004.arkysuite.core.geometry.IntRect
import io.github.maiduchung2004.arkysuite.core.image.Img
import io.github.maiduchung2004.arkysuite.core.text.Level
import io.github.maiduchung2004.arkysuite.core.text.LogEvent
import io.github.maiduchung2004.arkysuite.core.text.RunLogLines
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import kotlin.math.ceil

class DraftSession(
    private val service: Context,
    private val windowContext: Context,
    private val capture: CaptureFrameSource,
    private val tool: Tool,
    private val playSound: (Int) -> Unit,
    private val onPanelError: (step: String, error: Exception) -> Unit,
    private val onEnd: (DraftEnd) -> Unit,
) : DraftPanelView.Listener, DraftWatchListener {
    private data class Look(val language: String, val density: Int, val fontScale: Float)

    private val main = Handler(Looper.getMainLooper())
    private val windows = windowContext.getSystemService(WindowManager::class.java)
    private val prefs = Prefs.sp(service)
    private val stopping = CountDownLatch(1)
    private val countUse = UsageStats.forRun(service, tool)
    private val actions = Executors.newSingleThreadExecutor { Thread(it, "arkysuite-draft-actions").apply { isDaemon = true } }
    private val soundByDefault = Settings().soundEnabled
    private val nextView = AtomicReference<DraftView?>()
    private val drawNext = Runnable { nextView.getAndSet(null)?.let(::draw) }
    private val drawClock = Runnable { showClock() }
    private val noteWhereThePanelIs = Runnable { notePanelRect() }
    private val settingsChanged = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        if (key == null || key.startsWith(DraftSettings.PREFIX)) followSettings()
    }

    @Volatile private var asked: StopReason? = null
    @Volatile private var failure: Throwable? = null
    @Volatile private var watch: DraftWatch? = null
    @Volatile private var geometry: Geometry? = null
    @Volatile private var likelyGeometry: Geometry? = null
    @Volatile private var hasTurned = false
    @Volatile private var stored = MatchContext()
    @Volatile private var icons = emptyMap<String, Bitmap>()

    private var look = lookNow()
    private var placer = newPlacer()
    private var shown = DraftView.LOADING
    private var panel: DraftPanelView? = null
    private var place = WindowManager.LayoutParams()
    private var isCovered = false
    @Volatile private var percent = 0

    var thread: Thread? = null
        private set

    fun start(): Boolean {
        if (thread != null || asked != null || !openWindow("add Draft Helper panel")) return false
        val runId = RunFiles.newRunId()
        Prefs.setLastRunId(service, tool, runId)
        LiveLog.startRun(runId)
        prefs.registerOnSharedPreferenceChangeListener(settingsChanged)
        thread = BotThread(tool) { work(runId) }.also { it.start() }
        return true
    }

    fun stop(reason: StopReason = StopReason.USER) {
        synchronized(stopping) { if (asked == null) asked = reason }
        halt()
        if (Looper.myLooper() == Looper.getMainLooper()) closeWindow() else main.post(::closeWindow)
    }

    fun screenChanged() {
        if (panel == null) return
        hasTurned = true
        val now = lookNow()
        if (now == look) {
            movePanel()
            return
        }
        look = now
        placer = newPlacer()
        removeWindow()
        if (!openWindow("reopen Draft Helper panel")) stop()
    }

    fun settingsShown(visible: Boolean) {
        isCovered = visible
        if (visible) movePanel() else screenChanged()
    }

    private fun halt() {
        stopping.countDown()
        watch?.stop()
    }

    private fun fail(e: Throwable) {
        if (failure == null) failure = e
        halt()
    }

    private fun work(runId: String) {
        val log = AndroidBotLog(Strings.localized(service), runId) { _, _ -> }
        val phone = PhoneWatch(service, log)
        var watched: DraftEnd? = null
        try {
            log.begin(tool, "display ${capture.displayW}x${capture.displayH} dpi ${look.density}", settingsText())
            phone.start()
            watched = prepare(log).run()
        } catch (e: Throwable) {
            if (failure == null) failure = e
        }
        actions.shutdown()
        ignoreErrors { actions.awaitTermination(LAST_ACTION_MS, TimeUnit.MILLISECONDS) }
        watch = null
        ignoreErrors { giveBackTheCapture() }
        val end = DraftEnds.of(asked, failure, watched)
        ignoreErrors { report(log, runId, end) }
        phone.stop()
        log.close(if (end.isError) RunResult.FAILED else RunResult.of(end.reason), end.reason.key, "")
        ignoreErrors { RunFiles.pruneRuns(service) }
        main.post {
            closeWindow()
            onEnd(end)
        }
    }

    private fun prepare(log: AndroidBotLog): DraftWatch {
        capture.needHudAlt = false
        capture.wideAnchors = DraftLayout.WIDE_ANCHORS
        capture.relockOnChange = true
        capture.onSlowGrab = { log.trace { "[slow] capture=${it}ms" } }
        capture.onFirstPicture = { log.trace { "[attach] first picture=${it}ms" } }
        capture.resetGeometry()
        log.trace { "capture ${capture.capW}x${capture.capH} display ${capture.displayW}x${capture.displayH}" }
        DraftEnds.requireReadable(ScreenSize(capture.gameW, capture.gameH))
        val assets = DraftData.load(service).assets
        val templates = templates(log)
        val reader = DraftVision(templates, assets)
        continueOrStop()
        log.trace { "match data ${assets.info.matches} matches, ${assets.info.firstDay} to ${assets.info.lastDay}" }
        for (problem in DraftPrefs.downloadProblems(service)) log.trace { problem }
        val game = Game(log)
        icons = DraftBitmaps.icons()
        stored = DraftPrefs.load(service)
        val made = DraftWatch(
            game, game, reader, DraftScreens(assets), DraftAdvisor(assets), assets.heroes, assets.model.rules, stored,
            MonotonicClock, UntilStopped(), log, ::bellIsOn, this, countUse,
        )
        capture.resume()
        watch = made
        if (stopping.count == 0L) made.stop()
        main.post(::followSettings)
        return made
    }

    private fun templates(log: AndroidBotLog): DraftTemplates {
        val stock = DraftPictureStore.stockNow(service)
        check(stock.canStart) { "hero pictures: ${stock.state}" }
        continueOrStop()
        val present = stock.present
        val list = DraftPictureStore.list(service)
        val key = DraftTemplates.key(list, list.files.map { it.name } - present.map { it.name }.toSet())
        val file = DraftPictureStore.templates(service)
        DraftTemplates.load(file, key)?.let { return it }
        val began = MonotonicClock.nowMs()
        var unreadable = 0
        val made = DraftTemplates.build(present, { done -> showProgress(done * 100 / present.size) }) { picture ->
            continueOrStop()
            DraftPictureStore.read(service, picture.name)?.let(DraftBitmaps::forTemplates).also { if (it == null) unreadable++ }
        }
        continueOrStop()
        val saved = unreadable == 0 && made.save(file, key)
        log.trace { "templates of ${present.size} pictures in ${MonotonicClock.nowMs() - began} ms, $unreadable not decoded, saved=$saved" }
        return made
    }

    private fun continueOrStop() {
        capture.stopReason?.let(::stop)
        if (stopping.count == 0L) throw StopRequested()
    }

    private fun showProgress(now: Int) {
        if (now == percent) return
        percent = now
        main.post { panel?.showProgress(now) }
    }

    private fun giveBackTheCapture() {
        capture.onSlowGrab = null
        capture.onFirstPicture = null
        capture.unlockGeometry()
        capture.wideAnchors = emptyMap()
        capture.relockOnChange = false
        capture.needHudAlt = true
        capture.pause()
    }

    private fun report(log: AndroidBotLog, runId: String, end: DraftEnd) {
        val words = end.words
        log.log(LogEvent(words.key, words.args, if (end.isError) Level.ERROR else Level.DONE, MonotonicClock.wallMs()))
        if (end.isError) Prefs.setLastErrorStop(service, tool, RunEnd(runId, end.reason.key, MonotonicClock.wallMs()))
        if (!end.isError) AskSending.runEnded(service)
        val cause = end.cause
        if (end.reason == StopReason.UNEXPECTED && cause != null) {
            log.trace { RunLogLines.stack(cause) }
            ErrorReports.report(service, tool, cause)
        }
        if (end.isError && FeedbackCore.isReportableStop(end.reason)) {
            Prefs.setPendingErrorReport(service, tool, Strings.byKey(Strings.localized(service), words.key, words.args))
        }
    }

    private fun settingsText() = DraftPrefs.load(service).let { "rank=${it.myGrade}, opponent=${it.oppGrade}, rule=${it.rule}, heroes=${it.owned.size}" }

    private inner class UntilStopped : Sleeper {
        override fun sleep(ms: Long) {
            stopping.await(ms, TimeUnit.MILLISECONDS)
        }
    }

    private inner class Game(private val log: AndroidBotLog) : FrameSource, DraftGeometry {
        private val search = GeometrySearch()
        private var isRead = false
        private var noted: StopReason? = null

        override val geometry: Geometry? get() = capture.geometry

        override fun grab(): Img? {
            if (hasTurned) {
                hasTurned = false
                search.startOver()
            }
            if (isRead) return nextPicture()
            val guess = search.nextGuess(capture.capW, capture.capH, captureScale())
            if (guess != null) {
                capture.lockGeometry(guess, isGuess = true)
                return nextPicture()
            }
            noteProblem(capture.measure())
            if (noted == StopReason.GAME_NOT_ON_TOP) search.startOver() else search.measured(capture.geometry)
            useLikelyPicture()
            return null
        }

        private fun nextPicture(): Img? = capture.grab().also { noteProblem(it != null) }

        private fun noteProblem(isGameSeen: Boolean) {
            val now = capture.lastProblem
            if (now != null && now != noted) log.trace { "no game picture: ${now.key} ${capture.lastProblemArgs.joinToString(" ")}".trimEnd() }
            if (now != null || isGameSeen) noted = now
        }

        override fun draftScreenRead() {
            if (isRead) return
            val found = capture.geometry ?: return
            capture.lockGeometry(found)
            search.read(found)
            isRead = true
            log.trace { "geometry ${found.key} base ${found.baseW}x${found.baseH}" }
            usePanelPlacesOf(found)
        }

        override fun measureAgain() {
            isRead = false
            search.startOver()
            capture.resetGeometry()
            likelyGeometry = null
            usePanelPlacesOf(null)
        }

        private fun captureScale() = capture.capW.toDouble() / maxOf(1, capture.gameW)

        private fun useLikelyPicture() {
            val now = search.likely
            if (now == likelyGeometry) return
            likelyGeometry = now
            main.post(::movePanel)
        }

        private fun usePanelPlacesOf(found: Geometry?) {
            this@DraftSession.geometry = found
            main.post(::movePanel)
        }
    }

    private fun bellIsOn(): Boolean = prefs.getBoolean(Prefs.SOUND_ENABLED, soundByDefault)

    override fun show(view: DraftView) {
        if (nextView.getAndSet(view) == null) main.post(drawNext)
    }

    override fun play(sound: DraftSound) {
        val file = when (sound) {
            DraftSound.TURN -> R.raw.draft_turn
            DraftSound.BAN -> R.raw.draft_ban
            DraftSound.LOW_TIME -> R.raw.draft_low_time
        }
        main.post { if (panel != null) playSound(file) }
    }

    override fun save(settings: MatchContext) {
        synchronized(prefs) {
            val before = stored
            stored = settings
            DraftPrefs.save(service, DraftPrefs.load(service).withChanges(before, settings))
        }
    }

    private fun followSettings() {
        if (watch == null) return
        val (before, now) = synchronized(prefs) { stored to DraftPrefs.load(service).also { stored = it } }
        if (now == before) return
        act {
            if (now.myGrade != before.myGrade) chooseMyGrade(now.myGrade)
            if (now.oppGrade != before.oppGrade) chooseOpponentGrade(now.oppGrade)
            if (now.rule != before.rule) chooseRule(now.rule)
            if (now.owned != before.owned) chooseHeroes(now.owned)
        }
    }

    private fun act(action: DraftWatch.() -> Unit) {
        val target = watch ?: return
        ignoreErrors {
            actions.execute {
                try {
                    target.action()
                } catch (e: Throwable) {
                    fail(e)
                }
            }
        }
    }

    override fun onOpen() {
        if (watch == null) Toast.makeText(panel?.context ?: return, R.string.draft_loading, Toast.LENGTH_SHORT).show()
        act { openCard() }
    }

    override fun onClose() = act { closeCard() }

    override fun onCorrect() = act { openBoard() }

    override fun onBack() = act { back() }

    override fun onStop() = stop()

    override fun onSlot(slot: DraftSlot) = act { openSlot(slot) }

    override fun onElement(element: HeroElement) = act { press(element) }

    override fun onRole(role: HeroRole) = act { press(role) }

    override fun onHero(code: String?) = act { chooseHero(code) }

    override fun onChoice(what: PanelChoice, value: String?) = act {
        when (what) {
            PanelChoice.MY_RANK -> chooseMyGrade(value)
            PanelChoice.OPPONENT_RANK -> chooseOpponentGrade(value)
            PanelChoice.WARFARE -> chooseRule(value)
            PanelChoice.FIRST_PICK -> chooseFirstPick(Side.of(value))
        }
    }

    override fun onDrag(dx: Int, dy: Int) {
        if (placer.drag(dx, dy, geometry, screen(), likelyGeometry) != null) movePanel()
    }

    override fun onDragEnd() {
        placer.letGo(geometry, screen(), likelyGeometry)
        movePanel()
    }

    override fun onPanelLayout() {
        main.post(::fitPlace)
        main.removeCallbacks(noteWhereThePanelIs)
        main.post(noteWhereThePanelIs)
    }

    private fun draw(view: DraftView) {
        shown = view
        placer.show(view)
        movePanel()
        showClock()
    }

    private fun showClock() {
        main.removeCallbacks(drawClock)
        val view = panel ?: return
        val now = MonotonicClock.nowMs() / 1000.0
        view.showTop(shown.lineTop(now))
        shown.clock?.msToNextSecond(now)?.let { main.postDelayed(drawClock, it + CLOCK_MARGIN_MS) }
    }

    private fun screen() = ScreenSize(capture.displayW, capture.displayH)

    private fun newPlacer() = PanelPlacer(ceil(BUBBLE_DP * windowContext.resources.displayMetrics.density).toInt()).also { it.show(DraftView.LOADING) }

    private fun lookNow(): Look = windowContext.resources.configuration.let { Look(Strings.appLang(service), it.densityDpi, it.fontScale) }

    private fun viewContext(): Context {
        val localized = Strings.localized(windowContext)
        val now = localized.resources.configuration
        if (now.fontScale <= LARGEST_FONT_SCALE) return localized
        return localized.createConfigurationContext(Configuration(now).apply { fontScale = LARGEST_FONT_SCALE })
    }

    private fun openWindow(step: String): Boolean {
        val view = DraftPanelView(viewContext(), { icons[it] }, this)
        panel = view
        place = windowPlace()
        view.showProgress(percent)
        draw(shown)
        try {
            windows.addView(view, place)
        } catch (e: Exception) {
            removeWindow()
            onPanelError(step, e)
            return false
        }
        notePanelRectSoon()
        return true
    }

    private fun windowPlace() = WindowManager.LayoutParams(
        WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
        PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        title = service.getString(R.string.app_name)
    }

    private fun fitPlace() {
        val view = panel ?: return
        if (shown.page != null) placer.shownHeight(view.height)
        movePanel()
    }

    private fun movePanel() {
        val view = panel ?: return
        val spot = placer.place(geometry, screen(), likelyGeometry).takeUnless { isCovered }
        view.visibility = if (spot != null) View.VISIBLE else View.INVISIBLE
        if (spot == null) {
            capture.panelRect = null
            return
        }
        view.show(shown, spot)
        val height = if (shown.page != null) WindowManager.LayoutParams.WRAP_CONTENT else spot.h
        if (place.x == spot.x && place.y == spot.y && place.width == spot.w && place.height == height && capture.panelRect != null) return
        place.x = spot.x
        place.y = spot.y
        place.width = spot.w
        place.height = height
        capture.panelRect = spot
        if (view.parent != null) ignoreErrors { windows.updateViewLayout(view, place) }
        notePanelRectSoon()
    }

    private fun notePanelRectSoon() {
        main.removeCallbacks(noteWhereThePanelIs)
        main.postDelayed(noteWhereThePanelIs, SETTLED_MS)
    }

    private fun notePanelRect() {
        val view = panel ?: return
        if (!view.isAttachedToWindow || view.width == 0 || view.visibility != View.VISIBLE) return
        val corner = IntArray(2)
        view.getLocationOnScreen(corner)
        capture.panelRect = IntRect(corner[0], corner[1], view.width, view.height)
    }

    private fun removeWindow() {
        val view = panel ?: return
        panel = null
        for (work in listOf(drawClock, noteWhereThePanelIs)) main.removeCallbacks(work)
        capture.panelRect = null
        ignoreErrors { windows.removeViewImmediate(view) }
    }

    private fun closeWindow() {
        removeWindow()
        prefs.unregisterOnSharedPreferenceChangeListener(settingsChanged)
    }

    private companion object {
        const val BUBBLE_DP = 48f
        const val LARGEST_FONT_SCALE = 1.3f
        const val CLOCK_MARGIN_MS = 5L
        const val SETTLED_MS = 120L
        const val LAST_ACTION_MS = 2_000L
    }
}
