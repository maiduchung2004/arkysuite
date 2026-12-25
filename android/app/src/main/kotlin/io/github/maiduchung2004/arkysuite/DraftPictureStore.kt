package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.graphics.BitmapFactory
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.annotation.MainThread
import androidx.annotation.WorkerThread
import io.github.maiduchung2004.arkysuite.core.bot.MonotonicClock
import io.github.maiduchung2004.arkysuite.core.bot.Sleeper
import io.github.maiduchung2004.arkysuite.core.draft.DiskHeroPictureFolder
import io.github.maiduchung2004.arkysuite.core.draft.DownloadEnd
import io.github.maiduchung2004.arkysuite.core.draft.DownloadStop
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureList
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictureStock
import io.github.maiduchung2004.arkysuite.core.draft.HeroPictures
import io.github.maiduchung2004.arkysuite.core.draft.HttpHeroPictureTransport
import io.github.maiduchung2004.arkysuite.core.draft.PictureProgress
import io.github.maiduchung2004.arkysuite.core.draft.PictureWork
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executors

object DraftPictureStore {
    private class Source(val list: HeroPictureList, val pictures: HeroPictures)

    private const val FOLDER = "draft"
    private const val TEMPLATES = "templates.bin"
    private val FAILED_ENDS = setOf(DownloadEnd.FAILED, DownloadEnd.LIMITED, DownloadEnd.NO_SPACE)

    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor { task ->
        Thread(task, "arkysuite-hero-pictures").apply { isDaemon = true }
    }
    private val listeners = CopyOnWriteArrayList<() -> Unit>()
    private val waitIsOver = Runnable { changed() }
    @Volatile private var source: Source? = null
    private var stock: HeroPictureStock? = null
    private var progress: PictureProgress? = null
    private var end: DownloadEnd? = null
    private var waitUntil = 0L
    private var running: DownloadStop? = null
    private var checking = false

    @get:MainThread
    val work: PictureWork
        get() = PictureWork(stock, progress, end, SystemClock.elapsedRealtime() < waitUntil, OverlayService.running, stock != null && checking)

    fun addListener(listener: () -> Unit) {
        listeners.addIfAbsent(listener)
    }

    fun removeListener(listener: () -> Unit) {
        listeners.remove(listener)
    }

    @MainThread
    fun check(ctx: Context) {
        if (stock != null || checking) return
        checking = true
        inWorker(ctx, { it.pictures.check() }) { checking = false }
    }

    @MainThread
    fun checkAgain(ctx: Context, then: (HeroPictureStock) -> Unit) {
        if (stock == null || checking || running != null || OverlayService.running) return
        checking = true
        changed()
        inWorker(ctx, { it.pictures.check() }) {
            checking = false
            end = null
            then(it)
        }
    }

    @MainThread
    fun changeList(ctx: Context, change: () -> Unit, then: (HeroPictureStock) -> Unit) {
        checking = true
        stock = null
        end = null
        changed()
        worker.execute {
            change()
            source = null
        }
        inWorker(ctx, { it.pictures.check() }) {
            checking = false
            DraftHeroPictures.forget()
            then(it)
        }
    }

    @MainThread
    fun isAllowed(ctx: Context): Boolean = source?.let { DraftPrefs.picturesAllowed(ctx, it.list.sha256) } == true

    @MainThread
    fun allowAndDownload(ctx: Context) {
        source?.let { DraftPrefs.allowPictures(ctx, it.list.sha256) }
        download(ctx)
    }

    @MainThread
    fun download(ctx: Context) {
        val known = stock ?: return
        if (running != null || checking) return
        val stop = DownloadStop()
        running = stop
        end = null
        progress = PictureProgress(known.present.size, known.total)
        changed()
        inWorker(ctx, { from -> from.pictures.download(stop) { have, total -> main.post { showProgress(stop, have, total) } } }) { result ->
            val cause = if (result in FAILED_ENDS) listOfNotNull(result, source?.pictures?.problem).joinToString(", ") else null
            DraftPrefs.saveDownloadProblem(ctx.applicationContext, DraftPrefs.Download.PICTURES, cause)
            if (running === stop) leave(result)
        }
    }

    @MainThread
    fun stop() {
        val stop = running ?: return
        stop.request()
        leave(DownloadEnd.STOPPED)
        stock = source?.pictures?.stock ?: stock
        changed()
    }

    @MainThread
    fun delete(ctx: Context) {
        if (running != null || checking || OverlayService.running) return
        DraftPrefs.forbidPictures(ctx)
        stock = null
        end = null
        changed()
        inWorker(ctx, { it.pictures.delete() }) { DraftHeroPictures.forget() }
    }

    @WorkerThread
    fun stockNow(ctx: Context): HeroPictureStock = source(ctx).pictures.let { it.stock ?: it.check() }

    @WorkerThread
    fun list(ctx: Context): HeroPictureList = source(ctx).list

    @WorkerThread
    fun read(ctx: Context, name: String): ByteArray? = folder(ctx).read(name)

    fun templates(ctx: Context): File = File(root(ctx), TEMPLATES)

    private fun showProgress(stop: DownloadStop, have: Int, total: Int) {
        if (running !== stop) return
        progress = PictureProgress(have, total)
        changed()
    }

    private fun leave(result: DownloadEnd) {
        running = null
        progress = null
        end = result
    }

    private fun <T> inWorker(ctx: Context, work: (Source) -> T, then: (T) -> Unit) {
        val app = ctx.applicationContext
        worker.execute {
            val from = source(app)
            val result = work(from)
            val retryInMs = from.pictures.retryInMs()
            main.post {
                then(result)
                stock = from.pictures.stock
                waitUntil = SystemClock.elapsedRealtime() + retryInMs
                main.removeCallbacks(waitIsOver)
                if (retryInMs > 0) main.postDelayed(waitIsOver, retryInMs)
                changed()
            }
        }
    }

    @MainThread
    fun changed() = listeners.forEach { it() }

    private fun root(ctx: Context) = File(ctx.filesDir, FOLDER)

    private fun folder(ctx: Context) = DiskHeroPictureFolder(root(ctx))

    private fun source(ctx: Context): Source = source ?: synchronized(this) {
        source ?: makeSource(ctx.applicationContext).also { source = it }
    }

    private fun makeSource(app: Context): Source {
        val list = checkNotNull(DraftData.pictures(app)) { "this build has no list of hero pictures" }
        val sleeper = object : Sleeper {
            override fun sleep(ms: Long) = Thread.sleep(ms)
        }
        return Source(list, HeroPictures(list, folder(app), HttpHeroPictureTransport(), MonotonicClock, sleeper, ::decodes))
    }

    private fun decodes(bytes: ByteArray): Boolean = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.also { it.recycle() } != null
}
