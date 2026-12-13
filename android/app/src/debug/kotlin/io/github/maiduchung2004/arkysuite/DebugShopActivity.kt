package io.github.maiduchung2004.arkysuite

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Bundle
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import io.github.maiduchung2004.arkysuite.core.vision.ShopLayout
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs

/**
 * DEBUG BUILD ONLY (SPEC 6.3). A scripted fake Secret Shop for the AVD smoke test; never touches a real game.
 *
 * It shows images from its own app folder (push them with adb to
 * /sdcard/Android/data/<package>/files/smoke/), full screen, landscape and letterboxed like the real game,
 * and swaps them on scripted taps. Every touch is written to smoke/touches.log in base coordinates (ShopLayout.PC_W x PC_H).
 *
 * smoke/script.txt (base coordinates; '#' starts a comment):
 *   start shop.png
 *   on shop.png tap 815 99 934 149 -> popup_buy.png
 *   on popup_buy.png tap 497 358 725 408 -> after_buy.png
 *   on shop.png drag -> shop_bottom.png
 *   on after_buy.png wait 1500 -> shop.png        (timed switch, ms)
 * While this activity is in front, the debug gate reports the pseudo package io.github.maiduchung2004.arkysuite.debug.
 */
class DebugShopActivity : Activity() {

    private data class Rule(val from: String, val kind: String, val box: RectF?, val to: String, val waitMs: Long = 0)

    private lateinit var dir: File
    private val rules = mutableListOf<Rule>()
    private var current: String? = null
    private var bitmap: Bitmap? = null
    private lateinit var view: ShopView
    private val logFmt = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        dir = File(getExternalFilesDir(null) ?: filesDir, "smoke")
        dir.mkdirs()
        view = ShopView()
        setContentView(view)
        loadScript()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) immersive()
    }

    @Suppress("DEPRECATION")
    private fun immersive() {
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.let {
                it.hide(WindowInsets.Type.systemBars())
                it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN)
        }
    }

    private fun loadScript() {
        rules.clear()
        val f = File(dir, "script.txt")
        var start: String? = null
        if (f.exists()) {
            for (raw in f.readLines()) {
                val line = raw.substringBefore('#').trim()
                if (line.isEmpty()) continue
                val t = line.split(Regex("\\s+"))
                when {
                    t[0] == "start" && t.size >= 2 -> start = t[1]
                    t[0] == "on" && t.size >= 8 && t[2] == "tap" && t[7] == "->" -> rules.add(Rule(t[1], "tap",
                        RectF(t[3].toFloat(), t[4].toFloat(), t[5].toFloat(), t[6].toFloat()), t.getOrElse(8) { t[1] }))
                    t[0] == "on" && t.size >= 5 && t[2] == "drag" && t[3] == "->" -> rules.add(Rule(t[1], "drag", null, t[4]))
                    t[0] == "on" && t.size >= 6 && t[2] == "wait" && t[4] == "->" ->
                        rules.add(Rule(t[1], "wait", null, t[5], t[3].toLong()))
                }
            }
        }
        show(start ?: dir.listFiles { x -> x.name.endsWith(".png") }?.minByOrNull { it.name }?.name)
    }

    private fun show(name: String?) {
        current = name
        bitmap?.recycle()
        bitmap = name?.let { BitmapFactory.decodeFile(File(dir, it).path) }
        log("show", -1f, -1f, name ?: "(none)")
        view.invalidate()
        val r = rules.firstOrNull { it.from == name && it.kind == "wait" } ?: return
        val expect = name
        view.postDelayed({ if (current == expect) show(r.to) }, r.waitMs)
    }

    private fun log(action: String, bx: Float, by: Float, extra: String) {
        runCatching {
            File(dir, "touches.log").appendText(String.format(Locale.US, "%s %s %.1f %.1f %s\n",
                logFmt.format(Date()), action, bx, by, extra))
        }
    }

    /** Letterboxed image rect inside the view (keeps the image's aspect). */
    private fun imageRect(w: Int, h: Int, b: Bitmap): RectF {
        val s = minOf(w.toFloat() / b.width, h.toFloat() / b.height)
        val iw = b.width * s; val ih = b.height * s
        return RectF((w - iw) / 2, (h - ih) / 2, (w + iw) / 2, (h + ih) / 2)
    }

    private fun toBase(x: Float, y: Float): Pair<Float, Float>? {
        val b = bitmap ?: return null
        val r = imageRect(view.width, view.height, b)
        if (!r.contains(x, y)) return null
        return Pair((x - r.left) * ShopLayout.PC_W / r.width(), (y - r.top) * ShopLayout.PC_H / r.height())
    }

    @SuppressLint("ViewConstructor")
    private inner class ShopView : View(this@DebugShopActivity) {
        private val paint = Paint(Paint.FILTER_BITMAP_FLAG)
        private var downX = 0f
        private var downY = 0f

        override fun onDraw(canvas: Canvas) {
            canvas.drawColor(Color.BLACK)
            val b = bitmap ?: return
            canvas.drawBitmap(b, null, imageRect(width, height, b), paint)
        }

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouchEvent(e: MotionEvent): Boolean {
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { downX = e.x; downY = e.y }
                MotionEvent.ACTION_UP -> {
                    val moved = abs(e.y - downY) + abs(e.x - downX)
                    val p = toBase(downX, downY)
                    val name = current
                    if (moved > 30f) {
                        val q = toBase(e.x, e.y)
                        log("drag", p?.first ?: -1f, p?.second ?: -1f,
                            "to ${q?.first ?: -1f},${q?.second ?: -1f} on $name")
                        rules.firstOrNull { it.from == name && it.kind == "drag" }?.let { show(it.to) }
                    } else {
                        log("tap", p?.first ?: -1f, p?.second ?: -1f, "on $name")
                        if (p != null) {
                            rules.firstOrNull { it.from == name && it.kind == "tap" && it.box!!.contains(p.first, p.second) }
                                ?.let { show(it.to) }
                        }
                    }
                }
            }
            return true
        }
    }
}
