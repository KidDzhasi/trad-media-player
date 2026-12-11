"""Stellio-complete Audio Engine Studio: 12/20-Band Parametric EQ + all 14 Sound Effects."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from trad_player.core.audio_engine import TradAudioEngine  # noqa: E402
from trad_player.core.constants import (  # noqa: E402
    EQ_12_LABELS,
    EQ_20_LABELS,
    EQ_PRESETS_12,
    REVERB_PRESETS,
)
from trad_player.core.settings import SettingsManager  # noqa: E402
from trad_player.core.themes import ResolvedPalette  # noqa: E402
from trad_player.ui.widgets import EqCurveCanvas  # noqa: E402


class EqDspStudio(Gtk.ScrolledWindow):
    """Full Stellio 12/20-band Equalizer + all 14 real-time GStreamer DSP Sound Effects."""

    def __init__(
        self,
        engine: TradAudioEngine,
        settings: SettingsManager,
        on_status_message: Callable[[str], None],
    ):
        super().__init__()
        self.engine = engine
        self.settings = settings
        self._on_status = on_status_message
        self._updating_ui = False
        self._band_scales: list[Gtk.Scale] = []
        self._band_value_labels: list[Gtk.Label] = []
        self._dsp_cards: dict[str, Gtk.Box] = {}
        self._controls: dict[str, Gtk.Widget] = {}
        self._readouts: dict[str, Gtk.Label] = {}

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_vexpand(True)
        self.set_hexpand(True)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        root.set_margin_top(16)
        root.set_margin_bottom(24)
        root.set_margin_start(18)
        root.set_margin_end(18)
        self.set_child(root)

        # ---- 1. Equalizer Section Card ----
        eq_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        eq_card.add_css_class("trad-card")
        root.append(eq_card)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        eq_card.append(header)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)
        lbl_title = Gtk.Label(label="Parametric & Graphic Equalizer", xalign=0)
        lbl_title.add_css_class("trad-title-md")
        lbl_sub = Gtk.Label(
            label="Stellio 12-Band & Premium 20-Band live audio engine — drag curve or sliders",
            xalign=0,
        )
        lbl_sub.add_css_class("trad-subtitle")
        title_box.append(lbl_title)
        title_box.append(lbl_sub)
        header.append(title_box)

        # 12-band / 20-band mode buttons
        mode_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        mode_box.add_css_class("trad-tab-strip")
        self.btn_mode_12 = Gtk.Button(label="12-Band")
        self.btn_mode_12.add_css_class("trad-tab-btn")
        self.btn_mode_12.connect("clicked", lambda _b: self._switch_eq_mode("12"))
        self.btn_mode_20 = Gtk.Button(label="20-Band Pro")
        self.btn_mode_20.add_css_class("trad-tab-btn")
        self.btn_mode_20.connect("clicked", lambda _b: self._switch_eq_mode("20"))
        mode_box.append(self.btn_mode_12)
        mode_box.append(self.btn_mode_20)
        header.append(mode_box)

        # EQ Power switch
        self.sw_eq = Gtk.Switch()
        self.sw_eq.set_valign(Gtk.Align.CENTER)
        self.sw_eq.connect("state-set", self._on_eq_toggled)
        header.append(self.sw_eq)

        # Preset row
        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        eq_card.append(preset_row)

        preset_lbl = Gtk.Label(label="Preset:")
        preset_lbl.add_css_class("trad-subtitle")
        preset_row.append(preset_lbl)

        self.preset_dropdown = Gtk.DropDown()
        self.preset_dropdown.set_hexpand(True)
        self._rebuild_preset_dropdown()
        self.preset_dropdown.connect("notify::selected", self._on_preset_selected)
        preset_row.append(self.preset_dropdown)

        self.entry_preset_name = Gtk.Entry()
        self.entry_preset_name.set_placeholder_text("Custom preset name…")
        self.entry_preset_name.set_width_chars(18)
        self.entry_preset_name.add_css_class("trad-entry")
        preset_row.append(self.entry_preset_name)

        btn_save_preset = Gtk.Button(label="Save Preset")
        btn_save_preset.add_css_class("trad-primary-btn")
        btn_save_preset.connect("clicked", self._on_save_custom_preset)
        preset_row.append(btn_save_preset)

        btn_del_preset = Gtk.Button(label="Delete")
        btn_del_preset.add_css_class("trad-action-btn")
        btn_del_preset.connect("clicked", self._on_delete_custom_preset)
        preset_row.append(btn_del_preset)

        btn_reset = Gtk.Button(label="Reset All DSP")
        btn_reset.add_css_class("trad-action-btn")
        btn_reset.connect("clicked", self._on_reset_all)
        preset_row.append(btn_reset)

        # Interactive EQ frequency curve
        self.eq_curve = EqCurveCanvas(on_band_dragged=self._on_curve_band_dragged)
        eq_card.append(self.eq_curve)

        # Vertical Band Sliders container
        self.sliders_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.sliders_box.set_homogeneous(True)
        self.sliders_box.set_hexpand(True)
        eq_card.append(self.sliders_box)

        # ---- 2. All 14 Stellio Sound Effects Grid ----
        fx_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        fx_lbl = Gtk.Label(label="Stellio Sound Effects (14 Live DSP Processors)", xalign=0)
        fx_lbl.add_css_class("trad-title-md")
        fx_lbl.set_hexpand(True)
        fx_header.append(fx_lbl)

        self.lbl_vu = Gtk.Label(label="Output Level: -60 dB")
        self.lbl_vu.add_css_class("trad-badge")
        fx_header.append(self.lbl_vu)
        root.append(fx_header)

        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_min_children_per_line(2)
        grid.set_max_children_per_line(3)
        grid.set_column_spacing(12)
        grid.set_row_spacing(12)
        grid.set_homogeneous(True)
        root.append(grid)

        # Effect 1: VolumeAmp (Preamp)
        grid.append(
            self._make_effect_card(
                "volume_amp",
                "1. VolumeAmp (Preamp)",
                "Boost or attenuate pre-output gain",
                toggle_key="volume_amp_enabled",
                sliders=[("volume_amp_db", "Preamp Gain", -12.0, 12.0, 0.5, lambda v: f"{v:+.1f} dB")],
            )
        )

        # Effect 2: Z-Bass
        grid.append(
            self._make_effect_card(
                "z_bass",
                "2. Z-Bass",
                "Deep punchy sub-bass harmonic enhancer",
                toggle_key="z_bass_enabled",
                sliders=[("z_bass", "Bass Boost", 0.0, 100.0, 1.0, lambda v: f"{int(v)}%")],
            )
        )

        # Effect 3: Z-Mids
        grid.append(
            self._make_effect_card(
                "z_mids",
                "3. Z-Mids",
                "Sculpt vocal presence and instrument body",
                toggle_key="z_mids_enabled",
                sliders=[("z_mids", "Midrange", -100.0, 100.0, 1.0, lambda v: f"{int(v):+}%")],
            )
        )

        # Effect 4: Z-Treble
        grid.append(
            self._make_effect_card(
                "z_treble",
                "4. Z-Treble",
                "Crispness, air, and high-frequency sparkle",
                toggle_key="z_treble_enabled",
                sliders=[("z_treble", "Treble Boost", 0.0, 100.0, 1.0, lambda v: f"{int(v)}%")],
            )
        )

        # Effect 5: Reverb (with room presets)
        reverb_card = self._make_effect_card(
            "reverb",
            "5. Reverb",
            "Acoustic space & hall decay simulation",
            toggle_key="reverb_enabled",
            sliders=[
                ("reverb_room_size", "Room Size", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                ("reverb_damping", "Damping", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                ("reverb_level", "Wet Mix", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
            ],
        )
        rev_names = list(REVERB_PRESETS.keys())
        self.reverb_dropdown = Gtk.DropDown.new_from_strings(rev_names)
        self.reverb_dropdown.connect("notify::selected", self._on_reverb_preset_selected)
        reverb_card.append(self.reverb_dropdown)
        grid.append(reverb_card)

        # Effect 6: Echo
        grid.append(
            self._make_effect_card(
                "echo",
                "6. Echo",
                "Rhythmic delay taps & feedback repeats",
                toggle_key="echo_enabled",
                sliders=[
                    ("echo_delay_ms", "Delay", 40.0, 1000.0, 10.0, lambda v: f"{int(v)} ms"),
                    ("echo_intensity", "Intensity", 0.0, 0.9, 0.02, lambda v: f"{int(v * 100)}%"),
                    ("echo_feedback", "Feedback", 0.0, 0.85, 0.02, lambda v: f"{int(v * 100)}%"),
                ],
            )
        )

        # Effect 7: Balance & Stereo Width
        grid.append(
            self._make_effect_card(
                "balance",
                "7. Balance & Stereo",
                "Left/Right panorama & stereo soundstage",
                toggle_key=None,
                sliders=[
                    (
                        "balance",
                        "L / R Balance",
                        -1.0,
                        1.0,
                        0.05,
                        lambda v: "Center" if abs(v) < 0.04 else (f"L {int(-v * 100)}%" if v < 0 else f"R {int(v * 100)}%"),
                    ),
                    ("stereo_width", "Stereo Width", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                ],
            )
        )

        # Effect 8: Speed (pitch-preserved)
        grid.append(
            self._make_effect_card(
                "speed",
                "8. Speed (Tempo)",
                "Time-stretch speed without warping pitch",
                toggle_key=None,
                sliders=[("speed", "Playback Speed", 0.5, 2.0, 0.05, lambda v: f"{v:.2f}x")],
            )
        )

        # Effect 9: Tone / Pitch
        grid.append(
            self._make_effect_card(
                "pitch",
                "9. Tone / Pitch",
                "Musical key shift independent of speed",
                toggle_key=None,
                sliders=[("pitch_semitones", "Pitch Shift", -12.0, 12.0, 0.5, lambda v: f"{v:+.1f} st")],
            )
        )

        # Effect 10: Compression
        grid.append(
            self._make_effect_card(
                "compressor",
                "10. Compression",
                "Soft-knee dynamic range punch & density",
                toggle_key="compressor_enabled",
                sliders=[
                    ("compressor_threshold", "Threshold", 0.1, 0.95, 0.02, lambda v: f"{int(v * 100)}%"),
                    ("compressor_ratio", "Strength", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                ],
            )
        )

        # Effect 11: AGC (Automatic Gain Control)
        grid.append(
            self._make_effect_card(
                "agc",
                "11. AGC (Auto Gain)",
                "Real-time loudness leveling across tracks",
                toggle_key="agc_enabled",
                sliders=[("agc_target_db", "Target RMS", -24.0, -6.0, 0.5, lambda v: f"{v:.1f} dB")],
            )
        )

        # Effect 12: AutoWah
        grid.append(
            self._make_effect_card(
                "autowah",
                "12. AutoWah",
                "Envelope & LFO resonant frequency sweep",
                toggle_key="autowah_enabled",
                sliders=[
                    ("autowah_rate", "Sweep Rate", 0.2, 6.0, 0.1, lambda v: f"{v:.1f} Hz"),
                    ("autowah_depth", "Depth", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                    ("autowah_resonance", "Resonance", 0.1, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                ],
            )
        )

        # Effect 13: Flanger
        grid.append(
            self._make_effect_card(
                "flanger",
                "13. Flanger",
                "Swirling comb-filtered phase modulation",
                toggle_key="flanger_enabled",
                sliders=[
                    ("flanger_rate", "LFO Rate", 0.1, 5.0, 0.1, lambda v: f"{v:.1f} Hz"),
                    ("flanger_depth", "Depth", 0.0, 1.0, 0.02, lambda v: f"{int(v * 100)}%"),
                    ("flanger_feedback", "Feedback", 0.0, 0.85, 0.02, lambda v: f"{int(v * 100)}%"),
                ],
            )
        )

        # Effect 14: Limiter + ReplayGain + Crossfade + Gapless
        lim_card = self._make_effect_card(
            "limiter",
            "14. Limiter & Hi-Res Pipeline",
            "Headroom guard, ReplayGain, Gapless & Crossfade",
            toggle_key="limiter_enabled",
            sliders=[("crossfade_seconds", "Crossfade", 0.0, 12.0, 0.5, lambda v: "Off" if v < 0.1 else f"{v:.1f} s")],
        )
        toggles_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        for key, lbl_text in (
            ("replaygain_enabled", "ReplayGain"),
            ("replaygain_album_mode", "Album Mode"),
            ("gapless_enabled", "Gapless"),
        ):
            chk = Gtk.CheckButton(label=lbl_text)
            chk.connect("toggled", self._on_check_toggled, key)
            self._controls[key] = chk
            toggles_row.append(chk)
        lim_card.append(toggles_row)
        grid.append(lim_card)

        self.sync_from_engine()

    # ------------------------------------------------------------------
    # Widget Builders
    # ------------------------------------------------------------------
    def _make_effect_card(
        self,
        card_id: str,
        title: str,
        subtitle: str,
        toggle_key: str | None,
        sliders: list[tuple[str, str, float, float, float, Callable[[float], str]]],
    ) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("trad-dsp-card")
        self._dsp_cards[card_id] = card

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        tbox.set_hexpand(True)
        lbl = Gtk.Label(label=title, xalign=0)
        lbl.add_css_class("trad-title-md")
        sub = Gtk.Label(label=subtitle, xalign=0)
        sub.add_css_class("trad-subtitle")
        sub.set_ellipsize(3)
        tbox.append(lbl)
        tbox.append(sub)
        top.append(tbox)

        if toggle_key:
            sw = Gtk.Switch()
            sw.set_valign(Gtk.Align.CENTER)
            sw.connect("state-set", self._on_dsp_switch, toggle_key, card_id)
            self._controls[toggle_key] = sw
            top.append(sw)
        card.append(top)

        for key, label_text, lo, hi, step, fmt in sliders:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            kl = Gtk.Label(label=label_text, xalign=0)
            kl.add_css_class("trad-subtitle")
            kl.set_hexpand(True)
            vl = Gtk.Label(label="", xalign=1)
            vl.add_css_class("trad-accent-text")
            lrow.append(kl)
            lrow.append(vl)
            row.append(lrow)

            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
            sc.set_draw_value(False)
            sc.connect("value-changed", self._on_dsp_slider, key, fmt, vl)
            self._controls[key] = sc
            self._readouts[key] = vl
            row.append(sc)
            card.append(row)

        return card

    def _rebuild_band_sliders(self) -> None:
        while child := self.sliders_box.get_first_child():
            self.sliders_box.remove(child)
        self._band_scales.clear()
        self._band_value_labels.clear()

        mode = self.engine.dsp_state.get("eq_mode", "12")
        labels = EQ_20_LABELS if mode == "20" else EQ_12_LABELS
        values = self.engine.dsp_state["eq_bands_20"] if mode == "20" else self.engine.dsp_state["eq_bands_12"]

        for idx, (lbl_txt, val) in enumerate(zip(labels, values)):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            col.set_halign(Gtk.Align.CENTER)

            val_lbl = Gtk.Label(label=f"{val:+.0f}")
            val_lbl.add_css_class("trad-subtitle")
            col.append(val_lbl)

            sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, -15.0, 15.0, 0.5)
            sc.set_inverted(True)
            sc.set_draw_value(False)
            sc.set_size_request(-1, 130)
            sc.set_value(val)
            sc.connect("value-changed", self._on_band_slider_changed, idx)
            col.append(sc)

            freq_lbl = Gtk.Label(label=lbl_txt)
            freq_lbl.add_css_class("trad-subtitle")
            col.append(freq_lbl)

            self._band_scales.append(sc)
            self._band_value_labels.append(val_lbl)
            self.sliders_box.append(col)

    def _all_presets(self) -> dict[str, list[float]]:
        merged = dict(EQ_PRESETS_12)
        custom = self.settings.get("custom_eq_presets", {}) or {}
        for k, v in custom.items():
            if isinstance(v, list) and len(v) == 12:
                merged[k] = v
        return merged

    def _rebuild_preset_dropdown(self) -> None:
        names = list(self._all_presets().keys())
        self._preset_names = names
        self.preset_dropdown.set_model(Gtk.StringList.new(names))

    # ------------------------------------------------------------------
    # Synchronization & Callbacks
    # ------------------------------------------------------------------
    def set_palette(self, palette: ResolvedPalette) -> None:
        self.eq_curve.set_palette(palette)

    def update_vu_meter(self, rms_db: list[float]) -> None:
        if rms_db:
            avg = sum(rms_db) / len(rms_db)
            agc = " • AGC ON" if self.engine.dsp_state.get("agc_enabled") else ""
            self.lbl_vu.set_label(f"Output: {avg:.1f} dB{agc}")

    def sync_from_engine(self) -> None:
        self._updating_ui = True
        try:
            st = self.engine.dsp_state
            mode = st.get("eq_mode", "12")
            self.btn_mode_12.remove_css_class("active")
            self.btn_mode_20.remove_css_class("active")
            (self.btn_mode_20 if mode == "20" else self.btn_mode_12).add_css_class("active")

            self.sw_eq.set_active(bool(st.get("eq_enabled", True)))
            self._rebuild_band_sliders()
            labels = EQ_20_LABELS if mode == "20" else EQ_12_LABELS
            values = st["eq_bands_20"] if mode == "20" else st["eq_bands_12"]
            self.eq_curve.set_data(values, labels, bool(st.get("eq_enabled", True)))

            preset_name = st.get("eq_preset", "Flat")
            if preset_name in self._preset_names:
                self.preset_dropdown.set_selected(self._preset_names.index(preset_name))

            rev_names = list(REVERB_PRESETS.keys())
            rev_p = st.get("reverb_preset", "Small Room")
            if rev_p in rev_names:
                self.reverb_dropdown.set_selected(rev_names.index(rev_p))

            for key, widget in self._controls.items():
                val = st.get(key)
                if isinstance(widget, Gtk.Switch):
                    widget.set_active(bool(val))
                elif isinstance(widget, Gtk.CheckButton):
                    widget.set_active(bool(val))
                elif isinstance(widget, Gtk.Scale) and val is not None:
                    widget.set_value(float(val))

            for cid, card in self._dsp_cards.items():
                tkey = f"{cid}_enabled"
                active = bool(st.get(tkey, False))
                if cid == "speed":
                    active = abs(float(st.get("speed", 1.0)) - 1.0) > 0.01
                elif cid == "pitch":
                    active = abs(float(st.get("pitch_semitones", 0.0))) > 0.1
                elif cid == "balance":
                    active = abs(float(st.get("balance", 0.0))) > 0.04
                if active:
                    card.add_css_class("dsp-active")
                else:
                    card.remove_css_class("dsp-active")
        finally:
            self._updating_ui = False

    def _persist(self) -> None:
        self.settings.data["dsp"] = dict(self.engine.dsp_state)
        self.settings.save()

    def _switch_eq_mode(self, mode: str) -> None:
        self.engine.set_eq_mode(mode)
        self._persist()
        self.sync_from_engine()

    def _on_eq_toggled(self, _sw, state: bool) -> bool:
        if self._updating_ui:
            return False
        self.engine.update_dsp("eq_enabled", bool(state))
        self._persist()
        mode = self.engine.dsp_state.get("eq_mode", "12")
        labels = EQ_20_LABELS if mode == "20" else EQ_12_LABELS
        values = self.engine.dsp_state["eq_bands_20"] if mode == "20" else self.engine.dsp_state["eq_bands_12"]
        self.eq_curve.set_data(values, labels, bool(state))
        return False

    def _on_band_slider_changed(self, scale: Gtk.Scale, idx: int) -> None:
        if self._updating_ui:
            return
        val = round(scale.get_value(), 1)
        self.engine.set_eq_band(idx, val)
        if idx < len(self._band_value_labels):
            self._band_value_labels[idx].set_label(f"{val:+.0f}")
        mode = self.engine.dsp_state.get("eq_mode", "12")
        labels = EQ_20_LABELS if mode == "20" else EQ_12_LABELS
        values = self.engine.dsp_state["eq_bands_20"] if mode == "20" else self.engine.dsp_state["eq_bands_12"]
        self.eq_curve.set_data(values, labels, bool(self.engine.dsp_state.get("eq_enabled", True)))
        self._persist()

    def _on_curve_band_dragged(self, idx: int, db: float) -> None:
        self._updating_ui = True
        try:
            self.engine.set_eq_band(idx, db)
            if idx < len(self._band_scales):
                self._band_scales[idx].set_value(db)
            if idx < len(self._band_value_labels):
                self._band_value_labels[idx].set_label(f"{db:+.0f}")
        finally:
            self._updating_ui = False
        self._persist()

    def _on_preset_selected(self, dropdown: Gtk.DropDown, _pspec) -> None:
        if self._updating_ui:
            return
        idx = dropdown.get_selected()
        if idx < len(self._preset_names):
            name = self._preset_names[idx]
            presets = self._all_presets()
            if name in presets:
                self.engine.apply_eq_preset(name, presets[name])
                self._persist()
                self.sync_from_engine()
                self._on_status(f"EQ preset applied: {name}")

    def _on_save_custom_preset(self, _btn) -> None:
        name = self.entry_preset_name.get_text().strip()
        if not name:
            self._on_status("Enter a custom preset name first.")
            return
        custom = dict(self.settings.get("custom_eq_presets", {}) or {})
        custom[name] = list(self.engine.dsp_state["eq_bands_12"])
        self.settings.set("custom_eq_presets", custom)
        self.engine.dsp_state["eq_preset"] = name
        self._persist()
        self._rebuild_preset_dropdown()
        self.sync_from_engine()
        self.entry_preset_name.set_text("")
        self._on_status(f"Saved custom EQ preset: {name}")

    def _on_delete_custom_preset(self, _btn) -> None:
        idx = self.preset_dropdown.get_selected()
        if idx >= len(self._preset_names):
            return
        name = self._preset_names[idx]
        custom = dict(self.settings.get("custom_eq_presets", {}) or {})
        if name not in custom:
            self._on_status("Built-in Stellio presets cannot be deleted.")
            return
        del custom[name]
        self.settings.set("custom_eq_presets", custom)
        self._rebuild_preset_dropdown()
        self.sync_from_engine()
        self._on_status(f"Deleted custom preset: {name}")

    def _on_reset_all(self, _btn) -> None:
        self.engine.reset_dsp()
        self._persist()
        self.sync_from_engine()
        self._on_status("Reset Equalizer and all 14 DSP effects to Flat/Default.")

    def _on_reverb_preset_selected(self, dropdown: Gtk.DropDown, _pspec) -> None:
        if self._updating_ui:
            return
        names = list(REVERB_PRESETS.keys())
        idx = dropdown.get_selected()
        if idx < len(names):
            self.engine.apply_reverb_preset(names[idx])
            self._persist()
            self.sync_from_engine()

    def _on_dsp_switch(self, _sw, state: bool, key: str, card_id: str) -> bool:
        if self._updating_ui:
            return False
        self.engine.update_dsp(key, bool(state))
        card = self._dsp_cards.get(card_id)
        if card:
            if state:
                card.add_css_class("dsp-active")
            else:
                card.remove_css_class("dsp-active")
        self._persist()
        return False

    def _on_dsp_slider(
        self,
        scale: Gtk.Scale,
        key: str,
        fmt: Callable[[float], str],
        val_label: Gtk.Label,
    ) -> None:
        val = scale.get_value()
        val_label.set_label(fmt(val))
        if self._updating_ui:
            return
        self.engine.update_dsp(key, val)
        self._persist()

    def _on_check_toggled(self, btn: Gtk.CheckButton, key: str) -> None:
        if self._updating_ui:
            return
        self.engine.update_dsp(key, btn.get_active())
        self._persist()
