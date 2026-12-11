"""Zero-freeze in-process Pillow -> Gdk.MemoryTexture async thumbnail cache (avoids Glycin subprocess stalls on Fedora)."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from PIL import Image, ImageDraw, ImageOps  # noqa: E402

_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="trad-thumb")
_CACHE: OrderedDict[tuple[str, int, int, int], Gdk.Texture] = OrderedDict()
_MAX_CACHE = 400


def _decode_texture(image_path: str, width: int, height: int, radius: int) -> Gdk.Texture | None:
    p = Path(image_path)
    if not p.exists():
        return None
    try:
        with Image.open(p) as im:
            im = ImageOps.fit(im.convert("RGBA"), (width, height), method=Image.Resampling.BILINEAR)
            if radius > 0:
                mask = Image.new("L", (width, height), 0)
                draw = ImageDraw.Draw(mask)
                draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
                im.putalpha(mask)
            raw = im.tobytes()
            gbytes = GLib.Bytes.new(raw)
            return Gdk.MemoryTexture.new(width, height, Gdk.MemoryFormat.R8G8B8A8, gbytes, width * 4)
    except Exception:
        return None


def get_cached_texture(image_path: str, width: int, height: int, radius: int = 8) -> Gdk.Texture | None:
    key = (image_path, width, height, radius)
    tex = _CACHE.get(key)
    if tex is not None:
        _CACHE.move_to_end(key)
    return tex


def load_texture_async(
    image_path: str,
    width: int,
    height: int,
    callback: Callable[[Gdk.Texture | None], None],
    radius: int = 8,
) -> None:
    """Return cached Gdk.Texture immediately or decode in background thread without blocking GTK."""
    if not image_path:
        callback(None)
        return
    cached = get_cached_texture(image_path, width, height, radius)
    if cached is not None:
        callback(cached)
        return

    key = (image_path, width, height, radius)

    def worker() -> None:
        tex = _decode_texture(image_path, width, height, radius)
        if tex is not None:
            _CACHE[key] = tex
            _CACHE.move_to_end(key)
            while len(_CACHE) > _MAX_CACHE:
                _CACHE.popitem(last=False)
        GLib.idle_add(lambda: (callback(tex), False)[1])

    _EXECUTOR.submit(worker)


def make_async_picture(
    image_path: str,
    width: int,
    height: int,
    radius: int = 8,
    fallback_icon: str = "audio-x-generic-symbolic",
) -> Gtk.Widget:
    """Create a fixed-size Gtk.Picture / fallback icon container that populates asynchronously."""
    stack = Gtk.Stack()
    stack.set_size_request(width, height)
    stack.set_hexpand(False)
    stack.set_vexpand(False)
    stack.set_halign(Gtk.Align.START)
    stack.set_valign(Gtk.Align.CENTER)
    stack.set_transition_type(Gtk.StackTransitionType.NONE)

    ph = Gtk.Box()
    ph.add_css_class("trad-thumb-placeholder")
    ph.set_size_request(width, height)
    ph.set_hexpand(False)
    ph.set_vexpand(False)
    ph.set_halign(Gtk.Align.CENTER)
    ph.set_valign(Gtk.Align.CENTER)
    ic = Gtk.Image.new_from_icon_name(fallback_icon)
    ic.set_pixel_size(max(16, min(width, height) // 2))
    ic.set_halign(Gtk.Align.CENTER)
    ic.set_valign(Gtk.Align.CENTER)
    ph.append(ic)
    stack.add_named(ph, "ph")

    pic = Gtk.Picture()
    pic.set_size_request(width, height)
    pic.set_hexpand(False)
    pic.set_vexpand(False)
    pic.set_can_shrink(True)
    pic.set_content_fit(Gtk.ContentFit.COVER)
    stack.add_named(pic, "img")

    if not image_path:
        stack.set_visible_child_name("ph")
        return stack

    cached = get_cached_texture(image_path, width, height, radius)
    if cached is not None:
        pic.set_paintable(cached)
        stack.set_visible_child_name("img")
        return stack

    stack.set_visible_child_name("ph")

    def on_loaded(tex: Gdk.Texture | None) -> None:
        if tex is not None and pic.get_parent() is not None:
            pic.set_paintable(tex)
            stack.set_visible_child_name("img")

    load_texture_async(image_path, width, height, on_loaded, radius=radius)
    return stack
