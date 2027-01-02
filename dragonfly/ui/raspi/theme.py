"""
dragonfly/ui/raspi/theme.py - Monolith Deck design system & ttk styles for Raspberry Pi.

Tailored for Raspberry Pi Zero 2 WH (512 MB RAM) and SHCHV 2.4" 320x240 RGB565 SPI TFT
with XPT2046 resistive touch. High-contrast obsidian/stone surfaces separated by >= +16
luminance steps so tiers stay legible under 16-bit RGB565 quantization.
"""

import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont

# ---------------------------------------------------------------------------
# COLOR PALETTE — MONOLITH DECK (Option B, RGB565-Verified)
# ---------------------------------------------------------------------------
COLOR_BG_BASE          = "#0A0A0C"   # Deep obsidian chassis
COLOR_BG_MAIN          = "#0A0A0C"   # Viewport backdrop
COLOR_BG_TOPBAR        = "#121216"   # TopBar / StatusBar chrome
COLOR_BG_CARD          = "#1B1B21"   # Primary card / row surface (+17 lum)
COLOR_BG_ELEVATED      = "#272730"   # Control surface / active tab (+12 lum)
COLOR_BG_PRESSED       = "#343442"   # Instant resistive press feedback
COLOR_BG_DISABLED      = "#141418"   # Locked / unavailable surface
COLOR_BG_CONSOLE       = "#070709"   # Terminal / log backing

COLOR_BORDER_SUBTLE    = "#2C2C36"   # Hairline divider
COLOR_BORDER_DEFAULT   = "#383846"   # Crisp card/button outline
COLOR_BORDER_ACTIVE    = "#E11D48"   # Focused / active TX border
COLOR_BORDER_FOCUS     = "#F5F5F7"   # Selected tab / active outline

# Signal & semantic colors (NEVER flood neutral navigation menus with crimson)
COLOR_ACCENT_CRIMSON   = "#E11D48"   # Signal crimson (active TX / offensive badge)
COLOR_ACCENT_CRIMSON_D = "#3B111C"   # Dark crimson surface tint (offensive buttons)
COLOR_ACCENT_CRIMSON_P = "#9F1239"   # Pressed crimson
COLOR_ACCENT_AMBER     = "#F59E0B"   # Arm-to-confirm / Stop / Caution
COLOR_ACCENT_AMBER_D   = "#3D2A09"   # Dark amber tint
COLOR_ACCENT_AMBER_P   = "#B45309"   # Pressed amber
COLOR_ACCENT_EMERALD   = "#10B981"   # Ready / Connected / Safe
COLOR_ACCENT_EMERALD_D = "#0D2F23"   # Dark emerald pill fill
COLOR_ACCENT_STEEL     = "#60A5FA"   # Passive recon / informational accent
COLOR_ACCENT_STEEL_D   = "#16263A"   # Dark steel surface tint

# Text hierarchy
COLOR_TEXT_PRIMARY     = "#F5F5F7"   # High-contrast white
COLOR_TEXT_SECONDARY   = "#9292A0"   # Muted cool ash
COLOR_TEXT_DISABLED    = "#4A4A57"   # Clearly locked/inactive text
COLOR_TEXT_ON_AMBER    = "#0A0A0C"   # Dark ink on bright amber
COLOR_TEXT_ON_ACCENT   = "#FFFFFF"   # White ink on crimson/emerald
COLOR_TEXT_TERMINAL    = "#E2E4EC"   # Neutral crisp terminal text
COLOR_TEXT_SUCCESS     = "#10B981"
COLOR_TEXT_WARNING     = "#F59E0B"
COLOR_TEXT_DANGER      = "#FB7185"

