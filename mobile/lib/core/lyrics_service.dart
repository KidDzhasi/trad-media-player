import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;
import 'models.dart';

final RegExp _lrcTimeRe = RegExp(r'\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]');

List<LyricLine> parseLrc(String raw) {
  final synced = <LyricLine>[];
  final plain = <LyricLine>[];

  for (final rawLine in raw.split('\n')) {
    final line = rawLine.trim();
    if (line.isEmpty) continue;
    final matches = _lrcTimeRe.allMatches(line).toList();
    if (matches.isNotEmpty) {
      final text = line.replaceAll(_lrcTimeRe, '').trim();
      for (final m in matches) {
        final mins = int.tryParse(m.group(1) ?? '0') ?? 0;
        final secs = int.tryParse(m.group(2) ?? '0') ?? 0;
        final fracStr = m.group(3) ?? '0';
        final frac = fracStr.length == 3
            ? (int.tryParse(fracStr) ?? 0) / 1000.0
            : fracStr.length == 2
                ? (int.tryParse(fracStr) ?? 0) / 100.0
                : (int.tryParse(fracStr) ?? 0) / 10.0;
        final t = mins * 60.0 + secs + frac;
        synced.add(LyricLine(timeSec: t, text: text.isEmpty ? '♪' : text));
      }
    } else if (!line.startsWith('[')) {
      plain.add(LyricLine(timeSec: null, text: line));
    }
  }

  if (synced.isNotEmpty) {
    synced.sort((a, b) => (a.timeSec ?? 0).compareTo(b.timeSec ?? 0));
    return synced;
  }
  return plain;
}

int activeLyricIndex(List<LyricLine> lines, double positionSec, {double offsetSec = 0.0}) {
  if (lines.isEmpty || lines.first.timeSec == null) return -1;
  final effective = positionSec + offsetSec;
  int idx = -1;
  for (int i = 0; i < lines.length; i++) {
    final t = lines[i].timeSec;
    if (t != null && t <= effective) {
      idx = i;
    } else if (t != null && t > effective) {
      break;
    }
  }
  return idx;
}

String _cleanQuery(String s) {
  return s
      .replaceAll(RegExp(r'\s*-\s*Topic$', caseSensitive: false), '')
      .replaceAll(RegExp(r'\((?:official|lyric|audio|video|hd|4k|visualizer|remastered).*?\)', caseSensitive: false), '')
      .replaceAll(RegExp(r'\[(?:official|lyric|audio|video|hd|4k).*?\]', caseSensitive: false), '')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

Future<LyricsResult?> loadLocalLyrics(String mediaPath) async {
  if (mediaPath.isEmpty) return null;
  try {
    final dot = mediaPath.lastIndexOf('.');
    if (dot <= 0) return null;
    final lrcFile = File('${mediaPath.substring(0, dot)}.lrc');
    if (await lrcFile.exists()) {
      final raw = await lrcFile.readAsString();
      final lines = parseLrc(raw);
      if (lines.isNotEmpty) {
        return LyricsResult(
          lines: lines,
          rawText: raw,
          source: 'Local .lrc',
          isSynced: lines.first.timeSec != null,
        );
      }
    }
  } catch (_) {}
  return null;
}

Future<LyricsResult?> findOnlineLyrics({
  required String title,
  required String artist,
  String album = '',
  int durationMs = 0,
}) async {
  final cleanTitle = _cleanQuery(title);
  final cleanArtist = _cleanQuery(artist);
  if (cleanTitle.isEmpty) return null;

  // 1. LRCLIB exact / search API (synced LRC!)
  try {
    final params = <String, String>{'track_name': cleanTitle};
    if (cleanArtist.isNotEmpty && cleanArtist.toLowerCase() != 'unknown artist') {
      params['artist_name'] = cleanArtist;
    }
    final uri = Uri.https('lrclib.net', '/api/search', params);
    final resp = await http.get(uri, headers: {'User-Agent': 'TradMediaPlayerMobile/1.0'}).timeout(
      const Duration(seconds: 8),
    );
    if (resp.statusCode == 200) {
      final list = jsonDecode(resp.body);
      if (list is List && list.isNotEmpty) {
        Map<String, dynamic>? best;
        double bestScore = -1e9;
        final durSec = durationMs / 1000.0;
        for (final item in list.whereType<Map<String, dynamic>>()) {
          final hasSync = (item['syncedLyrics'] as String?)?.trim().isNotEmpty == true;
          final hasPlain = (item['plainLyrics'] as String?)?.trim().isNotEmpty == true;
          if (!hasSync && !hasPlain) continue;
          double score = hasSync ? 100.0 : 20.0;
          final itemDur = (item['duration'] as num?)?.toDouble() ?? 0.0;
          if (durSec > 10 && itemDur > 10) {
            score -= (durSec - itemDur).abs() * 0.8;
          }
          if (score > bestScore) {
            bestScore = score;
            best = item;
          }
        }
        if (best != null) {
          final synced = (best['syncedLyrics'] as String?)?.trim() ?? '';
          final plain = (best['plainLyrics'] as String?)?.trim() ?? '';
          final raw = synced.isNotEmpty ? synced : plain;
          final lines = parseLrc(raw);
          if (lines.isNotEmpty) {
            return LyricsResult(
              lines: lines,
              rawText: raw,
              source: synced.isNotEmpty ? 'LRCLIB (Synced)' : 'LRCLIB',
              isSynced: synced.isNotEmpty,
            );
          }
        }
      }
    }
  } catch (_) {}

  // 2. Fallback: Lyrics.ovh
  if (cleanArtist.isNotEmpty && cleanArtist.toLowerCase() != 'unknown artist') {
    try {
      final uri = Uri.https(
        'api.lyrics.ovh',
        '/v1/${Uri.encodeComponent(cleanArtist)}/${Uri.encodeComponent(cleanTitle)}',
      );
      final resp = await http.get(uri).timeout(const Duration(seconds: 7));
      if (resp.statusCode == 200) {
        final map = jsonDecode(resp.body);
        final raw = (map is Map ? (map['lyrics'] as String?) : null)?.trim() ?? '';
        if (raw.isNotEmpty) {
          final lines = parseLrc(raw);
          return LyricsResult(
            lines: lines,
            rawText: raw,
            source: 'Lyrics.ovh',
            isSynced: false,
          );
        }
      }
    } catch (_) {}
  }

  return null;
}
