"""Spotify-smooth 3-Pane Main Window for Trad Media Player: Laptop-Scaled, Fedora Top-Left Menu, YouTube Fullscreen OSD & URL Importer."""

from __future__ import annotations

import random
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from trad_player.core.audio_engine import TradAudioEngine  # noqa: E402
from trad_player.core.constants import APP_NAME  # noqa: E402
from trad_player.core.library import MediaItem, MediaLibrary, format_duration  # noqa: E402
from trad_player.core.lyrics import (  # noqa: E402
    LyricLine,
    LyricsResult,
    active_lyric_index,
    auto_find_lyrics_async,
    load_local_lyrics,
    save_lyrics_offset,
    save_lyrics_sidecar,
)
from trad_player.core.mpris import MPRISService  # noqa: E402
from trad_player.core.settings import SettingsManager  # noqa: E402
from trad_player.core.sleep_timer import SleepTimer  # noqa: E402
from trad_player.core.themes import (  # noqa: E402
    ResolvedPalette,
    build_palette,
    extract_cover_colors,
    generate_gtk_css,
    resolve_active_theme_id,
)
from trad_player.core.waveform import extract_waveform_async, generate_fallback_waveform  # noqa: E402
from trad_player.ui.dialogs import (  # noqa: E402
    LyricsEditorDialog,
    SleepTimerDialog,
    TagEditorDialog,
)
from trad_player.ui.eq_panel import EqDspStudio  # noqa: E402
from trad_player.ui.import_dialog import ImportMediaDialog  # noqa: E402
from trad_player.ui.settings_panel import PreferencesWindow  # noqa: E402
from trad_player.ui.thumb_cache import make_async_picture  # noqa: E402
from trad_player.ui.widgets import ArtworkCanvas, SpectrumVisualizer, WaveformSeekBar  # noqa: E402


