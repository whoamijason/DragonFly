"""
dragonfly/ui/raspi/widgets/hud.py - Live 20 px Monolith Deck StatusBar & card helpers.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BG_TOPBAR,
    COLOR_BORDER_DEFAULT,
    COLOR_BORDER_SUBTLE,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    STATUSBAR_H,
)


class LiveStatusBar(tk.Frame):
    """
    Fixed 20 px bottom HUD pinned across all views:
    - Left: Live IP / network status
    - Middle-left: Active USB OTG profile pill (`USB:HID` / `USB:ECM` / `USB:RND` / `USB:HST`)
    - Middle-right: Interactive `[LOG]` drawer toggle button
    - Right: Primary interface name + live status dot
    """

    def __init__(self, parent, on_toggle_log: Optional[Callable[[], None]] = None):
        super().__init__(parent, bg=COLOR_BG_TOPBAR, height=STATUSBAR_H, bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._on_toggle_log = on_toggle_log
        self._log_open = False
        self._has_unread_error = False

        # Top hairline border
        tk.Frame(self, bg=COLOR_BORDER_DEFAULT, height=1, bd=0).pack(side="top", fill="x")

        row = tk.Frame(self, bg=COLOR_BG_TOPBAR, bd=0)
        row.pack(fill="both", expand=True, padx=4)

        self.lbl_ip = tk.Label(
            row,
            text="NO NET",
            bg=COLOR_BG_TOPBAR,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
            bd=0,
        )
        self.lbl_ip.pack(side="left")

        # Right side packed in reverse order (dot -> iface -> LOG -> USB)
        self._dot = tk.Canvas(row, width=8, height=8, bg=COLOR_BG_TOPBAR, highlightthickness=0, bd=0)
        self._dot_oval = self._dot.create_oval(1, 1, 7, 7, fill=COLOR_TEXT_SECONDARY, outline="")
        self._dot.pack(side="right", padx=(3, 0))

        self.lbl_iface = tk.Label(
            row,
            text="---",
            bg=COLOR_BG_TOPBAR,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MICRO,
            anchor="e",
            bd=0,
        )
        self.lbl_iface.pack(side="right", padx=(4, 0))

        # Interactive LOG toggle pill
        self.btn_log = tk.Label(
            row,
            text=" LOG ",
            bg=COLOR_BG_ELEVATED,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MICRO,
            padx=4,
            pady=1,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT,
            bd=0,
        )
        self.btn_log.pack(side="right", padx=(4, 4))
        self.btn_log.bind("<ButtonRelease-1>", self._handle_log_tap)

        # USB OTG mode pill
        self.lbl_usb = tk.Label(
            row,
            text=" USB:--- ",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            padx=2,
            pady=1,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_SUBTLE,
            bd=0,
        )
        self.lbl_usb.pack(side="right", padx=(4, 0))

    def _handle_log_tap(self, _event=None):
        if callable(self._on_toggle_log):
            self._on_toggle_log()

    def update_telemetry(self, *, ip: str = "", iface: str = "", usb_short: str = "", online: bool = False):
        if not self.winfo_exists():
            return
        ip_txt = ip if ip and ip != "127.0.0.1" else "OFFLINE"
        self.lbl_ip.configure(text=ip_txt[:15], fg=COLOR_TEXT_PRIMARY if online else COLOR_TEXT_SECONDARY)
        self.lbl_iface.configure(text=(iface or "---")[:8])
        if usb_short:
            self.lbl_usb.configure(text=f" USB:{usb_short[:5]} ")
        dot_color = COLOR_ACCENT_EMERALD if online else COLOR_TEXT_SECONDARY
        self._dot.itemconfig(self._dot_oval, fill=dot_color)

    def set_log_state(self, is_open: bool, unread_alert: bool = False):
        self._log_open = is_open
        if is_open:
            self._has_unread_error = False
        elif unread_alert:
            self._has_unread_error = True
        if not self.winfo_exists():
            return
        if self._log_open:
            self.btn_log.configure(
                bg=COLOR_ACCENT_CRIMSON,
                fg=COLOR_TEXT_ON_ACCENT,
                highlightbackground=COLOR_ACCENT_CRIMSON,
            )
        elif self._has_unread_error:
            self.btn_log.configure(
                bg="#44101D",
                fg="#FFE4E6",
                highlightbackground=COLOR_ACCENT_CRIMSON,
            )
        else:
            self.btn_log.configure(
                bg=COLOR_BG_ELEVATED,
                fg=COLOR_TEXT_PRIMARY,
                highlightbackground=COLOR_BORDER_DEFAULT,
            )


def create_card(parent, title=None, border_color=None):
    """Backward-compatible card helper styled for Monolith Deck."""
    border = border_color or COLOR_BORDER_DEFAULT
    outer = tk.Frame(parent, bg=COLOR_BG_CARD, highlightthickness=1, highlightbackground=border, bd=0)
    outer.pack(fill="x", padx=5, pady=3)
    inner = tk.Frame(outer, bg=COLOR_BG_CARD, bd=0)
    inner.pack(fill="both", expand=True, padx=6, pady=4)
    if title:
        tk.Label(
            inner,
            text=title.upper(),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
        ).pack(fill="x", pady=(0, 2))
    return inner


def create_separator(parent, color=None, padx=6, pady=4):
    """1 px horizontal hairline separator."""
    tk.Frame(parent, bg=color or COLOR_BORDER_SUBTLE, height=1, bd=0).pack(fill="x", padx=padx, pady=pady)


def create_statusbar(root_app, on_toggle_log=None):
    """Creates and packs the bottom LiveStatusBar. Returns (bar, lbl_ip, lbl_iface)."""
    bar = LiveStatusBar(root_app, on_toggle_log=on_toggle_log)
    bar.pack(fill="x", side="bottom")
    return bar, bar.lbl_ip, bar.lbl_iface
