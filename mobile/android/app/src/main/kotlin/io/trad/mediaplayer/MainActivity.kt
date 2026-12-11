package io.trad.mediaplayer

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.Surface
import androidx.annotation.OptIn
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.DefaultAudioSink
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import io.flutter.view.TextureRegistry
import java.util.concurrent.Executors
import kotlin.math.pow

@OptIn(UnstableApi::class)
class MainActivity : FlutterActivity() {

    private val mainHandler = Handler(Looper.getMainLooper())
    private val bgExecutor = Executors.newSingleThreadExecutor()

    private var exoPlayer: ExoPlayer? = null
    private lateinit var dspProcessor: TradDspAudioProcessor
    private var textureEntry: TextureRegistry.SurfaceTextureEntry? = null
    private var videoSurface: Surface? = null

    private var eventsSink: EventChannel.EventSink? = null
    private var spectrumSink: EventChannel.EventSink? = null
    private var pendingPermResult: MethodChannel.Result? = null

    private var currentSpeed = 1.0f
    private var currentSemitones = 0.0f
    private var positionTickerActive = false

    private val positionTicker = object : Runnable {
        override fun run() {
            val p = exoPlayer
            if (p != null && positionTickerActive) {
                emitEvent(
                    mapOf(
                        "type" to "position",
                        "positionMs" to p.currentPosition.coerceAtLeast(0L),
                        "durationMs" to p.duration.coerceAtLeast(0L),
                        "isPlaying" to p.isPlaying
                    )
                )
                mainHandler.postDelayed(this, 120L)
            }
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        dspProcessor = TradDspAudioProcessor { bands ->
            val sink = spectrumSink ?: return@TradDspAudioProcessor
            val list = bands.toList()
            mainHandler.post {
                try {
                    sink.success(list)
                } catch (_: Exception) {
                }
            }
        }

        initPlayer(flutterEngine)

        EventChannel(flutterEngine.dartExecutor.binaryMessenger, "io.trad.mediaplayer/events")
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    eventsSink = events
                    startTicker()
                }

                override fun onCancel(arguments: Any?) {
                    eventsSink = null
                    stopTicker()
                }
            })

        EventChannel(flutterEngine.dartExecutor.binaryMessenger, "io.trad.mediaplayer/spectrum")
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    spectrumSink = events
                }

                override fun onCancel(arguments: Any?) {
                    spectrumSink = null
                }
            })

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "io.trad.mediaplayer/engine")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "requestPermissions" -> handlePermissions(result)
                    "scanMedia" -> {
                        bgExecutor.execute {
                            val data = TradMediaScanner.scanDeviceMedia(applicationContext)
                            mainHandler.post { result.success(data) }
                        }
                    }
                    "getVideoTextureId" -> {
                        result.success(textureEntry?.id() ?: -1L)
                    }
                    "loadAndPlay" -> {
                        val uriStr = call.argument<String>("uri") ?: ""
                        val autoPlay = call.argument<Boolean>("autoPlay") ?: true
                        loadMedia(uriStr, autoPlay)
                        result.success(true)
                    }
                    "play" -> {
                        exoPlayer?.play()
                        result.success(true)
                    }
                    "pause" -> {
                        exoPlayer?.pause()
                        result.success(true)
                    }
                    "stop" -> {
                        exoPlayer?.stop()
                        result.success(true)
                    }
                    "seekTo" -> {
                        val ms = (call.argument<Number>("positionMs")?.toLong() ?: 0L).coerceAtLeast(0L)
                        exoPlayer?.seekTo(ms)
                        result.success(true)
                    }
                    "setVolume" -> {
                        val v = (call.argument<Number>("volume")?.toFloat() ?: 1.0f).coerceIn(0f, 1f)
                        exoPlayer?.volume = v
                        result.success(true)
                    }
                    "setSleepFade" -> {
                        val mult = (call.argument<Number>("multiplier")?.toFloat() ?: 1.0f).coerceIn(0f, 1f)
                        dspProcessor.sleepFadeMultiplier = mult
                        result.success(true)
                    }
                    "updateDsp" -> {
                        @Suppress("UNCHECKED_CAST")
                        val map = call.arguments as? Map<String, Any?> ?: emptyMap()
                        dspProcessor.updateDspState(map)
                        val speedEn = (map["speed_enabled"] as? Boolean) ?: false
                        val speedVal = (map["speed"] as? Number)?.toFloat() ?: 1.0f
                        val pitchEn = (map["tone_enabled"] as? Boolean) ?: false
                        val semi = (map["tone_semitones"] as? Number)?.toFloat() ?: 0.0f
                        currentSpeed = if (speedEn) speedVal.coerceIn(0.5f, 2.0f) else 1.0f
                        currentSemitones = if (pitchEn) semi.coerceIn(-12f, 12f) else 0.0f
                        val pitchMult = 2.0.pow(currentSemitones / 12.0).toFloat()
                        exoPlayer?.playbackParameters = PlaybackParameters(currentSpeed, pitchMult)
                        result.success(true)
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun initPlayer(flutterEngine: FlutterEngine) {
        val renderersFactory = object : DefaultRenderersFactory(applicationContext) {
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

        val player = ExoPlayer.Builder(applicationContext, renderersFactory).build()
        val attrs = AudioAttributes.Builder()
            .setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
            .build()
        player.setAudioAttributes(attrs, true)
        player.setHandleAudioBecomingNoisy(true)

        val entry = flutterEngine.renderer.createSurfaceTexture()
        textureEntry = entry
        val surface = Surface(entry.surfaceTexture())
        videoSurface = surface
        player.setVideoSurface(surface)

        player.addListener(object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_ENDED) {
                    emitEvent(mapOf("type" to "eos"))
                } else if (playbackState == Player.STATE_READY) {
                    emitEvent(
                        mapOf(
                            "type" to "ready",
                            "durationMs" to player.duration.coerceAtLeast(0L)
                        )
                    )
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                emitEvent(mapOf("type" to "state", "isPlaying" to isPlaying))
            }

            override fun onVideoSizeChanged(videoSize: VideoSize) {
                if (videoSize.width > 0 && videoSize.height > 0) {
                    entry.surfaceTexture().setDefaultBufferSize(videoSize.width, videoSize.height)
                    emitEvent(
                        mapOf(
                            "type" to "videoSize",
                            "width" to videoSize.width,
                            "height" to videoSize.height
                        )
                    )
                }
            }

            override fun onPlayerError(error: PlaybackException) {
                emitEvent(mapOf("type" to "error", "message" to (error.message ?: "Playback error")))
            }
        })

        exoPlayer = player
    }

    private fun loadMedia(uriStr: String, autoPlay: Boolean) {
        val player = exoPlayer ?: return
        val uri = if (uriStr.startsWith("content://") || uriStr.startsWith("http://") || uriStr.startsWith("https://") || uriStr.startsWith("file://")) {
            Uri.parse(uriStr)
        } else {
            Uri.parse("file://$uriStr")
        }
        player.setMediaItem(MediaItem.fromUri(uri))
        player.prepare()
        player.playWhenReady = autoPlay
    }

    private fun handlePermissions(result: MethodChannel.Result) {
        val needed = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            arrayOf(Manifest.permission.READ_MEDIA_AUDIO, Manifest.permission.READ_MEDIA_VIDEO)
        } else {
            arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
        }
        val missing = needed.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isEmpty()) {
            result.success(true)
        } else {
            pendingPermResult = result
            ActivityCompat.requestPermissions(this, missing.toTypedArray(), 9001)
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 9001) {
            val granted = grantResults.isNotEmpty() && grantResults.any { it == PackageManager.PERMISSION_GRANTED }
            pendingPermResult?.success(granted)
            pendingPermResult = null
        }
    }

    private fun emitEvent(payload: Map<String, Any?>) {
        val sink = eventsSink ?: return
        mainHandler.post {
            try {
                sink.success(payload)
            } catch (_: Exception) {
            }
        }
    }

    private fun startTicker() {
        if (!positionTickerActive) {
            positionTickerActive = true
            mainHandler.post(positionTicker)
        }
    }

    private fun stopTicker() {
        positionTickerActive = false
        mainHandler.removeCallbacks(positionTicker)
    }

    override fun onDestroy() {
        stopTicker()
        exoPlayer?.release()
        exoPlayer = null
        videoSurface?.release()
        videoSurface = null
        textureEntry?.release()
        textureEntry = null
        bgExecutor.shutdownNow()
        super.onDestroy()
    }
}
