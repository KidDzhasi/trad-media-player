class MediaItem {
  final String id;
  final String uri;
  final String path;
  final String folder;
  final String mediaType; // 'audio' | 'video'
  final String title;
  final String artist;
  final String album;
  final int durationMs;
  final String mimeType;
  final int sizeBytes;
  final int dateAdded;
  final String year;
  final String? coverPath;
  final int width;
  final int height;

  const MediaItem({
    required this.id,
    required this.uri,
    required this.path,
    required this.folder,
    required this.mediaType,
    required this.title,
    required this.artist,
    required this.album,
    required this.durationMs,
    this.mimeType = '',
    this.sizeBytes = 0,
    this.dateAdded = 0,
    this.year = '',
    this.coverPath,
    this.width = 0,
    this.height = 0,
  });

  bool get isVideo => mediaType == 'video';
  bool get isAudio => mediaType == 'audio';

  String get formatBadge {
    if (isVideo) {
      if (height >= 2160) return '4K • ${width}x$height';
      if (height >= 1080) return '1080p HD';
      if (height >= 720) return '720p HD';
      return 'VIDEO';
    }
    final lower = (path.isNotEmpty ? path : mimeType).toLowerCase();
    if (lower.contains('flac')) return 'FLAC • HI-RES';
    if (lower.contains('wav')) return 'WAV • LOSSLESS';
    if (lower.contains('opus')) return 'OPUS • HQ';
    if (lower.contains('m4a') || lower.contains('aac')) return 'AAC • HQ';
    if (lower.contains('ogg')) return 'OGG';
    return 'MP3 • AUDIO';
  }

  String get folderName {
    final parts = folder.split('/').where((s) => s.isNotEmpty).toList();
    return parts.isNotEmpty ? parts.last : (isVideo ? 'Videos' : 'Music');
  }

  factory MediaItem.fromMap(Map<dynamic, dynamic> m) {
    return MediaItem(
      id: (m['id'] ?? '').toString(),
      uri: (m['uri'] ?? '').toString(),
      path: (m['path'] ?? '').toString(),
      folder: (m['folder'] ?? '').toString(),
      mediaType: (m['mediaType'] ?? 'audio').toString(),
      title: (m['title'] ?? 'Unknown').toString(),
      artist: (m['artist'] ?? 'Unknown Artist').toString(),
      album: (m['album'] ?? 'Unknown Album').toString(),
      durationMs: (m['durationMs'] as num?)?.toInt() ?? 0,
      mimeType: (m['mimeType'] ?? '').toString(),
      sizeBytes: (m['sizeBytes'] as num?)?.toInt() ?? 0,
      dateAdded: (m['dateAdded'] as num?)?.toInt() ?? 0,
      year: (m['year'] ?? '').toString(),
      coverPath: m['coverPath'] as String?,
      width: (m['width'] as num?)?.toInt() ?? 0,
      height: (m['height'] as num?)?.toInt() ?? 0,
    );
  }
}

class UserPlaylist {
  final String id;
  final String name;
  final List<String> itemIds;

  const UserPlaylist({
    required this.id,
    required this.name,
    required this.itemIds,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'itemIds': itemIds,
      };

  factory UserPlaylist.fromJson(Map<String, dynamic> m) => UserPlaylist(
        id: (m['id'] ?? '').toString(),
        name: (m['name'] ?? 'Playlist').toString(),
        itemIds: ((m['itemIds'] as List?) ?? []).map((e) => e.toString()).toList(),
      );
}

class LyricLine {
  final double? timeSec;
  final String text;

  const LyricLine({required this.timeSec, required this.text});
}

class LyricsResult {
  final List<LyricLine> lines;
  final String rawText;
  final String source;
  final bool isSynced;

  const LyricsResult({
    required this.lines,
    required this.rawText,
    required this.source,
    required this.isSynced,
  });
}
