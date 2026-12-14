"""Trad Themes & Appearance Studio: 8 distinct themes, Chameleon cover tinting, and Auto Time-of-Day."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Callable

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from trad_player.core.settings import SettingsManager  # noqa: E402
from trad_player.core.themes import (  # noqa: E402
    THEME_ORDER,
    THEMES,
    ThemeSpec,
    resolve_active_theme_id,
)


class _ThemePreviewThumbnail(Gtk.DrawingArea):
    """Mini visual preview of each Trad theme's unique player aesthetic."""

    def __init__(self, spec: ThemeSpec):
        super().__init__()
        self.spec = spec
        self.set_content_height(104)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr: cairo.Context, w: int, h: int) -> None:
        s = self.spec
        bg = tuple(c / 255.0 for c in s.base_bg)
        surf = tuple(c / 255.0 for c in s.surface_bg)
        acc = tuple(c / 255.0 for c in s.default_accent)
        sec = tuple(c / 255.0 for c in s.default_secondary)
        txt = tuple(c / 255.0 for c in s.text_primary)

        # Background card
        if s.ambient_gradient:
            grad = cairo.LinearGradient(0, 0, w, h)
            grad.add_color_stop_rgb(0.0, bg[0] * 0.8 + acc[0] * 0.25, bg[1] * 0.8 + acc[1] * 0.25, bg[2] * 0.8 + acc[2] * 0.25)
            grad.add_color_stop_rgb(1.0, bg[0], bg[1], bg[2])
            cr.set_source(grad)
        else:
            cr.set_source_rgb(*bg)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Left cover art preview tailored to each theme's unique cover_style
        art_s = h - 24
        ax, ay = 14.0, 12.0
        art_grad = cairo.LinearGradient(ax, ay, ax + art_s, ay + art_s)
        art_grad.add_color_stop_rgb(0.0, *acc)
        art_grad.add_color_stop_rgb(1.0, *sec)
        cr.set_source(art_grad)
        if s.cover_style == "vinyl":
            cx, cy = ax + art_s / 2, ay + art_s / 2
            cr.set_source_rgb(0.07, 0.07, 0.08)
            cr.arc(cx, cy, art_s / 2 - 1, 0, 2 * math.pi)
            cr.fill()
            cr.set_source(art_grad)
            cr.arc(cx, cy, art_s * 0.28, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(*bg)
            cr.arc(cx, cy, art_s * 0.08, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.set_line_width(2.0)
            cr.arc(cx, cy, art_s / 2 + 1, -math.pi / 2, math.pi * 0.65)
            cr.stroke()
        elif s.cover_style == "sharp_oled":
            cr.rectangle(ax, ay, art_s, art_s)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.set_line_width(2.0)
            bl = 10.0
            for sx, sy, dx, dy in (
                (ax, ay, 1, 1),
                (ax + art_s, ay, -1, 1),
                (ax, ay + art_s, 1, -1),
                (ax + art_s, ay + art_s, -1, -1),
            ):
                cr.move_to(sx, sy + dy * bl)
                cr.line_to(sx, sy)
                cr.line_to(sx + dx * bl, sy)
            cr.stroke()
        elif s.cover_style == "deck":
            cr.set_source_rgb(0.32, 0.35, 0.40)
            cr.rectangle(ax - 2, ay - 2, art_s + 4, art_s + 4)
            cr.fill()
            cr.set_source(art_grad)
            cr.rectangle(ax + 2, ay + 2, art_s - 4, art_s - 4)
            cr.fill()
            cr.set_source_rgba(0.85, 0.90, 0.96, 0.85)
            for rx0, ry0 in (
                (ax + 3, ay + 3),
                (ax + art_s - 3, ay + 3),
                (ax + 3, ay + art_s - 3),
                (ax + art_s - 3, ay + art_s - 3),
            ):
                cr.arc(rx0, ry0, 1.8, 0, 2 * math.pi)
                cr.fill()
        else:
            cr.rectangle(ax, ay, art_s, art_s)
            cr.fill()
            if s.cover_style == "glass_float":
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.42)
                cr.set_line_width(1.4)
                cr.rectangle(ax + 0.7, ay + 0.7, art_s - 1.4, art_s - 1.4)
                cr.stroke()

        # Right side mini UI: title bars, theme-specific seekbar & transport console
        rx = ax + art_s + 14
        rw = max(40, w - rx - 14)

        cr.set_source_rgba(txt[0], txt[1], txt[2], 0.88)
        cr.rectangle(rx, 16, rw * 0.65, 7)
        cr.fill()
        cr.set_source_rgba(txt[0], txt[1], txt[2], 0.35)
        cr.rectangle(rx, 28, rw * 0.42, 5)
        cr.fill()

        # Theme-specific Seekbar preview
        wf_y = 52
        prog_x = rx + rw * 0.52
        if s.seekbar_style == "laser":
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.20)
            cr.rectangle(rx, wf_y - 1.5, rw, 3)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.rectangle(rx, wf_y - 1.5, prog_x - rx, 3)
            cr.fill()
            cr.move_to(prog_x, wf_y - 5)
            cr.line_to(prog_x + 5, wf_y)
            cr.line_to(prog_x, wf_y + 5)
            cr.line_to(prog_x - 5, wf_y)
            cr.close_path()
            cr.fill()
        elif s.seekbar_style == "wavy":
            cr.set_source_rgb(*acc)
            cr.set_line_width(2.2)
            for xi in range(int(prog_x - rx)):
                px = rx + xi
                py = wf_y + math.sin(xi * 0.28) * 3.5
                if xi == 0:
                    cr.move_to(px, py)
                else:
                    cr.line_to(px, py)
            cr.stroke()
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.25)
            cr.move_to(prog_x, wf_y)
            cr.line_to(rx + rw, wf_y)
            cr.stroke()
        elif s.seekbar_style == "led_segments":
            segs = 14
            sw = rw / segs
            for i in range(segs):
                if i < 7:
                    cr.set_source_rgb(*acc)
                else:
                    cr.set_source_rgba(txt[0], txt[1], txt[2], 0.18)
                cr.rectangle(rx + i * sw, wf_y - 4, max(2.0, sw - 2.5), 8)
                cr.fill()
        elif s.seekbar_style == "hairline":
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.22)
            cr.rectangle(rx, wf_y - 1, rw, 2)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.rectangle(rx, wf_y - 1, prog_x - rx, 2)
            cr.fill()
            cr.arc(prog_x, wf_y, 3.8, 0, 2 * math.pi)
            cr.fill()
        elif s.seekbar_style in ("glow_pill", "needle"):
            cr.set_source_rgba(txt[0], txt[1], txt[2], 0.20)
            cr.rectangle(rx, wf_y - 3, rw, 6)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.rectangle(rx, wf_y - 3, prog_x - rx, 6)
            cr.fill()
        else:
            bars = 24
            bw = rw / bars
            for i in range(bars):
                bh = 4 + 10 * (0.5 + 0.5 * math.sin(i * 0.7))
                if i < 12:
                    cr.set_source_rgb(*acc)
                else:
                    cr.set_source_rgba(txt[0], txt[1], txt[2], 0.22)
                cr.rectangle(rx + i * bw, wf_y - bh / 2, max(1.5, bw * 0.6), bh)
                cr.fill()

        # Theme-specific Transport dock / play button shape
        dock_w = rw * 0.78
        if s.dock_style == "capsule":
            cr.set_source_rgb(0.05, 0.06, 0.09)
            cr.rectangle(rx, h - 28, dock_w, 18)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.arc(rx + dock_w * 0.5, h - 19, 6, 0, 2 * math.pi)
            cr.fill()
        elif s.dock_style == "oled_redline":
            cr.set_source_rgb(0.05, 0.05, 0.07)
            cr.rectangle(rx, h - 28, dock_w, 18)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.set_line_width(1.2)
            cr.rectangle(rx, h - 28, dock_w, 18)
            cr.stroke()
            cr.rectangle(rx + dock_w * 0.5 - 6, h - 25, 12, 12)
            cr.fill()
        elif s.dock_style == "retro_deck":
            cr.set_source_rgb(0.24, 0.27, 0.31)
            cr.rectangle(rx, h - 28, dock_w, 18)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.rectangle(rx + dock_w * 0.5 - 8, h - 25, 16, 12)
            cr.fill()
        else:
            cr.set_source_rgb(*surf)
            cr.rectangle(rx, h - 28, dock_w, 18)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.arc(rx + dock_w * 0.5, h - 19, 7.5, 0, 2 * math.pi)
            cr.fill()


