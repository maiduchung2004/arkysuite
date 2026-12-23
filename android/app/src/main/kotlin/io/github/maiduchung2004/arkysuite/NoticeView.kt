package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.InsetDrawable
import android.os.Handler
import android.os.Looper
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.TextUtils
import android.text.style.ForegroundColorSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.core.view.isGone
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.notice.Notice
import io.github.maiduchung2004.arkysuite.core.notice.Notices

private object NoticeFeed {
    private val main = Handler(Looper.getMainLooper())
    private var lastTrySucceeded = false
    var onFetchEnd: (() -> Unit)? = null

    private fun baseIfOn(ctx: Context) = FeedbackCore.base(BuildConfig.DEBUG)?.takeIf { Prefs.load(ctx).checkUpdates }

    fun nextFetchIn(ctx: Context): Long? = baseIfOn(ctx)?.let {
        Notices.nextFetchIn(Prefs.noticesTriedAt(ctx), lastTrySucceeded, System.currentTimeMillis())
    }

    fun fetchIfDue(ctx: Context) {
        val app = ctx.applicationContext
        val base = baseIfOn(app) ?: return
        val now = System.currentTimeMillis()
        if (!Notices.isFetchDue(Prefs.noticesTriedAt(app), now)) return
        Prefs.setNoticesTriedAt(app, now)
        lastTrySucceeded = false
        Thread({
            val body = Notices.fetch(base, "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
            val notices = body?.let(Notices::parse)
            main.post {
                lastTrySucceeded = body != null && notices != null
                if (body != null && notices != null) {
                    Prefs.saveNotices(app, body, Notices.stillListed(Prefs.hiddenNotices(app), notices))
                }
                onFetchEnd?.invoke()
            }
        }, "arkysuite-notices").apply { isDaemon = true }.start()
    }

    fun current(ctx: Context, now: Long): Notice? {
        if (!Prefs.load(ctx).checkUpdates) return null
        val notices = Prefs.notices(ctx)?.let(Notices::parse) ?: return null
        return Notices.pick(notices, FeedbackCore.toolName(Prefs.tool(ctx).key), BuildConfig.VERSION_NAME,
            Prefs.hiddenNotices(ctx), now)
    }
}

internal class NoticeStrip(private val a: MainActivity, bars: Int) {
    private var shown: Notice? = null
    private val line = TextView(a).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        typeface = Ui.medium
        maxLines = 2
        ellipsize = TextUtils.TruncateAt.END
        setPadding(0, Ui.dp(a, 4f), Ui.dp(a, 12f), Ui.dp(a, 4f))
    }
    private val row = Ui.row(a).apply {
        setPadding(Ui.dp(a, 16f), 0, Ui.dp(a, 16f), 0)
        Ui.padForInsets(this, bars, left = true, right = true)
        addView(line, Ui.weight())
        addView(viewButton())
    }
    val view = LinearLayout(a).apply {
        orientation = LinearLayout.VERTICAL
        visibility = View.GONE
        addView(row, Ui.matchWrap())
        addView(Ui.divider(a))
    }
    private val renderAtEnd = Runnable { render() }
    private val fetchAgain = Runnable { fetchIfDue() }

    private fun viewButton() = TextView(a).apply {
        setText(R.string.btn_view)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        typeface = Ui.medium
        val inset = Ui.dp(a, 10f)
        background = InsetDrawable(GradientDrawable().apply {
            cornerRadius = Ui.dp(a, 8f).toFloat()
            setStroke(Ui.dp(a, 1f), Ui.color(a, R.color.arky_fg))
        }, 0, inset, 0, inset)
        val side = Ui.dp(a, 24f)
        val vertical = Ui.dp(a, 4f) + inset
        setPadding(side, vertical, side, vertical)
        minHeight = Ui.dp(a, 48f)
        gravity = Gravity.CENTER
        setOnClickListener { shown?.let(::showDetails) }
    }

    fun resume() {
        NoticeFeed.onFetchEnd = {
            render()
            scheduleNextFetch()
        }
        fetchIfDue()
    }

    fun pause() {
        NoticeFeed.onFetchEnd = null
        view.removeCallbacks(fetchAgain)
        view.removeCallbacks(renderAtEnd)
    }

    fun fetchIfDue() {
        NoticeFeed.fetchIfDue(a)
        scheduleNextFetch()
    }

    private fun scheduleNextFetch() {
        view.removeCallbacks(fetchAgain)
        NoticeFeed.nextFetchIn(a)?.let { view.postDelayed(fetchAgain, it) }
    }

    fun render() {
        view.removeCallbacks(renderAtEnd)
        val now = System.currentTimeMillis()
        val notice = NoticeFeed.current(a, now)
        shown = notice
        view.isGone = notice == null
        if (notice == null) return
        line.text = SpannableStringBuilder(level(notice))
            .apply {
                val color = Ui.color(a, if (notice.warning) R.color.warn_amber else R.color.arky_primary)
                setSpan(ForegroundColorSpan(color), 0, length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
            .append(" · ").append(notice.title.inLanguage(language()))
        row.setBackgroundColor(if (notice.warning) Ui.tones(a).warnFill else Ui.color(a, R.color.arky_card))
        view.postDelayed(renderAtEnd, (notice.endsAt - now).coerceAtMost(Notices.REPEAT_MS))
    }

    private fun language() = a.getString(R.string.notice_language)

    private fun level(notice: Notice) = a.getString(if (notice.warning) R.string.label_warning else R.string.label_notice)

    private fun showDetails(notice: Notice) {
        val col = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(Ui.dp(a, 24f), Ui.dp(a, 16f), Ui.dp(a, 24f), 0)
        }
        col.addView(Ui.body(a, notice.title.inLanguage(language()), 16f).apply { typeface = Ui.medium }, Ui.matchWrap())
        col.addView(Ui.body(a, notice.text.inLanguage(language())), Ui.matchWrap(Ui.dp(a, 4f)))
        val scroll = ScrollView(a).apply {
            addView(col, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        AlertDialog.Builder(a)
            .setTitle(level(notice))
            .setView(scroll)
            .setNegativeButton(R.string.btn_hide_notice) { _, _ ->
                Prefs.hideNotice(a, notice.key)
                render()
            }
            .setPositiveButton(R.string.btn_close, null)
            .show()
    }
}
