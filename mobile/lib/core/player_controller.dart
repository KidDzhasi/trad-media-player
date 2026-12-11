import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'constants.dart';
import 'lyrics_service.dart';
import 'models.dart';
import 'themes.dart';

enum RepeatMode { off, all, one }

class TradPlayerController extends ChangeNotifier {
  static const MethodChannel _channel = MethodChannel('io.trad.mediaplayer/engine');
  static const EventChannel _eventsChannel = EventChannel('io.trad.mediaplayer/events');
  static const EventChannel _spectrumChannel = EventChannel('io.trad.mediaplayer/spectrum');

  // Library state
  List<MediaItem> audioItems = [];
  List<MediaItem> videoItems = [];
  Set<String> favoriteIds = {};
  List<UserPlaylist> playlists = [];
  bool isScanning = false;
  bool permissionDenied = false;

  // Playback state
  List<MediaItem> queue = [];
  int queueIndex = -1;
  MediaItem? currentItem;
  bool isPlaying = false;
  int positionMs = 0;
  int durationMs = 0;
  double volume = 0.9;
  bool shuffleEnabled = false;
  RepeatMode repeatMode = RepeatMode.all;
  double? abLoopA;
  double? abLoopB;
  int videoTextureId = -1;
  double videoAspectRatio = 16 / 9;

  // Visualizer & Waveform
  List<double> spectrumDb = List<double>.filled(48, -80.0);
  List<double> waveformPeaks = _generateTrackWaveform('default');

  // Lyrics state
  LyricsResult? currentLyrics;
  bool lyricsLoading = false;
  double lyricsOffsetSec = 0.0;
  final Map<String, double> _savedOffsets = {};

  // DSP & Theme Settings
  Map<String, dynamic> dsp = defaultDspState();
  String themeId = 'chameleon_dark';
  bool chameleonEnabled = true;
  bool autoDayNight = false;
  String dayThemeId = 'chameleon_light';
  String nightThemeId = 'chameleon_dark';
  bool autoScanOnLaunch = true;
  bool showVisualizer = true;
  bool showHiresBadge = true;
  (Color, Color)? _coverColors;

  // Sleep timer
  Timer? _sleepTickTimer;
  DateTime? sleepEndAt;
  bool sleepEndOfTrack = false;
  String? statusBanner;

  StreamSubscription? _eventsSub;
  StreamSubscription? _spectrumSub;
  Timer? _todTimer;
  SharedPreferences? _prefs;

  ResolvedPalette get palette {
    final activeId = resolveActiveThemeId(
      themeId: themeId,
      autoDayNight: autoDayNight,
      dayThemeId: dayThemeId,
      nightThemeId: nightThemeId,
    );
    return buildPalette(
      themeId: activeId,
      coverColors: _coverColors,
      chameleonEnabled: chameleonEnabled,
    );
  }

  double get progressFraction {
    final dur = durationMs > 0 ? durationMs : (currentItem?.durationMs ?? 0);
    if (dur <= 0) return 0.0;
    return (positionMs / dur).clamp(0.0, 1.0);
  }

  int get activeLyricIdx {
    final lines = currentLyrics?.lines ?? const [];
    return activeLyricIndex(lines, positionMs / 1000.0, offsetSec: lyricsOffsetSec);
  }

  int? get sleepRemainingSec {
    if (sleepEndAt == null) return null;
    final rem = sleepEndAt!.difference(DateTime.now()).inSeconds;
    return rem > 0 ? rem : 0;
  }

  Future<void> initialize({bool autoScan = true}) async {
    await _loadSettings();
    await _bindNativeStreams();
    await _pushDspToNative();
    _todTimer = Timer.periodic(const Duration(seconds: 60), (_) {
      if (autoDayNight) notifyListeners();
    });
    if (autoScan && autoScanOnLaunch) {
      unawaited(scanDeviceMedia());
    }
  }

