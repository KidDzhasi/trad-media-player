"""Custom Cairo GTK4 widgets: Waveform Seekbar, Live Spectrum Visualizer, Vinyl/Cover Art, and Parametric EQ Curve."""

from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Callable

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from trad_player.core.themes import ResolvedPalette  # noqa: E402
from trad_player.core.waveform import generate_fallback_waveform  # noqa: E402


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class WaveformSeekBar(Gtk.DrawingArea):
    """Iconic horizontal mirrored waveform seekbar with smooth click/drag scrubbing."""

    def __init__(self, on_seek_fraction: Callable[[float], None]):
        super().__init__()
        self._on_seek_fraction = on_seek_fraction
        self._peaks: list[float] = generate_fallback_waveform("trad-default")
        self._fraction: float = 0.0
        self._hover_fraction: float | None = None
        self._dragging: bool = False
        self._palette: ResolvedPalette | None = None
        self._ab_a: float | None = None
        self._ab_b: float | None = None

        self.set_content_height(44)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick.new()
        click.connect("pressed", self._on_pressed)
        click.connect("released", self._on_released)
        self.add_controller(click)

        drag = Gtk.GestureDrag.new()
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)

        motion = Gtk.EventControllerMotion.new()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", self._on_leave)
        self.add_controller(motion)

    def set_palette(self, palette: ResolvedPalette) -> None:
        self._palette = palette
        self.queue_draw()

    def set_peaks(self, peaks: list[float]) -> None:
        if peaks:
            self._peaks = peaks
            self.queue_draw()

    def set_fraction(self, fraction: float) -> None:
        if not self._dragging:
            self._fraction = max(0.0, min(1.0, fraction))
            self.queue_draw()

    def set_ab_markers(self, a_frac: float | None, b_frac: float | None) -> None:
        self._ab_a = a_frac
        self._ab_b = b_frac
        self.queue_draw()

    def _x_to_frac(self, x: float) -> float:
        w = max(1, self.get_width())
        return max(0.0, min(1.0, x / w))

    def _on_pressed(self, _g, _n, x: float, _y: float) -> None:
        self._dragging = True
        self._fraction = self._x_to_frac(x)
        self.queue_draw()

    def _on_released(self, _g, _n, x: float, _y: float) -> None:
        self._dragging = False
        self._fraction = self._x_to_frac(x)
        self._on_seek_fraction(self._fraction)
        self.queue_draw()

    def _on_drag_update(self, g, dx: float, _dy: float) -> None:
        ok, sx, _sy = g.get_start_point()
        if ok:
            self._dragging = True
            self._fraction = self._x_to_frac(sx + dx)
            self.queue_draw()

    def _on_drag_end(self, g, dx: float, _dy: float) -> None:
        ok, sx, _sy = g.get_start_point()
        self._dragging = False
        if ok:
            self._fraction = self._x_to_frac(sx + dx)
            self._on_seek_fraction(self._fraction)
            self.queue_draw()

    def _on_motion(self, _ctrl, x: float, _y: float) -> None:
        self._hover_fraction = self._x_to_frac(x)
        self.queue_draw()

    def _on_leave(self, _ctrl) -> None:
        self._hover_fraction = None
        self.queue_draw()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        if width <= 4 or height <= 4:
            return
        acc = self._palette.norm(self._palette.accent) if self._palette else (0.0, 0.88, 0.78)
        sec = self._palette.norm(self._palette.secondary) if self._palette else (0.31, 0.53, 0.97)
        txt = self._palette.norm(self._palette.text) if self._palette else (0.95, 0.96, 0.98)
        style = self._palette.spec.seekbar_style if self._palette else "waveform"

        # Optional A-B loop shaded region
        if self._ab_a is not None and self._ab_b is not None and self._ab_b > self._ab_a:
            ax = self._ab_a * width
            bx = self._ab_b * width
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.16)
            _rounded_rect(cr, ax, 2, bx - ax, height - 4, 6)
            cr.fill()

        mid_y = height / 2.0
        px = max(2.0, min(width - 2.0, self._fraction * width))
        played_grad = cairo.LinearGradient(0, 0, width, 0)
        played_grad.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], 0.96)
        played_grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], 0.96)

        if style == "laser":
            # Redline OLED: razor-sharp horizontal laser beam + angular diamond marker
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.16)
            cr.rectangle(0, mid_y - 1.5, width, 3.0)
            cr.fill()
            cr.set_source(played_grad)
            cr.rectangle(0, mid_y - 2.0, px, 4.0)
            cr.fill()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 1.0)
            cr.move_to(px, mid_y - 6.5)
            cr.line_to(px + 5.0, mid_y)
            cr.line_to(px, mid_y + 6.5)
            cr.line_to(px - 5.0, mid_y)
            cr.close_path()
            cr.fill()
            return

        if style == "wavy":
            # Material You: expressive sine-wave played track + smooth straight unplayed + pill thumb
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.22)
            cr.set_line_width(3.0)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.move_to(px, mid_y)
            cr.line_to(width - 4, mid_y)
            cr.stroke()

            cr.set_source(played_grad)
            cr.set_line_width(3.4)
            step_x = 3.0
            x = 4.0
            cr.move_to(x, mid_y + math.sin(x * 0.22) * 3.6)
            while x <= px:
                cr.line_to(x, mid_y + math.sin(x * 0.22) * 3.6)
                x += step_x
            cr.stroke()

            cr.set_source_rgba(acc[0], acc[1], acc[2], 1.0)
            _rounded_rect(cr, px - 3.0, mid_y - 7.5, 6.0, 15.0, 3.0)
            cr.fill()
            return

        if style == "hairline":
            # Flat Minimal: stark ultra-thin 2px hairline + crisp circular playhead dot
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.24)
            cr.rectangle(0, mid_y - 1.0, width, 2.0)
            cr.fill()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.96)
            cr.rectangle(0, mid_y - 1.2, px, 2.4)
            cr.fill()
            cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
            cr.arc(px, mid_y, 4.8, 0, 2 * math.pi)
            cr.fill()
            return

        if style == "glow_pill":
            # Glass Ambient: thick frosted glass capsule track with luminous gradient fill
            bar_h = min(10.0, height * 0.42)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.14)
            _rounded_rect(cr, 0, mid_y - bar_h / 2.0, width, bar_h, bar_h / 2.0)
            cr.fill()
            cr.set_source(played_grad)
            _rounded_rect(cr, 0, mid_y - bar_h / 2.0, max(bar_h, px), bar_h, bar_h / 2.0)
            cr.fill()
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.92)
            cr.arc(px, mid_y, bar_h * 0.56, 0, 2 * math.pi)
            cr.fill()
            return

        if style == "led_segments":
            # Retro Deck: vintage discrete illuminated LED segment blocks
            segs = max(18, int(width / 10))
            seg_step = width / segs
            seg_w = max(3.0, seg_step - 2.6)
            seg_h = min(11.0, height * 0.52)
            for i in range(segs):
                frac = i / max(1, segs - 1)
                sx = i * seg_step + 1.0
                if frac <= self._fraction:
                    cr.set_source_rgba(acc[0], acc[1], acc[2], 0.95)
                else:
                    cr.set_source_rgba(0.18, 0.22, 0.26, 0.35)
                cr.rectangle(sx, mid_y - seg_h / 2.0, seg_w, seg_h)
                cr.fill()
            return

        if style == "needle":
            # Vinyl Classic: warm analog groove line with golden diamond needle head
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.20)
            cr.set_line_width(2.0)
            cr.move_to(0, mid_y)
            cr.line_to(width, mid_y)
            cr.stroke()
            cr.set_source(played_grad)
            cr.set_line_width(3.2)
            cr.move_to(0, mid_y)
            cr.line_to(px, mid_y)
            cr.stroke()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.30)
            cr.arc(px, mid_y, 7.5, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 1.0)
            cr.arc(px, mid_y, 4.2, 0, 2 * math.pi)
            cr.fill()
            return

        # Default "waveform" (Chameleon Dark / Chameleon Light)
        n = len(self._peaks)
        step = width / max(1, n)
        bar_w = max(1.6, step * 0.62)
        max_h = (height - 8) * 0.92

        for i, amp in enumerate(self._peaks):
            cx = (i + 0.5) * step
            frac = i / max(1, n - 1)
            bh = max(3.5, amp * max_h)
            x = cx - bar_w / 2.0
            y = mid_y - bh / 2.0

            if frac <= self._fraction:
                cr.set_source(played_grad)
            elif self._hover_fraction is not None and frac <= self._hover_fraction:
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.45)
            else:
                cr.set_source_rgba(txt[0], txt[1], txt[2], 0.20)

            _rounded_rect(cr, x, y, bar_w, bh, bar_w / 2.0)
            cr.fill()

        # Crisp playhead needle
        cr.set_source_rgba(acc[0], acc[1], acc[2], 1.0)
        _rounded_rect(cr, px - 1.5, 2, 3.0, height - 4, 1.5)
        cr.fill()


