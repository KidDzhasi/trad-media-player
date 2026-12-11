"""Render live GTK4 screenshots of Trad Media Player via gtk4-broadwayd for visual QA against Stellio."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT_DIR = Path(os.environ.get("TRAD_SCREENSHOT_DIR", str(ROOT / "screenshots")))


def _capture_paintable_png(paintable, widget, out_path: Path) -> bool:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gsk", "4.0")
    gi.require_version("Graphene", "1.0")
    from gi.repository import Graphene, Gsk, Gtk

    w = widget.get_width()
    h = widget.get_height()
    if w <= 1 or h <= 1:
        return False

    snap = Gtk.Snapshot.new()
    paintable.snapshot(snap, float(w), float(h))
    node = snap.to_node()
    if node is None:
        return False

    renderer = Gsk.CairoRenderer.new()
    renderer.realize(None)
    rect = Graphene.Rect().init(0, 0, float(w), float(h))
    tex = renderer.render_texture(node, rect)
    renderer.unrealize()
    if tex is None:
        return False
    tex.save_to_png(str(out_path))
    return True


def _run_capture_inside_broadway() -> None:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    gi.require_version("GLib", "2.0")
    from gi.repository import Adw, GLib
    from mutagen.flac import FLAC, Picture
    from PIL import Image, ImageDraw

    from trad_player.core.constants import EQ_PRESETS_12
    from trad_player.core.lyrics import save_lyrics_sidecar
    from trad_player.ui.main_window import TradMainWindow

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="trad_vis_"))
    music_dir = tmp / "Music"
    video_dir = tmp / "Videos"
    music_dir.mkdir()
    video_dir.mkdir()

    def make_cover(path: Path, c1, c2, shape="circle"):
        im = Image.new("RGB", (420, 420), c1)
        draw = ImageDraw.Draw(im)
        for y in range(420):
            t = y / 419.0
            col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
            draw.line([(0, y), (420, y)], fill=col)
        if shape == "circle":
            draw.ellipse((90, 90, 330, 330), fill=(245, 248, 255), outline=c1, width=10)
            draw.ellipse((150, 150, 270, 270), fill=c2)
        else:
            for r in range(25, 190, 32):
                draw.ellipse((210 - r, 210 - r, 210 + r, 210 + r), outline=(255, 255, 255), width=5)
        im.save(path, format="JPEG", quality=92)

    tracks_spec = [
        ("01_Plastic_Flowers.flac", "Plastic Flowers", "Half Life", "Dusk Horizons", (118, 138, 242), (222, 146, 214), "circle"),
        ("02_Radioactive.flac", "Radioactive", "Imagine Dragons", "Night Visions", (56, 189, 248), (30, 58, 138), "rings"),
        ("03_Juniper_Vale.flac", "Juniper Vale", "Honey & Glass", "Warm Sunsets", (251, 146, 60), (244, 63, 94), "circle"),
        ("04_Chameleon_Pulse.flac", "Chameleon Pulse", "Trad Audio Lab", "Linux Hi-Res", (0, 224, 198), (16, 185, 129), "rings"),
    ]
    for idx, (fname, title, artist, album, c1, c2, shp) in enumerate(tracks_spec, 1):
        fp = music_dir / fname
        cov = music_dir / f"cov_{idx}.jpg"
        make_cover(cov, c1, c2, shp)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "quiet", "-f", "lavfi", "-i", f"sine=frequency={300 + idx * 80}:sample_rate=48000:duration=2.5", "-c:a", "flac", str(fp)],
            check=True,
        )
        fl = FLAC(str(fp))
        fl["title"] = title
        fl["artist"] = artist
        fl["album"] = album
        fl["genre"] = "Electronic"
        fl["date"] = "2026"
        fl["tracknumber"] = str(idx)
        pic = Picture()
        pic.type = 3
        pic.mime = "image/jpeg"
        pic.data = cov.read_bytes()
        fl.add_picture(pic)
        fl.save()
        if idx == 1:
            save_lyrics_sidecar(
                str(fp),
                "[00:00.00] Soft neon skies above the ridge\n"
                "[00:00.80] Plastic flowers bloom in twilight\n"
                "[00:01.60] Colors shifting from your covers\n"
                "[00:02.20] Twelve bands singing through the night\n",
            )

    for vname, title in [
        ("Neon_City_4K.mp4", "Neon City Nightwalk"),
        ("Aurora_TimeLapse.mp4", "Aurora Borealis 60fps"),
        ("Studio_Acoustic_Session.mp4", "Studio Acoustic Session"),
    ]:
        vp = video_dir / vname
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "quiet",
                "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=2.0",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2.0",
                "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-shortest", str(vp),
            ],
            check=True,
        )

    app = Adw.Application(application_id="io.trad.MediaPlayer.Screenshotter")

    def on_activate(a):
        from gi.repository import Gtk

        win = TradMainWindow(a, headless=True)
        win.set_default_size(1160, 690)
        win.main_stack.set_transition_duration(0)
        win.present()
        paintable = Gtk.WidgetPaintable.new(win)

        # Ingest sample library synchronously for deterministic screenshots
        audios, videos = win.library.ingest_paths([music_dir, video_dir])
        win.refresh_all_views()
        win.queue = audios
        win.queue_index = 0
        win._display_item_metadata(audios[0], auto_load=False)
        win.dock_waveform.set_fraction(0.42)
        win.hero_art.set_progress(0.42)
        win._update_active_lyric(1.0)
        win.spectrum.update_magnitudes([-18 - (i % 7) * 5 - abs(i - 20) * 0.9 for i in range(48)])
        win.engine.apply_eq_preset("Rock", EQ_PRESETS_12["Rock"])
        win.engine.update_dsp("z_bass_enabled", True)
        win.engine.update_dsp("z_bass", 55.0)
        win.engine.apply_reverb_preset("Medium Hall")
        win.engine.update_dsp("limiter_enabled", True)
        win.eq_studio.sync_from_engine()

        def check_wide_and_measures():
            min_w, nat_w, _, _ = win.measure(Gtk.Orientation.HORIZONTAL, -1)
            min_h, nat_h, _, _ = win.measure(Gtk.Orientation.VERTICAL, -1)
            print(f"GTK4 Window horizontal measure: min={min_w}px, natural={nat_w}px", flush=True)
            print(f"GTK4 Window vertical measure:   min={min_h}px, natural={nat_h}px", flush=True)
            win.settings.set("theme_id", "chameleon_dark")
            win.apply_theme()
            win.switch_tab("music")

        def half_screen_tile():
            win.left_drawer_revealer.set_reveal_child(False)
            win.set_default_size(640, 700)
            win.switch_tab("music")

        def quarter_screen_tile():
            win.set_default_size(640, 350)
            win.switch_tab("music")

        def mini_player_tile():
            win.set_default_size(390, 300)
            win.switch_tab("music")

        shots = [
            ("v6_01_wide_draggable_paned.png", check_wide_and_measures),
            ("v6_02_half_screen_640x700.png", half_screen_tile),
            ("v6_03_quarter_tile_640x350.png", quarter_screen_tile),
            ("v6_04_mini_player_390x300.png", mini_player_tile),
        ]
        state = {"i": 0}

        def next_shot():
            i = state["i"]
            if i >= len(shots):
                win.close()
                a.quit()
                return False
            fname, prep = shots[i]
            prep()
            state["i"] += 1

            def sync_and_redraw():
                win._sync_window_size_mode()
                win.queue_draw()
                return False

            def do_capture():
                ok = _capture_paintable_png(paintable, win, OUT_DIR / fname)
                print(
                    f"Captured {fname}: {'OK' if ok else 'FAILED'} "
                    f"(actual={win.get_width()}x{win.get_height()}, tier={win._responsive_tier}, "
                    f"short={win._is_short_height}, right_showing={win._is_right_panel_showing()})",
                    flush=True,
                )
                GLib.timeout_add(150, next_shot)
                return False

            win.queue_draw()
            GLib.timeout_add(260, sync_and_redraw)
            GLib.timeout_add(520, sync_and_redraw)
            GLib.timeout_add(780, do_capture)
            return False

        GLib.timeout_add(750, next_shot)

    app.connect("activate", on_activate)
    app.run([])


def main() -> None:
    if os.environ.get("TRAD_IN_BROADWAY") == "1":
        _run_capture_inside_broadway()
        return

    run_dir = "/tmp/trad_xdg_run"
    os.makedirs(run_dir, exist_ok=True)
    os.chmod(run_dir, 0o700)
    sock = f"{run_dir}/trad_broadway_http.sock"
    if os.path.exists(sock):
        os.unlink(sock)

    bd_env = dict(os.environ)
    bd_env["XDG_RUNTIME_DIR"] = run_dir

    bd = subprocess.Popen(
        ["gtk4-broadwayd", "--unixsocket", sock, ":7"],
        env=bd_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    time.sleep(0.7)
    try:
        env = dict(bd_env)
        env["GDK_BACKEND"] = "broadway"
        env["BROADWAY_DISPLAY"] = ":7"
        env["TRAD_IN_BROADWAY"] = "1"
        env["XDG_CONFIG_HOME"] = "/tmp/trad_vis_cfg"
        env["XDG_CACHE_HOME"] = "/tmp/trad_vis_cache"
        subprocess.run([sys.executable, __file__], env=env, check=True)
    finally:
        bd.terminate()
        try:
            bd.wait(timeout=2)
        except Exception:
            bd.kill()


if __name__ == "__main__":
    main()