  Future<void> _loadSettings() async {
    try {
      _prefs = await SharedPreferences.getInstance();
      themeId = _prefs?.getString('theme_id') ?? 'chameleon_dark';
      chameleonEnabled = _prefs?.getBool('chameleon_enabled') ?? true;
      autoDayNight = _prefs?.getBool('auto_day_night') ?? false;
      dayThemeId = _prefs?.getString('day_theme_id') ?? 'chameleon_light';
      nightThemeId = _prefs?.getString('night_theme_id') ?? 'chameleon_dark';
      autoScanOnLaunch = _prefs?.getBool('auto_scan_on_launch') ?? true;
      showVisualizer = _prefs?.getBool('show_visualizer') ?? true;
      showHiresBadge = _prefs?.getBool('show_hires_badge') ?? true;
      favoriteIds = (_prefs?.getStringList('favorites') ?? []).toSet();

      final dspStr = _prefs?.getString('dsp_json');
      if (dspStr != null && dspStr.isNotEmpty) {
        final decoded = jsonDecode(dspStr);
        if (decoded is Map<String, dynamic>) {
          dsp = {...defaultDspState(), ...decoded};
        }
      }

      final plStr = _prefs?.getString('playlists_json');
      if (plStr != null && plStr.isNotEmpty) {
        final list = jsonDecode(plStr);
        if (list is List) {
          playlists = list
              .whereType<Map<String, dynamic>>()
              .map(UserPlaylist.fromJson)
              .toList();
        }
      }

      final offStr = _prefs?.getString('lyrics_offsets_json');
      if (offStr != null && offStr.isNotEmpty) {
        final map = jsonDecode(offStr);
        if (map is Map) {
          for (final e in map.entries) {
            if (e.value is num) {
              _savedOffsets[e.key.toString()] = (e.value as num).toDouble();
            }
          }
        }
      }
    } catch (_) {}
    notifyListeners();
  }

  Future<void> _saveSettings() async {
    try {
      final p = _prefs ?? await SharedPreferences.getInstance();
      _prefs = p;
      await p.setString('theme_id', themeId);
      await p.setBool('chameleon_enabled', chameleonEnabled);
      await p.setBool('auto_day_night', autoDayNight);
      await p.setString('day_theme_id', dayThemeId);
      await p.setString('night_theme_id', nightThemeId);
      await p.setBool('auto_scan_on_launch', autoScanOnLaunch);
      await p.setBool('show_visualizer', showVisualizer);
      await p.setBool('show_hires_badge', showHiresBadge);
      await p.setStringList('favorites', favoriteIds.toList());
      await p.setString('dsp_json', jsonEncode(dsp));
      await p.setString('playlists_json', jsonEncode(playlists.map((e) => e.toJson()).toList()));
      await p.setString('lyrics_offsets_json', jsonEncode(_savedOffsets));
    } catch (_) {}
  }

  Future<void> _bindNativeStreams() async {
    try {
      final tid = await _channel.invokeMethod<int>('getVideoTextureId');
      if (tid != null) videoTextureId = tid;
    } catch (_) {}

    try {
      _eventsSub = _eventsChannel.receiveBroadcastStream().listen((raw) {
        if (raw is! Map) return;
        final type = raw['type']?.toString() ?? '';
        if (type == 'position') {
          positionMs = (raw['positionMs'] as num?)?.toInt() ?? positionMs;
          final d = (raw['durationMs'] as num?)?.toInt() ?? 0;
          if (d > 0) durationMs = d;
          isPlaying = (raw['isPlaying'] as bool?) ?? isPlaying;
          _checkAbLoop();
          notifyListeners();
        } else if (type == 'state') {
          isPlaying = (raw['isPlaying'] as bool?) ?? isPlaying;
          notifyListeners();
        } else if (type == 'ready') {
          final d = (raw['durationMs'] as num?)?.toInt() ?? 0;
          if (d > 0) durationMs = d;
          notifyListeners();
        } else if (type == 'videoSize') {
          final w = (raw['width'] as num?)?.toDouble() ?? 16;
          final h = (raw['height'] as num?)?.toDouble() ?? 9;
          if (w > 0 && h > 0) {
            videoAspectRatio = w / h;
            notifyListeners();
          }
        } else if (type == 'eos') {
          _handleEndOfTrack();
        } else if (type == 'error') {
          showStatus('Playback error: ${raw['message'] ?? 'Unknown'}');
        }
      }, onError: (_) {});
    } catch (_) {}

    try {
      _spectrumSub = _spectrumChannel.receiveBroadcastStream().listen((raw) {
        if (raw is List && raw.length == 48 && showVisualizer && isPlaying) {
          spectrumDb = raw.map((e) => (e as num).toDouble()).toList();
          notifyListeners();
        }
      }, onError: (_) {});
    } catch (_) {}
  }

