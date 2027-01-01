package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.DialogInterface
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Typeface
import android.graphics.drawable.AnimatedImageDrawable
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.Editable
import android.text.InputFilter
import android.text.InputType
import android.text.TextWatcher
import android.text.method.DigitsKeyListener
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import io.github.maiduchung2004.arkysuite.core.feedback.DonateClient
import io.github.maiduchung2004.arkysuite.core.feedback.DonateCore
import io.github.maiduchung2004.arkysuite.core.feedback.FeedbackCore
import java.text.NumberFormat
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.random.Random

internal class DonateDialog(private val a: Activity) {
    private val mainThread = Handler(Looper.getMainLooper())
    private val amounts = listOf(10_000, 20_000, 50_000, 100_000, 0)
    private var pickedAmount = 50_000
    private var closed = false
    private var pollCount = 0
    private var waitDeadlineMs = 0L
    private var activeIntent: DonateCore.DonateIntent? = null
    private var pollRunnable: Runnable? = null
    private var countdownRunnable: Runnable? = null
    private var copyResetRunnable: Runnable? = null
    private var activeEmote: Any? = null
    private var lastEmote = 0

    private fun fmtCountdown(secs: Int): String {
        val s = secs.coerceAtLeast(0)
        return String.format(Locale.US, "%02d:%02d", s / 60, s % 60)
    }

    private fun waitingText(secs: Int): String =
        "${a.getString(R.string.donate_waiting)} (${fmtCountdown(secs)})"

    private fun stopTimers() {
        pollRunnable?.let(mainThread::removeCallbacks)
        pollRunnable = null
        countdownRunnable?.let(mainThread::removeCallbacks)
        countdownRunnable = null
    }

