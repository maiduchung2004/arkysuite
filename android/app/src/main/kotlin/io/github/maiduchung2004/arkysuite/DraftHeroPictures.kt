package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.drawable.BitmapDrawable
import android.os.Handler
import android.os.Looper
import android.util.LruCache
import android.widget.ImageView
import androidx.annotation.MainThread
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureStock
import java.util.concurrent.Executors

object DraftHeroPictures {
    private const val CACHE_BYTES = 6 * 1024 * 1024

    private val main = Handler(Looper.getMainLooper())
    private val loader = Executors.newSingleThreadExecutor { task ->
        Thread(task, "arkysuite-hero-faces").apply { isDaemon = true }
    }
    private val cache = object : LruCache<String, Bitmap>(CACHE_BYTES) {
        override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
    }

    private var countedStock: HeroPictureStock? = null
    private var roundCodes: Set<String> = emptySet()

    @MainThread
    fun available(): Set<String> {
        val stock = DraftPictureStore.work.stock
        if (stock !== countedStock) {
            countedStock = stock
            roundCodes = stock?.present.orEmpty().filter { !it.wide }.map { it.code }.toSet()
        }
        return roundCodes
    }

    @MainThread
    fun showRound(view: ImageView, code: String) {
        if (view.tag == code && (view.drawable as? BitmapDrawable)?.bitmap != null) return
        view.tag = code
        val known = cache.get(code)
        view.setImageBitmap(known)
        if (known != null) return
        val app = view.context.applicationContext
        loader.execute {
            if (view.tag != code) return@execute
            val picture = cache.get(code) ?: load(app, code) ?: return@execute
            main.post { if (view.tag == code) view.setImageBitmap(picture) }
        }
    }

    fun forget() = cache.evictAll()

    private fun load(app: Context, code: String): Bitmap? {
        val bytes = DraftPictureStore.read(app, "${code}_s.png") ?: return null
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.also { cache.put(code, it) }
    }
}