  Future<void> scanDeviceMedia() async {
    if (isScanning) return;
    isScanning = true;
    permissionDenied = false;
    notifyListeners();
    try {
      final ok = await _channel.invokeMethod<bool>('requestPermissions') ?? false;
      if (!ok) {
        permissionDenied = true;
        isScanning = false;
        showStatus('Grant media permissions to scan your Music & Videos');
        notifyListeners();
        return;
      }
      final raw = await _channel.invokeMethod<Map>('scanMedia');
      if (raw != null) {
        final rawAud = (raw['audio'] as List?) ?? [];
        final rawVid = (raw['video'] as List?) ?? [];
        audioItems = rawAud.whereType<Map>().map(MediaItem.fromMap).toList();
        videoItems = rawVid.whereType<Map>().map(MediaItem.fromMap).toList();
        showStatus('Found ${audioItems.length} songs & ${videoItems.length} videos');
      }
    } catch (_) {
      // Safe fallback when running headless/unit tests
    } finally {
      isScanning = false;
      notifyListeners();
    }
  }

  Future<void> playQueue(List<MediaItem> items, int index) async {
    if (items.isEmpty) return;
    queue = List<MediaItem>.from(items);
    queueIndex = index.clamp(0, queue.length - 1);
    await _loadCurrent(autoPlay: true);
  }

  Future<void> playStreamUrl(String url, {String? title, bool isVideo = false}) async {
    final trimmed = url.trim();
    if (trimmed.isEmpty) return;
    final item = MediaItem(
      id: 'stream_${trimmed.hashCode}',
      uri: trimmed,
      path: '',
      folder: 'Online Stream',
      mediaType: isVideo ? 'video' : 'audio',
      title: (title != null && title.trim().isNotEmpty) ? title.trim() : trimmed,
      artist: 'Online Stream',
      album: 'Trad Online',
      durationMs: 0,
    );
    await playQueue([item], 0);
  }

  Future<void> _loadCurrent({required bool autoPlay}) async {
    if (queueIndex < 0 || queueIndex >= queue.length) return;
    final item = queue[queueIndex];
    currentItem = item;
    positionMs = 0;
    durationMs = item.durationMs;
    abLoopA = null;
    abLoopB = null;
    waveformPeaks = _generateTrackWaveform('${item.id}_${item.title}');
    lyricsOffsetSec = _savedOffsets[item.id] ?? 0.0;
    currentLyrics = null;
    notifyListeners();

    try {
      await _channel.invokeMethod('loadAndPlay', {
        'uri': item.uri.isNotEmpty ? item.uri : item.path,
        'autoPlay': autoPlay,
      });
      await _channel.invokeMethod('setVolume', {'volume': volume});
      isPlaying = autoPlay;
    } catch (_) {
      isPlaying = autoPlay;
    }

    // Async cover colors (Chameleon) + lyrics lookup
    unawaited(_refreshCoverPalette(item.coverPath));
    if (item.isAudio) {
      unawaited(loadLyricsForCurrent(allowOnline: true));
    }
    notifyListeners();
  }

  Future<void> _refreshCoverPalette(String? coverPath) async {
    final cols = await extractCoverColors(coverPath);
    if (cols != _coverColors) {
      _coverColors = cols;
      notifyListeners();
    }
  }

  Future<void> togglePlayPause() async {
    if (currentItem == null) {
      if (audioItems.isNotEmpty) {
        await playQueue(audioItems, 0);
      }
      return;
    }
    try {
      if (isPlaying) {
        await _channel.invokeMethod('pause');
        isPlaying = false;
      } else {
        await _channel.invokeMethod('play');
        isPlaying = true;
      }
    } catch (_) {
      isPlaying = !isPlaying;
    }
    notifyListeners();
  }

