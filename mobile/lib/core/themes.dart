import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:image/image.dart' as img;

class TradThemeSpec {
  final String id;
  final String name;
  final String tagline;
  final bool isDark;
  final Color baseBg;
  final Color surfaceBg;
  final Color defaultAccent;
  final Color defaultSecondary;
  final Color textPrimary;
  final Color textMuted;
  final String coverStyle; // 'rounded' | 'vinyl'
  final bool ambientGradient;
  final double cardRadius;

  const TradThemeSpec({
    required this.id,
    required this.name,
    required this.tagline,
    required this.isDark,
    required this.baseBg,
    required this.surfaceBg,
    required this.defaultAccent,
    required this.defaultSecondary,
    required this.textPrimary,
    required this.textMuted,
    this.coverStyle = 'rounded',
    this.ambientGradient = true,
    this.cardRadius = 16,
  });
}

const List<TradThemeSpec> allTradThemes = [
  TradThemeSpec(
    id: 'chameleon_dark',
    name: 'Chameleon Dark',
    tagline: 'Signature adaptive dark prism with cover-tinted glow',
    isDark: true,
    baseBg: Color(0xFF0E1118),
    surfaceBg: Color(0xFF171C27),
    defaultAccent: Color(0xFF00E0C6),
    defaultSecondary: Color(0xFF6366F1),
    textPrimary: Color(0xFFF3F6FC),
    textMuted: Color(0xFF94A3B8),
  ),
  TradThemeSpec(
    id: 'chameleon_light',
    name: 'Chameleon Light',
    tagline: 'Daytime clean frosted glass tinted by album art',
    isDark: false,
    baseBg: Color(0xFFF4F6FA),
    surfaceBg: Color(0xFFFFFFFF),
    defaultAccent: Color(0xFF0284C7),
    defaultSecondary: Color(0xFF6366F1),
    textPrimary: Color(0xFF111827),
    textMuted: Color(0xFF64748B),
  ),
  TradThemeSpec(
    id: 'vinyl_classic',
    name: 'Vinyl Classic',
    tagline: 'Spinning analog vinyl disc with orbital progress ring',
    isDark: true,
    baseBg: Color(0xFF12100E),
    surfaceBg: Color(0xFF1E1A17),
    defaultAccent: Color(0xFFF59E0B),
    defaultSecondary: Color(0xFFD97706),
    textPrimary: Color(0xFFFAF5EE),
    textMuted: Color(0xFFA8A29E),
    coverStyle: 'vinyl',
  ),
  TradThemeSpec(
    id: 'redline',
    name: 'Redline',
    tagline: 'Pure OLED midnight black with crimson performance trim',
    isDark: true,
    baseBg: Color(0xFF050507),
    surfaceBg: Color(0xFF121216),
    defaultAccent: Color(0xFFFF2E55),
    defaultSecondary: Color(0xFFFF6B35),
    textPrimary: Color(0xFFF8FAFC),
    textMuted: Color(0xFF9CA3AF),
  ),
  TradThemeSpec(
    id: 'material_you',
    name: 'Material You',
    tagline: 'Dynamic pastel tonal surfaces inspired by Android 15',
    isDark: true,
    baseBg: Color(0xFF141218),
    surfaceBg: Color(0xFF211F26),
    defaultAccent: Color(0xFFD0BCFF),
    defaultSecondary: Color(0xFFCCC2DC),
    textPrimary: Color(0xFFE6E0E9),
    textMuted: Color(0xFFCAC4D0),
    cardRadius: 22,
  ),
  TradThemeSpec(
    id: 'flat_minimal',
    name: 'Flat Minimal',
    tagline: 'Zero-distraction obsidian capsule layout',
    isDark: true,
    baseBg: Color(0xFF09090B),
    surfaceBg: Color(0xFF141417),
    defaultAccent: Color(0xFF22C55E),
    defaultSecondary: Color(0xFF10B981),
    textPrimary: Color(0xFFFAFAFA),
    textMuted: Color(0xFFA1A1AA),
    ambientGradient: false,
    cardRadius: 12,
  ),
  TradThemeSpec(
    id: 'glass_ambient',
    name: 'Glass Ambient',
    tagline: 'Translucent deep sapphire glassmorphism',
    isDark: true,
    baseBg: Color(0xFF0A1120),
    surfaceBg: Color(0xFF142138),
    defaultAccent: Color(0xFF38BDF8),
    defaultSecondary: Color(0xFFA855F7),
    textPrimary: Color(0xFFF0F9FF),
    textMuted: Color(0xFF93C5FD),
    cardRadius: 20,
  ),
  TradThemeSpec(
    id: 'retro_deck',
    name: 'Retro Deck',
    tagline: 'Warm vintage hi-fi receiver with phosphor mint VU glow',
    isDark: true,
    baseBg: Color(0xFF111615),
    surfaceBg: Color(0xFF1A2321),
    defaultAccent: Color(0xFF34D399),
    defaultSecondary: Color(0xFFFBBF24),
    textPrimary: Color(0xFFECFDF5),
    textMuted: Color(0xFF6EE7B7),
    cardRadius: 10,
  ),
];

TradThemeSpec getThemeById(String id) {
  return allTradThemes.firstWhere(
    (t) => t.id == id,
    orElse: () => allTradThemes.first,
  );
}

String resolveActiveThemeId({
  required String themeId,
  required bool autoDayNight,
  required String dayThemeId,
  required String nightThemeId,
  int dayStartHour = 7,
  int nightStartHour = 19,
  int? nowHour,
}) {
  if (autoDayNight) {
    final h = nowHour ?? DateTime.now().hour;
    if (h >= dayStartHour && h < nightStartHour) {
      return getThemeById(dayThemeId).id;
    }
    return getThemeById(nightThemeId).id;
  }
  return getThemeById(themeId).id;
}