class SpectrumVisualizer(Gtk.DrawingArea):
    """Live 48-band FFT spectrum visualizer with peak-hold caps and Chameleon gradient."""

    def __init__(self, bands: int = 48):
        super().__init__()
        self._bands = bands
        self._levels: list[float] = [0.05] * bands
        self._peaks: list[float] = [0.05] * bands
        self._palette: ResolvedPalette | None = None
        self._phase: float = 0.0
        self._active: bool = False

        self.set_content_height(68)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def set_palette(self, palette: ResolvedPalette) -> None:
        self._palette = palette
        self.queue_draw()

    def set_active(self, active: bool) -> None:
        self._active = active

    def update_magnitudes(self, db_values: list[float]) -> None:
        if not db_values:
            return
        n = min(self._bands, len(db_values))
        for i in range(n):
            # Map -72..0 dB to 0..1 with slight perceptual bass/mid lift
            norm = max(0.0, min(1.0, (db_values[i] + 72.0) / 68.0))
            norm = norm ** 1.15
            # Smooth attack/decay
            prev = self._levels[i]
            self._levels[i] = prev + (norm - prev) * (0.55 if norm > prev else 0.28)
            if self._levels[i] >= self._peaks[i]:
                self._peaks[i] = self._levels[i]
            else:
                self._peaks[i] = max(self._levels[i], self._peaks[i] - 0.018)
        self.queue_draw()

    def tick_idle(self) -> None:
        """Gentle ambient breathing when paused or silent."""
        self._phase += 0.08
        for i in range(self._bands):
            target = 0.06 + 0.05 * (0.5 + 0.5 * math.sin(self._phase + i * 0.25))
            self._levels[i] += (target - self._levels[i]) * 0.14
            self._peaks[i] = max(self._levels[i], self._peaks[i] - 0.015)
        self.queue_draw()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        if width <= 4 or height <= 4:
            return
        acc = self._palette.norm(self._palette.accent) if self._palette else (0.0, 0.88, 0.78)
        sec = self._palette.norm(self._palette.secondary) if self._palette else (0.31, 0.53, 0.97)
        txt = self._palette.norm(self._palette.text) if self._palette else (1.0, 1.0, 1.0)
        style = self._palette.spec.spectrum_style if self._palette else "bars"

        step = width / max(1, self._bands)
        usable_h = height - 6

        if style == "ribbon":
            # Glass Ambient: smooth translucent ribbon wave curve
            cr.move_to(0, height)
            for i in range(self._bands):
                x = (i + 0.5) * step
                y = height - max(3.0, self._levels[i] * usable_h)
                cr.line_to(x, y)
            cr.line_to(width, height)
            cr.close_path()
            g = cairo.LinearGradient(0, 0, width, height)
            g.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], 0.55)
            g.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], 0.16)
            cr.set_source(g)
            cr.fill()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.95)
            cr.set_line_width(2.0)
            for i in range(self._bands):
                x = (i + 0.5) * step
                y = height - max(3.0, self._levels[i] * usable_h)
                if i == 0:
                    cr.move_to(x, y)
                else:
                    cr.line_to(x, y)
            cr.stroke()
            return

        if style == "led_vu":
            # Retro Deck: discrete stacked rectangular LED bricks
            bars = min(24, self._bands)
            bstep = width / bars
            bw = max(3.0, bstep * 0.72)
            rows = max(4, int(usable_h / 5))
            for i in range(bars):
                lvl = self._levels[int(i * self._bands / bars)]
                lit = int(round(lvl * rows))
                x = i * bstep + (bstep - bw) / 2.0
                for r in range(rows):
                    ry = height - (r + 1) * (usable_h / rows)
                    if r < lit:
                        if r > rows * 0.75:
                            cr.set_source_rgba(0.95, 0.25, 0.20, 0.95)
                        else:
                            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.92)
                    else:
                        cr.set_source_rgba(0.20, 0.24, 0.28, 0.22)
                    cr.rectangle(x, ry, bw, max(2.0, (usable_h / rows) - 1.5))
                    cr.fill()
            return

        if style == "spikes":
            # Redline OLED: crisp razor-sharp angular neon spikes
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.95)
            cr.set_line_width(1.6)
            for i in range(self._bands):
                x = (i + 0.5) * step
                bh = max(2.0, self._levels[i] * usable_h)
                cr.move_to(x, height)
                cr.line_to(x, height - bh)
            cr.stroke()
            return

        if style == "analog":
            # Vinyl Classic: warm center-mirrored analog wave bars
            mid = height / 2.0
            bar_w = max(2.0, step * 0.58)
            for i in range(self._bands):
                bh = max(2.5, self._levels[i] * (height - 6))
                x = i * step + (step - bar_w) / 2.0
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.85)
                _rounded_rect(cr, x, mid - bh / 2.0, bar_w, bh, bar_w / 2.0)
                cr.fill()
            return

        grad = cairo.LinearGradient(0, height, 0, 0)
        grad.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], 0.35)
        grad.add_color_stop_rgba(0.55, acc[0], acc[1], acc[2], 0.88)
        grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], 1.0)

        bar_w = max(1.4, step * (0.35 if style == "ticks" else (0.78 if style == "pills" else 0.66)))
        rad = bar_w / 2.0 if style == "pills" else min(3.0, bar_w / 2.0)

        for i in range(self._bands):
            lvl = self._levels[i]
            bh = max(3.0, lvl * usable_h)
            x = i * step + (step - bar_w) / 2.0
            y = height - bh

            cr.set_source(grad)
            _rounded_rect(cr, x, y, bar_w, bh, rad)
            cr.fill()

            if style != "ticks":
                py = height - max(3.0, self._peaks[i] * usable_h) - 3.0
                cr.set_source_rgba(txt[0], txt[1], txt[2], 0.65)
                _rounded_rect(cr, x, max(1.0, py), bar_w, 2.2, 1.0)
                cr.fill()


