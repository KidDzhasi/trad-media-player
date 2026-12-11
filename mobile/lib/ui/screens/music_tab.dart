import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../core/constants.dart';
import '../../core/models.dart';
import '../../core/player_controller.dart';
import '../widgets/audio_visuals.dart';

class MusicTab extends StatefulWidget {
  final TradPlayerController controller;
  final String searchQuery;
  final VoidCallback onOpenNowPlaying;

  const MusicTab({
    super.key,
    required this.controller,
    required this.searchQuery,
    required this.onOpenNowPlaying,
  });

  @override
  State<MusicTab> createState() => _MusicTabState();
}

class _MusicTabState extends State<MusicTab> {
  String _subview = 'tracks'; // tracks, albums, artists, folders, liked, playlists
  String? _filterField;
  String? _filterValue;
  UserPlaylist? _openPlaylist;

  List<MediaItem> _filteredTracks() {
    var list = widget.controller.audioItems;
    if (_openPlaylist != null) {
      list = widget.controller.playlistItems(_openPlaylist!);
    } else if (_subview == 'liked') {
      list = list.where((i) => widget.controller.isFavorite(i.id)).toList();
    } else if (_filterField != null && _filterValue != null) {
      list = list.where((i) {
        if (_filterField == 'album') return i.album == _filterValue;
        if (_filterField == 'artist') return i.artist == _filterValue;
        if (_filterField == 'folder') return i.folder == _filterValue;
        return true;
      }).toList();
    }

    final q = widget.searchQuery.trim().toLowerCase();
    if (q.isNotEmpty) {
      list = list
          .where((i) =>
              i.title.toLowerCase().contains(q) ||
              i.artist.toLowerCase().contains(q) ||
              i.album.toLowerCase().contains(q))
          .toList();
    }
    return list;
  }

