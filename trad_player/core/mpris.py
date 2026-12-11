"""MPRIS2 D-Bus integration for native Linux desktop media keys & lock-screen controls."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

MPRIS_BUS_NAME = "org.mpris.MediaPlayer2.TradMediaPlayer"
MPRIS_OBJECT_PATH = "/org/mpris/MediaPlayer2"

MPRIS_XML = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise"/>
    <method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Next"/>
    <method name="Previous"/>
    <method name="Pause"/>
    <method name="PlayPause"/>
    <method name="Stop"/>
    <method name="Play"/>
    <method name="Seek"><arg direction="in" name="Offset" type="x"/></method>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Rate" type="d" access="readwrite"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Position" type="x" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>
"""


class MPRISService:
    """Publishes Trad Media Player over org.mpris.MediaPlayer2 when a session D-Bus is available."""

    def __init__(
        self,
        on_play: Callable[[], None],
        on_pause: Callable[[], None],
        on_play_pause: Callable[[], None],
        on_next: Callable[[], None],
        on_previous: Callable[[], None],
        on_stop: Callable[[], None],
        on_seek: Callable[[float], None],
        on_raise: Callable[[], None],
        on_quit: Callable[[], None],
        get_state: Callable[[], dict[str, Any]],
    ):
        self._callbacks = {
            "Play": on_play,
            "Pause": on_pause,
            "PlayPause": on_play_pause,
            "Next": on_next,
            "Previous": on_previous,
            "Stop": on_stop,
            "Raise": on_raise,
            "Quit": on_quit,
        }
        self._on_seek = on_seek
        self._get_state = get_state
        self._conn: Gio.DBusConnection | None = None
        self._owner_id: int | None = None
        self._reg_ids: list[int] = []

        try:
            self._node_info = Gio.DBusNodeInfo.new_for_xml(MPRIS_XML)
            self._owner_id = Gio.bus_own_name(
                Gio.BusType.SESSION,
                MPRIS_BUS_NAME,
                Gio.BusNameOwnerFlags.NONE,
                self._on_bus_acquired,
                None,
                None,
            )
        except Exception:
            self._owner_id = None

    def _on_bus_acquired(self, conn: Gio.DBusConnection, _name: str) -> None:
        self._conn = conn
        for iface in self._node_info.interfaces:
            try:
                rid = conn.register_object(
                    MPRIS_OBJECT_PATH,
                    iface,
                    self._on_method_call,
                    self._on_get_property,
                    None,
                )
                self._reg_ids.append(rid)
            except Exception:
                pass

    def _on_method_call(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        _iface: str,
        method: str,
        params: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        try:
            if method == "Seek":
                offset_us = params.unpack()[0]
                self._on_seek(offset_us / 1_000_000.0)
            elif method in self._callbacks:
                self._callbacks[method]()
            invocation.return_value(None)
        except Exception:
            invocation.return_value(None)

    def _build_metadata_variant(self, st: dict[str, Any]) -> GLib.Variant:
        item = st.get("item")
        if item is None:
            return GLib.Variant("a{sv}", {})
        meta: dict[str, GLib.Variant] = {
            "mpris:trackid": GLib.Variant("o", f"/io/trad/MediaPlayer/track/{item.id}"),
            "mpris:length": GLib.Variant("x", int(max(0.0, item.duration) * 1_000_000)),
            "xesam:title": GLib.Variant("s", item.title),
            "xesam:artist": GLib.Variant("as", [item.artist or "Unknown Artist"]),
            "xesam:album": GLib.Variant("s", item.album or "Unknown Album"),
        }
        if item.cover_path and Path(item.cover_path).exists():
            meta["mpris:artUrl"] = GLib.Variant("s", Path(item.cover_path).resolve().as_uri())
        return GLib.Variant("a{sv}", meta)

    def _on_get_property(
        self,
        _conn: Gio.DBusConnection,
        _sender: str,
        _path: str,
        iface: str,
        prop: str,
    ) -> GLib.Variant:
        st = self._get_state()
        if iface == "org.mpris.MediaPlayer2":
            mapping = {
                "CanQuit": GLib.Variant("b", True),
                "CanRaise": GLib.Variant("b", True),
                "HasTrackList": GLib.Variant("b", False),
                "Identity": GLib.Variant("s", "Trad Media Player"),
                "DesktopEntry": GLib.Variant("s", "trad-media-player"),
                "SupportedUriSchemes": GLib.Variant("as", ["file"]),
                "SupportedMimeTypes": GLib.Variant(
                    "as", ["audio/mpeg", "audio/flac", "audio/ogg", "video/mp4", "video/x-matroska"]
                ),
            }
            return mapping.get(prop, GLib.Variant("s", ""))

        status = "Playing" if st.get("playing") else ("Paused" if st.get("item") else "Stopped")
        mapping = {
            "PlaybackStatus": GLib.Variant("s", status),
            "Rate": GLib.Variant("d", float(st.get("speed", 1.0))),
            "Metadata": self._build_metadata_variant(st),
            "Volume": GLib.Variant("d", float(st.get("volume", 0.85))),
            "Position": GLib.Variant("x", int(max(0.0, st.get("position", 0.0)) * 1_000_000)),
            "CanGoNext": GLib.Variant("b", True),
            "CanGoPrevious": GLib.Variant("b", True),
            "CanPlay": GLib.Variant("b", True),
            "CanPause": GLib.Variant("b", True),
            "CanSeek": GLib.Variant("b", True),
            "CanControl": GLib.Variant("b", True),
        }
        return mapping.get(prop, GLib.Variant("b", False))

    def notify_changed(self) -> None:
        if self._conn is None:
            return
        try:
            st = self._get_state()
            status = "Playing" if st.get("playing") else ("Paused" if st.get("item") else "Stopped")
            changed = {
                "PlaybackStatus": GLib.Variant("s", status),
                "Metadata": self._build_metadata_variant(st),
                "Volume": GLib.Variant("d", float(st.get("volume", 0.85))),
            }
            self._conn.emit_signal(
                None,
                MPRIS_OBJECT_PATH,
                "org.freedesktop.DBus.Properties",
                "PropertiesChanged",
                GLib.Variant("(sa{sv}as)", ("org.mpris.MediaPlayer2.Player", changed, [])),
            )
        except Exception:
            pass

    def shutdown(self) -> None:
        if self._conn:
            for rid in self._reg_ids:
                try:
                    self._conn.unregister_object(rid)
                except Exception:
                    pass
        if self._owner_id:
            try:
                Gio.bus_unown_name(self._owner_id)
            except Exception:
                pass
            self._owner_id = None