# Legacy token aliases kept for compatibility with any existing imports
COLOR_BTN_RED          = COLOR_ACCENT_CRIMSON
COLOR_BTN_HOVER        = COLOR_ACCENT_CRIMSON_P
COLOR_RED_BRIGHT       = "#FB7185"
COLOR_BTN_DANGER       = COLOR_ACCENT_AMBER
COLOR_BTN_DANGER_HOVER = COLOR_ACCENT_AMBER_P
COLOR_BTN_GRAY         = COLOR_BG_ELEVATED
COLOR_BTN_GRAY_HOVER   = COLOR_BG_PRESSED
COLOR_BG_SIDEBAR       = COLOR_BG_TOPBAR

# ---------------------------------------------------------------------------
# GEOMETRY & TOUCH ERGONOMICS CONSTANTS (320x240 landscape)
# ---------------------------------------------------------------------------
SCREEN_W = 320
SCREEN_H = 240
TOPBAR_H = 28
STATUSBAR_H = 20
ACTIONDOCK_H = 36
SAFE_PAD_X = 5
SAFE_PAD_Y = 4
ROW_H_DEFAULT = 38
ROW_H_COMPACT = 34
ROW_GAP = 4
SCROLLBAR_W = 14
DRAG_THRESHOLD_PX = 10
TOUCH_DEBOUNCE_MS = 200
CONSOLE_MAX_LINES = 300
CONSOLE_FLUSH_MS = 250

# ---------------------------------------------------------------------------
# DYNAMIC FONT RESOLUTION (Probes real X11/Pi font families)
# ---------------------------------------------------------------------------
FONT_UI_FAMILY = "DejaVu Sans"
FONT_MONO_FAMILY = "DejaVu Sans Mono"

FONT_TITLE   = (FONT_UI_FAMILY, 10, "bold")
FONT_SUB     = (FONT_UI_FAMILY, 9, "bold")
FONT_BODY    = (FONT_UI_FAMILY, 9)
FONT_BODY_B  = (FONT_UI_FAMILY, 9, "bold")
FONT_SMALL   = (FONT_UI_FAMILY, 8)
FONT_SMALL_B = (FONT_UI_FAMILY, 8, "bold")
FONT_MONO    = (FONT_MONO_FAMILY, 8)
FONT_MONO_B  = (FONT_MONO_FAMILY, 8, "bold")
FONT_MONO_LG = (FONT_MONO_FAMILY, 10, "bold")
FONT_MICRO   = (FONT_MONO_FAMILY, 7, "bold")


def resolve_font_families(root=None):
    """
    Probes available Tk font families and updates module font tuples cleanly.
    Verified on Raspberry Pi OS Lite (DejaVu Sans + DejaVu Sans Mono installed).
    """
    global FONT_UI_FAMILY, FONT_MONO_FAMILY
    global FONT_TITLE, FONT_SUB, FONT_BODY, FONT_BODY_B
    global FONT_SMALL, FONT_SMALL_B, FONT_MONO, FONT_MONO_B, FONT_MONO_LG, FONT_MICRO

    try:
        available = set(tkfont.families(root))
    except Exception:
        available = set()

    ui_candidates = ("DejaVu Sans", "Liberation Sans", "Nimbus Sans", "Helvetica", "TkDefaultFont")
    mono_candidates = ("DejaVu Sans Mono", "Noto Sans Mono", "Liberation Mono", "Nimbus Mono PS", "Courier", "TkFixedFont")

    FONT_UI_FAMILY = next((f for f in ui_candidates if f in available), "Helvetica")
    FONT_MONO_FAMILY = next((f for f in mono_candidates if f in available), "Courier")

    FONT_TITLE   = (FONT_UI_FAMILY, 10, "bold")
    FONT_SUB     = (FONT_UI_FAMILY, 9, "bold")
    FONT_BODY    = (FONT_UI_FAMILY, 9)
    FONT_BODY_B  = (FONT_UI_FAMILY, 9, "bold")
    FONT_SMALL   = (FONT_UI_FAMILY, 8)
    FONT_SMALL_B = (FONT_UI_FAMILY, 8, "bold")
    FONT_MONO    = (FONT_MONO_FAMILY, 8)
    FONT_MONO_B  = (FONT_MONO_FAMILY, 8, "bold")
    FONT_MONO_LG = (FONT_MONO_FAMILY, 10, "bold")
    FONT_MICRO   = (FONT_MONO_FAMILY, 7, "bold")
    return FONT_UI_FAMILY, FONT_MONO_FAMILY


