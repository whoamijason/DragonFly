"""
dragonfly/ui/raspi/widgets/icons.py - Zero-tofu geometric Pillow IconRegistry.

Replaces runtime decoding of 1 MB 1024x1024 PNGs (6.7 MB total) and broken emoji glyphs
with crisp, pixel-aligned 16x16 / 20x20 / 24x24 geometric sprites drawn once and cached
in a bounded dictionary (< 200 KB total RAM on Raspberry Pi Zero 2 WH).
"""

from __future__ import annotations

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
)


def _draw_glyph(draw, name: str, cx: int, cy: int, color: str, accent: str):
    """Draws crisp pixel-aligned hardware icons centered at (cx, cy) inside ~20x20."""
    c = color
    a = accent or color

    if name == "recon":
        draw.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), outline=c, width=1)
        draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), outline=a, width=1)
        draw.line((cx - 9, cy, cx - 5, cy), fill=c)
        draw.line((cx + 5, cy, cx + 9, cy), fill=c)
        draw.line((cx, cy - 9, cx, cy - 5), fill=c)
        draw.line((cx, cy + 5, cx, cy + 9), fill=c)
        draw.point((cx, cy), fill=a)
    elif name == "mac":
        draw.rectangle((cx - 6, cy - 5, cx + 6, cy + 5), outline=c, width=1)
        draw.rectangle((cx - 3, cy - 2, cx + 3, cy + 2), fill=a)
        for dx in (-4, 0, 4):
            draw.line((cx + dx, cy - 8, cx + dx, cy - 5), fill=c)
            draw.line((cx + dx, cy + 5, cx + dx, cy + 8), fill=c)
        for dy in (-2, 2):
            draw.line((cx - 9, cy + dy, cx - 6, cy + dy), fill=c)
            draw.line((cx + 6, cy + dy, cx + 9, cy + dy), fill=c)
    elif name == "wifi":
        draw.arc((cx - 8, cy - 6, cx + 8, cy + 10), 215, 325, fill=c, width=2)
        draw.arc((cx - 5, cy - 2, cx + 5, cy + 8), 215, 325, fill=c, width=2)
        draw.ellipse((cx - 2, cy + 3, cx + 2, cy + 7), fill=a)
    elif name == "jammer":
        draw.line((cx, cy - 6, cx, cy + 7), fill=c, width=2)
        draw.line((cx - 4, cy + 7, cx + 4, cy + 7), fill=c)
        draw.arc((cx - 8, cy - 8, cx - 1, cy + 1), 120, 240, fill=a, width=1)
        draw.arc((cx + 1, cy - 8, cx + 8, cy + 1), 300, 60, fill=a, width=1)
        draw.ellipse((cx - 2, cy - 7, cx + 2, cy - 3), fill=a)
    elif name == "ducky":
        draw.rectangle((cx - 8, cy - 4, cx + 2, cy + 5), outline=c, width=1)
        draw.rectangle((cx + 2, cy - 2, cx + 8, cy + 3), outline=a, width=1)
        draw.line((cx - 5, cy - 1, cx - 1, cy - 1), fill=a)
        draw.line((cx - 5, cy + 2, cx - 2, cy + 2), fill=c)
    elif name == "poison":
        draw.polygon([(cx, cy - 8), (cx + 8, cy), (cx, cy + 8), (cx - 8, cy)], outline=c)
        draw.line((cx, cy - 4, cx, cy + 1), fill=a, width=2)
        draw.rectangle((cx - 1, cy + 3, cx + 1, cy + 4), fill=a)
    elif name == "utils":
        for dy, knob in ((-5, -3), (0, 3), (5, -1)):
            draw.line((cx - 8, cy + dy, cx + 8, cy + dy), fill=c)
            draw.rectangle((cx + knob - 2, cy + dy - 2, cx + knob + 2, cy + dy + 2), fill=a)
    elif name == "destroy":
        draw.polygon([(cx, cy - 7), (cx + 8, cy + 7), (cx - 8, cy + 7)], outline=a)
        draw.line((cx, cy - 3, cx, cy + 2), fill=a, width=2)
        draw.rectangle((cx - 1, cy + 4, cx + 1, cy + 5), fill=a)
    elif name == "lock":
        draw.arc((cx - 4, cy - 7, cx + 4, cy + 1), 180, 0, fill=a, width=2)
        draw.rectangle((cx - 5, cy - 2, cx + 5, cy + 6), outline=c, fill=c)
        draw.rectangle((cx - 1, cy + 1, cx + 1, cy + 3), fill="#0A0A0C")
    elif name == "log":
        draw.rectangle((cx - 6, cy - 6, cx + 6, cy + 6), outline=c, width=1)
        draw.line((cx - 3, cy - 2, cx + 3, cy - 2), fill=a)
        draw.line((cx - 3, cy + 1, cx + 2, cy + 1), fill=c)
        draw.line((cx - 3, cy + 4, cx + 1, cy + 4), fill=c)
    elif name == "folder":
        draw.polygon(
            [(cx - 7, cy - 5), (cx - 2, cy - 5), (cx, cy - 3), (cx + 7, cy - 3),
             (cx + 7, cy + 6), (cx - 7, cy + 6)],
            outline=c,
        )
        draw.line((cx - 6, cy - 1, cx + 6, cy - 1), fill=a)
    elif name == "file":
        draw.polygon(
            [(cx - 5, cy - 7), (cx + 2, cy - 7), (cx + 6, cy - 3),
             (cx + 6, cy + 7), (cx - 5, cy + 7)],
            outline=c,
        )
        draw.line((cx - 2, cy, cx + 3, cy), fill=a)
        draw.line((cx - 2, cy + 3, cx + 2, cy + 3), fill=c)
    elif name == "bt":
        draw.line((cx, cy - 7, cx, cy + 7), fill=c)
        draw.line((cx, cy - 7, cx + 5, cy - 3), fill=a)
        draw.line((cx + 5, cy - 3, cx - 4, cy + 3), fill=a)
        draw.line((cx - 4, cy - 3, cx + 5, cy + 3), fill=a)
        draw.line((cx + 5, cy + 3, cx, cy + 7), fill=a)
    elif name == "usb":
        draw.line((cx - 7, cy, cx + 6, cy), fill=c)
        draw.polygon([(cx + 7, cy), (cx + 3, cy - 3), (cx + 3, cy + 3)], fill=a)
        draw.ellipse((cx - 8, cy - 2, cx - 4, cy + 2), fill=c)
        draw.line((cx - 3, cy, cx, cy - 4), fill=c)
        draw.rectangle((cx, cy - 6, cx + 3, cy - 3), fill=a)
    elif name.startswith("sig_"):
        # Signal bars: sig_0 .. sig_4
        try:
            bars = int(name.split("_")[1])
        except (IndexError, ValueError):
            bars = 0
        for b in range(4):
            bh = 3 + b * 3
            bx = cx - 7 + b * 4
            by = cy + 6 - bh
            bcol = a if b < bars else "#2D2D38"
            draw.rectangle((bx, by, bx + 2, cy + 6), fill=bcol)
    else:
        draw.rectangle((cx - 5, cy - 5, cx + 5, cy + 5), outline=c, width=1)
        draw.point((cx, cy), fill=a)


