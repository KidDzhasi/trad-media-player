import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../core/themes.dart';

/// Stellio Waveform Seekbar with touch/drag scrub & A-B Loop markers.
class WaveformSeekBar extends StatelessWidget {
  final List<double> peaks;
  final double fraction;
  final ResolvedPalette palette;
  final double? loopA;
  final double? loopB;
  final ValueChanged<double> onSeek;
  final double height;

  const WaveformSeekBar({
    super.key,
    required this.peaks,
    required this.fraction,
    required this.palette,
    required this.onSeek,
    this.loopA,
    this.loopB,
    this.height = 40,
  });

  void _handleTouch(Offset localPos, double width) {
    if (width <= 0) return;
    onSeek((localPos.dx / width).clamp(0.0, 1.0));
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final w = constraints.maxWidth;
        return GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapDown: (d) => _handleTouch(d.localPosition, w),
          onHorizontalDragUpdate: (d) => _handleTouch(d.localPosition, w),
          child: SizedBox(
            height: height,
            width: double.infinity,
            child: CustomPaint(
              painter: _WaveformPainter(
                peaks: peaks,
                fraction: fraction,
                palette: palette,
                loopA: loopA,
                loopB: loopB,
              ),
            ),
          ),
        );
      },
    );
  }
}

class _WaveformPainter extends CustomPainter {
  final List<double> peaks;
  final double fraction;
  final ResolvedPalette palette;
  final double? loopA;
  final double? loopB;

  _WaveformPainter({
    required this.peaks,
    required this.fraction,
    required this.palette,
    this.loopA,
    this.loopB,
  });

  @override
  void paint(Canvas canvas, Size size) {
    if (peaks.isEmpty || size.width <= 0) return;
    final n = peaks.length;
    final step = size.width / n;
    final barW = math.max(1.8, step * 0.56);
    final midY = size.height * 0.5;
    final playX = fraction * size.width;

    // A-B Loop highlight band
    if (loopA != null && loopB != null) {
      final aX = loopA! * size.width;
      final bX = loopB! * size.width;
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTRB(aX, 2, bX, size.height - 2),
          const Radius.circular(4),
        ),
        Paint()..color = palette.accent.withValues(alpha: 0.18),
      );
    }

    final playedPaint = Paint()..style = PaintingStyle.fill;
    final unplayedPaint = Paint()
      ..style = PaintingStyle.fill
      ..color = palette.textMuted.withValues(alpha: 0.28);

    for (int i = 0; i < n; i++) {
      final x = i * step + (step - barW) * 0.5;
      final bh = math.max(3.5, peaks[i] * (size.height - 6));
      final rect = RRect.fromRectAndRadius(
        Rect.fromLTWH(x, midY - bh * 0.5, barW, bh),
        Radius.circular(barW * 0.5),
      );
      if (x + barW * 0.5 <= playX) {
        final t = i / math.max(1, n - 1);
        playedPaint.color = Color.lerp(palette.accent, palette.secondary, t)!;
        canvas.drawRRect(rect, playedPaint);
      } else {
        canvas.drawRRect(rect, unplayedPaint);
      }
    }

    // Playhead needle
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromCenter(center: Offset(playX.clamp(2, size.width - 2), midY), width: 3.2, height: size.height - 2),
        const Radius.circular(2),
      ),
      Paint()..color = palette.accent,
    );
  }

  @override
  bool shouldRepaint(covariant _WaveformPainter old) =>
      old.fraction != fraction ||
      old.peaks != peaks ||
      old.palette.accent != palette.accent ||
      old.loopA != loopA ||
      old.loopB != loopB;
}

/// Live 48-Band FFT Spectrum Visualizer
class SpectrumVisualizer extends StatelessWidget {
  final List<double> bandsDb;
  final ResolvedPalette palette;
  final double height;

  const SpectrumVisualizer({
    super.key,
    required this.bandsDb,
    required this.palette,
    this.height = 46,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: height,
      width: double.infinity,
      child: CustomPaint(
        painter: _SpectrumPainter(bandsDb: bandsDb, palette: palette),
      ),
    );
  }
}

class _SpectrumPainter extends CustomPainter {
  final List<double> bandsDb;
  final ResolvedPalette palette;

  _SpectrumPainter({required this.bandsDb, required this.palette});

