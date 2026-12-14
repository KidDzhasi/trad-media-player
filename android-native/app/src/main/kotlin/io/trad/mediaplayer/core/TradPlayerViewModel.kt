package io.trad.mediaplayer.core

import android.app.Application
import android.content.ComponentName
import android.content.Context
import android.net.Uri
import androidx.annotation.OptIn
import androidx.compose.ui.graphics.Color
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.ListenableFuture
import io.trad.mediaplayer.TradDspAudioProcessor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.round

data class TradUiState(
    val audioItems: List<TradMediaItem> = emptyList(),
    val videoItems: List<TradMediaItem> = emptyList(),
    val favoriteIds: Set<String> = emptySet(),
    val playlists: List<TradPlaylist> = emptyList(),
    val isScanning: Boolean = false,
    val permissionGranted: Boolean = false,

    val queue: List<TradMediaItem> = emptyList(),
    val queueIndex: Int = -1,
    val currentItem: TradMediaItem? = null,
    val isPlaying: Boolean = false,
    val positionMs: Long = 0L,
    val durationMs: Long = 0L,
    val shuffleEnabled: Boolean = false,
    val repeatMode: RepeatMode = RepeatMode.ALL,
    val abLoopA: Float? = null,
    val abLoopB: Float? = null,

    val waveformPeaks: List<Float> = TradConstants.generateWaveform("default"),
    val spectrumDb: List<Double> = List(48) { -80.0 },

    val lyrics: LyricsResult? = null,
    val lyricsLoading: Boolean = false,
    val lyricsOffsetSec: Double = 0.0,

    val dsp: Map<String, Any> = TradConstants.defaultDspState(),
    val themeId: String = "chameleon_dark",
    val chameleonEnabled: Boolean = true,
    val autoDayNight: Boolean = false,
    val autoScanOnLaunch: Boolean = true,
    val showVisualizer: Boolean = true,
    val showHiresBadge: Boolean = true,
    val coverColors: Pair<Color, Color>? = null,

    val sleepRemainingSec: Int? = null,
    val sleepEndOfTrack: Boolean = false,
    val statusBanner: String? = null
) {
    val palette: ResolvedTradPalette
        get() {
            val activeId = TradThemes.resolveActiveId(themeId, autoDayNight)
            return TradThemes.buildPalette(activeId, coverColors, chameleonEnabled)
        }

    val progressFraction: Float
        get() {
            val dur = if (durationMs > 0L) durationMs else (currentItem?.durationMs ?: 0L)
            if (dur <= 0L) return 0f
            return (positionMs.toFloat() / dur.toFloat()).coerceIn(0f, 1f)
        }

    val activeLyricIndex: Int
        get() {
            val lines = lyrics?.lines ?: return -1
            return TradLyricsService.activeIndex(lines, positionMs / 1000.0, lyricsOffsetSec)
        }
}

@OptIn(UnstableApi::class)
class TradPlayerViewModel(app: Application) : AndroidViewModel(app) {

    private val prefs = app.getSharedPreferences("trad_player_prefs", Context.MODE_PRIVATE)
    private val _state = MutableStateFlow(TradUiState())
    val state: StateFlow<TradUiState> = _state.asStateFlow()

    private val savedOffsets = HashMap<String, Double>()
    private var sleepEndMs: Long? = null
    private var sleepJob: Job? = null
    private var statusJob: Job? = null
    private var controllerFuture: ListenableFuture<MediaController>? = null

    val dspProcessor: TradDspAudioProcessor = TradAudioCore.dspProcessor
    val exoPlayer: ExoPlayer = TradAudioCore.getPlayer(app)

    private val playerListener = object : Player.Listener {
        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            if (_state.value.sleepEndOfTrack && reason == Player.MEDIA_ITEM_TRANSITION_REASON_AUTO) {
                cancelSleepTimer()
                exoPlayer.pause()
                showStatus("Sleep timer: paused at end of track")
                return
            }
            val idx = exoPlayer.currentMediaItemIndex
            val q = _state.value.queue
            if (idx in q.indices) {
                syncCurrentItemMetadata(q[idx], idx)
            }
        }

