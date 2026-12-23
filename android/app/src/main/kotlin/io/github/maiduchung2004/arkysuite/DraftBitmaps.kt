package io.github.maiduchung2004.arkysuite

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.annotation.WorkerThread
import io.github.maiduchung2004.arkysuite.core.draft.DraftAssets
import io.github.maiduchung2004.arkysuite.core.draft.HeroElement
import io.github.maiduchung2004.arkysuite.core.draft.HeroPixels
import io.github.maiduchung2004.arkysuite.core.draft.HeroRole
import io.github.maiduchung2004.arkysuite.core.image.Img
import java.nio.ByteBuffer

object DraftBitmaps {
    @WorkerThread
    fun icons(): Map<String, Bitmap> = (HeroElement.entries.map { it.key } + HeroRole.entries.map { it.key }).mapNotNull { key ->
        DraftAssets.icon(key)?.let { BitmapFactory.decodeByteArray(it, 0, it.size) }?.let { key to it }
    }.toMap()

    @WorkerThread
    fun forTemplates(png: ByteArray): Img? {
        val asInTheFile = BitmapFactory.Options().apply {
            inPremultiplied = false
            inScaled = false
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        val bitmap = BitmapFactory.decodeByteArray(png, 0, png.size, asInTheFile) ?: return null
        try {
            if (bitmap.config != Bitmap.Config.ARGB_8888) return null
            val rgba = ByteArray(bitmap.rowBytes * bitmap.height)
            bitmap.copyPixelsToBuffer(ByteBuffer.wrap(rgba))
            return HeroPixels.bgraFromRgba(rgba, bitmap.width, bitmap.height, bitmap.rowBytes)
        } finally {
            bitmap.recycle()
        }
    }
}