class ArtworkCanvas(Gtk.DrawingArea):
    """Theme-adaptive album artwork renderer (rounded square, rotating Vinyl disc, or Retro Deck frame).

    Decodes cover art via Pillow in a background thread to a Cairo ImageSurface (zero Glycin freezes).
    """

    def __init__(self, size: int = 230):
        super().__init__()
        self._size = size
        self._surface: cairo.ImageSurface | None = None
        self._surface_buf: bytearray | None = None
        self._cover_key: str | None = None
        self._palette: ResolvedPalette | None = None
        self._progress: float = 0.0
        self._angle: float = 0.0
        self._title_initial: str = "T"

        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._draw)

    def set_palette(self, palette: ResolvedPalette) -> None:
        self._palette = palette
        self.queue_draw()

    def set_progress(self, fraction: float) -> None:
        self._progress = max(0.0, min(1.0, fraction))
        if self._palette and self._palette.spec.cover_style == "vinyl":
            self.queue_draw()

    def advance_vinyl_rotation(self, delta_rad: float = 0.025) -> None:
        if self._palette and self._palette.spec.cover_style == "vinyl":
            self._angle = (self._angle + delta_rad) % (2.0 * math.pi)
            self.queue_draw()

    def set_cover(self, image_path: str | None, fallback_title: str = "Trad") -> None:
        self._title_initial = (fallback_title.strip()[:1] or "T").upper()
        if not image_path or not Path(image_path).exists():
            self._cover_key = None
            self._surface = None
            self.queue_draw()
            return
        if image_path == self._cover_key and self._surface is not None:
            return
        self._cover_key = image_path
        target_px = min(440, self._size * 2)

        def decode() -> None:
            surf = None
            buf = None
            try:
                with Image.open(image_path) as im:
                    im = ImageOps.fit(im.convert("RGBA"), (target_px, target_px), method=Image.Resampling.BILINEAR)
                    # Cairo FORMAT_ARGB32 uses BGRA byte order on little-endian x86_64
                    r, g, b, a = im.split()
                    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
                    buf = bytearray(bgra)
                    surf = cairo.ImageSurface.create_for_data(
                        buf, cairo.FORMAT_ARGB32, target_px, target_px, target_px * 4
                    )
            except Exception:
                surf = None
                buf = None

            def apply() -> bool:
                if self._cover_key == image_path:
                    self._surface_buf = buf
                    self._surface = surf
                    self.queue_draw()
                return False

            GLib.idle_add(apply)

        threading.Thread(target=decode, daemon=True).start()

    def _draw_art_fill(self, cr: cairo.Context, x: float, y: float, side: float) -> None:
        acc = self._palette.norm(self._palette.accent) if self._palette else (0.0, 0.88, 0.78)
        sec = self._palette.norm(self._palette.secondary) if self._palette else (0.25, 0.45, 0.92)
        if self._surface is not None:
            pw, ph = self._surface.get_width(), self._surface.get_height()
            cr.save()
            cr.translate(x, y)
            cr.scale(side / max(1, pw), side / max(1, ph))
            cr.set_source_surface(self._surface, 0, 0)
            cr.paint()
            cr.restore()
        else:
            grad = cairo.LinearGradient(x, y, x + side, y + side)
            grad.add_color_stop_rgb(0.0, acc[0] * 0.85, acc[1] * 0.85, acc[2] * 0.85)
            grad.add_color_stop_rgb(1.0, sec[0] * 0.55, sec[1] * 0.55, sec[2] * 0.55)
            cr.set_source(grad)
            cr.rectangle(x, y, side, side)
            cr.fill()

            # Stylized chameleon-wave emblem + play glyph
            cx, cy = x + side / 2.0, y + side / 2.0
            cr.set_source_rgba(1, 1, 1, 0.16)
            cr.arc(cx, cy, side * 0.30, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.88)
            r = side * 0.14
            cr.move_to(cx - r * 0.55, cy - r * 0.9)
            cr.line_to(cx + r * 1.1, cy)
            cr.line_to(cx - r * 0.55, cy + r * 0.9)
            cr.close_path()
            cr.fill()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        side = min(width, height) - 12
        if side <= 16:
            return
        cx, cy = width / 2.0, height / 2.0
        style = self._palette.spec.cover_style if self._palette else "rounded"
        acc = self._palette.norm(self._palette.accent) if self._palette else (0.0, 0.88, 0.78)
        sec = self._palette.norm(self._palette.secondary) if self._palette else (0.31, 0.53, 0.97)

        if style == "vinyl":
            radius = side / 2.0 - 4
            # Ambient halo
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.18)
            cr.arc(cx, cy, radius + 5, 0, 2 * math.pi)
            cr.fill()

            # Rotating circular cover art
            cr.save()
            cr.arc(cx, cy, radius - 3, 0, 2 * math.pi)
            cr.clip()
            cr.translate(cx, cy)
            cr.rotate(self._angle)
            self._draw_art_fill(cr, -radius, -radius, radius * 2)
            cr.restore()

            # Vinyl grooves & center spindle
            cr.set_source_rgba(0, 0, 0, 0.25)
            cr.set_line_width(1.0)
            for frac in (0.45, 0.62, 0.78):
                cr.arc(cx, cy, radius * frac, 0, 2 * math.pi)
                cr.stroke()
            cr.set_source_rgba(0.08, 0.09, 0.12, 0.92)
            cr.arc(cx, cy, radius * 0.13, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.85)
            cr.set_line_width(2.0)
            cr.arc(cx, cy, radius * 0.13, 0, 2 * math.pi)
            cr.stroke()

            # Orbital progress track + arc (Vinyl orbital progress ring)
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.set_line_width(3.0)
            cr.arc(cx, cy, radius + 1.5, 0, 2 * math.pi)
            cr.stroke()

            if self._progress > 0.002:
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.98)
                cr.set_line_width(3.4)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                start_a = -math.pi / 2.0
                end_a = start_a + self._progress * 2.0 * math.pi
                cr.arc(cx, cy, radius + 1.5, start_a, end_a)
                cr.stroke()
        else:
            x = (width - side) / 2.0
            y = (height - side) / 2.0
            radius_map = {
                "sharp_oled": 4.0,
                "deck": 6.0,
                "capsule": 10.0,
                "rounded": 18.0,
                "soft_elevated": 18.0,
                "glass_float": 24.0,
                "squircle": side * 0.24,
            }
            radius = radius_map.get(style, 16.0)

            # Theme-specific backdrop shadow / glow
            if style == "soft_elevated":
                cr.set_source_rgba(0.08, 0.12, 0.22, 0.16)
                _rounded_rect(cr, x + 2, y + 6, side, side, radius)
                cr.fill()
            elif style != "capsule":
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.26 if style in ("glass_float", "sharp_oled") else 0.18)
                _rounded_rect(cr, x - 3, y + 4, side + 6, side + 3, radius + 3)
                cr.fill()

            cr.save()
            _rounded_rect(cr, x, y, side, side, radius)
            cr.clip()
            self._draw_art_fill(cr, x, y, side)
            cr.restore()

            # Theme-specific signature cover frame!
            if style == "deck":
                # Retro Deck: brushed metallic bezel + 4 corner screw rivets
                cr.set_source_rgba(0.32, 0.36, 0.42, 0.92)
                cr.set_line_width(3.5)
                _rounded_rect(cr, x, y, side, side, radius)
                cr.stroke()
                if side >= 80:
                    cr.set_source_rgba(0.75, 0.78, 0.84, 0.95)
                    for rx, ry in ((x + 8, y + 8), (x + side - 8, y + 8), (x + 8, y + side - 8), (x + side - 8, y + side - 8)):
                        cr.arc(rx, ry, 2.5, 0, 2 * math.pi)
                        cr.fill()
            elif style == "sharp_oled":
                # Redline OLED: crisp crimson rim + glowing corner L-brackets
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.65)
                cr.set_line_width(1.6)
                _rounded_rect(cr, x, y, side, side, radius)
                cr.stroke()
                if side >= 80:
                    b = 14.0
                    cr.set_source_rgba(acc[0], acc[1], acc[2], 1.0)
                    cr.set_line_width(2.6)
                    for (cx0, cy0, dx, dy) in (
                        (x - 2, y - 2, 1, 1),
                        (x + side + 2, y - 2, -1, 1),
                        (x - 2, y + side + 2, 1, -1),
                        (x + side + 2, y + side + 2, -1, -1),
                    ):
                        cr.move_to(cx0 + dx * b, cy0)
                        cr.line_to(cx0, cy0)
                        cr.line_to(cx0, cy0 + dy * b)
                        cr.stroke()
            elif style == "glass_float":
                # Glass Ambient: luminous specular white top-left highlight border
                grad = cairo.LinearGradient(x, y, x + side, y + side)
                grad.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.72)
                grad.add_color_stop_rgba(0.5, acc[0], acc[1], acc[2], 0.45)
                grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], 0.30)
                cr.set_source(grad)
                cr.set_line_width(2.0)
                _rounded_rect(cr, x, y, side, side, radius)
                cr.stroke()
            elif style == "squircle":
                # Material You: soft thick tonal outline
                cr.set_source_rgba(acc[0], acc[1], acc[2], 0.45)
                cr.set_line_width(2.6)
                _rounded_rect(cr, x, y, side, side, radius)
                cr.stroke()
            else:
                grad = cairo.LinearGradient(x, y, x + side, y + side)
                grad.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], 0.60)
                grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], 0.30)
                cr.set_source(grad)
                cr.set_line_width(1.6)
                _rounded_rect(cr, x, y, side, side, radius)
                cr.stroke()


