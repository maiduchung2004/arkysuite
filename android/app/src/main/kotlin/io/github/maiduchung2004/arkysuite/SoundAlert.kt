package io.github.maiduchung2004.arkysuite

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.ToneGenerator
import android.os.Handler
import android.os.Looper

object SoundAlert {
    private val main = Handler(Looper.getMainLooper())

    private val playing = mutableSetOf<MediaPlayer>()

    private val attrs: AudioAttributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
        .build()

    fun play(ctx: Context, isError: Boolean) = play(ctx, if (isError) R.raw.error else R.raw.done) { tone(isError) }

    fun play(ctx: Context, sound: Int, instead: () -> Unit = {}) {
        val app = ctx.applicationContext
        val mp = runCatching {
            val session = app.getSystemService(AudioManager::class.java).generateAudioSessionId()
            MediaPlayer.create(app, sound, attrs, session)
        }.getOrNull()
        if (mp == null) { instead(); return }
        playing.add(mp)
        mp.setOnCompletionListener { release(it) }
        mp.setOnErrorListener { p, _, _ -> release(p); true }
        runCatching { mp.start() }.onFailure { release(mp); instead() }
    }

    private fun release(mp: MediaPlayer) {
        playing.remove(mp)
        runCatching { mp.release() }
    }

    private fun tone(isError: Boolean) {
        runCatching {
            val tg = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 75)
            val tone = if (isError) ToneGenerator.TONE_PROP_NACK else ToneGenerator.TONE_PROP_ACK
            val dur = if (isError) 280 else 180
            tg.startTone(tone, dur)
            main.postDelayed({ runCatching { tg.release() } }, dur + 120L)
        }
    }
}
