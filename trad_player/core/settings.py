"""Persistent application settings, custom EQ presets, and theme configuration."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from trad_player.core.constants import (
    CACHE_DIR,
    CONFIG_DIR,
    COVERS_DIR,
    DEFAULT_DSP_STATE,
    LYRICS_DIR,
    SETTINGS_PATH,
    THUMBS_DIR,
    WAVEFORMS_DIR,
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "volume": 0.85,
    "muted": False,
    "shuffle": False,
    "repeat_mode": "off",  # "off", "all", "one"
    "theme_id": "chameleon_dark",
    "chameleon_enabled": True,
    "auto_day_night": False,
    "day_theme_id": "chameleon_light",
    "night_theme_id": "chameleon_dark",
    "day_start_hour": 7,
    "night_start_hour": 19,
    "list_animation": "redline_scale",  # "none", "fade", "redline_scale"
    "compact_lists": False,
    "show_visualizer": True,
    "show_waveform": True,
    "show_hires_badge": True,
    "auto_fetch_lyrics": True,
    "save_fetched_lyrics_sidecar": False,
    "auto_scan_on_startup": True,
    "show_right_panel": True,
    "keep_playing_in_background": True,
    "watched_folders": [],
    "watched_folders_initialized": False,
    "download_music_dir": str(Path.home() / "Music" / "Trad Downloads"),
    "download_video_dir": str(Path.home() / "Videos" / "Trad Downloads"),
    "audio_engine_v2_migrated": False,
    "custom_eq_presets": {},  # name -> list[float] (12 bands)
    "dsp": copy.deepcopy(DEFAULT_DSP_STATE),
    "last_active_tab": "music",
    "window_width": 1160,
    "window_height": 690,
}


def ensure_directories() -> None:
    """Create application config and cache directories."""
    for d in (CONFIG_DIR, CACHE_DIR, THUMBS_DIR, COVERS_DIR, WAVEFORMS_DIR, LYRICS_DIR):
        d.mkdir(parents=True, exist_ok=True)


class SettingsManager:
    """Thread-safe JSON-backed settings store."""

    def __init__(self, path: Path = SETTINGS_PATH):
        ensure_directories()
        self.path = path
        self.data: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._deep_merge(self.data, raw)
            except Exception:
                pass
        # Seed standard ~/Music and ~/Videos folders once so startup auto-scan works out of the box
        if not self.data.get("watched_folders_initialized"):
            defaults = [
                str(p) for p in (Path.home() / "Music", Path.home() / "Videos") if p.exists() and p.is_dir()
            ]
            existing = list(self.data.get("watched_folders", []) or [])
            for d in defaults:
                if d not in existing:
                    existing.append(d)
            self.data["watched_folders"] = existing
            self.data["watched_folders_initialized"] = True
        # One-time Hi-Fi audio fix: reset legacy clipping default stereo_width=0.2 -> 0.0 (pure stereo)
        if not self.data.get("audio_engine_v2_migrated"):
            dsp = self.data.get("dsp", {})
            if isinstance(dsp, dict) and abs(float(dsp.get("stereo_width", 0.0)) - 0.2) < 0.015:
                dsp["stereo_width"] = 0.0
            self.data["volume"] = min(1.0, float(self.data.get("volume", 0.85)))
            self.data["audio_engine_v2_migrated"] = True
            self.save()

    def save(self) -> None:
        ensure_directories()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    @property
    def dsp(self) -> dict[str, Any]:
        return self.data["dsp"]

    def set_dsp(self, key: str, value: Any, save: bool = True) -> None:
        self.data["dsp"][key] = value
        if save:
            self.save()

    @staticmethod
    def _deep_merge(target: dict[str, Any], source: dict[str, Any]) -> None:
        for k, v in source.items():
            if k in target and isinstance(target[k], dict) and isinstance(v, dict):
                SettingsManager._deep_merge(target[k], v)
            else:
                target[k] = v
