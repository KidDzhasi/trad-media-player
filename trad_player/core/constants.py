"""Constants, Stellio EQ bands/presets, DSP ranges, and file format definitions."""

import os
from pathlib import Path

APP_ID = "io.trad.MediaPlayer"
APP_NAME = "Trad Media Player"

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "trad-media-player"
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "trad-media-player"
THUMBS_DIR = CACHE_DIR / "thumbs"
COVERS_DIR = CACHE_DIR / "covers"
WAVEFORMS_DIR = CACHE_DIR / "waveforms"
LYRICS_DIR = CACHE_DIR / "lyrics"
DB_PATH = CONFIG_DIR / "library.db"
SETTINGS_PATH = CONFIG_DIR / "settings.json"

AUDIO_EXTENSIONS = {
    ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wav", ".wma",
    ".aiff", ".aif", ".ape", ".wv", ".dsf", ".dff", ".mka", ".oga",
    ".mp2", ".mpc", ".tta", ".spx", ".alac",
}

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".flv", ".wmv",
    ".ts", ".m2ts", ".ogv", ".3gp", ".mpg", ".mpeg", ".vob", ".rmvb",
}

ALL_MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

COVER_FILENAMES = (
    "cover.jpg", "cover.png", "cover.jpeg", "cover.webp",
    "folder.jpg", "folder.png", "folder.jpeg",
    "front.jpg", "front.png", "album.jpg", "album.png",
    "artwork.jpg", "artwork.png", "thumb.jpg", "thumb.png",
)

# Exact Stellio 12-Band Equalizer frequencies (Hz)
EQ_12_BANDS = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 12000, 16000, 20000]
EQ_12_LABELS = ["31", "63", "125", "250", "500", "1K", "2K", "4K", "8K", "12K", "16K", "20K"]

# Stellio Premium 20-Band Parametric Equalizer frequencies (Hz)
EQ_20_BANDS = [
    25, 31, 40, 50, 63, 80, 100, 125, 160, 250,
    400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 14000, 20000,
]
EQ_20_LABELS = [
    "25", "31", "40", "50", "63", "80", "100", "125", "160", "250",
    "400", "630", "1K", "1.6K", "2.5K", "4K", "6.3K", "10K", "14K", "20K",
]

