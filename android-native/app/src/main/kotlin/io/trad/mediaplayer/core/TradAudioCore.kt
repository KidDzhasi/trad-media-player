package io.trad.mediaplayer.core

import android.content.Context
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.DefaultAudioSink
import io.trad.mediaplayer.TradDspAudioProcessor

/**
 * Process-wide singleton audio engine shared between TradPlaybackService (foreground background service)
 * and TradPlayerViewModel so Hi-Fi DSP playback continues seamlessly with screen locked or app minimized.
 */
@OptIn(UnstableApi::class)
object TradAudioCore {
    @Volatile
    var spectrumListener: ((DoubleArray) -> Unit)? = null

    val dspProcessor: TradDspAudioProcessor = TradDspAudioProcessor { bands ->
        spectrumListener?.invoke(bands)
    }

    @Volatile
    private var playerInstance: ExoPlayer? = null

    @Synchronized
    fun getPlayer(context: Context): ExoPlayer {
        playerInstance?.let { return it }
        val appCtx = context.applicationContext
        val renderersFactory = object : DefaultRenderersFactory(appCtx) {
            override fun buildAudioSink(
                context: Context,
                enableFloatOutput: Boolean,
                enableAudioTrackPlaybackParams: Boolean
            ): AudioSink {
                return DefaultAudioSink.Builder(context)
                    .setAudioProcessors(arrayOf(dspProcessor))
                    .build()
            }
        }.setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_PREFER)

        val player = ExoPlayer.Builder(appCtx, renderersFactory).build().apply {
            val attrs = AudioAttributes.Builder()
                .setUsage(C.USAGE_MEDIA)
                .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
                .build()
            setAudioAttributes(attrs, true)
            setHandleAudioBecomingNoisy(true)
            setWakeMode(C.WAKE_MODE_LOCAL)
        }
        playerInstance = player
        return player
    }

    @Synchronized
    fun releasePlayer() {
        playerInstance?.release()
        playerInstance = null
    }
}
