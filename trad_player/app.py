"""Application entry point for Trad Media Player."""

from __future__ import annotations

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
from gi.repository import Adw, Gio  # noqa: E402

from trad_player.core.constants import APP_ID  # noqa: E402
from trad_player.ui.main_window import TradMainWindow  # noqa: E402


class TradMediaPlayerApp(Adw.Application):
    """GTK4 / Libadwaita application supporting single-instance file/folder opening."""

    def __init__(self, headless: bool = False):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
        )
        self.headless = headless
        self.win: TradMainWindow | None = None

    def do_activate(self) -> None:
        if self.win is None:
            self.win = TradMainWindow(self, headless=self.headless)
            self.win.present()
        else:
            self.win.present_from_background()

    def do_open(self, files, _n_files: int, _hint: str) -> None:
        self.do_activate()
        paths = [f.get_path() for f in files if f.get_path()]
        if paths and self.win is not None:
            self.win.ingest_and_play_dropped_paths(paths, autoplay=True)


def main(argv: list[str] | None = None) -> int:
    headless = os.environ.get("TRAD_HEADLESS", "0") == "1"
    app = TradMediaPlayerApp(headless=headless)
    return app.run(argv if argv is not None else sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