  Future<void> playNext() async {
    if (queue.isEmpty) {
      if (audioItems.isNotEmpty) {
        await playQueue(audioItems, 0);
      }
      return;
    }
    if (repeatMode == RepeatMode.one) {
      await seekToMs(0);
      if (!isPlaying) await togglePlayPause();
      return;
    }
    if (shuffleEnabled && queue.length > 1) {
      final rng = math.Random();
      int next = queueIndex;
      while (next == queueIndex) {
        next = rng.nextInt(queue.length);
      }
      queueIndex = next;
    } else {
      queueIndex = (queueIndex + 1) % queue.length;
    }
    await _loadCurrent(autoPlay: true);
  }

  Future<void> playPrevious() async {
    if (queue.isEmpty) return;
    if (positionMs > 4000) {
      await seekToMs(0);
      return;
    }
    queueIndex = (queueIndex - 1 + queue.length) % queue.length;
    await _loadCurrent(autoPlay: true);
  }

  Future<void> seekFraction(double frac) async {
    final dur = durationMs > 0 ? durationMs : (currentItem?.durationMs ?? 0);
    if (dur <= 0) return;
    await seekToMs((frac.clamp(0.0, 1.0) * dur).round());
  }

  Future<void> seekRelativeMs(int deltaMs) async {
    final dur = durationMs > 0 ? durationMs : (currentItem?.durationMs ?? 0);
    final target = (positionMs + deltaMs).clamp(0, dur > 0 ? dur : positionMs + 60000);
    await seekToMs(target);
  }

  Future<void> seekToMs(int ms) async {
    positionMs = ms.clamp(0, 86400000);
    notifyListeners();
    try {
      await _channel.invokeMethod('seekTo', {'positionMs': positionMs});
    } catch (_) {}
  }

  void toggleShuffle() {
    shuffleEnabled = !shuffleEnabled;
    notifyListeners();
  }

  void cycleRepeatMode() {
    repeatMode = RepeatMode.values[(repeatMode.index + 1) % RepeatMode.values.length];
    notifyListeners();
  }

  void cycleAbLoop() {
    final frac = progressFraction;
    if (abLoopA == null) {
      abLoopA = frac;
      showStatus('A-B Loop point A set');
    } else if (abLoopB == null) {
      if (frac > abLoopA! + 0.01) {
        abLoopB = frac;
        showStatus('A-B Loop active');
      } else {
        abLoopA = frac;
      }
    } else {
      abLoopA = null;
      abLoopB = null;
      showStatus('A-B Loop cleared');
    }
    notifyListeners();
  }

  void _checkAbLoop() {
    if (abLoopA != null && abLoopB != null && progressFraction >= abLoopB!) {
      unawaited(seekFraction(abLoopA!));
    }
  }

  void _handleEndOfTrack() {
    if (sleepEndOfTrack) {
      cancelSleepTimer();
      isPlaying = false;
      showStatus('Sleep timer: paused at end of track');
      notifyListeners();
      return;
    }
    if (repeatMode == RepeatMode.off && !shuffleEnabled && queueIndex >= queue.length - 1) {
      isPlaying = false;
      notifyListeners();
      return;
    }
    unawaited(playNext());
  }

  // ---- Favorites & Playlists ----
  bool isFavorite(String id) => favoriteIds.contains(id);

  void toggleFavorite(String id) {
    if (favoriteIds.contains(id)) {
      favoriteIds.remove(id);
    } else {
      favoriteIds.add(id);
    }
    unawaited(_saveSettings());
    notifyListeners();
  }

  void createPlaylist(String name) {
    final clean = name.trim();
    if (clean.isEmpty) return;
    playlists.add(UserPlaylist(
      id: 'pl_${DateTime.now().millisecondsSinceEpoch}',
      name: clean,
      itemIds: [],
    ));
    unawaited(_saveSettings());
    notifyListeners();
  }

