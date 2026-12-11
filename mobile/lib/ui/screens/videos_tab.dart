import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../core/constants.dart';
import '../../core/models.dart';
import '../../core/player_controller.dart';
import '../widgets/audio_visuals.dart';

class VideosTab extends StatefulWidget {
  final TradPlayerController controller;
  final String searchQuery;
  final VoidCallback onOpenEq;

  const VideosTab({
    super.key,
    required this.controller,
    required this.searchQuery,
    required this.onOpenEq,
  });

  @override
  State<VideosTab> createState() => _VideosTabState();
}

class _VideosTabState extends State<VideosTab> {
  String _subview = 'all'; // all, folders, liked
  String? _filterFolder;

  List<MediaItem> _filteredVideos() {
    var list = widget.controller.videoItems;
    if (_subview == 'liked') {
      list = list.where((v) => widget.controller.isFavorite(v.id)).toList();
    } else if (_filterFolder != null) {
      list = list.where((v) => v.folder == _filterFolder).toList();
    }
    final q = widget.searchQuery.trim().toLowerCase();
    if (q.isNotEmpty) {
      list = list.where((v) => v.title.toLowerCase().contains(q) || v.folderName.toLowerCase().contains(q)).toList();
    }
    return list;
  }

  void _openVideoTheater(BuildContext context, List<MediaItem> videos, int index) {
    widget.controller.playQueue(videos, index);
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => VideoTheaterScreen(
          controller: widget.controller,
          onOpenEq: widget.onOpenEq,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final p = c.palette;

    return Column(
      children: [
        SizedBox(
          height: 46,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            children: [
              for (final entry in const [
                ('all', 'All Videos'),
                ('folders', 'Folders'),
                ('liked', 'Liked'),
              ])
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(entry.$2),
                    selected: _subview == entry.$1 && _filterFolder == null,
                    selectedColor: p.accent,
                    labelStyle: TextStyle(
                      color: (_subview == entry.$1 && _filterFolder == null)
                          ? (p.spec.isDark ? const Color(0xFF0A0D12) : Colors.white)
                          : p.textPrimary,
                      fontWeight: FontWeight.w600,
                      fontSize: 13,
                    ),
                    backgroundColor: p.surface,
                    side: BorderSide(color: p.textMuted.withValues(alpha: 0.16)),
                    onSelected: (_) => setState(() {
                      _subview = entry.$1;
                      _filterFolder = null;
                    }),
                  ),
                ),
            ],
          ),
        ),
        if (_filterFolder != null)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
            child: Row(
              children: [
                TextButton.icon(
                  onPressed: () => setState(() => _filterFolder = null),
                  icon: Icon(Icons.arrow_back_rounded, size: 18, color: p.accent),
                  label: Text('All Folders', style: TextStyle(color: p.accent)),
                ),
                Expanded(
                  child: Text(
                    _filterFolder!.split('/').last,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ),
          ),
        Expanded(
          child: RefreshIndicator(
            color: p.accent,
            onRefresh: c.scanDeviceMedia,
            child: _buildBody(context),
          ),
        ),
      ],
    );
  }

  Widget _buildBody(BuildContext context) {
    final c = widget.controller;
    final p = c.palette;

    if (c.videoItems.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(28),
        children: [
          const SizedBox(height: 56),
          Icon(Icons.movie_filter_rounded, size: 64, color: p.accent.withValues(alpha: 0.8)),
          const SizedBox(height: 14),
          Text(
            'Videos Tab Ready',
            textAlign: TextAlign.center,
            style: TextStyle(color: p.textPrimary, fontSize: 19, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          Text(
            'Tap Scan Device Media to discover your videos and play them in YouTube-style Fullscreen Theater with live Stellio 14-FX audio.',
            textAlign: TextAlign.center,
            style: TextStyle(color: p.textMuted, fontSize: 13),
          ),
          const SizedBox(height: 18),
          Center(
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: p.accent),
              onPressed: c.scanDeviceMedia,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Scan Device Videos'),
            ),
          ),
        ],
      );
    }

    if (_subview == 'folders' && _filterFolder == null) {
      final byFolder = <String, List<MediaItem>>{};
      for (final v in c.videoItems) {
        byFolder.putIfAbsent(v.folder, () => []).add(v);
      }
      final folders = byFolder.entries.toList();
      return ListView.builder(
        padding: const EdgeInsets.fromLTRB(14, 8, 14, 110),
        itemCount: folders.length,
        itemBuilder: (_, idx) {
          final e = folders[idx];
          return Card(
            color: p.surface,
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: Icon(Icons.folder_rounded, color: p.accent, size: 32),
              title: Text(e.key.split('/').last, style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
              subtitle: Text('${e.value.length} videos', style: TextStyle(color: p.textMuted)),
              onTap: () => setState(() => _filterFolder = e.key),
            ),
          );
        },
      );
    }

