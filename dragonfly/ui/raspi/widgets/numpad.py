"""
dragonfly/ui/raspi/widgets/numpad.py - Monolith Deck touch numeric keypad (modal).

Optimized for entering IPv4 addresses and CIDR masks by finger on 320x240 resistive screens.
"""

from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_AMBER_P,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_CRIMSON_P,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BG_MAIN,
    COLOR_BG_PRESSED,
    COLOR_BG_TOPBAR,
    COLOR_BORDER_DEFAULT,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    FONT_MONO_LG,
    FONT_SMALL_B,
)


class NumericKeypad(tk.Toplevel):
    """Fullscreen Monolith Deck numeric keypad for IP/CIDR entry."""

    def __init__(self, parent, target_var, title="Target IP"):
        super().__init__(parent)
        self.target_var = target_var
        self._last_key_ts = 0.0
        self._debounce_s = 0.090

        self.title(title)
        self.configure(bg=COLOR_BG_MAIN)
        self.attributes("-topmost", True)
        self.overrideredirect(True)

        w = parent.winfo_width() or 320
        h = parent.winfo_height() or 240
        x = parent.winfo_rootx()
        y = parent.winfo_rooty()
        self.geometry(f"{w}x{h}+{x}+{y}")

        style = ttk.Style(self)
        style.configure(
            "NumKey.TButton",
            font=FONT_MONO_LG, padding=(2, 4),
            background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
            bordercolor=COLOR_BORDER_DEFAULT, borderwidth=1, relief="flat",
        )
        style.map("NumKey.TButton", background=[("pressed", COLOR_BG_PRESSED), ("active", COLOR_BG_ELEVATED)])

        style.configure(
            "NumDel.TButton",
            font=FONT_SMALL_B, padding=(2, 4),
            background=COLOR_ACCENT_CRIMSON, foreground=COLOR_TEXT_ON_ACCENT,
            bordercolor=COLOR_ACCENT_CRIMSON, borderwidth=1, relief="flat",
        )
        style.map("NumDel.TButton", background=[("pressed", COLOR_ACCENT_CRIMSON_P)])

        style.configure(
            "NumOk.TButton",
            font=FONT_SMALL_B, padding=(2, 4),
            background=COLOR_ACCENT_AMBER, foreground=COLOR_TEXT_ON_AMBER,
            bordercolor="#FDE68A", borderwidth=1, relief="flat",
        )
        style.map("NumOk.TButton", background=[("pressed", COLOR_ACCENT_AMBER_P)])

        # Header + readout (42 px)
        top = tk.Frame(self, bg=COLOR_BG_TOPBAR, height=42, bd=0)
        top.pack(fill="x")
        top.pack_propagate(False)

        tk.Label(
            top,
            text=title[:12].upper(),
            bg=COLOR_BG_TOPBAR,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
        ).pack(side="left", padx=(6, 4))

        self.display_var = tk.StringVar(value=target_var.get())
        entry = tk.Entry(
            top,
            textvariable=self.display_var,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            insertbackground=COLOR_ACCENT_CRIMSON,
            font=FONT_MONO_LG,
            justify="center",
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT,
            bd=4,
        )
        entry.pack(side="left", fill="both", expand=True, padx=(0, 4), pady=5)

        clr = tk.Label(
            top,
            text="CLR",
            bg=COLOR_BG_ELEVATED,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            width=4,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT,
        )
        clr.pack(side="right", fill="y", padx=(0, 5), pady=5)
        clr.bind("<ButtonRelease-1>", lambda _e: self._process_key("CLR"))

        tk.Frame(self, bg=COLOR_BORDER_DEFAULT, height=1, bd=0).pack(fill="x")

        grid_frame = tk.Frame(self, bg=COLOR_BG_MAIN, bd=0)
        grid_frame.pack(fill="both", expand=True, padx=4, pady=4)

        for i in range(4):
            grid_frame.grid_columnconfigure(i, weight=1)
            grid_frame.grid_rowconfigure(i, weight=1)

        buttons = [
            ("7", 0, 0), ("8", 0, 1), ("9", 0, 2), ("DEL", 0, 3),
            ("4", 1, 0), ("5", 1, 1), ("6", 1, 2), ("/", 1, 3),
            ("1", 2, 0), ("2", 2, 1), ("3", 2, 2), (".", 2, 3),
            ("0", 3, 0), ("-", 3, 1), ("CANCEL", 3, 2), ("OK", 3, 3),
        ]

        for text, row, col in buttons:
            if text == "OK":
                style_name = "NumOk.TButton"
            elif text in ("CANCEL", "DEL"):
                style_name = "NumDel.TButton"
            else:
                style_name = "NumKey.TButton"

            btn = ttk.Button(
                grid_frame,
                text=text,
                style=style_name,
                command=lambda k=text: self._process_key(k),
            )
            btn.grid(row=row, column=col, sticky="nsew", padx=2, pady=2)

        self.grab_set()
        self.focus_force()

    def _process_key(self, key: str):
        now = time.monotonic()
        if (now - self._last_key_ts) < self._debounce_s:
            return
        self._last_key_ts = now

        current = self.display_var.get()
        if key == "OK":
            self.target_var.set(current)
            self.destroy()
        elif key == "CANCEL":
            self.destroy()
        elif key == "CLR":
            self.display_var.set("")
        elif key == "DEL":
            self.display_var.set(current[:-1])
        else:
            self.display_var.set(current + key)
