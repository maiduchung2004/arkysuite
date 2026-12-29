package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.DialogInterface
import android.graphics.Bitmap
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.text.InputType
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import com.google.android.material.checkbox.MaterialCheckBox
import io.github.maiduchung2004.arkysuite.core.bot.RunLogs
import io.github.maiduchung2004.arkysuite.core.bot.RunResult
import io.github.maiduchung2004.arkysuite.core.bot.StopReason
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Failure
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Kind
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackSender
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.FutureTask

internal class ReportDialog(
    private val a: Activity,
    private val saveAs: (File) -> Unit,
    private val initialState: State? = null,
    private val onClosed: () -> Unit = {},
) {
    data class State(
        val kind: Kind = Kind.BUG,
        val summary: String = "",
        val what: String = "",
        val idea: String = "",
        val contact: String = "",
        val nickname: String = "",
        val attach: Boolean = true,
        val pictures: Boolean = true,
        val detailsOpen: Boolean = false,
        val selectedRunId: String? = null,
        val sentId: String? = null,
        val sentWithoutFile: Boolean = false,
        val deliveryKey: String? = null,
        val accepted: FeedbackSender.Accepted? = null,
    ) {
        fun toBundle(): Bundle = Bundle().apply {
            putString(KEY_KIND, kind.name)
            putString(KEY_SUMMARY, summary)
            putString(KEY_WHAT, what)
            putString(KEY_IDEA, idea)
            putString(KEY_CONTACT, contact)
            putString(KEY_NICKNAME, nickname)
            putBoolean(KEY_ATTACH, attach)
            putBoolean(KEY_PICTURES, pictures)
            putBoolean(KEY_DETAILS_OPEN, detailsOpen)
            selectedRunId?.let { putString(KEY_RUN_ID, it) }
            sentId?.let { putString(KEY_SENT_ID, it) }
            putBoolean(KEY_SENT_WITHOUT_FILE, sentWithoutFile)
            deliveryKey?.let { putString(KEY_DELIVERY, it) }
            accepted?.let { putStringArray(KEY_ACCEPTED, arrayOf(it.id, it.upload, it.path, it.sha256)) }
        }

        companion object {
            private const val KEY_KIND = "kind"
            private const val KEY_SUMMARY = "summary"
            private const val KEY_WHAT = "what"
            private const val KEY_IDEA = "idea"
            private const val KEY_CONTACT = "contact"
            private const val KEY_NICKNAME = "nickname"
            private const val KEY_ATTACH = "attach"
            private const val KEY_PICTURES = "pictures"
            private const val KEY_DETAILS_OPEN = "details_open"
            private const val KEY_RUN_ID = "run_id"
            private const val KEY_SENT_ID = "sent_id"
            private const val KEY_SENT_WITHOUT_FILE = "sent_without_file"
            private const val KEY_DELIVERY = "delivery"
            private const val KEY_ACCEPTED = "accepted"

            fun fromBundle(b: Bundle): State = State(
                kind = b.getString(KEY_KIND)?.let { n -> Kind.entries.firstOrNull { it.name == n } } ?: Kind.BUG,
                summary = b.getString(KEY_SUMMARY, ""),
                what = b.getString(KEY_WHAT, ""),
                idea = b.getString(KEY_IDEA, ""),
                contact = b.getString(KEY_CONTACT, ""),
                nickname = b.getString(KEY_NICKNAME, ""),
                attach = b.getBoolean(KEY_ATTACH, true),
                pictures = b.getBoolean(KEY_PICTURES, true),
                detailsOpen = b.getBoolean(KEY_DETAILS_OPEN, false),
                selectedRunId = b.getString(KEY_RUN_ID),
                sentId = b.getString(KEY_SENT_ID),
                sentWithoutFile = b.getBoolean(KEY_SENT_WITHOUT_FILE, false),
                deliveryKey = b.getString(KEY_DELIVERY),
                accepted = b.getStringArray(KEY_ACCEPTED)?.let { (id, upload, path, sha256) ->
                    FeedbackSender.Accepted(id, upload, path, sha256)
                },
            )
        }
    }

    private class Delivery(base: String, val key: String = UUID.randomUUID().toString()) {
        val sender = FeedbackSender(base, "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
        var sending = false
        var percent: Int? = null
        var result: FeedbackSender.Result? = null
        var onChange: (() -> Unit)? = null

        fun start(report: () -> FeedbackCore.Report, makeFile: (() -> File?)?) {
            sending = true
            percent = null
            result = null
            executor.execute {
                val outcome = sender.send(report(), makeFile) { pct -> update { percent = pct } }
                update {
                    sending = false
                    result = outcome
                }
            }
        }

        private fun update(change: () -> Unit) {
            mainThread.post {
                change()
                onChange?.invoke()
            }
        }
    }

    private var kind = initialState?.kind ?: Kind.BUG
    private var detailsOpen = initialState?.detailsOpen ?: false
    private var delivery: Delivery? = resumeDelivery(initialState)
    private var closed = false
    private var dlg: AlertDialog? = null
    private var sentDlg: AlertDialog? = null
    private var sent: FeedbackSender.Result.Sent? = null

    private val col = LinearLayout(a).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(Ui.dp(a, 20f), Ui.dp(a, 12f), Ui.dp(a, 20f), 0)
    }
    private val toggle = Ui.segmented(a, listOf(R.string.tab_report_problem, R.string.tab_send_feedback),
        if (kind == Kind.IDEA) 1 else 0) { i ->
        setKind(if (i == 1) Kind.IDEA else Kind.BUG)
    }
    private val bugPart = vertical()
    private val ideaPart = vertical().apply { visibility = View.GONE }
    private val summary = field(R.string.label_summary, multiLine = false, max = FeedbackCore.SUMMARY_MAX)
    private val summaryErr = errorLine()
    private val what = field(R.string.label_what_happened, multiLine = true, max = FeedbackCore.TEXT_MAX)
    private val attach = MaterialCheckBox(a).apply {
        setText(R.string.opt_attach_report_file)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        isChecked = initialState?.attach ?: true
        minHeight = Ui.dp(a, 48f)
    }
    private val attachNote = Ui.note(a, a.getString(R.string.note_diag_contents)).apply {
        setPadding(0, 0, 0, 0)
    }
    private val detailsToggle = Ui.button(a, a.getString(if (detailsOpen) R.string.btn_details_hide else R.string.btn_details_show),
        outlined = true) { toggleDetails() }.apply {
        strokeWidth = 0
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        minHeight = Ui.dp(a, 48f)
        minWidth = 0
        minimumWidth = 0
        insetTop = 0
        insetBottom = 0
        val hp = Ui.dp(a, 8f)
        setPaddingRelative(hp, 0, hp, 0)
    }
    private val detailsBox = TextView(a).apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        typeface = Typeface.MONOSPACE
        setTextColor(Ui.color(a, R.color.arky_fg))
        setTextIsSelectable(true)
        val pad = Ui.dp(a, 10f)
        setPadding(pad, pad, pad, pad)
        background = GradientDrawable().apply {
            cornerRadius = Ui.corner(a, R.dimen.corner_control)
            setColor(Ui.color(a, R.color.arky_bg))
            setStroke(Ui.dp(a, 1f), Ui.color(a, R.color.arky_border))
        }
        visibility = if (detailsOpen) View.VISIBLE else View.GONE
    }
    private val hasPictures = Prefs.tool(a) != Tool.DRAFT_HELPER
    private var selectedRunId: String? = initialState?.selectedRunId
    private val runChoices = if (hasPictures) ReportData.choices(a, Prefs.tool(a), selectedRunId) else emptyList()
    private var activeRunId: String? = if (hasPictures) {
        selectedRunId?.takeIf { id -> runChoices.any { it.first == id } }
            ?: ReportData.runs(a, Prefs.tool(a)).reported
    } else null
    private var loadSeq = 0
    private val runBtn = Ui.fieldButton(a, runLabel(activeRunId)) { openRunMenu() }.apply {
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        maxLines = 1
        ellipsize = TextUtils.TruncateAt.END
    }
    private var data = loadData(selectedRunId)
    private val pictures = MaterialCheckBox(a).apply {
        setText(R.string.opt_add_game_screenshots)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        isChecked = hasPictures && initialState?.pictures != false
        visibility = if (hasPictures) View.VISIBLE else View.GONE
        minHeight = Ui.dp(a, 48f)
    }
    private val stopPicture = ImageView(a).apply {
        scaleType = ImageView.ScaleType.FIT_CENTER
        contentDescription = a.getString(R.string.cd_screen_when_stopped_enlarge)
        clipToOutline = true
        background = GradientDrawable().apply {
            cornerRadius = Ui.corner(a, R.dimen.corner_control)
            setColor(Ui.color(a, R.color.arky_bg))
        }
        foreground = GradientDrawable().apply {
            cornerRadius = Ui.corner(a, R.dimen.corner_control)
            setStroke(Ui.dp(a, 1f), Ui.color(a, R.color.arky_border))
        }
    }
    private val stopPictureNote = Ui.note(a, "").apply { setPadding(0, 0, 0, 0) }
    private val stopPictureBox = vertical().apply { visibility = View.GONE }
    private var enlargedDlg: AlertDialog? = null
    private val idea = field(R.string.label_your_feedback, multiLine = true, max = FeedbackCore.TEXT_MAX)
    private val ideaErr = errorLine()
    private val contact = field(R.string.label_email_for_reply, multiLine = false, max = FeedbackCore.CONTACT_MAX).apply {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
        imeOptions = EditorInfo.IME_ACTION_NEXT
    }
    private val nickname = field(R.string.label_nickname, multiLine = false, max = FeedbackCore.NICKNAME_MAX).apply {
        imeOptions = EditorInfo.IME_ACTION_DONE
    }
    private val privateNote = Ui.note(a, a.getString(R.string.note_only_developer_reads_details)).apply {
        setPadding(0, 0, 0, 0)
    }
    private val status = Ui.note(a, "").apply {
        typeface = Ui.medium
        setPadding(0, 0, 0, 0)
        visibility = View.GONE
    }
    private val github = Ui.button(a, a.getString(R.string.link_report_github), outlined = true) { openGithub() }.apply {
        strokeWidth = 0
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        minHeight = Ui.dp(a, 48f)
        insetTop = 0
        insetBottom = 0
        gravity = Gravity.START or Gravity.CENTER_VERTICAL
        setPaddingRelative(0, 0, 0, 0)
    }
    private val lifecycleWatch = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_DESTROY) close(notify = false) }

    fun saveState(): State? {
        if (closed) return null
        sent?.takeIf { sentDlg?.isShowing == true }?.let {
            return State(sentId = it.id, sentWithoutFile = it.withoutFile, deliveryKey = delivery?.key)
        }
        if (dlg?.isShowing != true) return null
        return State(
            kind = kind,
            summary = summary.text.toString(),
            what = what.text.toString(),
            idea = idea.text.toString(),
            contact = contact.text.toString(),
            nickname = nickname.text.toString(),
            attach = attach.isChecked,
            pictures = pictures.isChecked,
            detailsOpen = detailsOpen,
            selectedRunId = selectedRunId,
            deliveryKey = delivery?.key,
            accepted = delivery?.sender?.accepted,
        )
    }

    fun show(): ReportDialog {
        (a as? LifecycleOwner)?.lifecycle?.addObserver(lifecycleWatch)
        val alreadySent = delivery?.result as? FeedbackSender.Result.Sent
            ?: initialState?.sentId?.let { FeedbackSender.Result.Sent(it, initialState.sentWithoutFile) }
        if (alreadySent != null) {
            showSent(alreadySent)
            return this
        }

        col.addView(toggle, Ui.matchWrap())
        val foundUpdate = Prefs.foundUpdate(a)?.takeIf { UpdateChecker.isNewer(it.first) }
        if (foundUpdate != null) {
            val tones = Ui.tones(a)
            val warnCard = LinearLayout(a).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(Ui.dp(a, 12f), Ui.dp(a, 8f), Ui.dp(a, 12f), Ui.dp(a, 8f))
                background = GradientDrawable().apply {
                    cornerRadius = Ui.corner(a, R.dimen.corner_control)
                    setColor(tones.warnFill)
                    setStroke(Ui.dp(a, 1f), tones.warnLine)
                }
                addView(Ui.note(a, a.getString(R.string.msg_report_old_version, BuildConfig.VERSION_NAME, foundUpdate.first)).apply {
                    setTextColor(Ui.color(a, R.color.arky_fg))
                    setPadding(0, 0, 0, 0)
                }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                    marginEnd = Ui.dp(a, 10f)
                })
                addView(Ui.button(a, a.getString(R.string.btn_download), outlined = true) {
                    UpdateChecker.openUrl(a, foundUpdate.second?.takeIf { it.isNotBlank() } ?: UpdateChecker.RELEASES_URL)
                }.apply {
                    setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                    minHeight = Ui.dp(a, 48f)
                    minWidth = 0
                    minimumWidth = 0
                    insetTop = 0
                    insetBottom = 0
                    val hp = Ui.dp(a, 12f)
                    setPaddingRelative(hp, 0, hp, 0)
                }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT))
            }
            bugPart.addView(warnCard, Ui.matchWrap(Ui.dp(a, 8f)))
        }
        bugPart.addView(summary, Ui.matchWrap(Ui.dp(a, 8f)))
        bugPart.addView(summaryErr, Ui.matchWrap())
        bugPart.addView(what, Ui.matchWrap())

        bugPart.addView(Ui.divider(a), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, 1f)).apply {
            topMargin = Ui.dp(a, 6f)
            bottomMargin = Ui.dp(a, 4f)
        })
        if (hasPictures && runChoices.isNotEmpty()) {
            bugPart.addView(Ui.note(a, a.getString(R.string.label_report_run)).apply {
                setPadding(0, 0, 0, 0)
            }, Ui.matchWrap(Ui.dp(a, 2f)))
            bugPart.addView(runBtn, Ui.matchWrap(Ui.dp(a, 2f)))
        }
        val attachRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(attach, Ui.weight())
            addView(detailsToggle, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        bugPart.addView(attachRow, Ui.matchWrap())
        bugPart.addView(attachNote, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            marginStart = Ui.dp(a, 32f)
            topMargin = -Ui.dp(a, 10f)
            bottomMargin = 0
        })
        bugPart.addView(detailsBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = Ui.dp(a, 8f)
            bottomMargin = Ui.dp(a, 4f)
        })
        bugPart.addView(pictures, Ui.matchWrap())
        stopPictureBox.addView(stopPicture)
        stopPictureBox.addView(stopPictureNote, Ui.matchWrap(Ui.dp(a, 4f)))
        bugPart.addView(stopPictureBox, Ui.matchWrap().apply {
            marginStart = Ui.dp(a, 32f)
            bottomMargin = Ui.dp(a, 8f)
        })
        attach.setOnCheckedChangeListener { _, _ -> updateControls() }
        pictures.setOnCheckedChangeListener { _, _ -> updateControls() }
        col.addView(bugPart, Ui.matchWrap())

        ideaPart.addView(Ui.note(a, a.getString(R.string.intro_ideas_welcome)).apply { setPadding(0, 0, 0, 0) },
            Ui.matchWrap(Ui.dp(a, 8f)))
        ideaPart.addView(idea, Ui.matchWrap(Ui.dp(a, 4f)))
        ideaPart.addView(ideaErr, Ui.matchWrap())
        col.addView(ideaPart, Ui.matchWrap())

        col.addView(Ui.divider(a), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, 1f)).apply {
            topMargin = Ui.dp(a, 8f)
            bottomMargin = Ui.dp(a, 4f)
        })
        col.addView(contact, Ui.matchWrap())
        col.addView(nickname, Ui.matchWrap(Ui.dp(a, 6f)))
        col.addView(privateNote, Ui.matchWrap(Ui.dp(a, 2f)))
        col.addView(status, Ui.matchWrap(Ui.dp(a, 6f)))
        col.addView(github, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))

        initialState?.let { st ->
            summary.setText(st.summary)
            what.setText(st.what)
            idea.setText(st.idea)
            contact.setText(st.contact)
            nickname.setText(st.nickname)
            applyKind(st.kind)
        } ?: run {
            contact.setText(Prefs.email(a))
            nickname.setText(Prefs.nickname(a))
            applyKind(kind)
        }

        summary.doAfterTextChanged { showError(summary, summaryErr, null) }
        idea.doAfterTextChanged { showError(idea, ideaErr, null) }

        val scroll = ScrollView(a).apply { addView(col) }
        val d = AlertDialog.Builder(a)
            .setView(scroll)
            .setPositiveButton(sendLabel(), null)
            .setNegativeButton(R.string.btn_cancel, null)
            .create()
        dlg = d
        d.setOnShowListener {
            d.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener { send() }
        }
        d.setOnDismissListener {
            if (sent == null) close(notify = true)
        }
        d.show()
        @Suppress("DEPRECATION")
        d.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        updateControls()
        delivery?.let(::watch)
        return this
    }

    private fun vertical() = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }

    private fun field(label: Int, multiLine: Boolean, max: Int): EditText =
        EditText(a).apply {
            hint = a.getString(label)
            id = View.generateViewId()
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            setHintTextColor(Ui.hintColor(a))
            background = Ui.FieldBox(a, Ui.FIELD_INSET_DP)
            val hp = Ui.dp(a, 12f)
            val vp = Ui.dp(a, 8f + Ui.FIELD_INSET_DP)
            setPadding(hp, vp, hp, vp)
            filters = arrayOf(InputFilter.LengthFilter(max))
            if (multiLine) {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                minLines = 2
                maxLines = 4
                gravity = Gravity.TOP or Gravity.START
            } else {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                minHeight = Ui.dp(a, 48f)
                maxLines = 1
                imeOptions = EditorInfo.IME_ACTION_NEXT
            }
        }

    private fun errorLine(): TextView = Ui.note(a, "").apply {
        setTextColor(Ui.color(a, R.color.err_red))
        setPadding(0, 0, 0, 0)
        visibility = View.GONE
    }

    private fun showError(e: EditText, line: TextView, msg: String?) {
        line.text = msg ?: ""
        line.visibility = if (msg == null) View.GONE else View.VISIBLE
        (e.background as Ui.FieldBox).error = msg != null
    }

    private fun runLabel(id: String?): String {
        if (id == null) return "-"
        val row = runChoices.firstOrNull { it.first == id }?.second
        val started = RunLogs.shortTime(id)
        if (row == null) return "$started · ${a.getString(R.string.status_running)}"
        val mins = row["minutes"]?.toDoubleOrNull()
        val dur = if (mins != null) Strings.shortDuration(a, (mins * 60_000).toLong()) else "-"
        val rs = StopReason.entries.firstOrNull { it.key == (row["stop_reason"] ?: "") }
        val status = when (RunResult.of(rs)) {
            RunResult.DONE -> a.getString(R.string.status_done)
            RunResult.STOPPED -> a.getString(R.string.status_stopped)
            RunResult.FAILED -> a.getString(R.string.hist_error)
        }
        return "$started · $dur · $status"
    }

    private fun openRunMenu() {
        val names = runChoices.map { runLabel(it.first) }
        val chosen = runChoices.indexOfFirst { it.first == activeRunId }.coerceAtLeast(0)
        MenuPopup.choose(runBtn, names, chosen, matchWidth = true, textSp = 14f) { idx -> selectRun(runChoices[idx].first) }
    }

    private fun selectRun(runId: String) {
        if (runId == activeRunId && selectedRunId == runId) return
        selectedRunId = runId
        activeRunId = runId
        runBtn.text = runLabel(runId)
        data = loadData(runId)
    }

    private fun loadData(runId: String?): FutureTask<ReportData> {
        val seq = ++loadSeq
        val app = a.applicationContext
        val tool = Prefs.tool(a)
        val draftLines = if (hasPictures) emptyList() else DraftData.reportDetails(a).lines()
        val screenWidth = a.resources.displayMetrics.widthPixels
        val task = FutureTask { ReportData.load(app, tool, draftLines, screenWidth, runId) }
        Thread({
            task.run()
            val loaded = runCatching { task.get() }.getOrNull() ?: return@Thread
            mainThread.post { if (!closed && seq == loadSeq) showData(loaded) }
        }, "arkysuite-report").apply { isDaemon = true }.start()
        return task
    }

    private fun showData(loaded: ReportData) {
        detailsBox.text = loaded.details
        val picture = loaded.preview?.takeIf { hasPictures }
        if (picture == null) {
            stopPicture.setImageDrawable(null)
            stopPicture.setOnClickListener(null)
            stopPictureNote.text = ""
            updateControls()
            return
        }
        val height = Ui.dp(a, PREVIEW_HEIGHT_DP)
        val width = (height * picture.width / picture.height).coerceIn(Ui.dp(a, 48f), Ui.dp(a, PREVIEW_MAX_WIDTH_DP))
        stopPicture.layoutParams = LinearLayout.LayoutParams(width, height)
        stopPicture.setImageBitmap(picture)
        stopPicture.setOnClickListener { enlarge(picture) }
        stopPictureNote.text = a.getString(R.string.note_screen_when_stopped, loaded.pictures.size)
        updateControls()
    }

    private fun enlarge(picture: Bitmap) {
        val pad = Ui.dp(a, 16f)
        val image = ImageView(a).apply {
            adjustViewBounds = true
            setImageBitmap(picture)
            contentDescription = a.getString(R.string.cd_screen_when_stopped)
            setPadding(pad, pad, pad, 0)
        }
        enlargedDlg = AlertDialog.Builder(a).setView(image).setPositiveButton(R.string.btn_close, null).show().apply {
            window?.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
    }

    private fun toggleDetails() {
        detailsOpen = !detailsOpen
        detailsBox.visibility = if (detailsOpen) View.VISIBLE else View.GONE
        detailsToggle.setText(if (detailsOpen) R.string.btn_details_hide else R.string.btn_details_show)
    }

    private fun applyKind(k: Kind) {
        bugPart.visibility = if (k == Kind.BUG) View.VISIBLE else View.GONE
        ideaPart.visibility = if (k == Kind.IDEA) View.VISIBLE else View.GONE
        privateNote.setText(if (k == Kind.BUG) R.string.note_only_developer_reads_details else R.string.note_only_developer_reads)
        github.setText(if (k == Kind.BUG) R.string.link_report_github else R.string.link_feedback_github)
    }

    private fun setKind(k: Kind) {
        if (k == kind) return
        kind = k
        delivery?.result = null
        applyKind(k)
        status.visibility = View.GONE
        dlg?.getButton(DialogInterface.BUTTON_POSITIVE)?.setText(sendLabel())
    }

    private fun setStatus(text: String, warn: Boolean) {
        status.text = text
        status.setTextColor(Ui.color(a, if (warn) R.color.warn_amber else R.color.arky_muted))
        status.visibility = View.VISIBLE
    }

    private fun sendLabel(): Int =
        if (delivery?.sender?.fileFixed == true) R.string.btn_send_again else R.string.btn_send

    private fun updateControls() {
        val sending = delivery?.sending == true
        val fixed = delivery?.sender?.fileFixed == true
        dlg?.getButton(DialogInterface.BUTTON_POSITIVE)?.isEnabled = !sending
        val free = !sending && !fixed
        for (i in 0 until toggle.childCount) {
            val part = toggle.getChildAt(i)
            part.isEnabled = free
            Ui.dim(free || part.id == toggle.checkedButtonId, part)
        }
        runBtn.isEnabled = free
        Ui.dim(free, runBtn)
        attach.isEnabled = free
        pictures.isEnabled = attach.isEnabled && attach.isChecked
        val isPictureSent = attach.isChecked && pictures.isChecked && initialState?.accepted == null
        stopPictureBox.visibility = if (isPictureSent && stopPicture.drawable != null) View.VISIBLE else View.GONE
        if (!sending) attachNote.setText(if (fixed) R.string.note_text_received_file_fixed else R.string.note_diag_contents)
    }

    private fun watch(d: Delivery) {
        d.onChange = { if (!closed && !a.isFinishing && !a.isDestroyed) showDelivery(d) }
        showDelivery(d)
    }

    private fun showDelivery(d: Delivery) {
        updateControls()
        val result = d.result
        if (result != null) done(result)
        else if (d.sending) setStatus(d.percent?.let { a.getString(R.string.status_uploading, it) }
            ?: a.getString(R.string.status_sending), warn = false)
    }

    private fun send() {
        if (delivery?.sending == true || closed) return
        val ideaText = idea.text.toString()
        when (FeedbackCore.missing(kind, summary.text.toString(), ideaText)) {
            FeedbackCore.Missing.SUMMARY -> {
                showError(summary, summaryErr, a.getString(R.string.err_write_summary)); summary.requestFocus(); return
            }
            FeedbackCore.Missing.IDEA -> {
                showError(idea, ideaErr, a.getString(R.string.err_write_feedback)); idea.requestFocus(); return
            }
            null -> {}
        }
        val base = FeedbackCore.base(BuildConfig.DEBUG)
        if (base == null) {
            setStatus(message(Failure.TestBuild), warn = true)
            return
        }
        val d = delivery ?: Delivery(base).also { delivery = it }
        val bug = kind == Kind.BUG
        val withFile = bug && attach.isChecked
        val withPictures = withFile && pictures.isChecked
        val cleanEmail = FeedbackCore.cleanEmail(contact.text.toString())
        val nick = FeedbackCore.cleanNickname(nickname.text.toString())
        Prefs.setEmail(a, cleanEmail)
        Prefs.setNickname(a, nick)
        val report = FeedbackCore.Report(
            kind = kind,
            summary = if (bug) summary.text.toString() else "",
            text = if (bug) what.text.toString() else ideaText,
            contact = cleanEmail,
            tool = FeedbackCore.toolName(Prefs.tool(a).key),
            version = BuildConfig.VERSION_NAME,
            details = "",
            nickname = nick,
        )
        val app = a.applicationContext
        val loading = data
        d.start(
            report = { report.copy(details = runCatching { loading.get().details }.getOrDefault("")) },
            makeFile = if (!withFile) null else {
                {
                    val loaded = loading.get()
                    Screens.zipReportBlocking(app, loaded.runIds, if (withPictures) loaded.pictures else emptyList()).getOrThrow()
                }
            },
        )
        watch(d)
    }

    private fun done(result: FeedbackSender.Result) {
        when (result) {
            is FeedbackSender.Result.Sent -> {
                dlg?.dismiss()
                showSent(result)
            }
            is FeedbackSender.Result.Failed -> {
                setStatus(message(result.failure), warn = true)
                status.post { status.requestRectangleOnScreen(Rect(0, 0, status.width, status.height)) }
                dlg?.getButton(DialogInterface.BUTTON_POSITIVE)?.setText(R.string.btn_send_again)
            }
            FeedbackSender.Result.Cancelled -> {}
        }
    }

    private fun message(f: Failure): String = when (f) {
        Failure.NoConnection -> a.getString(R.string.err_no_connection)
        Failure.TooMany -> a.getString(R.string.err_too_many_reports)
        Failure.Paused -> a.getString(R.string.err_reports_paused)
        is Failure.TooBig -> a.getString(R.string.err_report_file_too_big, FeedbackCore.sizeMb(f.bytes))
        is Failure.FileNotMade -> a.getString(R.string.err_report_file_not_made, f.error)
        is Failure.Other -> a.getString(R.string.err_could_not_send_code, f.code)
        Failure.TestBuild -> a.getString(R.string.err_test_builds_do_not_send)
    }

    private fun showSent(result: FeedbackSender.Result.Sent) {
        sent = result
        val id = result.id
        val thanks = a.getString(R.string.note_thanks_every_report)
        val d = AlertDialog.Builder(a)
            .setTitle(a.getString(R.string.title_sent_reference, id))
            .setMessage(if (result.withoutFile) a.getString(R.string.note_sent_without_file) + "\n\n" + thanks else thanks)
            .setNeutralButton(R.string.btn_copy_reference, null)
            .setNegativeButton(R.string.btn_check_status, null)
            .setPositiveButton(R.string.btn_close, null)
            .create()
        sentDlg = d
        d.setOnShowListener {
            val copy = d.getButton(DialogInterface.BUTTON_NEUTRAL)
            copy.setOnClickListener {
                val cm = a.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("Arkysuite", id))
                copy.setText(R.string.msg_copied)
            }
            d.getButton(DialogInterface.BUTTON_NEGATIVE).setOnClickListener { openReportStatus(a, id) }
        }
        d.setOnDismissListener { close(notify = true) }
        d.show()
    }

    private fun openGithub() {
        val k = kind
        val runId = selectedRunId
        dlg?.dismiss()
        if (k == Kind.BUG) BugReport.github(a, saveAs, runId) else BugReport.openIdea(a)
    }

    private fun close(notify: Boolean) {
        if (closed) return
        closed = true
        delivery?.onChange = null
        if (notify || a.isFinishing) delivery?.sender?.cancel() else keptDelivery = delivery
        delivery = null
        (a as? LifecycleOwner)?.lifecycle?.removeObserver(lifecycleWatch)
        if (enlargedDlg?.isShowing == true) enlargedDlg?.dismiss()
        if (dlg?.isShowing == true) dlg?.dismiss()
        if (sentDlg?.isShowing == true) sentDlg?.dismiss()
        if (notify) onClosed()
    }

    private companion object {
        const val PREVIEW_HEIGHT_DP = 80f
        const val PREVIEW_MAX_WIDTH_DP = 200f
        val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "arkysuite-feedback").apply { isDaemon = true } }
        val mainThread = Handler(Looper.getMainLooper())
        var keptDelivery: Delivery? = null

        fun resumeDelivery(state: State?): Delivery? {
            val kept = keptDelivery
            keptDelivery = null
            if (kept != null && kept.key == state?.deliveryKey) return kept
            kept?.sender?.cancel()
            val accepted = state?.accepted ?: return null
            return FeedbackCore.base(BuildConfig.DEBUG)?.let { Delivery(it) }?.takeIf { it.sender.resume(accepted) }
        }
    }
}