class IconRegistry:
    """
    Bounded in-memory cache of lightweight ImageTk.PhotoImage geometric icons.
    Keeps memory well below 200 KB and eliminates runtime decoding of 1 MB PNGs.
    """

    MAX_CACHE = 96

    def __init__(self):
        self._cache: dict[tuple, object] = {}

    def get(
        self,
        name: str,
        *,
        size: int = 20,
        fg: str = COLOR_TEXT_PRIMARY,
        accent: str = COLOR_ACCENT_CRIMSON,
        bg: str = COLOR_BG_CARD,
    ):
        """Returns a cached ImageTk.PhotoImage or None if Pillow is unavailable."""
        if not HAS_PIL:
            return None
        key = (name, size, fg, accent, bg)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        if len(self._cache) >= self.MAX_CACHE:
            # Evict oldest entry (FIFO) to keep cache strictly bounded
            oldest = next(iter(self._cache))
            self._cache.pop(oldest, None)

        try:
            img = Image.new("RGB", (size, size), bg)
            draw = ImageDraw.Draw(img)
            _draw_glyph(draw, name, size // 2, size // 2, fg, accent)
            photo = ImageTk.PhotoImage(img)
            self._cache[key] = photo
            return photo
        except Exception:
            return None

    def clear(self):
        self._cache.clear()


DEFAULT_MODULE_ACCENTS = {
    "recon": COLOR_ACCENT_STEEL,
    "mac": COLOR_ACCENT_STEEL,
    "wifi": COLOR_ACCENT_CRIMSON,
    "ducky": COLOR_ACCENT_CRIMSON,
    "poison": COLOR_ACCENT_CRIMSON,
    "jammer": COLOR_ACCENT_AMBER,
    "utils": COLOR_TEXT_SECONDARY,
    "destroy": COLOR_ACCENT_CRIMSON,
    "ok": COLOR_ACCENT_EMERALD,
}
