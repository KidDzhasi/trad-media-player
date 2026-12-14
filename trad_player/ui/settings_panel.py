"""Unified Settings Page: Themes & Appearance, Auto-Scan & Watched Folders, Lyrics & Playback."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from trad_player.core.library import MediaLibrary  # noqa: E402
from trad_player.core.settings import SettingsManager  # noqa: E402
from trad_player.ui.themes_panel import ThemesPanel  # noqa: E402


class SettingsPanel(Gtk.Box):
    """Modern tabbed Settings view housing Themes, Library/Auto-Scan/Folders, and Lyrics/Playback."""

    def __init__(
        self,
        parent_window: Gtk.Window,
        settings: SettingsManager,
        library: MediaLibrary,
        on_theme_changed: Callable[[], None],
        on_scan_paths: Callable[[list[str]], None],
        on_library_changed: Callable[[], None],
        on_status: Callable[[str], None],
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.parent_window = parent_window
        self.settings = settings
        self.library = library
        self._on_theme_changed = on_theme_changed
        self._on_scan_paths = on_scan_paths
        self._on_library_changed = on_library_changed
        self._on_status = on_status
        self._updating = False

        self.set_margin_top(14)
        self.set_margin_bottom(14)
        self.set_margin_start(16)
        self.set_margin_end(16)
        self.set_vexpand(True)
        self.set_hexpand(True)

        # Header + Horizontally Scrollable Section Pills (never clips when resized narrow!)
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        title = Gtk.Label(label="Settings", xalign=0)
        title.add_css_class("trad-title-lg")
        hdr.append(title)

        pills_sc = Gtk.ScrolledWindow()
        pills_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        pills_sc.set_min_content_width(120)
        pills_sc.set_hexpand(True)
        pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        pills.add_css_class("trad-tab-strip")
        self._sec_btns: dict[str, Gtk.Button] = {}
        for sid, lbl in (
            ("appearance", "Themes & Appearance"),
            ("library", "Library & Auto-Scan"),
            ("lyrics", "Lyrics & Playback"),
        ):
            b = Gtk.Button(label=lbl)
            b.add_css_class("trad-tab-btn")
            b.connect("clicked", lambda _b, s=sid: self.switch_section(s))
            pills.append(b)
            self._sec_btns[sid] = b
        pills_sc.set_child(pills)
        hdr.append(pills_sc)
        self.append(hdr)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.append(self.stack)

        # Section 1: Themes & Appearance (reuses our complete 8-theme + Chameleon + Day/Night studio)
        self.themes_panel = ThemesPanel(settings, on_theme_changed)
        self.stack.add_named(self.themes_panel, "appearance")

        # Section 2: Library, Auto-Scan & Watched Folders
        self.stack.add_named(self._build_library_section(), "library")

        # Section 3: Lyrics & Playback Preferences
        self.stack.add_named(self._build_lyrics_playback_section(), "lyrics")

        self.switch_section("appearance")
        self.sync_from_settings()

    def switch_section(self, sec_id: str) -> None:
        self.stack.set_visible_child_name(sec_id)
        for sid, btn in self._sec_btns.items():
            if sid == sec_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    def _build_library_section(self) -> Gtk.Widget:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(6)
        root.set_margin_bottom(20)
        sc.set_child(root)

        # Auto-Scan on Launch Card
        auto_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        auto_card.add_css_class("trad-card")
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tbox.set_hexpand(True)
        l1 = Gtk.Label(label="Auto-Scan Media Folders on Launch", xalign=0)
        l1.add_css_class("trad-title-md")
        l2 = Gtk.Label(
            label="Silently scans your watched folders in the background every time Trad Media Player opens",
            xalign=0,
        )
        l2.add_css_class("trad-subtitle")
        l2.set_wrap(True)
        tbox.append(l1)
        tbox.append(l2)
        auto_card.append(tbox)

        self.sw_auto_scan = Gtk.Switch()
        self.sw_auto_scan.set_valign(Gtk.Align.CENTER)
        self.sw_auto_scan.connect("state-set", self._on_switch, "auto_scan_on_startup")
        auto_card.append(self.sw_auto_scan)
        root.append(auto_card)

        # Watched Folders Card
        folder_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        folder_card.add_css_class("trad-card")
        root.append(folder_card)

        fhdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        fl = Gtk.Label(label="Watched Music & Video Folders", xalign=0)
        fl.add_css_class("trad-title-md")
        fl.set_hexpand(True)
        fhdr.append(fl)

        btn_add = Gtk.Button(label="+ Add Folder")
        btn_add.add_css_class("trad-primary-btn")
        btn_add.connect("clicked", self._on_add_folder)
        fhdr.append(btn_add)

        btn_rescan = Gtk.Button(label="Rescan Now")
        btn_rescan.add_css_class("trad-action-btn")
        btn_rescan.connect("clicked", self._on_rescan_all)
        fhdr.append(btn_rescan)

        btn_clean = Gtk.Button(label="Remove Missing")
        btn_clean.add_css_class("trad-action-btn")
        btn_clean.connect("clicked", self._on_clean_missing)
        fhdr.append(btn_clean)
        folder_card.append(fhdr)

        self.folder_list = Gtk.ListBox()
        self.folder_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.folder_list.add_css_class("trad-list")
        folder_card.append(self.folder_list)

        # Playlist Import / Export Card
        m3u_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        m3u_card.add_css_class("trad-card")
        m_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        m_txt.set_hexpand(True)
        ml1 = Gtk.Label(label="Playlists & Drag-and-Drop", xalign=0)
        ml1.add_css_class("trad-title-md")
        ml2 = Gtk.Label(
            label="Drag & drop any music, video, or folder onto the window anytime, or import an .m3u playlist.",
            xalign=0,
        )
        ml2.add_css_class("trad-subtitle")
        m_txt.append(ml1)
        m_txt.append(ml2)
        m3u_card.append(m_txt)

        btn_import = Gtk.Button(label="Import .m3u Playlist")
        btn_import.add_css_class("trad-action-btn")
        btn_import.set_valign(Gtk.Align.CENTER)
        btn_import.connect("clicked", self._on_import_m3u)
        m3u_card.append(btn_import)
        root.append(m3u_card)

        return sc

    def _build_lyrics_playback_section(self) -> Gtk.Widget:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(6)
        root.set_margin_bottom(20)
        sc.set_child(root)

        def make_toggle_card(title_txt: str, sub_txt: str, key: str) -> tuple[Gtk.Box, Gtk.Switch]:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.add_css_class("trad-card")
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tb.set_hexpand(True)
            t1 = Gtk.Label(label=title_txt, xalign=0)
            t1.add_css_class("trad-title-md")
            t2 = Gtk.Label(label=sub_txt, xalign=0)
            t2.add_css_class("trad-subtitle")
            t2.set_wrap(True)
            tb.append(t1)
            tb.append(t2)
            card.append(tb)
            sw = Gtk.Switch()
            sw.set_valign(Gtk.Align.CENTER)
            sw.connect("state-set", self._on_switch, key)
            card.append(sw)
            return card, sw

        c1, self.sw_auto_lyrics = make_toggle_card(
            "Auto-Find & Load Synced Lyrics Online",
            "Automatically looks up time-synced karaoke lyrics (LRCLIB / Lyrics.ovh) and caches them offline",
            "auto_fetch_lyrics",
        )
        c2, self.sw_save_lrc = make_toggle_card(
            "Auto-Save Fetched .lrc Beside Track",
            "Writes downloaded synced lyrics as a .lrc file next to the song for other players",
            "save_fetched_lyrics_sidecar",
        )
        c3, self.sw_right_panel = make_toggle_card(
            "Show Right 'Now Playing' Panel",
            "Displays the Spotify-style Now Playing artwork, lyrics & queue sidebar beside your library",
            "show_right_panel",
        )
        c4, self.sw_bg_playback = make_toggle_card(
            "Keep Playing in Background When Closed",
            "Closing the window while music is playing hides it to the background; control playback from your desktop top bar or click the app icon to reopen (Ctrl+Q quits completely)",
            "keep_playing_in_background",
        )
        root.append(c1)
        root.append(c2)
        root.append(c3)
        root.append(c4)
        return sc

    def sync_from_settings(self) -> None:
        self._updating = True
        try:
            self.themes_panel.sync_from_settings()
            self.sw_auto_scan.set_active(bool(self.settings.get("auto_scan_on_startup", True)))
            self.sw_auto_lyrics.set_active(bool(self.settings.get("auto_fetch_lyrics", True)))
            self.sw_save_lrc.set_active(bool(self.settings.get("save_fetched_lyrics_sidecar", False)))
            self.sw_right_panel.set_active(bool(self.settings.get("show_right_panel", True)))
            self.sw_bg_playback.set_active(bool(self.settings.get("keep_playing_in_background", True)))
            self._refresh_folder_list()
        finally:
            self._updating = False

    def _refresh_folder_list(self) -> None:
        while child := self.folder_list.get_first_child():
            self.folder_list.remove(child)
        folders = list(self.settings.get("watched_folders", []) or [])
        if not folders:
            empty = Gtk.Label(
                label="No folders configured yet — click '+ Add Folder' to add your Music or Videos folder.",
                xalign=0,
            )
            empty.add_css_class("trad-subtitle")
            empty.set_margin_top(10)
            empty.set_margin_bottom(10)
            self.folder_list.append(empty)
            return
        for folder in folders:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_margin_top(5)
            row.set_margin_bottom(5)
            ic = Gtk.Image.new_from_icon_name("folder-symbolic")
            lbl = Gtk.Label(label=folder, xalign=0)
            lbl.set_hexpand(True)
            lbl.set_ellipsize(2)
            btn_rm = Gtk.Button(label="Remove")
            btn_rm.add_css_class("trad-action-btn")
            btn_rm.connect("clicked", self._on_remove_folder, folder)
            row.append(ic)
            row.append(lbl)
            row.append(btn_rm)
            self.folder_list.append(row)

    def _on_switch(self, _sw, state: bool, key: str) -> bool:
        if self._updating:
            return False
        self.settings.set(key, bool(state))
        self._on_theme_changed()
        return False

    def _on_add_folder(self, _btn) -> None:
        dlg = Gtk.FileDialog(title="Add Music or Video Folder")
        dlg.select_folder(self.parent_window, None, self._on_folder_picked)

    def _on_folder_picked(self, dlg: Gtk.FileDialog, res) -> None:
        try:
            f = dlg.select_folder_finish(res)
            if f and f.get_path():
                path = f.get_path()
                folders = list(self.settings.get("watched_folders", []) or [])
                if path not in folders:
                    folders.append(path)
                    self.settings.set("watched_folders", folders)
                self._refresh_folder_list()
                self._on_scan_paths([path])
        except Exception:
            pass

    def _on_remove_folder(self, _btn, folder: str) -> None:
        folders = [f for f in (self.settings.get("watched_folders", []) or []) if f != folder]
        self.settings.set("watched_folders", folders)
        self._refresh_folder_list()

    def _on_rescan_all(self, _btn) -> None:
        folders = list(self.settings.get("watched_folders", []) or [])
        if folders:
            self._on_scan_paths(folders)
        else:
            self._on_status("Add at least one folder to scan.")

    def _on_clean_missing(self, _btn) -> None:
        removed = self.library.remove_missing_files()
        self._on_library_changed()
        self._on_status(f"Removed {removed} missing file(s) from library.")

    def _on_import_m3u(self, _btn) -> None:
        dlg = Gtk.FileDialog(title="Import M3U Playlist")
        dlg.open(self.parent_window, None, self._on_m3u_picked)

    def _on_m3u_picked(self, dlg: Gtk.FileDialog, res) -> None:
        try:
            f = dlg.open_finish(res)
            if f and f.get_path():
                cnt = self.library.import_m3u(Path(f.get_path()))
                self._on_library_changed()
                self._on_status(f"Imported {cnt} tracks from playlist")
        except Exception:
            pass


class PreferencesWindow(Gtk.Window):
    """Dedicated Fedora/GNOME-style Preferences Window separated cleanly from the Library."""

    def __init__(
        self,
        parent: Gtk.Window,
        settings: SettingsManager,
        library: MediaLibrary,
        on_theme_changed: Callable[[], None],
        on_scan_paths: Callable[[list[str]], None],
        on_library_changed: Callable[[], None],
        on_status: Callable[[str], None],
    ):
        super().__init__(transient_for=parent, modal=False, title="Preferences — Trad Media Player")
        self.set_resizable(True)
        self.set_default_size(780, 580)
        self.set_size_request(360, 300)
        self.set_hide_on_close(True)

        self.panel = SettingsPanel(
            parent_window=self,
            settings=settings,
            library=library,
            on_theme_changed=on_theme_changed,
            on_scan_paths=on_scan_paths,
            on_library_changed=on_library_changed,
            on_status=on_status,
        )
        self.set_child(self.panel)

    def open_section(self, section_id: str = "appearance") -> None:
        self.panel.sync_from_settings()
        self.panel.switch_section(section_id)
        self.present()
