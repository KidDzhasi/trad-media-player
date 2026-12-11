import 'package:flutter/material.dart';
import '../../core/constants.dart';
import '../../core/player_controller.dart';
import '../widgets/audio_visuals.dart';
import 'preferences_screen.dart';

class NowPlayingSheet extends StatefulWidget {
  final TradPlayerController controller;
  final VoidCallback onOpenEq;

  const NowPlayingSheet({
    super.key,
    required this.controller,
    required this.onOpenEq,
  });

  @override
  State<NowPlayingSheet> createState() => _NowPlayingSheetState();
}

class _NowPlayingSheetState extends State<NowPlayingSheet> {
  String _viewMode = 'cover'; // cover | lyrics | queue
  final ScrollController _lyricsScrollCtrl = ScrollController();
  int _lastScrolledIdx = -1;

  @override
  void dispose() {
    _lyricsScrollCtrl.dispose();
    super.dispose();
  }

  void _autoScrollLyrics(int idx, int total) {
    if (idx < 0 || idx == _lastScrolledIdx || !_lyricsScrollCtrl.hasClients || total <= 1) return;
    _lastScrolledIdx = idx;
    final maxScroll = _lyricsScrollCtrl.position.maxScrollExtent;
    final target = ((idx / total) * maxScroll).clamp(0.0, maxScroll);
    _lyricsScrollCtrl.animateTo(
      target,
      duration: const Duration(milliseconds: 280),
      curve: Curves.easeOutCubic,
    );
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final c = widget.controller;
        final p = c.palette;
        final item = c.currentItem;
        final isFav = item != null && c.isFavorite(item.id);
        final activeLyric = c.activeLyricIdx;
        if (_viewMode == 'lyrics' && c.currentLyrics != null) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            _autoScrollLyrics(activeLyric, c.currentLyrics!.lines.length);
          });
        }

        return Scaffold(
          backgroundColor: p.bg,
          body: Container(
            decoration: BoxDecoration(
              gradient: p.spec.ambientGradient
                  ? LinearGradient(
                      colors: [
                        p.accent.withValues(alpha: p.spec.isDark ? 0.24 : 0.14),
                        p.bg,
                        p.bg,
                      ],
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                    )
                  : null,
            ),
            child: SafeArea(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 6),
                child: Column(
                  children: [
                    // Top Row: Dismiss + Hi-Res Badge + A-B Loop + Sleep Timer
                    Row(
                      children: [
                        IconButton(
                          icon: Icon(Icons.keyboard_arrow_down_rounded, size: 30, color: p.textPrimary),
                          onPressed: () => Navigator.pop(context),
                        ),
                        if (c.showHiresBadge && item != null)
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: p.accent.withValues(alpha: 0.18),
                              borderRadius: BorderRadius.circular(99),
                              border: Border.all(color: p.accent.withValues(alpha: 0.45)),
                            ),
                            child: Text(
                              item.formatBadge,
                              style: TextStyle(color: p.accent, fontSize: 10.5, fontWeight: FontWeight.w800),
                            ),
                          ),
                        const Spacer(),
                        TextButton(
                          onPressed: c.cycleAbLoop,
                          style: TextButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 10),
                            backgroundColor: c.abLoopA != null ? p.accent.withValues(alpha: 0.22) : p.surface,
                            foregroundColor: c.abLoopA != null ? p.accent : p.textPrimary,
                          ),
                          child: Text(
                            c.abLoopA == null ? 'A-B' : (c.abLoopB == null ? 'A…' : 'A↔B'),
                            style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12),
                          ),
                        ),
                        IconButton(
                          tooltip: 'Sleep Timer',
                          icon: Icon(
                            Icons.bedtime_rounded,
                            color: (c.sleepEndAt != null || c.sleepEndOfTrack) ? p.accent : p.textMuted,
                          ),
                          onPressed: () => showSleepTimerSheet(context, c),
                        ),
                      ],
                    ),

                    // Mode Switcher Pills (Cover / Lyrics / Queue)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: SegmentedButton<String>(
                        segments: const [
                          ButtonSegment(value: 'cover', label: Text('Player'), icon: Icon(Icons.album_rounded, size: 16)),
                          ButtonSegment(value: 'lyrics', label: Text('Lyrics'), icon: Icon(Icons.lyrics_rounded, size: 16)),
                          ButtonSegment(value: 'queue', label: Text('Queue'), icon: Icon(Icons.queue_music_rounded, size: 16)),
                        ],
                        selected: {_viewMode},
                        onSelectionChanged: (s) => setState(() => _viewMode = s.first),
                        showSelectedIcon: false,
                        style: ButtonStyle(visualDensity: VisualDensity.compact),
                      ),
                    ),

                    // Center Stage: Cover/Vinyl OR Synced Lyrics OR Queue
                    Expanded(
                      child: _viewMode == 'cover'
                          ? _buildCoverStage(c)
                          : (_viewMode == 'lyrics' ? _buildLyricsStage(c) : _buildQueueStage(c)),
                    ),

                    const SizedBox(height: 10),

                    // Title + Artist + Favorite
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                item?.title ?? 'Ready to Play',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(color: p.textPrimary, fontSize: 20, fontWeight: FontWeight.w800),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                item != null ? '${item.artist} • ${item.album}' : 'Select any song from your library',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(color: p.textMuted, fontSize: 13.5),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          icon: Icon(
                            isFav ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                            color: isFav ? p.accent : p.textMuted,
                            size: 26,
                          ),
                          onPressed: item != null ? () => c.toggleFavorite(item.id) : null,
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),

                    // Stellio Waveform Seekbar + Time
                    WaveformSeekBar(
                      peaks: c.waveformPeaks,
                      fraction: c.progressFraction,
                      palette: p,
                      loopA: c.abLoopA,
                      loopB: c.abLoopB,
                      height: 42,
                      onSeek: c.seekFraction,
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(formatDurationMs(c.positionMs), style: TextStyle(color: p.textMuted, fontSize: 12)),
                        Text(
                          formatDurationMs(c.durationMs > 0 ? c.durationMs : (item?.durationMs ?? 0)),
                          style: TextStyle(color: p.textMuted, fontSize: 12),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),

                    // Transport Controls
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                      children: [
                        IconButton(
                          icon: Icon(
                            Icons.shuffle_rounded,
                            color: c.shuffleEnabled ? p.accent : p.textMuted,
                          ),
                          onPressed: c.toggleShuffle,
                        ),
                        IconButton(
                          iconSize: 34,
                          color: p.textPrimary,
                          icon: const Icon(Icons.skip_previous_rounded),
                          onPressed: c.playPrevious,
                        ),
                        Container(
                          width: 66,
                          height: 66,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            gradient: LinearGradient(colors: [p.accent, p.secondary]),
                            boxShadow: [
                              BoxShadow(
                                color: p.accent.withValues(alpha: 0.42),
                                blurRadius: 20,
                                offset: const Offset(0, 6),
                              ),
                            ],
                          ),
                          child: IconButton(
                            iconSize: 36,
                            color: p.spec.isDark ? const Color(0xFF0A0D12) : Colors.white,
                            icon: Icon(c.isPlaying ? Icons.pause_rounded : Icons.play_arrow_rounded),
                            onPressed: c.togglePlayPause,
                          ),
                        ),
                        IconButton(
                          iconSize: 34,
                          color: p.textPrimary,
                          icon: const Icon(Icons.skip_next_rounded),
                          onPressed: c.playNext,
                        ),
                        IconButton(
                          icon: Icon(
                            c.repeatMode == RepeatMode.one ? Icons.repeat_one_rounded : Icons.repeat_rounded,
                            color: c.repeatMode != RepeatMode.off ? p.accent : p.textMuted,
                          ),
                          onPressed: c.cycleRepeatMode,
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),

                    // Bottom Quick Utilities (EQ Studio + Lyrics Quick Toggle)
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        TextButton.icon(
                          onPressed: () {
                            Navigator.pop(context);
                            widget.onOpenEq();
                          },
                          icon: Icon(Icons.equalizer_rounded, color: p.accent, size: 18),
                          label: Text('EQ & 14 FX', style: TextStyle(color: p.accent, fontWeight: FontWeight.w700)),
                        ),
                        if (c.sleepRemainingSec != null || c.sleepEndOfTrack)
                          Chip(
                            label: Text(
                              c.sleepEndOfTrack
                                  ? 'Sleep: End of track'
                                  : 'Sleep: ${formatDurationMs((c.sleepRemainingSec ?? 0) * 1000)}',
                              style: TextStyle(color: p.accent, fontSize: 11.5),
                            ),
                            backgroundColor: p.surface,
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildCoverStage(TradPlayerController c) {
    final p = c.palette;
    return LayoutBuilder(
      builder: (_, constraints) {
        final artSize = (constraints.maxHeight * 0.72).clamp(150.0, 290.0);
        return Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            TradCoverArt(
              coverPath: c.currentItem?.coverPath,
              palette: p,
              size: artSize,
              isPlaying: c.isPlaying,
              progress: c.progressFraction,
              allowVinyl: true,
            ),
            if (c.showVisualizer) ...[
              const SizedBox(height: 16),
              SpectrumVisualizer(
                bandsDb: c.spectrumDb,
                palette: p,
                height: 44,
              ),
            ],
          ],
        );
      },
    );
  }

  Widget _buildLyricsStage(TradPlayerController c) {
    final p = c.palette;
    final res = c.currentLyrics;
    final activeIdx = c.activeLyricIdx;

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: p.surface.withValues(alpha: 0.75),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: p.textMuted.withValues(alpha: 0.16)),
      ),
      child: Column(
        children: [
          // Lyrics source + Find Online + Sync Offset (-0.5s / +0.5s / Reset)
          Row(
            children: [
              Expanded(
                child: Text(
                  res != null ? res.source : 'Auto-Synced Lyrics',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: p.textMuted, fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ),
              TextButton.icon(
                onPressed: c.lyricsLoading ? null : () => c.loadLyricsForCurrent(allowOnline: true, forceOnline: true),
                icon: Icon(Icons.search_rounded, size: 16, color: p.accent),
                label: Text('Find', style: TextStyle(color: p.accent, fontWeight: FontWeight.w700)),
              ),
            ],
          ),
          if (res != null && res.isSynced)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                children: [
                  Text('Sync:', style: TextStyle(color: p.textMuted, fontSize: 12)),
                  const SizedBox(width: 6),
                  OutlinedButton(
                    onPressed: () => c.adjustLyricsOffset(-0.5),
                    style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                    child: const Text('-0.5s', style: TextStyle(fontSize: 11.5)),
                  ),
                  Expanded(
                    child: Text(
                      '${c.lyricsOffsetSec >= 0 ? '+' : ''}${c.lyricsOffsetSec.toStringAsFixed(1)}s',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: p.accent, fontWeight: FontWeight.w700, fontSize: 12.5),
                    ),
                  ),
                  OutlinedButton(
                    onPressed: () => c.adjustLyricsOffset(0.5),
                    style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                    child: const Text('+0.5s', style: TextStyle(fontSize: 11.5)),
                  ),
                  const SizedBox(width: 4),
                  IconButton(
                    tooltip: 'Reset offset',
                    icon: Icon(Icons.refresh_rounded, size: 18, color: p.textMuted),
                    onPressed: c.resetLyricsOffset,
                  ),
                ],
              ),
            ),
          Expanded(
            child: c.lyricsLoading
                ? Center(child: CircularProgressIndicator(color: p.accent))
                : (res == null || res.lines.isEmpty)
                    ? Center(
                        child: Text(
                          'No lyrics loaded yet.\nTap "Find" above to fetch synced lyrics from LRCLIB.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: p.textMuted, fontSize: 13.5),
                        ),
                      )
                    : ListView.builder(
                        controller: _lyricsScrollCtrl,
                        itemCount: res.lines.length,
                        itemBuilder: (_, i) {
                          final line = res.lines[i];
                          final isActive = i == activeIdx;
                          return InkWell(
                            borderRadius: BorderRadius.circular(10),
                            onTap: line.timeSec != null
                                ? () => c.seekToMs(((line.timeSec! - c.lyricsOffsetSec).clamp(0.0, 86400.0) * 1000).round())
                                : null,
                            child: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 8),
                              child: Text(
                                line.text,
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                  color: isActive ? p.accent : p.textPrimary.withValues(alpha: 0.62),
                                  fontSize: isActive ? 18 : 14.5,
                                  fontWeight: isActive ? FontWeight.w800 : FontWeight.w500,
                                ),
                              ),
                            ),
                          );
                        },
                      ),
          ),
        ],
      ),
    );
  }

  Widget _buildQueueStage(TradPlayerController c) {
    final p = c.palette;
    if (c.queue.isEmpty) {
      return Center(child: Text('Queue is empty', style: TextStyle(color: p.textMuted)));
    }
    return ListView.builder(
      itemCount: c.queue.length,
      itemBuilder: (_, i) {
        final it = c.queue[i];
        final isCur = i == c.queueIndex;
        return ListTile(
          dense: true,
          leading: Text(
            isCur ? '▶' : '${i + 1}',
            style: TextStyle(color: isCur ? p.accent : p.textMuted, fontWeight: FontWeight.w700),
          ),
          title: Text(
            it.title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(color: isCur ? p.accent : p.textPrimary, fontWeight: FontWeight.w700),
          ),
          subtitle: Text(it.artist, maxLines: 1, style: TextStyle(color: p.textMuted, fontSize: 12)),
          trailing: Text(formatDurationMs(it.durationMs), style: TextStyle(color: p.textMuted, fontSize: 12)),
          onTap: () => c.playQueue(c.queue, i),
        );
      },
    );
  }
}