# Built-in Stellio EQ Presets (12-band values in dB, range -15.0 to +15.0)
EQ_PRESETS_12 = {
    "Flat":         [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "Bass Boost":   [8.5, 7.0, 5.5, 3.0, 1.0, 0.0, 0.0, 0.5, 1.0, 1.5, 1.5, 1.0],
    "Rock":         [5.5, 4.5, 3.0, 1.0, -1.0, -1.5, 0.5, 3.0, 4.5, 5.0, 4.5, 3.5],
    "Pop":          [-1.0, 1.5, 3.5, 4.0, 2.5, 0.0, -1.0, -0.5, 1.5, 3.0, 3.5, 2.5],
    "Classical":    [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -0.5, -1.5, -2.5, -2.0, -1.0, 1.0],
    "Jazz":         [3.5, 2.5, 1.5, 2.0, -1.0, -1.0, 0.5, 2.0, 3.0, 3.5, 2.5, 2.0],
    "Electronic":   [6.5, 5.5, 3.0, 0.5, -1.5, 1.0, 0.5, 2.5, 4.5, 5.5, 5.0, 4.0],
    "Hip-Hop":      [7.0, 6.0, 3.5, 2.0, -1.0, -1.0, 1.0, 0.5, 2.0, 3.5, 3.0, 2.0],
    "Vocal":        [-3.0, -2.5, -1.5, 1.0, 3.5, 5.0, 4.5, 3.0, 1.0, -0.5, -1.5, -2.0],
    "Acoustic":     [3.5, 3.0, 2.0, 1.0, 2.0, 1.5, 2.5, 3.0, 3.5, 2.5, 2.0, 1.5],
    "R&B":          [6.0, 5.0, 3.5, 1.5, -1.5, -1.0, 1.5, 2.5, 3.0, 3.5, 2.5, 1.5],
    "Metal":        [5.0, 4.0, 1.5, -2.0, -3.5, -2.0, 2.0, 4.5, 5.5, 5.0, 4.0, 3.0],
    "Dance":        [6.0, 5.5, 4.0, 1.0, 0.0, 1.5, 3.0, 3.5, 4.0, 3.5, 2.5, 1.5],
    "Lounge":       [-2.0, -1.0, 0.5, 2.0, 3.5, 2.0, 0.5, -1.0, 1.5, 2.0, 1.0, 0.0],
    "Deep":         [7.5, 6.5, 4.5, 2.0, 1.0, -1.0, -2.0, -1.5, 0.5, 1.5, 1.0, 0.0],
    "Treble Boost": [-1.0, -0.5, 0.0, 0.0, 0.5, 1.5, 3.0, 5.0, 6.5, 7.5, 8.0, 7.0],
    "Headphones":   [3.5, 4.5, 2.5, -1.0, -1.5, 0.5, 2.5, 4.0, 5.0, 4.5, 3.5, 2.5],
    "Studio":       [1.0, 1.5, 0.5, 0.0, -0.5, 0.0, 0.5, 1.0, 1.5, 1.5, 1.0, 0.5],
}

# Stellio Reverb Room Presets: (room_size, damping, width, level)
REVERB_PRESETS = {
    "Off":         (0.0, 0.5, 1.0, 0.0),
    "Small Room":  (0.32, 0.65, 0.75, 0.25),
    "Medium Hall": (0.55, 0.50, 0.85, 0.35),
    "Large Hall":  (0.78, 0.38, 1.00, 0.45),
    "Plate":       (0.62, 0.25, 0.90, 0.40),
    "Cathedral":   (0.92, 0.28, 1.00, 0.55),
    "Studio":      (0.42, 0.70, 0.80, 0.22),
}

# Default DSP state for all 14 Stellio Audio Effects
DEFAULT_DSP_STATE = {
    "eq_enabled": True,
    "eq_mode": "12",  # "12" or "20"
    "eq_preset": "Flat",
    "eq_bands_12": [0.0] * 12,
    "eq_bands_20": [0.0] * 20,
    # 1. VolumeAmp (Preamp) in dB (-12 to +12)
    "volume_amp_enabled": False,
    "volume_amp_db": 0.0,
    # 2. Z-Bass (0 to 100%)
    "z_bass_enabled": False,
    "z_bass": 0.0,
    # 3. Z-Mids (-100 to +100%)
    "z_mids_enabled": False,
    "z_mids": 0.0,
    # 4. Z-Treble (0 to 100%)
    "z_treble_enabled": False,
    "z_treble": 0.0,
    # 5. Reverb
    "reverb_enabled": False,
    "reverb_preset": "Small Room",
    "reverb_room_size": 0.45,
    "reverb_damping": 0.5,
    "reverb_width": 0.85,
    "reverb_level": 0.3,
    # 6. Echo
    "echo_enabled": False,
    "echo_delay_ms": 240.0,
    "echo_intensity": 0.35,
    "echo_feedback": 0.35,
    # 7. Balance (-1.0 Left to +1.0 Right) & Stereo Width (0.0 = pure stereo bypass to 1.0)
    "balance": 0.0,
    "stereo_width": 0.0,
    # 8. Speed (0.50x to 2.00x)
    "speed": 1.0,
    # 9. Tone / Pitch (-12 to +12 semitones)
    "pitch_semitones": 0.0,
    # 10. Compression
    "compressor_enabled": False,
    "compressor_threshold": 0.5,
    "compressor_ratio": 0.5,
    # 11. AGC (Automatic Gain Control)
    "agc_enabled": False,
    "agc_target_db": -14.0,
    # 12. AutoWah
    "autowah_enabled": False,
    "autowah_rate": 1.5,
    "autowah_depth": 0.65,
    "autowah_resonance": 0.6,
    # 13. Flanger
    "flanger_enabled": False,
    "flanger_rate": 0.6,
    "flanger_depth": 0.65,
    "flanger_feedback": 0.45,
    # 14. Limiter / Headroom Management
    "limiter_enabled": True,
    # Playback transitions & Hi-Res normalization
    "replaygain_enabled": False,
    "replaygain_album_mode": False,
    "gapless_enabled": True,
    "crossfade_seconds": 0.0,
}


def resample_eq_bands(values: list[float], target_count: int) -> list[float]:
    """Smoothly interpolate EQ curve between 12-band and 20-band modes."""
    if len(values) == target_count:
        return list(values)
    if not values:
        return [0.0] * target_count
    n = len(values)
    out = []
    for i in range(target_count):
        pos = i * (n - 1) / max(1, target_count - 1)
        lo = int(pos)
        hi = min(n - 1, lo + 1)
        frac = pos - lo
        out.append(round(values[lo] * (1.0 - frac) + values[hi] * frac, 2))
    return out
