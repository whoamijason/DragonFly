"""
dragonfly/ui/raspi/theme.py - Cyberdeck Flat Design v2 visual theme and ttk styles for Raspberry Pi.
Optimized for 320x240 TFT LCD screens with high contrast and low CPU usage.
"""

import tkinter as tk
from tkinter import ttk

# ──────────────────────────────────────────────────────────────
# COLOR PALETTE — CYBERDECK FLAT DESIGN v2
# ──────────────────────────────────────────────────────────────
COLOR_BG_BASE          = "#0c0c0c"
COLOR_BG_MAIN          = "#000000"
COLOR_BG_CARD          = "#000000"
COLOR_BG_ELEVATED      = "#272727"
COLOR_BTN_RED          = "#cc0a0a"
COLOR_BTN_HOVER        = "#900008"
COLOR_RED_BRIGHT       = "#ff2222"
COLOR_BTN_DANGER       = "#d97700"
COLOR_BTN_DANGER_HOVER = "#b36200"
COLOR_BTN_GRAY         = "#2c2c2c"
COLOR_BTN_GRAY_HOVER   = "#1c1c1c"
COLOR_TEXT_PRIMARY     = "#e2e2e2"
COLOR_TEXT_SECONDARY   = "#787878"
COLOR_TEXT_TERMINAL    = "#ff3333"
COLOR_TEXT_SUCCESS     = "#33cc66"
COLOR_TEXT_WARNING     = "#ffaa00"
COLOR_BORDER_SUBTLE    = "#282828"
COLOR_BORDER_ACTIVE    = "#cc0a0a"
COLOR_BG_SIDEBAR       = "#0c0c0c"

# ──────────────────────────────────────────────────────────────
# TYPOGRAPHY HIERARCHY
# ──────────────────────────────────────────────────────────────
FONT_TITLE  = ('Courier', 11, 'bold')
FONT_BODY   = ('Courier',  9        )
FONT_BODY_B = ('Courier',  9, 'bold')
FONT_SMALL  = ('Courier',  8        )
FONT_MICRO  = ('Courier',  7        )