        override fun onPlaybackStateChanged(playbackState: Int) {
            if (playbackState == Player.STATE_ENDED) {
                if (_state.value.sleepEndOfTrack) {
                    cancelSleepTimer()
                    showStatus("Sleep timer: paused at end of track")
                }
                _state.update { it.copy(isPlaying = false) }
            } else if (playbackState == Player.STATE_READY) {
                val d = exoPlayer.duration.coerceAtLeast(0L)
                if (d > 0L) _state.update { it.copy(durationMs = d) }
            }
        }

        override fun onIsPlayingChanged(isPlaying: Boolean) {
            _state.update { it.copy(isPlaying = isPlaying) }
        }

        override fun onPlayerError(error: PlaybackException) {
            showStatus("Playback error: ${error.message ?: "Unsupported format"}")
        }
    }

    init {
        TradAudioCore.spectrumListener = { bands ->
            val s = _state.value
            if (s.showVisualizer && s.isPlaying) {
                _state.update { it.copy(spectrumDb = bands.toList()) }
            }
        }

        // Bind to TradPlaybackService so Android keeps playback alive in background & shows lockscreen controls!
        try {
            val token = SessionToken(app, ComponentName(app, TradPlaybackService::class.java))
            controllerFuture = MediaController.Builder(app, token).buildAsync()
        } catch (_: Exception) {
        }

        exoPlayer.addListener(playerListener)
        exoPlayer.repeatMode = Player.REPEAT_MODE_ALL

        loadSavedSettings()
        pushDspToNative(_state.value.dsp)

        // Position ticker (120 ms)
        viewModelScope.launch {
            while (true) {
                delay(120L)
                val p = exoPlayer
                if (p.isPlaying) {
                    val pos = p.currentPosition.coerceAtLeast(0L)
                    val dur = p.duration.coerceAtLeast(0L)
                    _state.update {
                        it.copy(
                            positionMs = pos,
                            durationMs = if (dur > 0L) dur else it.durationMs,
                            isPlaying = true
                        )
                    }
                    checkAbLoop()
                }
            }
        }
    }

    private fun loadSavedSettings() {
        val themeId = prefs.getString("theme_id", "chameleon_dark") ?: "chameleon_dark"
        val chameleon = prefs.getBoolean("chameleon_enabled", true)
        val autoDn = prefs.getBoolean("auto_day_night", false)
        val autoScan = prefs.getBoolean("auto_scan_on_launch", true)
        val showVis = prefs.getBoolean("show_visualizer", true)
        val showHi = prefs.getBoolean("show_hires_badge", true)
        val favs = prefs.getStringSet("favorites", emptySet())?.toSet() ?: emptySet()

        val playlists = mutableListOf<TradPlaylist>()
        try {
            val arr = JSONArray(prefs.getString("playlists_json", "[]") ?: "[]")
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val idsArr = o.optJSONArray("itemIds")
                val ids = mutableListOf<String>()
                if (idsArr != null) {
                    for (j in 0 until idsArr.length()) ids.add(idsArr.optString(j))
                }
                playlists.add(TradPlaylist(o.optString("id"), o.optString("name"), ids))
            }
        } catch (_: Exception) {}

        val dsp = TradConstants.defaultDspState().toMutableMap()
        try {
            val obj = JSONObject(prefs.getString("dsp_json", "{}") ?: "{}")
            val keys = obj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                val v = obj.get(k)
                if (v is JSONArray) {
                    dsp[k] = List(v.length()) { idx -> v.optDouble(idx, 0.0) }
                } else {
                    dsp[k] = v
                }
            }
        } catch (_: Exception) {}

        try {
            val offObj = JSONObject(prefs.getString("lyrics_offsets_json", "{}") ?: "{}")
            val keys = offObj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                savedOffsets[k] = offObj.optDouble(k, 0.0)
            }
        } catch (_: Exception) {}

        _state.update {
            it.copy(
                themeId = themeId,
                chameleonEnabled = chameleon,
                autoDayNight = autoDn,
                autoScanOnLaunch = autoScan,
                showVisualizer = showVis,
                showHiresBadge = showHi,
                favoriteIds = favs,
                playlists = playlists,
                dsp = dsp
            )
        }
    }

    private fun saveSettings() {
        val s = _state.value
        val plArr = JSONArray()
        for (pl in s.playlists) {
            plArr.put(JSONObject().apply {
                put("id", pl.id)
                put("name", pl.name)
                put("itemIds", JSONArray(pl.itemIds))
            })
        }
        val dspObj = JSONObject()
        for ((k, v) in s.dsp) {
            if (v is List<*>) dspObj.put(k, JSONArray(v)) else dspObj.put(k, v)
        }
        val offObj = JSONObject()
        for ((k, v) in savedOffsets) offObj.put(k, v)

        prefs.edit()
            .putString("theme_id", s.themeId)
            .putBoolean("chameleon_enabled", s.chameleonEnabled)
            .putBoolean("auto_day_night", s.autoDayNight)
            .putBoolean("auto_scan_on_launch", s.autoScanOnLaunch)
            .putBoolean("show_visualizer", s.showVisualizer)
            .putBoolean("show_hires_badge", s.showHiresBadge)
            .putStringSet("favorites", s.favoriteIds)
            .putString("playlists_json", plArr.toString())
            .putString("dsp_json", dspObj.toString())
            .putString("lyrics_offsets_json", offObj.toString())
            .apply()
    }

    fun onPermissionsResult(granted: Boolean) {
        _state.update { it.copy(permissionGranted = granted) }
        if (granted) {
            scanDeviceMedia()
        } else {
            showStatus("Grant media access to scan Music & Videos on your phone")
        }
    }

    fun scanDeviceMedia() {
        if (_state.value.isScanning) return
        _state.update { it.copy(isScanning = true) }
        viewModelScope.launch(Dispatchers.IO) {
            val (audios, videos) = TradMediaScanner.scanAll(getApplication())
            withContext(Dispatchers.Main) {
                _state.update {
                    it.copy(
                        audioItems = audios,
                        videoItems = videos,
                        isScanning = false,
                        permissionGranted = true
                    )
                }
                showStatus("Indexed ${audios.size} songs & ${videos.size} videos")
            }
        }
    }

    private fun toExoMediaItem(item: TradMediaItem): MediaItem {
        val uri = if (item.uri.isNotBlank()) Uri.parse(item.uri) else Uri.parse("file://${item.path}")
        val metaBuilder = MediaMetadata.Builder()
            .setTitle(item.title)
            .setArtist(item.artist)
            .setAlbumTitle(item.album)
        if (!item.coverPath.isNullOrBlank()) {
            val f = File(item.coverPath)
            if (f.exists()) {
                try {
                    metaBuilder.setArtworkData(f.readBytes(), MediaMetadata.PICTURE_TYPE_FRONT_COVER)
                } catch (_: Exception) {
                    metaBuilder.setArtworkUri(Uri.fromFile(f))
                }
            }
        }
        return MediaItem.Builder()
            .setMediaId(item.id)
            .setUri(uri)
            .setMediaMetadata(metaBuilder.build())
            .build()
    }

    fun playQueue(items: List<TradMediaItem>, index: Int) {
        if (items.isEmpty()) return
        val safeIdx = index.coerceIn(0, items.lastIndex)
        _state.update { it.copy(queue = items, queueIndex = safeIdx) }
        syncCurrentItemMetadata(items[safeIdx], safeIdx)

        // Load full queue into ExoPlayer so lockscreen & Bluetooth Next/Prev work even in background!
        val mediaItems = items.map(::toExoMediaItem)
        exoPlayer.setMediaItems(mediaItems, safeIdx, 0L)
        exoPlayer.prepare()
        exoPlayer.playWhenReady = true
    }

    fun playExternalUri(uri: Uri, title: String? = null, isVideo: Boolean = false) {
        val item = TradMediaItem(
            id = "ext_${uri.toString().hashCode()}",
            uri = uri.toString(),
            path = "",
            folder = "External",
            mediaType = if (isVideo) "video" else "audio",
            title = title?.takeIf { it.isNotBlank() } ?: uri.lastPathSegment ?: "Media Stream",
            artist = "Trad Media Player",
            album = "Stream",
            durationMs = 0L
        )
        playQueue(listOf(item), 0)
    }

    private fun syncCurrentItemMetadata(item: TradMediaItem, idx: Int) {
        _state.update {
            it.copy(
                queueIndex = idx,
                currentItem = item,
                positionMs = 0L,
                durationMs = item.durationMs,
                abLoopA = null,
                abLoopB = null,
                waveformPeaks = TradConstants.generateWaveform("${item.id}_${item.title}"),
                lyrics = null,
                lyricsOffsetSec = savedOffsets[item.id] ?: 0.0
            )
        }
        viewModelScope.launch(Dispatchers.IO) {
            val cols = TradThemes.extractCoverColors(item.coverPath)
            withContext(Dispatchers.Main) {
                _state.update { it.copy(coverColors = cols) }
            }
        }
        if (item.isAudio) {
            loadLyricsForCurrent(allowOnline = true, forceOnline = false)
        }
    }

    fun togglePlayPause() {
        val s = _state.value
        if (s.currentItem == null) {
            if (s.audioItems.isNotEmpty()) playQueue(s.audioItems, 0)
            return
        }
        if (exoPlayer.isPlaying) exoPlayer.pause() else exoPlayer.play()
    }

    fun playNext() {
        if (_state.value.queue.isEmpty()) {
            if (_state.value.audioItems.isNotEmpty()) playQueue(_state.value.audioItems, 0)
            return
        }
        if (exoPlayer.hasNextMediaItem()) {
            exoPlayer.seekToNextMediaItem()
            exoPlayer.play()
        } else {
            exoPlayer.seekTo(0, 0L)
            exoPlayer.play()
        }
    }

    fun playPrevious() {
        if (_state.value.queue.isEmpty()) return
        if (exoPlayer.currentPosition > 4000L) {
            seekToMs(0L)
            return
        }
        if (exoPlayer.hasPreviousMediaItem()) {
            exoPlayer.seekToPreviousMediaItem()
            exoPlayer.play()
        } else {
            exoPlayer.seekTo((_state.value.queue.size - 1).coerceAtLeast(0), 0L)
            exoPlayer.play()
        }
    }

    fun seekFraction(frac: Float) {
        val s = _state.value
        val dur = if (s.durationMs > 0L) s.durationMs else (s.currentItem?.durationMs ?: 0L)
        if (dur <= 0L) return
        seekToMs((frac.coerceIn(0f, 1f) * dur).toLong())
    }

    fun seekRelativeMs(deltaMs: Long) {
        val s = _state.value
        val dur = if (s.durationMs > 0L) s.durationMs else (s.currentItem?.durationMs ?: 0L)
        val maxMs = if (dur > 0L) dur else (s.positionMs + 60_000L)
        seekToMs((s.positionMs + deltaMs).coerceIn(0L, maxMs))
    }

    fun seekToMs(ms: Long) {
        val safe = ms.coerceAtLeast(0L)
        exoPlayer.seekTo(safe)
        _state.update { it.copy(positionMs = safe) }
    }

    fun toggleShuffle() {
        val next = !_state.value.shuffleEnabled
        exoPlayer.shuffleModeEnabled = next
        _state.update { it.copy(shuffleEnabled = next) }
    }

    fun cycleRepeatMode() {
        val next = RepeatMode.entries[(_state.value.repeatMode.ordinal + 1) % RepeatMode.entries.size]
        exoPlayer.repeatMode = when (next) {
            RepeatMode.OFF -> Player.REPEAT_MODE_OFF
            RepeatMode.ALL -> Player.REPEAT_MODE_ALL
            RepeatMode.ONE -> Player.REPEAT_MODE_ONE
        }
        _state.update { it.copy(repeatMode = next) }
    }

    fun cycleAbLoop() {
        val s = _state.value
        val f = s.progressFraction
        when {
            s.abLoopA == null -> {
                _state.update { it.copy(abLoopA = f) }
                showStatus("A-B Loop point A set")
            }
            s.abLoopB == null -> {
                if (f > s.abLoopA + 0.01f) {
                    _state.update { it.copy(abLoopB = f) }
                    showStatus("A-B Loop active")
                } else {
                    _state.update { it.copy(abLoopA = f) }
                }
            }
            else -> {
                _state.update { it.copy(abLoopA = null, abLoopB = null) }
                showStatus("A-B Loop cleared")
            }
        }
    }

    private fun checkAbLoop() {
        val s = _state.value
        val a = s.abLoopA ?: return
        val b = s.abLoopB ?: return
        if (s.progressFraction >= b) seekFraction(a)
    }

    // ---- Favorites & Playlists ----
    fun toggleFavorite(id: String) {
        _state.update { s ->
            val next = s.favoriteIds.toMutableSet()
            if (!next.add(id)) next.remove(id)
            s.copy(favoriteIds = next)
        }
        saveSettings()
    }

    fun createPlaylist(name: String) {
        val clean = name.trim()
        if (clean.isEmpty()) return
        val pl = TradPlaylist("pl_${System.currentTimeMillis()}", clean, emptyList())
        _state.update { it.copy(playlists = it.playlists + pl) }
        saveSettings()
    }

    fun addItemToPlaylist(playlistId: String, itemId: String) {
        _state.update { s ->
            val next = s.playlists.map { pl ->
                if (pl.id == playlistId && itemId !in pl.itemIds) pl.copy(itemIds = pl.itemIds + itemId) else pl
            }
            s.copy(playlists = next)
        }
        saveSettings()
    }

    fun deletePlaylist(playlistId: String) {
        _state.update { s -> s.copy(playlists = s.playlists.filterNot { it.id == playlistId }) }
        saveSettings()
    }

    fun itemsForPlaylist(pl: TradPlaylist): List<TradMediaItem> {
        val byId = (_state.value.audioItems + _state.value.videoItems).associateBy { it.id }
        return pl.itemIds.mapNotNull { byId[it] }
    }

    // ---- Synced Lyrics ----
    fun loadLyricsForCurrent(allowOnline: Boolean = true, forceOnline: Boolean = false) {
        val item = _state.value.currentItem ?: return
        _state.update { it.copy(lyricsLoading = true) }
        viewModelScope.launch(Dispatchers.IO) {
            var res = if (!forceOnline) TradLyricsService.loadLocal(item.path) else null
            if (res == null && allowOnline) {
                res = TradLyricsService.findOnline(item.title, item.artist, item.durationMs)
            }
            withContext(Dispatchers.Main) {
                if (_state.value.currentItem?.id == item.id) {
                    _state.update { it.copy(lyrics = res, lyricsLoading = false) }
                }
            }
        }
    }

    fun adjustLyricsOffset(deltaSec: Double) {
        val next = round((_state.value.lyricsOffsetSec + deltaSec) * 10.0) / 10.0
        _state.value.currentItem?.id?.let { savedOffsets[it] = next }
        _state.update { it.copy(lyricsOffsetSec = next) }
        saveSettings()
    }

    fun resetLyricsOffset() {
        _state.value.currentItem?.id?.let { savedOffsets[it] = 0.0 }
        _state.update { it.copy(lyricsOffsetSec = 0.0) }
        saveSettings()
    }

    // ---- Trad 12/20-Band EQ & 14 Sound FX ----
    fun updateDsp(key: String, value: Any) {
        val next = _state.value.dsp.toMutableMap()
        next[key] = value
        _state.update { it.copy(dsp = next) }
        pushDspToNative(next)
        saveSettings()
    }

    fun setEqBand(index: Int, gainDb: Double) {
        val is20 = _state.value.dsp["eq_mode"] == "20"
        val key = if (is20) "eq_bands_20" else "eq_bands_12"
        val cur = ((_state.value.dsp[key] as? List<*>) ?: emptyList<Double>())
            .map { (it as? Number)?.toDouble() ?: 0.0 }
            .toMutableList()
        if (index in cur.indices) {
            cur[index] = gainDb.coerceIn(-12.0, 12.0)
            val next = _state.value.dsp.toMutableMap()
            next[key] = cur
            next["eq_preset"] = "Custom"
            _state.update { it.copy(dsp = next) }
            pushDspToNative(next)
            saveSettings()
        }
    }

    fun applyEqPreset(name: String) {
        val preset12 = TradConstants.eqPresets12[name] ?: return
        val b20 = List(20) { i ->
            val pos = i * (11.0 / 19.0)
            val lo = pos.toInt()
            val hi = min(11, lo + 1)
            val t = pos - lo
            preset12[lo] * (1.0 - t) + preset12[hi] * t
        }
        val next = _state.value.dsp.toMutableMap()
        next["eq_preset"] = name
        next["eq_bands_12"] = preset12
        next["eq_bands_20"] = b20
        _state.update { it.copy(dsp = next) }
        pushDspToNative(next)
        saveSettings()
    }

    fun applyReverbPreset(preset: ReverbPreset) {
        val next = _state.value.dsp.toMutableMap()
        next["reverb_enabled"] = true
        next["reverb_preset"] = preset.name
        next["reverb_room"] = preset.room.toDouble()
        next["reverb_damping"] = preset.damping.toDouble()
        next["reverb_level"] = preset.level.toDouble()
        _state.update { it.copy(dsp = next) }
        pushDspToNative(next)
        saveSettings()
    }

    fun resetAllDsp() {
        val fresh = TradConstants.defaultDspState()
        _state.update { it.copy(dsp = fresh) }
        pushDspToNative(fresh)
        saveSettings()
        showStatus("Audio engine reset to Flat Hi-Fi Reference")
    }

    private fun pushDspToNative(map: Map<String, Any>) {
        dspProcessor.updateDspState(map)
        val speedEn = map["speed_enabled"] as? Boolean ?: false
        val speed = if (speedEn) ((map["speed"] as? Number)?.toFloat() ?: 1f).coerceIn(0.5f, 2f) else 1f
        val pitchEn = map["tone_enabled"] as? Boolean ?: false
        val semi = if (pitchEn) ((map["tone_semitones"] as? Number)?.toFloat() ?: 0f).coerceIn(-12f, 12f) else 0f
        val pitchMult = 2.0.pow(semi / 12.0).toFloat()
        exoPlayer.playbackParameters = PlaybackParameters(speed, pitchMult)
    }

    // ---- Themes & Preferences ----
    fun setTheme(id: String) {
        _state.update { it.copy(themeId = id) }
        saveSettings()
    }

    fun setChameleon(enabled: Boolean) {
        _state.update { it.copy(chameleonEnabled = enabled) }
        saveSettings()
    }

    fun setAutoDayNight(enabled: Boolean) {
        _state.update { it.copy(autoDayNight = enabled) }
        saveSettings()
    }

    fun setAutoScan(enabled: Boolean) {
        _state.update { it.copy(autoScanOnLaunch = enabled) }
        saveSettings()
    }

    fun setShowVisualizer(enabled: Boolean) {
        _state.update { it.copy(showVisualizer = enabled) }
        saveSettings()
    }

    fun setShowHiresBadge(enabled: Boolean) {
        _state.update { it.copy(showHiresBadge = enabled) }
        saveSettings()
    }

    // ---- Sleep Timer (10-second Smooth Fade-Out) ----
    fun startSleepMinutes(minutes: Int) {
        cancelSleepTimer(silent = true)
        val endAt = System.currentTimeMillis() + minutes * 60_000L
        sleepEndMs = endAt
        _state.update { it.copy(sleepEndOfTrack = false, sleepRemainingSec = minutes * 60) }
        sleepJob = viewModelScope.launch {
            while (true) {
                val remMs = (sleepEndMs ?: break) - System.currentTimeMillis()
                if (remMs <= 0L) {
                    exoPlayer.pause()
                    dspProcessor.sleepFadeMultiplier = 1f
                    sleepEndMs = null
                    _state.update { it.copy(sleepRemainingSec = null, isPlaying = false) }
                    showStatus("Sleep timer finished — faded out and paused")
                    break
                } else {
                    if (remMs <= 10_000L) {
                        dspProcessor.sleepFadeMultiplier = (remMs / 10_000f).coerceIn(0f, 1f)
                    }
                    _state.update { it.copy(sleepRemainingSec = (remMs / 1000L).toInt()) }
                }
                delay(500L)
            }
        }
        showStatus("Sleep timer set for $minutes min (10s fade-out)")
    }

    fun startSleepEndOfTrack() {
        cancelSleepTimer(silent = true)
        _state.update { it.copy(sleepEndOfTrack = true, sleepRemainingSec = null) }
        showStatus("Sleep timer: pauses at end of current track")
    }

    fun cancelSleepTimer(silent: Boolean = false) {
        sleepJob?.cancel()
        sleepJob = null
        sleepEndMs = null
        dspProcessor.sleepFadeMultiplier = 1f
        _state.update { it.copy(sleepRemainingSec = null, sleepEndOfTrack = false) }
        if (!silent) showStatus("Sleep timer cancelled")
    }

    fun onImportDownloadFinished(
        savedDisplayNames: List<String>,
        playlistName: String,
        isVideo: Boolean
    ) {
        viewModelScope.launch(Dispatchers.IO) {
            // Brief settle delay so Android MediaStore commits newly inserted files
            delay(450L)
            val (audios, videos) = TradMediaScanner.scanAll(getApplication())
            withContext(Dispatchers.Main) {
                _state.update {
                    it.copy(
                        audioItems = audios,
                        videoItems = videos,
                        isScanning = false,
                        permissionGranted = true
                    )
                }
                if (playlistName.isNotBlank() && !isVideo) {
                    val normTargets = savedDisplayNames.map { it.lowercase() }.toSet()
                    val matchedIds = audios.filter { item ->
                        val base = File(item.path).nameWithoutExtension.lowercase()
                        val folder = item.folder.lowercase()
                        base in normTargets ||
                            normTargets.any { t -> base.contains(t) || t.contains(item.title.lowercase()) } ||
                            folder == TradMediaImporter.sanitizeFilename(playlistName).lowercase()
                    }.map { it.id }

                    if (matchedIds.isNotEmpty()) {
                        val existing = _state.value.playlists.firstOrNull {
                            it.name.equals(playlistName, ignoreCase = true)
                        }
                        if (existing != null) {
                            val merged = (existing.itemIds + matchedIds).distinct()
                            val updated = _state.value.playlists.map { pl ->
                                if (pl.id == existing.id) pl.copy(itemIds = merged) else pl
                            }
                            _state.update { it.copy(playlists = updated) }
                        } else {
                            val newPl = TradPlaylist(
                                id = "pl_${System.currentTimeMillis()}",
                                name = playlistName,
                                itemIds = matchedIds
                            )
                            _state.update { it.copy(playlists = it.playlists + newPl) }
                        }
                        saveSettings()
                    }
                }
                val label = if (isVideo) "video(s)" else "song(s)"
                showStatus("Imported ${savedDisplayNames.size} $label into your library")
            }
        }
    }

    fun playRecentImported(savedDisplayNames: List<String>, isVideo: Boolean) {
        val pool = if (isVideo) _state.value.videoItems else _state.value.audioItems
        if (pool.isEmpty()) return
        val normTargets = savedDisplayNames.map { it.lowercase() }
        val matched = pool.filter { item ->
            val base = File(item.path).nameWithoutExtension.lowercase()
            val tLow = item.title.lowercase()
            normTargets.any { target -> base == target || base.contains(target) || target.contains(tLow) }
        }
        if (matched.isNotEmpty()) {
            playQueue(matched, 0)
        } else {
            playQueue(pool, 0)
        }
    }

    fun showStatus(msg: String) {
        statusJob?.cancel()
        _state.update { it.copy(statusBanner = msg) }
        statusJob = viewModelScope.launch {
            delay(3000L)
            _state.update { if (it.statusBanner == msg) it.copy(statusBanner = null) else it }
        }
    }

    override fun onCleared() {
        sleepJob?.cancel()
        exoPlayer.removeListener(playerListener)
        TradAudioCore.spectrumListener = null
        controllerFuture?.let { MediaController.releaseFuture(it) }
        // Do NOT release exoPlayer here so background playback continues seamlessly!
        super.onCleared()
    }
}