class ResolvedPalette {
  final TradThemeSpec spec;
  final Color bg;
  final Color surface;
  final Color accent;
  final Color secondary;
  final Color textPrimary;
  final Color textMuted;

  const ResolvedPalette({
    required this.spec,
    required this.bg,
    required this.surface,
    required this.accent,
    required this.secondary,
    required this.textPrimary,
    required this.textMuted,
  });

  ThemeData toThemeData() {
    final brightness = spec.isDark ? Brightness.dark : Brightness.light;
    final cs = ColorScheme(
      brightness: brightness,
      primary: accent,
      onPrimary: spec.isDark ? const Color(0xFF0A0D12) : Colors.white,
      secondary: secondary,
      onSecondary: Colors.white,
      error: const Color(0xFFEF4444),
      onError: Colors.white,
      surface: surface,
      onSurface: textPrimary,
    );
    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: cs,
      scaffoldBackgroundColor: bg,
      cardColor: surface,
      dividerColor: textMuted.withValues(alpha: 0.16),
      appBarTheme: AppBarTheme(
        backgroundColor: Colors.transparent,
        foregroundColor: textPrimary,
        elevation: 0,
      ),
      sliderTheme: SliderThemeData(
        activeTrackColor: accent,
        inactiveTrackColor: textMuted.withValues(alpha: 0.25),
        thumbColor: accent,
        overlayColor: accent.withValues(alpha: 0.18),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected) ? accent : textMuted,
        ),
        trackColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? accent.withValues(alpha: 0.35)
              : textMuted.withValues(alpha: 0.2),
        ),
      ),
    );
  }
}

Color _ensureReadableAccent(Color c, bool isDark) {
  final hsv = HSVColor.fromColor(c);
  final s = hsv.saturation.clamp(0.45, 0.90);
  final v = isDark ? hsv.value.clamp(0.74, 0.98) : hsv.value.clamp(0.42, 0.74);
  return HSVColor.fromAHSV(1.0, hsv.hue, s, v).toColor();
}

ResolvedPalette buildPalette({
  required String themeId,
  (Color, Color)? coverColors,
  bool chameleonEnabled = true,
}) {
  final spec = getThemeById(themeId);
  Color accent = spec.defaultAccent;
  Color secondary = spec.defaultSecondary;
  Color bg = spec.baseBg;
  Color surface = spec.surfaceBg;

  if (chameleonEnabled && coverColors != null) {
    accent = _ensureReadableAccent(coverColors.$1, spec.isDark);
    secondary = _ensureReadableAccent(coverColors.$2, spec.isDark);
    final tintStrength = spec.isDark ? 0.14 : 0.08;
    bg = Color.lerp(spec.baseBg, accent, tintStrength)!;
    surface = Color.lerp(spec.surfaceBg, accent, tintStrength * 0.85)!;
  }

  return ResolvedPalette(
    spec: spec,
    bg: bg,
    surface: surface,
    accent: accent,
    secondary: secondary,
    textPrimary: spec.textPrimary,
    textMuted: spec.textMuted,
  );
}

final Map<String, (Color, Color)?> _colorCache = {};

Future<(Color, Color)?> extractCoverColors(String? imagePath) async {
  if (imagePath == null || imagePath.isEmpty) return null;
  if (_colorCache.containsKey(imagePath)) return _colorCache[imagePath];
  try {
    final file = File(imagePath);
    if (!await file.exists()) return null;
    final bytes = await file.readAsBytes();
    final decoded = img.decodeImage(bytes);
    if (decoded == null) return null;
    final small = img.copyResize(decoded, width: 32, height: 32);

    final buckets = <int, List<int>>{};
    for (int y = 0; y < small.height; y++) {
      for (int x = 0; x < small.width; x++) {
        final px = small.getPixel(x, y);
        final r = px.r.toInt();
        final g = px.g.toInt();
        final b = px.b.toInt();
        final key = ((r >> 5) << 6) | ((g >> 5) << 3) | (b >> 5);
        final list = buckets.putIfAbsent(key, () => [0, 0, 0, 0]);
        list[0] += 1;
        list[1] += r;
        list[2] += g;
        list[3] += b;
      }
    }
    if (buckets.isEmpty) return null;

    final scored = <(double, Color)>[];
    for (final v in buckets.values) {
      final count = v[0];
      final col = Color.fromARGB(255, v[1] ~/ count, v[2] ~/ count, v[3] ~/ count);
      final hsv = HSVColor.fromColor(col);
      final vibrancy = math.pow(hsv.saturation, 1.35) * (1.0 - (hsv.value - 0.62).abs());
      final score = vibrancy * 0.72 + (count / 1024.0) * 0.28;
      scored.add((score, col));
    }
    scored.sort((a, b) => b.$1.compareTo(a.$1));
    final primary = scored.first.$2;
    Color secondary = scored.length > 1 ? scored[1].$2 : primary;
    final h1 = HSVColor.fromColor(primary);
    final h2 = HSVColor.fromColor(secondary);
    if ((h1.hue - h2.hue).abs() < 28) {
      secondary = HSVColor.fromAHSV(1.0, (h1.hue + 48) % 360, math.max(0.5, h1.saturation), math.max(0.65, h1.value)).toColor();
    }
    final res = (primary, secondary);
    _colorCache[imagePath] = res;
    return res;
  } catch (_) {
    return null;
  }
}
