"""
dragonfly/ui/raspi/widgets/keyboard.py - Monolith Deck alphanumeric touch keyboard.

Optimized for 320x240 resistive touchscreens:
- High-contrast obsidian/stone keycaps (zero white-glare defaults)
- 90 ms touch bounce filter (absorbs XPT2046 chatter without slowing intentional typing)
- Lowercase, Uppercase, Symbols + dedicated CLR / DEL / CANCEL / OK keys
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
    COLOR_ACCENT_EMERALD,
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
    FONT_MONO_B,
    FONT_MONO_LG,
    FONT_SMALL_B,
)


class FullKeyboard(tk.Toplevel):
    """Fullscreen virtual touch keyboard (lowercase, uppercase, symbols) for 320x240 TFT."""

    def __init__(self, parent, target_var, title="Enter Text", initial_value: str = ""):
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

        kb_font = FONT_MONO_B if w <= 340 else FONT_MONO_LG
        kb_pad = (0, 2) if w <= 340 else (2, 6)

        style = ttk.Style(self)
        style.configure(
            "KbKey.TButton",
            font=kb_font, padding=kb_pad,
            background=COLOR_BG_CARD, foreground=COLOR_TEXT_PRIMARY,
            bordercolor=COLOR_BORDER_DEFAULT, borderwidth=1, relief="flat",
        )
        style.map(
            "KbKey.TButton",
            background=[("pressed", COLOR_BG_PRESSED), ("active", COLOR_BG_ELEVATED)],
            foreground=[("pressed", COLOR_TEXT_PRIMARY)],
        )
        style.configure(
            "KbMode.TButton",
            font=FONT_MICRO, padding=kb_pad,
            background=COLOR_BG_ELEVATED, foreground=COLOR_TEXT_PRIMARY,
            bordercolor=COLOR_BORDER_DEFAULT, borderwidth=1, relief="flat",
        )
        style.map("KbMode.TButton", background=[("pressed", COLOR_BG_PRESSED)])

        style.configure(
            "KbDel.TButton",
            font=FONT_MICRO, padding=kb_pad,
            background=COLOR_ACCENT_CRIMSON, foreground=COLOR_TEXT_ON_ACCENT,
            bordercolor=COLOR_ACCENT_CRIMSON, borderwidth=1, relief="flat",
        )
        style.map("KbDel.TButton", background=[("pressed", COLOR_ACCENT_CRIMSON_P)])

        style.configure(
            "KbOk.TButton",
            font=FONT_MICRO, padding=kb_pad,
            background=COLOR_ACCENT_AMBER, foreground=COLOR_TEXT_ON_AMBER,
            bordercolor="#FDE68A", borderwidth=1, relief="flat",
        )
        style.map("KbOk.TButton", background=[("pressed", COLOR_ACCENT_AMBER_P)])

        # Header & Entry row (36 px)
        top = tk.Frame(self, bg=COLOR_BG_TOPBAR, height=36, bd=0)
        top.pack(fill="x")
        top.pack_propagate(False)

        tk.Label(
            top,
            text=title[:14].upper(),
            bg=COLOR_BG_TOPBAR,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
        ).pack(side="left", padx=(5, 4))

        self.display_var = tk.StringVar(value=initial_value)
        entry = tk.Entry(
            top,
            textvariable=self.display_var,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            insertbackground=COLOR_ACCENT_CRIMSON,
            font=FONT_MONO_LG if w > 340 else FONT_MONO_B,
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT,
            bd=3,
        )
        entry.pack(side="left", fill="both", expand=True, padx=(0, 3), pady=4)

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
        clr.pack(side="right", fill="y", padx=(0, 4), pady=4)
        clr.bind("<ButtonRelease-1>", lambda _e: self._process_key("CLR"))

        tk.Frame(self, bg=COLOR_BORDER_DEFAULT, height=1, bd=0).pack(fill="x")

        # Keycap deck
        self.kb_container = tk.Frame(self, bg=COLOR_BG_MAIN, bd=0)
        self.kb_container.pack(fill="both", expand=True, padx=2, pady=2)
        self.kb_container.grid_rowconfigure(0, weight=1)
        self.kb_container.grid_columnconfigure(0, weight=1)

        self.keyboard_frames = {}
        for mode in ("lowercase", "uppercase", "symbols"):
            frame = tk.Frame(self.kb_container, bg=COLOR_BG_MAIN, bd=0)
            frame.grid(row=0, column=0, sticky="nsew")
            self.keyboard_frames[mode] = frame
            self._build_keys(frame, mode)

        self.switch_mode("lowercase")
        self.grab_set()
        self.focus_force()

    def switch_mode(self, mode: str):
        self.keyboard_frames[mode].tkraise()

    def _build_keys(self, parent_frame, mode: str):
        if mode == "lowercase":
            rows = [
                [("q", 2), ("w", 2), ("e", 2), ("r", 2), ("t", 2), ("y", 2), ("u", 2), ("i", 2), ("o", 2), ("p", 2)],
                [("pad", 1), ("a", 2), ("s", 2), ("d", 2), ("f", 2), ("g", 2), ("h", 2), ("j", 2), ("k", 2), ("l", 2), ("pad", 1)],
                [("pad", 1), ("z", 2), ("x", 2), ("c", 2), ("v", 2), ("b", 2), ("n", 2), ("m", 2), ("DEL", 4), ("pad", 1)],
                [("CAPS", 3), ("123", 3), ("SPACE", 6), ("CANCEL", 4), ("OK", 4)],
            ]
        elif mode == "uppercase":
            rows = [
                [("Q", 2), ("W", 2), ("E", 2), ("R", 2), ("T", 2), ("Y", 2), ("U", 2), ("I", 2), ("O", 2), ("P", 2)],
                [("pad", 1), ("A", 2), ("S", 2), ("D", 2), ("F", 2), ("G", 2), ("H", 2), ("J", 2), ("K", 2), ("L", 2), ("pad", 1)],
                [("pad", 1), ("Z", 2), ("X", 2), ("C", 2), ("V", 2), ("B", 2), ("N", 2), ("M", 2), ("DEL", 4), ("pad", 1)],
                [("abc", 3), ("123", 3), ("SPACE", 6), ("CANCEL", 4), ("OK", 4)],
            ]
        else:
            rows = [
                [("1", 2), ("2", 2), ("3", 2), ("4", 2), ("5", 2), ("6", 2), ("7", 2), ("8", 2), ("9", 2), ("0", 2)],
                [("!", 2), ("@", 2), ("#", 2), ("$", 2), ("%", 2), ("&", 2), ("*", 2), ("-", 2), ("_", 2), (":", 2)],
                [("pad", 1), ("=", 2), ("/", 2), ("?", 2), ("+", 2), (".", 2), ('"', 2), ("'", 2), ("DEL", 4), ("pad", 1)],
                [("abc", 3), ("CAPS", 3), ("SPACE", 6), ("CANCEL", 4), ("OK", 4)],
            ]

        for i in range(4):
            parent_frame.grid_rowconfigure(i, weight=1)
        for j in range(20):
            parent_frame.grid_columnconfigure(j, weight=1)

        for i, row in enumerate(rows):
            col = 0
            for key, span in row:
                if key == "pad":
                    tk.Frame(parent_frame, bg=COLOR_BG_MAIN, bd=0).grid(
                        row=i, column=col, columnspan=span, sticky="nsew"
                    )
                else:
                    if key == "OK":
                        style_name = "KbOk.TButton"
                    elif key in ("CANCEL", "DEL"):
                        style_name = "KbDel.TButton"
                    elif key in ("CAPS", "123", "abc", "SPACE"):
                        style_name = "KbMode.TButton"
                    else:
                        style_name = "KbKey.TButton"

                    label = "SPC" if key == "SPACE" else key
                    btn = ttk.Button(
                        parent_frame,
                        text=label,
                        style=style_name,
                        command=lambda k=key: self._process_key(k),
                    )
                    btn.grid(row=i, column=col, columnspan=span, sticky="nsew", padx=1, pady=1)
                col += span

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
            self.target_var.set("CANCELLED")
            self.destroy()
        elif key == "CLR":
            self.display_var.set("")
        elif key == "DEL":
            self.display_var.set(current[:-1])
        elif key == "SPACE":
            self.display_var.set(current + " ")
        elif key == "CAPS":
            self.switch_mode("uppercase")
        elif key == "abc":
            self.switch_mode("lowercase")
        elif key == "123":
            self.switch_mode("symbols")
        else:
            self.display_var.set(current + key)
