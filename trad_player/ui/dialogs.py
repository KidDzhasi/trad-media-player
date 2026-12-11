"""Stellio Premium Dialogs: Tag & Cover Editor, Synced Lyrics Editor, Sleep Timer, and Folder Manager."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from trad_player.core.library import MediaItem, MediaLibrary, format_duration  # noqa: E402
from trad_player.core.lyrics import (  # noqa: E402
    LyricsResult,
    auto_find_lyrics_async,
    load_lyrics_for_media,
    save_lyrics_sidecar,
)
from trad_player.core.settings import SettingsManager  # noqa: E402
from trad_player.core.sleep_timer import SleepTimer  # noqa: E402


class TagEditorDialog(Gtk.Window):
    """Stellio Premium built-in Tag & Album Cover Art Editor (writes back via Mutagen)."""

    def __init__(
        self,
        parent: Gtk.Window,
        library: MediaLibrary,
        item: MediaItem,
        on_saved: Callable[[MediaItem], None],
    ):
        super().__init__(transient_for=parent, modal=True, title="Tag & Cover Art Editor")
        self.set_resizable(True)
        self.set_default_size(520, 470)
        self.set_size_request(340, 280)
        self.library = library
        self.item = item
        self._on_saved = on_saved
        self._selected_cover: str | None = None

        outer_sc = Gtk.ScrolledWindow()
        outer_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer_sc.set_vexpand(True)
        outer_sc.set_hexpand(True)
        self.set_child(outer_sc)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(16)
        root.set_margin_bottom(16)
        root.set_margin_start(18)
        root.set_margin_end(18)
        outer_sc.set_child(root)

        hdr = Gtk.Label(label=f"Editing: {Path(item.path).name}", xalign=0)
        hdr.add_css_class("trad-title-md")
        hdr.set_ellipsize(3)
        root.append(hdr)

        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        root.append(grid)

        self.entries: dict[str, Gtk.Entry] = {}
        fields = [
            ("title", "Title", item.title),
            ("artist", "Artist", item.artist),
            ("album", "Album", item.album),
            ("album_artist", "Album Artist", item.album_artist),
            ("genre", "Genre", item.genre),
            ("year", "Year", item.year),
            ("track_number", "Track #", str(item.track_number or "")),
        ]
        for row_idx, (key, lbl_text, val) in enumerate(fields):
            lbl = Gtk.Label(label=lbl_text, xalign=1)
            lbl.add_css_class("trad-subtitle")
            ent = Gtk.Entry()
            ent.set_text(val)
            ent.set_hexpand(True)
            ent.add_css_class("trad-entry")
            grid.attach(lbl, 0, row_idx, 1, 1)
            grid.attach(ent, 1, row_idx, 1, 1)
            self.entries[key] = ent

        # Cover art picker
        cover_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.lbl_cover = Gtk.Label(
            label=f"Cover: {Path(item.cover_path).name}" if item.cover_path else "Cover: None",
            xalign=0,
        )
        self.lbl_cover.add_css_class("trad-subtitle")
        self.lbl_cover.set_hexpand(True)
        self.lbl_cover.set_ellipsize(3)
        btn_pick_cover = Gtk.Button(label="Choose Cover Image…")
        btn_pick_cover.add_css_class("trad-action-btn")
        btn_pick_cover.connect("clicked", self._on_pick_cover)
        cover_row.append(self.lbl_cover)
        cover_row.append(btn_pick_cover)
        root.append(cover_row)

        # Action bar
        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btns.set_halign(Gtk.Align.END)
        btns.set_margin_top(10)
        btn_cancel = Gtk.Button(label="Cancel")
        btn_cancel.add_css_class("trad-action-btn")
        btn_cancel.connect("clicked", lambda _b: self.close())
        btn_save = Gtk.Button(label="Save Tags")
        btn_save.add_css_class("trad-primary-btn")
        btn_save.connect("clicked", self._on_save)
        btns.append(btn_cancel)
        btns.append(btn_save)
        root.append(btns)

    def _on_pick_cover(self, _btn) -> None:
        dlg = Gtk.FileDialog(title="Select Album Cover Art")
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        for pat in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dlg.set_filters(store)
        dlg.open(self, None, self._on_cover_chosen)

    def _on_cover_chosen(self, dlg: Gtk.FileDialog, res) -> None:
        try:
            f = dlg.open_finish(res)
            if f and f.get_path():
                self._selected_cover = f.get_path()
                self.lbl_cover.set_label(f"New Cover: {Path(self._selected_cover).name}")
        except Exception:
            pass

    def _on_save(self, _btn) -> None:
        trk_txt = self.entries["track_number"].get_text().strip()
        try:
            trk = int(trk_txt) if trk_txt else 0
        except ValueError:
            trk = 0
        updated = self.library.update_tags(
            self.item,
            title=self.entries["title"].get_text(),
            artist=self.entries["artist"].get_text(),
            album=self.entries["album"].get_text(),
            album_artist=self.entries["album_artist"].get_text(),
            genre=self.entries["genre"].get_text(),
            year=self.entries["year"].get_text(),
            track_number=trk,
            new_cover_image=self._selected_cover,
        )
        self._on_saved(updated)
        self.close()


class LyricsEditorDialog(Gtk.Window):
    """Offline Synced (.lrc) Lyrics Editor with one-click timestamp stamping."""

    def __init__(
        self,
        parent: Gtk.Window,
        item: MediaItem,
        get_position: Callable[[], float],
        on_saved: Callable[[], None],
    ):
        super().__init__(transient_for=parent, modal=True, title=f"Lyrics — {item.title}")
        self.set_resizable(True)
        self.set_default_size(560, 520)
        self.set_size_request(340, 280)
        self.item = item
        self._get_position = get_position
        self._on_saved = on_saved

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(14)
        root.set_margin_bottom(14)
        root.set_margin_start(16)
        root.set_margin_end(16)
        self.set_child(root)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.lbl_status = Gtk.Label(
            label="Supports synced [mm:ss.xx] LRC format or plain text — saved offline as .lrc",
            xalign=0,
        )
        self.lbl_status.add_css_class("trad-subtitle")
        self.lbl_status.set_hexpand(True)
        self.btn_fetch = Gtk.Button(label="Auto-Find Online")
        self.btn_fetch.add_css_class("trad-action-btn")
        self.btn_fetch.connect("clicked", self._on_fetch_online)
        btn_stamp = Gtk.Button(label="+ Timestamp")
        btn_stamp.add_css_class("trad-action-btn")
        btn_stamp.connect("clicked", self._on_insert_timestamp)
        top.append(self.lbl_status)
        top.append(self.btn_fetch)
        top.append(btn_stamp)
        root.append(top)

        sc = Gtk.ScrolledWindow()
        sc.set_vexpand(True)
        self.text_view = Gtk.TextView()
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        raw, _ = load_lyrics_for_media(item.path)
        self.text_view.get_buffer().set_text(raw)
        sc.set_child(self.text_view)
        root.append(sc)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btns.set_halign(Gtk.Align.END)
        btn_close = Gtk.Button(label="Cancel")
        btn_close.add_css_class("trad-action-btn")
        btn_close.connect("clicked", lambda _b: self.close())
        btn_save = Gtk.Button(label="Save Offline Lyrics (.lrc)")
        btn_save.add_css_class("trad-primary-btn")
        btn_save.connect("clicked", self._on_save)
        btns.append(btn_close)
        btns.append(btn_save)
        root.append(btns)

    def _on_fetch_online(self, _btn) -> None:
        self.btn_fetch.set_sensitive(False)
        self.lbl_status.set_label("Searching LRCLIB & Lyrics.ovh…")

        def done(_path: str, res: LyricsResult | None) -> None:
            def apply() -> bool:
                self.btn_fetch.set_sensitive(True)
                if res is None:
                    self.lbl_status.set_label("No online match found for this track.")
                else:
                    self.text_view.get_buffer().set_text(res.raw_text)
                    self.lbl_status.set_label(f"Loaded from {res.source} — click Save to store .lrc")
                return False

            GLib.idle_add(apply)

        auto_find_lyrics_async(
            media_path=self.item.path,
            title=self.item.title,
            artist=self.item.artist,
            album=self.item.album,
            duration=self.item.duration,
            on_result=done,
            allow_online=True,
            force_refresh=True,
        )

    def _on_insert_timestamp(self, _btn) -> None:
        pos = max(0.0, self._get_position())
        m = int(pos // 60)
        s = pos % 60.0
        tag = f"[{m:02d}:{s:05.2f}] "
        buf = self.text_view.get_buffer()
        buf.insert_at_cursor(tag)

    def _on_save(self, _btn) -> None:
        buf = self.text_view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        save_lyrics_sidecar(self.item.path, text)
        self._on_saved()
        self.close()


class SleepTimerDialog(Gtk.Window):
    """Stellio Sleep Timer with smooth 10-second volume fade-out & End-of-Track option."""

    def __init__(self, parent: Gtk.Window, timer: SleepTimer):
        super().__init__(transient_for=parent, modal=True, title="Sleep Timer")
        self.set_resizable(True)
        self.set_default_size(380, 310)
        self.set_size_request(300, 240)
        self.timer = timer

        outer_sc = Gtk.ScrolledWindow()
        outer_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer_sc.set_vexpand(True)
        self.set_child(outer_sc)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(18)
        root.set_margin_bottom(18)
        root.set_margin_start(18)
        root.set_margin_end(18)
        outer_sc.set_child(root)

        title = Gtk.Label(label="Sleep Timer with Smooth Fade-Out", xalign=0)
        title.add_css_class("trad-title-md")
        sub = Gtk.Label(
            label="Gradually lowers audio volume over the final 10 seconds before pausing",
            xalign=0,
        )
        sub.add_css_class("trad-subtitle")
        sub.set_wrap(True)
        root.append(title)
        root.append(sub)

        rem = timer.remaining_seconds()
        status_txt = (
            "Active: Pause after current track"
            if timer.end_of_track_mode
            else (f"Active: {format_duration(rem)} remaining" if rem is not None else "Status: Inactive")
        )
        lbl_status = Gtk.Label(label=status_txt, xalign=0)
        lbl_status.add_css_class("trad-badge")
        root.append(lbl_status)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_min_children_per_line(3)
        flow.set_max_children_per_line(3)
        flow.set_column_spacing(8)
        flow.set_row_spacing(8)
        for mins in (5, 10, 15, 30, 45, 60):
            b = Gtk.Button(label=f"{mins} min")
            b.add_css_class("trad-action-btn")
            b.connect("clicked", self._start_mins, mins)
            flow.append(b)
        root.append(flow)

        custom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.spin_custom = Gtk.SpinButton.new_with_range(1, 360, 5)
        self.spin_custom.set_value(20)
        btn_custom = Gtk.Button(label="Start Custom (min)")
        btn_custom.add_css_class("trad-primary-btn")
        btn_custom.set_hexpand(True)
        btn_custom.connect("clicked", lambda _b: self._start_mins(None, self.spin_custom.get_value()))
        custom_row.append(self.spin_custom)
        custom_row.append(btn_custom)
        root.append(custom_row)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_eot = Gtk.Button(label="End of Current Track")
        btn_eot.add_css_class("trad-action-btn")
        btn_eot.set_hexpand(True)
        btn_eot.connect("clicked", self._start_eot)
        btn_cancel = Gtk.Button(label="Cancel Timer")
        btn_cancel.add_css_class("trad-action-btn")
        btn_cancel.connect("clicked", self._cancel_timer)
        bottom.append(btn_eot)
        bottom.append(btn_cancel)
        root.append(bottom)

    def _start_mins(self, _btn, mins: float) -> None:
        self.timer.start_minutes(mins)
        self.close()

    def _start_eot(self, _btn) -> None:
        self.timer.start_end_of_track()
        self.close()

    def _cancel_timer(self, _btn) -> None:
        self.timer.cancel()
        self.close()


class FolderManagerDialog(Gtk.Window):
    """Manage watched Music & Video folders, trigger deep scans, and clean missing files."""

    def __init__(
        self,
        parent: Gtk.Window,
        settings: SettingsManager,
        library: MediaLibrary,
        on_scan_paths: Callable[[list[str]], None],
        on_library_changed: Callable[[], None],
    ):
        super().__init__(transient_for=parent, modal=True, title="Media Folders & Library Scanner")
        self.set_resizable(True)
        self.set_default_size(560, 420)
        self.set_size_request(340, 280)
        self.settings = settings
        self.library = library
        self._on_scan_paths = on_scan_paths
        self._on_library_changed = on_library_changed

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(16)
        root.set_margin_bottom(16)
        root.set_margin_start(18)
        root.set_margin_end(18)
        self.set_child(root)

        hdr = Gtk.Label(label="Watched Music & Video Folders", xalign=0)
        hdr.add_css_class("trad-title-md")
        sub = Gtk.Label(
            label="Scanned folders automatically separate Audio tracks into Music and Videos into the Videos tab.",
            xalign=0,
        )
        sub.add_css_class("trad-subtitle")
        sub.set_wrap(True)
        root.append(hdr)
        root.append(sub)

        sc = Gtk.ScrolledWindow()
        sc.set_vexpand(True)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("trad-list")
        sc.set_child(self.listbox)
        root.append(sc)

        self._refresh_list()

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_add = Gtk.Button(label="+ Add Folder…")
        btn_add.add_css_class("trad-primary-btn")
        btn_add.connect("clicked", self._on_add_folder)

        btn_rescan = Gtk.Button(label="Rescan All")
        btn_rescan.add_css_class("trad-action-btn")
        btn_rescan.connect("clicked", self._on_rescan_all)

        btn_clean = Gtk.Button(label="Remove Missing")
        btn_clean.add_css_class("trad-action-btn")
        btn_clean.connect("clicked", self._on_clean_missing)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)

        btn_done = Gtk.Button(label="Done")
        btn_done.add_css_class("trad-action-btn")
        btn_done.connect("clicked", lambda _b: self.close())

        btns.append(btn_add)
        btns.append(btn_rescan)
        btns.append(btn_clean)
        btns.append(spacer)
        btns.append(btn_done)
        root.append(btns)

    def _refresh_list(self) -> None:
        while child := self.listbox.get_first_child():
            self.listbox.remove(child)
        folders = list(self.settings.get("watched_folders", []) or [])
        if not folders:
            empty = Gtk.Label(label="No folders added yet — click '+ Add Folder…' or drag folders onto the player.")
            empty.add_css_class("trad-subtitle")
            empty.set_margin_top(24)
            self.listbox.append(empty)
            return
        for folder in folders:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_margin_top(4)
            row.set_margin_bottom(4)
            lbl = Gtk.Label(label=folder, xalign=0)
            lbl.set_hexpand(True)
            lbl.set_ellipsize(2)
            btn_rm = Gtk.Button(label="Remove")
            btn_rm.add_css_class("trad-action-btn")
            btn_rm.connect("clicked", self._on_remove_folder, folder)
            row.append(lbl)
            row.append(btn_rm)
            self.listbox.append(row)

    def _on_add_folder(self, _btn) -> None:
        dlg = Gtk.FileDialog(title="Select Music or Video Folder")
        dlg.select_folder(self, None, self._on_folder_picked)

    def _on_folder_picked(self, dlg: Gtk.FileDialog, res) -> None:
        try:
            f = dlg.select_folder_finish(res)
            if f and f.get_path():
                path = f.get_path()
                folders = list(self.settings.get("watched_folders", []) or [])
                if path not in folders:
                    folders.append(path)
                    self.settings.set("watched_folders", folders)
                self._refresh_list()
                self._on_scan_paths([path])
        except Exception:
            pass

    def _on_remove_folder(self, _btn, folder: str) -> None:
        folders = [f for f in (self.settings.get("watched_folders", []) or []) if f != folder]
        self.settings.set("watched_folders", folders)
        self._refresh_list()

    def _on_rescan_all(self, _btn) -> None:
        folders = list(self.settings.get("watched_folders", []) or [])
        if folders:
            self._on_scan_paths(folders)
        self.close()

    def _on_clean_missing(self, _btn) -> None:
        self.library.remove_missing_files()
        self._on_library_changed()
