import 'package:flutter/material.dart';
import '../../core/constants.dart';
import '../../core/player_controller.dart';
import '../widgets/audio_visuals.dart';

/// Complete Stellio 12-Band & 20-Band Pro Parametric EQ + all 14 Live DSP Sound Effects!
class EqStudioTab extends StatelessWidget {
  final TradPlayerController controller;

  const EqStudioTab({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final p = c.palette;
    final is20 = c.dsp['eq_mode'] == '20';
    final eqEnabled = c.dsp['eq_enabled'] == true;
    final rawBands = (is20 ? c.dsp['eq_bands_20'] : c.dsp['eq_bands_12']) as List;
    final gains = rawBands.map((e) => (e as num).toDouble()).toList();
    final labels = is20 ? eq20Labels : eq12Labels;
    final activePreset = (c.dsp['eq_preset'] ?? 'Custom').toString();

    return ListView(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 115),
      children: [
        // ---- 1. Parametric & Graphic Equalizer Card ----
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: p.surface,
            borderRadius: BorderRadius.circular(p.spec.cardRadius),
            border: Border.all(color: p.accent.withValues(alpha: 0.24)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Stellio Equalizer',
                          style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w800, fontSize: 16),
                        ),
                        Text(
                          is20 ? '20-Band Pro Parametric Engine' : '12-Band (31 Hz – 20 kHz) Engine',
                          style: TextStyle(color: p.textMuted, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: '12', label: Text('12B')),
                      ButtonSegment(value: '20', label: Text('20B')),
                    ],
                    selected: {is20 ? '20' : '12'},
                    onSelectionChanged: (s) => c.updateDspParam('eq_mode', s.first),
                    showSelectedIcon: false,
                    style: ButtonStyle(
                      visualDensity: VisualDensity.compact,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Switch(
                    value: eqEnabled,
                    onChanged: (v) => c.updateDspParam('eq_enabled', v),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              // Preset Dropdown + Reset
              Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      value: eqPresets12.containsKey(activePreset) ? activePreset : null,
                      hint: Text(activePreset, style: TextStyle(color: p.textPrimary)),
                      dropdownColor: p.surface,
                      decoration: InputDecoration(
                        labelText: 'EQ Preset (18 Stellio Presets)',
                        isDense: true,
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                      items: eqPresets12.keys
                          .map((k) => DropdownMenuItem(value: k, child: Text(k)))
                          .toList(),
                      onChanged: (v) {
                        if (v != null) c.applyEqPreset(v);
                      },
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.filledTonal(
                    tooltip: 'Reset all EQ & 14 FX',
                    onPressed: c.resetAllDsp,
                    icon: const Icon(Icons.restart_alt_rounded),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // Interactive Touch-Draggable Curve
              InteractiveEqCurve(
                gains: gains,
                labels: labels,
                palette: p,
                onBandChanged: c.setEqBand,
              ),
              const SizedBox(height: 12),

              // Scrollable Vertical Band Sliders
              SizedBox(
                height: 168,
                child: ListView.builder(
                  scrollDirection: Axis.horizontal,
                  itemCount: gains.length,
                  itemBuilder: (_, i) {
                    return SizedBox(
                      width: is20 ? 38 : 44,
                      child: Column(
                        children: [
                          Text(
                            gains[i] >= 0 ? '+${gains[i].toStringAsFixed(0)}' : gains[i].toStringAsFixed(0),
                            style: TextStyle(color: p.accent, fontSize: 10, fontWeight: FontWeight.w700),
                          ),
                          Expanded(
                            child: RotatedBox(
                              quarterTurns: 3,
                              child: Slider(
                                value: gains[i].clamp(-12.0, 12.0),
                                min: -12.0,
                                max: 12.0,
                                onChanged: eqEnabled ? (v) => c.setEqBand(i, v) : null,
                              ),
                            ),
                          ),
                          Text(
                            labels[i],
                            style: TextStyle(color: p.textMuted, fontSize: 10, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
        ),

        const SizedBox(height: 16),
        Padding(
          padding: const EdgeInsets.only(left: 4, bottom: 8),
          child: Text(
            '14 Live Sound Effects (Stellio DSP)',
            style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w800, fontSize: 16),
          ),
        ),

        // 1. VolumeAmp
        _dspSliderCard(
          title: '1. VolumeAmp',
          subtitle: 'Pre-amp loudness gain booster',
          enabledKey: 'volume_amp_enabled',
          valueKey: 'volume_amp',
          min: -12,
          max: 12,
          unit: 'dB',
        ),
        // 2. Z-Bass
        _dspSliderCard(
          title: '2. Z-Bass',
          subtitle: 'Deep 85 Hz sub-bass low-shelf punch',
          enabledKey: 'z_bass_enabled',
          valueKey: 'z_bass',
          min: 0,
          max: 100,
          unit: '%',
        ),
        // 3. Z-Mids
        _dspSliderCard(
          title: '3. Z-Mids',
          subtitle: 'Vocal presence & acoustic clarity (1.4 kHz)',
          enabledKey: 'z_mids_enabled',
          valueKey: 'z_mids',
          min: -100,
          max: 100,
          unit: '%',
        ),
        // 4. Z-Treble
        _dspSliderCard(
          title: '4. Z-Treble',
          subtitle: 'High-shelf air & sparkle (10 kHz)',
          enabledKey: 'z_treble_enabled',
          valueKey: 'z_treble',
          min: 0,
          max: 100,
          unit: '%',
        ),

        // 5. Reverb (with 7 Room Presets!)
        _buildReverbCard(),

        // 6. Echo
        _dspMultiCard(
          title: '6. Echo',
          subtitle: 'Stereo ping-pong delay with feedback',
          enabledKey: 'echo_enabled',
          sliders: const [
            ('Delay', 'echo_delay', 0.05, 0.95, 's'),
            ('Feedback', 'echo_feedback', 0.0, 0.85, ''),
            ('Wet Mix', 'echo_mix', 0.0, 0.80, ''),
          ],
        ),

        // 7. Balance & Stereo Width
        _dspMultiCard(
          title: '7. Balance & Stereo Width',
          subtitle: 'Left/Right pan & Mid/Side stereo stage widener',
          enabledKey: 'balance_enabled',
          sliders: const [
            ('Balance (L/R)', 'balance', -1.0, 1.0, ''),
            ('Stereo Width', 'stereo_width', 0.0, 2.0, 'x'),
          ],
        ),

        // 8. Speed
        _dspSliderCard(
          title: '8. Speed',
          subtitle: 'Pitch-preserved playback tempo (0.5x – 2.0x)',
          enabledKey: 'speed_enabled',
          valueKey: 'speed',
          min: 0.5,
          max: 2.0,
          unit: 'x',
        ),

        // 9. Tone / Pitch
        _dspSliderCard(
          title: '9. Tone / Pitch',
          subtitle: 'Speed-independent semitone pitch shifter',
          enabledKey: 'tone_enabled',
          valueKey: 'tone_semitones',
          min: -12,
          max: 12,
          unit: 'st',
        ),

        // 10. Compression
        _dspMultiCard(
          title: '10. Compression',
          subtitle: 'Dynamic range compressor for consistent punch',
          enabledKey: 'compression_enabled',
          sliders: const [
            ('Threshold', 'comp_threshold', -40.0, 0.0, 'dB'),
            ('Ratio', 'comp_ratio', 1.0, 12.0, ':1'),
          ],
        ),

        // 11. AGC
        _dspSliderCard(
          title: '11. AGC (Auto Gain Control)',
          subtitle: 'Smooth automatic loudness leveling across tracks',
          enabledKey: 'agc_enabled',
          valueKey: 'agc_target',
          min: 0.1,
          max: 0.8,
          unit: '',
        ),

        // 12. AutoWah
        _dspSliderCard(
          title: '12. AutoWah',
          subtitle: 'Envelope-following resonant sweep filter',
          enabledKey: 'autowah_enabled',
          valueKey: 'autowah_depth',
          min: 0.0,
          max: 1.0,
          unit: '',
        ),

        // 13. Flanger
        _dspMultiCard(
          title: '13. Flanger',
          subtitle: 'LFO-modulated stereo comb sweep',
          enabledKey: 'flanger_enabled',
          sliders: const [
            ('Rate', 'flanger_rate', 0.05, 5.0, 'Hz'),
            ('Depth', 'flanger_depth', 0.0, 1.0, ''),
          ],
        ),

        // 14. Limiter
        Container(
          margin: const EdgeInsets.only(bottom: 10),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: p.surface,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: (c.dsp['limiter_enabled'] == true ? p.accent : p.textMuted).withValues(alpha: 0.25),
            ),
          ),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('14. Soft-Knee Peak Limiter',
                        style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 14)),
                    Text('Prevents clipping & distortion when boosting Bass/EQ',
                        style: TextStyle(color: p.textMuted, fontSize: 12)),
                  ],
                ),
              ),
              Switch(
                value: c.dsp['limiter_enabled'] == true,
                onChanged: (v) => c.updateDspParam('limiter_enabled', v),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _dspSliderCard({
    required String title,
    required String subtitle,
    required String enabledKey,
    required String valueKey,
    required double min,
    required double max,
    required String unit,
  }) {
    final c = controller;
    final p = c.palette;
    final en = c.dsp[enabledKey] == true;
    final val = ((c.dsp[valueKey] as num?)?.toDouble() ?? min).clamp(min, max);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
      decoration: BoxDecoration(
        color: p.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: (en ? p.accent : p.textMuted).withValues(alpha: en ? 0.42 : 0.14)),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 14)),
                    Text(subtitle, style: TextStyle(color: p.textMuted, fontSize: 11.5)),
                  ],
                ),
              ),
              Text(
                '${val.toStringAsFixed(max <= 5 ? 2 : 1)}$unit',
                style: TextStyle(color: en ? p.accent : p.textMuted, fontWeight: FontWeight.w700, fontSize: 12.5),
              ),
              const SizedBox(width: 6),
              Switch(
                value: en,
                onChanged: (v) => c.updateDspParam(enabledKey, v),
              ),
            ],
          ),
          Slider(
            value: val,
            min: min,
            max: max,
            onChanged: (v) {
              if (!en) c.updateDspParam(enabledKey, true);
              c.updateDspParam(valueKey, v);
            },
          ),
        ],
      ),
    );
  }

  Widget _dspMultiCard({
    required String title,
    required String subtitle,
    required String enabledKey,
    required List<(String, String, double, double, String)> sliders,
  }) {
    final c = controller;
    final p = c.palette;
    final en = c.dsp[enabledKey] == true;

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
      decoration: BoxDecoration(
        color: p.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: (en ? p.accent : p.textMuted).withValues(alpha: en ? 0.42 : 0.14)),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 14)),
                    Text(subtitle, style: TextStyle(color: p.textMuted, fontSize: 11.5)),
                  ],
                ),
              ),
              Switch(
                value: en,
                onChanged: (v) => c.updateDspParam(enabledKey, v),
              ),
            ],
          ),
          for (final s in sliders)
            Builder(builder: (_) {
              final val = ((c.dsp[s.$2] as num?)?.toDouble() ?? s.$3).clamp(s.$3, s.$4);
              return Row(
                children: [
                  SizedBox(
                    width: 82,
                    child: Text(s.$1, style: TextStyle(color: p.textMuted, fontSize: 11.5)),
                  ),
                  Expanded(
                    child: Slider(
                      value: val,
                      min: s.$3,
                      max: s.$4,
                      onChanged: (v) {
                        if (!en) c.updateDspParam(enabledKey, true);
                        c.updateDspParam(s.$2, v);
                      },
                    ),
                  ),
                  SizedBox(
                    width: 48,
                    child: Text(
                      '${val.toStringAsFixed(s.$4 <= 5 ? 2 : 1)}${s.$5}',
                      textAlign: TextAlign.right,
                      style: TextStyle(color: en ? p.accent : p.textMuted, fontSize: 11, fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              );
            }),
        ],
      ),
    );
  }

  Widget _buildReverbCard() {
    final c = controller;
    final p = c.palette;
    final en = c.dsp['reverb_enabled'] == true;
    final activePreset = (c.dsp['reverb_preset'] ?? 'Medium Hall').toString();

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 12),
      decoration: BoxDecoration(
        color: p.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: (en ? p.accent : p.textMuted).withValues(alpha: en ? 0.42 : 0.14)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('5. Reverb (7 Acoustic Spaces)',
                        style: TextStyle(color: p.textPrimary, fontWeight: FontWeight.w700, fontSize: 14)),
                    Text('Freeverb stereo room simulation', style: TextStyle(color: p.textMuted, fontSize: 11.5)),
                  ],
                ),
              ),
              Switch(
                value: en,
                onChanged: (v) => c.updateDspParam('reverb_enabled', v),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 6,
            runSpacing: 4,
            children: [
              for (final rp in reverbPresets)
                ChoiceChip(
                  label: Text(rp.name, style: const TextStyle(fontSize: 11.5)),
                  selected: en && activePreset == rp.name,
                  selectedColor: p.accent,
                  labelStyle: TextStyle(
                    color: (en && activePreset == rp.name) ? Colors.black : p.textPrimary,
                    fontWeight: FontWeight.w600,
                  ),
                  onSelected: (_) => c.applyReverbPreset(rp),
                ),
            ],
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              SizedBox(width: 64, child: Text('Wet Level', style: TextStyle(color: p.textMuted, fontSize: 11.5))),
              Expanded(
                child: Slider(
                  value: ((c.dsp['reverb_level'] as num?)?.toDouble() ?? 0.3).clamp(0.0, 0.85),
                  min: 0.0,
                  max: 0.85,
                  onChanged: (v) {
                    if (!en) c.updateDspParam('reverb_enabled', true);
                    c.updateDspParam('reverb_level', v);
                  },
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
