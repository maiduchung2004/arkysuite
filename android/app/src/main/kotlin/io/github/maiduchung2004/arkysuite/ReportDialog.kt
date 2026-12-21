package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.DialogInterface
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputFilter
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import com.google.android.material.checkbox.MaterialCheckBox
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Failure
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore.Kind
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackSender
import java.io.File
import java.util.concurrent.Executors

/**
 * Report a problem / Send feedback (top bar; specs/SPEC_FEEDBACK.md §1): one dialog with the two kinds as a
 * segmented choice at the top. Send posts the report to the arkysuite-feedback Worker ([FeedbackSender], release
 * builds only) with the newest run's diagnostics zip when ticked; errors keep every typed letter and a retry after a
 * failed upload only uploads the file. The link at the bottom is the public way ([BugReport.github] / [BugReport.openIdea]).
 *
 * State survives activity recreation (screen rotation, theme/language change) via [saveState] and [initialState].
 * Layout & typography follow UX.md §5: two text sizes (14 sp labels/inputs/controls, 12 sp notes/errors), outlined
 * input boxes, and 1 dp dividers separating Content, Attachments, and Contact/Send zones.
 */
internal class ReportDialog(
    private val a: Activity,
    private val saveAs: (File) -> Unit,
    private val prefillError: String? = null,
    private val initialState: State? = null,
    private val onClosed: () -> Unit = {},
) {
    /** Snapshot of the open dialog saved across configuration changes. */
    data class State(
        val kind: Kind = Kind.BUG,
        val summary: String = "",
        val what: String = "",
        val idea: String = "",
        val contact: String = "",
        val attach: Boolean = true,
        val pictures: Boolean = false,
        val detailsOpen: Boolean = false,
        val prefillError: String? = null,
        val sentId: String? = null,
    ) {
        fun toBundle(): Bundle = Bundle().apply {
            putString(KEY_KIND, kind.name)
            putString(KEY_SUMMARY, summary)
            putString(KEY_WHAT, what)
            putString(KEY_IDEA, idea)
            putString(KEY_CONTACT, contact)
            putBoolean(KEY_ATTACH, attach)
            putBoolean(KEY_PICTURES, pictures)
            putBoolean(KEY_DETAILS_OPEN, detailsOpen)
            prefillError?.let { putString(KEY_PREFILL, it) }
            sentId?.let { putString(KEY_SENT_ID, it) }
        }

        companion object {
            private const val KEY_KIND = "kind"
            private const val KEY_SUMMARY = "summary"
            private const val KEY_WHAT = "what"
            private const val KEY_IDEA = "idea"
            private const val KEY_CONTACT = "contact"
            private const val KEY_ATTACH = "attach"
            private const val KEY_PICTURES = "pictures"
            private const val KEY_DETAILS_OPEN = "details_open"
            private const val KEY_PREFILL = "prefill"
            private const val KEY_SENT_ID = "sent_id"

            fun fromBundle(b: Bundle): State = State(
                kind = b.getString(KEY_KIND)?.let { n -> Kind.entries.firstOrNull { it.name == n } } ?: Kind.BUG,
                summary = b.getString(KEY_SUMMARY, ""),
                what = b.getString(KEY_WHAT, ""),
                idea = b.getString(KEY_IDEA, ""),
                contact = b.getString(KEY_CONTACT, ""),
                attach = b.getBoolean(KEY_ATTACH, true),
                pictures = b.getBoolean(KEY_PICTURES, false),
                detailsOpen = b.getBoolean(KEY_DETAILS_OPEN, false),
                prefillError = b.getString(KEY_PREFILL),
                sentId = b.getString(KEY_SENT_ID),
            )
        }
    }

    private var kind = initialState?.kind ?: Kind.BUG
    private var detailsOpen = initialState?.detailsOpen ?: false
    /** Kept across Send presses: after a 201 with a failed upload it holds the id, so Send again uploads only. */
    private var sender: FeedbackSender? = null
    /** The zip of the last Send (a retry of the upload sends the same file). */
    @Volatile private var zip: File? = null
    private var sending = false
    private var closed = false
    private var transitioningToSent = false
    private var dlg: AlertDialog? = null
    private var sentDlg: AlertDialog? = null
    private var sentId: String? = null
    private val fieldBoxes = HashMap<EditText, GradientDrawable>()
    private val fieldHasError = HashSet<EditText>()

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
    private val summary = field(multiLine = false, max = FeedbackCore.SUMMARY_MAX)
    private val summaryErr = errorLine()
    private val what = field(multiLine = true, max = FeedbackCore.TEXT_MAX).apply {
        hint = a.getString(R.string.hint_what_you_were_doing)
    }
    private val attach = MaterialCheckBox(a).apply {
        setText(R.string.opt_attach_report_file)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        isChecked = initialState?.attach ?: true
        minHeight = Ui.dp(a, 44f)
    }
    private val attachNote = Ui.note(a, a.getString(R.string.note_diag_contents)).apply {
        setPadding(0, 0, 0, 0)
    }
    private val detailsToggle = Ui.button(a, a.getString(if (detailsOpen) R.string.btn_details_hide else R.string.btn_details_show),
        outlined = true) { toggleDetails() }.apply {
        strokeWidth = 0
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        minHeight = Ui.dp(a, 44f)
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
        text = buildBaseDetails()
        val pad = Ui.dp(a, 10f)
        setPadding(pad, pad, pad, pad)
        background = GradientDrawable().apply {
            cornerRadius = Ui.dp(a, 8f).toFloat()
            setColor(Ui.color(a, R.color.arky_bg))
            setStroke(Ui.dp(a, 1f), Ui.color(a, R.color.arky_border))
        }
        visibility = if (detailsOpen) View.VISIBLE else View.GONE
    }
    private val pictures = MaterialCheckBox(a).apply {
        setText(R.string.opt_add_game_screenshots)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        setTextColor(Ui.color(a, R.color.arky_fg))
        isChecked = initialState?.pictures ?: false
        isEnabled = initialState?.attach ?: true
        minHeight = Ui.dp(a, 44f)
    }
    private val idea = field(multiLine = true, max = FeedbackCore.TEXT_MAX)
    private val ideaErr = errorLine()
    private val contact = field(multiLine = false, max = FeedbackCore.CONTACT_MAX).apply {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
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
    /** Text-styled button (no fill, no outline), like the Risk notice button: the public GitHub way. */
    private val github = Ui.button(a, a.getString(R.string.link_report_github), outlined = true) { openGithub() }.apply {
        strokeWidth = 0
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
        minHeight = Ui.dp(a, 40f)
        insetTop = 0
        insetBottom = 0
        gravity = Gravity.START or Gravity.CENTER_VERTICAL
        setPaddingRelative(0, 0, 0, 0)
    }
    private val lifecycleWatch = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_DESTROY) close(notify = false) }

    fun saveState(): State? {
        if (closed) return null
        val sid = sentId
        if (sid != null && sentDlg?.isShowing == true) return State(sentId = sid)
        if (dlg?.isShowing != true) return null
        return State(
            kind = kind,
            summary = summary.text.toString(),
            what = what.text.toString(),
            idea = idea.text.toString(),
            contact = contact.text.toString(),
            attach = attach.isChecked,
            pictures = pictures.isChecked,
            detailsOpen = detailsOpen,
            prefillError = prefillError,
        )
    }

    fun show(): ReportDialog {
        (a as? LifecycleOwner)?.lifecycle?.addObserver(lifecycleWatch)
        initialState?.sentId?.let { id ->
            showSent(id)
            return this
        }

        // Zone 1: Content (Bug / Idea)
        col.addView(toggle, Ui.matchWrap())
        val foundUpdate = Prefs.foundUpdate(a)?.takeIf { UpdateChecker.isNewer(it.first) }
        if (foundUpdate != null) {
            val tones = Ui.tones(a)
            val warnCard = LinearLayout(a).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(Ui.dp(a, 12f), Ui.dp(a, 8f), Ui.dp(a, 12f), Ui.dp(a, 8f))
                background = GradientDrawable().apply {
                    cornerRadius = Ui.dp(a, 8f).toFloat()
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
                    minHeight = Ui.dp(a, 36f)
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
        bugPart.addView(label(R.string.label_summary, summary), Ui.matchWrap(Ui.dp(a, 12f)))
        bugPart.addView(summary, Ui.matchWrap())
        bugPart.addView(summaryErr, Ui.matchWrap(Ui.dp(a, 4f)))
        bugPart.addView(label(R.string.label_what_happened, what), Ui.matchWrap(Ui.dp(a, 8f)))
        bugPart.addView(what, Ui.matchWrap())

        // Zone 2: Attachments (Bug only)
        bugPart.addView(Ui.divider(a), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, 1f)).apply {
            topMargin = Ui.dp(a, 10f)
            bottomMargin = Ui.dp(a, 4f)
        })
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
            topMargin = -Ui.dp(a, 8f)
            bottomMargin = 0
        })
        bugPart.addView(detailsBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = Ui.dp(a, 8f)
            bottomMargin = Ui.dp(a, 4f)
        })
        bugPart.addView(pictures, Ui.matchWrap())
        attach.setOnCheckedChangeListener { _, checked -> pictures.isEnabled = checked; zip = null }
        pictures.setOnCheckedChangeListener { _, _ -> zip = null }
        col.addView(bugPart, Ui.matchWrap())

        ideaPart.addView(Ui.note(a, a.getString(R.string.intro_ideas_welcome)).apply { setPadding(0, 0, 0, 0) },
            Ui.matchWrap(Ui.dp(a, 8f)))
        ideaPart.addView(label(R.string.label_your_feedback, idea), Ui.matchWrap(Ui.dp(a, 8f)))
        ideaPart.addView(idea, Ui.matchWrap())
        ideaPart.addView(ideaErr, Ui.matchWrap(Ui.dp(a, 4f)))
        col.addView(ideaPart, Ui.matchWrap())

        // Zone 3: Contact & Send
        col.addView(Ui.divider(a), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, 1f)).apply {
            topMargin = Ui.dp(a, 8f)
            bottomMargin = Ui.dp(a, 8f)
        })
        col.addView(label(R.string.label_email_for_reply, contact), Ui.matchWrap())
        col.addView(contact, Ui.matchWrap())
        col.addView(privateNote, Ui.matchWrap(Ui.dp(a, 6f)))
        col.addView(status, Ui.matchWrap(Ui.dp(a, 6f)))
        col.addView(github, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT))

        initialState?.let { st ->
            summary.setText(st.summary)
            what.setText(st.what)
            idea.setText(st.idea)
            contact.setText(st.contact)
            applyKind(st.kind)
        } ?: applyKind(kind)

        summary.doAfterTextChanged { showError(summary, summaryErr, null) }
        idea.doAfterTextChanged { showError(idea, ideaErr, null) }

        val scroll = ScrollView(a).apply { addView(col) }
        val d = AlertDialog.Builder(a)
            .setView(scroll)
            .setPositiveButton(R.string.btn_send, null)      // listener set after show(): a press must not close it
            .setNegativeButton(R.string.btn_cancel, null)
            .create()
        dlg = d
        d.setOnShowListener {
            d.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener { send() }
        }
        d.setOnDismissListener {
            if (!transitioningToSent) close(notify = true)
        }
        d.show()
        // the form shrinks above the keyboard (its ScrollView scrolls), so Send and the status line stay in sight
        @Suppress("DEPRECATION")
        d.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        return this
    }

    // ------------------------------------------------------------------ views
    private fun vertical() = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }

    /** The words above [field] (14 sp medium); TalkBack reads them as the field's name. */
    private fun label(res: Int, field: EditText): TextView = Ui.body(a, a.getString(res), sp = 14f).apply {
        typeface = Ui.medium
        setPadding(0, 0, 0, Ui.dp(a, 4f))
        labelFor = field.id
    }

    /** A text field: 14 sp inside a clean outlined box (8 dp radius, UX.md §5), cut at [max] letters. */
    private fun field(multiLine: Boolean, max: Int): EditText {
        val box = GradientDrawable().apply {
            cornerRadius = Ui.dp(a, 8f).toFloat()
            setColor(Ui.color(a, R.color.arky_bg))
            setStroke(Ui.dp(a, 1f), Ui.color(a, R.color.arky_border))
        }
        return EditText(a).apply {
            id = View.generateViewId()
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            setHintTextColor(Ui.color(a, R.color.arky_muted))
            background = box
            val hp = Ui.dp(a, 12f)
            val vp = Ui.dp(a, 8f)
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
                minHeight = Ui.dp(a, 40f)
                maxLines = 1
                imeOptions = EditorInfo.IME_ACTION_NEXT
            }
            fieldBoxes[this] = box
            setOnFocusChangeListener { _, _ -> updateFieldBorder(this) }
        }
    }

    private fun updateFieldBorder(e: EditText) {
        val box = fieldBoxes[e] ?: return
        val (widthDp, colorRes) = when {
            e in fieldHasError -> 1.5f to R.color.err_red
            e.hasFocus() -> 1.5f to R.color.arky_primary
            else -> 1f to R.color.arky_border
        }
        box.setStroke(Ui.dp(a, widthDp), Ui.color(a, colorRes))
    }

    private fun errorLine(): TextView = Ui.note(a, "").apply {
        setTextColor(Ui.color(a, R.color.err_red))
        setPadding(0, 0, 0, 0)
        visibility = View.GONE
    }

    /** [msg] under [e] with a red border (null: normal again). */
    private fun showError(e: EditText, line: TextView, msg: String?) {
        line.text = msg ?: ""
        line.visibility = if (msg == null) View.GONE else View.VISIBLE
        if (msg == null) fieldHasError.remove(e) else fieldHasError.add(e)
        updateFieldBorder(e)
    }

    private fun buildBaseDetails(): String =
        BugReport.deviceInfo(a) + (prefillError?.takeIf { it.isNotBlank() }?.let { "\nLast error: $it" } ?: "")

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
        if (sender?.awaitingFile == true) sender = null      // that bug's text is in; the new kind starts afresh
        applyKind(k)
        status.visibility = View.GONE
        dlg?.getButton(DialogInterface.BUTTON_POSITIVE)?.setText(R.string.btn_send)
    }

    private fun setStatus(text: String, warn: Boolean) {
        status.text = text
        status.setTextColor(Ui.color(a, if (warn) R.color.warn_amber else R.color.arky_muted))
        status.visibility = View.VISIBLE
    }

    private fun setSending(on: Boolean) {
        sending = on
        dlg?.getButton(DialogInterface.BUTTON_POSITIVE)?.isEnabled = !on
        for (i in 0 until toggle.childCount) toggle.getChildAt(i).isEnabled = !on
    }

    // ------------------------------------------------------------------ send
    private fun send() {
        if (sending || closed) return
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
        val s = sender ?: FeedbackSender(base, "Arkysuite-Android/${BuildConfig.VERSION_NAME}").also { sender = it }
        val bug = kind == Kind.BUG
        val withFile = bug && attach.isChecked
        val withPictures = withFile && pictures.isChecked
        val baseDetails = buildBaseDetails()
        val report = FeedbackCore.Report(
            kind = kind,
            summary = if (bug) summary.text.toString() else "",
            text = if (bug) what.text.toString() else ideaText,
            contact = contact.text.toString(),
            tool = FeedbackCore.toolName(Prefs.tool(a).key),
            version = BuildConfig.VERSION_NAME,
            details = baseDetails,
        )
        val runId = BugReport.runId(a)
        val app = a.applicationContext
        setSending(true)
        setStatus(a.getString(R.string.status_sending), warn = false)
        executor.execute {
            // always answers, so the dialog never stays on "Sending..."
            val result = runCatching {
                var details = report.details
                var file: File? = null
                if (withFile) {
                    file = zip?.takeIf { s.awaitingFile && it.isFile }
                    if (file == null) {
                        val made = Screens.zipRunBlocking(app, runId, includePictures = withPictures,
                            maxBytes = FeedbackCore.FILE_MAX)
                        file = made.getOrNull()
                        details += made.exceptionOrNull()?.let { "\nFile error: ${it.javaClass.simpleName}: ${it.message}" }
                            ?: if (file == null) "\nFile: none (no run yet)" else ""
                    }
                    zip = file
                }
                s.send(report.copy(details = details), file) { pct ->
                    ui { setStatus(a.getString(R.string.status_uploading, pct), warn = false) }
                }
            }.getOrElse { FeedbackSender.Result.Failed(Failure.NoConnection) }
            ui { done(result) }
        }
    }

    private fun ui(block: () -> Unit) = a.runOnUiThread {
        if (!closed && !a.isFinishing && !a.isDestroyed) block()
    }

    private fun done(result: FeedbackSender.Result) {
        setSending(false)
        when (result) {
            is FeedbackSender.Result.Sent -> {
                transitioningToSent = true
                dlg?.dismiss()
                transitioningToSent = false
                showSent(result.id)
            }
            is FeedbackSender.Result.Failed -> {
                setStatus(message(result.failure), warn = true)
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
        is Failure.Other -> a.getString(R.string.err_could_not_send_code, f.code)
        Failure.TestBuild -> a.getString(R.string.err_test_builds_do_not_send)
    }

    /** "Sent. Reference: K7P2-9QXD", the thank-you note, Copy reference (stays open, says Copied) and Close. */
    private fun showSent(id: String) {
        sentId = id
        val d = AlertDialog.Builder(a)
            .setTitle(a.getString(R.string.title_sent_reference, id))
            .setMessage(R.string.note_thanks_every_report)
            .setNeutralButton(R.string.btn_copy_reference, null)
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
        }
        d.setOnDismissListener { close(notify = true) }
        d.show()
    }

    private fun openGithub() {
        val k = kind
        val pics = k == Kind.BUG && attach.isChecked && pictures.isChecked
        dlg?.dismiss()
        if (k == Kind.BUG) BugReport.github(a, saveAs, includePictures = pics) else BugReport.openIdea(a)
    }

    /** Dialog gone (Cancel, back, the GitHub link, the activity closing): stop the transfer, keep nothing. */
    private fun close(notify: Boolean) {
        if (closed) return
        closed = true
        sender?.cancel()
        sender = null
        (a as? LifecycleOwner)?.lifecycle?.removeObserver(lifecycleWatch)
        if (dlg?.isShowing == true) dlg?.dismiss()
        if (sentDlg?.isShowing == true) sentDlg?.dismiss()
        if (notify) onClosed()
    }

    private companion object {
        val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "arkysuite-feedback").apply { isDaemon = true } }
    }
}
