"""Synced (.lrc) & embedded lyrics loader, parser, offline cache, YouTube timed captions fetcher, and live sync offset."""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mutagen import File as MutagenFile

from trad_player.core.constants import LYRICS_DIR
from trad_player.core.settings import ensure_directories

LRC_TIME_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]")
VTT_CUE_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)
VTT_TAG_RE = re.compile(r"<[^>]+>")
NOISE_BRACKETS_RE = re.compile(
    r"[\(\[\{]\s*(?:official\s*(?:music\s*)?(?:video|audio|lyric(?:s)?)|"
    r"lyrics?|hd|hq|4k|remaster(?:ed)?(?:\s*\d{4})?|audio|video|"
    r"feat\.?[^)\]}]*|ft\.?[^)\]}]*|explicit|clean|radio\s*edit|live|version|bonus\s*track)"
    r"[^)\]}]*[\)\]\}]",
    re.IGNORECASE,
)
TRACK_NUM_PREFIX_RE = re.compile(r"^\s*\d{1,3}\s*[-._)]\s*")
USER_AGENT = "TradMediaPlayer/1.0 (Linux; Stellio-inspired Media Player)"

_SESSION_MISSES: set[str] = set()


@dataclass
class LyricLine:
    timestamp: float | None  # None for plain unsynced lyrics
    text: str


@dataclass
class LyricsResult:
    raw_text: str
    lines: list[LyricLine]
    source: str  # e.g. "Local .lrc", "LRCLIB (Synced)", "YouTube (Synced)"
    synced: bool
    offset_seconds: float = 0.0


def _cache_file_for(media_path: str) -> Path:
    ensure_directories()
    key = hashlib.sha1(media_path.encode("utf-8", errors="ignore")).hexdigest()[:20]
    return LYRICS_DIR / f"lyr_{key}.json"


def _normalize_match_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def clean_track_metadata(
    title: str,
    artist: str = "",
    album: str = "",
    media_path: str = "",
) -> tuple[str, str, str]:
    """Normalize noisy filenames & tags for high hit-rate automatic lyrics lookup."""
    t = (title or "").strip()
    a = (artist or "").strip()
    alb = (album or "").strip()

    if a.lower() in ("unknown artist", "unknown", "various artists"):
        a = ""
    if alb.lower() in ("unknown album", "unknown", "videos"):
        alb = ""

    # Strip YouTube "- Topic" suffix from artist tags (very common in YT Music downloads!)
    a = re.sub(r"\s*-\s*topic\s*$", "", a, flags=re.IGNORECASE).strip()

    # Strip leading track numbers first (e.g. "03 - Artist - Song")
    t = TRACK_NUM_PREFIX_RE.sub("", t).strip()

    # Strip pipe-separated channel/subtitle noise often found in YouTube titles
    if " | " in t and not a:
        t = t.split(" | ", 1)[0].strip()

    if not a and " - " in t:
        parts = t.split(" - ", 1)
        left = parts[0].strip()
        right = parts[1].strip()
        if left and right:
            a, t = left, right
    elif not a and media_path:
        stem = TRACK_NUM_PREFIX_RE.sub("", Path(media_path).stem).strip()
        if " - " in stem:
            parts = stem.split(" - ", 1)
            a, t = parts[0].strip(), parts[1].strip()

    t = NOISE_BRACKETS_RE.sub("", t)
    t = re.sub(r"\s+(?:feat\.?|ft\.?)\s+.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s{2,}", " ", t).strip(" -_|")

    a = re.sub(r"\s+(?:feat\.?|ft\.?)\s+.*$", "", a, flags=re.IGNORECASE)
    a = re.sub(r"\s{2,}", " ", a).strip(" -_|")

    return t, a, alb


