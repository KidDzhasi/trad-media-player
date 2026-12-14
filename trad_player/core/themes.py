"""Trad-inspired Chameleon dynamic cover tinting, 8 distinct themes, and auto Day/Night switching."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Tuple

from PIL import Image


RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class ThemeSpec:
    id: str
    name: str
    subtitle: str
    is_dark: bool
    cover_style: str  # "rounded", "soft_elevated", "vinyl", "sharp_oled", "squircle", "capsule", "glass_float", "deck"
    radius_card: int
    radius_button: int
    default_accent: RGB
    default_secondary: RGB
    base_bg: RGB
    surface_bg: RGB
    surface_alt: RGB
    text_primary: RGB
    text_secondary: RGB
    border_alpha: float
    ambient_gradient: bool = False
    capsule_transport: bool = False
    metallic_trim: bool = False
    seekbar_style: str = "waveform"  # "waveform", "needle", "laser", "wavy", "hairline", "glow_pill", "led_segments"
    spectrum_style: str = "bars"     # "bars", "analog", "spikes", "pills", "ticks", "ribbon", "led_vu"
    dock_style: str = "spotify"      # "spotify", "light_float", "turntable", "oled_redline", "material_pill", "capsule", "glass_float", "retro_deck"


THEMES: dict[str, ThemeSpec] = {
    "chameleon_dark": ThemeSpec(
        id="chameleon_dark",
        name="Chameleon Dark",
        subtitle="Adaptive obsidian aurora with mirrored waveform & glowing play orb",
        is_dark=True,
        cover_style="rounded",
        radius_card=16,
        radius_button=999,
        default_accent=(0, 224, 198),
        default_secondary=(79, 134, 247),
        base_bg=(17, 19, 24),
        surface_bg=(26, 29, 36),
        surface_alt=(35, 39, 49),
        text_primary=(244, 246, 250),
        text_secondary=(160, 168, 184),
        border_alpha=0.12,
        ambient_gradient=True,
        seekbar_style="waveform",
        spectrum_style="bars",
        dock_style="spotify",
    ),
    "chameleon_light": ThemeSpec(
        id="chameleon_light",
        name="Chameleon Light",
        subtitle="Porcelain daytime glass cards with elevated floating player bar",
        is_dark=False,
        cover_style="soft_elevated",
        radius_card=18,
        radius_button=999,
        default_accent=(62, 118, 228),
        default_secondary=(0, 184, 169),
        base_bg=(242, 245, 250),
        surface_bg=(255, 255, 255),
        surface_alt=(232, 237, 246),
        text_primary=(20, 24, 34),
        text_secondary=(96, 106, 124),
        border_alpha=0.10,
        ambient_gradient=True,
        seekbar_style="waveform",
        spectrum_style="bars",
        dock_style="light_float",
    ),
    "vinyl_classic": ThemeSpec(
        id="vinyl_classic",
        name="Vinyl Classic",
        subtitle="Spinning vinyl platter, tonearm, orbital arc & gold turntable dock",
        is_dark=True,
        cover_style="vinyl",
        radius_card=14,
        radius_button=999,
        default_accent=(246, 196, 69),
        default_secondary=(217, 119, 6),
        base_bg=(18, 15, 13),
        surface_bg=(28, 24, 20),
        surface_alt=(40, 34, 28),
        text_primary=(250, 245, 238),
        text_secondary=(174, 165, 154),
        border_alpha=0.16,
        ambient_gradient=True,
        seekbar_style="needle",
        spectrum_style="analog",
        dock_style="turntable",
    ),
    "redline": ThemeSpec(
        id="redline",
        name="Redline",
        subtitle="Pitch-black OLED cockpit with sharp angular trim & laser scrubber",
        is_dark=True,
        cover_style="sharp_oled",
        radius_card=4,
        radius_button=4,
        default_accent=(255, 42, 75),
        default_secondary=(255, 108, 64),
        base_bg=(2, 2, 4),
        surface_bg=(10, 10, 14),
        surface_alt=(18, 18, 24),
        text_primary=(252, 252, 255),
        text_secondary=(148, 148, 164),
        border_alpha=0.28,
        ambient_gradient=False,
        seekbar_style="laser",
        spectrum_style="spikes",
        dock_style="oled_redline",
    ),
    "material_you": ThemeSpec(
        id="material_you",
        name="Material You",
        subtitle="Expressive squircle play control, wavy seekbar & plush tonal pills",
        is_dark=True,
        cover_style="squircle",
        radius_card=26,
        radius_button=18,
        default_accent=(208, 188, 255),
        default_secondary=(194, 231, 255),
        base_bg=(20, 18, 24),
        surface_bg=(33, 31, 38),
        surface_alt=(46, 43, 54),
        text_primary=(236, 230, 242),
        text_secondary=(182, 174, 196),
        border_alpha=0.06,
        ambient_gradient=True,
        seekbar_style="wavy",
        spectrum_style="pills",
        dock_style="material_pill",
    ),
    "flat_minimal": ThemeSpec(
        id="flat_minimal",
        name="Flat Minimal",
        subtitle="Crisp monochrome canvas with floating obsidian capsule deck & hairline",
        is_dark=False,
        cover_style="capsule",
        radius_card=10,
        radius_button=999,
        default_accent=(16, 185, 129),
        default_secondary=(14, 165, 233),
        base_bg=(250, 250, 252),
        surface_bg=(255, 255, 255),
        surface_alt=(240, 242, 246),
        text_primary=(15, 18, 24),
        text_secondary=(96, 104, 118),
        border_alpha=0.14,
        capsule_transport=True,
        seekbar_style="hairline",
        spectrum_style="ticks",
        dock_style="capsule",
    ),
    "glass_ambient": ThemeSpec(
        id="glass_ambient",
        name="Glass Ambient",
        subtitle="Translucent frosted glass panes, ribbon spectrum & luminous glow pill",
        is_dark=True,
        cover_style="glass_float",
        radius_card=22,
        radius_button=999,
        default_accent=(56, 189, 248),
        default_secondary=(167, 139, 250),
        base_bg=(11, 18, 34),
        surface_bg=(22, 34, 58),
        surface_alt=(36, 54, 86),
        text_primary=(244, 248, 255),
        text_secondary=(176, 198, 228),
        border_alpha=0.26,
        ambient_gradient=True,
        seekbar_style="glow_pill",
        spectrum_style="ribbon",
        dock_style="glass_float",
    ),
    "retro_deck": ThemeSpec(
        id="retro_deck",
        name="Retro Deck",
        subtitle="Brushed steel hi-fi deck, tactile hardware keys & LED segment meters",
        is_dark=False,
        cover_style="deck",
        radius_card=6,
        radius_button=6,
        default_accent=(217, 119, 6),
        default_secondary=(13, 148, 136),
        base_bg=(206, 211, 218),
        surface_bg=(226, 230, 236),
        surface_alt=(188, 195, 205),
        text_primary=(20, 24, 30),
        text_secondary=(68, 76, 88),
        border_alpha=0.30,
        metallic_trim=True,
        seekbar_style="led_segments",
        spectrum_style="led_vu",
        dock_style="retro_deck",
    ),
}

THEME_ORDER = [
    "chameleon_dark",
    "chameleon_light",
    "vinyl_classic",
    "redline",
    "material_you",
    "flat_minimal",
    "glass_ambient",
    "retro_deck",
]


@dataclass
class ResolvedPalette:
    spec: ThemeSpec
    accent: RGB
    secondary: RGB
    bg: RGB
    surface: RGB
    surface_alt: RGB
    text: RGB
    text_muted: RGB
    on_accent: RGB

    def hex(self, rgb: RGB) -> str:
        return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"

    def rgba(self, rgb: RGB, alpha: float) -> str:
        return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {alpha:.3f})"

    def norm(self, rgb: RGB) -> tuple[float, float, float]:
        return (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)


def _blend(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] * (1.0 - t) + b[0] * t)),
        int(round(a[1] * (1.0 - t) + b[1] * t)),
        int(round(a[2] * (1.0 - t) + b[2] * t)),
    )


def _luminance(rgb: RGB) -> float:
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255.0


def _ensure_readable_accent(rgb: RGB, is_dark: bool) -> RGB:
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    s = max(0.45, min(0.92, s))
    if is_dark:
        v = max(0.72, min(0.98, v))
    else:
        v = max(0.42, min(0.76, v))
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))


_COVER_COLOR_CACHE: dict[str, tuple[RGB, RGB] | None] = {}


def extract_cover_colors(image_path: str | None) -> tuple[RGB, RGB] | None:
    """Extract dominant vibrant primary and secondary colors from album art / thumbnail (cached)."""
    if not image_path:
        return None
    if image_path in _COVER_COLOR_CACHE:
        return _COVER_COLOR_CACHE[image_path]
    if not Path(image_path).exists():
        return None
    try:
        with Image.open(image_path) as im:
            im = im.convert("RGB").resize((48, 48), Image.Resampling.BILINEAR)
            quant = im.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
            palette = quant.getpalette() or []
            counts = quant.getcolors() or []
            candidates: list[tuple[float, RGB]] = []
            for count, idx in counts:
                base = idx * 3
                if base + 2 >= len(palette):
                    continue
                rgb = (palette[base], palette[base + 1], palette[base + 2])
                h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
                vibrancy = (s ** 1.4) * (1.0 - abs(v - 0.62))
                score = vibrancy * 0.72 + (count / (48 * 48)) * 0.28
                candidates.append((score, rgb))
            if not candidates:
                _COVER_COLOR_CACHE[image_path] = None
                return None
            candidates.sort(key=lambda x: x[0], reverse=True)
            primary = candidates[0][1]
            secondary = candidates[1][1] if len(candidates) > 1 else primary
            h1, s1, v1 = colorsys.rgb_to_hsv(primary[0] / 255.0, primary[1] / 255.0, primary[2] / 255.0)
            h2, s2, v2 = colorsys.rgb_to_hsv(secondary[0] / 255.0, secondary[1] / 255.0, secondary[2] / 255.0)
            if abs(h1 - h2) < 0.08:
                r, g, b = colorsys.hsv_to_rgb((h1 + 0.14) % 1.0, max(0.5, s1), max(0.65, v1))
                secondary = (int(r * 255), int(g * 255), int(b * 255))
            res = (primary, secondary)
            _COVER_COLOR_CACHE[image_path] = res
            return res
    except Exception:
        return None


def resolve_active_theme_id(
    theme_id: str,
    auto_day_night: bool,
    day_theme_id: str,
    night_theme_id: str,
    day_start_hour: int = 7,
    night_start_hour: int = 19,
    now_hour: int | None = None,
) -> str:
    """Resolve theme ID considering Time-of-Day automatic Day/Night switcher."""
    if auto_day_night:
        hour = datetime.now().hour if now_hour is None else now_hour
        if day_start_hour <= hour < night_start_hour:
            return day_theme_id if day_theme_id in THEMES else "chameleon_light"
        return night_theme_id if night_theme_id in THEMES else "chameleon_dark"
    return theme_id if theme_id in THEMES else "chameleon_dark"


def build_palette(
    theme_id: str,
    cover_colors: tuple[RGB, RGB] | None = None,
    chameleon_enabled: bool = True,
) -> ResolvedPalette:
    spec = THEMES.get(theme_id, THEMES["chameleon_dark"])
    if chameleon_enabled and cover_colors is not None:
        raw_p, raw_s = cover_colors
        if spec.id == "redline":
            # Keep Redline's fierce crimson soul subtly harmonized with cover art
            accent = _ensure_readable_accent(_blend(spec.default_accent, raw_p, 0.35), True)
            secondary = _ensure_readable_accent(raw_s, True)
        else:
            accent = _ensure_readable_accent(raw_p, spec.is_dark)
            secondary = _ensure_readable_accent(raw_s, spec.is_dark)
    else:
        accent = spec.default_accent
        secondary = spec.default_secondary

    # Chameleon tinting of background & elevated surfaces
    if chameleon_enabled and cover_colors is not None:
        tint_strength = 0.16 if spec.id == "glass_ambient" else (0.09 if spec.is_dark else 0.05)
        if spec.id == "redline":
            tint_strength = 0.03
        bg = _blend(spec.base_bg, accent, tint_strength)
        surface = _blend(spec.surface_bg, accent, tint_strength * 1.15)
        surface_alt = _blend(spec.surface_alt, secondary, tint_strength * 1.2)
    else:
        bg = spec.base_bg
        surface = spec.surface_bg
        surface_alt = spec.surface_alt

    on_accent = (12, 14, 18) if _luminance(accent) > 0.56 else (250, 252, 255)
    return ResolvedPalette(
        spec=spec,
        accent=accent,
        secondary=secondary,
        bg=bg,
        surface=surface,
        surface_alt=surface_alt,
        text=spec.text_primary,
        text_muted=spec.text_secondary,
        on_accent=on_accent,
    )


def generate_gtk_css(p: ResolvedPalette) -> str:
    """Generate clean, rich GTK4 CSS matching the active Trad theme & Chameleon cover palette."""
    s = p.spec
    bg_hex = p.hex(p.bg)
    surf_hex = p.hex(p.surface)
    alt_hex = p.hex(p.surface_alt)
    acc_hex = p.hex(p.accent)
    sec_hex = p.hex(p.secondary)
    txt_hex = p.hex(p.text)
    mut_hex = p.hex(p.text_muted)
    on_acc_hex = p.hex(p.on_accent)
    border_col = p.rgba(p.accent if s.id == "redline" else p.text, s.border_alpha)
    glass_surf = p.rgba(p.surface, 0.72 if s.id == "glass_ambient" else 0.94)
    glass_alt = p.rgba(p.surface_alt, 0.76 if s.id == "glass_ambient" else 0.96)

    if s.ambient_gradient:
        if s.id == "glass_ambient":
            win_bg = (
                f"linear-gradient(145deg, {p.rgba(p.accent, 0.34)} 0%, "
                f"{p.hex(p.bg)} 48%, {p.rgba(p.secondary, 0.28)} 100%)"
            )
        elif s.is_dark:
            win_bg = (
                f"linear-gradient(155deg, {p.rgba(p.accent, 0.16)} 0%, "
                f"{bg_hex} 42%, {p.rgba(p.secondary, 0.11)} 100%)"
            )
        else:
            win_bg = (
                f"linear-gradient(155deg, {p.rgba(p.accent, 0.12)} 0%, "
                f"{bg_hex} 48%, {p.rgba(p.secondary, 0.10)} 100%)"
            )
    elif s.metallic_trim:
        win_bg = f"linear-gradient(180deg, #dde1e7 0%, {bg_hex} 50%, #c6ccd6 100%)"
    else:
        win_bg = f"linear-gradient(180deg, {bg_hex}, {bg_hex})"

    play_btn_radius = f"{min(s.radius_button, 28)}px"
    transport_dock_bg = (
        "#12141a" if s.capsule_transport else glass_surf
    )
    transport_dock_fg = "#f8fafc" if s.capsule_transport else txt_hex

    return f"""
    window, .trad-root {{
        background-color: {bg_hex};
        background-image: {win_bg};
        color: {txt_hex};
    }}

    headerbar.trad-header {{
        background-color: {glass_surf};
        background-image: none;
        color: {txt_hex};
        border-bottom: 1px solid {border_col};
        box-shadow: none;
        min-height: 52px;
        padding: 4px 10px;
    }}

    .trad-brand-title {{
        font-weight: 800;
        font-size: 15px;
        letter-spacing: 0.4px;
        color: {txt_hex};
    }}

    .trad-brand-sub {{
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.2px;
        color: {acc_hex};
    }}

    /* Top Mode Tabs: Music / Videos / Now Playing / EQ & DSP / Themes */
    .trad-tab-strip {{
        background-color: {glass_alt};
        border-radius: {max(10, s.radius_card - 2)}px;
        padding: 3px;
        border: 1px solid {border_col};
    }}

    button.trad-tab-btn {{
        background-color: transparent;
        background-image: none;
        color: {mut_hex};
        border: none;
        box-shadow: none;
        border-radius: {max(8, s.radius_card - 4)}px;
        padding: 6px 14px;
        font-weight: 700;
        font-size: 13px;
        transition: none;
    }}

    button.trad-tab-btn:hover {{
        color: {txt_hex};
        background-color: {p.rgba(p.accent, 0.14)};
    }}

    button.trad-tab-btn.active {{
        background-color: {acc_hex};
        color: {on_acc_hex};
        box-shadow: 0 2px 10px {p.rgba(p.accent, 0.35)};
    }}

    /* Cards & Panels */
    .trad-card {{
        background-color: {glass_surf};
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
        padding: 14px;
        box-shadow: 0 4px 18px rgba(0, 0, 0, {0.26 if s.is_dark else 0.08});
    }}

    .trad-hero-card {{
        background-color: {glass_surf};
        background-image: linear-gradient(145deg, {p.rgba(p.accent, 0.22)} 0%, {glass_surf} 55%, {p.rgba(p.secondary, 0.16)} 100%);
        border: 1px solid {p.rgba(p.accent, 0.32)};
        border-radius: {s.radius_card + 4}px;
        padding: 18px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, {0.35 if s.is_dark else 0.10});
    }}

    .trad-sub-pill {{
        background-color: transparent;
        background-image: none;
        color: {mut_hex};
        border: 1px solid transparent;
        box-shadow: none;
        border-radius: 999px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
        transition: none;
    }}

    .trad-sub-pill:hover {{
        color: {txt_hex};
        background-color: {p.rgba(p.text, 0.07)};
    }}

    .trad-sub-pill.active {{
        background-color: {p.rgba(p.accent, 0.20)};
        color: {acc_hex};
        border-color: {p.rgba(p.accent, 0.45)};
    }}

    /* Buttons */
    button.trad-action-btn {{
        background-color: {glass_alt};
        background-image: none;
        color: {txt_hex};
        border: 1px solid {border_col};
        border-radius: {min(s.radius_card, 12)}px;
        padding: 6px 12px;
        font-weight: 600;
        font-size: 12px;
        box-shadow: none;
        transition: none;
    }}

    button.trad-action-btn:hover {{
        border-color: {p.rgba(p.accent, 0.55)};
        background-color: {p.rgba(p.accent, 0.16)};
    }}

    button.trad-primary-btn {{
        background-color: {acc_hex};
        background-image: linear-gradient(135deg, {acc_hex}, {sec_hex});
        color: {on_acc_hex};
        border: none;
        border-radius: {min(s.radius_card, 12)}px;
        padding: 7px 15px;
        font-weight: 700;
        font-size: 12px;
        box-shadow: 0 3px 12px {p.rgba(p.accent, 0.35)};
        transition: none;
    }}

    button.trad-icon-btn {{
        background-color: transparent;
        background-image: none;
        color: {txt_hex};
        border: none;
        box-shadow: none;
        border-radius: 999px;
        min-width: 36px;
        min-height: 36px;
        padding: 6px;
        transition: none;
    }}

    button.trad-icon-btn:hover {{
        background-color: {p.rgba(p.accent, 0.16)};
        color: {acc_hex};
    }}

    button.trad-icon-btn.active {{
        color: {acc_hex};
        background-color: {p.rgba(p.accent, 0.18)};
    }}

    button.trad-play-btn {{
        background-color: {acc_hex};
        background-image: linear-gradient(135deg, {acc_hex}, {sec_hex});
        color: {on_acc_hex};
        border: none;
        border-radius: {play_btn_radius};
        min-width: 52px;
        min-height: 52px;
        padding: 0;
        box-shadow: 0 6px 20px {p.rgba(p.accent, 0.45)};
        transition: none;
    }}

    button.trad-play-btn:hover {{
        box-shadow: 0 8px 26px {p.rgba(p.accent, 0.65)};
    }}

    button.trad-mini-play-btn {{
        background-color: {acc_hex};
        background-image: linear-gradient(135deg, {acc_hex}, {sec_hex});
        color: {on_acc_hex};
        border: none;
        border-radius: {play_btn_radius};
        min-width: 40px;
        min-height: 40px;
        padding: 0;
        box-shadow: 0 3px 12px {p.rgba(p.accent, 0.38)};
        transition: none;
    }}

    /* Bottom Dock / Transport Capsule */
    .trad-player-dock {{
        background-color: {transport_dock_bg};
        color: {transport_dock_fg};
        border-top: 1px solid {border_col};
        padding: 10px 18px;
    }}

    .trad-player-dock label,
    .trad-player-dock .trad-title-md {{
        color: {transport_dock_fg};
    }}

    .trad-player-dock .trad-subtitle {{
        color: {"rgba(248, 250, 252, 0.72)" if s.capsule_transport else mut_hex};
    }}

    .trad-player-dock button.trad-icon-btn {{
        color: {transport_dock_fg};
    }}

    .trad-player-dock button.trad-action-btn {{
        background-color: {"rgba(255, 255, 255, 0.12)" if s.capsule_transport else glass_alt};
        color: {transport_dock_fg};
        border-color: {"rgba(255, 255, 255, 0.22)" if s.capsule_transport else border_col};
    }}

    .trad-capsule-bar {{
        background-color: {transport_dock_bg};
        color: {transport_dock_fg};
        border: 1px solid {p.rgba(p.accent, 0.30)};
        border-radius: {999 if s.capsule_transport else s.radius_card}px;
        padding: 8px 18px;
    }}

    .trad-capsule-bar button.trad-icon-btn {{
        color: {transport_dock_fg};
    }}

    /* Track Rows & Video Cards */
    list.trad-list, listbox.trad-list {{
        background-color: transparent;
    }}

    listbox.trad-list row {{
        background-color: transparent;
        border-radius: {max(6, s.radius_card - 6)}px;
        margin: 2px 4px;
        padding: 4px 8px;
        transition: background-color 140ms ease;
    }}

    listbox.trad-list row:hover {{
        background-color: {p.rgba(p.accent, 0.10)};
    }}

    listbox.trad-list row:selected,
    listbox.trad-list row.playing-row {{
        background-color: {p.rgba(p.accent, 0.22)};
        border-left: 3px solid {acc_hex};
    }}

    .trad-video-card {{
        background-color: {glass_surf};
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
        padding: 10px;
        transition: border-color 150ms ease;
    }}

    .trad-video-card:hover {{
        border-color: {acc_hex};
    }}

    .trad-album-card {{
        background-color: {glass_surf};
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
        padding: 10px;
    }}

    .trad-album-card:hover {{
        border-color: {acc_hex};
    }}

    /* Typography & Badges */
    .trad-title-lg {{
        font-size: 21px;
        font-weight: 800;
        color: {txt_hex};
    }}

    .trad-title-md {{
        font-size: 15px;
        font-weight: 700;
        color: {txt_hex};
    }}

    .trad-subtitle {{
        font-size: 12px;
        color: {mut_hex};
    }}

    .trad-accent-text {{
        color: {acc_hex};
        font-weight: 700;
    }}

    .trad-badge {{
        background-color: {p.rgba(p.accent, 0.18)};
        color: {acc_hex};
        border: 1px solid {p.rgba(p.accent, 0.42)};
        border-radius: 999px;
        padding: 2px 9px;
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 0.6px;
    }}

    .trad-video-badge {{
        background-color: rgba(8, 10, 14, 0.82);
        color: #ffffff;
        border-radius: 6px;
        padding: 2px 7px;
        font-size: 10px;
        font-weight: 700;
    }}

    /* Drop Zone Banner */
    .trad-drop-overlay {{
        background-color: {p.rgba(p.accent, 0.22)};
        border: 2px dashed {acc_hex};
        border-radius: {s.radius_card + 4}px;
        padding: 24px;
    }}

    /* Search & Inputs */
    entry.trad-entry, searchentry.trad-entry {{
        background-color: {glass_alt};
        color: {txt_hex};
        border: 1px solid {border_col};
        border-radius: {min(s.radius_card, 12)}px;
        padding: 6px 12px;
        caret-color: {acc_hex};
    }}

    entry.trad-entry:focus, searchentry.trad-entry:focus {{
        border-color: {acc_hex};
    }}

    /* Scales & Sliders (EQ & DSP) */
    scale trough {{
        background-color: {p.rgba(p.text, 0.16)};
        border-radius: 999px;
        min-height: 5px;
        min-width: 5px;
    }}

    scale highlight {{
        background-color: {acc_hex};
        background-image: linear-gradient(90deg, {acc_hex}, {sec_hex});
        border-radius: 999px;
        transition: none;
    }}

    scale.vertical highlight {{
        background-image: linear-gradient(0deg, {acc_hex}, {sec_hex});
    }}

    scale slider {{
        background-color: {txt_hex};
        border: 2px solid {acc_hex};
        border-radius: 999px;
        min-width: 15px;
        min-height: 15px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.35);
    }}

    switch {{
        background-color: {p.rgba(p.text, 0.20)};
        border-radius: 999px;
    }}

    switch:checked {{
        background-color: {acc_hex};
    }}

    /* DSP Effect Cards */
    .trad-dsp-card {{
        background-color: {glass_surf};
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
        padding: 12px 14px;
    }}

    .trad-dsp-card.dsp-active {{
        border-color: {p.rgba(p.accent, 0.58)};
        background-image: linear-gradient(155deg, {p.rgba(p.accent, 0.12)}, {glass_surf});
    }}

    /* Lyrics Active Line */
    .trad-lyric-line {{
        font-size: 14px;
        color: {mut_hex};
        padding: 4px 8px;
    }}

    .trad-lyric-active {{
        font-size: 17px;
        font-weight: 800;
        color: {acc_hex};
        padding: 6px 8px;
    }}

    /* Video Stage */
    .trad-video-stage {{
        background-color: #050608;
        border-radius: {s.radius_card}px;
        border: 1px solid {border_col};
    }}

    /* Theme Preview Cards */
    .trad-theme-card {{
        background-color: {glass_surf};
        border: 2px solid {border_col};
        border-radius: {s.radius_card}px;
        padding: 14px;
    }}

    .trad-theme-card.selected-theme {{
        border-color: {acc_hex};
        box-shadow: 0 0 0 2px {p.rgba(p.accent, 0.30)};
    }}

    scrollbar slider {{
        background-color: {p.rgba(p.accent, 0.35)};
        border-radius: 999px;
        min-width: 6px;
        min-height: 6px;
    }}

    /* Spotify-Smooth 3-Pane Floating Workspace Architecture */
    .trad-topbar {{
        background-color: {bg_hex};
        background-image: none;
        color: {txt_hex};
        border-bottom: none;
        box-shadow: none;
        min-height: 54px;
        padding: 6px 12px;
    }}

    .trad-pane {{
        background-color: {glass_surf};
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
    }}

    .trad-main-pane {{
        background-color: {glass_surf};
        background-image: linear-gradient(180deg, {p.rgba(p.accent, 0.16 if s.is_dark else 0.10)} 0%, {glass_surf} 260px);
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
    }}

    .trad-right-pane {{
        background-color: {glass_surf};
        background-image: linear-gradient(180deg, {p.rgba(p.secondary, 0.14 if s.is_dark else 0.08)} 0%, {glass_surf} 280px);
        border: 1px solid {border_col};
        border-radius: {s.radius_card}px;
    }}

    .trad-search-pill {{
        background-color: {glass_alt};
        color: {txt_hex};
        border: 1px solid {border_col};
        border-radius: 999px;
        padding: 7px 16px;
        min-height: 36px;
        caret-color: {acc_hex};
    }}

    .trad-search-pill:focus {{
        border-color: {acc_hex};
        background-color: {glass_surf};
    }}

    .trad-nav-section {{
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 1.1px;
        color: {mut_hex};
        margin-top: 8px;
        margin-bottom: 2px;
        padding-left: 10px;
    }}

    button.trad-nav-item {{
        background-color: transparent;
        background-image: none;
        color: {mut_hex};
        border: none;
        box-shadow: none;
        border-radius: {max(8, s.radius_card - 6)}px;
        padding: 8px 12px;
        font-weight: 600;
        font-size: 13px;
        transition: none;
    }}

    button.trad-nav-item:hover {{
        color: {txt_hex};
        background-color: {p.rgba(p.text, 0.07)};
    }}

    button.trad-nav-item.active {{
        color: {txt_hex};
        background-color: {p.rgba(p.accent, 0.22)};
        font-weight: 700;
    }}

    /* Spotify-style Quick Access Horizontal Tiles */
    button.trad-quick-tile {{
        background-color: {glass_alt};
        background-image: none;
        color: {txt_hex};
        border: 1px solid {border_col};
        border-radius: {max(8, s.radius_card - 6)}px;
        padding: 0px;
        box-shadow: none;
        transition: none;
    }}

    button.trad-quick-tile:hover {{
        background-color: {p.rgba(p.accent, 0.20)};
        border-color: {p.rgba(p.accent, 0.45)};
    }}

    .trad-thumb-placeholder {{
        background-color: {p.rgba(p.accent, 0.16)};
        border-radius: 8px;
        color: {acc_hex};
    }}

    .trad-track-header {{
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.7px;
        color: {mut_hex};
        padding: 4px 12px;
        border-bottom: 1px solid {border_col};
    }}

    /* True Edge-to-Edge Fullscreen Cinema + YouTube-Style Hover Bottom Control OSD */
    .trad-fullscreen-stage {{
        background-color: #000000;
        border: none;
        border-radius: 0px;
    }}

    .trad-fs-osd {{
        background-color: transparent;
        background-image: linear-gradient(180deg, rgba(0, 0, 0, 0.0) 0%, rgba(0, 0, 0, 0.78) 38%, rgba(0, 0, 0, 0.94) 100%);
        color: #ffffff;
        padding: 26px 24px 16px 24px;
    }}

    .trad-fs-osd label {{
        color: #ffffff;
    }}

    .trad-fs-osd .trad-subtitle {{
        color: rgba(255, 255, 255, 0.78);
    }}

    .trad-fs-osd button.trad-icon-btn {{
        color: #ffffff;
    }}

    .trad-fs-osd button.trad-icon-btn:hover {{
        background-color: rgba(255, 255, 255, 0.16);
        color: {acc_hex};
    }}

    .trad-fs-osd button.trad-action-btn {{
        background-color: rgba(255, 255, 255, 0.14);
        color: #ffffff;
        border-color: rgba(255, 255, 255, 0.25);
    }}

    .trad-fs-osd button.trad-action-btn:hover {{
        background-color: {p.rgba(p.accent, 0.35)};
        border-color: {acc_hex};
    }}

    menubutton.trad-menu-btn > button {{
        background-color: transparent;
        background-image: none;
        color: {txt_hex};
        border: none;
        box-shadow: none;
        border-radius: 999px;
        min-width: 36px;
        min-height: 36px;
        padding: 6px;
    }}

    menubutton.trad-menu-btn > button:hover {{
        background-color: {p.rgba(p.accent, 0.16)};
        color: {acc_hex};
    }}

    /* Clickable App Icon Button (opens/pins Library drawer like Spotify) */
    button.trad-logo-btn {{
        background-color: transparent;
        background-image: none;
        border: 1px solid transparent;
        box-shadow: none;
        border-radius: 10px;
        padding: 4px;
        min-width: 36px;
        min-height: 36px;
        transition: none;
    }}

    button.trad-logo-btn:hover {{
        background-color: {p.rgba(p.accent, 0.16)};
        border-color: {p.rgba(p.accent, 0.35)};
    }}

    button.trad-logo-btn.active {{
        background-color: {p.rgba(p.accent, 0.24)};
        border-color: {p.rgba(p.accent, 0.55)};
    }}

    /* Auto-Hide Left Library Drawer & Subtle Left-Edge Hover Line */
    .trad-drawer-pane {{
        background-color: {p.rgba(p.surface, 0.97)};
        border: 1px solid {p.rgba(p.accent, 0.32)};
        border-radius: {s.radius_card}px;
        box-shadow: 6px 8px 28px rgba(0, 0, 0, {0.55 if s.is_dark else 0.18});
    }}

    .trad-edge-line {{
        background-color: {p.rgba(p.accent, 0.38)};
        border-radius: 999px;
        min-width: 3px;
        margin-top: 64px;
        margin-bottom: 64px;
        margin-left: 2px;
    }}

    .trad-edge-zone:hover .trad-edge-line {{
        background-color: {acc_hex};
    }}

    button.trad-tiny-btn {{
        background-color: {glass_alt};
        background-image: none;
        color: {txt_hex};
        border: 1px solid {border_col};
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 700;
        min-height: 24px;
        box-shadow: none;
        transition: none;
    }}

    button.trad-tiny-btn:hover {{
        border-color: {acc_hex};
        background-color: {p.rgba(p.accent, 0.18)};
    }}

    /* Draggable Split-Pane Handle (adjustable Now Playing / Library width) */
    paned.trad-paned > separator {{
        background-color: transparent;
        min-width: 6px;
        min-height: 6px;
        margin-top: 24px;
        margin-bottom: 24px;
        border-radius: 999px;
        transition: none;
    }}

    paned.trad-paned > separator:hover {{
        background-color: {p.rgba(p.accent, 0.55)};
    }}

    .trad-right-drawer {{
        background-color: {p.rgba(p.surface, 0.98)};
        border: 1px solid {p.rgba(p.accent, 0.36)};
        border-radius: {s.radius_card}px;
        box-shadow: -8px 8px 30px rgba(0, 0, 0, {0.58 if s.is_dark else 0.22});
    }}

    /* Compact Height Mode (Quarter-Screen Tiles & Mini-Player <= 470px tall) */
    .trad-short-window headerbar.trad-topbar {{
        min-height: 36px;
        padding-top: 1px;
        padding-bottom: 1px;
    }}

    .trad-short-window .trad-player-dock {{
        padding: 4px 10px;
    }}

    .trad-short-window button.trad-mini-play-btn {{
        min-width: 32px;
        min-height: 32px;
    }}
    """ + _generate_theme_signature_css(p)


def _generate_theme_signature_css(p: ResolvedPalette) -> str:
    """Distinct per-theme structural UI design overrides so each of the 8 themes has its own look."""
    s = p.spec
    acc_hex = p.hex(p.accent)
    sec_hex = p.hex(p.secondary)
    txt_hex = p.hex(p.text)
    on_acc_hex = p.hex(p.on_accent)

    if s.dock_style == "oled_redline":
        return f"""
        .trad-main-pane, .trad-right-pane {{
            border: 1.5px solid {p.rgba(p.accent, 0.42)};
            border-radius: 4px;
            background-color: #07070b;
        }}
        .trad-player-dock {{
            background-color: #030305;
            border-top: 2px solid {acc_hex};
            border-radius: 0px;
        }}
        button.trad-mini-play-btn, button.trad-play-btn {{
            border-radius: 4px;
            border: 1.5px solid {acc_hex};
            background-image: linear-gradient(180deg, {acc_hex}, {sec_hex});
            box-shadow: 0 0 16px {p.rgba(p.accent, 0.55)};
        }}
        button.trad-tab-btn {{
            border-radius: 3px;
            letter-spacing: 0.7px;
        }}
        .trad-badge {{
            border-radius: 2px;
            letter-spacing: 1.1px;
        }}
        """

    if s.dock_style == "turntable":
        return f"""
        .trad-right-pane {{
            background-image: radial-gradient(circle at 50% 24%, {p.rgba(p.accent, 0.16)} 0%, {p.rgba(p.surface, 0.96)} 68%);
            border: 1px solid {p.rgba(p.accent, 0.35)};
        }}
        .trad-player-dock {{
            background-image: linear-gradient(180deg, {p.rgba(p.surface_alt, 0.95)}, {p.rgba(p.bg, 0.98)});
            border-top: 1px solid {p.rgba(p.accent, 0.42)};
        }}
        button.trad-mini-play-btn, button.trad-play-btn {{
            border: 2px solid {p.rgba(p.accent, 0.92)};
            background-image: radial-gradient(circle at 35% 30%, {acc_hex}, {sec_hex});
            box-shadow: 0 0 18px {p.rgba(p.accent, 0.45)};
        }}
        """

    if s.dock_style == "material_pill":
        return f"""
        .trad-main-pane, .trad-right-pane {{
            border: none;
            border-radius: 26px;
            background-color: {p.rgba(p.surface, 0.94)};
        }}
        .trad-player-dock {{
            background-color: {p.rgba(p.surface_alt, 0.96)};
            margin: 4px 10px 8px 10px;
            border-radius: 28px;
            border: none;
            box-shadow: 0 6px 22px rgba(0, 0, 0, 0.32);
        }}
        button.trad-mini-play-btn, button.trad-play-btn {{
            border-radius: 14px;
            background-image: none;
            background-color: {acc_hex};
            color: {on_acc_hex};
        }}
        button.trad-icon-btn {{
            background-color: {p.rgba(p.text, 0.06)};
            border-radius: 16px;
        }}
        """

    if s.dock_style == "capsule":
        return f"""
        .trad-main-pane, .trad-right-pane {{
            border: 1px solid rgba(15, 18, 24, 0.10);
            border-radius: 10px;
            box-shadow: none;
        }}
        .trad-player-dock {{
            background-color: #101218;
            color: #f8fafc;
            margin: 6px 20px 10px 20px;
            border-radius: 999px;
            border: 1px solid rgba(255, 255, 255, 0.10);
            padding: 8px 22px;
            box-shadow: 0 10px 28px rgba(10, 12, 18, 0.28);
        }}
        button.trad-mini-play-btn, button.trad-play-btn {{
            background-image: none;
            background-color: #ffffff;
            color: #101218;
            box-shadow: none;
        }}
        """

    if s.dock_style == "glass_float":
        return f"""
        .trad-root {{
            background-image: radial-gradient(circle at 18% 12%, {p.rgba(p.accent, 0.36)} 0%, transparent 52%),
                              radial-gradient(circle at 84% 82%, {p.rgba(p.secondary, 0.32)} 0%, transparent 55%),
                              linear-gradient(155deg, {p.hex(p.bg)} 0%, #091020 100%);
        }}
        .trad-main-pane, .trad-right-pane, .trad-card {{
            background-color: {p.rgba(p.surface, 0.54)};
            border: 1px solid rgba(255, 255, 255, 0.22);
            border-radius: 22px;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 10px 32px rgba(0, 0, 0, 0.38);
        }}
        .trad-player-dock {{
            background-color: {p.rgba(p.surface, 0.62)};
            margin: 4px 12px 10px 12px;
            border-radius: 22px;
            border: 1px solid rgba(255, 255, 255, 0.24);
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 8px 28px rgba(0, 0, 0, 0.36);
        }}
        """

    if s.dock_style == "retro_deck":
        return f"""
        .trad-main-pane, .trad-right-pane {{
            background-image: linear-gradient(180deg, #e7ebf0 0%, #d4dae2 100%);
            border: 2px solid #8c95a3;
            border-radius: 6px;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 4px 12px rgba(0, 0, 0, 0.14);
        }}
        .trad-player-dock {{
            background-image: linear-gradient(180deg, #cfd5de 0%, #b7bfcb 100%);
            border-top: 2px solid #7d8694;
            padding: 10px 16px;
        }}
        .trad-player-dock button.trad-icon-btn {{
            background-image: linear-gradient(180deg, #eef1f5 0%, #c7ced8 100%);
            border: 1px solid #7f8896;
            border-radius: 5px;
            color: {txt_hex};
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 1px 2px rgba(0, 0, 0, 0.18);
        }}
        button.trad-mini-play-btn, button.trad-play-btn {{
            border-radius: 6px;
            border: 1.5px solid #8a4c04;
            background-image: linear-gradient(180deg, {acc_hex} 0%, #b45309 100%);
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.45), 0 2px 6px rgba(0, 0, 0, 0.25);
        }}
        .trad-player-dock .trad-subtitle {{
            font-family: monospace;
            font-weight: 700;
        }}
        """

    if s.dock_style == "light_float":
        return f"""
        .trad-player-dock {{
            background-color: rgba(255, 255, 255, 0.96);
            margin: 4px 12px 10px 12px;
            border-radius: 18px;
            border: 1px solid rgba(20, 24, 34, 0.08);
            box-shadow: 0 8px 24px rgba(20, 30, 55, 0.10);
        }}
        """

    return ""
