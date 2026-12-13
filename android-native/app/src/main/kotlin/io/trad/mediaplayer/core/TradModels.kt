package io.trad.mediaplayer.core

import java.io.File
import kotlin.math.PI
import kotlin.math.sin
import kotlin.random.Random

enum class RepeatMode { OFF, ALL, ONE }

data class TradMediaItem(
    val id: String,
    val uri: String,
    val path: String,
    val folder: String,
    val mediaType: String, // "audio" | "video"
    val title: String,
    val artist: String,
    val album: String,
    val durationMs: Long,
    val mimeType: String = "",
    val sizeBytes: Long = 0L,
    val dateAdded: Long = 0L,
    val year: String = "",
    val coverPath: String? = null,
    val width: Int = 0,
    val height: Int = 0
) {
    val isVideo: Boolean get() = mediaType == "video"
    val isAudio: Boolean get() = mediaType == "audio"
    val folderName: String get() = File(folder).name.ifBlank { if (isVideo) "Videos" else "Music" }
    val formatBadge: String
        get() {
            if (isVideo) {
                return when {
                    height >= 2160 -> "4K • ${width}x$height"
                    height >= 1080 -> "1080p HD"
                    height >= 720 -> "720p HD"
                    else -> "VIDEO"
                }
            }
            val lower = (path.ifEmpty { mimeType }).lowercase()
            return when {
                "flac" in lower -> "FLAC • HI-RES"
                "wav" in lower -> "WAV • LOSSLESS"
                "opus" in lower -> "OPUS • HQ"
                "m4a" in lower || "aac" in lower -> "AAC • HQ"
                "ogg" in lower -> "OGG"
                else -> "MP3 • AUDIO"
            }
        }
}

data class TradPlaylist(
    val id: String,
    val name: String,
    val itemIds: List<String>
)

data class LyricLine(
    val timeSec: Double?,
    val text: String
)

data class LyricsResult(
    val lines: List<LyricLine>,
    val rawText: String,
    val source: String,
    val isSynced: Boolean
)

data class ReverbPreset(
    val name: String,
    val room: Float,
    val damping: Float,
    val level: Float
)

object TradConstants {
    val eq12Labels = listOf("31", "62", "125", "250", "500", "1K", "2K", "4K", "6K", "8K", "14K", "20K")
    val eq20Labels = listOf(
        "31", "45", "63", "90", "125", "180", "250", "350", "500", "700",
        "1K", "1.4K", "2K", "2.8K", "4K", "5.6K", "8K", "11K", "16K", "20K"
    )

