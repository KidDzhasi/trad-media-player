import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trad_media_player_mobile/core/constants.dart';
import 'package:trad_media_player_mobile/core/lyrics_service.dart';
import 'package:trad_media_player_mobile/core/player_controller.dart';
import 'package:trad_media_player_mobile/core/themes.dart';
import 'package:trad_media_player_mobile/main.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('LRC parser & live sync offset highlight exact karaoke line', () {
    const raw = '''
[00:00.00] First line
[00:05.50] Second line
[00:12.00] Third line
''';
    final lines = parseLrc(raw);
    expect(lines.length, 3);
    expect(activeLyricIndex(lines, 6.0), 1);
    expect(activeLyricIndex(lines, 11.6, offsetSec: 0.5), 2);
  });

  test('All 8 Stellio themes & Auto Day/Night resolver work', () {
    expect(allTradThemes.length, 8);
    expect(
      resolveActiveThemeId(
        themeId: 'redline',
        autoDayNight: true,
        dayThemeId: 'chameleon_light',
        nightThemeId: 'vinyl_classic',
        nowHour: 13,
      ),
      'chameleon_light',
    );
    expect(
      resolveActiveThemeId(
        themeId: 'redline',
        autoDayNight: true,
        dayThemeId: 'chameleon_light',
        nightThemeId: 'vinyl_classic',
        nowHour: 22,
      ),
      'vinyl_classic',
    );
  });

  test('Controller applies Stellio 12/20-band EQ presets, 14 DSP params & playlists', () {
    final c = TradPlayerController();
    c.applyEqPreset('Bass Boost');
    expect(c.dsp['eq_preset'], 'Bass Boost');
    expect((c.dsp['eq_bands_12'] as List).first, 8.5);
    expect((c.dsp['eq_bands_20'] as List).length, 20);

    c.applyReverbPreset(reverbPresets.last); // Cathedral
    expect(c.dsp['reverb_enabled'], true);
    expect(c.dsp['reverb_preset'], 'Cathedral');

    c.createPlaylist('Workout Mix');
    expect(c.playlists.length, 1);
    expect(c.playlists.first.name, 'Workout Mix');
    c.dispose();
  });

  testWidgets('TradMobileApp renders Music, Videos & EQ Studio tabs cleanly', (tester) async {
    await tester.pumpWidget(const TradMobileApp(autoScan: false));
    await tester.pumpAndSettle();

    expect(find.text('Music'), findsOneWidget);
    expect(find.text('Videos'), findsOneWidget);
    expect(find.text('EQ & 14 FX'), findsOneWidget);

    // Switch to Videos tab
    await tester.tap(find.text('Videos'));
    await tester.pumpAndSettle();
    expect(find.text('Videos Tab Ready'), findsOneWidget);

    // Switch to EQ & 14 FX Studio tab
    await tester.tap(find.text('EQ & 14 FX'));
    await tester.pumpAndSettle();
    expect(find.text('Stellio Equalizer'), findsOneWidget);
    expect(find.text('1. VolumeAmp'), findsOneWidget);
  });
}
