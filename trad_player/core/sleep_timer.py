"""Stellio-style Sleep Timer with smooth audio fade-out and 'end of track' mode."""

from __future__ import annotations

import time
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402


class SleepTimer:
    """Countdown sleep timer with graceful 10-second volume fade-out."""

    FADE_SECONDS = 10.0

    def __init__(
        self,
        on_fade_multiplier: Callable[[float], None],
        on_timeout: Callable[[], None],
        on_tick: Callable[[int | None, bool], None] | None = None,
    ):
        self._on_fade = on_fade_multiplier
        self._on_timeout = on_timeout
        self._on_tick = on_tick
        self._end_time: float | None = None
        self._end_of_track: bool = False
        self._source_id: int | None = None

    @property
    def is_active(self) -> bool:
        return self._end_time is not None or self._end_of_track

    @property
    def end_of_track_mode(self) -> bool:
        return self._end_of_track

    def remaining_seconds(self) -> int | None:
        if self._end_time is None:
            return None
        return max(0, int(round(self._end_time - time.monotonic())))

    def start_minutes(self, minutes: float) -> None:
        self.cancel()
        self._end_of_track = False
        self._end_time = time.monotonic() + max(5.0, minutes * 60.0)
        self._on_fade(1.0)
        self._source_id = GLib.timeout_add(250, self._tick)
        if self._on_tick:
            self._on_tick(self.remaining_seconds(), False)

    def start_end_of_track(self) -> None:
        self.cancel()
        self._end_of_track = True
        self._end_time = None
        self._on_fade(1.0)
        if self._on_tick:
            self._on_tick(None, True)

    def notify_track_ended(self) -> bool:
        """Called by player on EOS; returns True if playback should pause for sleep."""
        if self._end_of_track:
            self._end_of_track = False
            self._on_fade(1.0)
            if self._on_tick:
                self._on_tick(None, False)
            self._on_timeout()
            return True
        return False

    def cancel(self) -> None:
        if self._source_id is not None:
            GLib.source_remove(self._source_id)
            self._source_id = None
        self._end_time = None
        self._end_of_track = False
        self._on_fade(1.0)
        if self._on_tick:
            self._on_tick(None, False)

    def _tick(self) -> bool:
        if self._end_time is None:
            self._source_id = None
            return False
        rem = self._end_time - time.monotonic()
        if rem <= 0.0:
            self._end_time = None
            self._source_id = None
            self._on_fade(0.0)
            self._on_timeout()
            # Restore multiplier after pause so next manual play has full volume
            GLib.timeout_add(300, self._restore_fade)
            if self._on_tick:
                self._on_tick(None, False)
            return False
        if rem <= self.FADE_SECONDS:
            self._on_fade(max(0.0, rem / self.FADE_SECONDS))
        if self._on_tick:
            self._on_tick(int(round(rem)), False)
        return True

    def _restore_fade(self) -> bool:
        self._on_fade(1.0)
        return False
