# Trad Media Player

A native Linux (GTK4 / Libadwaita + GStreamer 1.0) and Android (Jetpack Compose + Media3) multimedia player with a smooth, adaptive Spotify-style interface and **8 distinct player theme designs** — featuring separate **Music** and **Videos** tabs, universal **drag-and-drop**, background **auto-scanning**, a **12-Band & 20-Band Pro Parametric Equalizer**, **14 live Hi-Fi DSP Sound Effects**, **Chameleon cover-tinted themes**, **auto-synced lyrics**, **2-step preview & confirm online URL importing**, and YouTube-style **fullscreen video with hover OSD**.

---

## Key Features

### Adaptive Spotify-Style Interface
- **Freely Resizable & Tileable (`320 × 250` min)**: Snaps cleanly into fullscreen, half-screen, quarter-screen tiles, and mini-player sizes with zero clipping.
- **Draggable Split Pane**: Resize the **Now Playing / Lyrics** pane to any width in wide mode; auto-collapses into a slide-over drawer when tiled narrow.
- **Auto-Hide Left Library Drawer**: Hover the left window edge to slide open the Library & Playlists sidebar, or pin it from the top-left **App Icon** menu.
- **Dedicated Preferences Window**: Cleanly separated from the Library (`Ctrl+,` or App Icon menu).

### Separate Music & Videos Tabs
- **Music**: Tracks, Albums, Artists, Folders, Genres, Liked Songs, Playlists (`.m3u` import/export), Quick Picks (auto-hidden in short quarter-tile windows).
- **Videos**: Video thumbnail grid (with resolution & duration badges), Folders, Liked Videos, and native Wayland/GTK4 **Video Theater** (`gtk4paintablesink`) with true edge-to-edge **YouTube-style Fullscreen (`F` or double-click)**, bottom hover control bar, Fit/Fill toggle, audio & subtitle track switching — routed through the full EQ & 14-FX DSP engine.
- **Drag & Drop + Auto-Scan**: Automatically indexes `~/Music`, `~/Videos`, and custom watched folders in the background on launch, separating audio and video automatically.

### Trad Audio Engine (Live GStreamer 1.0 DSP)
- **12-Band (`31 Hz – 20 kHz`) & 20-Band Pro Parametric Curve Equalizer** with 18 built-in presets + custom preset save/delete.
- **All 14 Live DSP Sound Effects**:
  `VolumeAmp` • `Z-Bass` • `Z-Mids` • `Z-Treble` • `Reverb` (7 room presets) • `Echo` • `Balance & Stereo Width` • `Speed` (pitch-preserved) • `Tone/Pitch` (speed-independent) • `Compression` • `AGC` • `AutoWah` • `Flanger` • `Limiter`
- **Audiophile Pipeline**: ReplayGain, Gapless Playback, Crossfade, Hi-Res telemetry badge, FFmpeg Waveform Seekbar, and 48-band live FFT Spectrum Visualizer.

### 8 Premium Themes + Chameleon Engine
- **8 Themes**: `Chameleon Dark`, `Chameleon Light`, `Vinyl Classic` (rotating disc + orbital progress ring), `Redline` (OLED crimson), `Material You`, `Flat Minimal`, `Glass Ambient`, `Retro Deck`.
- **Chameleon Dynamic Coloring**: Automatically extracts dominant palette colors from the active track's album cover.
- **Auto Day/Night Switching**: Automatically switches between your chosen Day and Night themes by time of day.

### Lyrics, Tag Editor & 2-Step Online Importer
- **Auto-Synced Karaoke Lyrics**: Loads local `.lrc` / embedded tags or auto-fetches from **LRCLIB**, **YouTube timed captions** (duration-matched), and **Lyrics.ovh** — with live per-track **Sync Offset (`-0.5s` / `+0.5s`)** controls and a built-in `.lrc` editor.
- **2-Step Preview & Confirm URL Importer**: Import single tracks, albums, or playlists from **YouTube, Spotify, SoundCloud, Deezer, Apple Music, and 1,000+ sites** (`yt-dlp`) — preview matched tracks, swap alternative YouTube matches (`Alt Match 1/3`), select/deselect songs, and confirm before downloading.
- **Premium Extras**: Mutagen Tag & Cover Art Editor, Sleep Timer (with 10-second smooth fade-out & End-of-Track mode), A-B Loop, and native **MPRIS2** D-Bus media key integration.

---

## Installation & Quick Start (Linux)

### Dependencies
- Python 3.11+
- GTK4 (`gtk4`), Libadwaita (`libadwaita`), PyGObject (`python3-gobject`)
- GStreamer 1.0 (`gstreamer1`, `plugins-base`, `plugins-good`, `plugins-bad`, `plugins-ugly`, `gst-plugin-gtk4`)
- `ffmpeg`, `yt-dlp`, `python3-mutagen`, `python3-pillow`, `python3-cairo`

**Fedora:**
```bash
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-base \
  gstreamer1-plugins-good gstreamer1-plugins-bad-free gstreamer1-plugins-ugly-free \
  gstreamer1-plugin-gtk4 ffmpeg yt-dlp python3-mutagen python3-pillow python3-cairo
```

### Run & Install to Desktop Menu
```bash
git clone https://github.com/KidDzhasi/trad-media-player.git
cd trad-media-player

# Run directly
./trad-media-player

# Or install desktop app launcher, icon & CLI command (~/.local/bin/trad-media-player)
./install-desktop.sh
```

### Run Automated Tests
```bash
XDG_CONFIG_HOME=/tmp/trad_cfg XDG_CACHE_HOME=/tmp/trad_cache python3 tests/test_trad_player.py
```

---

## Multi-Platform Roadmap
- [x] **Fedora / Wayland Native Desktop** (GTK4 + Libadwaita + GStreamer)
- [x] **Mobile (Android APK + Flutter Core)** — Built in `mobile/` with native Media3 ExoPlayer, real-time 12/20-band biquad EQ, all 14 live Trad DSP effects, 48-band FFT spectrum, 8 Chameleon themes, synced lyrics, YouTube-style fullscreen video theater & automated GitHub Actions `.apk` releases ([Download Latest APK](https://github.com/KidDzhasi/trad-media-player/releases/tag/mobile-latest))
- [ ] **Universal Linux (All Distros)** — Flatpak (Flathub), AppImage, `.deb` / `.rpm` / AUR packages
- [ ] **Windows** — Native Windows `.exe` installer via GitHub Actions

## License
MIT © 2026 [KidDzhasi](https://github.com/KidDzhasi)
