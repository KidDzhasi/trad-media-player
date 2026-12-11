import 'package:flutter/material.dart';
import '../../core/player_controller.dart';
import '../../core/themes.dart';

class PreferencesScreen extends StatelessWidget {
  final TradPlayerController controller;

  const PreferencesScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final c = controller;
        final p = c.palette;

        return Scaffold(
          backgroundColor: p.bg,
          appBar: AppBar(
            title: const Text('Preferences & Themes', style: TextStyle(fontWeight: FontWeight.w800)),
          ),
          body: ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
            children: [
              // ---- 1. Chameleon & Auto Day/Night ----
              _sectionTitle('Chameleon & Appearance', p),
              Card(
                color: p.surface,
                child: Column(
                  children: [
                    SwitchListTile(
                      title: Text('Chameleon Cover Coloring',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      subtitle: Text('Tint accent, waveform & glow from active album art',
                          style: TextStyle(color: p.textMuted, fontSize: 12)),
                      value: c.chameleonEnabled,
                      onChanged: c.setChameleonEnabled,
                    ),
                    const Divider(height: 1),
                    SwitchListTile(
                      title: Text('Auto Theme by Time of Day',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      subtitle: Text('Day (07:00–19:00) vs Night theme switching',
                          style: TextStyle(color: p.textMuted, fontSize: 12)),
                      value: c.autoDayNight,
                      onChanged: c.setAutoDayNight,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),

              // ---- 2. All 8 Stellio Themes ----
              _sectionTitle('8 Premium Themes', p),
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 2,
                  childAspectRatio: 1.48,
                  crossAxisSpacing: 10,
                  mainAxisSpacing: 10,
                ),
                itemCount: allTradThemes.length,
                itemBuilder: (_, idx) {
                  final spec = allTradThemes[idx];
                  final selected = c.themeId == spec.id;
                  return InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () => c.setTheme(spec.id),
                    child: Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: spec.baseBg,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(
                          color: selected ? spec.defaultAccent : spec.textMuted.withValues(alpha: 0.25),
                          width: selected ? 2.2 : 1,
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                width: 16,
                                height: 16,
                                decoration: BoxDecoration(
                                  shape: spec.coverStyle == 'vinyl' ? BoxShape.circle : BoxShape.rectangle,
                                  borderRadius: spec.coverStyle == 'vinyl' ? null : BorderRadius.circular(4),
                                  gradient: LinearGradient(colors: [spec.defaultAccent, spec.defaultSecondary]),
                                ),
                              ),
                              const Spacer(),
                              if (selected) Icon(Icons.check_circle_rounded, color: spec.defaultAccent, size: 18),
                            ],
                          ),
                          const Spacer(),
                          Text(
                            spec.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(color: spec.textPrimary, fontWeight: FontWeight.w800, fontSize: 13),
                          ),
                          Text(
                            spec.tagline,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(color: spec.textMuted, fontSize: 10.5),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
              const SizedBox(height: 18),

              // ---- 3. Library & Playback ----
              _sectionTitle('Library & Playback', p),
              Card(
                color: p.surface,
                child: Column(
                  children: [
                    SwitchListTile(
                      title: Text('Auto-Scan Device Media on Launch',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      subtitle: Text('Automatically refresh Music & Videos when opening the app',
                          style: TextStyle(color: p.textMuted, fontSize: 12)),
                      value: c.autoScanOnLaunch,
                      onChanged: (v) => c.setPreferenceBool('auto_scan_on_launch', v),
                    ),
                    const Divider(height: 1),
                    SwitchListTile(
                      title: Text('Live 48-Band FFT Spectrum Visualizer',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      value: c.showVisualizer,
                      onChanged: (v) => c.setPreferenceBool('show_visualizer', v),
                    ),
                    const Divider(height: 1),
                    SwitchListTile(
                      title: Text('Show Hi-Res Audio & Video Badges',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      value: c.showHiresBadge,
                      onChanged: (v) => c.setPreferenceBool('show_hires_badge', v),
                    ),
                    const Divider(height: 1),
                    ListTile(
                      leading: Icon(Icons.refresh_rounded, color: p.accent),
                      title: Text('Rescan Device Music & Videos Now',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700)),
                      subtitle: Text('${c.audioItems.length} songs • ${c.videoItems.length} videos indexed',
                          style: TextStyle(color: p.textMuted, fontSize: 12)),
                      onTap: () {
                        c.scanDeviceMedia();
                        Navigator.pop(context);
                      },
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _sectionTitle(String text, ResolvedPalette p) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 8),
      child: Text(
        text,
        style: TextStyle(color: p.accent, fontWeight: FontWeight.w800, fontSize: 13.5, letterSpacing: 0.4),
      ),
    );
  }
}

void showSleepTimerSheet(BuildContext context, TradPlayerController controller) {
  final p = controller.palette;
  showModalBottomSheet(
    context: context,
    backgroundColor: p.surface,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(22))),
    builder: (_) => Padding(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Sleep Timer (10s Smooth Fade-Out)',
              style: TextStyle(color: p.textPrimary, fontSize: 17, fontWeight: FontWeight.w800)),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final mins in const [5, 10, 15, 30, 45, 60])
                FilledButton.tonal(
                  onPressed: () {
                    controller.startSleepTimerMinutes(mins);
                    Navigator.pop(context);
                  },
                  child: Text('$mins min'),
                ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: () {
                    controller.startSleepEndOfTrack();
                    Navigator.pop(context);
                  },
                  child: const Text('End of Current Track'),
                ),
              ),
              const SizedBox(width: 8),
              TextButton(
                onPressed: () {
                  controller.cancelSleepTimer();
                  Navigator.pop(context);
                },
                child: const Text('Cancel Timer'),
              ),
            ],
          ),
        ],
      ),
    ),
  );
}

void showPlayStreamUrlDialog(BuildContext context, TradPlayerController controller) {
  final urlCtrl = TextEditingController();
  final titleCtrl = TextEditingController();
  bool isVideo = false;
  showDialog(
    context: context,
    builder: (_) => StatefulBuilder(
      builder: (ctx, setLocal) => AlertDialog(
        title: const Text('Play Audio / Video Stream URL'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: urlCtrl,
              autofocus: true,
              decoration: const InputDecoration(
                labelText: 'Direct Stream / Media URL',
                hintText: 'https://… (.mp3, .flac, .m3u8, .mp4)',
              ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: titleCtrl,
              decoration: const InputDecoration(labelText: 'Optional Title'),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Open as Video'),
              value: isVideo,
              onChanged: (v) => setLocal(() => isVideo = v ?? false),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            onPressed: () {
              controller.playStreamUrl(urlCtrl.text, title: titleCtrl.text, isVideo: isVideo);
              Navigator.pop(ctx);
            },
            child: const Text('Play'),
          ),
        ],
      ),
    ),
  );
}