class TradMainWindow(Adw.ApplicationWindow):
    """Laptop-fitted 3-pane media player with Fedora 3-line menu, YouTube fullscreen OSD, Trad EQ/DSP, 8 themes & URL importer."""

    def __init__(self, app: Adw.Application, headless: bool = False):
        super().__init__(application=app, title=APP_NAME)
        self.headless = headless
        self.settings = SettingsManager()
        self.library = MediaLibrary()
        self.engine = TradAudioEngine(headless=headless)
        self.engine.load_dsp_state(self.settings.dsp)
        self.engine.set_volume(float(self.settings.get("volume", 0.85)))
        self.engine.set_muted(bool(self.settings.get("muted", False)))

        # Playback queue & UI state
        self.queue: list[MediaItem] = []
        self.queue_index: int = -1
        self.current_item: MediaItem | None = None
        self.current_lyrics: list[LyricLine] = []
        self._lyric_labels: list[Gtk.Label] = []
        self._last_lyric_idx: int = -1
        self._current_lyrics_raw: str = ""
        self._lyrics_offset: float = 0.0
        self._music_subview: str = "tracks"
        self._video_subview: str = "all"
        self._music_filter_field: str | None = None
        self._music_filter_value: str | None = None
        self._video_filter_folder: str | None = None
        self._active_playlist_id: int | None = None
        self._active_tab: str = "music"
        self._is_fullscreen: bool = False
        self._fs_osd_hide_id: int | None = None
        self._fs_cursor_in_bottom: bool = False
        self._fs_seeking: bool = False
        self._drawer_pinned: bool = False
        self._drawer_hover_inside: bool = False
        self._drawer_hide_id: int | None = None
        self._track_row_widgets: dict[int, tuple[Gtk.ListBoxRow, Gtk.Label, Gtk.Label, int]] = {}
        self._highlighted_media_id: int | None = None
        self._last_layout_width: int = 0
        self._last_measured_h: int = 0
        self._is_compact_mode: bool = False
        self._is_short_height: bool = False
        self._responsive_tier: str = "wide"
        self._quick_picks_widget: Gtk.Widget | None = None
        self._user_hid_right_panel: bool = not bool(self.settings.get("show_right_panel", True))
        self._right_panel_visible: bool = not self._user_hid_right_panel
        self._right_panel_width: int = max(210, min(460, int(self.settings.get("right_panel_width", 268))))
        self._updating_paned_pos: bool = False
        self._palette: ResolvedPalette | None = None
        self._last_theme_signature: tuple | None = None
        self._cover_colors = None
        self._search_debounce_id: int | None = None
        self._scan_in_progress: bool = False
        self._prefs_window: PreferencesWindow | None = None
        self._force_quit: bool = False
        self._holding_background: bool = False

        # Freely resizable & adjustable down to quarter-screen tile / mini-player (~320x250)!
        self.set_resizable(True)
        w = max(340, min(3840, int(self.settings.get("window_width", 1100))))
        h = max(260, min(2160, int(self.settings.get("window_height", 680))))
        self.set_default_size(w, h)
        self.set_size_request(320, 250)

        self._css_provider: Gtk.CssProvider | None = None

        # Wire engine callbacks
        self.engine.set_next_uri_provider(self._peek_next_uri)
        self.engine.on_eos = self._on_track_eos
        self.engine.on_state_changed = self._on_playback_state_changed
        self.engine.on_spectrum = self._on_spectrum_data
        self.engine.on_level = self._on_level_data
        self.engine.on_stream_info = self._on_stream_info_updated
        self.engine.on_error = lambda msg: self._set_status(f"Playback error: {msg}")
        self.engine.on_gapless_advanced = self._on_gapless_advanced

        # Sleep Timer
        self.sleep_timer = SleepTimer(
            on_fade_multiplier=self.engine.set_sleep_fade_multiplier,
            on_timeout=lambda: GLib.idle_add(self._on_sleep_timeout),
            on_tick=lambda rem, eot: GLib.idle_add(self._on_sleep_tick, rem, eot),
        )

        # MPRIS2 Desktop Integration
        self.mpris = MPRISService(
            on_play=lambda: GLib.idle_add(self.engine.play),
            on_pause=lambda: GLib.idle_add(self.engine.pause),
            on_play_pause=lambda: GLib.idle_add(self.toggle_play_pause),
            on_next=lambda: GLib.idle_add(self.play_next),
            on_previous=lambda: GLib.idle_add(self.play_previous),
            on_stop=lambda: GLib.idle_add(self.engine.stop),
            on_seek=lambda delta: GLib.idle_add(self.engine.seek_relative, delta),
            on_raise=lambda: GLib.idle_add(self.present_from_background),
            on_quit=lambda: GLib.idle_add(self.quit_app),
            get_state=self._get_mpris_state,
        )

        # Register Fedora/GNOME menu actions
        self._register_window_actions()

        # Build UI
        self._build_ui()
        self._setup_drag_and_drop()
        self._setup_keyboard_shortcuts()

        # Apply initial theme & populate views cleanly
        self.apply_theme()
        self.refresh_all_views()

        audios = self.library.list_items("audio")
        if audios:
            self.queue = audios
            self.queue_index = 0
            self._display_item_metadata(audios[0], auto_load=False)

        # Timers: UI playback ticker (100ms) + Time-of-Day theme checker (60s)
        self._ui_timer_id = GLib.timeout_add(100, self._on_ui_tick)
        self._tod_timer_id = GLib.timeout_add_seconds(60, self._on_tod_check)
        self.connect("close-request", self._on_close_request)

        # Auto-scan watched folders silently on every app launch
        if not headless and bool(self.settings.get("auto_scan_on_startup", True)):
            GLib.timeout_add(650, self._trigger_startup_auto_scan)

    def _register_window_actions(self) -> None:
        def add_act(name: str, cb) -> None:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda _a, _p: cb())
            self.add_action(act)

        add_act("toggle-drawer", self.toggle_library_drawer_pinned)
        add_act("preferences", lambda: self.open_preferences("appearance"))
        add_act("library-settings", lambda: self.open_preferences("library"))
        add_act("import-url", self.open_import_dialog)
        add_act("open-eq", lambda: self.switch_tab("eq"))
        add_act("sleep-timer", lambda: SleepTimerDialog(self, self.sleep_timer).present())
        add_act("rescan-now", self._on_manual_rescan)
        add_act("about", self._show_about_dialog)
        add_act("quit", self.quit_app)

    # ------------------------------------------------------------------
    # UI Construction (Laptop-Scaled 3-Pane + Fedora Top-Left 3-Line Menu)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self._overlay = Gtk.Overlay()
        self.set_content(self._overlay)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.add_css_class("trad-root")
        self._outer_box = outer
        self._overlay.set_child(outer)

        # Drag-and-drop highlight overlay
        self.drop_banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.drop_banner.add_css_class("trad-drop-overlay")
        self.drop_banner.set_halign(Gtk.Align.CENTER)
        self.drop_banner.set_valign(Gtk.Align.CENTER)
        self.drop_banner.set_visible(False)
        dl1 = Gtk.Label(label="Drop Music, Videos, or Folders Here")
        dl1.add_css_class("trad-title-lg")
        dl2 = Gtk.Label(label="Audio automatically goes to Music • Videos automatically go to Videos")
        dl2.add_css_class("trad-subtitle")
        self.drop_banner.append(dl1)
        self.drop_banner.append(dl2)
        self._overlay.add_overlay(self.drop_banner)

        # ---- 1. Clean Top Header Bar (LOOSE centering prevents clipping close button when tiled narrow!) ----
        self.header_bar = Adw.HeaderBar()
        self.header_bar.add_css_class("trad-topbar")
        self.header_bar.set_centering_policy(Adw.CenteringPolicy.LOOSE)
        outer.append(self.header_bar)

        # Left: Single Clickable App Icon replacing the 3-line menu (zero duplicate buttons!)
        left_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        left_hdr.set_valign(Gtk.Align.CENTER)

        menu = Gio.Menu()
        sec_nav = Gio.Menu()
        sec_nav.append("Pin / Toggle Library Sidebar", "win.toggle-drawer")
        menu.append_section(None, sec_nav)

        sec_import = Gio.Menu()
        sec_import.append("Import from YouTube / Spotify / URL…", "win.import-url")
        sec_import.append("Rescan Library Now", "win.rescan-now")
        menu.append_section(None, sec_import)

        sec_tools = Gio.Menu()
        sec_tools.append("Equalizer & 14 Sound FX", "win.open-eq")
        sec_tools.append("Sleep Timer…", "win.sleep-timer")
        menu.append_section(None, sec_tools)

        sec_prefs = Gio.Menu()
        sec_prefs.append("Preferences", "win.preferences")
        sec_prefs.append("About Trad Media Player", "win.about")
        sec_prefs.append("Quit Trad Media Player", "win.quit")
        menu.append_section(None, sec_prefs)

        self.menu_btn = Gtk.MenuButton()
        self.menu_btn.set_menu_model(menu)
        self.menu_btn.add_css_class("trad-menu-btn")
        self.menu_btn.set_tooltip_text("Menu & Preferences (Ctrl+,)")
        icon_path = Path(__file__).resolve().parents[2] / "assets" / "trad-media-player.svg"
        if icon_path.exists():
            logo = Gtk.Image.new_from_file(str(icon_path))
            logo.set_pixel_size(28)
            self.menu_btn.set_child(logo)
        else:
            self.menu_btn.set_icon_name("open-menu-symbolic")
        left_hdr.append(self.menu_btn)
        self.header_bar.pack_start(left_hdr)

        # Center: Music / Videos Switcher + Ultra-Fluid Search Pill (shrinks down cleanly for half-screen tiles!)
        center_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        center_bar.set_valign(Gtk.Align.CENTER)

        tab_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        tab_strip.add_css_class("trad-tab-strip")
        self._tab_buttons: dict[str, Gtk.Button] = {}
        for tab_id, label in (("music", "Music"), ("videos", "Videos")):
            btn = Gtk.Button(label=label)
            btn.add_css_class("trad-tab-btn")
            btn.connect("clicked", lambda _b, tid=tab_id: self.switch_tab(tid))
            tab_strip.append(btn)
            self._tab_buttons[tab_id] = btn
        center_bar.append(tab_strip)

        self.global_search = Gtk.SearchEntry()
        self.global_search.set_placeholder_text("Search…")
        self.global_search.set_width_chars(6)
        self.global_search.set_max_width_chars(20)
        self.global_search.set_hexpand(True)
        self.global_search.add_css_class("trad-search-pill")
        self.global_search.connect("search-changed", self._on_global_search_changed)
        center_bar.append(self.global_search)

        self.header_bar.set_title_widget(center_bar)

        # Right: Minimal Action Icons (auto-hidden when tiled narrow; always in App Icon menu!)
        right_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        right_box.set_valign(Gtk.Align.CENTER)

        self.lbl_scan_badge = Gtk.Label(label="Syncing…")
        self.lbl_scan_badge.add_css_class("trad-badge")
        self.lbl_scan_badge.set_visible(False)
        right_box.append(self.lbl_scan_badge)

        self.btn_top_import = Gtk.Button(icon_name="folder-download-symbolic")
        self.btn_top_import.add_css_class("trad-icon-btn")
        self.btn_top_import.set_tooltip_text("Import & Confirm from YouTube, Spotify & More (Ctrl+I)")
        self.btn_top_import.connect("clicked", lambda _b: self.open_import_dialog())
        right_box.append(self.btn_top_import)

        self.btn_top_eq = Gtk.Button(icon_name="multimedia-volume-control-symbolic")
        self.btn_top_eq.add_css_class("trad-icon-btn")
        self.btn_top_eq.set_tooltip_text("Equalizer & 14 Sound FX (Ctrl+E)")
        self.btn_top_eq.connect("clicked", lambda _b: self.switch_tab("eq"))
        right_box.append(self.btn_top_eq)

        self.btn_sleep = Gtk.Button(icon_name="alarm-symbolic")
        self.btn_sleep.add_css_class("trad-icon-btn")
        self.btn_sleep.set_tooltip_text("Sleep Timer")
        self.btn_sleep.connect("clicked", lambda _b: SleepTimerDialog(self, self.sleep_timer).present())
        right_box.append(self.btn_sleep)

        self.header_bar.pack_end(right_box)

        # Transient toast / status banner
        self.status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.status_bar.set_margin_start(14)
        self.status_bar.set_margin_end(14)
        self.status_bar.set_margin_bottom(4)
        self.status_bar.set_visible(False)
        self.lbl_status = Gtk.Label(label="", xalign=0)
        self.lbl_status.add_css_class("trad-subtitle")
        self.lbl_status.set_hexpand(True)
        self.status_bar.append(self.lbl_status)
        outer.append(self.status_bar)

        # ---- 2. Draggable Split Workspace + Adaptive Overlay Drawers (Resizes down to 320x250!) ----
        self.workspace_overlay = Gtk.Overlay()
        self.workspace_overlay.set_vexpand(True)
        self.workspace_overlay.set_hexpand(True)
        outer.append(self.workspace_overlay)

        # Draggable Gtk.Paned in wide mode; Right Now Playing smoothly becomes an overlay drawer when tiled narrow!
        self.main_paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        self.main_paned.add_css_class("trad-paned")
        self.main_paned.set_wide_handle(True)
        self.main_paned.set_shrink_start_child(True)
        self.main_paned.set_shrink_end_child(True)
        self.main_paned.set_resize_start_child(True)
        self.main_paned.set_resize_end_child(False)
        self.main_paned.set_vexpand(True)
        self.main_paned.set_hexpand(True)
        self.main_paned.connect("notify::position", self._on_paned_position_changed)

        self.workspace_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.workspace_box.set_margin_start(10)
        self.workspace_box.set_margin_end(6)
        self.workspace_box.set_margin_bottom(6)
        self.workspace_box.set_vexpand(True)
        self.workspace_box.set_hexpand(True)

        self.main_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.main_card.add_css_class("trad-main-pane")
        self.main_card.set_hexpand(True)
        self.main_card.set_vexpand(True)
        self.workspace_box.append(self.main_card)

        self.main_stack = Gtk.Stack()
        self.main_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.main_stack.set_hhomogeneous(False)
        self.main_stack.set_vhomogeneous(False)
        self.main_stack.set_vexpand(True)
        self.main_stack.set_hexpand(True)
        self.main_card.append(self.main_stack)

        self.main_stack.add_named(self._build_music_tab(), "music")
        self.main_stack.add_named(self._build_videos_tab(), "videos")
        self.eq_studio = EqDspStudio(self.engine, self.settings, self._set_status)
        self.main_stack.add_named(self.eq_studio, "eq")

        self.main_paned.set_start_child(self.workspace_box)

        self.right_pane = self._build_right_now_playing_pane()
        self.right_pane.set_margin_end(6)
        self.right_pane.set_margin_bottom(6)
        self.workspace_overlay.set_child(self.main_paned)

        # Floating Right Now Playing Drawer (used automatically when tiled < 900px so ZERO clipping!)
        self.right_drawer_revealer = Gtk.Revealer()
        self.right_drawer_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.right_drawer_revealer.set_transition_duration(0 if self.headless else 170)
        self.right_drawer_revealer.set_halign(Gtk.Align.END)
        self.right_drawer_revealer.set_valign(Gtk.Align.FILL)
        self.right_drawer_revealer.set_margin_end(6)
        self.right_drawer_revealer.set_margin_bottom(6)
        self.right_drawer_revealer.set_reveal_child(False)
        self.workspace_overlay.add_overlay(self.right_drawer_revealer)

        # Unified Libadwaita Breakpoint Tiers via notify::current-breakpoint (ZERO mutually-exclusive conflicts!)
        self._bp_medium = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900sp"))
        self._bp_narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        self._bp_micro = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 500sp"))
        self.add_breakpoint(self._bp_medium)
        self.add_breakpoint(self._bp_narrow)
        self.add_breakpoint(self._bp_micro)
        self.connect("notify::current-breakpoint", self._on_breakpoint_changed)

        # Left-Edge Hover Trigger Strip (hover on the left edge/line to auto-show Library Drawer!)
        self.left_edge_zone = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.left_edge_zone.add_css_class("trad-edge-zone")
        self.left_edge_zone.set_size_request(12, -1)
        self.left_edge_zone.set_halign(Gtk.Align.START)
        self.left_edge_zone.set_valign(Gtk.Align.FILL)
        edge_line = Gtk.Box()
        edge_line.add_css_class("trad-edge-line")
        edge_line.set_valign(Gtk.Align.FILL)
        self.left_edge_zone.append(edge_line)

        edge_motion = Gtk.EventControllerMotion.new()
        edge_motion.connect("enter", self._on_left_edge_enter)
        self.left_edge_zone.add_controller(edge_motion)
        self.workspace_overlay.add_overlay(self.left_edge_zone)

        # Floating Auto-Hide / Clickable Left Library Drawer (Gtk.Revealer sliding from left!)
        self.left_drawer_revealer = Gtk.Revealer()
        self.left_drawer_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        self.left_drawer_revealer.set_transition_duration(0 if self.headless else 170)
        self.left_drawer_revealer.set_halign(Gtk.Align.START)
        self.left_drawer_revealer.set_valign(Gtk.Align.FILL)
        self.left_drawer_revealer.set_margin_start(6)
        self.left_drawer_revealer.set_margin_bottom(6)
        self.left_drawer_revealer.set_reveal_child(False)

        self.left_pane = self._build_left_sidebar()
        drawer_motion = Gtk.EventControllerMotion.new()
        drawer_motion.connect("enter", self._on_drawer_enter)
        drawer_motion.connect("leave", self._on_drawer_leave)
        self.left_pane.add_controller(drawer_motion)
        self.left_drawer_revealer.set_child(self.left_pane)
        self.workspace_overlay.add_overlay(self.left_drawer_revealer)

        # ---- 3. Fluid Responsive Bottom Playback Dock ----
        self.player_dock = self._build_player_dock()
        outer.append(self.player_dock)

        self._sync_right_panel_host()
        self.switch_tab("music")

    def _build_left_sidebar(self) -> Gtk.Widget:
        pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        pane.add_css_class("trad-drawer-pane")
        pane.set_size_request(205, -1)
        pane.set_vexpand(True)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        inner.set_margin_top(8)
        inner.set_margin_bottom(10)
        inner.set_margin_start(6)
        inner.set_margin_end(6)
        sc.set_child(inner)
        pane.append(sc)

        self._nav_buttons: dict[str, Gtk.Button] = {}

        def add_section(text: str) -> None:
            l = Gtk.Label(label=text, xalign=0)
            l.add_css_class("trad-nav-section")
            inner.append(l)

        def add_nav(nav_id: str, icon_name: str, label_text: str, cb) -> Gtk.Button:
            b = Gtk.Button()
            b.add_css_class("trad-nav-item")
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ic = Gtk.Image.new_from_icon_name(icon_name)
            ic.set_pixel_size(15)
            lbl = Gtk.Label(label=label_text, xalign=0)
            lbl.set_hexpand(True)
            lbl.set_ellipsize(3)
            hb.append(ic)
            hb.append(lbl)
            b.set_child(hb)
            b._nav_label = lbl  # type: ignore[attr-defined]
            b.connect("clicked", lambda _b: cb())
            inner.append(b)
            self._nav_buttons[nav_id] = b
            return b

        add_section("LIBRARY")
        add_nav("music_tracks", "folder-music-symbolic", "Music", lambda: self._go_music("tracks"))
        add_nav("music_albums", "media-optical-symbolic", "Albums", lambda: self._go_music("albums"))
        add_nav("music_artists", "avatar-default-symbolic", "Artists", lambda: self._go_music("artists"))
        add_nav("music_folders", "folder-symbolic", "Music Folders", lambda: self._go_music("folders"))
        add_nav("music_favorites", "starred-symbolic", "Liked Songs", lambda: self._go_music("favorites"))

        add_section("VIDEOS")
        add_nav("videos_all", "video-x-generic-symbolic", "All Videos", lambda: self._go_videos("all"))
        add_nav("videos_folders", "folder-videos-symbolic", "Video Folders", lambda: self._go_videos("folders"))
        add_nav("videos_theater", "video-display-symbolic", "Video Theater", lambda: self._go_videos("theater"))

        add_section("AUDIO STUDIO")
        add_nav("eq", "multimedia-volume-control-symbolic", "EQ & 14 Sound FX", lambda: self.switch_tab("eq"))
        add_nav("import_online", "folder-download-symbolic", "Import Online", self.open_import_dialog)

        # Playlists Header + Quick Add
        pl_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        pl_hdr.set_margin_top(8)
        pl_lbl = Gtk.Label(label="PLAYLISTS", xalign=0)
        pl_lbl.add_css_class("trad-nav-section")
        pl_lbl.set_hexpand(True)
        btn_pl_add = Gtk.Button(icon_name="list-add-symbolic")
        btn_pl_add.add_css_class("trad-icon-btn")
        btn_pl_add.set_tooltip_text("Create New Playlist")
        btn_pl_add.connect("clicked", lambda _b: self._go_music("playlists"))
        pl_hdr.append(pl_lbl)
        pl_hdr.append(btn_pl_add)
        inner.append(pl_hdr)

        self.sidebar_playlists_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        inner.append(self.sidebar_playlists_box)

        return pane

    def _build_music_tab(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_bottom(8)
        box.set_margin_start(12)
        box.set_margin_end(12)

        # Compact horizontally-scrollable pill filter row (adapts down to 500px half-screen!)
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.append(toolbar)

        pills_scroll = Gtk.ScrolledWindow()
        pills_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        pills_scroll.set_min_content_width(80)
        pills_scroll.set_hexpand(True)
        pills_scroll.set_vexpand(False)
        pills_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        pills_scroll.set_child(pills_box)
        toolbar.append(pills_scroll)

        self._music_sub_btns: dict[str, Gtk.Button] = {}
        for sid, label in (
            ("tracks", "All"),
            ("albums", "Albums"),
            ("artists", "Artists"),
            ("folders", "Folders"),
            ("genres", "Genres"),
            ("favorites", "Liked"),
            ("playlists", "Playlists"),
        ):
            b = Gtk.Button(label=label)
            b.add_css_class("trad-sub-pill")
            b.set_valign(Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, s=sid: self._set_music_subview(s))
            pills_box.append(b)
            self._music_sub_btns[sid] = b

        self.music_sort = Gtk.DropDown.new_from_strings(
            ["Title", "Artist", "Album", "Duration", "Recent", "Plays", "Year"]
        )
        self.music_sort.set_valign(Gtk.Align.CENTER)
        self.music_sort.connect("notify::selected", lambda *_a: self.refresh_music_view())
        toolbar.append(self.music_sort)

        self.btn_shuffle_all = Gtk.Button(label="Shuffle")
        self.btn_shuffle_all.add_css_class("trad-primary-btn")
        self.btn_shuffle_all.set_valign(Gtk.Align.CENTER)
        self.btn_shuffle_all.connect("clicked", self._on_shuffle_all_music)
        toolbar.append(self.btn_shuffle_all)

        # Breadcrumb bar
        self.music_crumb_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.music_crumb_bar.set_visible(False)
        btn_back = Gtk.Button(label="← Back")
        btn_back.add_css_class("trad-action-btn")
        btn_back.connect("clicked", self._clear_music_filter)
        self.lbl_music_crumb = Gtk.Label(label="", xalign=0)
        self.lbl_music_crumb.add_css_class("trad-title-md")
        self.lbl_music_crumb.set_hexpand(True)
        self.music_crumb_bar.append(btn_back)
        self.music_crumb_bar.append(self.lbl_music_crumb)
        box.append(self.music_crumb_bar)

        # Playlist creation bar
        self.playlist_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.playlist_bar.set_visible(False)
        self.entry_new_playlist = Gtk.Entry()
        self.entry_new_playlist.set_placeholder_text("New playlist name…")
        self.entry_new_playlist.add_css_class("trad-entry")
        btn_create_pl = Gtk.Button(label="+ Create")
        btn_create_pl.add_css_class("trad-primary-btn")
        btn_create_pl.connect("clicked", self._on_create_playlist)
        btn_import_pl = Gtk.Button(label="Import URL")
        btn_import_pl.add_css_class("trad-action-btn")
        btn_import_pl.connect("clicked", lambda _b: self.open_import_dialog())
        self.playlist_bar.append(self.entry_new_playlist)
        self.playlist_bar.append(btn_create_pl)
        self.playlist_bar.append(btn_import_pl)
        box.append(self.playlist_bar)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        sc.set_hexpand(True)
        self.music_content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.set_child(self.music_content_box)
        box.append(sc)

        self._music_sub_btns["tracks"].add_css_class("active")
        return box

    def _build_videos_tab(self) -> Gtk.Widget:
        self.video_tab_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.video_tab_box.set_margin_top(10)
        self.video_tab_box.set_margin_bottom(8)
        self.video_tab_box.set_margin_start(12)
        self.video_tab_box.set_margin_end(12)

        self.video_toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.video_tab_box.append(self.video_toolbar)

        vpills_scroll = Gtk.ScrolledWindow()
        vpills_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        vpills_scroll.set_min_content_width(80)
        vpills_scroll.set_hexpand(True)
        vpills_scroll.set_vexpand(False)
        vpills_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        vpills_scroll.set_child(vpills_box)
        self.video_toolbar.append(vpills_scroll)

        self._video_sub_btns: dict[str, Gtk.Button] = {}
        for sid, label in (
            ("all", "All Videos"),
            ("folders", "Folders"),
            ("favorites", "Liked"),
            ("theater", "Theater"),
        ):
            b = Gtk.Button(label=label)
            b.add_css_class("trad-sub-pill")
            b.set_valign(Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, s=sid: self._set_video_subview(s))
            vpills_box.append(b)
            self._video_sub_btns[sid] = b

        self.btn_video_fullscreen = Gtk.Button(label="Fullscreen (F)")
        self.btn_video_fullscreen.add_css_class("trad-action-btn")
        self.btn_video_fullscreen.set_valign(Gtk.Align.CENTER)
        self.btn_video_fullscreen.connect("clicked", lambda _b: self.toggle_video_fullscreen())
        self.video_toolbar.append(self.btn_video_fullscreen)

        self.video_stack = Gtk.Stack()
        self.video_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.video_stack.set_hhomogeneous(False)
        self.video_stack.set_vhomogeneous(False)
        self.video_stack.set_vexpand(True)
        self.video_stack.set_hexpand(True)
        self.video_tab_box.append(self.video_stack)

        # 1. Video Library Browser
        lib_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.video_crumb_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.video_crumb_bar.set_visible(False)
        btn_vback = Gtk.Button(label="← All Folders")
        btn_vback.add_css_class("trad-action-btn")
        btn_vback.connect("clicked", self._clear_video_filter)
        self.lbl_video_crumb = Gtk.Label(label="", xalign=0)
        self.lbl_video_crumb.add_css_class("trad-title-md")
        self.video_crumb_bar.append(btn_vback)
        self.video_crumb_bar.append(self.lbl_video_crumb)
        lib_box.append(self.video_crumb_bar)

        vsc = Gtk.ScrolledWindow()
        vsc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        vsc.set_vexpand(True)
        self.video_content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        vsc.set_child(self.video_content_box)
        lib_box.append(vsc)
        self.video_stack.add_named(lib_box, "browser")

        # 2. Native GTK4 Video Theater Stage + YouTube-Style Hover Fullscreen OSD
        self.theater_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.stage_overlay = Gtk.Overlay()
        self.stage_overlay.set_vexpand(True)
        self.stage_overlay.set_hexpand(True)
        self.stage_overlay.add_css_class("trad-video-stage")

        self.video_picture = Gtk.Picture()
        self.video_picture.set_can_shrink(True)
        self.video_picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        if self.engine.video_paintable is not None:
            self.video_picture.set_paintable(self.engine.video_paintable)
        self.stage_overlay.set_child(self.video_picture)

        # Click / Double-click on video surface (double-click = YouTube fullscreen!)
        vclick = Gtk.GestureClick.new()
        vclick.connect("pressed", self._on_video_surface_clicked)
        self.video_picture.add_controller(vclick)

        # Hover motion controller for YouTube-style bottom fullscreen control bar
        vmotion = Gtk.EventControllerMotion.new()
        vmotion.connect("motion", self._on_video_hover_motion)
        vmotion.connect("leave", self._on_video_hover_leave)
        self.stage_overlay.add_controller(vmotion)

        self.lbl_video_placeholder = Gtk.Label(
            label="Select or drag & drop any video to play in Theater Mode\nDouble-click video or press F for YouTube-style Fullscreen"
        )
        self.lbl_video_placeholder.set_justify(Gtk.Justification.CENTER)
        self.lbl_video_placeholder.add_css_class("trad-subtitle")
        self.stage_overlay.add_overlay(self.lbl_video_placeholder)

        # YouTube-Style Floating Fullscreen Bottom Control Panel (Revealed on bottom hover!)
        self.fs_osd_revealer = Gtk.Revealer()
        self.fs_osd_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.fs_osd_revealer.set_transition_duration(0 if self.headless else 180)
        self.fs_osd_revealer.set_valign(Gtk.Align.END)
        self.fs_osd_revealer.set_halign(Gtk.Align.FILL)
        self.fs_osd_revealer.set_hexpand(True)
        self.fs_osd_revealer.set_reveal_child(False)
        self.fs_osd_revealer.set_child(self._build_fullscreen_osd())
        self.stage_overlay.add_overlay(self.fs_osd_revealer)

        self.theater_box.append(self.stage_overlay)

        # Windowed Video Controls Bar (hidden in Fullscreen)
        self.video_ctrl_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.video_ctrl_bar.add_css_class("trad-card")
        self.lbl_video_now = Gtk.Label(label="No video loaded", xalign=0)
        self.lbl_video_now.add_css_class("trad-title-md")
        self.lbl_video_now.set_hexpand(True)
        self.lbl_video_now.set_ellipsize(3)
        self.video_ctrl_bar.append(self.lbl_video_now)

        btn_fit = Gtk.Button(label="Fit / Fill")
        btn_fit.add_css_class("trad-action-btn")
        btn_fit.connect("clicked", self._toggle_video_fit)
        self.video_ctrl_bar.append(btn_fit)

        self.dd_audio_track = Gtk.DropDown.new_from_strings(["Audio 1"])
        self.dd_audio_track.connect("notify::selected", self._on_video_audio_track_changed)
        self.video_ctrl_bar.append(self.dd_audio_track)

        self.dd_sub_track = Gtk.DropDown.new_from_strings(["Subs: Off"])
        self.dd_sub_track.connect("notify::selected", self._on_video_sub_track_changed)
        self.video_ctrl_bar.append(self.dd_sub_track)

        btn_fs2 = Gtk.Button(icon_name="view-fullscreen-symbolic")
        btn_fs2.add_css_class("trad-icon-btn")
        btn_fs2.set_tooltip_text("YouTube-Style Fullscreen (F)")
        btn_fs2.connect("clicked", lambda _b: self.toggle_video_fullscreen())
        self.video_ctrl_bar.append(btn_fs2)

        self.theater_box.append(self.video_ctrl_bar)
        self.video_stack.add_named(self.theater_box, "theater")

        self._video_sub_btns["all"].add_css_class("active")
        return self.video_tab_box

    def _build_fullscreen_osd(self) -> Gtk.Widget:
        """YouTube-style sleek translucent bottom OSD that slides up when cursor hovers at bottom in fullscreen."""
        osd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        osd.add_css_class("trad-fs-osd")

        # Full-width YouTube-style timeline scrubber
        self.fs_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.0, 0.002)
        self.fs_scale.set_draw_value(False)
        self.fs_scale.set_hexpand(True)
        self.fs_scale.connect("change-value", self._on_fs_seek_changed)
        osd.append(self.fs_scale)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.btn_fs_play = Gtk.Button(icon_name="media-playback-pause-symbolic")
        self.btn_fs_play.add_css_class("trad-mini-play-btn")
        self.btn_fs_play.connect("clicked", lambda _b: self.toggle_play_pause())
        row.append(self.btn_fs_play)

        btn_back10 = Gtk.Button(label="-10s")
        btn_back10.add_css_class("trad-action-btn")
        btn_back10.connect("clicked", lambda _b: self.engine.seek_relative(-10.0))
        row.append(btn_back10)

        btn_fwd10 = Gtk.Button(label="+10s")
        btn_fwd10.add_css_class("trad-action-btn")
        btn_fwd10.connect("clicked", lambda _b: self.engine.seek_relative(10.0))
        row.append(btn_fwd10)

        btn_fprev = Gtk.Button(icon_name="media-skip-backward-symbolic")
        btn_fprev.add_css_class("trad-icon-btn")
        btn_fprev.connect("clicked", lambda _b: self.play_previous())
        row.append(btn_fprev)

        btn_fnext = Gtk.Button(icon_name="media-skip-forward-symbolic")
        btn_fnext.add_css_class("trad-icon-btn")
        btn_fnext.connect("clicked", lambda _b: self.play_next())
        row.append(btn_fnext)

        self.btn_fs_mute = Gtk.Button(icon_name="audio-volume-high-symbolic")
        self.btn_fs_mute.add_css_class("trad-icon-btn")
        self.btn_fs_mute.connect("clicked", lambda _b: self.toggle_mute())
        row.append(self.btn_fs_mute)

        self.fs_vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.0, 0.02)
        self.fs_vol_scale.set_draw_value(False)
        self.fs_vol_scale.set_size_request(86, -1)
        self.fs_vol_scale.set_value(min(1.0, self.engine.get_volume()))
        self.fs_vol_scale.connect("value-changed", self._on_fs_volume_changed)
        row.append(self.fs_vol_scale)

        self.lbl_fs_time = Gtk.Label(label="0:00 / 0:00")
        self.lbl_fs_time.add_css_class("trad-subtitle")
        row.append(self.lbl_fs_time)

        self.lbl_fs_title = Gtk.Label(label="", xalign=0.5)
        self.lbl_fs_title.add_css_class("trad-title-md")
        self.lbl_fs_title.set_hexpand(True)
        self.lbl_fs_title.set_ellipsize(3)
        row.append(self.lbl_fs_title)

        btn_fs_fit = Gtk.Button(label="Fit / Fill")
        btn_fs_fit.add_css_class("trad-action-btn")
        btn_fs_fit.connect("clicked", self._toggle_video_fit)
        row.append(btn_fs_fit)

        btn_exit_fs = Gtk.Button(icon_name="view-restore-symbolic")
        btn_exit_fs.add_css_class("trad-icon-btn")
        btn_exit_fs.set_tooltip_text("Exit Fullscreen (Esc / F)")
        btn_exit_fs.connect("clicked", lambda _b: self.toggle_video_fullscreen())
        row.append(btn_exit_fs)

        osd.append(row)
        return osd

    def _build_right_now_playing_pane(self) -> Gtk.Widget:
        """Scrollable, adjustable Right 'Now Playing' card (zero vertical min-height lock for quarter-screen tiling!)."""
        pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        pane.add_css_class("trad-right-pane")
        pane.set_size_request(210, 60)
        pane.set_vexpand(True)

        outer_scroll = Gtk.ScrolledWindow()
        outer_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer_scroll.set_propagate_natural_height(False)
        outer_scroll.set_min_content_height(60)
        outer_scroll.set_vexpand(True)
        outer_scroll.set_hexpand(True)
        pane.append(outer_scroll)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        inner.set_margin_top(10)
        inner.set_margin_bottom(10)
        inner.set_margin_start(11)
        inner.set_margin_end(11)
        inner.set_vexpand(True)
        outer_scroll.set_child(inner)

        # Top row: Hi-Res badge + Edit Tags + A-B Loop + Overlay Close
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.lbl_hero_hires = Gtk.Label(label="NOW PLAYING")
        self.lbl_hero_hires.add_css_class("trad-badge")
        self.lbl_hero_hires.set_valign(Gtk.Align.CENTER)
        self.lbl_hero_hires.set_ellipsize(3)
        self.lbl_hero_hires.set_max_width_chars(18)
        top_row.append(self.lbl_hero_hires)

        sp = Gtk.Box()
        sp.set_hexpand(True)
        top_row.append(sp)

        btn_tags = Gtk.Button(icon_name="document-edit-symbolic")
        btn_tags.add_css_class("trad-icon-btn")
        btn_tags.set_tooltip_text("Edit Track Tags & Cover Art")
        btn_tags.connect("clicked", lambda _b: self._open_tag_editor_for_current())
        top_row.append(btn_tags)

        self.btn_ab_loop = Gtk.Button(label="A-B")
        self.btn_ab_loop.add_css_class("trad-action-btn")
        self.btn_ab_loop.set_valign(Gtk.Align.CENTER)
        self.btn_ab_loop.set_tooltip_text("A-B Loop (click A, click B, click Clear)")
        self.btn_ab_loop.connect("clicked", self._on_ab_loop_clicked)
        top_row.append(self.btn_ab_loop)

        self.btn_close_right = Gtk.Button(icon_name="window-close-symbolic")
        self.btn_close_right.add_css_class("trad-icon-btn")
        self.btn_close_right.set_tooltip_text("Close Now Playing Drawer")
        self.btn_close_right.set_visible(False)
        self.btn_close_right.connect("clicked", lambda _b: self._set_right_panel_visible(False, save=False))
        top_row.append(self.btn_close_right)
        inner.append(top_row)

        # Scaled Cover Art (Square rounded or Rotating Vinyl Classic disc!)
        self.hero_art = ArtworkCanvas(size=172)
        self.hero_art.set_halign(Gtk.Align.CENTER)
        inner.append(self.hero_art)

        # Title + Artist + Heart row
        meta_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        meta_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        meta_col.set_hexpand(True)
        self.lbl_hero_title = Gtk.Label(label="Ready to Play", xalign=0)
        self.lbl_hero_title.add_css_class("trad-title-md")
        self.lbl_hero_title.set_ellipsize(3)
        self.lbl_hero_title.set_max_width_chars(20)
        self.lbl_hero_artist = Gtk.Label(label="Drop media or use ☰ menu", xalign=0)
        self.lbl_hero_artist.add_css_class("trad-subtitle")
        self.lbl_hero_artist.set_ellipsize(3)
        self.lbl_hero_artist.set_max_width_chars(22)
        meta_col.append(self.lbl_hero_title)
        meta_col.append(self.lbl_hero_artist)
        meta_row.append(meta_col)

        self.btn_hero_fav = Gtk.Button(icon_name="emblem-favorite-symbolic")
        self.btn_hero_fav.add_css_class("trad-icon-btn")
        self.btn_hero_fav.set_valign(Gtk.Align.CENTER)
        self.btn_hero_fav.set_tooltip_text("Like / Favorite")
        self.btn_hero_fav.connect("clicked", lambda _b: self._toggle_current_favorite())
        meta_row.append(self.btn_hero_fav)
        inner.append(meta_row)

        # Compact Live 48-Band FFT Spectrum Visualizer
        self.spectrum = SpectrumVisualizer(bands=48)
        self.spectrum.set_content_height(38)
        inner.append(self.spectrum)

        # Synced Lyrics / Up Next Queue Switcher
        side_tabs = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.btn_side_lyrics = Gtk.Button(label="Lyrics")
        self.btn_side_lyrics.add_css_class("trad-sub-pill")
        self.btn_side_lyrics.add_css_class("active")
        self.btn_side_lyrics.set_valign(Gtk.Align.CENTER)
        self.btn_side_lyrics.connect("clicked", lambda _b: self._switch_side_panel("lyrics"))

        self.btn_side_queue = Gtk.Button(label="Queue")
        self.btn_side_queue.add_css_class("trad-sub-pill")
        self.btn_side_queue.set_valign(Gtk.Align.CENTER)
        self.btn_side_queue.connect("clicked", lambda _b: self._switch_side_panel("queue"))

        sp2 = Gtk.Box()
        sp2.set_hexpand(True)

        btn_edit_lyrics = Gtk.Button(icon_name="document-edit-symbolic")
        btn_edit_lyrics.add_css_class("trad-icon-btn")
        btn_edit_lyrics.set_tooltip_text("Open .lrc Lyrics Editor")
        btn_edit_lyrics.connect("clicked", lambda _b: self._open_lyrics_editor())

        side_tabs.append(self.btn_side_lyrics)
        side_tabs.append(self.btn_side_queue)
        side_tabs.append(sp2)
        side_tabs.append(btn_edit_lyrics)
        inner.append(side_tabs)

        self.side_stack = Gtk.Stack()
        self.side_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.side_stack.set_vexpand(True)
        inner.append(self.side_stack)

        # Synced Lyrics Viewer (with Auto/YouTube source buttons + Live Sync Offset -0.5s/+0.5s!)
        lyrics_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        lyrics_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.lbl_lyrics_source = Gtk.Label(label="Auto-Lyrics", xalign=0)
        self.lbl_lyrics_source.add_css_class("trad-subtitle")
        self.lbl_lyrics_source.set_hexpand(True)
        self.lbl_lyrics_source.set_ellipsize(3)

        self.btn_auto_lyrics = Gtk.Button(label="Find")
        self.btn_auto_lyrics.add_css_class("trad-tiny-btn")
        self.btn_auto_lyrics.set_tooltip_text("Auto-find best synced lyrics (LRCLIB + YouTube)")
        self.btn_auto_lyrics.connect("clicked", lambda _b: self._trigger_auto_find_lyrics(force=True, source="auto"))

        self.btn_yt_lyrics = Gtk.Button(label="YT")
        self.btn_yt_lyrics.add_css_class("trad-tiny-btn")
        self.btn_yt_lyrics.set_tooltip_text("Fetch duration-matched synced lyrics directly from YouTube")
        self.btn_yt_lyrics.connect("clicked", lambda _b: self._trigger_auto_find_lyrics(force=True, source="youtube"))

        self.btn_save_lrc = Gtk.Button(label="Save")
        self.btn_save_lrc.add_css_class("trad-tiny-btn")
        self.btn_save_lrc.set_visible(False)
        self.btn_save_lrc.connect("clicked", self._on_save_loaded_lyrics_sidecar)

        lyrics_hdr.append(self.lbl_lyrics_source)
        lyrics_hdr.append(self.btn_auto_lyrics)
        lyrics_hdr.append(self.btn_yt_lyrics)
        lyrics_hdr.append(self.btn_save_lrc)
        lyrics_panel.append(lyrics_hdr)

        # Live Sync Timing Offset Row (fixes any intro delay on YouTube songs instantly!)
        self.lyrics_sync_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.lyrics_sync_row.set_visible(False)
        sync_lbl = Gtk.Label(label="Sync:", xalign=0)
        sync_lbl.add_css_class("trad-subtitle")
        btn_s_minus = Gtk.Button(label="-0.5s")
        btn_s_minus.add_css_class("trad-tiny-btn")
        btn_s_minus.set_tooltip_text("Delay lyrics by 0.5s")
        btn_s_minus.connect("clicked", lambda _b: self._adjust_lyrics_offset(-0.5))
        self.lbl_sync_offset = Gtk.Label(label="0.0s")
        self.lbl_sync_offset.add_css_class("trad-accent-text")
        self.lbl_sync_offset.set_hexpand(True)
        btn_s_plus = Gtk.Button(label="+0.5s")
        btn_s_plus.add_css_class("trad-tiny-btn")
        btn_s_plus.set_tooltip_text("Advance lyrics by 0.5s")
        btn_s_plus.connect("clicked", lambda _b: self._adjust_lyrics_offset(0.5))
        btn_s_reset = Gtk.Button(label="0")
        btn_s_reset.add_css_class("trad-tiny-btn")
        btn_s_reset.set_tooltip_text("Reset sync offset to 0.0s")
        btn_s_reset.connect("clicked", lambda _b: self._reset_lyrics_offset())
        for w in (sync_lbl, btn_s_minus, self.lbl_sync_offset, btn_s_plus, btn_s_reset):
            self.lyrics_sync_row.append(w)
        lyrics_panel.append(self.lyrics_sync_row)

        self.lyrics_scroll = Gtk.ScrolledWindow()
        self.lyrics_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.lyrics_scroll.set_min_content_height(96)
        self.lyrics_scroll.set_vexpand(True)
        self.lyrics_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.lyrics_box.set_margin_top(4)
        self.lyrics_box.set_margin_bottom(16)
        self.lyrics_scroll.set_child(self.lyrics_box)
        lyrics_panel.append(self.lyrics_scroll)
        self.side_stack.add_named(lyrics_panel, "lyrics")

        # Up Next Queue List
        q_sc = Gtk.ScrolledWindow()
        q_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        q_sc.set_min_content_height(96)
        q_sc.set_vexpand(True)
        self.queue_listbox = Gtk.ListBox()
        self.queue_listbox.add_css_class("trad-list")
        self.queue_listbox.connect("row-activated", self._on_queue_row_activated)
        q_sc.set_child(self.queue_listbox)
        self.side_stack.add_named(q_sc, "queue")

        self.side_stack.set_visible_child_name("lyrics")
        return pane

    def _build_player_dock(self) -> Gtk.Widget:
        dock = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        dock.add_css_class("trad-player-dock")

        # Left Mini Cover + Track Info (zero high min-width so window tiles down to ~460px cleanly!)
        self.dock_left_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.mini_art = ArtworkCanvas(size=38)
        self.dock_left_box.append(self.mini_art)

        self.dock_title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.dock_title_col.set_valign(Gtk.Align.CENTER)
        self.lbl_dock_title = Gtk.Label(label="No Media Playing", xalign=0)
        self.lbl_dock_title.add_css_class("trad-title-md")
        self.lbl_dock_title.set_ellipsize(3)
        self.lbl_dock_title.set_max_width_chars(14)
        self.lbl_dock_sub = Gtk.Label(label="Ready", xalign=0)
        self.lbl_dock_sub.add_css_class("trad-subtitle")
        self.lbl_dock_sub.set_ellipsize(3)
        self.lbl_dock_sub.set_max_width_chars(14)
        self.dock_title_col.append(self.lbl_dock_title)
        self.dock_title_col.append(self.lbl_dock_sub)
        self.dock_left_box.append(self.dock_title_col)

        lclick = Gtk.GestureClick.new()
        lclick.connect("pressed", self._on_dock_info_clicked)
        self.dock_left_box.add_controller(lclick)
        dock.append(self.dock_left_box)

        # Center Transport + Waveform Seekbar
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        center.set_hexpand(True)

        ctrl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ctrl_row.set_halign(Gtk.Align.CENTER)

        self.btn_dock_shuffle = Gtk.Button(icon_name="media-playlist-shuffle-symbolic")
        self.btn_dock_shuffle.add_css_class("trad-icon-btn")
        self.btn_dock_shuffle.connect("clicked", lambda _b: self.toggle_shuffle())

        btn_dprev = Gtk.Button(icon_name="media-skip-backward-symbolic")
        btn_dprev.add_css_class("trad-icon-btn")
        btn_dprev.connect("clicked", lambda _b: self.play_previous())

        self.btn_dock_play = Gtk.Button(icon_name="media-playback-start-symbolic")
        self.btn_dock_play.add_css_class("trad-mini-play-btn")
        self.btn_dock_play.connect("clicked", lambda _b: self.toggle_play_pause())

        btn_dnext = Gtk.Button(icon_name="media-skip-forward-symbolic")
        btn_dnext.add_css_class("trad-icon-btn")
        btn_dnext.connect("clicked", lambda _b: self.play_next())

        self.btn_dock_repeat = Gtk.Button(icon_name="media-playlist-repeat-symbolic")
        self.btn_dock_repeat.add_css_class("trad-icon-btn")
        self.btn_dock_repeat.connect("clicked", lambda _b: self.cycle_repeat_mode())

        for w in (self.btn_dock_shuffle, btn_dprev, self.btn_dock_play, btn_dnext, self.btn_dock_repeat):
            ctrl_row.append(w)
        center.append(ctrl_row)

        seek_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.lbl_dock_pos = Gtk.Label(label="0:00")
        self.lbl_dock_pos.add_css_class("trad-subtitle")
        self.dock_waveform = WaveformSeekBar(on_seek_fraction=self._on_seek_fraction)
        self.dock_waveform.set_content_height(24)
        self.dock_waveform.set_size_request(60, 24)
        self.lbl_dock_dur = Gtk.Label(label="0:00")
        self.lbl_dock_dur.add_css_class("trad-subtitle")
        seek_row.append(self.lbl_dock_pos)
        seek_row.append(self.dock_waveform)
        seek_row.append(self.lbl_dock_dur)
        center.append(seek_row)
        dock.append(center)

        # Right Utilities (adapts cleanly to half-screen!)
        right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        right.set_valign(Gtk.Align.CENTER)

        self.btn_lyrics_q = Gtk.Button(icon_name="audio-input-microphone-symbolic")
        self.btn_lyrics_q.add_css_class("trad-icon-btn")
        self.btn_lyrics_q.set_tooltip_text("Synced Lyrics")
        self.btn_lyrics_q.connect("clicked", self._on_quick_lyrics)
        right.append(self.btn_lyrics_q)

        self.btn_eq_quick = Gtk.Button(label="EQ")
        self.btn_eq_quick.add_css_class("trad-action-btn")
        self.btn_eq_quick.set_tooltip_text("Equalizer & 14 FX (Ctrl+E)")
        self.btn_eq_quick.connect("clicked", lambda _b: self.switch_tab("eq"))
        right.append(self.btn_eq_quick)

        self.btn_toggle_right = Gtk.Button(icon_name="sidebar-show-right-symbolic")
        self.btn_toggle_right.add_css_class("trad-icon-btn")
        self.btn_toggle_right.set_tooltip_text("Toggle Now Playing Panel")
        self.btn_toggle_right.connect("clicked", self._on_toggle_right_panel)
        right.append(self.btn_toggle_right)

        self.btn_mute = Gtk.Button(icon_name="audio-volume-high-symbolic")
        self.btn_mute.add_css_class("trad-icon-btn")
        self.btn_mute.connect("clicked", lambda _b: self.toggle_mute())
        right.append(self.btn_mute)

        self.vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.0, 0.02)
        self.vol_scale.set_draw_value(False)
        self.vol_scale.set_size_request(64, -1)
        self.vol_scale.set_value(min(1.0, self.engine.get_volume()))
        self.vol_scale.connect("value-changed", self._on_volume_changed)
        right.append(self.vol_scale)
        dock.append(right)

        return dock

    # ------------------------------------------------------------------
    # Auto-Hide Left-Edge Hover Drawer & Native Adw.Breakpoint Tiling
    # ------------------------------------------------------------------
    def toggle_library_drawer_pinned(self) -> None:
        self._drawer_pinned = not self._drawer_pinned
        self._cancel_drawer_hide()
        self.left_drawer_revealer.set_reveal_child(self._drawer_pinned)

    def _on_left_edge_enter(self, _ctrl, _x: float, _y: float) -> None:
        if self._is_fullscreen:
            return
        self._cancel_drawer_hide()
        self.left_drawer_revealer.set_reveal_child(True)

    def _on_drawer_enter(self, _ctrl, _x: float, _y: float) -> None:
        self._drawer_hover_inside = True
        self._cancel_drawer_hide()

    def _on_drawer_leave(self, _ctrl) -> None:
        self._drawer_hover_inside = False
        if not self._drawer_pinned:
            self._schedule_drawer_hide(320)

    def _schedule_drawer_hide(self, delay_ms: int) -> None:
        self._cancel_drawer_hide()
        self._drawer_hide_id = GLib.timeout_add(delay_ms, self._hide_drawer_if_unpinned)

    def _cancel_drawer_hide(self) -> None:
        if self._drawer_hide_id is not None:
            GLib.source_remove(self._drawer_hide_id)
            self._drawer_hide_id = None

    def _hide_drawer_if_unpinned(self) -> bool:
        self._drawer_hide_id = None
        if not self._drawer_pinned and not self._drawer_hover_inside:
            self.left_drawer_revealer.set_reveal_child(False)
        return False

    def _is_right_panel_showing(self) -> bool:
        if self._is_fullscreen:
            return False
        if self._is_compact_mode:
            return self.right_drawer_revealer.get_reveal_child()
        return self.main_paned.get_end_child() is not None

    def _apply_paned_position(self) -> bool:
        if self._is_compact_mode or self.main_paned.get_end_child() is None:
            return False
        pw = self.main_paned.get_width()
        if pw <= 0:
            pw = self.get_width()
        if pw > 300:
            target = max(320, pw - self._right_panel_width)
            self._updating_paned_pos = True
            self.main_paned.set_position(target)
            self._updating_paned_pos = False
        return False

    def _on_paned_position_changed(self, paned: Gtk.Paned, _pspec) -> None:
        if self._updating_paned_pos or self._is_compact_mode or paned.get_end_child() is None:
            return
        pw = paned.get_width()
        pos = paned.get_position()
        if pw > 400 and pos > 240:
            rw = max(210, min(460, pw - pos))
            if abs(rw - self._right_panel_width) >= 2:
                self._right_panel_width = rw

    def _sync_right_panel_host(self) -> None:
        """Mount right_pane in draggable Gtk.Paned (wide) or floating overlay drawer (tiled/compact)."""
        cur_parent = self.right_pane.get_parent()
        show_now = self._right_panel_visible and not self._is_fullscreen

        if self._is_compact_mode:
            # Compact / tiled: NEVER occupy split width — slide over as a floating overlay drawer on demand!
            if self.main_paned.get_end_child() is self.right_pane:
                self.main_paned.set_end_child(None)
            self.right_pane.set_margin_end(0)
            self.right_pane.set_margin_bottom(0)
            self.right_pane.set_size_request(256, 60)
            self.right_pane.add_css_class("trad-right-drawer")
            self.btn_close_right.set_visible(True)
            if self.right_drawer_revealer.get_child() is not self.right_pane:
                if cur_parent is not None and cur_parent is not self.right_drawer_revealer:
                    if hasattr(cur_parent, "set_child"):
                        cur_parent.set_child(None)
                self.right_drawer_revealer.set_child(self.right_pane)
            self.right_drawer_revealer.set_reveal_child(show_now)
        else:
            # Wide mode: side-by-side inside draggable Gtk.Paned!
            self.right_drawer_revealer.set_reveal_child(False)
            if self.right_drawer_revealer.get_child() is self.right_pane:
                self.right_drawer_revealer.set_child(None)
            self.right_pane.remove_css_class("trad-right-drawer")
            self.right_pane.set_margin_end(6)
            self.right_pane.set_margin_bottom(6)
            self.right_pane.set_size_request(210, 60)
            self.btn_close_right.set_visible(False)
            if show_now:
                if self.main_paned.get_end_child() is not self.right_pane:
                    self.main_paned.set_end_child(self.right_pane)
                GLib.idle_add(self._apply_paned_position)
            else:
                if self.main_paned.get_end_child() is self.right_pane:
                    self.main_paned.set_end_child(None)

        if self._is_right_panel_showing():
            self.btn_toggle_right.add_css_class("active")
        else:
            self.btn_toggle_right.remove_css_class("active")

    def _set_right_panel_visible(self, visible: bool, save: bool = False) -> None:
        self._right_panel_visible = visible
        if not self._is_compact_mode:
            self._user_hid_right_panel = not visible
            if save:
                self.settings.set("show_right_panel", visible)
        self._sync_right_panel_host()

    def _on_breakpoint_changed(self, _win, _pspec) -> None:
        """Single unified breakpoint handler — never suffers from Libadwaita mutually-exclusive unapply glitches!"""
        bp = self.get_current_breakpoint()
        if bp is self._bp_micro:
            tier = "micro"
        elif bp is self._bp_narrow:
            tier = "narrow"
        elif bp is self._bp_medium:
            tier = "medium"
        else:
            tier = "wide"
        self._apply_responsive_tier(tier)

    def _apply_responsive_tier(self, tier: str) -> None:
        if tier == self._responsive_tier:
            return
        prev_compact = self._is_compact_mode
        self._responsive_tier = tier

        compact = tier in ("medium", "narrow", "micro")
        narrow = tier in ("narrow", "micro")
        micro = tier == "micro"

        self._is_compact_mode = compact

        # Header & Toolbar progressive auto-hide (Spotify-style)
        self.btn_top_import.set_visible(not narrow)
        self.btn_sleep.set_visible(not narrow)
        self.music_sort.set_visible(not narrow)
        self.btn_top_eq.set_visible(not micro)
        self.global_search.set_visible(not micro)
        self.btn_shuffle_all.set_visible(not micro)

        # Bottom Dock progressive auto-hide
        self.btn_lyrics_q.set_visible(not narrow)
        self.btn_eq_quick.set_visible(not narrow)
        self.vol_scale.set_visible(not narrow)
        self.dock_title_col.set_visible(not narrow)
        self.btn_dock_shuffle.set_visible(not micro)
        self.btn_dock_repeat.set_visible(not micro)
        self.mini_art.set_visible(not micro)

        # Right panel: auto-collapse when entering tiled/compact mode; restore user preference when wide!
        if compact and not prev_compact:
            self._right_panel_visible = False
        elif not compact and prev_compact:
            self._right_panel_visible = not self._user_hid_right_panel

        self._sync_right_panel_host()
        self._update_tab_counts()

        if compact != prev_compact and self._active_tab == "music":
            self.refresh_music_view()

    def _sync_window_size_mode(self) -> None:
        """Keep responsive width tier & quarter-tile short-height mode 100% in sync with actual window geometry."""
        w = self.get_width()
        h = self.get_height()
        if w > 0 and w != self._last_layout_width:
            self._last_layout_width = w
            if w <= 500:
                tier = "micro"
            elif w <= 720:
                tier = "narrow"
            elif w <= 900:
                tier = "medium"
            else:
                tier = "wide"
            self._apply_responsive_tier(tier)

        if h > 0 and h != self._last_measured_h:
            self._last_measured_h = h
            short = h <= 470
            if short != self._is_short_height:
                self._is_short_height = short
                if short:
                    self._outer_box.add_css_class("trad-short-window")
                else:
                    self._outer_box.remove_css_class("trad-short-window")
                if self._quick_picks_widget is not None:
                    self._quick_picks_widget.set_visible(not short)

    # ------------------------------------------------------------------
    # Preferences Window & Online Media Importer (YouTube / Spotify / More)
    # ------------------------------------------------------------------
    def open_preferences(self, section: str = "appearance") -> None:
        if self._prefs_window is None:
            self._prefs_window = PreferencesWindow(
                parent=self,
                settings=self.settings,
                library=self.library,
                on_theme_changed=self.apply_theme,
                on_scan_paths=self.scan_paths,
                on_library_changed=self.refresh_all_views,
                on_status=self._set_status,
            )
        self._prefs_window.open_section(section)

    def open_import_dialog(self) -> None:
        ImportMediaDialog(self, self.settings, self._on_media_imported).present()

    def _on_media_imported(self, file_paths: list[str], playlist_name: str, autoplay: bool) -> None:
        def worker() -> None:
            audios, videos = self.library.ingest_paths(file_paths)
            created_items = audios + videos
            if playlist_name and created_items:
                pid = self.library.create_playlist(playlist_name)
                for it in created_items:
                    self.library.add_to_playlist(pid, it.id)

            def done() -> bool:
                self.refresh_all_views()
                self._set_status(
                    f"Imported {len(created_items)} item(s)"
                    + (f" into playlist '{playlist_name}'" if playlist_name else "")
                )
                if autoplay and created_items:
                    if videos and not audios:
                        self.play_queue(videos, 0)
                    elif audios:
                        self.play_queue(audios, 0)
                    else:
                        self.play_queue(created_items, 0)
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _show_about_dialog(self) -> None:
        dlg = Adw.AboutDialog(
            application_name=APP_NAME,
            version="1.0.0",
            comments="Native Linux Media Player with Trad 12/20-Band EQ, 14 Live DSP Effects, 8 Chameleon Themes, Auto-Synced Lyrics & Online Importer.",
            application_icon="trad-media-player",
        )
        dlg.present(self)

    # ------------------------------------------------------------------
    # Auto-Scan on Startup (Silent, Non-Blocking Background Diff Scan)
    # ------------------------------------------------------------------
    def _trigger_startup_auto_scan(self) -> bool:
        self._on_manual_rescan(silent=True)
        return False

    def _on_manual_rescan(self, silent: bool = False) -> None:
        folders = list(self.settings.get("watched_folders", []) or [])
        existing = [f for f in folders if Path(f).exists()]
        if existing:
            self.scan_paths(existing, silent=silent)
        elif not silent:
            self._set_status("No watched folders yet — add folders in ☰ Menu → Preferences → Library.")

    def scan_paths(self, paths: list[str], silent: bool = False) -> None:
        if self._scan_in_progress:
            return
        self._scan_in_progress = True
        self.lbl_scan_badge.set_label("Syncing…")
        self.lbl_scan_badge.set_visible(True)

        def on_done(audios: list[MediaItem], videos: list[MediaItem]) -> None:
            removed = self.library.remove_missing_files()
            GLib.idle_add(self._on_scan_finished, audios, videos, False, silent, removed)

        self.library.scan_folders_async(paths, progress_cb=None, done_cb=on_done)

    def _on_scan_finished(
        self,
        audios: list[MediaItem],
        videos: list[MediaItem],
        autoplay: bool,
        silent: bool = False,
        removed: int = 0,
    ) -> bool:
        self._scan_in_progress = False
        self.lbl_scan_badge.set_visible(False)
        self.refresh_all_views()

        if self.current_item is None and audios:
            self.queue = audios
            self.queue_index = 0
            self._display_item_metadata(audios[0], auto_load=False)

        if not silent:
            self._set_status(
                f"Library updated: {len(audios)} music track(s), {len(videos)} video(s)"
                + (f" ({removed} missing cleaned)" if removed else "")
            )
        if autoplay:
            if audios and not videos:
                self.play_queue(audios, 0)
            elif videos and not audios:
                self.play_queue(videos, 0)
            elif audios:
                self.play_queue(audios, 0)
        return False

    # ------------------------------------------------------------------
    # Drag & Drop + Keyboard Shortcuts
    # ------------------------------------------------------------------
    def _setup_drag_and_drop(self) -> None:
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("enter", self._on_drag_enter)
        drop.connect("leave", self._on_drag_leave)
        drop.connect("drop", self._on_files_dropped)
        self.add_controller(drop)

    def _on_drag_enter(self, _target, _x: float, _y: float) -> Gdk.DragAction:
        self.drop_banner.set_visible(True)
        return Gdk.DragAction.COPY

    def _on_drag_leave(self, _target) -> None:
        self.drop_banner.set_visible(False)

    def _on_files_dropped(self, _target, value, _x: float, _y: float) -> bool:
        self.drop_banner.set_visible(False)
        if not isinstance(value, Gdk.FileList):
            return False
        paths = [gf.get_path() for gf in value.get_files() if gf.get_path()]
        if not paths:
            return False
        self.ingest_and_play_dropped_paths(paths)
        return True

    def ingest_and_play_dropped_paths(self, paths: list[str], autoplay: bool = True) -> None:
        folders = list(self.settings.get("watched_folders", []) or [])
        added_folder = False
        for p in paths:
            if Path(p).is_dir() and p not in folders:
                folders.append(p)
                added_folder = True
        if added_folder:
            self.settings.set("watched_folders", folders)
            if self._prefs_window is not None:
                self._prefs_window.panel.sync_from_settings()

        self.lbl_scan_badge.set_label("Adding…")
        self.lbl_scan_badge.set_visible(True)

        def on_done(audios: list[MediaItem], videos: list[MediaItem]) -> None:
            GLib.idle_add(self._on_scan_finished, audios, videos, autoplay, False, 0)

        self.library.scan_folders_async(paths, progress_cb=None, done_cb=on_done)

    def _setup_keyboard_shortcuts(self) -> None:
        key_ctrl = Gtk.EventControllerKey.new()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        focus = self.get_focus()
        if isinstance(focus, (Gtk.Text, Gtk.Entry, Gtk.SearchEntry, Gtk.TextView)):
            return False
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl and keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.quit_app()
            return True
        if ctrl and keyval in (Gdk.KEY_i, Gdk.KEY_I):
            self.open_import_dialog()
            return True
        if ctrl and keyval in (Gdk.KEY_e, Gdk.KEY_E):
            self.switch_tab("eq")
            return True
        if ctrl and keyval in (Gdk.KEY_comma, Gdk.KEY_t, Gdk.KEY_T):
            self.open_preferences("appearance")
            return True
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.global_search.grab_focus()
            return True
        if keyval == Gdk.KEY_space:
            self.toggle_play_pause()
            return True
        if keyval == Gdk.KEY_Right:
            self.engine.seek_relative(5.0)
            return True
        if keyval == Gdk.KEY_Left:
            self.engine.seek_relative(-5.0)
            return True
        if keyval == Gdk.KEY_Up:
            self.vol_scale.set_value(min(1.0, self.vol_scale.get_value() + 0.05))
            return True
        if keyval == Gdk.KEY_Down:
            self.vol_scale.set_value(max(0.0, self.vol_scale.get_value() - 0.05))
            return True
        if keyval in (Gdk.KEY_m, Gdk.KEY_M):
            self.toggle_mute()
            return True
        if keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.toggle_video_fullscreen()
            return True
        if keyval == Gdk.KEY_Escape:
            if self._is_fullscreen:
                self.toggle_video_fullscreen()
                return True
            if self._is_compact_mode and self.right_drawer_revealer.get_reveal_child():
                self._set_right_panel_visible(False, save=False)
                return True
            if self.left_drawer_revealer.get_reveal_child():
                self._drawer_pinned = False
                self.left_drawer_revealer.set_reveal_child(False)
                return True
        return False

    # ------------------------------------------------------------------
    # Theme & Chameleon Engine (All 8 Themes + Auto Day/Night)
    # ------------------------------------------------------------------
    def apply_theme(self) -> None:
        active_tid = resolve_active_theme_id(
            self.settings.get("theme_id", "chameleon_dark"),
            bool(self.settings.get("auto_day_night", False)),
            self.settings.get("day_theme_id", "chameleon_light"),
            self.settings.get("night_theme_id", "chameleon_dark"),
            int(self.settings.get("day_start_hour", 7)),
            int(self.settings.get("night_start_hour", 19)),
        )
        chameleon = bool(self.settings.get("chameleon_enabled", True))
        self._palette = build_palette(active_tid, self._cover_colors, chameleon_enabled=chameleon)

        show_vis = bool(self.settings.get("show_visualizer", True))
        show_hi = bool(self.settings.get("show_hires_badge", True))
        show_rp = bool(self.settings.get("show_right_panel", True))
        self.spectrum.set_visible(show_vis)
        self.lbl_hero_hires.set_visible(show_hi)
        if not self._is_fullscreen and not self._is_compact_mode:
            self._set_right_panel_visible(show_rp, save=False)
        else:
            self._sync_right_panel_host()

        sig = (active_tid, self._palette.accent, self._palette.secondary, self._palette.spec.is_dark)
        if sig != self._last_theme_signature:
            self._last_theme_signature = sig
            sm = Adw.StyleManager.get_default()
            sm.set_color_scheme(
                Adw.ColorScheme.FORCE_DARK if self._palette.spec.is_dark else Adw.ColorScheme.FORCE_LIGHT
            )
            css = generate_gtk_css(self._palette)
            display = Gdk.Display.get_default()
            if display is not None:
                if self._css_provider is not None:
                    Gtk.StyleContext.remove_provider_for_display(display, self._css_provider)
                new_provider = Gtk.CssProvider()
                new_provider.load_from_data(css.encode("utf-8"))
                Gtk.StyleContext.add_provider_for_display(
                    display, new_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
                )
                self._css_provider = new_provider

        self.dock_waveform.set_palette(self._palette)
        self.spectrum.set_palette(self._palette)
        self.hero_art.set_palette(self._palette)
        self.mini_art.set_palette(self._palette)
        self.eq_studio.set_palette(self._palette)
        if self._prefs_window is not None:
            self._prefs_window.panel.sync_from_settings()

    def _on_tod_check(self) -> bool:
        if self.settings.get("auto_day_night", False):
            self.apply_theme()
        return True

    # ------------------------------------------------------------------
    # Navigation & Unified Search
    # ------------------------------------------------------------------
    def _highlight_nav(self, active_key: str) -> None:
        for k, btn in self._nav_buttons.items():
            if k == active_key:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    def _go_music(self, subview: str) -> None:
        self.switch_tab("music")
        self._set_music_subview(subview)
        if not self._drawer_pinned:
            self.left_drawer_revealer.set_reveal_child(False)

    def _go_videos(self, subview: str) -> None:
        self.switch_tab("videos")
        self._set_video_subview(subview)
        if not self._drawer_pinned:
            self.left_drawer_revealer.set_reveal_child(False)

    def switch_tab(self, tab_id: str) -> None:
        if tab_id in ("settings", "themes"):
            self.open_preferences("appearance")
            return
        if tab_id == "now_playing":
            self._set_right_panel_visible(True, save=False)
            return

        self._active_tab = tab_id
        self.main_stack.set_visible_child_name(tab_id)

        for tid, btn in self._tab_buttons.items():
            if tid == tab_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

        if tab_id == "eq":
            self.btn_top_eq.add_css_class("active")
            self._highlight_nav("eq")
        else:
            self.btn_top_eq.remove_css_class("active")
            if tab_id == "music":
                self._highlight_nav(f"music_{self._music_subview}")
            elif tab_id == "videos":
                self._highlight_nav(f"videos_{self._video_subview}")

    def _on_global_search_changed(self, _entry) -> None:
        if self._search_debounce_id is not None:
            GLib.source_remove(self._search_debounce_id)
        self._search_debounce_id = GLib.timeout_add(140, self._apply_debounced_search)

    def _apply_debounced_search(self) -> bool:
        self._search_debounce_id = None
        if self._active_tab == "videos":
            self.refresh_videos_view()
        else:
            if self._active_tab != "music":
                self.switch_tab("music")
            self.refresh_music_view()
        return False

    def _update_tab_counts(self) -> None:
        a_cnt, v_cnt = self.library.get_counts()
        compact_lbl = self._responsive_tier == "micro"
        self._tab_buttons["music"].set_label("Music" if (compact_lbl or not a_cnt) else f"Music ({a_cnt})")
        self._tab_buttons["videos"].set_label("Videos" if (compact_lbl or not v_cnt) else f"Videos ({v_cnt})")
        if "music_tracks" in self._nav_buttons:
            self._nav_buttons["music_tracks"]._nav_label.set_label(f"Music ({a_cnt})" if a_cnt else "Music")  # type: ignore[attr-defined]
        if "videos_all" in self._nav_buttons:
            self._nav_buttons["videos_all"]._nav_label.set_label(f"All Videos ({v_cnt})" if v_cnt else "All Videos")  # type: ignore[attr-defined]

    def refresh_all_views(self) -> None:
        self._update_tab_counts()
        self._refresh_sidebar_playlists()
        self.refresh_music_view()
        self.refresh_videos_view()
        self._refresh_queue_view()

    def _refresh_sidebar_playlists(self) -> None:
        self._clear_box(self.sidebar_playlists_box)
        pls = self.library.list_playlists()
        if not pls:
            hint = Gtk.Label(label="No playlists yet", xalign=0)
            hint.add_css_class("trad-subtitle")
            hint.set_margin_start(10)
            hint.set_margin_top(4)
            self.sidebar_playlists_box.append(hint)
            return
        for pl in pls:
            b = Gtk.Button()
            b.add_css_class("trad-nav-item")
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ic = Gtk.Image.new_from_icon_name("view-list-symbolic")
            ic.set_pixel_size(14)
            lbl = Gtk.Label(label=f"{pl['name']} ({pl['cnt']})", xalign=0)
            lbl.set_hexpand(True)
            lbl.set_ellipsize(3)
            hb.append(ic)
            hb.append(lbl)
            b.set_child(hb)
            b.connect("clicked", lambda _b, pid=pl["id"], nm=pl["name"]: self._open_playlist_from_sidebar(pid, nm))
            self.sidebar_playlists_box.append(b)

    def _open_playlist_from_sidebar(self, pid: int, name: str) -> None:
        self.switch_tab("music")
        self._open_playlist(pid, name)

    # ------------------------------------------------------------------
    # Music Views
    # ------------------------------------------------------------------
    def _set_music_subview(self, subview: str) -> None:
        self._music_subview = subview
        self._music_filter_field = None
        self._music_filter_value = None
        self._active_playlist_id = None
        for sid, btn in self._music_sub_btns.items():
            if sid == subview:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
        self._highlight_nav(f"music_{subview}")
        self.playlist_bar.set_visible(subview == "playlists")
        self.refresh_music_view()

    def _clear_music_filter(self, _btn) -> None:
        self._music_filter_field = None
        self._music_filter_value = None
        self._active_playlist_id = None
        self.refresh_music_view()

    @staticmethod
    def _clear_box(box: Gtk.Box) -> None:
        while child := box.get_first_child():
            box.remove(child)

    def refresh_music_view(self) -> None:
        self._clear_box(self.music_content_box)
        search = self.global_search.get_text().strip()
        sort_keys = ["title", "artist", "album", "duration", "recent", "plays", "year"]
        sort_by = sort_keys[min(len(sort_keys) - 1, self.music_sort.get_selected())]

        if self._music_filter_field and self._music_filter_value:
            self.music_crumb_bar.set_visible(True)
            label_val = (
                Path(self._music_filter_value).name
                if self._music_filter_field == "folder"
                else self._music_filter_value
            )
            self.lbl_music_crumb.set_label(f"{self._music_filter_field.title()}: {label_val}")
            items = self.library.list_items(
                "audio", search=search, sort_by=sort_by, **{self._music_filter_field: self._music_filter_value}
            )
            self._render_music_track_list(items, show_quick_picks=False)
            return

        if self._active_playlist_id is not None:
            self.music_crumb_bar.set_visible(True)
            items = self.library.get_playlist_items(self._active_playlist_id)
            self._render_music_track_list(items, show_quick_picks=False)
            return

        self.music_crumb_bar.set_visible(False)

        if self._music_subview in ("tracks", "favorites"):
            items = self.library.list_items(
                "audio",
                search=search,
                sort_by=sort_by,
                favorites_only=(self._music_subview == "favorites"),
            )
            self._render_music_track_list(
                items,
                show_quick_picks=(self._music_subview == "tracks" and not search),
            )
        elif self._music_subview == "playlists":
            self._render_playlists_list()
        elif self._music_subview in ("albums", "artists", "folders", "genres"):
            field_map = {"albums": "album", "artists": "artist", "folders": "folder", "genres": "genre"}
            self._render_music_groups(field_map[self._music_subview], search)

    def _render_quick_picks(self, items: list[MediaItem]) -> None:
        albums = self.library.list_groups("audio", "album")
        tiles = albums[:6] if len(albums) >= 2 else []
        if not tiles and len(items) < 2:
            return

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(3)
        flow.set_column_spacing(8)
        flow.set_row_spacing(6)
        flow.set_homogeneous(True)

        if tiles:
            for g in tiles:
                btn = Gtk.Button()
                btn.add_css_class("trad-quick-tile")
                hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                art = make_async_picture(g["cover_path"], 44, 44, radius=6)
                hb.append(art)
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
                col.set_valign(Gtk.Align.CENTER)
                col.set_hexpand(True)
                nl = Gtk.Label(label=g["name"], xalign=0)
                nl.add_css_class("trad-title-md")
                nl.set_ellipsize(3)
                sl = Gtk.Label(label=f"{g['count']} tracks", xalign=0)
                sl.add_css_class("trad-subtitle")
                col.append(nl)
                col.append(sl)
                hb.append(col)
                btn.set_child(hb)
                btn.connect("clicked", lambda _b, alb=g["name"]: self._drill_into_music_group("album", alb))
                flow.append(btn)
        else:
            for idx, it in enumerate(items[:6]):
                btn = Gtk.Button()
                btn.add_css_class("trad-quick-tile")
                hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                art = make_async_picture(it.cover_path, 44, 44, radius=6)
                hb.append(art)
                nl = Gtk.Label(label=it.title, xalign=0)
                nl.add_css_class("trad-title-md")
                nl.set_ellipsize(3)
                nl.set_hexpand(True)
                hb.append(nl)
                btn.set_child(hb)
                btn.connect("clicked", lambda _b, q=items, i=idx: self.play_queue(q, i))
                flow.append(btn)

        self._quick_picks_widget = flow
        flow.set_visible(not self._is_short_height)
        self.music_content_box.append(flow)

    def _render_music_track_list(self, items: list[MediaItem], show_quick_picks: bool = False) -> None:
        if not items:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            empty.set_halign(Gtk.Align.CENTER)
            empty.set_margin_top(50)
            l1 = Gtk.Label(label="Your Music Library is Ready")
            l1.add_css_class("trad-title-lg")
            l2 = Gtk.Label(label="Drag & drop audio files/folders, import from YouTube/Spotify, or add folders in ☰ Preferences.")
            l2.add_css_class("trad-subtitle")
            l2.set_wrap(True)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_halign(Gtk.Align.CENTER)
            b1 = Gtk.Button(label="Import from URL / Spotify / YouTube")
            b1.add_css_class("trad-primary-btn")
            b1.connect("clicked", lambda _b: self.open_import_dialog())
            b2 = Gtk.Button(label="Library Preferences")
            b2.add_css_class("trad-action-btn")
            b2.connect("clicked", lambda _b: self.open_preferences("library"))
            row.append(b1)
            row.append(b2)
            empty.append(l1)
            empty.append(l2)
            empty.append(row)
            self.music_content_box.append(empty)
            return

        if show_quick_picks:
            self._render_quick_picks(items)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        hdr.add_css_class("trad-track-header")
        h_num = Gtk.Label(label="#", xalign=0.5)
        h_num.set_width_chars(3)
        h_title = Gtk.Label(label="TITLE", xalign=0)
        h_title.set_hexpand(True)
        h_dur = Gtk.Label(label="TIME", xalign=1)
        h_dur.set_width_chars(9)
        hdr.append(h_num)
        hdr.append(h_title)
        if not self._is_compact_mode:
            h_alb = Gtk.Label(label="ALBUM", xalign=0)
            h_alb.set_width_chars(12)
            hdr.append(h_alb)
        hdr.append(h_dur)
        self.music_content_box.append(hdr)

        lb = Gtk.ListBox()
        lb.add_css_class("trad-list")
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._track_row_widgets.clear()
        self._highlighted_media_id = self.current_item.id if self.current_item else None

        for idx, item in enumerate(items):
            row = Gtk.ListBoxRow()
            is_playing_row = bool(self.current_item and self.current_item.id == item.id)
            if is_playing_row:
                row.add_css_class("playing-row")

            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hb.set_margin_top(2)
            hb.set_margin_bottom(2)

            num_lbl = Gtk.Label(label="▶" if is_playing_row else f"{idx + 1}", xalign=0.5)
            num_lbl.add_css_class("trad-accent-text" if is_playing_row else "trad-subtitle")
            num_lbl.set_width_chars(3)
            hb.append(num_lbl)

            thumb = make_async_picture(item.cover_path, 38, 38, radius=6)
            hb.append(thumb)

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            vbox.set_hexpand(True)
            vbox.set_valign(Gtk.Align.CENTER)
            t = Gtk.Label(label=item.title, xalign=0)
            t.add_css_class("trad-accent-text" if is_playing_row else "trad-title-md")
            t.set_ellipsize(3)
            s = Gtk.Label(label=item.artist, xalign=0)
            s.add_css_class("trad-subtitle")
            s.set_ellipsize(3)
            vbox.append(t)
            vbox.append(s)
            hb.append(vbox)

            if not self._is_compact_mode:
                alb_lbl = Gtk.Label(label=item.album, xalign=0)
                alb_lbl.add_css_class("trad-subtitle")
                alb_lbl.set_width_chars(12)
                alb_lbl.set_max_width_chars(14)
                alb_lbl.set_ellipsize(3)
                alb_lbl.set_valign(Gtk.Align.CENTER)
                hb.append(alb_lbl)

            bfav = Gtk.Button(
                icon_name="starred-symbolic" if item.favorite else "non-starred-symbolic"
            )
            bfav.add_css_class("trad-icon-btn")
            if item.favorite:
                bfav.add_css_class("active")
            bfav.connect("clicked", lambda _b, it=item: self._toggle_item_favorite(it))
            hb.append(bfav)

            dur = Gtk.Label(label=format_duration(item.duration), xalign=1)
            dur.add_css_class("trad-subtitle")
            dur.set_valign(Gtk.Align.CENTER)
            dur.set_width_chars(5)
            hb.append(dur)

            row.set_child(hb)
            row._media_index = idx  # type: ignore[attr-defined]
            self._track_row_widgets[item.id] = (row, num_lbl, t, idx + 1)
            lb.append(row)

        lb.connect("row-activated", lambda _lb, r, q=items: self.play_queue(q, getattr(r, "_media_index", 0)))
        self.music_content_box.append(lb)

    def _update_playing_row_highlight(self, new_id: int | None) -> None:
        """O(1) playing-row highlight swap — zero list tear-down or widget rebuild on song changes!"""
        old_id = self._highlighted_media_id
        if old_id == new_id:
            return
        if old_id is not None and old_id in self._track_row_widgets:
            row, num_lbl, t_lbl, num_val = self._track_row_widgets[old_id]
            row.remove_css_class("playing-row")
            num_lbl.set_label(str(num_val))
            num_lbl.remove_css_class("trad-accent-text")
            num_lbl.add_css_class("trad-subtitle")
            t_lbl.remove_css_class("trad-accent-text")
            t_lbl.add_css_class("trad-title-md")
        if new_id is not None and new_id in self._track_row_widgets:
            row, num_lbl, t_lbl, _ = self._track_row_widgets[new_id]
            row.add_css_class("playing-row")
            num_lbl.set_label("▶")
            num_lbl.remove_css_class("trad-subtitle")
            num_lbl.add_css_class("trad-accent-text")
            t_lbl.remove_css_class("trad-title-md")
            t_lbl.add_css_class("trad-accent-text")
        self._highlighted_media_id = new_id

    def _render_music_groups(self, field: str, search: str) -> None:
        groups = self.library.list_groups("audio", field)
        if search:
            sl = search.lower()
            groups = [g for g in groups if sl in g["name"].lower() or sl in g["subtitle"].lower()]
        if not groups:
            lbl = Gtk.Label(label=f"No {field}s in library yet.")
            lbl.add_css_class("trad-subtitle")
            lbl.set_margin_top(40)
            self.music_content_box.append(lbl)
            return

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)
        flow.set_homogeneous(True)

        for g in groups:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.add_css_class("trad-album-card")

            art = make_async_picture(g["cover_path"], 120, 120, radius=10)
            art.set_halign(Gtk.Align.CENTER)
            card.append(art)

            display_name = Path(g["name"]).name if field == "folder" else g["name"]
            nl = Gtk.Label(label=display_name, xalign=0)
            nl.add_css_class("trad-title-md")
            nl.set_ellipsize(3)
            ml = Gtk.Label(label=f"{g['count']} tracks • {format_duration(g['duration'])}", xalign=0)
            ml.add_css_class("trad-subtitle")
            card.append(nl)
            card.append(ml)

            click = Gtk.GestureClick.new()
            click.connect("pressed", lambda _g, _n, _x, _y, f=field, v=g["name"]: self._drill_into_music_group(f, v))
            card.add_controller(click)
            flow.append(card)

        self.music_content_box.append(flow)

    def _drill_into_music_group(self, field: str, value: str) -> None:
        self._music_filter_field = field
        self._music_filter_value = value
        self.refresh_music_view()

    def _render_playlists_list(self) -> None:
        pls = self.library.list_playlists()
        if not pls:
            lbl = Gtk.Label(label="Create a playlist above, or import a Spotify/YouTube playlist via Import URL.")
            lbl.add_css_class("trad-subtitle")
            lbl.set_margin_top(36)
            self.music_content_box.append(lbl)
            return

        lb = Gtk.ListBox()
        lb.add_css_class("trad-list")
        for pl in pls:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_margin_top(5)
            row.set_margin_bottom(5)
            nl = Gtk.Label(label=pl["name"], xalign=0)
            nl.add_css_class("trad-title-md")
            nl.set_hexpand(True)
            cl = Gtk.Label(label=f"{pl['cnt']} items")
            cl.add_css_class("trad-badge")
            bopen = Gtk.Button(label="Open")
            bopen.add_css_class("trad-action-btn")
            bopen.connect("clicked", lambda _b, pid=pl["id"], nm=pl["name"]: self._open_playlist(pid, nm))
            badd = Gtk.Button(label="+ Playing")
            badd.add_css_class("trad-action-btn")
            badd.connect("clicked", lambda _b, pid=pl["id"]: self._add_current_to_playlist(pid))
            bdel = Gtk.Button(label="Delete")
            bdel.add_css_class("trad-action-btn")
            bdel.connect("clicked", lambda _b, pid=pl["id"]: self._delete_playlist(pid))
            for w in (nl, cl, bopen, badd, bdel):
                row.append(w)
            lb.append(row)
        self.music_content_box.append(lb)

    # ------------------------------------------------------------------
    # Videos Tab Views & YouTube-Style Fullscreen Hover OSD
    # ------------------------------------------------------------------
    def _set_video_subview(self, subview: str) -> None:
        self._video_subview = subview
        self._video_filter_folder = None
        for sid, btn in self._video_sub_btns.items():
            if sid == subview:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
        self._highlight_nav(f"videos_{subview}")
        if subview == "theater":
            self.video_stack.set_visible_child_name("theater")
        else:
            self.video_stack.set_visible_child_name("browser")
            self.refresh_videos_view()

    def _clear_video_filter(self, _btn) -> None:
        self._video_filter_folder = None
        self.refresh_videos_view()

    def refresh_videos_view(self) -> None:
        self._clear_box(self.video_content_box)
        search = self.global_search.get_text().strip()

        if self._video_subview == "folders" and not self._video_filter_folder:
            self.video_crumb_bar.set_visible(False)
            groups = self.library.list_groups("video", "folder")
            if not groups:
                self._render_empty_videos()
                return
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_min_children_per_line(2)
            flow.set_max_children_per_line(3)
            flow.set_column_spacing(10)
            flow.set_row_spacing(10)
            for g in groups:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                card.add_css_class("trad-video-card")
                thumb = make_async_picture(g["cover_path"], 210, 118, radius=8, fallback_icon="video-x-generic-symbolic")
                card.append(thumb)
                nl = Gtk.Label(label=Path(g["name"]).name, xalign=0)
                nl.add_css_class("trad-title-md")
                ml = Gtk.Label(label=f"{g['count']} videos • {format_duration(g['duration'])}", xalign=0)
                ml.add_css_class("trad-subtitle")
                card.append(nl)
                card.append(ml)
                click = Gtk.GestureClick.new()
                click.connect("pressed", lambda _g, _n, _x, _y, fld=g["name"]: self._open_video_folder(fld))
                card.add_controller(click)
                flow.append(card)
            self.video_content_box.append(flow)
            return

        if self._video_filter_folder:
            self.video_crumb_bar.set_visible(True)
            self.lbl_video_crumb.set_label(f"Folder: {Path(self._video_filter_folder).name}")
        else:
            self.video_crumb_bar.set_visible(False)

        videos = self.library.list_items(
            "video",
            search=search,
            sort_by="title",
            favorites_only=(self._video_subview == "favorites"),
            folder=self._video_filter_folder,
        )
        if not videos:
            self._render_empty_videos()
            return

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(3)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)
        flow.set_homogeneous(True)

        for idx, vid in enumerate(videos):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.add_css_class("trad-video-card")

            ov = Gtk.Overlay()
            thumb = make_async_picture(vid.cover_path, 215, 121, radius=8, fallback_icon="video-x-generic-symbolic")
            ov.set_child(thumb)

            res_lbl = Gtk.Label(label=vid.resolution_label)
            res_lbl.add_css_class("trad-video-badge")
            res_lbl.set_halign(Gtk.Align.START)
            res_lbl.set_valign(Gtk.Align.START)
            res_lbl.set_margin_top(6)
            res_lbl.set_margin_start(6)
            ov.add_overlay(res_lbl)

            dur_lbl = Gtk.Label(label=format_duration(vid.duration))
            dur_lbl.add_css_class("trad-video-badge")
            dur_lbl.set_halign(Gtk.Align.END)
            dur_lbl.set_valign(Gtk.Align.END)
            dur_lbl.set_margin_bottom(6)
            dur_lbl.set_margin_end(6)
            ov.add_overlay(dur_lbl)
            card.append(ov)

            tl = Gtk.Label(label=vid.title, xalign=0)
            tl.add_css_class("trad-title-md")
            tl.set_ellipsize(3)
            card.append(tl)

            ml = Gtk.Label(label=vid.hires_badge, xalign=0)
            ml.add_css_class("trad-subtitle")
            ml.set_ellipsize(3)
            card.append(ml)

            act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bplay = Gtk.Button(label="Play")
            bplay.add_css_class("trad-primary-btn")
            bplay.set_hexpand(True)
            bplay.connect("clicked", lambda _b, q=videos, i=idx: self.play_queue(q, i))
            bfav = Gtk.Button(icon_name="starred-symbolic" if vid.favorite else "non-starred-symbolic")
            bfav.add_css_class("trad-icon-btn")
            bfav.connect("clicked", lambda _b, it=vid: self._toggle_item_favorite(it))
            act.append(bplay)
            act.append(bfav)
            card.append(act)

            flow.append(card)

        self.video_content_box.append(flow)

    def _render_empty_videos(self) -> None:
        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        empty.set_halign(Gtk.Align.CENTER)
        empty.set_margin_top(50)
        l1 = Gtk.Label(label="No Videos Found Yet")
        l1.add_css_class("trad-title-lg")
        l2 = Gtk.Label(label="Drag & drop videos here, download from YouTube, or configure folders in ☰ Preferences.")
        l2.add_css_class("trad-subtitle")
        btn = Gtk.Button(label="Import Video from URL")
        btn.add_css_class("trad-primary-btn")
        btn.set_halign(Gtk.Align.CENTER)
        btn.connect("clicked", lambda _b: self.open_import_dialog())
        empty.append(l1)
        empty.append(l2)
        empty.append(btn)
        self.video_content_box.append(empty)

    def _open_video_folder(self, folder: str) -> None:
        self._video_filter_folder = folder
        self.refresh_videos_view()

    def toggle_video_fullscreen(self) -> None:
        self._is_fullscreen = not self._is_fullscreen
        if self._is_fullscreen:
            self.switch_tab("videos")
            self._set_video_subview("theater")
            # Hide EVERY chrome bar + left drawer for true YouTube-style 100% edge-to-edge cinema fullscreen!
            self.header_bar.set_visible(False)
            self.status_bar.set_visible(False)
            self.left_edge_zone.set_visible(False)
            self.left_drawer_revealer.set_reveal_child(False)
            self._sync_right_panel_host()
            self.player_dock.set_visible(False)
            self.video_toolbar.set_visible(False)
            self.video_ctrl_bar.set_visible(False)

            self.workspace_box.set_margin_start(0)
            self.workspace_box.set_margin_end(0)
            self.workspace_box.set_margin_bottom(0)
            self.video_tab_box.set_margin_top(0)
            self.video_tab_box.set_margin_bottom(0)
            self.video_tab_box.set_margin_start(0)
            self.video_tab_box.set_margin_end(0)
            self.main_card.remove_css_class("trad-main-pane")
            self.main_card.add_css_class("trad-fullscreen-stage")
            self.stage_overlay.remove_css_class("trad-video-stage")
            self.stage_overlay.add_css_class("trad-fullscreen-stage")

            self.fullscreen()
            self._show_fullscreen_osd(auto_hide=True)
        else:
            self._cancel_fs_osd_timer()
            self.fs_osd_revealer.set_reveal_child(False)
            self.unfullscreen()

            self.header_bar.set_visible(True)
            self.left_edge_zone.set_visible(True)
            self.left_drawer_revealer.set_reveal_child(self._drawer_pinned)
            self._sync_right_panel_host()
            self.player_dock.set_visible(True)
            self.video_toolbar.set_visible(True)
            self.video_ctrl_bar.set_visible(True)

            self.workspace_box.set_margin_start(10)
            self.workspace_box.set_margin_end(6)
            self.workspace_box.set_margin_bottom(6)
            self.video_tab_box.set_margin_top(10)
            self.video_tab_box.set_margin_bottom(8)
            self.video_tab_box.set_margin_start(12)
            self.video_tab_box.set_margin_end(12)
            self.main_card.remove_css_class("trad-fullscreen-stage")
            self.main_card.add_css_class("trad-main-pane")
            self.stage_overlay.remove_css_class("trad-fullscreen-stage")
            self.stage_overlay.add_css_class("trad-video-stage")

    def _on_video_hover_motion(self, _ctrl, _x: float, y: float) -> None:
        if not self._is_fullscreen:
            return
        h = max(1, self.stage_overlay.get_height())
        in_bottom_zone = y >= (h - 120) or y >= (h * 0.78)
        self._fs_cursor_in_bottom = in_bottom_zone
        if in_bottom_zone:
            # Pin OSD open cleanly while cursor hovers in the bottom control region!
            self._show_fullscreen_osd(auto_hide=False)
        else:
            # Show briefly on pointer movement, then auto-hide cleanly
            self._show_fullscreen_osd(auto_hide=True)

    def _on_video_hover_leave(self, _ctrl) -> None:
        self._fs_cursor_in_bottom = False
        if self._is_fullscreen:
            self._schedule_fs_osd_hide(1200)

    def _show_fullscreen_osd(self, auto_hide: bool = True) -> None:
        self._cancel_fs_osd_timer()
        self.fs_osd_revealer.set_reveal_child(True)
        if auto_hide:
            self._schedule_fs_osd_hide(2600)

    def _schedule_fs_osd_hide(self, delay_ms: int) -> None:
        self._cancel_fs_osd_timer()
        self._fs_osd_hide_id = GLib.timeout_add(delay_ms, self._hide_fs_osd_if_idle)

    def _cancel_fs_osd_timer(self) -> None:
        if self._fs_osd_hide_id is not None:
            GLib.source_remove(self._fs_osd_hide_id)
            self._fs_osd_hide_id = None

    def _hide_fs_osd_if_idle(self) -> bool:
        self._fs_osd_hide_id = None
        if self._is_fullscreen and not self._fs_cursor_in_bottom:
            self.fs_osd_revealer.set_reveal_child(False)
        return False

    def _on_fs_seek_changed(self, _scale, _scroll_type, val: float) -> bool:
        dur = self.engine.get_duration() or (self.current_item.duration if self.current_item else 0.0)
        if dur > 0:
            self.engine.seek_seconds(max(0.0, min(1.0, val)) * dur)
        return False

    def _on_fs_volume_changed(self, scale: Gtk.Scale) -> None:
        v = scale.get_value()
        if abs(self.vol_scale.get_value() - v) > 0.005:
            self.vol_scale.set_value(v)

    def _on_video_surface_clicked(self, _g, n_press: int, _x: float, _y: float) -> None:
        if n_press == 2:
            self.toggle_video_fullscreen()

    def _toggle_video_fit(self, _btn) -> None:
        cur = self.video_picture.get_content_fit()
        nxt = Gtk.ContentFit.COVER if cur == Gtk.ContentFit.CONTAIN else Gtk.ContentFit.CONTAIN
        self.video_picture.set_content_fit(nxt)

    def _on_video_audio_track_changed(self, dd: Gtk.DropDown, _pspec) -> None:
        self.engine.set_audio_track(int(dd.get_selected()))

    def _on_video_sub_track_changed(self, dd: Gtk.DropDown, _pspec) -> None:
        idx = int(dd.get_selected())
        self.engine.set_subtitle_track(-1 if idx == 0 else idx - 1)

    # ------------------------------------------------------------------
    # Playback Queue & Engine Control
    # ------------------------------------------------------------------
    def play_queue(self, items: list[MediaItem], start_index: int = 0) -> None:
        if not items:
            return
        self.queue = list(items)
        self.queue_index = max(0, min(len(self.queue) - 1, start_index))
        item = self.queue[self.queue_index]
        self._display_item_metadata(item, auto_load=True)
        self._refresh_queue_view()
        if item.media_type == "video":
            self.switch_tab("videos")
            self._set_video_subview("theater")

    def _display_item_metadata(self, item: MediaItem, auto_load: bool = True) -> None:
        self.current_item = item
        self.lbl_hero_title.set_label(item.title)
        self.lbl_hero_artist.set_label(f"{item.artist}  •  {item.album}")
        self.lbl_hero_hires.set_label(item.hires_badge)
        self.lbl_dock_title.set_label(item.title)
        self.lbl_dock_sub.set_label(item.artist)
        self.lbl_dock_dur.set_label(format_duration(item.duration))
        self.lbl_fs_title.set_label(item.title)

        if item.favorite:
            self.btn_hero_fav.add_css_class("active")
        else:
            self.btn_hero_fav.remove_css_class("active")

        self.hero_art.set_cover(item.cover_path, item.title)
        self.mini_art.set_cover(item.cover_path, item.title)
        self._update_chameleon_from_cover_async(item.cover_path)

        fallback = generate_fallback_waveform(item.path)
        self.dock_waveform.set_peaks(fallback)
        extract_waveform_async(item.path, self._on_waveform_ready)

        self._load_current_lyrics()

        if item.media_type == "video":
            self.lbl_video_placeholder.set_visible(False)
            self.lbl_video_now.set_label(f"{item.title}  •  {item.hires_badge}")
        else:
            self.lbl_video_placeholder.set_visible(True)

        self._update_playing_row_highlight(item.id)

        if auto_load:
            threading.Thread(
                target=self.library.increment_play_count, args=(item.id,), daemon=True
            ).start()
            self.engine.load_file(item.path, autoplay=True)
            self.mpris.notify_changed()

    def _update_chameleon_from_cover_async(self, cover_path: str) -> None:
        if not cover_path:
            self._cover_colors = None
            self.apply_theme()
            return

        def worker() -> None:
            cols = extract_cover_colors(cover_path)

            def done() -> bool:
                if self.current_item and self.current_item.cover_path == cover_path:
                    self._cover_colors = cols
                    self.apply_theme()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_waveform_ready(self, media_path: str, peaks: list[float]) -> None:
        def apply() -> bool:
            if self.current_item and self.current_item.path == media_path:
                self.dock_waveform.set_peaks(peaks)
            return False

        GLib.idle_add(apply)

    def _ensure_playable_queue(self) -> None:
        """Ensure queue contains all items of the active media type if queue is empty or single-item."""
        if len(self.queue) > 1:
            return
        mtype = self.current_item.media_type if self.current_item else ("video" if self._active_tab == "videos" else "audio")
        all_items = self.library.list_items(mtype)
        if not all_items:
            return
        self.queue = all_items
        if self.current_item:
            for i, it in enumerate(all_items):
                if it.id == self.current_item.id:
                    self.queue_index = i
                    return
        self.queue_index = 0

    def _peek_next_index(self, manual: bool = False) -> int | None:
        if not self.queue:
            return None
        rep = self.settings.get("repeat_mode", "off")
        if rep == "one" and not manual:
            return self.queue_index
        if self.settings.get("shuffle", False) and len(self.queue) > 1:
            choices = [i for i in range(len(self.queue)) if i != self.queue_index]
            return random.choice(choices)
        nxt = self.queue_index + 1
        if nxt < len(self.queue):
            return nxt
        if rep == "all" or manual:
            return 0
        return None

    def _peek_next_uri(self) -> str | None:
        if self.sleep_timer.end_of_track_mode:
            return None
        idx = self._peek_next_index(manual=False)
        if idx is None:
            return None
        self._pending_gapless_index = idx
        return Path(self.queue[idx].path).resolve().as_uri()

    def _on_gapless_advanced(self) -> bool:
        idx = getattr(self, "_pending_gapless_index", None)
        if idx is not None and 0 <= idx < len(self.queue):
            self.queue_index = idx
            self._display_item_metadata(self.queue[idx], auto_load=False)
            self._refresh_queue_view()
            self.mpris.notify_changed()
        return False

    def _on_track_eos(self) -> None:
        if self.sleep_timer.notify_track_ended():
            return
        nxt = self._peek_next_index(manual=False)
        if nxt is not None:
            self.queue_index = nxt
            self._display_item_metadata(self.queue[nxt], auto_load=True)
            self._refresh_queue_view()

    def toggle_play_pause(self) -> None:
        if self.current_item is None:
            audios = self.library.list_items("audio")
            if audios:
                self.play_queue(audios, 0)
            return
        if self.engine._current_uri is None:
            self.engine.load_file(self.current_item.path, autoplay=True)
        else:
            self.engine.toggle_play_pause()
        self.mpris.notify_changed()

    def play_next(self) -> None:
        self._ensure_playable_queue()
        nxt = self._peek_next_index(manual=True)
        if nxt is not None and 0 <= nxt < len(self.queue):
            self.queue_index = nxt
            self._display_item_metadata(self.queue[nxt], auto_load=True)
            self._refresh_queue_view()

    def play_previous(self) -> None:
        self._ensure_playable_queue()
        if not self.queue:
            return
        if self.engine.is_playing and self.engine.get_position() > 3.5:
            self.engine.seek_seconds(0.0)
            return
        prev = (self.queue_index - 1) % len(self.queue)
        self.queue_index = prev
        self._display_item_metadata(self.queue[prev], auto_load=True)
        self._refresh_queue_view()

    def toggle_shuffle(self) -> None:
        val = not bool(self.settings.get("shuffle", False))
        self.settings.set("shuffle", val)
        if val:
            self.btn_dock_shuffle.add_css_class("active")
        else:
            self.btn_dock_shuffle.remove_css_class("active")
        self._set_status("Shuffle ON" if val else "Shuffle OFF")

    def cycle_repeat_mode(self) -> None:
        order = ["off", "all", "one"]
        cur = self.settings.get("repeat_mode", "off")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "all"
        self.settings.set("repeat_mode", nxt)
        icon = "media-playlist-repeat-song-symbolic" if nxt == "one" else "media-playlist-repeat-symbolic"
        self.btn_dock_repeat.set_icon_name(icon)
        if nxt != "off":
            self.btn_dock_repeat.add_css_class("active")
        else:
            self.btn_dock_repeat.remove_css_class("active")
        self._set_status(f"Repeat: {nxt.upper()}")

    def toggle_mute(self) -> None:
        muted = not self.engine.get_muted()
        self.engine.set_muted(muted)
        self.settings.set("muted", muted)
        icon = "audio-volume-muted-symbolic" if muted else "audio-volume-high-symbolic"
        self.btn_mute.set_icon_name(icon)
        self.btn_fs_mute.set_icon_name(icon)

    def _on_volume_changed(self, scale: Gtk.Scale) -> None:
        v = scale.get_value()
        self.engine.set_volume(v)
        self.settings.set("volume", v, save=False)
        if abs(self.fs_vol_scale.get_value() - v) > 0.005:
            self.fs_vol_scale.set_value(v)

    def _on_seek_fraction(self, frac: float) -> None:
        dur = self.engine.get_duration()
        if dur <= 0 and self.current_item:
            dur = self.current_item.duration
        if dur > 0:
            self.engine.seek_seconds(frac * dur)

    def _on_playback_state_changed(self, playing: bool) -> None:
        icon = "media-playback-pause-symbolic" if playing else "media-playback-start-symbolic"
        self.btn_dock_play.set_icon_name(icon)
        self.btn_fs_play.set_icon_name(icon)
        self.spectrum.set_active(playing)
        self.mpris.notify_changed()

    def _on_spectrum_data(self, mags: list[float]) -> None:
        if not self._is_fullscreen and self._is_right_panel_showing() and self.spectrum.get_visible():
            self.spectrum.update_magnitudes(mags)

    def _on_level_data(self, rms: list[float], _peak: list[float]) -> None:
        if self._active_tab == "eq":
            self.eq_studio.update_vu_meter(rms)

    def _on_stream_info_updated(self, _info: dict) -> None:
        if self.current_item and self.current_item.media_type == "video":
            counts = self.engine.get_track_counts()
            aud = [f"Audio {i + 1}" for i in range(max(1, counts["audio"]))]
            self.dd_audio_track.set_model(Gtk.StringList.new(aud))
            subs = ["Subs: Off"] + [f"Sub {i + 1}" for i in range(counts["text"])]
            self.dd_sub_track.set_model(Gtk.StringList.new(subs))

    def _on_ui_tick(self) -> bool:
        self._sync_window_size_mode()
        if self.engine.is_playing:
            pos = self.engine.get_position()
            dur = self.engine.get_duration()
            if dur <= 0 and self.current_item:
                dur = self.current_item.duration
            frac = (pos / dur) if dur > 0 else 0.0
            if self._is_fullscreen:
                self.fs_scale.set_value(max(0.0, min(1.0, frac)))
                self.lbl_fs_time.set_label(f"{format_duration(pos)} / {format_duration(dur)}")
            else:
                self.dock_waveform.set_fraction(frac)
                if self._is_right_panel_showing():
                    self.hero_art.set_progress(frac)
                    self.hero_art.advance_vinyl_rotation(0.03)
                    self._update_active_lyric(pos)
                self.lbl_dock_pos.set_label(format_duration(pos))
                if dur > 0:
                    self.lbl_dock_dur.set_label(format_duration(dur))
        return True

    # ------------------------------------------------------------------
    # Right Panel: Auto-Synced Lyrics (LRCLIB + YouTube + Live Sync Offset) & Queue
    # ------------------------------------------------------------------
    def _on_toggle_right_panel(self, _btn=None) -> None:
        vis = not self._is_right_panel_showing()
        self._set_right_panel_visible(vis, save=not self._is_compact_mode)

    def _on_quick_lyrics(self, _btn=None) -> None:
        if not self._is_right_panel_showing():
            self._set_right_panel_visible(True, save=not self._is_compact_mode)
        self._switch_side_panel("lyrics")

    def _switch_side_panel(self, name: str) -> None:
        self.side_stack.set_visible_child_name(name)
        self.btn_side_queue.remove_css_class("active")
        self.btn_side_lyrics.remove_css_class("active")
        (self.btn_side_queue if name == "queue" else self.btn_side_lyrics).add_css_class("active")

    def _refresh_queue_view(self) -> None:
        while child := self.queue_listbox.get_first_child():
            self.queue_listbox.remove(child)
        for idx, it in enumerate(self.queue):
            row = Gtk.ListBoxRow()
            if idx == self.queue_index:
                row.add_css_class("playing-row")
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            hb.set_margin_top(2)
            hb.set_margin_bottom(2)
            num = Gtk.Label(label="▶" if idx == self.queue_index else f"{idx + 1}")
            num.add_css_class("trad-accent-text" if idx == self.queue_index else "trad-subtitle")
            num.set_width_chars(3)
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            col.set_hexpand(True)
            t = Gtk.Label(label=it.title, xalign=0)
            t.add_css_class("trad-title-md")
            t.set_ellipsize(3)
            a = Gtk.Label(label=it.artist, xalign=0)
            a.add_css_class("trad-subtitle")
            a.set_ellipsize(3)
            col.append(t)
            col.append(a)
            d = Gtk.Label(label=format_duration(it.duration))
            d.add_css_class("trad-subtitle")
            hb.append(num)
            hb.append(col)
            hb.append(d)
            row.set_child(hb)
            row._q_index = idx  # type: ignore[attr-defined]
            self.queue_listbox.append(row)

    def _on_queue_row_activated(self, _lb, row) -> None:
        idx = getattr(row, "_q_index", -1)
        if 0 <= idx < len(self.queue):
            self.queue_index = idx
            self._display_item_metadata(self.queue[idx], auto_load=True)
            self._refresh_queue_view()

    def _load_current_lyrics(self) -> None:
        self._clear_box(self.lyrics_box)
        self._lyric_labels = []
        self._last_lyric_idx = -1
        self._current_lyrics_raw = ""
        self._lyrics_offset = 0.0
        self.current_lyrics = []
        self.btn_save_lrc.set_visible(False)
        self.lyrics_sync_row.set_visible(False)

        if self.current_item is None:
            self.lbl_lyrics_source.set_label("Lyrics: Ready")
            return

        local = load_local_lyrics(self.current_item.path, title=self.current_item.title)
        if local is not None:
            self._render_lyrics_result(local)
            return

        if (
            not self.headless
            and bool(self.settings.get("auto_fetch_lyrics", True))
            and self.current_item.media_type == "audio"
        ):
            self._trigger_auto_find_lyrics(force=False, source="auto")
        else:
            self._render_lyrics_empty("No local lyrics yet.\nClick 'Find' or 'YT' for synced lyrics.")

    def _trigger_auto_find_lyrics(self, force: bool = False, source: str = "auto") -> None:
        item = self.current_item
        if item is None:
            return
        self._clear_box(self.lyrics_box)
        self._lyric_labels = []
        self._last_lyric_idx = -1
        self.lyrics_sync_row.set_visible(False)
        self.lbl_lyrics_source.set_label("YouTube lyrics…" if source == "youtube" else "Finding lyrics…")
        self.btn_auto_lyrics.set_sensitive(False)
        self.btn_yt_lyrics.set_sensitive(False)

        src_msg = "YouTube timed captions" if source == "youtube" else "LRCLIB & YouTube"
        searching = Gtk.Label(label=f"Searching {src_msg} for\n“{item.title}”…")
        searching.set_justify(Gtk.Justification.CENTER)
        searching.add_css_class("trad-subtitle")
        searching.set_margin_top(20)
        self.lyrics_box.append(searching)

        def on_done(path: str, result: LyricsResult | None) -> None:
            GLib.idle_add(self._on_auto_lyrics_fetched, path, result)

        auto_find_lyrics_async(
            media_path=item.path,
            title=item.title,
            artist=item.artist,
            album=item.album,
            duration=item.duration,
            on_result=on_done,
            allow_online=True,
            save_sidecar=bool(self.settings.get("save_fetched_lyrics_sidecar", False)),
            force_refresh=force,
            preferred_source=source,
        )

    def _on_auto_lyrics_fetched(self, media_path: str, result: LyricsResult | None) -> bool:
        self.btn_auto_lyrics.set_sensitive(True)
        self.btn_yt_lyrics.set_sensitive(True)
        if self.current_item is None or self.current_item.path != media_path:
            return False
        if result is None:
            self.lbl_lyrics_source.set_label("No match")
            self._render_lyrics_empty("No lyrics found.\nTry 'YT' for YouTube captions or edit .lrc.")
            return False
        self._render_lyrics_result(result)
        self._update_active_lyric(self.engine.get_position())
        return False

    def _render_lyrics_empty(self, message: str) -> None:
        self._clear_box(self.lyrics_box)
        self._lyric_labels = []
        self.current_lyrics = []
        self._current_lyrics_raw = ""
        self.btn_save_lrc.set_visible(False)
        self.lyrics_sync_row.set_visible(False)
        lbl = Gtk.Label(label=message)
        lbl.set_justify(Gtk.Justification.CENTER)
        lbl.add_css_class("trad-subtitle")
        lbl.set_margin_top(18)
        self.lyrics_box.append(lbl)

    def _render_lyrics_result(self, result: LyricsResult) -> None:
        self._clear_box(self.lyrics_box)
        self._lyric_labels = []
        self._last_lyric_idx = -1
        self.current_lyrics = result.lines
        self._current_lyrics_raw = result.raw_text
        self._lyrics_offset = float(result.offset_seconds or 0.0)
        self.lbl_lyrics_source.set_label(result.source)
        self.btn_save_lrc.set_visible(not result.source.startswith("Local "))
        self.lyrics_sync_row.set_visible(result.synced)
        self.lbl_sync_offset.set_label(f"{self._lyrics_offset:+.1f}s")

        for line in result.lines:
            lbl = Gtk.Label(label=line.text, xalign=0.5)
            lbl.set_wrap(True)
            lbl.add_css_class("trad-lyric-line")
            if line.timestamp is not None:
                lbl.set_tooltip_text(f"Jump to {format_duration(max(0.0, line.timestamp - self._lyrics_offset))}")
                click = Gtk.GestureClick.new()
                click.connect(
                    "pressed",
                    lambda _g, _n, _x, _y, ts=line.timestamp: self.engine.seek_seconds(max(0.0, ts - self._lyrics_offset)),
                )
                lbl.add_controller(click)
            self.lyrics_box.append(lbl)
            self._lyric_labels.append(lbl)

    def _adjust_lyrics_offset(self, delta: float) -> None:
        self._lyrics_offset = round(self._lyrics_offset + delta, 1)
        self.lbl_sync_offset.set_label(f"{self._lyrics_offset:+.1f}s")
        if self.current_item:
            save_lyrics_offset(self.current_item.path, self._lyrics_offset)
        self._last_lyric_idx = -1
        self._update_active_lyric(self.engine.get_position())

    def _reset_lyrics_offset(self) -> None:
        self._lyrics_offset = 0.0
        self.lbl_sync_offset.set_label("0.0s")
        if self.current_item:
            save_lyrics_offset(self.current_item.path, 0.0)
        self._last_lyric_idx = -1
        self._update_active_lyric(self.engine.get_position())

    def _on_save_loaded_lyrics_sidecar(self, _btn) -> None:
        if self.current_item and self._current_lyrics_raw.strip():
            path = save_lyrics_sidecar(self.current_item.path, self._current_lyrics_raw)
            self.btn_save_lrc.set_visible(False)
            self.lbl_lyrics_source.set_label("Saved • Local .lrc")
            self._set_status(f"Saved offline lyrics to {path.name}")

    def _update_active_lyric(self, pos: float) -> None:
        idx = active_lyric_index(self.current_lyrics, pos, self._lyrics_offset)
        if idx == self._last_lyric_idx:
            return
        if 0 <= self._last_lyric_idx < len(self._lyric_labels):
            self._lyric_labels[self._last_lyric_idx].remove_css_class("trad-lyric-active")
            self._lyric_labels[self._last_lyric_idx].add_css_class("trad-lyric-line")
        if 0 <= idx < len(self._lyric_labels):
            active_lbl = self._lyric_labels[idx]
            active_lbl.remove_css_class("trad-lyric-line")
            active_lbl.add_css_class("trad-lyric-active")
            try:
                vadj = self.lyrics_scroll.get_vadjustment()
                ok, pt = active_lbl.compute_point(self.lyrics_box, Graphene.Point().init(0, 0))
                if vadj and ok:
                    target = max(0.0, pt.y - (vadj.get_page_size() * 0.40))
                    upper = max(0.0, vadj.get_upper() - vadj.get_page_size())
                    vadj.set_value(min(target, upper))
            except Exception:
                pass
        self._last_lyric_idx = idx

    # ------------------------------------------------------------------
    # Miscellaneous Actions & Shutdown
    # ------------------------------------------------------------------
    def _on_ab_loop_clicked(self, _btn) -> None:
        dur = self.engine.get_duration() or (self.current_item.duration if self.current_item else 0.0)
        pos = self.engine.get_position()
        if self.engine.ab_loop_a is None:
            self.engine.ab_loop_a = pos
            self.btn_ab_loop.set_label("A→B?")
            self._set_status(f"A-B Loop start set at {format_duration(pos)}")
        elif self.engine.ab_loop_b is None:
            self.engine.ab_loop_b = max(self.engine.ab_loop_a + 1.0, pos)
            self.btn_ab_loop.set_label("A-B ON")
            if dur > 0:
                self.dock_waveform.set_ab_markers(self.engine.ab_loop_a / dur, self.engine.ab_loop_b / dur)
            self._set_status(
                f"A-B Loop active: {format_duration(self.engine.ab_loop_a)} – {format_duration(self.engine.ab_loop_b)}"
            )
        else:
            self.engine.ab_loop_a = None
            self.engine.ab_loop_b = None
            self.btn_ab_loop.set_label("A-B")
            self.dock_waveform.set_ab_markers(None, None)
            self._set_status("A-B Loop cleared")

    def _on_dock_info_clicked(self, _g, _n, _x, _y) -> None:
        if self.current_item and self.current_item.media_type == "video":
            self.switch_tab("videos")
            self._set_video_subview("theater")
        elif not self._is_right_panel_showing():
            self._on_toggle_right_panel()

    def _on_shuffle_all_music(self, _btn) -> None:
        items = self.library.list_items("audio")
        if items:
            random.shuffle(items)
            self.play_queue(items, 0)

    def _toggle_item_favorite(self, item: MediaItem) -> None:
        item.favorite = self.library.toggle_favorite(item.id)
        if self.current_item and self.current_item.id == item.id:
            self.current_item.favorite = item.favorite
            if item.favorite:
                self.btn_hero_fav.add_css_class("active")
            else:
                self.btn_hero_fav.remove_css_class("active")
        self.refresh_music_view()
        self.refresh_videos_view()

    def _toggle_current_favorite(self) -> None:
        if self.current_item:
            self._toggle_item_favorite(self.current_item)

    def _open_tag_editor(self, item: MediaItem) -> None:
        def on_saved(updated: MediaItem) -> None:
            if self.current_item and self.current_item.id == updated.id:
                self._display_item_metadata(updated, auto_load=False)
            self.refresh_all_views()
            self._set_status(f"Saved tags for {updated.title}")

        TagEditorDialog(self, self.library, item, on_saved).present()

    def _open_tag_editor_for_current(self) -> None:
        if self.current_item:
            self._open_tag_editor(self.current_item)

    def _open_lyrics_editor(self) -> None:
        if self.current_item:
            LyricsEditorDialog(
                self,
                self.current_item,
                self.engine.get_position,
                self._load_current_lyrics,
            ).present()

    def _on_create_playlist(self, _btn) -> None:
        name = self.entry_new_playlist.get_text().strip()
        if not name:
            return
        self.library.create_playlist(name)
        self.entry_new_playlist.set_text("")
        self._refresh_sidebar_playlists()
        self.refresh_music_view()
        self._set_status(f"Created playlist: {name}")

    def _open_playlist(self, pid: int, name: str) -> None:
        self._active_playlist_id = pid
        self.lbl_music_crumb.set_label(f"Playlist: {name}")
        self.refresh_music_view()

    def _add_current_to_playlist(self, pid: int) -> None:
        if self.current_item:
            self.library.add_to_playlist(pid, self.current_item.id)
            self._refresh_sidebar_playlists()
            self.refresh_music_view()
            self._set_status(f"Added '{self.current_item.title}' to playlist")

    def _delete_playlist(self, pid: int) -> None:
        self.library.delete_playlist(pid)
        self._refresh_sidebar_playlists()
        self.refresh_music_view()

    def _set_status(self, message: str) -> bool:
        if not self._is_fullscreen:
            self.status_bar.set_visible(True)
            self.lbl_status.set_label(message)
            GLib.timeout_add_seconds(4, self._hide_status_if_matches, message)
        return False

    def _hide_status_if_matches(self, message: str) -> bool:
        if self.lbl_status.get_label() == message:
            self.status_bar.set_visible(False)
        return False

    def _on_sleep_timeout(self) -> bool:
        self.engine.pause()
        self._set_status("Sleep timer finished — playback faded out and paused.")
        return False

    def _on_sleep_tick(self, rem: int | None, eot: bool) -> bool:
        if eot:
            self.btn_sleep.add_css_class("active")
            self.btn_sleep.set_tooltip_text("Sleep Timer: End of Current Track")
        elif rem is not None:
            self.btn_sleep.add_css_class("active")
            self.btn_sleep.set_tooltip_text(f"Sleep Timer: {format_duration(rem)} remaining")
        else:
            self.btn_sleep.remove_css_class("active")
            self.btn_sleep.set_tooltip_text("Sleep Timer")
        return False

    def _get_mpris_state(self) -> dict:
        return {
            "playing": self.engine.is_playing,
            "item": self.current_item,
            "volume": self.engine.get_volume(),
            "position": self.engine.get_position(),
            "speed": self.engine.dsp_state.get("speed", 1.0),
        }

    def _acquire_background_hold(self) -> None:
        if not self._holding_background:
            app = self.get_application()
            if app is not None:
                app.hold()
                self._holding_background = True

    def _release_background_hold(self) -> None:
        if self._holding_background:
            app = self.get_application()
            if app is not None:
                app.release()
            self._holding_background = False

    def present_from_background(self) -> bool:
        self._release_background_hold()
        self.set_visible(True)
        self.present()
        return False

    def quit_app(self) -> bool:
        self._force_quit = True
        self._release_background_hold()
        self.close()
        return False

    def _on_close_request(self, _win) -> bool:
        if not self._is_fullscreen:
            if self.get_width() >= 320:
                self.settings.set("window_width", self.get_width(), save=False)
            if self.get_height() >= 250:
                self.settings.set("window_height", self.get_height(), save=False)
            self.settings.set("right_panel_width", self._right_panel_width, save=True)
        # Keep playing seamlessly in the background when closed while audio is active (MPRIS2 + Dock reopen)
        if (
            not self._force_quit
            and not self.headless
            and bool(self.settings.get("keep_playing_in_background", True))
            and self.engine.is_playing
        ):
            self._acquire_background_hold()
            self.set_visible(False)
            return True
        self._release_background_hold()
        self._cancel_fs_osd_timer()
        self._cancel_drawer_hide()
        if self._ui_timer_id:
            GLib.source_remove(self._ui_timer_id)
        if self._tod_timer_id:
            GLib.source_remove(self._tod_timer_id)
        if self._prefs_window is not None:
            self._prefs_window.destroy()
        self.sleep_timer.cancel()
        self.mpris.shutdown()
        self.engine.shutdown()
        self.library.close()
        return False
