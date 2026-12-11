"""Multi-service media importer with 2-step Preview & User Confirmation (YouTube, Spotify, SoundCloud, Deezer, Apple Music, 1000+ sites)."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SPOTIFY_URL_RE = re.compile(
    r"https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist)/([A-Za-z0-9]+)"
)
DEEZER_URL_RE = re.compile(
    r"https?://(?:www\.)?deezer\.com/(?:[a-z]{2}/)?(track|album|playlist)/(\d+)"
)
APPLE_MUSIC_RE = re.compile(r"https?://music\.apple\.com/")


@dataclass
class TrackCandidate:
    title: str
    uploader: str = ""
    duration: float = 0.0
    url: str = ""


@dataclass
class TrackSpec:
    title: str
    artist: str = ""
    album: str = ""
    expected_duration: float = 0.0
    url: str | None = None
    candidates: list[TrackCandidate] = field(default_factory=list)
    selected_candidate_idx: int = 0
    selected: bool = True

    @property
    def active_candidate(self) -> TrackCandidate | None:
        if self.candidates and 0 <= self.selected_candidate_idx < len(self.candidates):
            return self.candidates[self.selected_candidate_idx]
        return None

    @property
    def resolved_url(self) -> str | None:
        c = self.active_candidate
        if c and c.url:
            return c.url
        return self.url


@dataclass
class ImportPlan:
    source_name: str
    collection_title: str = ""
    is_direct_ytdlp: bool = False
    direct_url: str = ""
    tracks: list[TrackSpec] = field(default_factory=list)


@dataclass
class ImportResult:
    downloaded_paths: list[str]
    playlist_name: str
    errors: list[str]
    cancelled: bool = False


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip())
    return cleaned[:90].strip(" ._") or "Trad Downloads"


def detect_service(query_or_url: str) -> str:
    u = query_or_url.strip().lower()
    if "open.spotify.com" in u:
        return "Spotify"
    if "music.youtube.com" in u:
        return "YouTube Music"
    if "youtube.com" in u or "youtu.be" in u:
        return "YouTube"
    if "soundcloud.com" in u:
        return "SoundCloud"
    if "deezer.com" in u:
        return "Deezer"
    if "music.apple.com" in u:
        return "Apple Music"
    if "bandcamp.com" in u:
        return "Bandcamp"
    if "vimeo.com" in u:
        return "Vimeo"
    if "audiomack.com" in u:
        return "Audiomack"
    if u.startswith("http://") or u.startswith("https://"):
        return "Web Media"
    return "Search"


def _http_get_text(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _resolve_spotify(url: str) -> ImportPlan:
    m = SPOTIFY_URL_RE.search(url)
    if not m:
        raise ValueError("Invalid Spotify URL.")
    kind, sp_id = m.group(1), m.group(2)
    embed_url = f"https://open.spotify.com/embed/{kind}/{sp_id}"
    page = _http_get_text(embed_url)

    tracks: list[TrackSpec] = []
    collection_title = ""

    nd = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if nd:
        try:
            data = json.loads(nd.group(1))
            entity = (
                data.get("props", {})
                .get("pageProps", {})
                .get("state", {})
                .get("data", {})
                .get("entity", {})
            )
            collection_title = str(entity.get("name") or entity.get("title") or "").strip()

            if kind == "track":
                artists = ", ".join(
                    a.get("name", "") for a in (entity.get("artists") or []) if isinstance(a, dict)
                )
                if not artists:
                    artists = str(entity.get("subtitle") or "").replace("\xa0", " ").strip()
                dur_ms = float(entity.get("duration") or 0)
                tracks.append(
                    TrackSpec(title=collection_title, artist=artists, expected_duration=dur_ms / 1000.0)
                )
                collection_title = ""
            else:
                for item in entity.get("trackList") or []:
                    if not isinstance(item, dict):
                        continue
                    t_title = str(item.get("title") or item.get("name") or "").strip()
                    t_artist = str(item.get("subtitle") or "").replace("\xa0", " ").strip()
                    dur_ms = float(item.get("duration") or 0)
                    if t_title:
                        tracks.append(
                            TrackSpec(
                                title=t_title,
                                artist=t_artist,
                                album=collection_title,
                                expected_duration=dur_ms / 1000.0,
                            )
                        )
        except Exception:
            pass

    if not tracks:
        try:
            oe = json.loads(
                _http_get_text("https://open.spotify.com/oembed?url=" + urllib.parse.quote(url, safe=""))
            )
            title = str(oe.get("title", "")).strip()
            if title:
                tracks.append(TrackSpec(title=title))
        except Exception:
            pass

    if not tracks:
        raise RuntimeError(
            "Could not extract tracks from that Spotify link. Make sure the playlist/album is public."
        )

    return ImportPlan(
        source_name="Spotify",
        collection_title=collection_title if kind in ("playlist", "album") else "",
        is_direct_ytdlp=False,
        tracks=tracks,
    )


def _resolve_deezer(url: str) -> ImportPlan:
    m = DEEZER_URL_RE.search(url)
    if not m:
        raise ValueError("Invalid Deezer URL.")
    kind, dz_id = m.group(1), m.group(2)
    data = json.loads(_http_get_text(f"https://api.deezer.com/{kind}/{dz_id}"))
    if "error" in data:
        raise RuntimeError(f"Deezer API error: {data['error'].get('message', 'Unknown error')}")

    tracks: list[TrackSpec] = []
    collection = ""
    if kind == "track":
        tracks.append(
            TrackSpec(
                title=str(data.get("title", "")),
                artist=str((data.get("artist") or {}).get("name", "")),
                album=str((data.get("album") or {}).get("title", "")),
                expected_duration=float(data.get("duration") or 0),
            )
        )
    else:
        collection = str(data.get("title", "")).strip()
        for item in (data.get("tracks") or {}).get("data") or []:
            tracks.append(
                TrackSpec(
                    title=str(item.get("title", "")),
                    artist=str((item.get("artist") or {}).get("name", "")),
                    album=collection,
                    expected_duration=float(item.get("duration") or 0),
                )
            )
    if not tracks:
        raise RuntimeError("No tracks found in Deezer link.")
    return ImportPlan(source_name="Deezer", collection_title=collection, tracks=tracks)


def _resolve_apple_music(url: str) -> ImportPlan:
    page = _http_get_text(url)
    tracks: list[TrackSpec] = []
    collection = ""

    for ld_match in re.finditer(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            obj = json.loads(ld_match.group(1))
            if isinstance(obj, dict):
                if obj.get("@type") in ("MusicAlbum", "MusicPlaylist"):
                    collection = html.unescape(str(obj.get("name", "")).strip())
                    by_artist = ""
                    ba = obj.get("byArtist")
                    if isinstance(ba, dict):
                        by_artist = str(ba.get("name", ""))
                    elif isinstance(ba, list) and ba and isinstance(ba[0], dict):
                        by_artist = str(ba[0].get("name", ""))
                    for tr in obj.get("track") or []:
                        if isinstance(tr, dict) and tr.get("name"):
                            tr_art = by_artist
                            if isinstance(tr.get("byArtist"), dict):
                                tr_art = str(tr["byArtist"].get("name", by_artist))
                            tracks.append(
                                TrackSpec(
                                    title=html.unescape(str(tr["name"])),
                                    artist=html.unescape(tr_art),
                                    album=collection,
                                )
                            )
                elif obj.get("@type") == "MusicRecording" and obj.get("name"):
                    art = ""
                    if isinstance(obj.get("byArtist"), dict):
                        art = str(obj["byArtist"].get("name", ""))
                    tracks.append(TrackSpec(title=html.unescape(str(obj["name"])), artist=html.unescape(art)))
        except Exception:
            continue

    if not tracks:
        og = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', page)
        if og:
            raw = html.unescape(og.group(1))
            raw = re.sub(r"\s+on Apple Music$", "", raw, flags=re.I)
            tracks.append(TrackSpec(title=raw))

    if not tracks:
        raise RuntimeError("Could not read track list from that Apple Music page.")
    return ImportPlan(source_name="Apple Music", collection_title=collection, tracks=tracks)


def build_import_plan(query_or_url: str) -> ImportPlan:
    raw = query_or_url.strip()
    if not raw:
        raise ValueError("Enter a YouTube, Spotify, SoundCloud, Deezer, Apple Music URL, or song search.")

    if SPOTIFY_URL_RE.search(raw):
        return _resolve_spotify(raw)
    if DEEZER_URL_RE.search(raw):
        return _resolve_deezer(raw)
    if APPLE_MUSIC_RE.search(raw):
        return _resolve_apple_music(raw)

    service = detect_service(raw)
    if raw.startswith("http://") or raw.startswith("https://"):
        return ImportPlan(source_name=service, is_direct_ytdlp=True, direct_url=raw)

    return ImportPlan(
        source_name="Search",
        is_direct_ytdlp=False,
        tracks=[TrackSpec(title=raw)],
    )


def search_youtube_candidates(
    query: str,
    expected_duration: float = 0.0,
    limit: int = 3,
    timeout: float = 14.0,
) -> list[TrackCandidate]:
    """Query yt-dlp flat search for top candidate matches so the user can inspect & confirm before download."""
    if shutil.which("yt-dlp") is None or not query.strip():
        return []
    try:
        proc = subprocess.run(
            [
                "yt-dlp",
                "--dump-json",
                "--flat-playlist",
                "--no-warnings",
                f"ytsearch{limit}:{query.strip()}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        cands: list[tuple[float, TrackCandidate]] = []
        for idx, line in enumerate(proc.stdout.splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                vid_url = obj.get("url") or obj.get("webpage_url") or ""
                if vid_url and not str(vid_url).startswith("http"):
                    vid_url = f"https://www.youtube.com/watch?v={vid_url}"
                if not vid_url:
                    continue
                dur = float(obj.get("duration") or 0.0)
                cand = TrackCandidate(
                    title=str(obj.get("title") or query),
                    uploader=str(obj.get("channel") or obj.get("uploader") or ""),
                    duration=dur,
                    url=str(vid_url),
                )
                # Prefer candidates matching expected duration closely (if known), else original search rank
                score = float(idx) * 4.0
                if expected_duration > 10 and dur > 10:
                    score += abs(dur - expected_duration)
                cands.append((score, cand))
            except Exception:
                continue
        cands.sort(key=lambda x: x[0])
        return [c for _, c in cands]
    except Exception:
        return []


def inspect_direct_ytdlp_url(url: str, timeout: float = 25.0) -> tuple[str, list[TrackSpec]]:
    """Inspect a YouTube/SoundCloud/Bandcamp playlist or single video via yt-dlp --flat-playlist without downloading."""
    proc = subprocess.run(
        [
            "yt-dlp",
            "--dump-json",
            "--flat-playlist",
            "--no-warnings",
            url,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    tracks: list[TrackSpec] = []
    playlist_title = ""
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if not playlist_title and obj.get("playlist_title"):
                playlist_title = str(obj["playlist_title"]).strip()
            item_url = obj.get("webpage_url") or obj.get("url") or url
            if item_url and not str(item_url).startswith("http"):
                if "youtube" in url.lower() or "youtu.be" in url.lower():
                    item_url = f"https://www.youtube.com/watch?v={item_url}"
            title = str(obj.get("title") or "Untitled").strip()
            uploader = str(obj.get("channel") or obj.get("uploader") or obj.get("artist") or "").strip()
            dur = float(obj.get("duration") or 0.0)
            cand = TrackCandidate(title=title, uploader=uploader, duration=dur, url=str(item_url))
            tracks.append(
                TrackSpec(
                    title=title,
                    artist=uploader,
                    album=playlist_title,
                    expected_duration=dur,
                    url=str(item_url),
                    candidates=[cand],
                    selected=True,
                )
            )
        except Exception:
            continue
    return playlist_title, tracks


class MediaDownloader:
    """2-Step Preview-then-Download engine powered by yt-dlp + FFmpeg."""

    def __init__(self):
        self._cancel_event = threading.Event()
        self._active_proc: subprocess.Popen | None = None

    @staticmethod
    def is_available() -> bool:
        return shutil.which("yt-dlp") is not None

    def cancel(self) -> None:
        self._cancel_event.set()
        proc = self._active_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    def preview_import(
        self,
        query_or_url: str,
        on_progress: Callable[[float, str], None],
    ) -> ImportPlan:
        """Step 1: Resolve all songs and match candidates WITHOUT downloading anything yet."""
        self._cancel_event.clear()
        if not self.is_available():
            raise RuntimeError("yt-dlp is not installed on this system.")

        on_progress(0.08, f"Reading {detect_service(query_or_url)} metadata…")
        plan = build_import_plan(query_or_url)

        if plan.is_direct_ytdlp:
            on_progress(0.35, f"Fetching track list from {plan.source_name}…")
            pl_title, tracks = inspect_direct_ytdlp_url(plan.direct_url)
            if not tracks:
                raise RuntimeError(f"Could not read any playable items from {plan.source_name} URL.")
            plan.collection_title = pl_title if len(tracks) > 1 else ""
            plan.tracks = tracks
            on_progress(1.0, f"Loaded {len(tracks)} item(s) — please review & confirm.")
            return plan

        # Spotify / Deezer / Apple Music / Search -> match top 3 YouTube candidates per track in parallel!
        total = len(plan.tracks)
        done_count = 0

        def match_one(idx: int, tr: TrackSpec) -> tuple[int, list[TrackCandidate]]:
            q = f"{tr.artist} - {tr.title}".strip(" -") if tr.artist else tr.title
            cands = search_youtube_candidates(f"{q} official audio", expected_duration=tr.expected_duration, limit=3)
            if not cands:
                cands = search_youtube_candidates(q, expected_duration=tr.expected_duration, limit=3)
            return idx, cands

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(match_one, i, tr) for i, tr in enumerate(plan.tracks)]
            for fut in as_completed(futs):
                if self._cancel_event.is_set():
                    break
                idx, cands = fut.result()
                plan.tracks[idx].candidates = cands
                if cands:
                    plan.tracks[idx].url = cands[0].url
                else:
                    plan.tracks[idx].selected = False
                done_count += 1
                on_progress(
                    0.15 + 0.85 * (done_count / max(1, total)),
                    f"Matching tracks ({done_count}/{total})…",
                )

        on_progress(1.0, f"Found {total} track(s) — verify matches below before downloading.")
        return plan

    def download_confirmed(
        self,
        tracks: list[TrackSpec],
        playlist_name: str,
        mode: str,  # "audio" or "video"
        audio_format: str,  # "mp3", "flac", "m4a", "opus"
        video_quality: str,  # "best", "1080", "720"
        dest_dir: Path,
        on_progress: Callable[[float, str], None],
        on_log: Callable[[str], None],
    ) -> ImportResult:
        """Step 2: Download ONLY the exact user-confirmed track URLs."""
        self._cancel_event.clear()
        confirmed = [t for t in tracks if t.selected and t.resolved_url]
        if not confirmed:
            return ImportResult([], playlist_name, ["No confirmed tracks selected."])

        target_root = dest_dir / sanitize_filename(playlist_name) if playlist_name.strip() else dest_dir
        target_root.mkdir(parents=True, exist_ok=True)

        downloaded: list[str] = []
        errors: list[str] = []
        total = len(confirmed)

        for idx, tr in enumerate(confirmed, 1):
            if self._cancel_event.is_set():
                return ImportResult(downloaded, playlist_name, errors, cancelled=True)
            url = tr.resolved_url
            assert url is not None
            label = f"{tr.artist} - {tr.title}".strip(" -") if tr.artist else tr.title
            base_frac = (idx - 1) / max(1, total)
            on_progress(base_frac, f"Downloading ({idx}/{total}): {label}")
            on_log(f"[{idx}/{total}] Downloading confirmed match: {label}")

            def sub_prog(f: float, msg: str, b=base_frac, t=total) -> None:
                on_progress(min(0.99, b + (f / max(1, t))), msg)

            files, errs = self._run_ytdlp_url(
                url=url,
                mode=mode,
                audio_format=audio_format,
                video_quality=video_quality,
                out_dir=target_root,
                on_progress=sub_prog,
                on_log=on_log,
            )
            downloaded.extend(files)
            errors.extend(errs)

        if self._cancel_event.is_set():
            return ImportResult(downloaded, playlist_name, errors, cancelled=True)

        on_progress(1.0, f"Done — downloaded {len(downloaded)} confirmed item(s).")
        return ImportResult(downloaded, playlist_name, errors, cancelled=False)

    def _run_ytdlp_url(
        self,
        url: str,
        mode: str,
        audio_format: str,
        video_quality: str,
        out_dir: Path,
        on_progress: Callable[[float, str], None],
        on_log: Callable[[str], None],
    ) -> tuple[list[str], list[str]]:
        out_template = str(out_dir / "%(title).120s.%(ext)s")
        cmd = [
            "yt-dlp",
            "--no-playlist",
            "--newline",
            "--no-warnings",
            "--ignore-errors",
            "--add-metadata",
            "--embed-thumbnail",
            "--print", "after_move:TRAD_FILE:%(filepath)s",
            "-o", out_template,
        ]
        if mode == "audio":
            fmt = audio_format if audio_format in ("mp3", "flac", "m4a", "opus") else "mp3"
            cmd.extend(["-x", "--audio-format", fmt, "--audio-quality", "0"])
        else:
            if video_quality == "720":
                fspec = "bestvideo[height<=720]+bestaudio/best[height<=720]/best"
            elif video_quality == "1080":
                fspec = "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
            else:
                fspec = "bestvideo+bestaudio/best"
            cmd.extend(["-f", fspec, "--merge-output-format", "mp4"])
        cmd.append(url)

        files: list[str] = []
        errors: list[str] = []
        pct_re = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self._active_proc = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                if self._cancel_event.is_set():
                    proc.terminate()
                    break
                s = line.strip()
                if not s:
                    continue
                if s.startswith("TRAD_FILE:"):
                    fp = s[len("TRAD_FILE:"):].strip()
                    if fp and Path(fp).exists():
                        files.append(fp)
                        on_log(f"Saved: {Path(fp).name}")
                elif s.startswith("ERROR:"):
                    errors.append(s)
                    on_log(s)
                else:
                    pm = pct_re.search(s)
                    if pm:
                        on_progress(float(pm.group(1)) / 100.0, s[:78])
            proc.wait(timeout=15)
        except Exception as exc:
            errors.append(str(exc))
        finally:
            self._active_proc = None

        return files, errors
