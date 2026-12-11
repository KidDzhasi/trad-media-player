"""2-Step Preview & Confirm Import Dialog for YouTube, Spotify, SoundCloud, Deezer, Apple Music & More."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gtk  # noqa: E402

from trad_player.core.importer import (  # noqa: E402
    ImportPlan,
    ImportResult,
    MediaDownloader,
    TrackSpec,
    detect_service,
)
from trad_player.core.library import format_duration  # noqa: E402
from trad_player.core.settings import SettingsManager  # noqa: E402


class ImportMediaDialog(Gtk.Window):
    """2-Step Importer: Step 1 loads & previews exact song matches; Step 2 downloads ONLY user-confirmed songs."""

    def __init__(
        self,
        parent: Gtk.Window,
        settings: SettingsManager,
        on_imported: Callable[[list[str], str, bool], None],
    ):
        super().__init__(transient_for=parent, modal=True, title="Import & Confirm Media")
        self.set_resizable(True)
        self.set_default_size(680, 560)
        self.set_size_request(360, 320)
        self.settings = settings
        self._on_imported = on_imported
        self._downloader = MediaDownloader()
        self._running = False
        self._plan: ImportPlan | None = None
        self._row_checks: list[Gtk.CheckButton] = []

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(14)
        root.set_margin_bottom(14)
        root.set_margin_start(16)
        root.set_margin_end(16)
        self.set_child(root)

        hdr = Gtk.Label(label="Import from YouTube, Spotify, SoundCloud, Deezer & More", xalign=0)
        hdr.add_css_class("trad-title-md")
        sub = Gtk.Label(
            label="Step 1: Load & verify the exact song matches below. Step 2: Confirm & download only the checked songs.",
            xalign=0,
        )
        sub.add_css_class("trad-subtitle")
        sub.set_wrap(True)
        root.append(hdr)
        root.append(sub)

        # URL / Search + Load Preview Button
        url_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.entry_url = Gtk.Entry()
        self.entry_url.set_placeholder_text("Paste Spotify/YouTube/SoundCloud/Deezer URL or type a song name…")
        self.entry_url.set_hexpand(True)
        self.entry_url.add_css_class("trad-entry")
        self.entry_url.connect("changed", self._on_url_changed)
        self.entry_url.connect("activate", lambda _e: self._on_preview_clicked(None))
        url_row.append(self.entry_url)

        self.lbl_service = Gtk.Label(label="Ready")
        self.lbl_service.add_css_class("trad-badge")
        self.lbl_service.set_valign(Gtk.Align.CENTER)
        url_row.append(self.lbl_service)

        self.btn_preview = Gtk.Button(label="Load & Preview")
        self.btn_preview.add_css_class("trad-primary-btn")
        self.btn_preview.connect("clicked", self._on_preview_clicked)
        url_row.append(self.btn_preview)
        root.append(url_row)

        # Download Options Row (horizontally scrollable so Import window shrinks smoothly)
        opt_sc = Gtk.ScrolledWindow()
        opt_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        opt_sc.set_vexpand(False)
        opt_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        opt_box.add_css_class("trad-card")

        opt_box.append(Gtk.Label(label="Type:"))
        self.dd_mode = Gtk.DropDown.new_from_strings(["Music (Audio)", "Video (MP4)"])
        self.dd_mode.connect("notify::selected", self._on_mode_changed)
        opt_box.append(self.dd_mode)

        self.lbl_fmt = Gtk.Label(label="Format:")
        opt_box.append(self.lbl_fmt)
        self.dd_audio_fmt = Gtk.DropDown.new_from_strings(["MP3 (320k)", "FLAC", "M4A", "Opus"])
        opt_box.append(self.dd_audio_fmt)

        self.dd_video_qual = Gtk.DropDown.new_from_strings(["Best (4K)", "1080p", "720p"])
        self.dd_video_qual.set_visible(False)
        opt_box.append(self.dd_video_qual)

        sp = Gtk.Box()
        sp.set_hexpand(True)
        opt_box.append(sp)

        self.chk_autoplay = Gtk.CheckButton(label="Play when done")
        self.chk_autoplay.set_active(True)
        opt_box.append(self.chk_autoplay)
        opt_sc.set_child(opt_box)
        root.append(opt_sc)

        # Playlist name + Select All / None bar (shown once tracks are loaded)
        self.confirm_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.confirm_bar.set_visible(False)
        self.confirm_bar.append(Gtk.Label(label="Playlist:"))
        self.entry_playlist_name = Gtk.Entry()
        self.entry_playlist_name.set_placeholder_text("Optional playlist name…")
        self.entry_playlist_name.set_hexpand(True)
        self.entry_playlist_name.add_css_class("trad-entry")
        self.confirm_bar.append(self.entry_playlist_name)

        btn_sel_all = Gtk.Button(label="Select All")
        btn_sel_all.add_css_class("trad-tiny-btn")
        btn_sel_all.connect("clicked", lambda _b: self._set_all_selected(True))
        btn_sel_none = Gtk.Button(label="None")
        btn_sel_none.add_css_class("trad-tiny-btn")
        btn_sel_none.connect("clicked", lambda _b: self._set_all_selected(False))
        self.confirm_bar.append(btn_sel_all)
        self.confirm_bar.append(btn_sel_none)
        root.append(self.confirm_bar)

        # Progress bar + status
        self.lbl_progress = Gtk.Label(
            label="Paste a link and click 'Load & Preview' to verify songs before downloading.",
            xalign=0,
        )
        self.lbl_progress.add_css_class("trad-subtitle")
        self.lbl_progress.set_ellipsize(3)
        root.append(self.lbl_progress)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_fraction(0.0)
        root.append(self.progress_bar)

        # Preview Checklist / Download Log Stack
        self.body_stack = Gtk.Stack()
        self.body_stack.set_vexpand(True)
        root.append(self.body_stack)

        # 1. Interactive Track Confirmation List
        sc_list = Gtk.ScrolledWindow()
        sc_list.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.preview_listbox = Gtk.ListBox()
        self.preview_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.preview_listbox.add_css_class("trad-list")
        sc_list.set_child(self.preview_listbox)
        self.body_stack.add_named(sc_list, "preview")

        # 2. Live Download Log
        sc_log = Gtk.ScrolledWindow()
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        sc_log.set_child(self.log_view)
        self.body_stack.add_named(sc_log, "log")

        self.body_stack.set_visible_child_name("preview")

        # Bottom Action Row
        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)

        self.btn_cancel = Gtk.Button(label="Close")
        self.btn_cancel.add_css_class("trad-action-btn")
        self.btn_cancel.connect("clicked", self._on_cancel_clicked)

        self.btn_confirm = Gtk.Button(label="Confirm & Download Selected (0)")
        self.btn_confirm.add_css_class("trad-primary-btn")
        self.btn_confirm.set_sensitive(False)
        self.btn_confirm.connect("clicked", self._on_confirm_download)

        btns.append(self.btn_cancel)
        btns.append(self.btn_confirm)
        root.append(btns)

        self.connect("close-request", self._on_close_request)

    def _on_url_changed(self, entry: Gtk.Entry) -> None:
        txt = entry.get_text().strip()
        self.lbl_service.set_label(detect_service(txt) if txt else "Ready")

    def _on_mode_changed(self, dd: Gtk.DropDown, _pspec) -> None:
        is_video = dd.get_selected() == 1
        self.dd_audio_fmt.set_visible(not is_video)
        self.dd_video_qual.set_visible(is_video)
        self.lbl_fmt.set_label("Quality:" if is_video else "Format:")

    # ------------------------------------------------------------------
    # Step 1: Load & Preview Songs (No Download Yet!)
    # ------------------------------------------------------------------
    def _on_preview_clicked(self, _btn) -> None:
        if self._running:
            return
        query = self.entry_url.get_text().strip()
        if not query:
            self.lbl_progress.set_label("Enter a link or song name first.")
            return

        self._running = True
        self._plan = None
        self.btn_preview.set_sensitive(False)
        self.btn_confirm.set_sensitive(False)
        self.btn_cancel.set_label("Cancel")
        self.confirm_bar.set_visible(False)
        self.body_stack.set_visible_child_name("preview")
        self._clear_preview_list()
        self.progress_bar.set_fraction(0.05)

        def worker() -> None:
            try:
                plan = self._downloader.preview_import(
                    query,
                    on_progress=lambda f, m: GLib.idle_add(self._update_progress, f, m),
                )
                GLib.idle_add(self._on_preview_ready, plan, None)
            except Exception as exc:
                GLib.idle_add(self._on_preview_ready, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _clear_preview_list(self) -> None:
        while child := self.preview_listbox.get_first_child():
            self.preview_listbox.remove(child)
        self._row_checks.clear()

    def _on_preview_ready(self, plan: ImportPlan | None, error: str | None) -> bool:
        self._running = False
        self.btn_preview.set_sensitive(True)
        self.btn_cancel.set_label("Close")

        if error or plan is None or not plan.tracks:
            self.lbl_progress.set_label(f"Preview failed: {error or 'No songs found.'}")
            self.progress_bar.set_fraction(0.0)
            return False

        self._plan = plan
        self.confirm_bar.set_visible(True)
        self.entry_playlist_name.set_text(plan.collection_title or "")
        self._populate_preview_rows(plan.tracks)
        self._update_confirm_button_count()
        self.lbl_progress.set_label(
            f"Verify the {len(plan.tracks)} song match(es) below — uncheck any wrong song or click 'Alt Match', then Confirm."
        )
        return False

    def _populate_preview_rows(self, tracks: list[TrackSpec]) -> None:
        self._clear_preview_list()
        for tr in tracks:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_top(5)
            row.set_margin_bottom(5)
            row.set_margin_start(4)
            row.set_margin_end(4)

            chk = Gtk.CheckButton()
            chk.set_active(tr.selected and tr.resolved_url is not None)
            chk.set_sensitive(tr.resolved_url is not None)
            chk.set_valign(Gtk.Align.CENTER)
            chk.connect("toggled", self._on_row_toggled, tr)
            self._row_checks.append(chk)
            row.append(chk)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.set_hexpand(True)
            req_lbl = Gtk.Label(
                label=f"{tr.title}" + (f" — {tr.artist}" if tr.artist else ""),
                xalign=0,
            )
            req_lbl.add_css_class("trad-title-md")
            req_lbl.set_ellipsize(3)
            col.append(req_lbl)

            match_lbl = Gtk.Label(xalign=0)
            match_lbl.add_css_class("trad-subtitle")
            match_lbl.set_ellipsize(3)
            self._set_match_label_text(match_lbl, tr)
            col.append(match_lbl)
            row.append(col)

            # Allow cycling through alternative YouTube candidates if match #1 isn't the right song!
            if len(tr.candidates) > 1:
                btn_alt = Gtk.Button(label=f"Alt Match (1/{len(tr.candidates)})")
                btn_alt.add_css_class("trad-tiny-btn")
                btn_alt.set_valign(Gtk.Align.CENTER)
                btn_alt.set_tooltip_text("Cycle to the next YouTube match if this one is wrong")
                btn_alt.connect("clicked", self._on_cycle_candidate, tr, match_lbl, btn_alt)
                row.append(btn_alt)

            self.preview_listbox.append(row)

    @staticmethod
    def _set_match_label_text(lbl: Gtk.Label, tr: TrackSpec) -> None:
        cand = tr.active_candidate
        if cand is None:
            lbl.set_label("No playable match found (uncheck or search manually)")
            return
        dur_str = format_duration(cand.duration) if cand.duration > 0 else "?:??"
        exp_str = f" (expected {format_duration(tr.expected_duration)})" if tr.expected_duration > 0 else ""
        up = f" • {cand.uploader}" if cand.uploader else ""
        lbl.set_label(f"Matched: {cand.title} [{dur_str}{exp_str}]{up}")

    def _on_cycle_candidate(self, _btn, tr: TrackSpec, match_lbl: Gtk.Label, btn_alt: Gtk.Button) -> None:
        if not tr.candidates:
            return
        tr.selected_candidate_idx = (tr.selected_candidate_idx + 1) % len(tr.candidates)
        self._set_match_label_text(match_lbl, tr)
        btn_alt.set_label(f"Alt Match ({tr.selected_candidate_idx + 1}/{len(tr.candidates)})")

    def _on_row_toggled(self, chk: Gtk.CheckButton, tr: TrackSpec) -> None:
        tr.selected = chk.get_active()
        self._update_confirm_button_count()

    def _set_all_selected(self, val: bool) -> None:
        if not self._plan:
            return
        for chk, tr in zip(self._row_checks, self._plan.tracks):
            if tr.resolved_url is not None:
                chk.set_active(val)
                tr.selected = val
        self._update_confirm_button_count()

    def _update_confirm_button_count(self) -> None:
        if not self._plan:
            self.btn_confirm.set_sensitive(False)
            self.btn_confirm.set_label("Confirm & Download Selected (0)")
            return
        cnt = sum(1 for t in self._plan.tracks if t.selected and t.resolved_url)
        self.btn_confirm.set_label(f"Confirm & Download Selected ({cnt})")
        self.btn_confirm.set_sensitive(cnt > 0 and not self._running)

    # ------------------------------------------------------------------
    # Step 2: Download ONLY Confirmed Tracks
    # ------------------------------------------------------------------
    def _on_confirm_download(self, _btn) -> None:
        if self._running or not self._plan:
            return
        selected_tracks = [t for t in self._plan.tracks if t.selected and t.resolved_url]
        if not selected_tracks:
            return

        is_video = self.dd_mode.get_selected() == 1
        mode = "video" if is_video else "audio"
        audio_fmts = ["mp3", "flac", "m4a", "opus"]
        video_quals = ["best", "1080", "720"]
        afmt = audio_fmts[min(len(audio_fmts) - 1, self.dd_audio_fmt.get_selected())]
        vqual = video_quals[min(len(video_quals) - 1, self.dd_video_qual.get_selected())]
        pl_name = self.entry_playlist_name.get_text().strip()

        default_base = (Path.home() / "Videos" / "Trad Downloads") if is_video else (Path.home() / "Music" / "Trad Downloads")
        dest_dir = Path(
            self.settings.get("download_video_dir" if is_video else "download_music_dir", str(default_base))
        ).expanduser()

        self._running = True
        self.btn_preview.set_sensitive(False)
        self.btn_confirm.set_sensitive(False)
        self.btn_cancel.set_label("Cancel Download")
        self.progress_bar.set_fraction(0.02)
        self.log_view.get_buffer().set_text("")
        self.body_stack.set_visible_child_name("log")

        def worker() -> None:
            res = self._downloader.download_confirmed(
                tracks=selected_tracks,
                playlist_name=pl_name,
                mode=mode,
                audio_format=afmt,
                video_quality=vqual,
                dest_dir=dest_dir,
                on_progress=lambda f, m: GLib.idle_add(self._update_progress, f, m),
                on_log=lambda m: GLib.idle_add(self._append_log, m),
            )
            GLib.idle_add(self._on_download_finished, res, str(dest_dir))

        threading.Thread(target=worker, daemon=True).start()

    def _append_log(self, msg: str) -> bool:
        buf = self.log_view.get_buffer()
        buf.insert(buf.get_end_iter(), msg + "\n")
        mark = buf.create_mark(None, buf.get_end_iter(), False)
        self.log_view.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
        return False

    def _update_progress(self, frac: float, msg: str) -> bool:
        self.progress_bar.set_fraction(max(0.0, min(1.0, frac)))
        self.lbl_progress.set_label(msg)
        return False

    def _on_download_finished(self, res: ImportResult, dest_folder: str) -> bool:
        self._running = False
        self.btn_preview.set_sensitive(True)
        self.btn_cancel.set_label("Close")
        self._update_confirm_button_count()

        if res.cancelled:
            self.lbl_progress.set_label("Download cancelled.")
            self._append_log("Cancelled by user.")
        elif res.downloaded_paths:
            folders = list(self.settings.get("watched_folders", []) or [])
            if dest_folder not in folders and Path(dest_folder).exists():
                folders.append(dest_folder)
                self.settings.set("watched_folders", folders)
            self.progress_bar.set_fraction(1.0)
            self.lbl_progress.set_label(
                f"Imported {len(res.downloaded_paths)} confirmed item(s)"
                + (f" into playlist '{res.playlist_name}'" if res.playlist_name else "")
            )
            self._on_imported(res.downloaded_paths, res.playlist_name, self.chk_autoplay.get_active())
        else:
            err_msg = res.errors[0] if res.errors else "No media could be downloaded."
            self.lbl_progress.set_label(f"Download failed: {err_msg}")
            for e in res.errors:
                self._append_log(f"Error: {e}")
        return False

    def _on_cancel_clicked(self, _btn) -> None:
        if self._running:
            self._downloader.cancel()
        else:
            self.close()

    def _on_close_request(self, _win) -> bool:
        if self._running:
            self._downloader.cancel()
        return False