def setup_ttk_styles():
    """Configures the ttk clam theme with flat dark styles and no bright borders."""
    style = ttk.Style()
    style.theme_use('clam')

    # FRAMES
    style.configure('TFrame', background=COLOR_BG_MAIN, borderwidth=0)
    style.configure('Dark.TFrame', background=COLOR_BG_MAIN, borderwidth=0)
    style.configure('Card.TFrame', background=COLOR_BG_CARD, borderwidth=0)

    # LABELS
    style.configure('TLabel', background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)
    style.configure('Dark.TLabel', background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)
    style.configure('Title.TLabel', background=COLOR_BG_MAIN, foreground=COLOR_RED_BRIGHT, font=FONT_TITLE, borderwidth=0)
    style.configure('Gray.TLabel', background=COLOR_BG_MAIN, foreground=COLOR_TEXT_SECONDARY, font=FONT_SMALL, borderwidth=0)
    style.configure('Mono.TLabel', background=COLOR_BG_MAIN, foreground=COLOR_TEXT_TERMINAL, font=FONT_BODY_B, borderwidth=0)
    style.configure('Card.TLabel', background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY, font=FONT_BODY, borderwidth=0)

    # BASE BUTTON
    style.configure('TButton', borderwidth=0, relief='flat', padding=(8, 6))
    style.map('TButton', background=[('active', COLOR_BTN_HOVER)],
              bordercolor=[('focus', COLOR_BORDER_ACTIVE)], focuscolor=[('focus', COLOR_BORDER_ACTIVE)])

    # RED BUTTON
    style.configure('Red.TButton', background=COLOR_BTN_RED, foreground='white',
                    relief='flat', font=FONT_BODY_B, bordercolor=COLOR_BTN_RED,
                    focuscolor=COLOR_BORDER_ACTIVE, borderwidth=1, focusthickness=2, padding=(8, 9))
    style.map('Red.TButton',
              background=[('pressed', '#660005'), ('active', COLOR_BTN_HOVER)],
              foreground=[('pressed', '#cccccc'), ('active', 'white')],
              bordercolor=[('focus', COLOR_RED_BRIGHT), ('active', COLOR_BTN_HOVER)],
              relief=[('pressed', 'flat')])

    # GRAY BUTTON
    style.configure('Gray.TButton', background=COLOR_BTN_GRAY, foreground=COLOR_TEXT_PRIMARY,
                    relief='flat', font=FONT_BODY, bordercolor=COLOR_BTN_GRAY, focuscolor='#555555',
                    borderwidth=1, focusthickness=1, padding=(8, 9))
    style.map('Gray.TButton',
              background=[('pressed', '#0f0f0f'), ('active', COLOR_BTN_GRAY_HOVER)],
              foreground=[('pressed', '#888888'), ('active', 'white')])

    # DANGER BUTTON
    style.configure('Danger.TButton', background=COLOR_BTN_DANGER, foreground='#0c0c0c',
                    relief='flat', font=FONT_BODY_B, bordercolor=COLOR_BTN_DANGER,
                    focuscolor=COLOR_BTN_DANGER_HOVER, borderwidth=1, padding=(8, 9))
    style.map('Danger.TButton',
              background=[('pressed', '#8a4a00'), ('active', COLOR_BTN_DANGER_HOVER)],
              foreground=[('pressed', '#000000'), ('active', '#0c0c0c')])

    # MENU BUTTON (Card style)
    style.configure('Menu.TButton',
                    background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
                    relief='flat', font=FONT_BODY,
                    bordercolor=COLOR_BORDER_SUBTLE, focuscolor=COLOR_BORDER_ACTIVE,
                    borderwidth=1, focusthickness=1, padding=(10, 9), anchor='w')
    style.map('Menu.TButton',
              background=[('pressed', COLOR_BTN_RED), ('active', '#282828')],
              foreground=[('pressed', 'white'), ('active', COLOR_TEXT_PRIMARY)],
              bordercolor=[('focus', COLOR_BORDER_ACTIVE), ('active', '#3a3a3a')])

    # ICON BUTTON (App Grid)
    style.configure('AppIcon.TButton',
                    background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
                    relief='flat', font=('Courier', 8, 'bold'),
                    borderwidth=0, padding=(4, 6))
    style.map('AppIcon.TButton',
              background=[('pressed', COLOR_BTN_RED), ('active', '#282828')],
              foreground=[('pressed', 'white'), ('active', COLOR_TEXT_PRIMARY)])

    # CHECKBUTTON
    style.configure('Dark.TCheckbutton',
                    background=COLOR_BG_MAIN, foreground=COLOR_TEXT_PRIMARY,
                    indicatorcolor='#2c2c2c', focuscolor='none',
                    font=FONT_BODY, borderwidth=0)
    style.map('Dark.TCheckbutton',
              indicatorcolor=[('selected', COLOR_BTN_RED), ('active', COLOR_BTN_HOVER)],
              foreground=[('active', 'white')])

    # ENTRY
    style.configure('Dark.TEntry', fieldbackground='#141414', foreground=COLOR_TEXT_PRIMARY,
                    insertcolor=COLOR_RED_BRIGHT, borderwidth=1, relief='flat')

    # SCROLLBAR
    style.configure('Dark.Vertical.TScrollbar',
                    background='#2a2a2a', troughcolor=COLOR_BG_MAIN,
                    bordercolor=COLOR_BG_MAIN, arrowcolor='#555555',
                    arrowsize=18, relief='flat', width=8)
    style.map('Dark.Vertical.TScrollbar',
              background=[('active', COLOR_BTN_RED), ('pressed', COLOR_BTN_HOVER)],
              arrowcolor=[('active', 'white')])

    # OPTIONMENU / MENUBUTTON
    style.configure('Dark.TMenubutton', background=COLOR_BTN_GRAY, foreground=COLOR_TEXT_PRIMARY,
                    font=FONT_BODY, padding=(6, 4), relief='flat')
    style.map('Dark.TMenubutton', background=[('active', COLOR_BTN_GRAY_HOVER)])

    return style
