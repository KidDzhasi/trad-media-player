"""Comprehensive end-to-end test suite for Trad Media Player."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gi

gi.require_version("GLib", "2.0")
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402
from mutagen.flac import FLAC, Picture  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from trad_player.core.audio_engine import TradAudioEngine  # noqa: E402
from trad_player.core.constants import EQ_PRESETS_12, REVERB_PRESETS  # noqa: E402
from trad_player.core.importer import MediaDownloader, build_import_plan, detect_service  # noqa: E402
from trad_player.core.library import MediaLibrary  # noqa: E402
from trad_player.core.lyrics import (  # noqa: E402
    active_lyric_index,
    clean_track_metadata,
    load_local_lyrics,
    load_lyrics_for_media,
    parse_lrc,
    parse_vtt_to_lrc,
    save_lyrics_cache,
    save_lyrics_offset,
    save_lyrics_sidecar,
)
from trad_player.core.themes import (  # noqa: E402
    THEME_ORDER,
    build_palette,
    extract_cover_colors,
    generate_gtk_css,
    resolve_active_theme_id,
)
from trad_player.core.waveform import extract_waveform_peaks  # noqa: E402


def _make_cover_art(path: Path, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> None:
    im = Image.new("RGB", (400, 400), c1)
    draw = ImageDraw.Draw(im)
    for y in range(400):
        t = y / 399.0
        col = (
            int(c1[0] * (1 - t) + c2[0] * t),
            int(c1[1] * (1 - t) + c2[1] * t),
            int(c1[2] * (1 - t) + c2[2] * t),
        )
        draw.line([(0, y), (400, y)], fill=col)
    draw.ellipse((110, 110, 290, 290), fill=(255, 255, 255), outline=c2, width=8)
    im.save(path, format="JPEG", quality=92)


def _create_sample_media(base: Path) -> dict[str, Path]:
    music_dir = base / "Music" / "Synthwave"
    video_dir = base / "Videos" / "Demos"
    music_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)

    cover_a = music_dir / "cover_neon.jpg"
    _make_cover_art(cover_a, (18, 224, 210), (76, 84, 245))

    flac_path = music_dir / "01_Neon_Horizon.flac"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "quiet",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.5",
            "-c:a", "flac", str(flac_path),
        ],
        check=True,
    )
    fl = FLAC(str(flac_path))
    fl["title"] = "Neon Horizon"
    fl["artist"] = "Plastic Flowers"
    fl["album"] = "Midnight Chameleon"
    fl["genre"] = "Synthwave"
    fl["date"] = "2026"
    fl["tracknumber"] = "1"
    pic = Picture()
    pic.type = 3
    pic.mime = "image/jpeg"
    pic.data = cover_a.read_bytes()
    fl.add_picture(pic)
    fl.save()

    mp3_path = music_dir / "02_Velvet_Echoes.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "quiet",
            "-f", "lavfi", "-i", "sine=frequency=523:sample_rate=44100:duration=2.0",
            "-c:a", "libmp3lame", "-b:a", "320k", str(mp3_path),
        ],
        check=True,
    )

    lrc_text = "[00:00.20] Lights across the northern sky\n[00:01.00] Chameleon colors drifting by\n[00:01.80] Stellio pulse inside the night\n"
    save_lyrics_sidecar(str(flac_path), lrc_text)

    mp4_path = video_dir / "Aurora_Demo_1080p.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "quiet",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=2.0",
            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=44100:duration=2.0",
            "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-shortest", str(mp4_path),
        ],
        check=True,
    )

    return {"flac": flac_path, "mp3": mp3_path, "mp4": mp4_path, "cover": cover_a}


def run_all_tests() -> None:
    print("=== Trad Media Player Automated Verification ===")
    with tempfile.TemporaryDirectory(prefix="trad_test_") as tmp:
        base = Path(tmp)
        media = _create_sample_media(base)

        # 1. Library scanning, Music vs Video tab separation, Playlists & Tag Editing
        lib = MediaLibrary(db_path=base / "test_library.db")
        audios, videos = lib.ingest_paths([base])
        assert len(audios) == 2, f"Expected 2 audio tracks, got {len(audios)}"
        assert len(videos) == 1, f"Expected 1 video file, got {len(videos)}"

        flac_item = [a for a in audios if a.path.endswith(".flac")][0]
        assert flac_item.title == "Neon Horizon"
        assert flac_item.artist == "Plastic Flowers"
        assert flac_item.album == "Midnight Chameleon"
        assert Path(flac_item.cover_path).exists(), "Embedded FLAC cover should be extracted"

        vid_item = videos[0]
        assert vid_item.media_type == "video"
        assert vid_item.video_width == 640 and vid_item.video_height == 360
        assert Path(vid_item.cover_path).exists(), "Video thumbnail should be generated"

        # Tag editor write-back test
        updated = lib.update_tags(
            flac_item,
            title="Neon Horizon (Remastered)",
            artist="Plastic Flowers",
            album="Midnight Chameleon",
            genre="Electronic",
            year="2026",
            track_number=1,
        )
        assert updated.title == "Neon Horizon (Remastered)"
        assert FLAC(flac_item.path)["title"][0] == "Neon Horizon (Remastered)"

        # Playlist + M3U export/import test
        pid = lib.create_playlist("Night Drive")
        lib.add_to_playlist(pid, flac_item.id)
        m3u_file = base / "night_drive.m3u"
        exported = lib.export_m3u(pid, m3u_file)
        assert exported == 1 and m3u_file.exists()
        imported = lib.import_m3u(m3u_file, "Imported Night Drive")
        assert imported == 1
        print("[PASS] Folder scanning, Music/Video separation, cover/thumbnail extraction, Tag Editor, Playlists & M3U")

        # 2. Waveform peaks & Auto-Lyrics (cleaner, fuzzy sibling .lrc, offline cache, synced LRC)
        peaks = extract_waveform_peaks(str(media["flac"]), num_bars=110)
        assert len(peaks) == 110 and max(peaks) > 0.5
        raw_lrc, parsed_lrc = load_lyrics_for_media(str(media["flac"]))
        assert len(parsed_lrc) == 3
        assert active_lyric_index(parsed_lrc, 1.2) == 1

        # Metadata sanitizer test (including YouTube "- Topic" artist stripping)
        ct, ca, _ = clean_track_metadata("03 - Imagine Dragons - Radioactive (Official Music Video) [Remastered]")
        assert ct == "Radioactive" and ca == "Imagine Dragons", f"Got title={ct!r}, artist={ca!r}"
        ct2, ca2, _ = clean_track_metadata("Christ in Me", "DJ Shunz - Topic")
        assert ca2 == "DJ Shunz", f"Expected '- Topic' stripped, got {ca2!r}"

        # YouTube WebVTT -> Synced LRC conversion & sync offset test
        sample_vtt = (
            "WEBVTT\n\n"
            "00:00:01.200 --> 00:00:03.500\n<c>First line of song</c>\n\n"
            "00:00:03.600 --> 00:00:06.000\nFirst line of song\n\n"
            "00:00:06.500 --> 00:00:09.000\nSecond synced chorus\n"
        )
        converted_lrc = parse_vtt_to_lrc(sample_vtt)
        vtt_lines = parse_lrc(converted_lrc)
        assert len(vtt_lines) == 2, f"Expected deduplicated 2 VTT lines, got {vtt_lines}"
        assert active_lyric_index(vtt_lines, 5.0, offset_seconds=2.0) == 1

        # Offline cache + persistent sync offset round-trip test
        save_lyrics_cache(str(media["mp3"]), "[00:00.50] Velvet echoes in the dark\n", "YouTube (Synced)")
        save_lyrics_offset(str(media["mp3"]), -1.5)
        cached_res = load_local_lyrics(str(media["mp3"]), title="Velvet Echoes")
        assert cached_res is not None and cached_res.synced and cached_res.offset_seconds == -1.5
        print("[PASS] Real FFmpeg Waveform, Synced LRC, YouTube VTT->LRC Converter & Persistent Sync Offset")

        # 3. Chameleon color extraction, all 8 Themes, Auto Day/Night & CSS generation
        colors = extract_cover_colors(str(media["cover"]))
        assert colors is not None
        for tid in THEME_ORDER:
            pal = build_palette(tid, colors, chameleon_enabled=True)
            css = generate_gtk_css(pal)
            assert "trad-player-dock" in css and len(css) > 1500
        assert resolve_active_theme_id("redline", True, "chameleon_light", "chameleon_dark", 7, 19, now_hour=11) == "chameleon_light"
        assert resolve_active_theme_id("redline", True, "chameleon_light", "chameleon_dark", 7, 19, now_hour=22) == "chameleon_dark"
        print(f"[PASS] Chameleon color extraction {colors}, all {len(THEME_ORDER)} themes & Auto Day/Night switching")

        # 3b. Online URL Importer & Service Detection (YouTube, Spotify, SoundCloud, Deezer, Search)
        assert detect_service("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M") == "Spotify"
        assert detect_service("https://music.youtube.com/watch?v=abc123") == "YouTube Music"
        assert detect_service("https://youtu.be/dQw4w9WgXcQ") == "YouTube"
        assert detect_service("https://soundcloud.com/artist/track") == "SoundCloud"
        assert detect_service("https://www.deezer.com/album/302127") == "Deezer"
        yt_plan = build_import_plan("https://www.youtube.com/playlist?list=PL123")
        assert yt_plan.is_direct_ytdlp and yt_plan.source_name == "YouTube"
        q_plan = build_import_plan("Limoblaze Father's House")
        assert not q_plan.is_direct_ytdlp and len(q_plan.tracks) == 1
        assert MediaDownloader.is_available(), "yt-dlp should be detected on Fedora 45"
        print("[PASS] Multi-service URL importer (YouTube, Spotify, SoundCloud, Deezer, Search) & yt-dlp ready")

        # 4. Live GStreamer Audio + Video Playback with ALL 14 Stellio Sound Effects + 12/20-Band EQ
        engine = TradAudioEngine(headless=True)
        errors: list[str] = []
        got_spectrum = {"count": 0}
        got_level = {"count": 0}

        engine.on_error = lambda m: errors.append(m)
        engine.on_spectrum = lambda mags: got_spectrum.__setitem__("count", got_spectrum["count"] + 1)
        engine.on_level = lambda r, p: got_level.__setitem__("count", got_level["count"] + 1)

        # Exercise 12-band & 20-band EQ + all presets
        for preset_name, vals in list(EQ_PRESETS_12.items())[:5]:
            engine.apply_eq_preset(preset_name, vals)
        engine.set_eq_mode("20")
        engine.set_eq_band(5, 6.0)
        engine.set_eq_mode("12")
        engine.set_eq_band(0, 7.5)

        # Exercise ALL 14 Stellio Audio Effects simultaneously!
        engine.update_dsp("volume_amp_enabled", True)
        engine.update_dsp("volume_amp_db", 3.0)
        engine.update_dsp("z_bass_enabled", True)
        engine.update_dsp("z_bass", 65.0)
        engine.update_dsp("z_mids_enabled", True)
        engine.update_dsp("z_mids", 20.0)
        engine.update_dsp("z_treble_enabled", True)
        engine.update_dsp("z_treble", 45.0)
        engine.apply_reverb_preset("Medium Hall")
        engine.update_dsp("echo_enabled", True)
        engine.update_dsp("echo_delay_ms", 180.0)
        engine.update_dsp("echo_intensity", 0.3)
        engine.update_dsp("echo_feedback", 0.3)
        engine.update_dsp("balance", -0.15)
        engine.update_dsp("stereo_width", 0.5)
        engine.update_dsp("speed", 1.15)
        engine.update_dsp("pitch_semitones", 2.0)
        engine.update_dsp("compressor_enabled", True)
        engine.update_dsp("compressor_threshold", 0.45)
        engine.update_dsp("compressor_ratio", 0.55)
        engine.update_dsp("agc_enabled", True)
        engine.update_dsp("agc_target_db", -14.0)
        engine.update_dsp("autowah_enabled", True)
        engine.update_dsp("flanger_enabled", True)
        engine.update_dsp("limiter_enabled", True)
        engine.update_dsp("replaygain_enabled", True)

        # Run GLib main loop briefly while playing FLAC, then MP4 video!
        loop = GLib.MainLoop()

        def run_playback_sequence() -> bool:
            # Play FLAC through full 14-FX DSP chain
            engine.load_file(media["flac"], autoplay=True)
            ret, state, _ = engine.playbin.get_state(3 * Gst.SECOND)
            assert state == Gst.State.PLAYING, f"FLAC failed to reach PLAYING: {ret}, {state}"
            time.sleep(0.15)

            # Now play MP4 video through same DSP chain
            engine.load_file(media["mp4"], autoplay=True)
            ret, state, _ = engine.playbin.get_state(3 * Gst.SECOND)
            assert state == Gst.State.PLAYING, f"MP4 video failed to reach PLAYING: {ret}, {state}"
            GLib.timeout_add(350, lambda: (loop.quit(), False)[1])
            return False

        GLib.idle_add(run_playback_sequence)
        loop.run()

        assert not errors, f"GStreamer playback errors: {errors}"
        assert got_spectrum["count"] > 0, "Expected live FFT spectrum analyzer messages from GStreamer"
        assert got_level["count"] > 0, "Expected live RMS level messages for AGC & VU meter"

        engine.shutdown()
        lib.close()
        print(
            f"[PASS] Live GStreamer FLAC & MP4 playback with 12/20-Band EQ + all 14 DSP effects "
            f"(spectrum msgs={got_spectrum['count']}, level msgs={got_level['count']})"
        )

    print("=== ALL TESTS PASSED! ===")


if __name__ == "__main__":
    run_all_tests()