  Map<String, List<MediaItem>> _groupBy(String field) {
    final map = <String, List<MediaItem>>{};
    final q = widget.searchQuery.trim().toLowerCase();
    for (final item in widget.controller.audioItems) {
      final key = field == 'album'
          ? item.album
          : field == 'artist'
              ? item.artist
              : item.folder;
      if (q.isNotEmpty && !key.toLowerCase().contains(q) && !item.title.toLowerCase().contains(q)) {
        continue;
      }
      map.putIfAbsent(key, () => []).add(item);
    }
    return map;
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final p = c.palette;

    return Column(
      children: [
        // Spotify-style horizontal subview chips + Shuffle
        SizedBox(
          height: 46,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            children: [
              for (final entry in const [
                ('tracks', 'All'),
                ('albums', 'Albums'),
                ('artists', 'Artists'),
                ('folders', 'Folders'),
                ('liked', 'Liked'),
                ('playlists', 'Playlists'),
              ])
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(entry.$2),
                    selected: _subview == entry.$1 && _filterField == null && _openPlaylist == null,
                    selectedColor: p.accent,
                    labelStyle: TextStyle(
                      color: (_subview == entry.$1 && _filterField == null && _openPlaylist == null)
                          ? (p.spec.isDark ? const Color(0xFF0A0D12) : Colors.white)
                          : p.textPrimary,
                      fontWeight: FontWeight.w600,
                      fontSize: 13,
                    ),
                    backgroundColor: p.surface,
                    side: BorderSide(color: p.textMuted.withValues(alpha: 0.16)),
                    onSelected: (_) => setState(() {
                      _subview = entry.$1;
                      _filterField = null;
                      _filterValue = null;
                      _openPlaylist = null;
                    }),
                  ),
                ),
              FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: p.accent,
                  foregroundColor: p.spec.isDark ? const Color(0xFF0A0D12) : Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                ),
                onPressed: () {
                  final items = List<MediaItem>.from(c.audioItems);
                  if (items.isEmpty) return;
                  items.shuffle(math.Random());
                  c.playQueue(items, 0);
                  widget.onOpenNowPlaying();
                },
                icon: const Icon(Icons.shuffle_rounded, size: 17),
                label: const Text('Shuffle', style: TextStyle(fontWeight: FontWeight.w700)),
              ),
            ],
          ),
        ),

        // Drill-down breadcrumb
        if (_filterField != null || _openPlaylist != null)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
            child: Row(
              children: [
                TextButton.icon(
                  onPressed: () => setState(() {
                    _filterField = null;
                    _filterValue = null;
                    _openPlaylist = null;
                  }),
                  icon: Icon(Icons.arrow_back_rounded, size: 18, color: p.accent),
                  label: Text('Back', style: TextStyle(color: p.accent)),
                ),
                Expanded(
                  child: Text(
                    _openPlaylist != null
                        ? 'Playlist: ${_openPlaylist!.name}'
                        : (_filterField == 'folder'
                            ? _filterValue!.split('/').last
                            : _filterValue ?? ''),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: p.textPrimary,
                      fontWeight: FontWeight.w700,
                      fontSize: 15,
                    ),
                  ),
                ),
              ],
            ),
          ),

        // Main Content Area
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

    if (c.isScanning && c.audioItems.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(color: p.accent),
            const SizedBox(height: 14),
            Text('Scanning device music library…', style: TextStyle(color: p.textMuted)),
          ],
        ),
      );
    }

    if (c.audioItems.isEmpty && _subview != 'playlists') {
      return ListView(
        padding: const EdgeInsets.all(28),
        children: [
          const SizedBox(height: 48),
          Icon(Icons.library_music_rounded, size: 64, color: p.accent.withValues(alpha: 0.8)),
          const SizedBox(height: 14),
          Text(
            c.permissionDenied ? 'Media Permission Needed' : 'Your Music Library is Ready',
            textAlign: TextAlign.center,
            style: TextStyle(color: p.textPrimary, fontSize: 19, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          Text(
            'Tap Scan Device Music to auto-index all audio files on your phone with cover art, or play an online stream from the top-left menu.',
            textAlign: TextAlign.center,
            style: TextStyle(color: p.textMuted, fontSize: 13),
          ),
          const SizedBox(height: 20),
          Center(
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: p.accent),
              onPressed: c.scanDeviceMedia,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Scan Device Music'),
            ),
          ),
        ],
      );
    }

    if (_openPlaylist == null && _filterField == null) {
      if (_subview == 'playlists') return _buildPlaylistsView(context);
      if (_subview == 'albums' || _subview == 'artists' || _subview == 'folders') {
        final field = _subview == 'albums'
            ? 'album'
            : _subview == 'artists'
                ? 'artist'
                : 'folder';
        return _buildGroupsGrid(field);
      }
    }

    final tracks = _filteredTracks();
    final showQuickPicks =
        _subview == 'tracks' && _filterField == null && _openPlaylist == null && widget.searchQuery.isEmpty;
    final albumGroups = showQuickPicks ? _groupBy('album').entries.take(6).toList() : const <MapEntry<String, List<MediaItem>>>[];

    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(12, 4, 12, 110),
      itemCount: tracks.length + (albumGroups.length >= 2 ? 1 : 0),
      itemBuilder: (context, index) {
        if (albumGroups.length >= 2 && index == 0) {
          return Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                mainAxisExtent: 58,
                mainAxisSpacing: 8,
                crossAxisSpacing: 8,
              ),
              itemCount: albumGroups.length,
              itemBuilder: (_, gi) {
                final g = albumGroups[gi];
                return InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: () => setState(() {
                    _filterField = 'album';
                    _filterValue = g.key;
                  }),
                  child: Container(
                    decoration: BoxDecoration(
                      color: p.surface,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: p.textMuted.withValues(alpha: 0.14)),
                    ),
                    child: Row(
                      children: [
                        ClipRRect(
                          borderRadius: const BorderRadius.horizontal(left: Radius.circular(12)),
                          child: TradCoverArt(
                            coverPath: g.value.first.coverPath,
                            palette: p,
                            size: 56,
                            allowVinyl: false,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                g.key,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 12.5),
                              ),
                              Text(
                                '${g.value.length} tracks',
                                style: TextStyle(color: p.textMuted, fontSize: 11),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 6),
                      ],
                    ),
                  ),
                );
              },
            ),
          );
        }

        final trackIdx = albumGroups.length >= 2 ? index - 1 : index;
        final item = tracks[trackIdx];
        final isPlayingThis = c.currentItem?.id == item.id;
        final isFav = c.isFavorite(item.id);

        return Container(
          margin: const EdgeInsets.only(bottom: 6),
          decoration: BoxDecoration(
            color: isPlayingThis ? p.accent.withValues(alpha: 0.14) : p.surface.withValues(alpha: 0.7),
            borderRadius: BorderRadius.circular(12),
            border: isPlayingThis ? Border.all(color: p.accent.withValues(alpha: 0.45)) : null,
          ),
          child: ListTile(
            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
            leading: TradCoverArt(
              coverPath: item.coverPath,
              palette: p,
              size: 46,
              allowVinyl: false,
            ),
            title: Text(
              item.title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: isPlayingThis ? p.accent : p.textPrimary,
                fontWeight: FontWeight.w700,
                fontSize: 14,
              ),
            ),
            subtitle: Text(
              '${item.artist} • ${formatDurationMs(item.durationMs)}',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: p.textMuted, fontSize: 12),
            ),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  icon: Icon(
                    isFav ? Icons.favorite_rounded : Icons.favorite_border_rounded,
                    color: isFav ? p.accent : p.textMuted,
                    size: 20,
                  ),
                  onPressed: () => c.toggleFavorite(item.id),
                ),
                PopupMenuButton<String>(
                  icon: Icon(Icons.more_vert_rounded, color: p.textMuted, size: 20),
                  onSelected: (val) {
                    if (val == 'add_pl') _showAddToPlaylistDialog(context, item);
                  },
                  itemBuilder: (_) => const [
                    PopupMenuItem(value: 'add_pl', child: Text('Add to Playlist…')),
                  ],
                ),
              ],
            ),
            onTap: () {
              c.playQueue(tracks, trackIdx);
              widget.onOpenNowPlaying();
            },
          ),
        );
      },
    );
  }

  Widget _buildGroupsGrid(String field) {
    final p = widget.controller.palette;
    final entries = _groupBy(field).entries.toList()..sort((a, b) => a.key.compareTo(b.key));
    return GridView.builder(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 110),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        childAspectRatio: 0.85,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
      ),
      itemCount: entries.length,
      itemBuilder: (_, idx) {
        final e = entries[idx];
        final display = field == 'folder' ? e.key.split('/').last : e.key;
        return InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: () => setState(() {
            _filterField = field;
            _filterValue = e.key;
          }),
          child: Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: p.surface,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: p.textMuted.withValues(alpha: 0.14)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Center(
                    child: TradCoverArt(
                      coverPath: e.value.first.coverPath,
                      palette: p,
                      size: 128,
                      allowVinyl: false,
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  display,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 13.5),
                ),
                Text(
                  '${e.value.length} tracks',
                  style: TextStyle(color: p.textMuted, fontSize: 11.5),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildPlaylistsView(BuildContext context) {
    final c = widget.controller;
    final p = c.palette;
    return ListView(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 110),
      children: [
        FilledButton.icon(
          style: FilledButton.styleFrom(backgroundColor: p.accent),
          onPressed: () => _showCreatePlaylistDialog(context),
          icon: const Icon(Icons.playlist_add_rounded),
          label: const Text('Create New Playlist'),
        ),
        const SizedBox(height: 12),
        if (c.playlists.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 32),
            child: Text(
              'No playlists yet. Create one above and add songs from any track menu.',
              textAlign: TextAlign.center,
              style: TextStyle(color: p.textMuted),
            ),
          ),
        for (final pl in c.playlists)
          Card(
            color: p.surface,
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: p.accent.withValues(alpha: 0.2),
                child: Icon(Icons.queue_music_rounded, color: p.accent),
              ),
              title: Text(pl.name, style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
              subtitle: Text('${pl.itemIds.length} songs', style: TextStyle(color: p.textMuted)),
              trailing: IconButton(
                icon: Icon(Icons.delete_outline_rounded, color: p.textMuted),
                onPressed: () => c.deletePlaylist(pl.id),
              ),
              onTap: () => setState(() => _openPlaylist = pl),
            ),
          ),
      ],
    );
  }

  void _showCreatePlaylistDialog(BuildContext context) {
    final ctrl = TextEditingController();
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('New Playlist'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: const InputDecoration(hintText: 'Playlist name…'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(
            onPressed: () {
              widget.controller.createPlaylist(ctrl.text);
              Navigator.pop(context);
            },
            child: const Text('Create'),
          ),
        ],
      ),
    );
  }

  void _showAddToPlaylistDialog(BuildContext context, MediaItem item) {
    final c = widget.controller;
    if (c.playlists.isEmpty) {
      _showCreatePlaylistDialog(context);
      return;
    }
    showDialog(
      context: context,
      builder: (_) => SimpleDialog(
        title: Text('Add "${item.title}" to…'),
        children: [
          for (final pl in c.playlists)
            SimpleDialogOption(
              onPressed: () {
                c.addItemToPlaylist(pl.id, item.id);
                Navigator.pop(context);
                c.showStatus('Added to ${pl.name}');
              },
              child: Text(pl.name),
            ),
        ],
      ),
    );
  }
}