def parse_lrc(raw_text: str) -> list[LyricLine]:
    """Parse LRC synced lyrics or plain text lyrics."""
    synced: list[LyricLine] = []
    plain: list[LyricLine] = []

    for line in raw_text.splitlines():
        matches = list(LRC_TIME_RE.finditer(line))
        if matches:
            text = LRC_TIME_RE.sub("", line).strip()
            for m in matches:
                mins = int(m.group(1))
                secs = int(m.group(2))
                frac_str = m.group(3) or "0"
                frac = int(frac_str) / (
                    1000.0 if len(frac_str) == 3 else 100.0 if len(frac_str) == 2 else 10.0
                )
                ts = mins * 60.0 + secs + frac
                synced.append(LyricLine(timestamp=ts, text=text or "♪"))
        else:
            stripped = line.strip()
            if stripped and not re.match(r"^\[[a-zA-Z]{2,}:.*\]$", stripped):
                plain.append(LyricLine(timestamp=None, text=stripped))

    if synced:
        synced.sort(key=lambda x: x.timestamp or 0.0)
        return synced
    return plain


def parse_vtt_to_lrc(vtt_text: str) -> str:
    """Convert YouTube WebVTT subtitles/auto-captions into clean deduplicated synced LRC format."""
    blocks = re.split(r"\r?\n\r?\n", vtt_text)
    lrc_lines: list[str] = []
    last_clean = ""

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        cue_idx = -1
        ts_sec = 0.0
        for i, ln in enumerate(lines):
            m = VTT_CUE_RE.search(ln)
            if m:
                cue_idx = i
                h = int(m.group(1) or 0)
                mi = int(m.group(2))
                sc = int(m.group(3))
                ms = int(m.group(4))
                ts_sec = h * 3600 + mi * 60 + sc + (ms / 1000.0)
                break
        if cue_idx < 0:
            continue

        raw_body = " ".join(lines[cue_idx + 1:])
        clean = VTT_TAG_RE.sub("", raw_body)
        clean = html.unescape(clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean:
            continue
        # Deduplicate rolling YouTube auto-caption repeats
        if clean.lower() == last_clean.lower():
            continue
        if last_clean and clean.lower().startswith(last_clean.lower()):
            delta = clean[len(last_clean):].strip()
            if not delta:
                continue
            # Keep the newly completed line
            clean = delta
        last_clean = clean

        mins = int(ts_sec // 60)
        secs = ts_sec % 60.0
        lrc_lines.append(f"[{mins:02d}:{secs:05.2f}] {clean}")

    return "\n".join(lrc_lines)


def _is_synced(lines: list[LyricLine]) -> bool:
    return bool(lines and lines[0].timestamp is not None)


def _load_saved_offset(media_path: str) -> float:
    cf = _cache_file_for(media_path)
    if cf.exists():
        try:
            data = json.loads(cf.read_text(encoding="utf-8"))
            return float(data.get("offset_seconds", 0.0) or 0.0)
        except Exception:
            pass
    return 0.0


def save_lyrics_offset(media_path: str, offset_seconds: float) -> None:
    """Persist per-track lyrics sync offset (seconds) in offline cache."""
    cf = _cache_file_for(media_path)
    data: dict = {}
    if cf.exists():
        try:
            data = json.loads(cf.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["offset_seconds"] = round(float(offset_seconds), 2)
    cf.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _find_fuzzy_sibling_lrc(media_path: Path, title: str) -> Path | None:
    if not media_path.parent.exists():
        return None
    target_keys = {_normalize_match_key(media_path.stem)}
    if title:
        clean_t, _, _ = clean_track_metadata(title)
        if clean_t:
            target_keys.add(_normalize_match_key(clean_t))
    target_keys.discard("")
    if not target_keys:
        return None
    try:
        for cand in media_path.parent.iterdir():
            if not cand.is_file() or cand.suffix.lower() != ".lrc":
                continue
            ckey = _normalize_match_key(cand.stem)
            for tk in target_keys:
                if len(tk) >= 4 and (tk == ckey or tk in ckey or ckey in tk):
                    return cand
    except Exception:
        pass
    return None


def load_local_lyrics(media_path: str, title: str = "") -> LyricsResult | None:
    """Check sidecar .lrc/.txt, fuzzy sibling .lrc, embedded tags, and offline cache."""
    p = Path(media_path)
    saved_offset = _load_saved_offset(media_path)

    for ext in (".lrc", ".LRC", ".txt"):
        sidecar = p.with_suffix(ext)
        if sidecar.exists():
            try:
                raw = sidecar.read_text(encoding="utf-8", errors="ignore")
                if raw.strip():
                    lines = parse_lrc(raw)
                    if lines:
                        return LyricsResult(raw, lines, f"Local {sidecar.suffix}", _is_synced(lines), saved_offset)
            except Exception:
                pass

    fuzzy = _find_fuzzy_sibling_lrc(p, title)
    if fuzzy is not None:
        try:
            raw = fuzzy.read_text(encoding="utf-8", errors="ignore")
            if raw.strip():
                lines = parse_lrc(raw)
                if lines:
                    return LyricsResult(raw, lines, f"Folder {fuzzy.name}", _is_synced(lines), saved_offset)
        except Exception:
            pass

    try:
        audio = MutagenFile(str(p))
        if audio is not None and getattr(audio, "tags", None) is not None:
            tags = audio.tags
            for k in list(tags.keys()):
                kl = str(k).lower()
                if kl.startswith("uslt") or kl in (
                    "\xa9lyr", "lyrics", "syncedlyrics", "unsyncedlyrics", "lyrics:description"
                ):
                    val = tags[k]
                    raw = str(getattr(val, "text", val[0] if isinstance(val, list) else val))
                    if raw.strip():
                        lines = parse_lrc(raw)
                        if lines:
                            return LyricsResult(raw, lines, "Embedded Tags", _is_synced(lines), saved_offset)
    except Exception:
        pass

    cf = _cache_file_for(media_path)
    if cf.exists():
        try:
            data = json.loads(cf.read_text(encoding="utf-8"))
            raw = str(data.get("raw_text", ""))
            source = str(data.get("source", "Cached Offline"))
            if raw.strip():
                lines = parse_lrc(raw)
                if lines:
                    return LyricsResult(
                        raw, lines, f"{source} • Cached", _is_synced(lines), saved_offset
                    )
        except Exception:
            pass

    return None


def load_lyrics_for_media(media_path: str, title: str = "") -> tuple[str, list[LyricLine]]:
    res = load_local_lyrics(media_path, title=title)
    if res is None:
        return "", []
    return res.raw_text, res.lines


def save_lyrics_cache(media_path: str, raw_text: str, source: str, offset_seconds: float = 0.0) -> Path:
    cf = _cache_file_for(media_path)
    cf.write_text(
        json.dumps(
            {"raw_text": raw_text, "source": source, "offset_seconds": round(float(offset_seconds), 2)},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    _SESSION_MISSES.discard(media_path)
    return cf


def save_lyrics_sidecar(media_path: str, raw_text: str) -> Path:
    lrc_path = Path(media_path).with_suffix(".lrc")
    lrc_path.write_text(raw_text, encoding="utf-8")
    _SESSION_MISSES.discard(media_path)
    return lrc_path


def _http_get_json(url: str, timeout: float = 7.0):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _fetch_from_lrclib(
    title: str,
    artist: str,
    album: str,
    duration: float,
    timeout: float = 7.0,
) -> tuple[str, str, float] | None:
    """Query LRCLIB; returns (raw_lyrics, source_label, duration_diff_seconds)."""
    if title and artist:
        params: dict[str, str] = {"track_name": title, "artist_name": artist}
        if album:
            params["album_name"] = album
        if duration and duration > 5:
            params["duration"] = str(int(round(duration)))
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
        try:
            data = _http_get_json(url, timeout=timeout)
            if isinstance(data, dict):
                it_dur = float(data.get("duration") or duration or 0.0)
                diff = abs(duration - it_dur) if (duration > 5 and it_dur > 5) else 0.0
                if data.get("syncedLyrics"):
                    return str(data["syncedLyrics"]).strip(), "LRCLIB (Synced)", diff
                if data.get("plainLyrics"):
                    return str(data["plainLyrics"]).strip(), "LRCLIB", diff
        except Exception:
            pass

    search_params = {"track_name": title} if title else {}
    if artist:
        search_params["artist_name"] = artist
    if not search_params:
        return None
    s_url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(search_params)
    try:
        results = _http_get_json(s_url, timeout=timeout)
        if not isinstance(results, list) or not results:
            q = f"{artist} {title}".strip()
            results = _http_get_json(
                "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q}),
                timeout=timeout,
            )
        if not isinstance(results, list) or not results:
            return None

        best_score = -1e9
        best_tuple: tuple[str, str, float] | None = None
        nt = _normalize_match_key(title)
        na = _normalize_match_key(artist)

        for item in results[:12]:
            if not isinstance(item, dict):
                continue
            synced = (item.get("syncedLyrics") or "").strip()
            plain = (item.get("plainLyrics") or "").strip()
            if not synced and not plain:
                continue

            score = 0.0
            if synced:
                score += 42.0
            it_title = _normalize_match_key(str(item.get("trackName", "")))
            it_artist = _normalize_match_key(str(item.get("artistName", "")))
            if nt and it_title == nt:
                score += 35.0
            elif nt and (nt in it_title or it_title in nt):
                score += 18.0
            if na and it_artist == na:
                score += 30.0
            elif na and (na in it_artist or it_artist in na):
                score += 14.0

            it_dur = float(item.get("duration") or 0.0)
            diff = abs(duration - it_dur) if (duration > 5 and it_dur > 5) else 999.0
            if duration > 5 and it_dur > 5:
                if diff <= 3.0:
                    score += 28.0
                elif diff <= 8.0:
                    score += 10.0
                else:
                    score -= min(35.0, diff * 0.6)

            if score > best_score:
                best_score = score
                best_tuple = (
                    (synced, "LRCLIB (Synced)", diff) if synced else (plain, "LRCLIB", diff)
                )

        if best_tuple and best_score >= 15.0:
            return best_tuple
    except Exception:
        pass
    return None


def _fetch_from_youtube_captions(
    raw_title: str,
    artist: str,
    duration: float,
    timeout: float = 16.0,
) -> tuple[str, str, float] | None:
    """Fetch time-synced lyrics/captions directly from the duration-matched YouTube video via yt-dlp."""
    if shutil.which("yt-dlp") is None:
        return None
    query = f"{artist} {raw_title}".strip() if artist else raw_title.strip()
    if not query:
        return None

    try:
        # 1. Search top 3 YouTube matches and pick the one whose duration best matches the user's audio file!
        meta_proc = subprocess.run(
            [
                "yt-dlp",
                "--dump-json",
                "--flat-playlist",
                "--no-warnings",
                f"ytsearch3:{query}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        candidates: list[tuple[float, str, float]] = []
        for line in meta_proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                vid_url = obj.get("url") or obj.get("webpage_url")
                if vid_url and not str(vid_url).startswith("http"):
                    vid_url = f"https://www.youtube.com/watch?v={vid_url}"
                vid_dur = float(obj.get("duration") or 0.0)
                diff = abs(duration - vid_dur) if (duration > 5 and vid_dur > 5) else 15.0
                if vid_url:
                    candidates.append((diff, str(vid_url), vid_dur))
            except Exception:
                continue

        if not candidates:
            return None
        candidates.sort(key=lambda x: x[0])
        best_diff, best_url, _ = candidates[0]

        # 2. Fetch timed WebVTT captions (manual subtitles first, then auto-captions)
        with tempfile.TemporaryDirectory(prefix="trad_yt_lyr_") as tmp:
            subprocess.run(
                [
                    "yt-dlp",
                    "--skip-download",
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-langs", "en.*,en",
                    "--sub-format", "vtt",
                    "--no-warnings",
                    "-o", str(Path(tmp) / "sub.%(ext)s"),
                    best_url,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
            vtts = sorted(Path(tmp).glob("*.vtt"))
            if not vtts:
                return None
            vtt_text = vtts[0].read_text(encoding="utf-8", errors="ignore")
            lrc = parse_vtt_to_lrc(vtt_text)
            lines = parse_lrc(lrc)
            if len(lines) >= 4:
                return lrc, "YouTube (Synced)", best_diff
    except Exception:
        pass
    return None


def _fetch_from_lyrics_ovh(title: str, artist: str, timeout: float = 6.0) -> tuple[str, str] | None:
    if not title or not artist:
        return None
    url = (
        "https://api.lyrics.ovh/v1/"
        + urllib.parse.quote(artist, safe="")
        + "/"
        + urllib.parse.quote(title, safe="")
    )
    try:
        data = _http_get_json(url, timeout=timeout)
        if isinstance(data, dict) and data.get("lyrics"):
            raw = str(data["lyrics"]).strip()
            if raw:
                return raw, "Lyrics.ovh"
    except Exception:
        pass
    return None


def fetch_online_lyrics(
    media_path: str,
    title: str,
    artist: str = "",
    album: str = "",
    duration: float = 0.0,
    save_sidecar: bool = False,
    force_refresh: bool = False,
    preferred_source: str = "auto",  # "auto" or "youtube"
) -> LyricsResult | None:
    """Fetch synced lyrics from LRCLIB, YouTube timed captions (exact duration match), or Lyrics.ovh."""
    if not force_refresh and preferred_source == "auto" and media_path in _SESSION_MISSES:
        return None

    clean_t, clean_a, clean_alb = clean_track_metadata(title, artist, album, media_path)
    if not clean_t:
        return None

    chosen_raw = ""
    chosen_source = ""

    if preferred_source == "youtube":
        yt = _fetch_from_youtube_captions(title or clean_t, clean_a, duration)
        if yt:
            chosen_raw, chosen_source, _ = yt
    else:
        lrc_res = _fetch_from_lrclib(clean_t, clean_a, clean_alb, duration)
        if lrc_res is not None:
            raw_l, src_l, diff_l = lrc_res
            # If LRCLIB is synced AND duration closely matches local song (<= 5s), trust LRCLIB!
            if "Synced" in src_l and diff_l <= 5.0:
                chosen_raw, chosen_source = raw_l, src_l
            else:
                # Local file is likely a YouTube cut/intro with different timing -> check YouTube timed captions!
                yt = _fetch_from_youtube_captions(title or clean_t, clean_a, duration)
                if yt and (yt[2] + 2.0 < diff_l or "Synced" not in src_l):
                    chosen_raw, chosen_source = yt[0], yt[1]
                else:
                    chosen_raw, chosen_source = raw_l, src_l
        else:
            # No LRCLIB result -> try YouTube timed lyrics, then Lyrics.ovh
            yt = _fetch_from_youtube_captions(title or clean_t, clean_a, duration)
            if yt:
                chosen_raw, chosen_source = yt[0], yt[1]
            else:
                ovh = _fetch_from_lyrics_ovh(clean_t, clean_a)
                if ovh:
                    chosen_raw, chosen_source = ovh

    if not chosen_raw:
        _SESSION_MISSES.add(media_path)
        return None

    lines = parse_lrc(chosen_raw)
    if not lines:
        _SESSION_MISSES.add(media_path)
        return None

    save_lyrics_cache(media_path, chosen_raw, chosen_source, offset_seconds=0.0)
    if save_sidecar:
        try:
            save_lyrics_sidecar(media_path, chosen_raw)
        except Exception:
            pass

    return LyricsResult(
        raw_text=chosen_raw,
        lines=lines,
        source=chosen_source,
        synced=_is_synced(lines),
        offset_seconds=0.0,
    )


def auto_find_lyrics_async(
    media_path: str,
    title: str,
    artist: str,
    album: str,
    duration: float,
    on_result: Callable[[str, LyricsResult | None], None],
    allow_online: bool = True,
    save_sidecar: bool = False,
    force_refresh: bool = False,
    preferred_source: str = "auto",
) -> threading.Thread:
    """Resolve local lyrics first, then automatically fetch synced online/YouTube lyrics in background."""

    def worker() -> None:
        if not force_refresh and preferred_source == "auto":
            local = load_local_lyrics(media_path, title=title)
            if local is not None:
                on_result(media_path, local)
                return
        if not allow_online:
            on_result(media_path, None)
            return
        res = fetch_online_lyrics(
            media_path=media_path,
            title=title,
            artist=artist,
            album=album,
            duration=duration,
            save_sidecar=save_sidecar,
            force_refresh=force_refresh,
            preferred_source=preferred_source,
        )
        on_result(media_path, res)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


def active_lyric_index(
    lines: list[LyricLine],
    position_seconds: float,
    offset_seconds: float = 0.0,
) -> int:
    """Find the currently active synced lyric line index with optional per-track sync offset."""
    if not lines or lines[0].timestamp is None:
        return -1
    eff_pos = position_seconds + offset_seconds
    active = -1
    for i, line in enumerate(lines):
        if line.timestamp is not None and line.timestamp <= eff_pos + 0.15:
            active = i
        else:
            break
    return active