  void addItemToPlaylist(String playlistId, String itemId) {
    final idx = playlists.indexWhere((p) => p.id == playlistId);
    if (idx < 0) return;
    final pl = playlists[idx];
    if (!pl.itemIds.contains(itemId)) {
      playlists[idx] = UserPlaylist(
        id: pl.id,
        name: pl.name,
        itemIds: [...pl.itemIds, itemId],
      );
      unawaited(_saveSettings());
      notifyListeners();
    }
  }

  void deletePlaylist(String playlistId) {
    playlists.removeWhere((p) => p.id == playlistId);
    unawaited(_saveSettings());
    notifyListeners();
  }

  List<MediaItem> playlistItems(UserPlaylist pl) {
    final byId = {for (final a in audioItems) a.id: a, for (final v in videoItems) v.id: v};
    return pl.itemIds.map((id) => byId[id]).whereType<MediaItem>().toList();
  }

  // ---- Lyrics & Sync Offset ----
  Future<void> loadLyricsForCurrent({bool allowOnline = true, bool forceOnline = false}) async {
    final item = currentItem;
    if (item == null) return;
    lyricsLoading = true;
    notifyListeners();

    LyricsResult? res;
    if (!forceOnline) {
      res = await loadLocalLyrics(item.path);
    }
    if (res == null && allowOnline) {
      res = await findOnlineLyrics(
        title: item.title,
        artist: item.artist,
        album: item.album,
        durationMs: item.durationMs,
      );
    }
    if (currentItem?.id == item.id) {
      currentLyrics = res;
      lyricsLoading = false;
      notifyListeners();
    }
  }

  void adjustLyricsOffset(double deltaSec) {
    lyricsOffsetSec = ((lyricsOffsetSec + deltaSec) * 10).round() / 10.0;
    if (currentItem != null) {
      _savedOffsets[currentItem!.id] = lyricsOffsetSec;
      unawaited(_saveSettings());
    }
    notifyListeners();
  }

  void resetLyricsOffset() {
    lyricsOffsetSec = 0.0;
    if (currentItem != null) {
      _savedOffsets[currentItem!.id] = 0.0;
      unawaited(_saveSettings());
    }
    notifyListeners();
  }

  // ---- Stellio 12/20-Band EQ & 14 DSP Effects ----
  void updateDspParam(String key, dynamic value) {
    dsp[key] = value;
    unawaited(_pushDspToNative());
    unawaited(_saveSettings());
    notifyListeners();
  }

  void setEqBand(int index, double gainDb) {
    final is20 = dsp['eq_mode'] == '20';
    final key = is20 ? 'eq_bands_20' : 'eq_bands_12';
    final list = List<double>.from((dsp[key] as List).map((e) => (e as num).toDouble()));
    if (index >= 0 && index < list.length) {
      list[index] = gainDb.clamp(-12.0, 12.0);
      dsp[key] = list;
      dsp['eq_preset'] = 'Custom';
      unawaited(_pushDspToNative());
      unawaited(_saveSettings());
      notifyListeners();
    }
  }

  void applyEqPreset(String name) {
    final preset12 = eqPresets12[name];
    if (preset12 == null) return;
    dsp['eq_preset'] = name;
    dsp['eq_bands_12'] = List<double>.from(preset12);
    // Interpolate smoothly onto 20-band curve too
    final b20 = List<double>.generate(20, (i) {
      final pos = i * (11.0 / 19.0);
      final lo = pos.floor();
      final hi = math.min(11, lo + 1);
      final t = pos - lo;
      return preset12[lo] * (1 - t) + preset12[hi] * t;
    });
    dsp['eq_bands_20'] = b20;
    unawaited(_pushDspToNative());
    unawaited(_saveSettings());
    notifyListeners();
  }

  void applyReverbPreset(ReverbPreset preset) {
    dsp['reverb_enabled'] = true;
    dsp['reverb_preset'] = preset.name;
    dsp['reverb_room'] = preset.room;
    dsp['reverb_damping'] = preset.damping;
    dsp['reverb_level'] = preset.level;
    unawaited(_pushDspToNative());
    unawaited(_saveSettings());
    notifyListeners();
  }

  void resetAllDsp() {
    dsp = defaultDspState();
    unawaited(_pushDspToNative());
    unawaited(_saveSettings());
    showStatus('Audio engine reset to Stellio defaults');
    notifyListeners();
  }