class EqCurveCanvas(Gtk.DrawingArea):
    """Interactive Trad Parametric Equalizer frequency-response curve canvas."""

    def __init__(self, on_band_dragged: Callable[[int, float], None]):
        super().__init__()
        self._on_band_dragged = on_band_dragged
        self._bands: list[float] = [0.0] * 12
        self._labels: list[str] = ["31", "63", "125", "250", "500", "1K", "2K", "4K", "8K", "12K", "16K", "20K"]
        self._palette: ResolvedPalette | None = None
        self._enabled: bool = True
        self._drag_index: int | None = None

        self.set_content_height(150)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick.new()
        click.connect("pressed", self._on_press)
        click.connect("released", self._on_release)
        self.add_controller(click)

        drag = Gtk.GestureDrag.new()
        drag.connect("drag-update", self._on_drag)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)

    def set_palette(self, palette: ResolvedPalette) -> None:
        self._palette = palette
        self.queue_draw()

    def set_data(self, bands: list[float], labels: list[str], enabled: bool) -> None:
        self._bands = list(bands)
        self._labels = list(labels)
        self._enabled = enabled
        self.queue_draw()

    def _xy_to_band(self, x: float, y: float) -> tuple[int, float]:
        w = max(1, self.get_width())
        h = max(1, self.get_height())
        pad_x = 28.0
        pad_y = 18.0
        n = max(1, len(self._bands))
        rel_x = max(0.0, min(1.0, (x - pad_x) / max(1.0, w - 2 * pad_x)))
        idx = int(round(rel_x * (n - 1)))
        rel_y = max(0.0, min(1.0, (y - pad_y) / max(1.0, h - 2 * pad_y)))
        db = 15.0 - rel_y * 30.0
        return idx, round(max(-15.0, min(15.0, db)), 1)

    def _on_press(self, _g, _n, x: float, y: float) -> None:
        idx, db = self._xy_to_band(x, y)
        self._drag_index = idx
        self._bands[idx] = db
        self._on_band_dragged(idx, db)
        self.queue_draw()

    def _on_release(self, _g, _n, _x: float, _y: float) -> None:
        self._drag_index = None

    def _on_drag(self, g, dx: float, dy: float) -> None:
        ok, sx, sy = g.get_start_point()
        if ok:
            idx, db = self._xy_to_band(sx + dx, sy + dy)
            if self._drag_index is not None:
                idx = self._drag_index
            self._bands[idx] = db
            self._on_band_dragged(idx, db)
            self.queue_draw()

    def _on_drag_end(self, _g, _dx: float, _dy: float) -> None:
        self._drag_index = None

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        if width <= 20 or height <= 20:
            return
        acc = self._palette.norm(self._palette.accent) if self._palette else (0.0, 0.88, 0.78)
        sec = self._palette.norm(self._palette.secondary) if self._palette else (0.31, 0.53, 0.97)
        txt = self._palette.norm(self._palette.text) if self._palette else (0.95, 0.96, 0.98)

        pad_x = 28.0
        pad_y = 18.0
        plot_w = width - 2 * pad_x
        plot_h = height - 2 * pad_y
        mid_y = pad_y + plot_h / 2.0

        # Gridlines (+15, +7.5, 0, -7.5, -15 dB)
        cr.set_line_width(1.0)
        for db in (15, 7.5, 0, -7.5, -15):
            y = pad_y + ((15.0 - db) / 30.0) * plot_h
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.24 if db == 0 else 0.09)
            cr.move_to(pad_x, y)
            cr.line_to(width - pad_x, y)
            cr.stroke()

        # dB labels on left
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)
        cr.set_source_rgba(txt[0], txt[1], txt[2], 0.45)
        for db, lbl in ((15, "+15"), (0, " 0"), (-15, "-15")):
            y = pad_y + ((15.0 - db) / 30.0) * plot_h + 3
            cr.move_to(3, y)
            cr.show_text(lbl)

        n = len(self._bands)
        if n < 2:
            return

        pts: list[tuple[float, float]] = []
        for i, val in enumerate(self._bands):
            x = pad_x + (i / (n - 1)) * plot_w
            eff = val if self._enabled else 0.0
            y = pad_y + ((15.0 - eff) / 30.0) * plot_h
            pts.append((x, y))

        def trace_smooth_curve() -> None:
            cr.move_to(pts[0][0], pts[0][1])
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                cx = (x0 + x1) / 2.0
                cr.curve_to(cx, y0, cx, y1, x1, y1)

        # Area fill under curve toward 0 dB center line
        trace_smooth_curve()
        cr.line_to(pts[-1][0], mid_y)
        cr.line_to(pts[0][0], mid_y)
        cr.close_path()
        fill_grad = cairo.LinearGradient(pad_x, pad_y, width - pad_x, pad_y + plot_h)
        alpha = 0.34 if self._enabled else 0.10
        fill_grad.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], alpha)
        fill_grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], alpha * 0.7)
        cr.set_source(fill_grad)
        cr.fill()

        # Glowing stroke
        stroke_grad = cairo.LinearGradient(pad_x, 0, width - pad_x, 0)
        stroke_alpha = 1.0 if self._enabled else 0.35
        stroke_grad.add_color_stop_rgba(0.0, acc[0], acc[1], acc[2], stroke_alpha)
        stroke_grad.add_color_stop_rgba(1.0, sec[0], sec[1], sec[2], stroke_alpha)
        trace_smooth_curve()
        cr.set_source(stroke_grad)
        cr.set_line_width(2.6)
        cr.stroke()

        # Control nodes
        for i, (x, y) in enumerate(pts):
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.32 if self._enabled else 0.12)
            cr.arc(x, y, 7.5, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.95 if self._enabled else 0.4)
            cr.arc(x, y, 3.6, 0, 2 * math.pi)
            cr.fill()