class ThemesPanel(Gtk.ScrolledWindow):
    """Complete Trad Theme & Personalization Studio."""

    def __init__(self, settings: SettingsManager, on_theme_changed: Callable[[], None]):
        super().__init__()
        self.settings = settings
        self._on_theme_changed = on_theme_changed
        self._theme_cards: dict[str, Gtk.Box] = {}
        self._updating = False

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)
        self.set_hexpand(True)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        root.set_margin_top(16)
        root.set_margin_bottom(24)
        root.set_margin_start(18)
        root.set_margin_end(18)
        self.set_child(root)

        # ---- 1. Chameleon & Time-of-Day Header Card ----
        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        top_card.add_css_class("trad-card")
        root.append(top_card)

        # Chameleon toggle
        cham_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        c_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        c_txt.set_hexpand(True)
        cl1 = Gtk.Label(label="Chameleon Cover Coloring", xalign=0)
        cl1.add_css_class("trad-title-md")
        cl1.set_wrap(True)
        cl2 = Gtk.Label(label="Automatically tint every theme's accent, waveform & glow to the active album cover", xalign=0)
        cl2.add_css_class("trad-subtitle")
        cl2.set_wrap(True)
        c_txt.append(cl1)
        c_txt.append(cl2)
        cham_row.append(c_txt)

        self.sw_chameleon = Gtk.Switch()
        self.sw_chameleon.set_valign(Gtk.Align.CENTER)
        self.sw_chameleon.connect("state-set", self._on_chameleon_toggled)
        cham_row.append(self.sw_chameleon)
        top_card.append(cham_row)

        top_card.append(Gtk.Separator())

        # Auto Time-of-Day toggle (Time-of-Day theme switcher)
        tod_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        t_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_txt.set_hexpand(True)
        tl1 = Gtk.Label(label="Auto Theme by Time of Day (Day / Night)", xalign=0)
        tl1.add_css_class("trad-title-md")
        tl1.set_wrap(True)
        self.lbl_tod_status = Gtk.Label(label="", xalign=0)
        self.lbl_tod_status.add_css_class("trad-subtitle")
        self.lbl_tod_status.set_wrap(True)
        t_txt.append(tl1)
        t_txt.append(self.lbl_tod_status)
        tod_row.append(t_txt)

        self.sw_auto_dn = Gtk.Switch()
        self.sw_auto_dn.set_valign(Gtk.Align.CENTER)
        self.sw_auto_dn.connect("state-set", self._on_auto_dn_toggled)
        tod_row.append(self.sw_auto_dn)
        top_card.append(tod_row)

        # Day/Night schedule controls (horizontally scrollable so Preferences shrinks narrow cleanly)
        sched_sc = Gtk.ScrolledWindow()
        sched_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        sched_sc.set_vexpand(False)
        sched_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        theme_names = [THEMES[tid].name for tid in THEME_ORDER]

        sched_row.append(Gtk.Label(label="Day Theme:"))
        self.dd_day_theme = Gtk.DropDown.new_from_strings(theme_names)
        self.dd_day_theme.connect("notify::selected", self._on_schedule_changed)
        sched_row.append(self.dd_day_theme)

        sched_row.append(Gtk.Label(label="From:"))
        self.spin_day_hour = Gtk.SpinButton.new_with_range(0, 23, 1)
        self.spin_day_hour.connect("value-changed", self._on_schedule_changed)
        sched_row.append(self.spin_day_hour)

        sched_row.append(Gtk.Label(label="Night Theme:"))
        self.dd_night_theme = Gtk.DropDown.new_from_strings(theme_names)
        self.dd_night_theme.connect("notify::selected", self._on_schedule_changed)
        sched_row.append(self.dd_night_theme)

        sched_row.append(Gtk.Label(label="From:"))
        self.spin_night_hour = Gtk.SpinButton.new_with_range(0, 23, 1)
        self.spin_night_hour.connect("value-changed", self._on_schedule_changed)
        sched_row.append(self.spin_night_hour)

        sched_sc.set_child(sched_row)
        top_card.append(sched_sc)

        # ---- 2. 8 Trad Themes Grid ----
        lbl_grid = Gtk.Label(label="8 Premium Themes (Change Appearance Beyond Recognition)", xalign=0)
        lbl_grid.add_css_class("trad-title-md")
        lbl_grid.set_wrap(True)
        root.append(lbl_grid)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(12)
        flow.set_row_spacing(12)
        flow.set_homogeneous(True)
        root.append(flow)

        for tid in THEME_ORDER:
            spec = THEMES[tid]
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.add_css_class("trad-theme-card")
            self._theme_cards[tid] = card

            preview = _ThemePreviewThumbnail(spec)
            card.append(preview)

            name_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            nl = Gtk.Label(label=spec.name, xalign=0)
            nl.add_css_class("trad-title-md")
            nl.set_hexpand(True)
            mode_tag = Gtk.Label(label="DARK" if spec.is_dark else "LIGHT")
            mode_tag.add_css_class("trad-badge")
            name_row.append(nl)
            name_row.append(mode_tag)
            card.append(name_row)

            sub = Gtk.Label(label=spec.subtitle, xalign=0)
            sub.add_css_class("trad-subtitle")
            sub.set_wrap(True)
            card.append(sub)

            btn_apply = Gtk.Button(label="Apply Theme")
            btn_apply.add_css_class("trad-action-btn")
            btn_apply.connect("clicked", self._on_select_theme, tid)
            card.append(btn_apply)

            flow.append(card)

        # ---- 3. Premium Visual & Lyrics Tweaks ----
        tweak_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        tweak_card.add_css_class("trad-card")
        root.append(tweak_card)

        tweak_row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        self.chk_waveform = Gtk.CheckButton(label="Waveform Seekbar")
        self.chk_waveform.connect("toggled", self._on_tweak_toggled, "show_waveform")
        self.chk_visualizer = Gtk.CheckButton(label="Live FFT Spectrum Visualizer")
        self.chk_visualizer.connect("toggled", self._on_tweak_toggled, "show_visualizer")
        self.chk_hires = Gtk.CheckButton(label="Hi-Res Audio Info Badge")
        self.chk_hires.connect("toggled", self._on_tweak_toggled, "show_hires_badge")
        tweak_row1.append(self.chk_waveform)
        tweak_row1.append(self.chk_visualizer)
        tweak_row1.append(self.chk_hires)
        tweak_card.append(tweak_row1)

        tweak_row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        self.chk_auto_lyrics = Gtk.CheckButton(label="Auto-Find & Load Synced Lyrics Online")
        self.chk_auto_lyrics.connect("toggled", self._on_tweak_toggled, "auto_fetch_lyrics")
        self.chk_save_lrc = Gtk.CheckButton(label="Auto-Save Fetched .lrc Beside Track")
        self.chk_save_lrc.connect("toggled", self._on_tweak_toggled, "save_fetched_lyrics_sidecar")
        tweak_row2.append(self.chk_auto_lyrics)
        tweak_row2.append(self.chk_save_lrc)
        tweak_card.append(tweak_row2)

        self.sync_from_settings()

    def sync_from_settings(self) -> None:
        self._updating = True
        try:
            self.sw_chameleon.set_active(bool(self.settings.get("chameleon_enabled", True)))
            auto_dn = bool(self.settings.get("auto_day_night", False))
            self.sw_auto_dn.set_active(auto_dn)

            day_tid = self.settings.get("day_theme_id", "chameleon_light")
            night_tid = self.settings.get("night_theme_id", "chameleon_dark")
            if day_tid in THEME_ORDER:
                self.dd_day_theme.set_selected(THEME_ORDER.index(day_tid))
            if night_tid in THEME_ORDER:
                self.dd_night_theme.set_selected(THEME_ORDER.index(night_tid))

            day_h = int(self.settings.get("day_start_hour", 7))
            night_h = int(self.settings.get("night_start_hour", 19))
            self.spin_day_hour.set_value(day_h)
            self.spin_night_hour.set_value(night_h)

            active_tid = resolve_active_theme_id(
                self.settings.get("theme_id", "chameleon_dark"),
                auto_dn,
                day_tid,
                night_tid,
                day_h,
                night_h,
            )
            now_h = datetime.now().hour
            phase = "Daytime" if day_h <= now_h < night_h else "Nighttime"
            self.lbl_tod_status.set_label(
                f"Currently {phase} ({now_h:02d}:00) • Active theme: {THEMES[active_tid].name}"
            )

            for tid, card in self._theme_cards.items():
                if tid == active_tid:
                    card.add_css_class("selected-theme")
                else:
                    card.remove_css_class("selected-theme")

            self.chk_waveform.set_active(bool(self.settings.get("show_waveform", True)))
            self.chk_visualizer.set_active(bool(self.settings.get("show_visualizer", True)))
            self.chk_hires.set_active(bool(self.settings.get("show_hires_badge", True)))
            self.chk_auto_lyrics.set_active(bool(self.settings.get("auto_fetch_lyrics", True)))
            self.chk_save_lrc.set_active(bool(self.settings.get("save_fetched_lyrics_sidecar", False)))
        finally:
            self._updating = False

    def _on_select_theme(self, _btn, tid: str) -> None:
        self.settings.set("auto_day_night", False, save=False)
        self.settings.set("theme_id", tid, save=True)
        self.sync_from_settings()
        self._on_theme_changed()

    def _on_chameleon_toggled(self, _sw, state: bool) -> bool:
        if self._updating:
            return False
        self.settings.set("chameleon_enabled", bool(state))
        self._on_theme_changed()
        return False

    def _on_auto_dn_toggled(self, _sw, state: bool) -> bool:
        if self._updating:
            return False
        self.settings.set("auto_day_night", bool(state))
        self.sync_from_settings()
        self._on_theme_changed()
        return False

    def _on_schedule_changed(self, *_args) -> None:
        if self._updating:
            return
        d_idx = self.dd_day_theme.get_selected()
        n_idx = self.dd_night_theme.get_selected()
        if d_idx < len(THEME_ORDER):
            self.settings.set("day_theme_id", THEME_ORDER[d_idx], save=False)
        if n_idx < len(THEME_ORDER):
            self.settings.set("night_theme_id", THEME_ORDER[n_idx], save=False)
        self.settings.set("day_start_hour", int(self.spin_day_hour.get_value()), save=False)
        self.settings.set("night_start_hour", int(self.spin_night_hour.get_value()), save=True)
        self.sync_from_settings()
        self._on_theme_changed()

    def _on_tweak_toggled(self, btn: Gtk.CheckButton, key: str) -> None:
        if self._updating:
            return
        self.settings.set(key, btn.get_active())
        self._on_theme_changed()