    final videos = _filteredVideos();
    return GridView.builder(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 110),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        childAspectRatio: 1.08,
        crossAxisSpacing: 10,
        mainAxisSpacing: 10,
      ),
      itemCount: videos.length,
      itemBuilder: (context, idx) {
        final v = videos[idx];
        final hasThumb = v.coverPath != null && File(v.coverPath!).existsSync();
        return InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: () => _openVideoTheater(context, videos, idx),
          child: Container(
            decoration: BoxDecoration(
              color: p.surface,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: p.textMuted.withValues(alpha: 0.14)),
            ),
            clipBehavior: Clip.antiAlias,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      if (hasThumb)
                        Image.file(File(v.coverPath!), fit: BoxFit.cover)
                      else
                        Container(
                          color: Colors.black54,
                          child: Icon(Icons.play_circle_outline_rounded, size: 42, color: p.accent),
                        ),
                      Positioned(
                        right: 6,
                        bottom: 6,
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: Colors.black.withValues(alpha: 0.78),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            formatDurationMs(v.durationMs),
                            style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700),
                          ),
                        ),
                      ),
                      if (v.height >= 720)
                        Positioned(
                          left: 6,
                          top: 6,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                            decoration: BoxDecoration(
                              color: p.accent.withValues(alpha: 0.9),
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Text(
                              v.height >= 2160 ? '4K' : '${v.height}p',
                              style: const TextStyle(color: Colors.black, fontSize: 10, fontWeight: FontWeight.w800),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(8, 6, 8, 8),
                  child: Text(
                    v.title,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w600, fontSize: 12.5),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

/// YouTube-Style Fullscreen Video Theater with Landscape Auto-Rotate,
/// Double-Tap -10s/+10s Seek, Fit/Fill Toggle, and Auto-Hiding Bottom Control OSD!
class VideoTheaterScreen extends StatefulWidget {
  final TradPlayerController controller;
  final VoidCallback onOpenEq;

  const VideoTheaterScreen({
    super.key,
    required this.controller,
    required this.onOpenEq,
  });

  @override
  State<VideoTheaterScreen> createState() => _VideoTheaterScreenState();
}

class _VideoTheaterScreenState extends State<VideoTheaterScreen> {
  bool _showOsd = true;
  bool _fillScreen = false;
  bool _landscape = false;
  Timer? _hideTimer;

  @override
  void initState() {
    super.initState();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
    _scheduleHide();
  }

  void _scheduleHide() {
    _hideTimer?.cancel();
    _hideTimer = Timer(const Duration(seconds: 3), () {
      if (mounted && widget.controller.isPlaying) {
        setState(() => _showOsd = false);
      }
    });
  }

  void _toggleOsd() {
    setState(() => _showOsd = !_showOsd);
    if (_showOsd) _scheduleHide();
  }

  void _toggleOrientation() {
    setState(() => _landscape = !_landscape);
    if (_landscape) {
      SystemChrome.setPreferredOrientations([
        DeviceOrientation.landscapeLeft,
        DeviceOrientation.landscapeRight,
      ]);
    } else {
      SystemChrome.setPreferredOrientations([
        DeviceOrientation.portraitUp,
        DeviceOrientation.landscapeLeft,
        DeviceOrientation.landscapeRight,
      ]);
    }
  }

  @override
  void dispose() {
    _hideTimer?.cancel();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    SystemChrome.setPreferredOrientations([
      DeviceOrientation.portraitUp,
      DeviceOrientation.portraitDown,
      DeviceOrientation.landscapeLeft,
      DeviceOrientation.landscapeRight,
    ]);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final c = widget.controller;
        final p = c.palette;
        final item = c.currentItem;

        return Scaffold(
          backgroundColor: Colors.black,
          body: Stack(
            fit: StackFit.expand,
            children: [
              // Native 60fps Hardware ExoPlayer Video Surface
              GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap: _toggleOsd,
                onDoubleTapDown: (d) {
                  final w = MediaQuery.of(context).size.width;
                  if (d.globalPosition.dx < w * 0.45) {
                    c.seekRelativeMs(-10000);
                    c.showStatus('-10s');
                  } else if (d.globalPosition.dx > w * 0.55) {
                    c.seekRelativeMs(10000);
                    c.showStatus('+10s');
                  } else {
                    c.togglePlayPause();
                  }
                },
                child: Center(
                  child: c.videoTextureId >= 0
                      ? (_fillScreen
                          ? SizedBox.expand(
                              child: FittedBox(
                                fit: BoxFit.cover,
                                child: SizedBox(
                                  width: 1280,
                                  height: 1280 / c.videoAspectRatio,
                                  child: Texture(textureId: c.videoTextureId),
                                ),
                              ),
                            )
                          : AspectRatio(
                              aspectRatio: c.videoAspectRatio,
                              child: Texture(textureId: c.videoTextureId),
                            ))
                      : Icon(Icons.ondemand_video_rounded, size: 72, color: p.accent),
                ),
              ),

              // YouTube-style Top Bar Overlay
              AnimatedOpacity(
                opacity: _showOsd ? 1.0 : 0.0,
                duration: const Duration(milliseconds: 220),
                child: IgnorePointer(
                  ignoring: !_showOsd,
                  child: Container(
                    decoration: const BoxDecoration(
                      gradient: LinearGradient(
                        colors: [Colors.black87, Colors.transparent, Colors.transparent, Colors.black87],
                        stops: [0.0, 0.25, 0.65, 1.0],
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                      ),
                    ),
                    child: SafeArea(
                      child: Column(
                        children: [
                          Row(
                            children: [
                              IconButton(
                                icon: const Icon(Icons.arrow_back_rounded, color: Colors.white),
                                onPressed: () => Navigator.pop(context),
                              ),
                              Expanded(
                                child: Text(
                                  item?.title ?? 'Video Theater',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.w700,
                                    fontSize: 16,
                                  ),
                                ),
                              ),
                              IconButton(
                                tooltip: 'Fit / Fill',
                                icon: Icon(
                                  _fillScreen ? Icons.fit_screen_rounded : Icons.aspect_ratio_rounded,
                                  color: Colors.white,
                                ),
                                onPressed: () => setState(() => _fillScreen = !_fillScreen),
                              ),
                              IconButton(
                                tooltip: 'Equalizer & 14 FX',
                                icon: Icon(Icons.equalizer_rounded, color: p.accent),
                                onPressed: () {
                                  Navigator.pop(context);
                                  widget.onOpenEq();
                                },
                              ),
                              IconButton(
                                tooltip: 'Rotate Fullscreen',
                                icon: Icon(
                                  _landscape ? Icons.screen_lock_portrait_rounded : Icons.screen_rotation_rounded,
                                  color: Colors.white,
                                ),
                                onPressed: _toggleOrientation,
                              ),
                            ],
                          ),
                          const Spacer(),

                          // Center Quick Transport
                          Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              IconButton(
                                iconSize: 34,
                                color: Colors.white,
                                icon: const Icon(Icons.replay_10_rounded),
                                onPressed: () {
                                  c.seekRelativeMs(-10000);
                                  _scheduleHide();
                                },
                              ),
                              const SizedBox(width: 24),
                              CircleAvatar(
                                radius: 30,
                                backgroundColor: p.accent,
                                child: IconButton(
                                  iconSize: 34,
                                  color: Colors.black,
                                  icon: Icon(c.isPlaying ? Icons.pause_rounded : Icons.play_arrow_rounded),
                                  onPressed: () {
                                    c.togglePlayPause();
                                    _scheduleHide();
                                  },
                                ),
                              ),
                              const SizedBox(width: 24),
                              IconButton(
                                iconSize: 34,
                                color: Colors.white,
                                icon: const Icon(Icons.forward_10_rounded),
                                onPressed: () {
                                  c.seekRelativeMs(10000);
                                  _scheduleHide();
                                },
                              ),
                            ],
                          ),
                          const Spacer(),

                          // Bottom YouTube-Style Scrubber + Controls
                          Padding(
                            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                            child: Column(
                              children: [
                                WaveformSeekBar(
                                  peaks: c.waveformPeaks,
                                  fraction: c.progressFraction,
                                  palette: p,
                                  height: 30,
                                  onSeek: (f) {
                                    c.seekFraction(f);
                                    _scheduleHide();
                                  },
                                ),
                                Row(
                                  children: [
                                    Text(
                                      '${formatDurationMs(c.positionMs)} / ${formatDurationMs(c.durationMs)}',
                                      style: const TextStyle(color: Colors.white70, fontSize: 12),
                                    ),
                                    const Spacer(),
                                    IconButton(
                                      icon: const Icon(Icons.skip_previous_rounded, color: Colors.white),
                                      onPressed: c.playPrevious,
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.skip_next_rounded, color: Colors.white),
                                      onPressed: c.playNext,
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
