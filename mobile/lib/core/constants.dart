/// Core Stellio & Trad Media Player constants shared with the desktop version.

const String appName = 'Trad Media Player';

const List<double> eq12Freqs = [
  31, 62, 125, 250, 500, 1000, 2000, 4000, 6000, 8000, 14000, 20000
];

const List<String> eq12Labels = [
  '31', '62', '125', '250', '500', '1K', '2K', '4K', '6K', '8K', '14K', '20K'
];

const List<double> eq20Freqs = [
  31, 45, 63, 90, 125, 180, 250, 350, 500, 700,
  1000, 1400, 2000, 2800, 4000, 5600, 8000, 11000, 16000, 20000
];

const List<String> eq20Labels = [
  '31', '45', '63', '90', '125', '180', '250', '350', '500', '700',
  '1K', '1.4K', '2K', '2.8K', '4K', '5.6K', '8K', '11K', '16K', '20K'
];

const Map<String, List<double>> eqPresets12 = {
  'Flat': [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  'Stellio Signature': [4.5, 3.8, 2.2, 0.8, -0.5, 0.5, 1.8, 3.0, 3.6, 4.2, 3.5, 2.8],
  'Rock': [5.0, 4.2, 2.8, 0.5, -1.5, -0.8, 1.5, 3.5, 4.2, 4.8, 4.0, 3.0],
  'Bass Boost': [8.5, 7.2, 5.2, 2.8, 0.5, 0.0, 0.0, 0.5, 1.0, 1.2, 1.0, 0.5],
  'Sub Bass Extreme': [10.0, 8.5, 6.0, 2.5, -0.5, -0.5, 0.5, 1.2, 2.0, 2.2, 1.5, 1.0],
  'Pop': [-1.0, 1.5, 3.5, 4.0, 2.5, 0.5, -0.5, 0.5, 1.8, 2.5, 2.0, 1.5],
  'Jazz': [3.0, 2.2, 1.2, 2.0, -1.2, -1.2, 0.5, 1.8, 2.5, 3.2, 3.0, 2.5],
  'Classical': [3.8, 3.0, 2.0, 1.0, -0.5, -0.5, 0.5, 1.8, 2.8, 3.6, 4.0, 3.2],
  'Electronic / EDM': [6.5, 5.5, 3.0, 0.0, -1.8, 0.5, 2.2, 3.8, 4.5, 5.0, 4.2, 3.5],
  'Hip-Hop / Rap': [7.0, 6.2, 3.8, 1.2, -1.0, -0.5, 1.2, 2.2, 3.0, 3.5, 2.8, 2.0],
  'R&B / Soul': [5.5, 4.5, 2.5, 0.5, -1.0, 0.8, 2.0, 2.8, 3.2, 3.5, 2.5, 1.8],
  'Acoustic': [2.5, 1.8, 1.0, 0.5, 1.5, 1.8, 2.5, 3.0, 2.8, 2.2, 1.5, 1.0],
  'Vocal Booster': [-2.0, -1.5, -0.5, 1.5, 3.8, 4.8, 4.5, 3.2, 1.5, 0.5, 0.0, -0.5],
  'Metal': [5.5, 4.5, 1.5, -1.5, -2.5, 0.5, 3.2, 4.5, 4.8, 4.2, 3.0, 2.0],
  'Treble Sparkle': [0.0, 0.0, 0.0, 0.0, 0.5, 1.0, 2.5, 4.5, 6.0, 7.2, 7.5, 6.5],
  'Lounge / Chill': [3.2, 2.5, 1.5, 0.0, -0.8, 0.2, 1.5, 2.2, 1.8, 1.2, 0.5, 0.0],
  'Headphones Hi-Fi': [3.5, 2.5, 1.0, -0.5, 0.0, 0.8, 1.8, 2.5, 3.2, 3.8, 3.2, 2.5],
  'Studio Reference': [0.5, 0.3, 0.0, 0.0, 0.0, 0.0, 0.2, 0.5, 0.5, 0.4, 0.3, 0.2],
};

class ReverbPreset {
  final String name;
  final double room;
  final double damping;
  final double level;

  const ReverbPreset(this.name, this.room, this.damping, this.level);
}

const List<ReverbPreset> reverbPresets = [
  ReverbPreset('Small Room', 0.25, 0.65, 0.18),
  ReverbPreset('Medium Room', 0.42, 0.52, 0.24),
  ReverbPreset('Large Room', 0.58, 0.44, 0.28),
  ReverbPreset('Medium Hall', 0.68, 0.38, 0.32),
  ReverbPreset('Large Hall', 0.80, 0.30, 0.36),
  ReverbPreset('Plate', 0.72, 0.22, 0.30),
  ReverbPreset('Cathedral', 0.92, 0.18, 0.45),
];

Map<String, dynamic> defaultDspState() => {
      'eq_enabled': true,
      'eq_mode': '12',
      'eq_preset': 'Stellio Signature',
      'eq_bands_12': List<double>.from(eqPresets12['Stellio Signature']!),
      'eq_bands_20': List<double>.filled(20, 0.0),
      'volume_amp_enabled': false,
      'volume_amp': 0.0,
      'z_bass_enabled': false,
      'z_bass': 35.0,
      'z_mids_enabled': false,
      'z_mids': 0.0,
      'z_treble_enabled': false,
      'z_treble': 25.0,
      'reverb_enabled': false,
      'reverb_preset': 'Medium Hall',
      'reverb_room': 0.68,
      'reverb_damping': 0.38,
      'reverb_level': 0.30,
      'echo_enabled': false,
      'echo_delay': 0.28,
      'echo_feedback': 0.35,
      'echo_mix': 0.24,
      'balance_enabled': false,
      'balance': 0.0,
      'stereo_width': 1.0,
      'speed_enabled': false,
      'speed': 1.0,
      'tone_enabled': false,
      'tone_semitones': 0.0,
      'compression_enabled': false,
      'comp_threshold': -16.0,
      'comp_ratio': 3.0,
      'agc_enabled': false,
      'agc_target': 0.32,
      'autowah_enabled': false,
      'autowah_depth': 0.55,
      'flanger_enabled': false,
      'flanger_rate': 0.45,
      'flanger_depth': 0.50,
      'limiter_enabled': true,
    };

String formatDurationMs(int ms) {
  final totalSec = (ms / 1000).floor().clamp(0, 864000);
  final hours = totalSec ~/ 3600;
  final mins = (totalSec % 3600) ~/ 60;
  final secs = totalSec % 60;
  if (hours > 0) {
    return '$hours:${mins.toString().padLeft(2, '0')}:${secs.toString().padLeft(2, '0')}';
  }
  return '$mins:${secs.toString().padLeft(2, '0')}';
}
