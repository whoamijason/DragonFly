"""
dragonfly/ui/raspi/widgets/hud.py - HUD elements and cards for Raspberry Pi.
Provides create_card, create_separator, and create_statusbar.
"""

import tkinter as tk
from dragonfly.ui.raspi.theme import (
    COLOR_BG_BASE,
    COLOR_BG_CARD,
    COLOR_BTN_RED,
    COLOR_BORDER_SUBTLE,
    COLOR_TEXT_SECONDARY,
    COLOR_TEXT_SUCCESS,
    FONT_MICRO
)


def create_card(parent, title=None, border_color=None):
    """
    Pseudo-card with a 1 px border and background distinct from the main surface.
    Returns the inner_frame where child widgets should be placed.
    """
    if border_color is None:
        border_color = COLOR_BORDER_SUBTLE
    border_frame = tk.Frame(parent, bg=border_color, padx=1, pady=1)
    border_frame.pack(fill='x', padx=4, pady=3)
    inner_frame = tk.Frame(border_frame, bg=COLOR_BG_CARD)
    inner_frame.pack(fill='both', expand=True)
    if title:
        tk.Frame(inner_frame, bg=COLOR_BTN_RED, height=2).pack(fill='x')
        tk.Label(inner_frame,
                 text=f" {title.upper()}",
                 bg=COLOR_BG_CARD, fg=COLOR_TEXT_SECONDARY,
                 font=FONT_MICRO, anchor='w').pack(fill='x', padx=4, pady=(2, 0))
        tk.Frame(inner_frame, bg=COLOR_BORDER_SUBTLE, height=1).pack(fill='x')
    return inner_frame


def create_separator(parent, color=None, padx=6, pady=4):
    """1 px horizontal line to separate sections inside a frame."""
    if color is None:
        color = COLOR_BORDER_SUBTLE
    tk.Frame(parent, bg=color, height=1).pack(fill='x', padx=padx, pady=pady)


def create_statusbar(root_app):
    """
    Fixed 14 px HUD status bar pinned to the bottom of the window.
    Returns (bar_frame, lbl_ip, lbl_iface).
    """
    bar = tk.Frame(root_app, bg=COLOR_BG_BASE, height=14)
    bar.pack(fill='x', side='bottom')
    bar.pack_propagate(False)
    lbl_ip = tk.Label(bar, text=" [NET] ---.---.---",
                      bg=COLOR_BG_BASE, fg=COLOR_TEXT_SECONDARY,
                      font=FONT_MICRO, anchor='w')
    lbl_ip.pack(side='left', padx=2)
    lbl_iface = tk.Label(bar, text="---  ●",
                         bg=COLOR_BG_BASE, fg=COLOR_TEXT_SUCCESS,
                         font=FONT_MICRO, anchor='e')
    lbl_iface.pack(side='right', padx=2)
    return bar, lbl_ip, lbl_iface