  @override
  void paint(Canvas canvas, Size size) {
    final n = bandsDb.length;
    if (n == 0) return;
    final step = size.width / n;
    final barW = math.max(2.0, step * 0.62);
    final paint = Paint()..style = PaintingStyle.fill;

    for (int i = 0; i < n; i++) {
      final norm = ((bandsDb[i] + 76.0) / 76.0).clamp(0.05, 1.0);
      final h = norm * (size.height - 4);
      final x = i * step + (step - barW) * 0.5;
      final t = i / math.max(1, n - 1);
      paint.color = Color.lerp(palette.accent, palette.secondary, t)!.withValues(alpha: 0.85);
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTWH(x, size.height - h, barW, h),
          Radius.circular(barW * 0.5),
        ),
        paint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _SpectrumPainter old) =>
      old.bandsDb != bandsDb || old.palette.accent != palette.accent;
}

/// Cover Art Widget supporting both Rounded Square & Stellio Rotating Vinyl Classic disc!
class TradCoverArt extends StatefulWidget {
  final String? coverPath;
  final ResolvedPalette palette;
  final double size;
  final bool isPlaying;
  final double progress;
  final bool allowVinyl;

  const TradCoverArt({
    super.key,
    required this.coverPath,
    required this.palette,
    required this.size,
    this.isPlaying = false,
    this.progress = 0.0,
    this.allowVinyl = true,
  });

  @override
  State<TradCoverArt> createState() => _TradCoverArtState();
}

class _TradCoverArtState extends State<TradCoverArt> with SingleTickerProviderStateMixin {
  late final AnimationController _spinCtrl;

  @override
  void initState() {
    super.initState();
    _spinCtrl = AnimationController(vsync: this, duration: const Duration(seconds: 16));
    if (widget.isPlaying) _spinCtrl.repeat();
  }

  @override
  void didUpdateWidget(covariant TradCoverArt oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isPlaying && !_spinCtrl.isAnimating) {
      _spinCtrl.repeat();
    } else if (!widget.isPlaying && _spinCtrl.isAnimating) {
      _spinCtrl.stop();
    }
  }

  @override
  void dispose() {
    _spinCtrl.dispose();
    super.dispose();
  }

  Widget _buildImage(double s) {
    final p = widget.coverPath;
    if (p != null && p.isNotEmpty && File(p).existsSync()) {
      return Image.file(
        File(p),
        width: s,
        height: s,
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) => _placeholder(s),
      );
    }
    return _placeholder(s);
  }

  Widget _placeholder(double s) {
    return Container(
      width: s,
      height: s,
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [
            widget.palette.accent.withValues(alpha: 0.85),
            widget.palette.secondary.withValues(alpha: 0.85),
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
      ),
      child: Icon(Icons.music_note_rounded, size: s * 0.42, color: Colors.white),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isVinyl = widget.allowVinyl && widget.palette.spec.coverStyle == 'vinyl';
    if (!isVinyl) {
      return Container(
        width: widget.size,
        height: widget.size,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(widget.size > 80 ? 20 : 10),
          boxShadow: widget.size > 80
              ? [
                  BoxShadow(
                    color: widget.palette.accent.withValues(alpha: 0.25),
                    blurRadius: 28,
                    offset: const Offset(0, 12),
                  ),
                ]
              : null,
        ),
        clipBehavior: Clip.antiAlias,
        child: _buildImage(widget.size),
      );
    }

    // Rotating Vinyl Classic Disc with Orbital Progress Arc!
    return SizedBox(
      width: widget.size,
      height: widget.size,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: Size(widget.size, widget.size),
            painter: _VinylRingPainter(progress: widget.progress, palette: widget.palette),
          ),
          RotationTransition(
            turns: _spinCtrl,
            child: Container(
              width: widget.size * 0.88,
              height: widget.size * 0.88,
              decoration: const BoxDecoration(
                shape: BoxShape.circle,
                color: Color(0xFF141414),
              ),
              child: Stack(
                alignment: Alignment.center,
                children: [
                  ClipOval(child: _buildImage(widget.size * 0.72)),
                  Container(
                    width: widget.size * 0.16,
                    height: widget.size * 0.16,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: widget.palette.bg,
                      border: Border.all(color: widget.palette.accent, width: 2.5),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _VinylRingPainter extends CustomPainter {
  final double progress;
  final ResolvedPalette palette;

  _VinylRingPainter({required this.progress, required this.palette});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.width / 2 - 3;
    canvas.drawCircle(
      center,
      radius,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3.5
        ..color = palette.textMuted.withValues(alpha: 0.2),
    );
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -math.pi / 2,
      2 * math.pi * progress.clamp(0.0, 1.0),
      false,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3.8
        ..strokeCap = StrokeCap.round
        ..color = palette.accent,
    );
  }

  @override
  bool shouldRepaint(covariant _VinylRingPainter old) =>
      old.progress != progress || old.palette.accent != palette.accent;
}

/// Interactive Touch-Draggable 12/20-Band Parametric Equalizer Curve!
class InteractiveEqCurve extends StatelessWidget {
  final List<double> gains;
  final List<String> labels;
  final ResolvedPalette palette;
  final void Function(int bandIndex, double gainDb) onBandChanged;

  const InteractiveEqCurve({
    super.key,
    required this.gains,
    required this.labels,
    required this.palette,
    required this.onBandChanged,
  });

  void _updateFromTouch(Offset pos, Size size) {
    if (gains.isEmpty || size.width <= 0 || size.height <= 0) return;
    final idx = ((pos.dx / size.width) * gains.length).floor().clamp(0, gains.length - 1);
    final normY = 1.0 - ((pos.dy - 14) / (size.height - 28)).clamp(0.0, 1.0);
    final db = (normY * 24.0) - 12.0;
    onBandChanged(idx, double.parse(db.toStringAsFixed(1)));
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final size = Size(constraints.maxWidth, 155);
        return GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapDown: (d) => _updateFromTouch(d.localPosition, size),
          onPanUpdate: (d) => _updateFromTouch(d.localPosition, size),
          child: Container(
            height: size.height,
            decoration: BoxDecoration(
              color: palette.bg.withValues(alpha: 0.65),
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: palette.accent.withValues(alpha: 0.25)),
            ),
            child: CustomPaint(
              size: size,
              painter: _EqCurvePainter(gains: gains, palette: palette),
            ),
          ),
        );
      },
    );
  }
}

