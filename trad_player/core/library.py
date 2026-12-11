"""SQLite media library, recursive folder scanner, drag-and-drop ingestor, and Mutagen tag editor."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TCON, TDRC, TIT2, TPE1, TPE2, TRCK
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggvorbis import OggVorbis
from PIL import Image

from trad_player.core.constants import (
    AUDIO_EXTENSIONS,
    COVER_FILENAMES,
    COVERS_DIR,
    DB_PATH,
    THUMBS_DIR,
    VIDEO_EXTENSIONS,
)
from trad_player.core.settings import ensure_directories


@dataclass
class MediaItem:
    id: int
    path: str
    media_type: str  # "audio" or "video"
    title: str
    artist: str = "Unknown Artist"
    album: str = "Unknown Album"
    album_artist: str = ""
    genre: str = ""
    year: str = ""
    track_number: int = 0
    duration: float = 0.0
    bitrate: int = 0
    sample_rate: int = 0
    bit_depth: int = 0
    codec: str = ""
    video_width: int = 0
    video_height: int = 0
    fps: float = 0.0
    folder: str = ""
    cover_path: str = ""
    favorite: bool = False
    play_count: int = 0
    added_at: float = 0.0
    mtime: float = 0.0

    @property
    def hires_badge(self) -> str:
        parts = []
        if self.codec:
            parts.append(self.codec.upper())
        if self.media_type == "video":
            if self.video_height >= 2160:
                parts.append("4K UHD")
            elif self.video_height >= 1440:
                parts.append("1440p")
            elif self.video_height >= 1080:
                parts.append("1080p")
            elif self.video_height >= 720:
                parts.append("720p")
            elif self.video_height > 0:
                parts.append(f"{self.video_height}p")
            if self.fps > 0:
                parts.append(f"{self.fps:.0f}fps")
        else:
            if self.bit_depth >= 24 or self.sample_rate > 48000:
                parts.append("HI-RES")
            if self.bit_depth > 0:
                parts.append(f"{self.bit_depth}-bit")
            if self.sample_rate > 0:
                khz = self.sample_rate / 1000.0
                parts.append(f"{khz:.1f} kHz" if khz % 1 else f"{int(khz)} kHz")
            if self.bitrate > 0:
                parts.append(f"{self.bitrate // 1000} kbps")
        return " • ".join(parts) if parts else self.media_type.upper()

    @property
    def resolution_label(self) -> str:
        if self.video_height >= 2160:
            return "4K"
        if self.video_height >= 1080:
            return "1080p"
        if self.video_height >= 720:
            return "720p"
        if self.video_height > 0:
            return f"{self.video_height}p"
        return "VIDEO"


def format_duration(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"


def _hash_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()[:20]


def _extract_embedded_cover(audio, target_path: Path) -> str:
    """Extract embedded album art from Mutagen tags to a cached JPEG/PNG."""
    img_bytes: bytes | None = None
    try:
        # ID3 (MP3 / AIFF)
        if hasattr(audio, "tags") and audio.tags is not None:
            for key in list(audio.tags.keys()):
                if str(key).startswith("APIC"):
                    frame = audio.tags[key]
                    if hasattr(frame, "data") and frame.data:
                        img_bytes = bytes(frame.data)
                        break
            # MP4 / M4A
            if img_bytes is None and "covr" in audio.tags:
                covr = audio.tags["covr"]
                if covr:
                    img_bytes = bytes(covr[0])
        # FLAC
        if img_bytes is None and hasattr(audio, "pictures") and audio.pictures:
            img_bytes = bytes(audio.pictures[0].data)
    except Exception:
        img_bytes = None

    if not img_bytes:
        return ""

    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        from io import BytesIO

        with Image.open(BytesIO(img_bytes)) as im:
            im = im.convert("RGB")
            im.thumbnail((600, 600), Image.Resampling.LANCZOS)
            im.save(target_path, format="JPEG", quality=90)
        return str(target_path)
    except Exception:
        return ""


def _find_folder_cover(folder: Path) -> str:
    try:
        entries = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
        for name in COVER_FILENAMES:
            if name in entries:
                return str(entries[name])
    except Exception:
        pass
    return ""


def _generate_video_thumbnail(video_path: Path, duration: float) -> str:
    ensure_directories()
    thumb = THUMBS_DIR / f"vid_{_hash_key(str(video_path))}.jpg"
    if thumb.exists() and thumb.stat().st_size > 1000:
        return str(thumb)
    seek_t = max(1.0, min(15.0, duration * 0.2)) if duration > 2.0 else 0.2
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-ss", f"{seek_t:.2f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(thumb),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
        if thumb.exists() and thumb.stat().st_size > 500:
            return str(thumb)
    except Exception:
        pass
    return ""


def probe_media_file(file_path: Path) -> MediaItem | None:
    """Extract metadata for an audio or video file."""
    p = file_path.resolve()
    ext = p.suffix.lower()
    if ext in AUDIO_EXTENSIONS:
        return _probe_audio(p)
    if ext in VIDEO_EXTENSIONS:
        return _probe_video(p)
    return None


def _probe_audio(p: Path) -> MediaItem:
    ensure_directories()
    stat = p.stat()
    title = p.stem
    artist = "Unknown Artist"
    album = "Unknown Album"
    album_artist = ""
    genre = ""
    year = ""
    track_number = 0
    duration = 0.0
    bitrate = 0
    sample_rate = 0
    bit_depth = 0
    codec = p.suffix.lstrip(".").upper()
    cover_path = ""

    try:
        audio_easy = MutagenFile(str(p), easy=True)
        if audio_easy is not None:
            def first(tag: str, default: str = "") -> str:
                val = audio_easy.get(tag)
                if val and len(val) > 0:
                    return str(val[0]).strip()
                return default

            title = first("title", title) or title
            artist = first("artist", artist) or artist
            album = first("album", album) or album
            album_artist = first("albumartist", "")
            genre = first("genre", "")
            year = first("date", "")[:4]
            trk = first("tracknumber", "0").split("/")[0]
            try:
                track_number = int(trk)
            except ValueError:
                track_number = 0

        audio_raw = MutagenFile(str(p))
        if audio_raw is not None:
            info = getattr(audio_raw, "info", None)
            if info is not None:
                duration = float(getattr(info, "length", 0.0) or 0.0)
                bitrate = int(getattr(info, "bitrate", 0) or 0)
                sample_rate = int(getattr(info, "sample_rate", 0) or 0)
                bit_depth = int(getattr(info, "bits_per_sample", 0) or 0)
            cover_cache = COVERS_DIR / f"cov_{_hash_key(str(p))}.jpg"
            if cover_cache.exists():
                cover_path = str(cover_cache)
            else:
                cover_path = _extract_embedded_cover(audio_raw, cover_cache)
    except Exception:
        pass

    if not cover_path:
        cover_path = _find_folder_cover(p.parent)

    if duration <= 0.0:
        # Fallback to ffprobe
        duration, bitrate, sample_rate = _ffprobe_audio_fallback(p, duration, bitrate, sample_rate)

    return MediaItem(
        id=0,
        path=str(p),
        media_type="audio",
        title=title,
        artist=artist,
        album=album,
        album_artist=album_artist,
        genre=genre,
        year=year,
        track_number=track_number,
        duration=duration,
        bitrate=bitrate,
        sample_rate=sample_rate,
        bit_depth=bit_depth,
        codec=codec,
        folder=str(p.parent),
        cover_path=cover_path,
        added_at=time.time(),
        mtime=stat.st_mtime,
    )


def _ffprobe_audio_fallback(p: Path, duration: float, bitrate: int, sample_rate: int):
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(p),
            ],
            timeout=6,
        )
        data = json.loads(out.decode("utf-8", errors="ignore"))
        fmt = data.get("format", {})
        if duration <= 0 and fmt.get("duration"):
            duration = float(fmt["duration"])
        if bitrate <= 0 and fmt.get("bit_rate"):
            bitrate = int(fmt["bit_rate"])
        for st in data.get("streams", []):
            if st.get("codec_type") == "audio":
                if sample_rate <= 0 and st.get("sample_rate"):
                    sample_rate = int(st["sample_rate"])
                break
    except Exception:
        pass
    return duration, bitrate, sample_rate


def _probe_video(p: Path) -> MediaItem:
    stat = p.stat()
    title = p.stem
    duration = 0.0
    bitrate = 0
    sample_rate = 0
    codec = p.suffix.lstrip(".").upper()
    width = 0
    height = 0
    fps = 0.0

    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(p),
            ],
            timeout=8,
        )
        data = json.loads(out.decode("utf-8", errors="ignore"))
        fmt = data.get("format", {})
        if fmt.get("duration"):
            duration = float(fmt["duration"])
        if fmt.get("bit_rate"):
            bitrate = int(fmt["bit_rate"])
        tags = fmt.get("tags", {}) or {}
        if tags.get("title"):
            title = str(tags["title"]).strip() or title
        for st in data.get("streams", []):
            if st.get("codec_type") == "video" and width == 0:
                width = int(st.get("width", 0) or 0)
                height = int(st.get("height", 0) or 0)
                if st.get("codec_name"):
                    codec = str(st["codec_name"]).upper()
                fr = st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"
                if "/" in str(fr):
                    num, den = str(fr).split("/", 1)
                    try:
                        if float(den) > 0:
                            fps = float(num) / float(den)
                    except ValueError:
                        pass
            elif st.get("codec_type") == "audio" and sample_rate == 0:
                if st.get("sample_rate"):
                    sample_rate = int(st["sample_rate"])
    except Exception:
        pass

    thumb = _generate_video_thumbnail(p, duration)
    return MediaItem(
        id=0,
        path=str(p),
        media_type="video",
        title=title,
        artist=p.parent.name,
        album="Videos",
        duration=duration,
        bitrate=bitrate,
        sample_rate=sample_rate,
        codec=codec,
        video_width=width,
        video_height=height,
        fps=fps,
        folder=str(p.parent),
        cover_path=thumb,
        added_at=time.time(),
        mtime=stat.st_mtime,
    )


class MediaLibrary:
    """SQLite-backed Music & Video library with background folder scanning and playlist support."""

    def __init__(self, db_path: Path = DB_PATH):
        ensure_directories()
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS media_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT UNIQUE NOT NULL,
                    media_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT 'Unknown Artist',
                    album TEXT DEFAULT 'Unknown Album',
                    album_artist TEXT DEFAULT '',
                    genre TEXT DEFAULT '',
                    year TEXT DEFAULT '',
                    track_number INTEGER DEFAULT 0,
                    duration REAL DEFAULT 0.0,
                    bitrate INTEGER DEFAULT 0,
                    sample_rate INTEGER DEFAULT 0,
                    bit_depth INTEGER DEFAULT 0,
                    codec TEXT DEFAULT '',
                    video_width INTEGER DEFAULT 0,
                    video_height INTEGER DEFAULT 0,
                    fps REAL DEFAULT 0.0,
                    folder TEXT DEFAULT '',
                    cover_path TEXT DEFAULT '',
                    favorite INTEGER DEFAULT 0,
                    play_count INTEGER DEFAULT 0,
                    added_at REAL DEFAULT 0.0,
                    mtime REAL DEFAULT 0.0
                );
                CREATE INDEX IF NOT EXISTS idx_media_type ON media_items(media_type);
                CREATE INDEX IF NOT EXISTS idx_media_folder ON media_items(folder);

                CREATE TABLE IF NOT EXISTS playlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    media_type TEXT DEFAULT 'mixed',
                    created_at REAL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS playlist_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    playlist_id INTEGER NOT NULL,
                    media_id INTEGER NOT NULL,
                    position INTEGER DEFAULT 0,
                    FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
                    FOREIGN KEY (media_id) REFERENCES media_items(id) ON DELETE CASCADE
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> MediaItem:
        return MediaItem(
            id=row["id"],
            path=row["path"],
            media_type=row["media_type"],
            title=row["title"],
            artist=row["artist"],
            album=row["album"],
            album_artist=row["album_artist"],
            genre=row["genre"],
            year=row["year"],
            track_number=row["track_number"],
            duration=row["duration"],
            bitrate=row["bitrate"],
            sample_rate=row["sample_rate"],
            bit_depth=row["bit_depth"],
            codec=row["codec"],
            video_width=row["video_width"],
            video_height=row["video_height"],
            fps=row["fps"],
            folder=row["folder"],
            cover_path=row["cover_path"],
            favorite=bool(row["favorite"]),
            play_count=row["play_count"],
            added_at=row["added_at"],
            mtime=row["mtime"],
        )

    def upsert_item(self, item: MediaItem) -> MediaItem:
        with self._lock:
            cur = self._conn.execute(
                "SELECT id, favorite, play_count, added_at FROM media_items WHERE path = ?",
                (item.path,),
            )
            existing = cur.fetchone()
            if existing:
                item.id = existing["id"]
                item.favorite = bool(existing["favorite"])
                item.play_count = existing["play_count"]
                item.added_at = existing["added_at"]
                self._conn.execute(
                    """
                    UPDATE media_items SET
                        media_type=?, title=?, artist=?, album=?, album_artist=?,
                        genre=?, year=?, track_number=?, duration=?, bitrate=?,
                        sample_rate=?, bit_depth=?, codec=?, video_width=?, video_height=?,
                        fps=?, folder=?, cover_path=?, mtime=?
                    WHERE id=?
                    """,
                    (
                        item.media_type, item.title, item.artist, item.album,
                        item.album_artist, item.genre, item.year, item.track_number,
                        item.duration, item.bitrate, item.sample_rate, item.bit_depth,
                        item.codec, item.video_width, item.video_height, item.fps,
                        item.folder, item.cover_path, item.mtime, item.id,
                    ),
                )
            else:
                cur = self._conn.execute(
                    """
                    INSERT INTO media_items (
                        path, media_type, title, artist, album, album_artist,
                        genre, year, track_number, duration, bitrate, sample_rate,
                        bit_depth, codec, video_width, video_height, fps,
                        folder, cover_path, favorite, play_count, added_at, mtime
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.path, item.media_type, item.title, item.artist,
                        item.album, item.album_artist, item.genre, item.year,
                        item.track_number, item.duration, item.bitrate,
                        item.sample_rate, item.bit_depth, item.codec,
                        item.video_width, item.video_height, item.fps,
                        item.folder, item.cover_path, int(item.favorite),
                        item.play_count, item.added_at, item.mtime,
                    ),
                )
                item.id = int(cur.lastrowid)
            self._conn.commit()
            return item

    def ingest_paths(
        self,
        paths: list[str | Path],
        progress_cb: Callable[[int, int, str], None] | None = None,
    ) -> tuple[list[MediaItem], list[MediaItem]]:
        """Scan any combination of files and directories; returns (audio_items, video_items)."""
        candidates: list[Path] = []
        for raw in paths:
            p = Path(raw).expanduser()
            if not p.exists():
                continue
            if p.is_file():
                ext = p.suffix.lower()
                if ext in AUDIO_EXTENSIONS or ext in VIDEO_EXTENSIONS:
                    candidates.append(p)
            elif p.is_dir():
                for root, dirs, files in os.walk(p):
                    dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                    for fname in sorted(files):
                        if fname.startswith("."):
                            continue
                        fp = Path(root) / fname
                        ext = fp.suffix.lower()
                        if ext in AUDIO_EXTENSIONS or ext in VIDEO_EXTENSIONS:
                            candidates.append(fp)

        total = len(candidates)
        audio_items: list[MediaItem] = []
        video_items: list[MediaItem] = []

        for idx, fp in enumerate(candidates, 1):
            if progress_cb:
                progress_cb(idx, total, fp.name)
            try:
                mtime = fp.stat().st_mtime
                existing = self.get_by_path(str(fp.resolve()))
                if existing and abs(existing.mtime - mtime) < 0.01:
                    item = existing
                else:
                    probed = probe_media_file(fp)
                    if probed is None:
                        continue
                    item = self.upsert_item(probed)
                if item.media_type == "audio":
                    audio_items.append(item)
                else:
                    video_items.append(item)
            except Exception:
                continue

        return audio_items, video_items

    def scan_folders_async(
        self,
        paths: list[str | Path],
        progress_cb: Callable[[int, int, str], None] | None = None,
        done_cb: Callable[[list[MediaItem], list[MediaItem]], None] | None = None,
    ) -> threading.Thread:
        def worker() -> None:
            audios, videos = self.ingest_paths(paths, progress_cb=progress_cb)
            if done_cb:
                done_cb(audios, videos)

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        return t

    def get_by_path(self, path: str) -> MediaItem | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM media_items WHERE path = ?", (path,)
            ).fetchone()
            return self._row_to_item(row) if row else None

    def get_by_id(self, media_id: int) -> MediaItem | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (media_id,)
            ).fetchone()
            return self._row_to_item(row) if row else None

    def list_items(
        self,
        media_type: str,
        search: str = "",
        sort_by: str = "title",
        favorites_only: bool = False,
        folder: str | None = None,
        album: str | None = None,
        artist: str | None = None,
        genre: str | None = None,
    ) -> list[MediaItem]:
        clauses = ["media_type = ?"]
        params: list = [media_type]
        if favorites_only:
            clauses.append("favorite = 1")
        if folder:
            clauses.append("folder = ?")
            params.append(folder)
        if album:
            clauses.append("album = ?")
            params.append(album)
        if artist:
            clauses.append("artist = ?")
            params.append(artist)
        if genre:
            clauses.append("genre = ?")
            params.append(genre)
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(title LIKE ? OR artist LIKE ? OR album LIKE ? OR genre LIKE ? OR folder LIKE ?)")
            params.extend([like, like, like, like, like])

        sort_map = {
            "title": "LOWER(title) ASC",
            "artist": "LOWER(artist) ASC, LOWER(album) ASC, track_number ASC",
            "album": "LOWER(album) ASC, track_number ASC, LOWER(title) ASC",
            "duration": "duration DESC",
            "recent": "added_at DESC",
            "plays": "play_count DESC, LOWER(title) ASC",
            "year": "year DESC, LOWER(album) ASC",
        }
        order = sort_map.get(sort_by, "LOWER(title) ASC")
        sql = f"SELECT * FROM media_items WHERE {' AND '.join(clauses)} ORDER BY {order}"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_item(r) for r in rows]

    def list_groups(self, media_type: str, field: str) -> list[dict]:
        """Group music/videos by album, artist, genre, or folder with counts and cover art."""
        if field not in ("album", "artist", "genre", "folder"):
            return []
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT {field} AS grp_name,
                       COUNT(*) AS cnt,
                       SUM(duration) AS total_dur,
                       MAX(cover_path) AS cover,
                       MIN(artist) AS sub_artist
                FROM media_items
                WHERE media_type = ? AND COALESCE({field}, '') != ''
                GROUP BY {field}
                ORDER BY LOWER({field}) ASC
                """,
                (media_type,),
            ).fetchall()
            return [
                {
                    "name": r["grp_name"],
                    "count": r["cnt"],
                    "duration": r["total_dur"] or 0.0,
                    "cover_path": r["cover"] or "",
                    "subtitle": r["sub_artist"] or "",
                }
                for r in rows
            ]

    def toggle_favorite(self, media_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT favorite FROM media_items WHERE id = ?", (media_id,)
            ).fetchone()
            if not row:
                return False
            new_val = 0 if row["favorite"] else 1
            self._conn.execute(
                "UPDATE media_items SET favorite = ? WHERE id = ?", (new_val, media_id)
            )
            self._conn.commit()
            return bool(new_val)

    def increment_play_count(self, media_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE media_items SET play_count = play_count + 1 WHERE id = ?",
                (media_id,),
            )
            self._conn.commit()

    def remove_missing_files(self) -> int:
        removed = 0
        with self._lock:
            rows = self._conn.execute("SELECT id, path FROM media_items").fetchall()
            for r in rows:
                if not Path(r["path"]).exists():
                    self._conn.execute("DELETE FROM media_items WHERE id = ?", (r["id"],))
                    removed += 1
            if removed:
                self._conn.commit()
        return removed

    def get_counts(self) -> tuple[int, int]:
        with self._lock:
            a = self._conn.execute(
                "SELECT COUNT(*) FROM media_items WHERE media_type='audio'"
            ).fetchone()[0]
            v = self._conn.execute(
                "SELECT COUNT(*) FROM media_items WHERE media_type='video'"
            ).fetchone()[0]
            return int(a), int(v)

    # ------------------------------------------------------------------
    # Playlists & M3U Import/Export
    # ------------------------------------------------------------------
    def create_playlist(self, name: str, media_type: str = "mixed") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO playlists (name, media_type, created_at) VALUES (?, ?, ?)",
                (name.strip(), media_type, time.time()),
            )
            self._conn.commit()
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = self._conn.execute(
                "SELECT id FROM playlists WHERE name = ?", (name.strip(),)
            ).fetchone()
            return int(row["id"])

    def list_playlists(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT p.id, p.name, p.media_type, COUNT(pi.id) AS cnt
                FROM playlists p
                LEFT JOIN playlist_items pi ON p.id = pi.playlist_id
                GROUP BY p.id
                ORDER BY LOWER(p.name) ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def add_to_playlist(self, playlist_id: int, media_id: int) -> None:
        with self._lock:
            pos = self._conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM playlist_items WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchone()[0]
            self._conn.execute(
                "INSERT INTO playlist_items (playlist_id, media_id, position) VALUES (?, ?, ?)",
                (playlist_id, media_id, pos),
            )
            self._conn.commit()

    def get_playlist_items(self, playlist_id: int) -> list[MediaItem]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT m.* FROM media_items m
                JOIN playlist_items pi ON pi.media_id = m.id
                WHERE pi.playlist_id = ?
                ORDER BY pi.position ASC
                """,
                (playlist_id,),
            ).fetchall()
            return [self._row_to_item(r) for r in rows]

    def delete_playlist(self, playlist_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM playlist_items WHERE playlist_id = ?", (playlist_id,))
            self._conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
            self._conn.commit()

    def export_m3u(self, playlist_id: int, out_path: Path) -> int:
        items = self.get_playlist_items(playlist_id)
        lines = ["#EXTM3U"]
        for it in items:
            lines.append(f"#EXTINF:{int(it.duration)},{it.artist} - {it.title}")
            lines.append(it.path)
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return len(items)

    def import_m3u(self, m3u_path: Path, playlist_name: str | None = None) -> int:
        name = playlist_name or m3u_path.stem
        pid = self.create_playlist(name)
        count = 0
        base = m3u_path.parent
        for line in m3u_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            p = Path(line)
            if not p.is_absolute():
                p = (base / p).resolve()
            if p.exists():
                audios, videos = self.ingest_paths([p])
                for it in audios + videos:
                    self.add_to_playlist(pid, it.id)
                    count += 1
        return count

    # ------------------------------------------------------------------
    # Stellio Premium Built-in Tag & Cover Art Editor
    # ------------------------------------------------------------------
    def update_tags(
        self,
        item: MediaItem,
        title: str,
        artist: str,
        album: str,
        album_artist: str = "",
        genre: str = "",
        year: str = "",
        track_number: int = 0,
        new_cover_image: str | None = None,
    ) -> MediaItem:
        """Write updated tags & cover art to the file (via Mutagen) and update SQLite."""
        p = Path(item.path)
        cover_path = item.cover_path

        if new_cover_image and Path(new_cover_image).exists():
            ensure_directories()
            cached = COVERS_DIR / f"cov_{_hash_key(str(p))}_custom.jpg"
            with Image.open(new_cover_image) as im:
                im = im.convert("RGB")
                im.thumbnail((600, 600), Image.Resampling.LANCZOS)
                im.save(cached, format="JPEG", quality=92)
            cover_path = str(cached)

        if item.media_type == "audio" and p.exists():
            self._write_audio_tags(
                p, title, artist, album, album_artist, genre, year, track_number,
                cover_path if new_cover_image else None,
            )

        item.title = title.strip() or item.title
        item.artist = artist.strip() or "Unknown Artist"
        item.album = album.strip() or "Unknown Album"
        item.album_artist = album_artist.strip()
        item.genre = genre.strip()
        item.year = year.strip()[:4]
        item.track_number = int(track_number or 0)
        item.cover_path = cover_path
        if p.exists():
            item.mtime = p.stat().st_mtime
        return self.upsert_item(item)

    @staticmethod
    def _write_audio_tags(
        p: Path,
        title: str,
        artist: str,
        album: str,
        album_artist: str,
        genre: str,
        year: str,
        track_number: int,
        cover_image_path: str | None,
    ) -> None:
        ext = p.suffix.lower()
        try:
            if ext == ".mp3":
                try:
                    tags = ID3(str(p))
                except Exception:
                    tags = ID3()
                tags.setall("TIT2", [TIT2(encoding=3, text=title)])
                tags.setall("TPE1", [TPE1(encoding=3, text=artist)])
                tags.setall("TALB", [TALB(encoding=3, text=album)])
                if album_artist:
                    tags.setall("TPE2", [TPE2(encoding=3, text=album_artist)])
                if genre:
                    tags.setall("TCON", [TCON(encoding=3, text=genre)])
                if year:
                    tags.setall("TDRC", [TDRC(encoding=3, text=year)])
                if track_number:
                    tags.setall("TRCK", [TRCK(encoding=3, text=str(track_number))])
                if cover_image_path and Path(cover_image_path).exists():
                    tags.delall("APIC")
                    tags.add(
                        APIC(
                            encoding=3,
                            mime="image/jpeg",
                            type=3,
                            desc="Cover",
                            data=Path(cover_image_path).read_bytes(),
                        )
                    )
                tags.save(str(p))
            elif ext == ".flac":
                audio = FLAC(str(p))
                audio["title"] = title
                audio["artist"] = artist
                audio["album"] = album
                if album_artist:
                    audio["albumartist"] = album_artist
                if genre:
                    audio["genre"] = genre
                if year:
                    audio["date"] = year
                if track_number:
                    audio["tracknumber"] = str(track_number)
                if cover_image_path and Path(cover_image_path).exists():
                    pic = Picture()
                    pic.type = 3
                    pic.mime = "image/jpeg"
                    pic.data = Path(cover_image_path).read_bytes()
                    audio.clear_pictures()
                    audio.add_picture(pic)
                audio.save()
            elif ext in (".m4a", ".mp4", ".alac"):
                audio = MP4(str(p))
                audio["\xa9nam"] = [title]
                audio["\xa9ART"] = [artist]
                audio["\xa9alb"] = [album]
                if album_artist:
                    audio["aART"] = [album_artist]
                if genre:
                    audio["\xa9gen"] = [genre]
                if year:
                    audio["\xa9day"] = [year]
                if track_number:
                    audio["trkn"] = [(int(track_number), 0)]
                if cover_image_path and Path(cover_image_path).exists():
                    audio["covr"] = [
                        MP4Cover(Path(cover_image_path).read_bytes(), imageformat=MP4Cover.FORMAT_JPEG)
                    ]
                audio.save()
            elif ext == ".ogg":
                audio = OggVorbis(str(p))
                audio["title"] = title
                audio["artist"] = artist
                audio["album"] = album
                if genre:
                    audio["genre"] = genre
                if year:
                    audio["date"] = year
                audio.save()
            else:
                audio = MutagenFile(str(p), easy=True)
                if audio is not None:
                    audio["title"] = title
                    audio["artist"] = artist
                    audio["album"] = album
                    if genre:
                        audio["genre"] = genre
                    if year:
                        audio["date"] = year
                    audio.save()
        except Exception:
            pass
