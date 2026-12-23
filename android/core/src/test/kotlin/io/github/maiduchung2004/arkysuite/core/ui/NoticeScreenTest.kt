package io.github.maiduchung2004.arkysuite.core.ui

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class NoticeScreenTest {
    private val res = File("../app/src/main/res")
    private val src = File("../app/src/main/kotlin/io/github/maiduchung2004/arkysuite")
    private val view = File(src, "NoticeView.kt").readText()
    private val main = File(src, "MainActivity.kt").readText()

    private fun strings(folder: String) = Regex("""<string name="(\w+)">(.*?)</string>""")
        .findAll(File(res, "$folder/strings.xml").readText()).associate { it.groupValues[1] to it.groupValues[2] }

    private fun viewBody(start: String) = view.substringAfter("fun $start").substringBefore("\n    }\n")

    private fun mainBody(name: String) = main.substringAfter("fun $name(").substringBefore("\n    }\n")

    @Test
    fun wordsMatchTheSpec() {
        val spec = mapOf(
            "label_warning" to ("Warning" to "Cảnh báo"),
            "label_notice" to ("Notice" to "Thông báo"),
            "btn_view" to ("View" to "Xem"),
            "btn_hide_notice" to ("Hide this notice" to "Ẩn thông báo này"),
            "btn_close" to ("Close" to "Đóng"),
            "menu_notify_updates" to ("Show updates and notices" to "Báo bản mới và thông báo"),
            "notice_language" to ("en" to "vi"),
        )
        val en = strings("values")
        val vi = strings("values-vi")
        for ((key, words) in spec) {
            assertEquals(words.first, en[key], "values/strings.xml $key")
            assertEquals(words.second, vi[key], "values-vi/strings.xml $key")
            assertTrue("R.string.$key" in view + main, "R.string.$key is not used")
        }
    }

    @Test
    fun debugBuildsNeverAskTheLiveAddress() {
        assertTrue("FeedbackCore.base(BuildConfig.DEBUG)?.takeIf" in view)
        assertFalse("LIVE_BASE" in view || "workers.dev" in view)
        assertEquals(1, Regex("""Notices\.fetch\(""").findAll(view).count())
    }

    @Test
    fun switchTurnsBothFetchingAndShowingOff() {
        assertTrue("?.takeIf { Prefs.load(ctx).checkUpdates }" in view.substringAfter("fun baseIfOn(").substringBefore("\n"))
        assertTrue("baseIfOn(app) ?: return" in viewBody("fetchIfDue(ctx"), "fetching ignores the switch")
        assertTrue("if (!Prefs.load(ctx).checkUpdates) return null" in viewBody("current(ctx"), "showing ignores the switch")
        val switch = mainBody("showOverflowMenu").substringAfter("setCheckUpdates(this, next)").substringBefore("3 ->")
        assertTrue("refreshTopBar()" in switch && "noticeStrip.fetchIfDue()" in switch, "turning the switch on must show and fetch at once")
    }

    @Test
    fun stripFollowsTheToolAndTheScreen() {
        assertTrue("noticeStrip.render()" in mainBody("refreshTopBar"))
        assertTrue("noticeStrip.resume()" in mainBody("onResume"))
        assertTrue("noticeStrip.pause()" in mainBody("onPause"))
        val shell = mainBody("buildShell")
        assertTrue(shell.indexOf("root.addView(updateBanner") in 0 until shell.indexOf("root.addView(noticeStrip.view"))
        assertTrue(shell.indexOf("root.addView(noticeStrip.view") < shell.indexOf("root.addView(contentScroll"))
    }

    @Test
    fun nextFetchIsPlannedAgainWhenAFetchEndsAndOnlyWhenFetchingIsPossible() {
        val afterFetch = viewBody("resume()").substringAfter("onFetchEnd = {").substringBefore("}")
        assertTrue("render()" in afterFetch && "scheduleNextFetch()" in afterFetch)
        val schedule = viewBody("scheduleNextFetch()")
        assertTrue(schedule.indexOf("removeCallbacks(fetchAgain)") in 0 until schedule.indexOf("postDelayed(fetchAgain, it)"))
        assertTrue("NoticeFeed.nextFetchIn(a)?.let" in schedule)
        assertTrue("fun nextFetchIn(ctx: Context): Long? = baseIfOn(ctx)?.let" in view)
        assertTrue("view.removeCallbacks(fetchAgain)" in viewBody("pause()"))
    }

    @Test
    fun endedNoticeLeavesWhileTheAppStaysOpen() {
        val render = viewBody("render()")
        assertTrue("view.postDelayed(renderAtEnd, (notice.endsAt - now)" in render)
        assertTrue("view.isGone = notice == null" in render)
        assertTrue("val renderAtEnd = Runnable { render() }" in view)
    }

    @Test
    fun noticeStaysPlainText() {
        for (rich in listOf("Linkify", "autoLink", "HtmlCompat", "fromHtml", "MovementMethod", "Intent(")) {
            assertFalse(rich in view, "NoticeView uses $rich")
        }
    }
}