class _EqCurvePainter extends CustomPainter {
  final List<double> gains;
  final ResolvedPalette palette;

  _EqCurvePainter({required this.gains, required this.palette});

  @override
  void paint(Canvas canvas, Size size) {
    if (gains.isEmpty) return;
    final n = gains.length;
    final midY = size.height * 0.5;

    // 0 dB center line + +/-6 dB gridlines
    final gridPaint = Paint()
      ..color = palette.textMuted.withValues(alpha: 0.16)
      ..strokeWidth = 1;
    for (final frac in [0.25, 0.5, 0.75]) {
      final y = size.height * frac;
      canvas.drawLine(Offset(10, y), Offset(size.width - 10, y), gridPaint);
    }

    final pts = <Offset>[];
    for (int i = 0; i < n; i++) {
      final x = 14 + (i / math.max(1, n - 1)) * (size.width - 28);
      final norm = (gains[i].clamp(-12.0, 12.0) + 12.0) / 24.0;
      final y = (size.height - 14) - norm * (size.height - 28);
      pts.add(Offset(x, y));
    }

    final curve = Path()..moveTo(pts.first.dx, pts.first.dy);
    for (int i = 0; i < pts.length - 1; i++) {
      final p0 = pts[i];
      final p1 = pts[i + 1];
      final cx = (p0.dx + p1.dx) * 0.5;
      curve.cubicTo(cx, p0.dy, cx, p1.dy, p1.dx, p1.dy);
    }

    // Filled area under curve
    final fill = Path.from(curve)
      ..lineTo(pts.last.dx, midY)
      ..lineTo(pts.first.dx, midY)
      ..close();
    canvas.drawPath(
      fill,
      Paint()
        ..shader = LinearGradient(
          colors: [palette.accent.withValues(alpha: 0.35), palette.secondary.withValues(alpha: 0.08)],
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
        ).createShader(Rect.fromLTWH(0, 0, size.width, size.height)),
    );

    // Glowing stroke
    canvas.drawPath(
      curve,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.8
        ..strokeCap = StrokeCap.round
        ..shader = LinearGradient(colors: [palette.accent, palette.secondary])
            .createShader(Rect.fromLTWH(0, 0, size.width, size.height)),
    );

    // Control nodes
    for (final p in pts) {
      canvas.drawCircle(p, 4.5, Paint()..color = palette.accent);
      canvas.drawCircle(p, 2.2, Paint()..color = palette.bg);
    }
  }

  @override
  bool shouldRepaint(covariant _EqCurvePainter old) =>
      old.gains != gains || old.palette.accent != palette.accent;
}