    private fun stopEmote() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            (activeEmote as? AnimatedImageDrawable)?.stop()
        }
        activeEmote = null
    }

    private fun showQrEmote(badge: View, view: ImageView) {
        stopEmote()
        val choices = (1..QR_EMOTE_COUNT).filter { it != lastEmote }.ifEmpty { (1..QR_EMOTE_COUNT).toList() }
        val pick = choices[Random.nextInt(choices.size)]
        val path = "qr_emotes/emote_$pick.webp"
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val drawable = ImageDecoder.decodeDrawable(ImageDecoder.createSource(a.assets, path))
                view.setImageDrawable(drawable)
                lastEmote = pick
                badge.visibility = View.VISIBLE
                if (drawable is AnimatedImageDrawable) {
                    activeEmote = drawable
                    drawable.start()
                    view.post {
                        if (!closed && activeEmote === drawable) drawable.start()
                    }
                }
            } else {
                val bmp = a.assets.open(path).use { BitmapFactory.decodeStream(it) } ?: return
                view.setImageBitmap(bmp)
                lastEmote = pick
                badge.visibility = View.VISIBLE
            }
        } catch (_: Exception) {
            badge.visibility = View.GONE
        }
    }

    private fun fmtVnd(amount: Int): String =
        NumberFormat.getIntegerInstance(Locale("vi", "VN")).format(amount) + "đ"

    private fun renderQr(payload: String, targetPx: Int = 600): Bitmap {
        val mat = DonateCore.encodeQrMatrix(payload)
        val qz = 4
        val total = mat.size + qz * 2
        val scale = maxOf(4, targetPx / total)
        val dim = total * scale
        val pixels = IntArray(dim * dim) { Color.WHITE }
        for (r in 0 until mat.size) {
            val y0 = (r + qz) * scale
            for (c in 0 until mat.size) {
                if (mat.modules[r * mat.size + c]) {
                    val x0 = (c + qz) * scale
                    for (dy in 0 until scale) {
                        val row = (y0 + dy) * dim
                        for (dx in 0 until scale) pixels[row + x0 + dx] = 0xFF111111.toInt()
                    }
                }
            }
        }
        return Bitmap.createBitmap(pixels, dim, dim, Bitmap.Config.ARGB_8888)
    }

    fun show() {
        val col = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(Ui.dp(a, 20f), Ui.dp(a, 12f), Ui.dp(a, 20f), 0)
        }
        val qrBox = FrameLayout(a)
        val qrView = ImageView(a).apply {
            setImageResource(R.drawable.donate_qr)
            adjustViewBounds = true
            contentDescription = a.getString(R.string.menu_support)
        }
        qrBox.addView(qrView, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val emoteView = ImageView(a).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
        }
        val emoteBadge = FrameLayout(a).apply {
            val pad = Ui.dp(a, 3f)
            setPadding(pad, pad, pad, pad)
            background = GradientDrawable().apply {
                setColor(Color.WHITE)
                cornerRadius = Ui.corner(a, R.dimen.corner_control)
            }
            visibility = View.GONE
            addView(emoteView, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }
        val badgeSide = Ui.dp(a, 48f)
        qrBox.addView(emoteBadge, FrameLayout.LayoutParams(badgeSide, badgeSide, Gravity.CENTER))
        col.addView(qrBox, LinearLayout.LayoutParams(Ui.dp(a, 220f), ViewGroup.LayoutParams.WRAP_CONTENT))

        val bankTxt = TextView(a).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            typeface = Ui.medium
            setTextColor(Ui.color(a, R.color.arky_fg))
            gravity = Gravity.CENTER_HORIZONTAL
            visibility = View.GONE
        }
        col.addView(bankTxt, Ui.matchWrap(Ui.dp(a, 6f)))

        val statusTxt = Ui.note(a, a.getString(R.string.support_qr_hint)).apply {
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(0, 0, 0, 0)
        }
        col.addView(statusTxt, Ui.matchWrap(Ui.dp(a, 6f)))

        val nickField = EditText(a).apply {
            hint = a.getString(R.string.label_nickname)
            setText(Prefs.nickname(a))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            setHintTextColor(Ui.hintColor(a))
            background = Ui.FieldBox(a, Ui.FIELD_INSET_DP)
            val hp = Ui.dp(a, 12f)
            val vp = Ui.dp(a, 8f + Ui.FIELD_INSET_DP)
            setPadding(hp, vp, hp, vp)
            filters = arrayOf(InputFilter.LengthFilter(FeedbackCore.NICKNAME_MAX))
            inputType = InputType.TYPE_CLASS_TEXT
            maxLines = 1
        }
        col.addView(nickField, Ui.matchWrap(Ui.dp(a, 6f)))

        val customWrap = FrameLayout(a).apply {
            visibility = View.GONE
        }
        val customField = EditText(a).apply {
            hint = a.getString(R.string.donate_custom_hint)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            setHintTextColor(Ui.hintColor(a))
            background = Ui.FieldBox(a, Ui.FIELD_INSET_DP)
            val hp = Ui.dp(a, 12f)
            val vp = Ui.dp(a, 8f + Ui.FIELD_INSET_DP)
            setPaddingRelative(hp, vp, Ui.dp(a, 52f), vp)
            inputType = InputType.TYPE_CLASS_NUMBER
            keyListener = DigitsKeyListener.getInstance("0123456789,")
            maxLines = 1
        }
        var formattingCustom = false
        customField.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(s: Editable?) {
                if (formattingCustom || s == null) return
                val raw = s.toString()
                val sel = customField.selectionStart.coerceIn(0, raw.length)
                val digitsBefore = raw.substring(0, sel).count { it in '0'..'9' }
                val digits = raw.filter { it in '0'..'9' }.trimStart('0').take(9)
                val formatted = if (digits.isEmpty()) "" else digits.reversed().chunked(3).joinToString(",").reversed()
                if (formatted == raw) return
                formattingCustom = true
                customField.setText(formatted)
                var pos = 0
                var seen = 0
                while (pos < formatted.length && seen < digitsBefore) {
                    if (formatted[pos] in '0'..'9') seen++
                    pos++
                }
                customField.setSelection(pos.coerceIn(0, formatted.length))
                formattingCustom = false
            }
        })
        val customUnit = TextView(a).apply {
            text = a.getString(R.string.donate_currency_unit)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            setTextColor(Ui.hintColor(a))
            gravity = Gravity.END or Gravity.CENTER_VERTICAL
            setPaddingRelative(0, 0, Ui.dp(a, 12f), 0)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        customWrap.addView(customField, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        customWrap.addView(customUnit, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT, Gravity.END))

        val chipRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        // Rows are 8 dp apart to the eye; the insets give that space to the buttons for touch.
        val chipInsetV = Ui.dp(a, 4f)
        val chipH = Ui.dp(a, 42f)
        val chipGap = Ui.dp(a, 6f)
        val chips = amounts.map { amt ->
            val label = if (amt == 0) a.getString(R.string.donate_amount_custom) else "${amt / 1000}k"
            val btn = Ui.button(a, label, outlined = true) {}.apply {
                insetTop = chipInsetV
                insetBottom = chipInsetV
                minWidth = 0
                minimumWidth = 0
                minHeight = chipH
                minimumHeight = 0
                maxLines = 1
                letterSpacing = 0f
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                val hp = Ui.dp(a, if (amt == 0) 10f else 4f)
                setPaddingRelative(hp, 0, hp, 0)
            }
            amt to btn
        }
        fun paintChips() {
            for ((amt, btn) in chips) {
                val active = amt == pickedAmount
                btn.backgroundTintList = ColorStateList.valueOf(
                    if (active) Ui.tones(a).select else Ui.color(a, R.color.arky_bg),
                )
                btn.strokeColor = ColorStateList.valueOf(
                    Ui.color(a, if (active) R.color.arky_primary else R.color.arky_field),
                )
                btn.strokeWidth = Ui.dp(a, if (active) 1.5f else 1f)
                btn.setTextColor(Ui.color(a, if (active) R.color.arky_fg else R.color.arky_muted))
                btn.typeface = if (active) Ui.medium else Typeface.DEFAULT
            }
        }
        for ((amt, btn) in chips) {
            btn.setOnClickListener {
                pickedAmount = amt
                customWrap.visibility = if (amt == 0) View.VISIBLE else View.GONE
                paintChips()
            }
            val lp = if (amt == 0) {
                LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, chipH)
            } else {
                LinearLayout.LayoutParams(0, chipH, 1f).apply { marginEnd = chipGap }
            }
            chipRow.addView(btn, lp)
        }
        paintChips()
        col.addView(chipRow, Ui.matchWrap())
        col.addView(customWrap, Ui.matchWrap())

        val actionRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            isBaselineAligned = false
        }
        val actionSpare = Ui.dp(a, 4f)
        lateinit var memoBtn: com.google.android.material.button.MaterialButton
        memoBtn = Ui.button(a, "", outlined = true) {
            val note = activeIntent?.transferNote ?: return@button
            val cm = a.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("Arkysuite", note))
            memoBtn.setIconResource(R.drawable.ic_check)
            memoBtn.iconTint = ColorStateList.valueOf(Ui.color(a, R.color.ok_green))
            memoBtn.strokeColor = ColorStateList.valueOf(Ui.color(a, R.color.ok_green))
            copyResetRunnable?.let(mainThread::removeCallbacks)
            val reset = Runnable {
                if (!closed) {
                    memoBtn.setIconResource(R.drawable.ic_copy)
                    memoBtn.iconTint = ColorStateList.valueOf(Ui.color(a, R.color.arky_muted))
                    memoBtn.strokeColor = ColorStateList.valueOf(Ui.color(a, R.color.arky_field))
                }
            }
            copyResetRunnable = reset
            mainThread.postDelayed(reset, 1500L)
        }.apply {
            visibility = View.GONE
            typeface = Ui.medium
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            maxLines = 1
            letterSpacing = 0f
            insetTop = actionSpare
            insetBottom = 0
            val hp = Ui.dp(a, 8f)
            setPaddingRelative(hp, actionSpare, hp, 0)
            setIconResource(R.drawable.ic_copy)
            iconSize = Ui.dp(a, 16f)
            iconPadding = Ui.dp(a, 6f)
            iconGravity = com.google.android.material.button.MaterialButton.ICON_GRAVITY_TEXT_START
            iconTint = ColorStateList.valueOf(Ui.color(a, R.color.arky_muted))
            backgroundTintList = ColorStateList.valueOf(Ui.color(a, R.color.arky_bg))
            strokeColor = ColorStateList.valueOf(Ui.color(a, R.color.arky_field))
            strokeWidth = Ui.dp(a, 1f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            contentDescription = a.getString(R.string.btn_copy_memo)
        }
        val genBtn = Ui.button(a, a.getString(R.string.btn_generate_qr)) {
            val nick = FeedbackCore.cleanNickname(nickField.text.toString())
            Prefs.setNickname(a, nick)
            val amt = if (pickedAmount == 0) {
                customField.text.toString().replace(",", "").replace(".", "").trim().toIntOrNull()
                    ?.takeIf(DonateCore::validAmount)
            } else pickedAmount
            if (amt == null) {
                statusTxt.text = a.getString(R.string.donate_invalid_amount)
                statusTxt.setTextColor(Ui.color(a, R.color.err_red))
                statusTxt.typeface = Typeface.DEFAULT
                return@button
            }
            val base = FeedbackCore.base(BuildConfig.DEBUG)
            if (base == null) {
                statusTxt.text = a.getString(R.string.donate_offline_fallback)
                statusTxt.setTextColor(Ui.color(a, R.color.arky_muted))
                statusTxt.typeface = Typeface.DEFAULT
                return@button
            }
            stopTimers()
            statusTxt.text = a.getString(R.string.donate_generating)
            statusTxt.setTextColor(Ui.color(a, R.color.arky_muted))
            statusTxt.typeface = Typeface.DEFAULT
            executor.execute {
                val client = DonateClient(base, "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
                val intent = client.createIntent(nick, amt)
                mainThread.post {
                    if (closed) return@post
                    val payload = intent?.qrPayload
                    if (intent == null || payload == null) {
                        statusTxt.text = a.getString(R.string.donate_offline_fallback)
                        statusTxt.setTextColor(Ui.color(a, R.color.arky_muted))
                        statusTxt.typeface = Typeface.DEFAULT
                        return@post
                    }
                    activeIntent = intent
                    qrView.setImageBitmap(renderQr(payload))
                    showQrEmote(emoteBadge, emoteView)
                    val bank = intent.bank
                    val bankLine = listOf(bank?.name.orEmpty(), bank?.account.orEmpty()).filter { it.isNotBlank() }.joinToString(" · ")
                    if (bankLine.isNotEmpty()) {
                        bankTxt.text = bankLine
                        bankTxt.visibility = View.VISIBLE
                    }
                    memoBtn.text = intent.transferNote
                    memoBtn.visibility = View.VISIBLE
                    waitDeadlineMs = SystemClock.elapsedRealtime() + WAIT_SECS * 1000L
                    statusTxt.text = waitingText(WAIT_SECS)
                    statusTxt.setTextColor(Ui.color(a, R.color.arky_muted))
                    statusTxt.typeface = Typeface.DEFAULT
                    startPolling(client, intent.code, statusTxt)
                }
            }
        }.apply {
            backgroundTintList = ColorStateList.valueOf(Ui.color(a, R.color.arky_accent))
            setTextColor(Ui.color(a, R.color.arky_on_accent))
            typeface = Ui.medium
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            insetTop = actionSpare
            insetBottom = 0
            val hp = Ui.dp(a, 8f)
            setPaddingRelative(hp, actionSpare, hp, 0)
        }
        actionRow.addView(memoBtn, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f).apply {
            marginEnd = Ui.dp(a, 8f)
        })
        actionRow.addView(genBtn, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f))
        col.addView(actionRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, 44f)))

        val linkRow = LinearLayout(a).apply { orientation = LinearLayout.HORIZONTAL }
        linkRow.addView(linkButton(R.string.btn_kofi, DonateCore.KOFI_URL), LinearLayout.LayoutParams(0, Ui.dp(a, 42f), 1f).apply {
            marginEnd = Ui.dp(a, 8f)
        })
        linkRow.addView(linkButton(R.string.btn_github_sponsors, DonateCore.SPONSOR_URL), LinearLayout.LayoutParams(0, Ui.dp(a, 42f), 1f))
        col.addView(linkRow, Ui.matchWrap())

        val d = AlertDialog.Builder(a)
            .setTitle(R.string.menu_support)
            .setView(ScrollView(a).apply { addView(col) })
            .setNeutralButton(R.string.btn_leaderboard, null)
            .setNegativeButton(R.string.btn_close, null)
            .create()
        d.setOnShowListener {
            d.getButton(DialogInterface.BUTTON_NEUTRAL).setOnClickListener {
                UpdateChecker.openUrl(a, DonateCore.LEADERBOARD_URL)
            }
        }
        d.setOnDismissListener {
            closed = true
            stopEmote()
            stopTimers()
            copyResetRunnable?.let(mainThread::removeCallbacks)
            copyResetRunnable = null
        }
        d.show()
    }

    private fun linkButton(labelRes: Int, url: String) =
        Ui.button(a, a.getString(labelRes), outlined = true) { UpdateChecker.openUrl(a, url) }.apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            maxLines = 1
            letterSpacing = 0f
            val spare = Ui.dp(a, 8f)
            insetTop = spare
            insetBottom = 0
            val hp = Ui.dp(a, 4f)
            setPaddingRelative(hp, spare, hp, 0)
            backgroundTintList = ColorStateList.valueOf(Ui.color(a, R.color.arky_bg))
            strokeColor = ColorStateList.valueOf(Ui.color(a, R.color.arky_field))
            strokeWidth = Ui.dp(a, 1f)
            setTextColor(Ui.color(a, R.color.arky_fg))
        }

    private fun startPolling(client: DonateClient, code: String, statusTxt: TextView) {
        stopTimers()
        pollCount = 0
        val countdown = object : Runnable {
            override fun run() {
                if (closed) return
                val remMs = waitDeadlineMs - SystemClock.elapsedRealtime()
                val remSecs = ((remMs + 999L) / 1000L).toInt().coerceAtLeast(0)
                statusTxt.text = waitingText(remSecs)
                if (remSecs > 0) {
                    mainThread.postDelayed(this, 1000L)
                } else {
                    stopTimers()
                }
            }
        }
        countdownRunnable = countdown
        mainThread.postDelayed(countdown, 1000L)
        val tick = object : Runnable {
            override fun run() {
                if (closed || ++pollCount > POLL_MAX || SystemClock.elapsedRealtime() >= waitDeadlineMs) return
                executor.execute {
                    val st = client.pollIntent(code)
                    mainThread.post {
                        if (closed) return@post
                        if (st?.status == "paid") {
                            stopTimers()
                            statusTxt.text = a.getString(R.string.donate_paid, fmtVnd(st.amountVnd))
                            statusTxt.setTextColor(Ui.color(a, R.color.ok_green))
                            statusTxt.typeface = Ui.medium
                        } else if (SystemClock.elapsedRealtime() < waitDeadlineMs) {
                            mainThread.postDelayed(this, 5000L)
                        }
                    }
                }
            }
        }
        pollRunnable = tick
        mainThread.postDelayed(tick, 5000L)
    }

    private companion object {
        const val QR_EMOTE_COUNT = 6
        const val WAIT_SECS = 300
        const val POLL_MAX = WAIT_SECS / 5
        val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "arkysuite-donate").apply { isDaemon = true } }
    }
}
