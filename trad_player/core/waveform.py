"""Waveform peak extractor for Stellio's iconic horizontal waveform seekbar."""

from __future__ import annotations

import array
import hashlib
import json
import math
import subprocess
import threading
from pathlib import Path
from typing import Callable

from trad_player.core.constants import WAVEFORMS_DIR
from trad_player.core.settings import ensure_directories

DEFAULT_BARS = 110


def _cache_path(media_path: str) -> Path:
    ensure_directories()
    key = hashlib.sha1(media_path.encode("utf-8", errors="ignore")).hexdigest()[:20]
    return WAVEFORMS_DIR / f"wf_{key}.json"


def generate_fallback_waveform(seed_text: str, num_bars: int = DEFAULT_BARS) -> list[float]:
    """Smooth musical placeholder waveform while real FFmpeg peaks decode."""
    h = int(hashlib.md5(seed_text.encode("utf-8", errors="ignore")).hexdigest()[:8], 16)
    out = []
    for i in range(num_bars):
        t = i / max(1, num_bars - 1)
        envelope = math.sin(t * math.pi) ** 0.55
        w1 = 0.5 + 0.5 * math.sin(i * 0.42 + (h % 17))
        w2 = 0.5 + 0.5 * math.cos(i * 1.13 + (h % 31))
        val = 0.16 + 0.78 * envelope * (0.55 * w1 + 0.45 * w2)
        out.append(round(max(0.12, min(1.0, val)), 3))
    return out


def extract_waveform_peaks(media_path: str, num_bars: int = DEFAULT_BARS) -> list[float]:
    """Decode audio downmixed to mono 4 kHz s16le via FFmpeg and compute RMS/peak bars."""
    cp = _cache_path(media_path)
    if cp.exists():
        try:
            data = json.loads(cp.read_text(encoding="utf-8"))
            if isinstance(data, list) and len(data) == num_bars:
                return data
        except Exception:
            pass

    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-v", "quiet", "-i", media_path,
                "-vn", "-ac", "1", "-ar", "4000", "-f", "s16le", "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        raw = proc.stdout
        if len(raw) < num_bars * 4:
            return generate_fallback_waveform(media_path, num_bars)

        samples = array.array("h")
        samples.frombytes(raw[: (len(raw) // 2) * 2])
        total = len(samples)
        chunk = max(1, total // num_bars)
        peaks: list[float] = []
        for i in range(num_bars):
            start = i * chunk
            end = min(total, start + chunk)
            if start >= end:
                peaks.append(0.15)
                continue
            # Sample at stride for fast pure-Python peak extraction
            stride = max(1, (end - start) // 80)
            mx = 0
            for idx in range(start, end, stride):
                v = abs(samples[idx])
                if v > mx:
                    mx = v
            peaks.append(mx / 32768.0)

        hi = max(peaks) if peaks else 1.0
        if hi < 0.01:
            hi = 1.0
        normalized = [round(max(0.10, min(1.0, (p / hi) ** 0.78)), 3) for p in peaks]
        try:
            cp.write_text(json.dumps(normalized), encoding="utf-8")
        except Exception:
            pass
        return normalized
    except Exception:
        return generate_fallback_waveform(media_path, num_bars)


def extract_waveform_async(
    media_path: str,
    callback: Callable[[str, list[float]], None],
    num_bars: int = DEFAULT_BARS,
) -> None:
    def worker() -> None:
        peaks = extract_waveform_peaks(media_path, num_bars=num_bars)
        callback(media_path, peaks)

    threading.Thread(target=worker, daemon=True).start()
