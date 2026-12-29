package io.github.maiduchung2004.arkysuite

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.DialogInterface
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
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

internal class DonateDialog(private val a: Activity) {
    private val mainThread = Handler(Looper.getMainLooper())
    private val amounts = listOf(20_000, 50_000, 100_000, 200_000, 0)
    private var pickedAmount = 50_000
    private var closed = false
    private var pollCount = 0
    private var activeIntent: DonateCore.DonateIntent? = null
    private var pollRunnable: Runnable? = null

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
        val qrView = ImageView(a).apply {
            setImageResource(R.drawable.donate_qr)
            adjustViewBounds = true
            contentDescription = a.getString(R.string.menu_support)
        }
        col.addView(qrView, LinearLayout.LayoutParams(Ui.dp(a, 220f), ViewGroup.LayoutParams.WRAP_CONTENT))

        val statusTxt = Ui.note(a, a.getString(R.string.support_qr_hint)).apply {
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(0, 0, 0, 0)
        }
        col.addView(statusTxt, Ui.matchWrap(Ui.dp(a, 8f)))

        val memoRow = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            visibility = View.GONE
        }
        val memoTxt = TextView(a).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            typeface = Typeface.MONOSPACE
            setTextColor(Ui.color(a, R.color.arky_fg))
        }
        val copyBtn = Ui.button(a, a.getString(R.string.btn_copy_memo), outlined = true) {
            val note = activeIntent?.transferNote ?: return@button
            val cm = a.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("Arkysuite", note))
        }.apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            minHeight = Ui.dp(a, 36f)
            insetTop = 0
            insetBottom = 0
        }
        memoRow.addView(memoTxt, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginEnd = Ui.dp(a, 8f)
        })
        memoRow.addView(copyBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        col.addView(memoRow, Ui.matchWrap(Ui.dp(a, 6f)))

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
            gravity = Gravity.CENTER_HORIZONTAL
        }
        val chips = amounts.map { amt ->
            val label = if (amt == 0) a.getString(R.string.donate_amount_custom) else "${amt / 1000}k"
            val btn = Ui.button(a, label, outlined = true) {
                pickedAmount = amt
                customField.visibility = if (amt == 0) View.VISIBLE else View.GONE
            }.apply {
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                minWidth = 0
                minimumWidth = 0
                minHeight = Ui.dp(a, 38f)
                insetTop = 0
                insetBottom = 0
                val hp = Ui.dp(a, 8f)
                setPaddingRelative(hp, 0, hp, 0)
            }
            amt to btn
        }
        fun paintChips() {
            for ((amt, btn) in chips) {
                val active = amt == pickedAmount
                btn.strokeWidth = Ui.dp(a, if (active) 2f else 1f)
            }
        }
        for ((amt, btn) in chips) {
            btn.setOnClickListener {
                pickedAmount = amt
                customField.visibility = if (amt == 0) View.VISIBLE else View.GONE
                paintChips()
            }
            chipRow.addView(btn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                marginEnd = Ui.dp(a, 4f)
            })
        }
        paintChips()
        col.addView(chipRow, Ui.matchWrap(Ui.dp(a, 8f)))
        col.addView(customField, Ui.matchWrap(Ui.dp(a, 6f)))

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
                    memoTxt.text = a.getString(R.string.donate_memo_label, intent.transferNote)
                    memoRow.visibility = View.VISIBLE
                    statusTxt.text = a.getString(R.string.donate_waiting)
                    startPolling(client, intent.code, statusTxt)
                }
            }
        }
        col.addView(genBtn, Ui.matchWrap(Ui.dp(a, 10f)))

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
            pollRunnable?.let(mainThread::removeCallbacks)
            pollRunnable = null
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
        val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "arkysuite-donate").apply { isDaemon = true } }
    }
}
