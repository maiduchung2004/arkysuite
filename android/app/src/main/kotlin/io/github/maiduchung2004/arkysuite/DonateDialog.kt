package io.github.maiduchung2004.arkysuite

import android.animation.ValueAnimator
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
import android.text.InputFilter
import android.text.InputType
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
import kotlin.math.roundToInt
import kotlin.random.Random

internal class DonateDialog(private val a: Activity) {
    private val mainThread = Handler(Looper.getMainLooper())
    private val amounts = listOf(10_000, 20_000, 50_000, 100_000, 0)
    private var pickedAmount = 50_000
    private var closed = false
    private var pollCount = 0
    private var activeIntent: DonateCore.DonateIntent? = null
    private var pollRunnable: Runnable? = null
    private var copyResetRunnable: Runnable? = null
    private var activeEmote: Any? = null
    private var lastEmote = 0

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
                if (drawable is AnimatedImageDrawable) {
                    activeEmote = drawable
                    if (ValueAnimator.areAnimatorsEnabled()) drawable.start()
                }
            } else {
                val bmp = a.assets.open(path).use { BitmapFactory.decodeStream(it) } ?: return
                view.setImageBitmap(bmp)
            }
            lastEmote = pick
            badge.visibility = View.VISIBLE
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
        col.addView(nickField, Ui.matchWrap(Ui.dp(a, 10f)))

        val customField = EditText(a).apply {
            hint = a.getString(R.string.donate_custom_hint)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            setTextColor(Ui.color(a, R.color.arky_fg))
            setHintTextColor(Ui.hintColor(a))
            background = Ui.FieldBox(a, Ui.FIELD_INSET_DP)
            val hp = Ui.dp(a, 12f)
            val vp = Ui.dp(a, 8f + Ui.FIELD_INSET_DP)
            setPadding(hp, vp, hp, vp)
            inputType = InputType.TYPE_CLASS_NUMBER
            maxLines = 1
            visibility = View.GONE
        }

        val chipRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val chipInsetV = Ui.dp(a, 6f)
        val chipH = Ui.dp(a, 46f)
        val chipGap = Ui.dp(a, 6f)
        val chips = amounts.map { amt ->
            val label = if (amt == 0) a.getString(R.string.donate_amount_custom) else "${amt / 1000}k"
            val btn = Ui.button(a, label, outlined = true) {}.apply {
                cornerRadius = Ui.corner(a, R.dimen.corner_control).roundToInt()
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
                customField.visibility = if (amt == 0) View.VISIBLE else View.GONE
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
        col.addView(chipRow, Ui.matchWrap(Ui.dp(a, 4f)))
        col.addView(customField, Ui.matchWrap(Ui.dp(a, 4f)))

        val actionRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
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
            cornerRadius = Ui.corner(a, R.dimen.corner_control).roundToInt()
            typeface = Ui.medium
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            maxLines = 1
            letterSpacing = 0f
            minHeight = Ui.dp(a, 44f)
            minimumHeight = 0
            insetTop = 0
            insetBottom = 0
            val hp = Ui.dp(a, 8f)
            setPaddingRelative(hp, 0, hp, 0)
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
            if (nick.isNotEmpty()) Prefs.setNickname(a, nick)
            val amt = if (pickedAmount == 0) {
                customField.text.toString().trim().toIntOrNull()
                    ?.takeIf(DonateCore::validAmount)
            } else pickedAmount
            if (amt == null) {
                statusTxt.text = a.getString(R.string.donate_invalid_amount)
                return@button
            }
            val base = FeedbackCore.base(BuildConfig.DEBUG)
            if (base == null) {
                statusTxt.text = a.getString(R.string.donate_offline_fallback)
                return@button
            }
            statusTxt.text = a.getString(R.string.donate_generating)
            executor.execute {
                val client = DonateClient(base, "Arkysuite-Android/${BuildConfig.VERSION_NAME}")
                val intent = client.createIntent(nick, amt)
                mainThread.post {
                    if (closed) return@post
                    val payload = intent?.qrPayload
                    if (intent == null || payload == null) {
                        statusTxt.text = a.getString(R.string.donate_offline_fallback)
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
                    statusTxt.text = a.getString(R.string.donate_waiting)
                    startPolling(client, intent.code, statusTxt)
                }
            }
        }.apply {
            cornerRadius = Ui.corner(a, R.dimen.corner_action).roundToInt()
            backgroundTintList = ColorStateList.valueOf(Ui.color(a, R.color.arky_accent))
            setTextColor(Ui.color(a, R.color.arky_on_accent))
            typeface = Ui.medium
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            minHeight = Ui.dp(a, 44f)
            insetTop = 0
            insetBottom = 0
        }
        actionRow.addView(memoBtn, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginEnd = Ui.dp(a, 8f)
        })
        actionRow.addView(genBtn, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        col.addView(actionRow, Ui.matchWrap(Ui.dp(a, 6f)))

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
            pollRunnable?.let(mainThread::removeCallbacks)
            pollRunnable = null
            copyResetRunnable?.let(mainThread::removeCallbacks)
            copyResetRunnable = null
        }
        d.show()
    }

    private fun startPolling(client: DonateClient, code: String, statusTxt: TextView) {
        pollRunnable?.let(mainThread::removeCallbacks)
        pollCount = 0
        val tick = object : Runnable {
            override fun run() {
                if (closed || ++pollCount > 120) return
                executor.execute {
                    val st = client.pollIntent(code)
                    mainThread.post {
                        if (closed) return@post
                        if (st?.status == "paid") {
                            statusTxt.text = a.getString(R.string.donate_paid, fmtVnd(st.amountVnd))
                        } else {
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
        val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "arkysuite-donate").apply { isDaemon = true } }
    }
}
