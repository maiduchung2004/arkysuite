package io.github.maiduchung2004.arkysuite

import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Handler
import android.os.Looper

/** Short system tone when a run finishes or fails (mirrors PC sound alert without bundling audio assets). */
object SoundAlert {
    private val main = Handler(Looper.getMainLooper())

    fun play(isError: Boolean) {
        runCatching {
            val tg = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 75)
            val tone = if (isError) ToneGenerator.TONE_PROP_NACK else ToneGenerator.TONE_PROP_ACK
            val dur = if (isError) 280 else 180
            tg.startTone(tone, dur)
            main.postDelayed({ runCatching { tg.release() } }, dur + 120L)
        }
    }
}