    val eqPresets12: LinkedHashMap<String, List<Double>> = linkedMapOf(
        "Flat" to listOf(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        "Stellio Signature" to listOf(4.5, 3.8, 2.2, 0.8, -0.5, 0.5, 1.8, 3.0, 3.6, 4.2, 3.5, 2.8),
        "Rock" to listOf(5.0, 4.2, 2.8, 0.5, -1.5, -0.8, 1.5, 3.5, 4.2, 4.8, 4.0, 3.0),
        "Bass Boost" to listOf(8.5, 7.2, 5.2, 2.8, 0.5, 0.0, 0.0, 0.5, 1.0, 1.2, 1.0, 0.5),
        "Sub Bass Extreme" to listOf(10.0, 8.5, 6.0, 2.5, -0.5, -0.5, 0.5, 1.2, 2.0, 2.2, 1.5, 1.0),
        "Pop" to listOf(-1.0, 1.5, 3.5, 4.0, 2.5, 0.5, -0.5, 0.5, 1.8, 2.5, 2.0, 1.5),
        "Jazz" to listOf(3.0, 2.2, 1.2, 2.0, -1.2, -1.2, 0.5, 1.8, 2.5, 3.2, 3.0, 2.5),
        "Classical" to listOf(3.8, 3.0, 2.0, 1.0, -0.5, -0.5, 0.5, 1.8, 2.8, 3.6, 4.0, 3.2),
        "Electronic / EDM" to listOf(6.5, 5.5, 3.0, 0.0, -1.8, 0.5, 2.2, 3.8, 4.5, 5.0, 4.2, 3.5),
        "Hip-Hop / Rap" to listOf(7.0, 6.2, 3.8, 1.2, -1.0, -0.5, 1.2, 2.2, 3.0, 3.5, 2.8, 2.0),
        "R&B / Soul" to listOf(5.5, 4.5, 2.5, 0.5, -1.0, 0.8, 2.0, 2.8, 3.2, 3.5, 2.5, 1.8),
        "Acoustic" to listOf(2.5, 1.8, 1.0, 0.5, 1.5, 1.8, 2.5, 3.0, 2.8, 2.2, 1.5, 1.0),
        "Vocal Booster" to listOf(-2.0, -1.5, -0.5, 1.5, 3.8, 4.8, 4.5, 3.2, 1.5, 0.5, 0.0, -0.5),
        "Metal" to listOf(5.5, 4.5, 1.5, -1.5, -2.5, 0.5, 3.2, 4.5, 4.8, 4.2, 3.0, 2.0),
        "Treble Sparkle" to listOf(0.0, 0.0, 0.0, 0.0, 0.5, 1.0, 2.5, 4.5, 6.0, 7.2, 7.5, 6.5),
        "Lounge / Chill" to listOf(3.2, 2.5, 1.5, 0.0, -0.8, 0.2, 1.5, 2.2, 1.8, 1.2, 0.5, 0.0),
        "Headphones Hi-Fi" to listOf(3.5, 2.5, 1.0, -0.5, 0.0, 0.8, 1.8, 2.5, 3.2, 3.8, 3.2, 2.5),
        "Studio Reference" to listOf(0.5, 0.3, 0.0, 0.0, 0.0, 0.0, 0.2, 0.5, 0.5, 0.4, 0.3, 0.2)
    )

    val reverbPresets = listOf(
        ReverbPreset("Small Room", 0.25f, 0.65f, 0.18f),
        ReverbPreset("Medium Room", 0.42f, 0.52f, 0.24f),
        ReverbPreset("Large Room", 0.58f, 0.44f, 0.28f),
        ReverbPreset("Medium Hall", 0.68f, 0.38f, 0.32f),
        ReverbPreset("Large Hall", 0.80f, 0.30f, 0.36f),
        ReverbPreset("Plate", 0.72f, 0.22f, 0.30f),
        ReverbPreset("Cathedral", 0.92f, 0.18f, 0.45f)
    )

    fun defaultDspState(): Map<String, Any> = mapOf(
        "eq_enabled" to true,
        "eq_mode" to "12",
        "eq_preset" to "Flat",
        "eq_bands_12" to List(12) { 0.0 },
        "eq_bands_20" to List(20) { 0.0 },
        "volume_amp_enabled" to false,
        "volume_amp" to 0.0,
        "z_bass_enabled" to false,
        "z_bass" to 35.0,
        "z_mids_enabled" to false,
        "z_mids" to 0.0,
        "z_treble_enabled" to false,
        "z_treble" to 25.0,
        "reverb_enabled" to false,
        "reverb_preset" to "Medium Hall",
        "reverb_room" to 0.68,
        "reverb_damping" to 0.38,
        "reverb_level" to 0.30,
        "echo_enabled" to false,
        "echo_delay" to 0.28,
        "echo_feedback" to 0.35,
        "echo_mix" to 0.24,
        "balance_enabled" to false,
        "balance" to 0.0,
        "stereo_width" to 1.0,
        "speed_enabled" to false,
        "speed" to 1.0,
        "tone_enabled" to false,
        "tone_semitones" to 0.0,
        "compression_enabled" to false,
        "comp_threshold" to -16.0,
        "comp_ratio" to 3.0,
        "agc_enabled" to false,
        "agc_target" to 0.32,
        "autowah_enabled" to false,
        "autowah_depth" to 0.55,
        "flanger_enabled" to false,
        "flanger_rate" to 0.45,
        "flanger_depth" to 0.50,
        "limiter_enabled" to true
    )

    fun formatDurationMs(ms: Long): String {
        val totalSec = (ms / 1000L).coerceIn(0L, 864000L)
        val hours = totalSec / 3600L
        val mins = (totalSec % 3600L) / 60L
        val secs = totalSec % 60L
        return if (hours > 0) {
            "%d:%02d:%02d".format(hours, mins, secs)
        } else {
            "%d:%02d".format(mins, secs)
        }
    }

    fun generateWaveform(seed: String): List<Float> {
        val rng = Random(seed.hashCode())
        return List(80) { i ->
            val env = sin((i / 79.0) * PI).toFloat().coerceIn(0.25f, 1.0f)
            (0.22f + 0.78f * rng.nextFloat() * env).coerceIn(0.14f, 1.0f)
        }
    }
}
