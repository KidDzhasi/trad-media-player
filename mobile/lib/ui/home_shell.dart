import 'package:flutter/material.dart';
import '../core/player_controller.dart';
import 'screens/eq_studio_tab.dart';
import 'screens/music_tab.dart';
import 'screens/now_playing_sheet.dart';
import 'screens/preferences_screen.dart';
import 'screens/videos_tab.dart';
import 'widgets/audio_visuals.dart';

class HomeShell extends StatefulWidget {
  final TradPlayerController controller;

  const HomeShell({super.key, required this.controller});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tabIndex = 0; // 0 = Music, 1 = Videos, 2 = EQ & 14 FX
  bool _searching = false;
  final TextEditingController _searchCtrl = TextEditingController();

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  void _openNowPlaying() {
    final item = widget.controller.currentItem;
    if (item != null && item.isVideo) {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => VideoTheaterScreen(
            controller: widget.controller,
            onOpenEq: () => setState(() => _tabIndex = 2),
          ),
        ),
      );
      return;
    }
    Navigator.of(context).push(
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (_) => NowPlayingSheet(
          controller: widget.controller,
          onOpenEq: () => setState(() => _tabIndex = 2),
        ),
      ),
    );
  }

  void _openPreferences() {
    Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => PreferencesScreen(controller: widget.controller)),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final p = c.palette;

    return Scaffold(
      backgroundColor: p.bg,
      body: Container(
        decoration: BoxDecoration(
          gradient: p.spec.ambientGradient
              ? LinearGradient(
                  colors: [
                    p.accent.withValues(alpha: p.spec.isDark ? 0.14 : 0.08),
                    p.bg,
                  ],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                )
              : null,
        ),
        child: SafeArea(
          bottom: false,
          child: Stack(
            children: [
              Column(
                children: [
                  // ---- Clean Top Header Bar (Single Clickable App Icon Menu on Top-Left!) ----
                  Padding(
                    padding: const EdgeInsets.fromLTRB(12, 6, 10, 4),
                    child: Row(
                      children: [
                        PopupMenuButton<String>(
                          tooltip: 'Menu & Preferences',
                          offset: const Offset(0, 46),
                          color: p.surface,
                          onSelected: (val) {
                            if (val == 'prefs') _openPreferences();
                            if (val == 'scan') c.scanDeviceMedia();
                            if (val == 'stream') showPlayStreamUrlDialog(context, c);
                            if (val == 'sleep') showSleepTimerSheet(context, c);
                            if (val == 'eq') setState(() => _tabIndex = 2);
                          },
                          itemBuilder: (_) => const [
                            PopupMenuItem(
                              value: 'scan',
                              child: ListTile(
                                dense: true,
                                leading: Icon(Icons.refresh_rounded),
                                title: Text('Rescan Device Media'),
                              ),
                            ),
                            PopupMenuItem(
                              value: 'stream',
                              child: ListTile(
                                dense: true,
                                leading: Icon(Icons.cloud_download_rounded),
                                title: Text('Play Stream URL…'),
                              ),
                            ),
                            PopupMenuDivider(),
                            PopupMenuItem(
                              value: 'eq',
                              child: ListTile(
                                dense: true,
                                leading: Icon(Icons.equalizer_rounded),
                                title: Text('Equalizer & 14 Sound FX'),
                              ),
                            ),
                            PopupMenuItem(
                              value: 'sleep',
                              child: ListTile(
                                dense: true,
                                leading: Icon(Icons.bedtime_rounded),
                                title: Text('Sleep Timer…'),
                              ),
                            ),
                            PopupMenuDivider(),
                            PopupMenuItem(
                              value: 'prefs',
                              child: ListTile(
                                dense: true,
                                leading: Icon(Icons.tune_rounded),
                                title: Text('Preferences & 8 Themes'),
                              ),
                            ),
                          ],
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(10),
                            child: Image.asset(
                              'assets/trad_icon.png',
                              width: 36,
                              height: 36,
                              errorBuilder: (_, __, ___) => Icon(Icons.play_circle_filled_rounded, color: p.accent, size: 36),
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: _searching
                              ? TextField(
                                  controller: _searchCtrl,
                                  autofocus: true,
                                  style: TextStyle(color: p.textPrimary, fontSize: 14),
                                  decoration: InputDecoration(
                                    hintText: _tabIndex == 1 ? 'Search videos…' : 'Search music, artists…',
                                    hintStyle: TextStyle(color: p.textMuted),
                                    isDense: true,
                                    filled: true,
                                    fillColor: p.surface,
                                    contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                                    border: OutlineInputBorder(
                                      borderRadius: BorderRadius.circular(99),
                                      borderSide: BorderSide.none,
                                    ),
                                  ),
                                  onChanged: (_) => setState(() {}),
                                )
                              : Text(
                                  _tabIndex == 0
                                      ? 'Music (${c.audioItems.length})'
                                      : (_tabIndex == 1 ? 'Videos (${c.videoItems.length})' : 'EQ & 14 Sound FX'),
                                  style: TextStyle(
                                    color: p.textPrimary,
                                    fontSize: 18,
                                    fontWeight: FontWeight.w800,
                                  ),
                                ),
                        ),
                        if (_tabIndex != 2)
                          IconButton(
                            icon: Icon(_searching ? Icons.close_rounded : Icons.search_rounded, color: p.textPrimary),
                            onPressed: () => setState(() {
                              if (_searching) _searchCtrl.clear();
                              _searching = !_searching;
                            }),
                          ),
                        IconButton(
                          tooltip: 'Preferences & Themes',
                          icon: Icon(Icons.palette_rounded, color: p.accent),
                          onPressed: _openPreferences,
                        ),
                      ],
                    ),
                  ),

                  // Status Toast Banner
                  if (c.statusBanner != null)
                    Container(
                      margin: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                      decoration: BoxDecoration(
                        color: p.accent.withValues(alpha: 0.16),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.info_outline_rounded, size: 15, color: p.accent),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              c.statusBanner!,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(color: p.textPrimary, fontSize: 12),
                            ),
                          ),
                        ],
                      ),
                    ),

                  // Main Tab Body
                  Expanded(
                    child: IndexedStack(
                      index: _tabIndex,
                      children: [
                        MusicTab(
                          controller: c,
                          searchQuery: _searchCtrl.text,
                          onOpenNowPlaying: _openNowPlaying,
                        ),
                        VideosTab(
                          controller: c,
                          searchQuery: _searchCtrl.text,
                          onOpenEq: () => setState(() => _tabIndex = 2),
                        ),
                        EqStudioTab(controller: c),
                      ],
                    ),
                  ),
                ],
              ),

              // ---- Floating Spotify-Style Mini-Player Bar above Bottom Nav ----
              if (c.currentItem != null)
                Positioned(
                  left: 10,
                  right: 10,
                  bottom: 8,
                  child: GestureDetector(
                    onTap: _openNowPlaying,
                    child: Container(
                      decoration: BoxDecoration(
                        color: p.surface.withValues(alpha: 0.96),
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: p.accent.withValues(alpha: 0.36)),
                        boxShadow: [
                          BoxShadow(
                            color: Colors.black.withValues(alpha: 0.36),
                            blurRadius: 18,
                            offset: const Offset(0, 6),
                          ),
                        ],
                      ),
                      clipBehavior: Clip.antiAlias,
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            child: Row(
                              children: [
                                TradCoverArt(
                                  coverPath: c.currentItem!.coverPath,
                                  palette: p,
                                  size: 42,
                                  isPlaying: c.isPlaying,
                                  progress: c.progressFraction,
                                  allowVinyl: true,
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        c.currentItem!.title,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                          color: p.textPrimary,
                                          fontWeight: FontWeight.w700,
                                          fontSize: 13.5,
                                        ),
                                      ),
                                      Text(
                                        c.currentItem!.artist,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(color: p.textMuted, fontSize: 11.5),
                                      ),
                                    ],
                                  ),
                                ),
                                IconButton(
                                  icon: Icon(
                                    c.isPlaying ? Icons.pause_rounded : Icons.play_arrow_rounded,
                                    color: p.accent,
                                    size: 28,
                                  ),
                                  onPressed: c.togglePlayPause,
                                ),
                                IconButton(
                                  icon: Icon(Icons.skip_next_rounded, color: p.textPrimary, size: 26),
                                  onPressed: c.playNext,
                                ),
                              ],
                            ),
                          ),
                          LinearProgressIndicator(
                            value: c.progressFraction,
                            minHeight: 2.5,
                            backgroundColor: p.textMuted.withValues(alpha: 0.16),
                            valueColor: AlwaysStoppedAnimation(p.accent),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        backgroundColor: p.surface,
        indicatorColor: p.accent.withValues(alpha: 0.22),
        onDestinationSelected: (i) => setState(() => _tabIndex = i),
        destinations: [
          NavigationDestination(
            icon: Icon(Icons.music_note_outlined, color: p.textMuted),
            selectedIcon: Icon(Icons.music_note_rounded, color: p.accent),
            label: 'Music',
          ),
          NavigationDestination(
            icon: Icon(Icons.video_library_outlined, color: p.textMuted),
            selectedIcon: Icon(Icons.video_library_rounded, color: p.accent),
            label: 'Videos',
          ),
          NavigationDestination(
            icon: Icon(Icons.equalizer_outlined, color: p.textMuted),
            selectedIcon: Icon(Icons.equalizer_rounded, color: p.accent),
            label: 'EQ & 14 FX',
          ),
        ],
      ),
    );
  }
}