def setup_ttk_styles(root=None):
    """Configures ttk clam theme styles matching Monolith Deck with explicit disabled maps."""
    resolve_font_families(root)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    # FRAMES
    style.configure("TFrame", background=COLOR_BG_MAIN, borderwidth=0)
    style.configure("Dark.TFrame", background=COLOR_BG_MAIN, borderwidth=0)
    style.configure("Card.TFrame", background=COLOR_BG_CARD, borderwidth=0)
    style.configure("TopBar.TFrame", background=COLOR_BG_TOPBAR, borderwidth=0)

    # LABELS
    style.configure("TLabel", background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)
    style.configure("Dark.TLabel", background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)
    style.configure("Title.TLabel", background=COLOR_BG_TOPBAR, foreground=COLOR_TEXT_PRIMARY, font=FONT_TITLE, borderwidth=0)
    style.configure("Gray.TLabel", background=COLOR_BG_MAIN, foreground=COLOR_TEXT_SECONDARY, font=FONT_SMALL, borderwidth=0)
    style.configure("Mono.TLabel", background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY, font=FONT_MONO, borderwidth=0)
    style.configure("Card.TLabel", background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)

    # BASE BUTTON
    style.configure("TButton", borderwidth=1, relief="flat", padding=(8, 7),
                    background=COLOR_BG_ELEVATED, foreground=COLOR_TEXT_PRIMARY,
                    bordercolor=COLOR_BORDER_DEFAULT, font=FONT_BODY_B)
    style.map(
        "TButton",
        background=[("disabled", COLOR_BG_DISABLED), ("pressed", COLOR_BG_PRESSED), ("active", COLOR_BG_ELEVATED)],
        foreground=[("disabled", COLOR_TEXT_DISABLED), ("pressed", COLOR_TEXT_PRIMARY)],
        bordercolor=[("disabled", COLOR_BORDER_SUBTLE), ("pressed", COLOR_BORDER_FOCUS)],
    )

    # CRIMSON / OFFENSIVE BUTTON
    style.configure(
        "Red.TButton",
        background=COLOR_ACCENT_CRIMSON, foreground=COLOR_TEXT_ON_ACCENT,
        relief="flat", font=FONT_BODY_B, bordercolor=COLOR_ACCENT_CRIMSON,
        focuscolor=COLOR_ACCENT_CRIMSON, borderwidth=1, padding=(8, 8),
    )
    style.map(
        "Red.TButton",
        background=[("disabled", COLOR_BG_DISABLED), ("pressed", COLOR_ACCENT_CRIMSON_P), ("active", COLOR_ACCENT_CRIMSON)],
        foreground=[("disabled", COLOR_TEXT_DISABLED), ("pressed", "#E5E7EB")],
        bordercolor=[("disabled", COLOR_BORDER_SUBTLE)],
    )

    # NEUTRAL / STONE BUTTON
    style.configure(
        "Gray.TButton",
        background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
        relief="flat", font=FONT_BODY_B, bordercolor=COLOR_BORDER_DEFAULT,
        focuscolor=COLOR_BORDER_DEFAULT, borderwidth=1, padding=(8, 8),
    )
    style.map(
        "Gray.TButton",
        background=[("disabled", COLOR_BG_DISABLED), ("pressed", COLOR_BG_PRESSED), ("active", COLOR_BG_ELEVATED)],
        foreground=[("disabled", COLOR_TEXT_DISABLED), ("pressed", COLOR_TEXT_PRIMARY)],
        bordercolor=[("disabled", COLOR_BORDER_SUBTLE)],
    )

    # AMBER / CAUTION / STOP BUTTON
    style.configure(
        "Danger.TButton",
        background=COLOR_ACCENT_AMBER, foreground=COLOR_TEXT_ON_AMBER,
        relief="flat", font=FONT_BODY_B, bordercolor="#FDE68A",
        focuscolor=COLOR_ACCENT_AMBER, borderwidth=1, padding=(8, 8),
    )
    style.map(
        "Danger.TButton",
        background=[("disabled", COLOR_BG_DISABLED), ("pressed", COLOR_ACCENT_AMBER_P), ("active", COLOR_ACCENT_AMBER)],
        foreground=[("disabled", COLOR_TEXT_DISABLED), ("pressed", "#0A0A0C")],
        bordercolor=[("disabled", COLOR_BORDER_SUBTLE)],
    )

    # MENU / NAV ROW BUTTON
    style.configure(
        "Menu.TButton",
        background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
        relief="flat", font=FONT_BODY_B,
        bordercolor=COLOR_BORDER_DEFAULT, focuscolor=COLOR_BORDER_FOCUS,
        borderwidth=1, padding=(10, 8), anchor="w",
    )
    style.map(
        "Menu.TButton",
        background=[("disabled", COLOR_BG_DISABLED), ("pressed", COLOR_BG_PRESSED), ("active", COLOR_BG_ELEVATED)],
        foreground=[("disabled", COLOR_TEXT_DISABLED)],
        bordercolor=[("disabled", COLOR_BORDER_SUBTLE)],
    )

    # CHECKBUTTON & RADIOBUTTON (fully styled dark fallback)
    style.configure(
        "Dark.TCheckbutton",
        background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY,
        indicatorcolor=COLOR_BG_ELEVATED, focuscolor="none",
        font=FONT_BODY, borderwidth=0,
    )
    style.map(
        "Dark.TCheckbutton",
        indicatorcolor=[("disabled", COLOR_BG_DISABLED), ("selected", COLOR_ACCENT_CRIMSON)],
        foreground=[("disabled", COLOR_TEXT_DISABLED)],
    )
    style.configure(
        "Dark.TRadiobutton",
        background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY,
        indicatorcolor=COLOR_BG_ELEVATED, focuscolor="none",
        font=FONT_BODY, borderwidth=0,
    )
    style.map(
        "Dark.TRadiobutton",
        indicatorcolor=[("disabled", COLOR_BG_DISABLED), ("selected", COLOR_ACCENT_CRIMSON)],
        foreground=[("disabled", COLOR_TEXT_DISABLED)],
    )

    # ENTRY
    style.configure(
        "Dark.TEntry",
        fieldbackground=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
        insertcolor=COLOR_ACCENT_CRIMSON, bordercolor=COLOR_BORDER_DEFAULT,
        borderwidth=1, relief="flat", padding=(4, 4),
    )

    # WIDE TOUCH SCROLLBAR (14 px)
    style.configure(
        "Dark.Vertical.TScrollbar",
        background="#4A4A5A", troughcolor=COLOR_BG_TOPBAR,
        bordercolor=COLOR_BORDER_SUBTLE, arrowcolor=COLOR_TEXT_PRIMARY,
        arrowsize=14, relief="flat", width=SCROLLBAR_W,
    )
    style.map(
        "Dark.Vertical.TScrollbar",
        background=[("pressed", COLOR_ACCENT_CRIMSON), ("active", "#646478")],
        arrowcolor=[("pressed", "#FFFFFF")],
    )

    # MENUBUTTON
    style.configure(
        "Dark.TMenubutton",
        background=COLOR_BG_ELEVATED, foreground=COLOR_TEXT_PRIMARY,
        font=FONT_BODY_B, padding=(8, 6), relief="flat",
        bordercolor=COLOR_BORDER_DEFAULT, borderwidth=1,
    )
    style.map(
        "Dark.TMenubutton",
        background=[("disabled", COLOR_BG_DISABLED), ("active", COLOR_BG_PRESSED)],
        foreground=[("disabled", COLOR_TEXT_DISABLED)],
    )

    return style
