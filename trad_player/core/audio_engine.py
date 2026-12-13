"""Full GStreamer audio/video engine implementing Stellio's 12/20-band EQ and all 14 sound effects."""

from __future__ import annotations

import copy
import math
import re
import time
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gst  # noqa: E402

from trad_player.core.constants import (  # noqa: E402
    DEFAULT_DSP_STATE,
    EQ_12_BANDS,
    EQ_20_BANDS,
    REVERB_PRESETS,
    resample_eq_bands,
)

Gst.init(None)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


class TradAudioEngine:
    """Native GStreamer playbin + 14-effect DSP bin + gtk4paintablesink video engine.

    Implemented Stellio DSP chain:
      1.  VolumeAmp (Preamp)            -> audioamplify
      2.  Z-Bass                        -> equalizer-3bands (band0)
      3.  Z-Mids                        -> equalizer-3bands (band1)
      4.  Z-Treble                      -> equalizer-3bands (band2)
      5.  Reverb                        -> freeverb (room-size, damping, width, level)
      6.  Echo                          -> audioecho (delay, intensity, feedback)
      7.  Balance + Stereo Width        -> audiopanorama + stereo
      8.  Speed (pitch-preserved)       -> pitch (tempo)
      9.  Tone / Pitch (speed-indep.)   -> pitch (pitch)
      10. Compression (Compressor)      -> audiodynamic (soft-knee compressor)
      11. AGC (Automatic Gain Control)  -> level RMS detector + smooth gain riding volume
      12. AutoWah                       -> dynamic sweeping resonant peaking filter
      13. Flanger                       -> LFO-swept short-delay comb audioecho
      14. Limiter / Headroom Guard      -> rglimiter

    Plus:
      - 12-band (Stellio exact) & 20-band (Premium Pro) parametric/graphic equalizer
      - ReplayGain (rgvolume Track/Album mode)
      - Gapless playback (about-to-finish pre-queue)
      - Crossfade volume ramp
      - Live 48-band FFT spectrum analyzer (spectrum)
      - Live RMS/peak metering (level)
      - Native Wayland/GTK4 video rendering (gtk4paintablesink)
    """

    SPECTRUM_BANDS = 48

    def __init__(self, headless: bool = False):
        self.headless = headless
        self.dsp_state: dict[str, Any] = copy.deepcopy(DEFAULT_DSP_STATE)

        self._volume: float = 0.85
        self._muted: bool = False
        self._current_uri: str | None = None
        self._next_uri_provider: Callable[[], str | None] | None = None
        self._is_playing: bool = False
        self._duration_ns: int = 0
        self._position_ns: int = 0

        # Live telemetry
        self.spectrum_magnitudes: list[float] = [-80.0] * self.SPECTRUM_BANDS
        self.rms_db: list[float] = [-60.0, -60.0]
        self.peak_db: list[float] = [-60.0, -60.0]
        self.stream_info: dict[str, Any] = {}

        # AGC / Crossfade / Sleep fade multipliers
        self._agc_gain: float = 1.0
        self._fade_gain: float = 1.0
        self._sleep_fade_gain: float = 1.0
        self._lfo_phase: float = 0.0
        self._last_lfo_time: float = time.monotonic()

        # A-B loop points (seconds)
        self.ab_loop_a: float | None = None
        self.ab_loop_b: float | None = None

        # Callbacks
        self.on_eos: Callable[[], None] | None = None
        self.on_state_changed: Callable[[bool], None] | None = None
        self.on_spectrum: Callable[[list[float]], None] | None = None
        self.on_level: Callable[[list[float], list[float]], None] | None = None
        self.on_stream_info: Callable[[dict[str, Any]], None] | None = None
        self.on_error: Callable[[str], None] | None = None
        self.on_gapless_advanced: Callable[[], None] | None = None

        self.video_paintable = None
        self._elements: dict[str, Gst.Element] = {}
        self._lfo_source_id: int | None = None
        self._crossfade_source_id: int | None = None
        self._gapless_triggered: bool = False
        self._switching_uri: bool = False

        self._build_pipeline()
        self.apply_all_dsp()

    def _build_pipeline(self) -> None:
        self.playbin = Gst.ElementFactory.make("playbin", "trad-playbin")
        if self.playbin is None:
            raise RuntimeError("GStreamer playbin element is unavailable.")

        # Build custom DSP audio-filter bin
        self.dsp_bin = Gst.Bin.new("trad-dsp-bin")

        def make(factory: str, name: str) -> Gst.Element | None:
            el = Gst.ElementFactory.make(factory, name)
            if el is not None:
                self._elements[name] = el
                self.dsp_bin.add(el)
            return el

        chain: list[Gst.Element] = []

        def add_el(factory: str, name: str) -> Gst.Element | None:
            el = make(factory, name)
            if el is not None:
                chain.append(el)
            return el

        q_in = add_el("queue", "dsp_q_in")
        if q_in:
            q_in.set_property("max-size-buffers", 20)
            q_in.set_property("max-size-bytes", 0)
            q_in.set_property("max-size-time", 400_000_000)

        add_el("audioconvert", "conv_in")
        add_el("audioresample", "resample_in")

        # Lock entire DSP pipeline to 32-bit float (F32LE) for massive clipping-free headroom!
        f32_caps = add_el("capsfilter", "dsp_f32_caps")
        if f32_caps:
            f32_caps.set_property("caps", Gst.Caps.from_string("audio/x-raw,format=F32LE"))

        # ReplayGain
        rg = add_el("rgvolume", "rgvolume")
        if rg:
            rg.set_property("album-mode", False)
            rg.set_property("headroom", 0.0)
            rg.set_property("pre-amp", 0.0)

        # Automatic EQ / Z-Tone / Stereo Headroom Preamp (prevents digital clipping when boosting Bass/EQ!)
        eq_headroom = add_el("volume", "eq_headroom")
        if eq_headroom:
            eq_headroom.set_property("volume", 1.0)

        # Speed & Tone/Pitch (SoundTouch)
        pitch = add_el("pitch", "pitch")
        if pitch:
            pitch.set_property("tempo", 1.0)
            pitch.set_property("pitch", 1.0)

        add_el("audioconvert", "conv_post_pitch")

        # 12/20-Band Graphic/Parametric Equalizer
        eq = add_el("equalizer-nbands", "eq_nbands")
        if eq:
            self._configure_eq_bands(eq, EQ_12_BANDS)

        # Z-Bass, Z-Mids, Z-Treble
        z_eq = add_el("equalizer-3bands", "z_tone")
        if z_eq:
            z_eq.set_property("band0", 0.0)
            z_eq.set_property("band1", 0.0)
            z_eq.set_property("band2", 0.0)

        # VolumeAmp (Preamp) — clipping-method=3 (none) preserves full 32-bit float headroom!
        amp = add_el("audioamplify", "volume_amp")
        if amp:
            amp.set_property("amplification", 1.0)
            amp.set_property("clipping-method", 3)

        # AutoWah resonant sweeping filter (1-band equalizer swept smoothly via LFO+envelope)
        wah = add_el("equalizer-nbands", "autowah")
        if wah:
            wah.set_property("num-bands", 1)
            b0 = wah.get_child_by_index(0)
            if b0:
                b0.set_property("freq", 800.0)
                b0.set_property("bandwidth", 350.0)
                b0.set_property("gain", 0.0)

        # Flanger (short modulated comb delay)
        flanger = add_el("audioecho", "flanger")
        if flanger:
            flanger.set_property("max-delay", 25_000_000)  # 25 ms
            flanger.set_property("delay", 4_000_000)       # 4 ms
            flanger.set_property("intensity", 0.0)
            flanger.set_property("feedback", 0.0)

        # Echo
        echo = add_el("audioecho", "echo")
        if echo:
            echo.set_property("max-delay", 1_500_000_000)  # 1.5 s
            echo.set_property("delay", 240_000_000)        # 240 ms
            echo.set_property("intensity", 0.0)
            echo.set_property("feedback", 0.0)

        # Reverb
        reverb = add_el("freeverb", "reverb")
        if reverb:
            reverb.set_property("room-size", 0.45)
            reverb.set_property("damping", 0.5)
            reverb.set_property("width", 0.85)
            reverb.set_property("level", 0.0)

        # Compression (soft-knee dynamic range compressor)
        comp = add_el("audiodynamic", "compressor")
        if comp:
            comp.set_property("characteristics", "soft-knee")
            comp.set_property("mode", "compressor")
            comp.set_property("threshold", 1.0)
            comp.set_property("ratio", 1.0)  # 1.0 = bit-exact bypass

        # Balance
        pan = add_el("audiopanorama", "balance")
        if pan:
            pan.set_property("panorama", 0.0)

        # Dynamic gain node for AGC + Crossfade + Sleep Timer fade-out
        dyn_vol = add_el("volume", "dyn_volume")
        if dyn_vol:
            dyn_vol.set_property("volume", 1.0)

        # Transparent F32LE Soft-Knee Peak Limiter (0.00% distortion below -0.7 dBFS, smooth ceiling above!)
        # Replaces rglimiter which harshly tanh-distorted normal music above -6 dBFS!
        limiter = add_el("audiodynamic", "limiter")
        if limiter:
            limiter.set_property("characteristics", "soft-knee")
            limiter.set_property("mode", "compressor")
            limiter.set_property("threshold", 0.92)
            limiter.set_property("ratio", 0.08)

        add_el("audioconvert", "conv_pre_stereo")

        # Stereo width (disabled by default so normal playback is 100% pure & unclipped!)
        stereo = add_el("stereo", "stereo")
        if stereo:
            stereo.set_property("active", False)
            stereo.set_property("stereo", 0.0)

        add_el("audioconvert", "conv_post_stereo")

        # Level metering (feeds real-time AGC + VU)
        level = add_el("level", "level")
        if level:
            level.set_property("post-messages", True)
            level.set_property("interval", 50_000_000)  # 50 ms

        # Real-time 48-band FFT Spectrum analyzer
        spec = add_el("spectrum", "spectrum")
        if spec:
            spec.set_property("bands", self.SPECTRUM_BANDS)
            spec.set_property("threshold", -80)
            spec.set_property("post-messages", True)
            spec.set_property("message-magnitude", True)
            spec.set_property("interval", 50_000_000)  # 20 fps — silky smooth, low CPU

        add_el("audioconvert", "conv_out")

        q_out = add_el("queue", "dsp_q_out")
        if q_out:
            q_out.set_property("max-size-buffers", 20)
            q_out.set_property("max-size-bytes", 0)
            q_out.set_property("max-size-time", 400_000_000)

        # Link all elements in chain
        for a, b in zip(chain, chain[1:]):
            if not a.link(b):
                raise RuntimeError(f"Failed to link GStreamer DSP {a.get_name()} -> {b.get_name()}")

        # Expose ghost pads on dsp_bin
        sink_pad = chain[0].get_static_pad("sink")
        src_pad = chain[-1].get_static_pad("src")
        self.dsp_bin.add_pad(Gst.GhostPad.new("sink", sink_pad))
        self.dsp_bin.add_pad(Gst.GhostPad.new("src", src_pad))

        self.playbin.set_property("audio-filter", self.dsp_bin)

        # Audio sink
        if self.headless:
            audio_sink = Gst.ElementFactory.make("fakesink", "audio-sink")
            if audio_sink:
                audio_sink.set_property("sync", False)
                self.playbin.set_property("audio-sink", audio_sink)
            video_sink = Gst.ElementFactory.make("fakesink", "video-sink")
            if video_sink:
                video_sink.set_property("sync", False)
                self.playbin.set_property("video-sink", video_sink)
        else:
            # Prefer autoaudiosink (PipeWire / PulseAudio on Fedora)
            audio_sink = Gst.ElementFactory.make("autoaudiosink", "audio-sink")
            if audio_sink:
                self.playbin.set_property("audio-sink", audio_sink)

            # Native GTK4 video paintable sink
            gtk4_sink = Gst.ElementFactory.make("gtk4paintablesink", "gtk4-video-sink")
            if gtk4_sink is not None:
                self.video_paintable = gtk4_sink.get_property("paintable")
                gl_bin = Gst.ElementFactory.make("glsinkbin", "gl-video-bin")
                if gl_bin is not None:
                    gl_bin.set_property("sink", gtk4_sink)
                    self.playbin.set_property("video-sink", gl_bin)
                else:
                    self.playbin.set_property("video-sink", gtk4_sink)

        # Signals & Bus
        self.playbin.connect("about-to-finish", self._on_about_to_finish)

        self.bus = self.playbin.get_bus()
        self.bus.add_signal_watch()
        self.bus.connect("message", self._on_bus_message)

        # Start 30 Hz LFO / AutoWah / Flanger / A-B loop modulation timer
        self._lfo_source_id = GLib.timeout_add(33, self._on_dsp_tick)

    def _configure_eq_bands(self, eq: Gst.Element, frequencies: list[int]) -> None:
        count = len(frequencies)
        eq.set_property("num-bands", count)
        for idx, freq in enumerate(frequencies):
            band = eq.get_child_by_index(idx)
            if band is None:
                continue
            band.set_property("freq", float(freq))
            # Musical bandwidth proportional to band spacing
            if idx == 0:
                bw = float(frequencies[1] - frequencies[0])
            elif idx == count - 1:
                bw = float(frequencies[-1] - frequencies[-2])
            else:
                bw = float((frequencies[idx + 1] - frequencies[idx - 1]) * 0.55)
            band.set_property("bandwidth", max(20.0, bw))

    # ------------------------------------------------------------------
    # Playback Control
    # ------------------------------------------------------------------
    def set_next_uri_provider(self, provider: Callable[[], str | None]) -> None:
        self._next_uri_provider = provider

    def load_file(self, path: str | Path, autoplay: bool = True) -> None:
        p = Path(path).resolve()
        uri = p.as_uri()
        self.load_uri(uri, autoplay=autoplay)

    def load_uri(self, uri: str, autoplay: bool = True) -> None:
        self._switching_uri = True
        self._gapless_triggered = False
        self.ab_loop_a = None
        self.ab_loop_b = None
        try:
            # Transition cleanly to READY (never blocking NULL inside bus callbacks -> zero PipeWire/SoundTouch deadlocks!)
            self.playbin.set_state(Gst.State.READY)
            self._current_uri = uri
            self._duration_ns = 0
            self._position_ns = 0
            self.stream_info = {}
            self.playbin.set_property("uri", uri)
            self.set_volume(self._volume)
            self.set_muted(self._muted)
            self.apply_all_dsp()

            cf = float(self.dsp_state.get("crossfade_seconds", 0.0))
            if autoplay:
                if cf > 0.1 and not self.headless:
                    self._fade_gain = 0.05
                    self._update_dyn_volume()
                    self.play()
                    self._start_crossfade_in(cf)
                else:
                    self._fade_gain = 1.0
                    self._update_dyn_volume()
                    self.play()
            else:
                self.playbin.set_state(Gst.State.PAUSED)
                self._is_playing = False
                if self.on_state_changed:
                    self.on_state_changed(False)
        finally:
            self._switching_uri = False

    def play(self) -> None:
        self.playbin.set_state(Gst.State.PLAYING)
        self._is_playing = True
        if self.on_state_changed:
            self.on_state_changed(True)

    def pause(self) -> None:
        self.playbin.set_state(Gst.State.PAUSED)
        self._is_playing = False
        if self.on_state_changed:
            self.on_state_changed(False)

    def toggle_play_pause(self) -> bool:
        if self._is_playing:
            self.pause()
        else:
            self.play()
        return self._is_playing

    def stop(self) -> None:
        self.playbin.set_state(Gst.State.NULL)
        self._is_playing = False
        self._position_ns = 0
        if self.on_state_changed:
            self.on_state_changed(False)

    def seek_seconds(self, seconds: float) -> None:
        dur = self.get_duration()
        if dur > 0:
            seconds = _clamp(seconds, 0.0, max(0.0, dur - 0.05))
        else:
            seconds = max(0.0, seconds)
        ns = int(seconds * Gst.SECOND)
        self.playbin.seek_simple(
            Gst.Format.TIME,
            Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
            ns,
        )
        self._position_ns = ns

    def seek_relative(self, delta_seconds: float) -> None:
        self.seek_seconds(self.get_position() + delta_seconds)

    def get_position(self) -> float:
        ok, pos = self.playbin.query_position(Gst.Format.TIME)
        if ok and pos >= 0:
            self._position_ns = pos
        return self._position_ns / Gst.SECOND

    def get_duration(self) -> float:
        ok, dur = self.playbin.query_duration(Gst.Format.TIME)
        if ok and dur > 0:
            self._duration_ns = dur
        return self._duration_ns / Gst.SECOND

    @property
    def is_playing(self) -> bool:
        return self._is_playing

    def set_volume(self, volume: float) -> None:
        self._volume = _clamp(volume, 0.0, 1.0)
        self.playbin.set_property("volume", self._volume)

    def get_volume(self) -> float:
        return self._volume

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self.playbin.set_property("mute", self._muted)

    def get_muted(self) -> bool:
        return self._muted

    def set_sleep_fade_multiplier(self, mult: float) -> None:
        self._sleep_fade_gain = _clamp(mult, 0.0, 1.0)
        self._update_dyn_volume()

    # Video / Audio / Subtitle track selection
    def get_track_counts(self) -> dict[str, int]:
        return {
            "audio": self.playbin.get_property("n-audio"),
            "video": self.playbin.get_property("n-video"),
            "text": self.playbin.get_property("n-text"),
        }

    def set_audio_track(self, index: int) -> None:
        self.playbin.set_property("current-audio", index)

    def set_subtitle_track(self, index: int) -> None:
        flags = self.playbin.get_property("flags")
        if index < 0:
            # Disable subtitles bit (0x04)
            self.playbin.set_property("flags", flags & ~0x04)
        else:
            self.playbin.set_property("flags", flags | 0x04)
            self.playbin.set_property("current-text", index)

    # ------------------------------------------------------------------
    # Full Stellio EQ + 14 Audio Effects Application
    # ------------------------------------------------------------------
    def load_dsp_state(self, state: dict[str, Any]) -> None:
        for k, v in state.items():
            if k in self.dsp_state:
                self.dsp_state[k] = copy.deepcopy(v)
        self.apply_all_dsp()

    def update_dsp(self, key: str, value: Any) -> None:
        self.dsp_state[key] = value
        self.apply_all_dsp()

    def set_eq_mode(self, mode: str) -> None:
        mode = "20" if str(mode) == "20" else "12"
        old_mode = self.dsp_state.get("eq_mode", "12")
        if mode != old_mode:
            if mode == "20":
                self.dsp_state["eq_bands_20"] = resample_eq_bands(
                    self.dsp_state["eq_bands_12"], 20
                )
            else:
                self.dsp_state["eq_bands_12"] = resample_eq_bands(
                    self.dsp_state["eq_bands_20"], 12
                )
        self.dsp_state["eq_mode"] = mode
        eq = self._elements.get("eq_nbands")
        if eq is not None:
            freqs = EQ_20_BANDS if mode == "20" else EQ_12_BANDS
            self._configure_eq_bands(eq, freqs)
        self._apply_eq()

    def set_eq_band(self, index: int, gain_db: float) -> None:
        gain_db = _clamp(gain_db, -15.0, 15.0)
        mode = self.dsp_state.get("eq_mode", "12")
        key = "eq_bands_20" if mode == "20" else "eq_bands_12"
        bands = self.dsp_state[key]
        if 0 <= index < len(bands):
            bands[index] = round(gain_db, 2)
            # Keep the other mode in sync
            other_key = "eq_bands_12" if mode == "20" else "eq_bands_20"
            other_len = 12 if mode == "20" else 20
            self.dsp_state[other_key] = resample_eq_bands(bands, other_len)
        self._apply_eq()

    def apply_eq_preset(self, name: str, values_12: list[float]) -> None:
        self.dsp_state["eq_preset"] = name
        self.dsp_state["eq_bands_12"] = [round(_clamp(v, -15.0, 15.0), 2) for v in values_12[:12]]
        self.dsp_state["eq_bands_20"] = resample_eq_bands(self.dsp_state["eq_bands_12"], 20)
        self._apply_eq()

    def apply_reverb_preset(self, preset_name: str) -> None:
        if preset_name in REVERB_PRESETS:
            room, damp, width, level = REVERB_PRESETS[preset_name]
            self.dsp_state["reverb_preset"] = preset_name
            self.dsp_state["reverb_enabled"] = preset_name != "Off"
            self.dsp_state["reverb_room_size"] = room
            self.dsp_state["reverb_damping"] = damp
            self.dsp_state["reverb_width"] = width
            self.dsp_state["reverb_level"] = level
            self._apply_reverb()

    def reset_dsp(self) -> None:
        self.dsp_state = copy.deepcopy(DEFAULT_DSP_STATE)
        eq = self._elements.get("eq_nbands")
        if eq is not None:
            self._configure_eq_bands(eq, EQ_12_BANDS)
        self.apply_all_dsp()

    def apply_all_dsp(self) -> None:
        self._apply_eq()
        self._apply_z_tones()
        self._apply_volume_amp()
        self._apply_reverb()
        self._apply_echo()
        self._apply_balance_stereo()
        self._apply_speed_pitch()
        self._apply_compressor()
        self._apply_replaygain()
        self._apply_limiter()
        self._apply_autowah_flanger_idle()
        self._update_dyn_volume()

    def _update_eq_headroom(self) -> None:
        """Automatic audiophile preamp headroom compensation so EQ / Z-Bass / Stereo boosts NEVER clip!"""
        hr = self._elements.get("eq_headroom")
        if hr is None:
            return
        boost_db = 0.0
        if bool(self.dsp_state.get("eq_enabled", True)):
            mode = self.dsp_state.get("eq_mode", "12")
            gains = self.dsp_state["eq_bands_20"] if mode == "20" else self.dsp_state["eq_bands_12"]
            max_eq = max((float(g) * 0.8 for g in gains), default=0.0)
            if max_eq > 0.2:
                boost_db += max_eq
        max_z = 0.0
        if self.dsp_state.get("z_bass_enabled"):
            max_z = max(max_z, (float(self.dsp_state.get("z_bass", 0.0)) / 100.0) * 10.5)
        if self.dsp_state.get("z_mids_enabled"):
            max_z = max(max_z, (float(self.dsp_state.get("z_mids", 0.0)) / 100.0) * 9.0)
        if self.dsp_state.get("z_treble_enabled"):
            max_z = max(max_z, (float(self.dsp_state.get("z_treble", 0.0)) / 100.0) * 10.5)
        if max_z > 0.2:
            boost_db += max_z * 0.85
        st_w = _clamp(self.dsp_state.get("stereo_width", 0.0), 0.0, 1.0)
        if st_w > 0.01:
            boost_db += st_w * 4.5

        if boost_db > 0.25:
            trim_db = min(14.0, boost_db + 0.5)
            hr.set_property("volume", float(10.0 ** (-trim_db / 20.0)))
        else:
            hr.set_property("volume", 1.0)

    def _apply_eq(self) -> None:
        eq = self._elements.get("eq_nbands")
        if eq is None:
            return
        mode = self.dsp_state.get("eq_mode", "12")
        freqs = EQ_20_BANDS if mode == "20" else EQ_12_BANDS
        if eq.get_property("num-bands") != len(freqs):
            self._configure_eq_bands(eq, freqs)
        enabled = bool(self.dsp_state.get("eq_enabled", True))
        gains = self.dsp_state["eq_bands_20"] if mode == "20" else self.dsp_state["eq_bands_12"]
        for i, g in enumerate(gains):
            band = eq.get_child_by_index(i)
            if band is not None:
                # GStreamer equalizer-nbands supports -24.0 to +12.0 dB
                gst_gain = _clamp(g * 0.8, -24.0, 12.0) if enabled else 0.0
                band.set_property("gain", gst_gain)
        self._update_eq_headroom()

    def _apply_z_tones(self) -> None:
        z_eq = self._elements.get("z_tone")
        if z_eq is None:
            return
        bass = float(self.dsp_state.get("z_bass", 0.0)) if self.dsp_state.get("z_bass_enabled") else 0.0
        mids = float(self.dsp_state.get("z_mids", 0.0)) if self.dsp_state.get("z_mids_enabled") else 0.0
        treble = float(self.dsp_state.get("z_treble", 0.0)) if self.dsp_state.get("z_treble_enabled") else 0.0
        z_eq.set_property("band0", _clamp((bass / 100.0) * 10.5, -24.0, 12.0))
        z_eq.set_property("band1", _clamp((mids / 100.0) * 9.0, -24.0, 12.0))
        z_eq.set_property("band2", _clamp((treble / 100.0) * 10.5, -24.0, 12.0))
        self._update_eq_headroom()

    def _apply_volume_amp(self) -> None:
        amp = self._elements.get("volume_amp")
        if amp is None:
            return
        if self.dsp_state.get("volume_amp_enabled"):
            db = _clamp(self.dsp_state.get("volume_amp_db", 0.0), -12.0, 12.0)
            amp.set_property("amplification", float(10.0 ** (db / 20.0)))
        else:
            amp.set_property("amplification", 1.0)

    def _apply_reverb(self) -> None:
        rev = self._elements.get("reverb")
        if rev is None:
            return
        if self.dsp_state.get("reverb_enabled"):
            rev.set_property("room-size", _clamp(self.dsp_state.get("reverb_room_size", 0.45), 0.0, 1.0))
            rev.set_property("damping", _clamp(self.dsp_state.get("reverb_damping", 0.5), 0.0, 1.0))
            rev.set_property("width", _clamp(self.dsp_state.get("reverb_width", 0.85), 0.0, 1.0))
            rev.set_property("level", _clamp(self.dsp_state.get("reverb_level", 0.3), 0.0, 1.0))
        else:
            rev.set_property("level", 0.0)

    def _apply_echo(self) -> None:
        echo = self._elements.get("echo")
        if echo is None:
            return
        if self.dsp_state.get("echo_enabled"):
            delay_ns = int(_clamp(self.dsp_state.get("echo_delay_ms", 240.0), 20.0, 1200.0) * 1_000_000)
            echo.set_property("delay", delay_ns)
            echo.set_property("intensity", _clamp(self.dsp_state.get("echo_intensity", 0.35), 0.0, 0.9))
            echo.set_property("feedback", _clamp(self.dsp_state.get("echo_feedback", 0.35), 0.0, 0.85))
        else:
            echo.set_property("intensity", 0.0)
            echo.set_property("feedback", 0.0)

    def _apply_balance_stereo(self) -> None:
        pan = self._elements.get("balance")
        if pan is not None:
            pan.set_property("panorama", _clamp(self.dsp_state.get("balance", 0.0), -1.0, 1.0))
        st = self._elements.get("stereo")
        if st is not None:
            w = _clamp(self.dsp_state.get("stereo_width", 0.0), 0.0, 1.0)
            st.set_property("active", w > 0.01)
            # In GStreamer gststereo, 0.10 = 1.0x normal stereo; values > 0.20 clip S16LE heavily!
            # Map user 0.0..1.0 smoothly to musical widening 0.10..0.165 with headroom trim.
            st.set_property("stereo", 0.10 + w * 0.065 if w > 0.01 else 0.10)
        self._update_eq_headroom()

    def _apply_speed_pitch(self) -> None:
        pitch_el = self._elements.get("pitch")
        if pitch_el is None:
            return
        tempo = _clamp(self.dsp_state.get("speed", 1.0), 0.5, 2.0)
        semitones = _clamp(self.dsp_state.get("pitch_semitones", 0.0), -12.0, 12.0)
        pitch_factor = float(2.0 ** (semitones / 12.0))
        pitch_el.set_property("tempo", tempo)
        pitch_el.set_property("pitch", pitch_factor)

    def _apply_compressor(self) -> None:
        comp = self._elements.get("compressor")
        if comp is None:
            return
        if self.dsp_state.get("compressor_enabled"):
            thresh = _clamp(self.dsp_state.get("compressor_threshold", 0.5), 0.05, 0.95)
            # In audiodynamic compressor mode, lower ratio = stronger compression (0.15..1.0)
            strength = _clamp(self.dsp_state.get("compressor_ratio", 0.5), 0.0, 1.0)
            gst_ratio = _clamp(1.0 - strength * 0.8, 0.15, 1.0)
            comp.set_property("threshold", thresh)
            comp.set_property("ratio", gst_ratio)
        else:
            comp.set_property("threshold", 1.0)
            comp.set_property("ratio", 1.0)

    def _apply_replaygain(self) -> None:
        rg = self._elements.get("rgvolume")
        if rg is None:
            return
        if self.dsp_state.get("replaygain_enabled"):
            rg.set_property("album-mode", bool(self.dsp_state.get("replaygain_album_mode", False)))
            rg.set_property("pre-amp", 0.0)
            rg.set_property("headroom", 3.0)
        else:
            rg.set_property("pre-amp", 0.0)
            rg.set_property("headroom", 0.0)

    def _apply_limiter(self) -> None:
        lim = self._elements.get("limiter")
        if lim is not None:
            if bool(self.dsp_state.get("limiter_enabled", True)):
                lim.set_property("threshold", 0.92)
                lim.set_property("ratio", 0.08)
            else:
                lim.set_property("threshold", 1.0)
                lim.set_property("ratio", 1.0)

    def _apply_autowah_flanger_idle(self) -> None:
        if not self.dsp_state.get("autowah_enabled"):
            wah = self._elements.get("autowah")
            if wah:
                b0 = wah.get_child_by_index(0)
                if b0:
                    b0.set_property("gain", 0.0)
        if not self.dsp_state.get("flanger_enabled"):
            fl = self._elements.get("flanger")
            if fl:
                fl.set_property("intensity", 0.0)
                fl.set_property("feedback", 0.0)
        if not self.dsp_state.get("agc_enabled"):
            self._agc_gain = 1.0

    def _update_dyn_volume(self) -> None:
        dyn = self._elements.get("dyn_volume")
        if dyn is not None:
            total = _clamp(self._agc_gain * self._fade_gain * self._sleep_fade_gain, 0.0, 3.0)
            dyn.set_property("volume", total)

    # ------------------------------------------------------------------
    # Real-time 30 Hz Modulation (AutoWah, Flanger, A-B Loop)
    # ------------------------------------------------------------------
    def _on_dsp_tick(self) -> bool:
        if not self._is_playing:
            return True
        autowah_on = bool(self.dsp_state.get("autowah_enabled"))
        flanger_on = bool(self.dsp_state.get("flanger_enabled"))
        ab_on = self.ab_loop_a is not None and self.ab_loop_b is not None
        if not (autowah_on or flanger_on or ab_on):
            return True

        now = time.monotonic()
        dt = min(0.1, max(0.001, now - self._last_lfo_time))
        self._last_lfo_time = now
        self._lfo_phase += dt

        if autowah_on:
            wah = self._elements.get("autowah")
            if wah:
                b0 = wah.get_child_by_index(0)
                if b0:
                    rate = _clamp(self.dsp_state.get("autowah_rate", 1.5), 0.2, 6.0)
                    depth = _clamp(self.dsp_state.get("autowah_depth", 0.65), 0.0, 1.0)
                    res = _clamp(self.dsp_state.get("autowah_resonance", 0.6), 0.1, 1.0)
                    avg_rms = sum(self.rms_db) / max(1, len(self.rms_db))
                    env = _clamp((avg_rms + 50.0) / 45.0, 0.0, 1.0)
                    lfo = 0.5 + 0.5 * math.sin(2.0 * math.pi * rate * self._lfo_phase)
                    mod = 0.65 * lfo + 0.35 * env
                    freq = 260.0 + mod * depth * 2600.0
                    b0.set_property("freq", float(freq))
                    b0.set_property("bandwidth", float(520.0 - res * 360.0))
                    b0.set_property("gain", float(4.0 + res * 7.5))

        if flanger_on:
            fl = self._elements.get("flanger")
            if fl:
                rate = _clamp(self.dsp_state.get("flanger_rate", 0.6), 0.1, 5.0)
                depth = _clamp(self.dsp_state.get("flanger_depth", 0.65), 0.0, 1.0)
                fb = _clamp(self.dsp_state.get("flanger_feedback", 0.45), 0.0, 0.85)
                lfo = 0.5 + 0.5 * math.sin(2.0 * math.pi * rate * self._lfo_phase)
                delay_ms = 1.2 + lfo * depth * 9.5
                fl.set_property("delay", int(delay_ms * 1_000_000))
                fl.set_property("intensity", _clamp(0.25 + depth * 0.55, 0.0, 0.85))
                fl.set_property("feedback", fb)

        if ab_on and self.ab_loop_b > self.ab_loop_a + 0.2:
            pos = self.get_position()
            if pos >= self.ab_loop_b:
                self.seek_seconds(self.ab_loop_a)

        return True

    def _start_crossfade_in(self, seconds: float) -> None:
        if self._crossfade_source_id is not None:
            GLib.source_remove(self._crossfade_source_id)
            self._crossfade_source_id = None
        start = time.monotonic()
        dur = max(0.2, min(12.0, seconds))

        def step() -> bool:
            elapsed = time.monotonic() - start
            t = _clamp(elapsed / dur, 0.0, 1.0)
            self._fade_gain = 0.05 + 0.95 * (t * t)
            self._update_dyn_volume()
            if t >= 1.0:
                self._crossfade_source_id = None
                return False
            return True

        self._crossfade_source_id = GLib.timeout_add(30, step)

    # ------------------------------------------------------------------
    # GStreamer Bus & Gapless Events
    # ------------------------------------------------------------------
    def _on_about_to_finish(self, _playbin: Gst.Element) -> None:
        if self._switching_uri:
            return
        if not self.dsp_state.get("gapless_enabled", True):
            return
        if self._next_uri_provider is None:
            return
        next_uri = self._next_uri_provider()
        if next_uri and next_uri != self._current_uri:
            self._gapless_triggered = True
            self._current_uri = next_uri
            self.playbin.set_property("uri", next_uri)
            if self.on_gapless_advanced:
                GLib.idle_add(self.on_gapless_advanced)

    def _on_bus_message(self, _bus: Gst.Bus, msg: Gst.Message) -> None:
        t = msg.type
        if t == Gst.MessageType.EOS:
            self._is_playing = False
            if self.on_state_changed:
                GLib.idle_add(lambda: (self.on_state_changed(False), False)[1])
            if self.on_eos:
                # Always defer EOS track advance to next idle tick so GStreamer bus/stream locks are released first!
                GLib.idle_add(lambda: (self.on_eos(), False)[1])
        elif t == Gst.MessageType.ERROR:
            err, _debug = msg.parse_error()
            self._is_playing = False
            if self.on_state_changed:
                GLib.idle_add(lambda: (self.on_state_changed(False), False)[1])
            if self.on_error:
                err_msg = str(err.message)
                GLib.idle_add(lambda m=err_msg: (self.on_error(m), False)[1])
        elif t == Gst.MessageType.ELEMENT:
            st = msg.get_structure()
            if st is None:
                return
            name = st.get_name()
            if name == "spectrum":
                mags = self._extract_float_list(st, "magnitude")
                if mags:
                    self.spectrum_magnitudes = mags
                    if self.on_spectrum:
                        self.on_spectrum(self.spectrum_magnitudes)
            elif name == "level":
                rms = self._extract_float_list(st, "rms")
                peak = self._extract_float_list(st, "peak")
                if rms:
                    self.rms_db = rms
                if peak:
                    self.peak_db = peak
                self._update_agc_from_rms()
                if self.on_level:
                    self.on_level(self.rms_db, self.peak_db)
        elif t == Gst.MessageType.STREAM_START:
            self._inspect_stream_caps()
        elif t == Gst.MessageType.STATE_CHANGED and msg.src == self.playbin:
            _, new_state, _ = msg.parse_state_changed()
            if new_state == Gst.State.PLAYING:
                self._inspect_stream_caps()

    @staticmethod
    def _extract_float_list(st: Gst.Structure, field: str) -> list[float]:
        try:
            val = st.get_value(field)
            if val is not None:
                return [float(x) for x in val]
        except Exception:
            pass
        # Fallback for PyGObject builds without GstValueList override
        try:
            s = st.to_string()
            m = re.search(rf"{re.escape(field)}=\([^)]+\)\{{\s*([^}}]+)\s*\}}", s)
            if m:
                out = []
                for tok in m.group(1).split(","):
                    tok = tok.strip()
                    if tok:
                        # Strip optional type prefix like (float)-42.5
                        if ")" in tok:
                            tok = tok.rsplit(")", 1)[-1].strip()
                        out.append(float(tok))
                return out
        except Exception:
            pass
        return []

    def _update_agc_from_rms(self) -> None:
        if not self.dsp_state.get("agc_enabled"):
            if abs(self._agc_gain - 1.0) > 0.005:
                self._agc_gain = 1.0
                self._update_dyn_volume()
            return
        if not self.rms_db:
            return
        avg_rms = sum(self.rms_db) / len(self.rms_db)
        if avg_rms < -55.0:
            # Silence gate: relax back to unity
            self._agc_gain += (1.0 - self._agc_gain) * 0.05
            self._update_dyn_volume()
            return
        target_db = _clamp(self.dsp_state.get("agc_target_db", -14.0), -24.0, -6.0)
        diff_db = _clamp(target_db - avg_rms, -12.0, 12.0)
        desired = float(10.0 ** (diff_db / 20.0))
        desired = _clamp(desired, 0.35, 2.5)
        # Fast attack (prevent loudness jump), smooth release
        alpha = 0.18 if desired < self._agc_gain else 0.04
        self._agc_gain += (desired - self._agc_gain) * alpha
        self._update_dyn_volume()

    def _inspect_stream_caps(self) -> None:
        info: dict[str, Any] = {}
        try:
            pad = self.playbin.emit("get-audio-pad", 0)
            if pad:
                caps = pad.get_current_caps()
                if caps and caps.get_size() > 0:
                    s = caps.get_structure(0)
                    ok_r, rate = s.get_int("rate")
                    if ok_r:
                        info["sample_rate"] = rate
                    ok_c, ch = s.get_int("channels")
                    if ok_c:
                        info["channels"] = ch
                    fmt = s.get_string("format")
                    if fmt:
                        info["sample_format"] = fmt
            vpad = self.playbin.emit("get-video-pad", 0)
            if vpad:
                vcaps = vpad.get_current_caps()
                if vcaps and vcaps.get_size() > 0:
                    vs = vcaps.get_structure(0)
                    ok_w, w = vs.get_int("width")
                    ok_h, h = vs.get_int("height")
                    if ok_w and ok_h:
                        info["video_width"] = w
                        info["video_height"] = h
        except Exception:
            pass
        if info:
            self.stream_info.update(info)
            if self.on_stream_info:
                self.on_stream_info(self.stream_info)

    def shutdown(self) -> None:
        if self._lfo_source_id is not None:
            GLib.source_remove(self._lfo_source_id)
            self._lfo_source_id = None
        if self._crossfade_source_id is not None:
            GLib.source_remove(self._crossfade_source_id)
            self._crossfade_source_id = None
        self.stop()