  Future<void> _pushDspToNative() async {
    try {
      await _channel.invokeMethod('updateDsp', dsp);
    } catch (_) {}
  }

  // ---- Theme & Preferences ----
  void setTheme(String id) {
    themeId = id;
    unawaited(_saveSettings());
    notifyListeners();
  }

  void setChameleonEnabled(bool v) {
    chameleonEnabled = v;
    unawaited(_saveSettings());
    notifyListeners();
  }

  void setAutoDayNight(bool v) {
    autoDayNight = v;
    unawaited(_saveSettings());
    notifyListeners();
  }

  void setDayNightThemes({String? dayId, String? nightId}) {
    if (dayId != null) dayThemeId = dayId;
    if (nightId != null) nightThemeId = nightId;
    unawaited(_saveSettings());
    notifyListeners();
  }

  void setPreferenceBool(String key, bool value) {
    if (key == 'auto_scan_on_launch') autoScanOnLaunch = value;
    if (key == 'show_visualizer') showVisualizer = value;
    if (key == 'show_hires_badge') showHiresBadge = value;
    unawaited(_saveSettings());
    notifyListeners();
  }

  // ---- Sleep Timer (10-second Smooth Fade-Out + End-of-Track) ----
  void startSleepTimerMinutes(int minutes) {
    cancelSleepTimer(silent: true);
    sleepEndOfTrack = false;
    sleepEndAt = DateTime.now().add(Duration(minutes: minutes));
    _sleepTickTimer = Timer.periodic(const Duration(milliseconds: 500), (_) {
      final remMs = sleepEndAt?.difference(DateTime.now()).inMilliseconds ?? 0;
      if (remMs <= 0) {
        unawaited(_finishSleepTimer());
      } else if (remMs <= 10000) {
        final mult = (remMs / 10000.0).clamp(0.0, 1.0);
        unawaited(_setNativeSleepFade(mult));
      }
      notifyListeners();
    });
    showStatus('Sleep timer set for $minutes min (10s smooth fade-out)');
    notifyListeners();
  }

  void startSleepEndOfTrack() {
    cancelSleepTimer(silent: true);
    sleepEndOfTrack = true;
    showStatus('Sleep timer: will pause at end of current track');
    notifyListeners();
  }

  void cancelSleepTimer({bool silent = false}) {
    _sleepTickTimer?.cancel();
    _sleepTickTimer = null;
    sleepEndAt = null;
    sleepEndOfTrack = false;
    unawaited(_setNativeSleepFade(1.0));
    if (!silent) {
      showStatus('Sleep timer cancelled');
      notifyListeners();
    }
  }

  Future<void> _finishSleepTimer() async {
    _sleepTickTimer?.cancel();
    _sleepTickTimer = null;
    sleepEndAt = null;
    try {
      await _channel.invokeMethod('pause');
    } catch (_) {}
    isPlaying = false;
    await _setNativeSleepFade(1.0);
    showStatus('Sleep timer finished — playback faded out and paused');
    notifyListeners();
  }

  Future<void> _setNativeSleepFade(double mult) async {
    try {
      await _channel.invokeMethod('setSleepFade', {'multiplier': mult});
    } catch (_) {}
  }

  void showStatus(String msg) {
    statusBanner = msg;
    notifyListeners();
    Future.delayed(const Duration(seconds: 3), () {
      if (statusBanner == msg) {
        statusBanner = null;
        notifyListeners();
      }
    });
  }

  static List<double> _generateTrackWaveform(String seedStr) {
    final rng = math.Random(seedStr.hashCode);
    return List<double>.generate(84, (i) {
      final env = math.sin((i / 83.0) * math.pi).clamp(0.25, 1.0);
      final wave = 0.25 + 0.75 * rng.nextDouble() * env;
      return wave.clamp(0.14, 1.0);
    });
  }

  @override
  void dispose() {
    _sleepTickTimer?.cancel();
    _todTimer?.cancel();
    _eventsSub?.cancel();
    _spectrumSub?.cancel();
    super.dispose();
  }
}
