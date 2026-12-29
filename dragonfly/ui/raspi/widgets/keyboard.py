"""
dragonfly/ui/raspi/widgets/keyboard.py - Full alphanumeric touch keyboard with mode switching.
Optimized for entering Wi-Fi passwords, SSIDs, and MAC addresses on 320x240 touchscreens.
"""

import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.theme import (
    COLOR_BG_MAIN,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER,
    COLOR_TEXT_PRIMARY
)


class FullKeyboard(tk.Toplevel):
    """
    Virtual keyboard with lowercase, uppercase, and symbols modes, with elastic scaling.
    """

    def __init__(self, parent, target_var, title="Enter Text"):
        super().__init__(parent)
        self.target_var = target_var

        self.title(title)
        self.configure(bg=COLOR_BG_MAIN)
        self.attributes('-topmost', True)
        self.overrideredirect(True)

        w = parent.winfo_width() or 320
        h = parent.winfo_height() or 240
        x = parent.winfo_x()
        y = parent.winfo_y()
        self.geometry(f"{w}x{h}+{x}+{y}")

        if w <= 320:
            self.kb_font = ('Courier', 8, 'bold')
            self.ent_font = ('Helvetica', 10, 'bold')
            self.kb_pad = (0, 2)
        elif w <= 480:
            self.kb_font = ('Courier', 10, 'bold')
            self.ent_font = ('Helvetica', 14, 'bold')
            self.kb_pad = (1, 6)
        else:
            self.kb_font = ('Courier', 14, 'bold')
            self.ent_font = ('Helvetica', 18, 'bold')
            self.kb_pad = (4, 10)

        style = ttk.Style()
        style.configure('KbGray.TButton', font=self.kb_font, padding=self.kb_pad,
                        background=COLOR_BTN_GRAY, foreground=COLOR_TEXT_PRIMARY, relief='flat')
        style.map('KbGray.TButton', background=[('pressed', '#0f0f0f'), ('active', COLOR_BTN_GRAY_HOVER)],
                  foreground=[('pressed', '#888888'), ('active', 'white')])

        style.configure('KbRed.TButton', font=self.kb_font, padding=self.kb_pad,
                        background=COLOR_BTN_RED, foreground='white', relief='flat')
        style.map('KbRed.TButton', background=[('pressed', '#660005'), ('active', COLOR_BTN_HOVER)])

        style.configure('KbDanger.TButton', font=self.kb_font, padding=self.kb_pad,
                        background=COLOR_BTN_DANGER, foreground='#0c0c0c', relief='flat')
        style.map('KbDanger.TButton', background=[('pressed', '#8a4a00'), ('active', COLOR_BTN_DANGER_HOVER)])

        main_frame = ttk.Frame(self, style='Dark.TFrame')
        main_frame.pack(fill='both', expand=True, padx=2, pady=2)

        top_frame = ttk.Frame(main_frame, style='Dark.TFrame')
        top_frame.pack(fill='x', pady=(0, 2))

        ttk.Label(top_frame, text=title[:15], style='Gray.TLabel').pack(side='left', padx=2)

        self.display_var = tk.StringVar(value="")
        display = ttk.Entry(top_frame, textvariable=self.display_var, font=self.ent_font,
                            justify='center', style='Dark.TEntry')
        display.pack(side='right', fill='x', expand=True)

        self.kb_container = ttk.Frame(main_frame, style='Dark.TFrame')
        self.kb_container.pack(fill='both', expand=True)
        self.kb_container.grid_rowconfigure(0, weight=1)
        self.kb_container.grid_columnconfigure(0, weight=1)

        self.keyboard_frames = {}
        for mode in ("lowercase", "uppercase", "symbols"):
            frame = ttk.Frame(self.kb_container, style='Dark.TFrame')
            frame.grid(row=0, column=0, sticky='nsew')
            self.keyboard_frames[mode] = frame
            self._build_keys(frame, mode)

        self.switch_mode("lowercase")

    def switch_mode(self, mode):
        self.keyboard_frames[mode].tkraise()

    def _build_keys(self, parent_frame, mode):
        if mode == "lowercase":
            rows = [
                [('q', 2), ('w', 2), ('e', 2), ('r', 2), ('t', 2), ('y', 2), ('u', 2), ('i', 2), ('o', 2), ('p', 2)],
                [('pad', 1), ('a', 2), ('s', 2), ('d', 2), ('f', 2), ('g', 2), ('h', 2), ('j', 2), ('k', 2), ('l', 2), ('pad', 1)],
                [('pad', 1), ('z', 2), ('x', 2), ('c', 2), ('v', 2), ('b', 2), ('n', 2), ('m', 2), ('DEL', 4), ('pad', 1)],
                [('CAPS', 3), ('123', 3), ('SPACE', 8), ('CANCEL', 3), ('OK', 3)]
            ]
        elif mode == "uppercase":
            rows = [
                [('Q', 2), ('W', 2), ('E', 2), ('R', 2), ('T', 2), ('Y', 2), ('U', 2), ('I', 2), ('O', 2), ('P', 2)],
                [('pad', 1), ('A', 2), ('S', 2), ('D', 2), ('F', 2), ('G', 2), ('H', 2), ('J', 2), ('K', 2), ('L', 2), ('pad', 1)],
                [('pad', 1), ('Z', 2), ('X', 2), ('C', 2), ('V', 2), ('B', 2), ('N', 2), ('M', 2), ('DEL', 4), ('pad', 1)],
                [('abc', 3), ('123', 3), ('SPACE', 8), ('CANCEL', 3), ('OK', 3)]
            ]
        else:  # symbols
            rows = [
                [('1', 2), ('2', 2), ('3', 2), ('4', 2), ('5', 2), ('6', 2), ('7', 2), ('8', 2), ('9', 2), ('0', 2)],
                [('!', 2), ('@', 2), ('#', 2), ('$', 2), ('%', 2), ('&', 2), ('*', 2), ('-', 2), ('_', 2), ('+', 2)],
                [('pad', 1), ('=', 2), ('/', 2), ('?', 2), ('¡', 2), ('.', 2), ('"', 2), ("'", 2), ('DEL', 4), ('pad', 1)],
                [('abc', 3), ('CAPS', 3), ('SPACE', 8), ('CANCEL', 3), ('OK', 3)]
            ]

        for i in range(4):
            parent_frame.grid_rowconfigure(i, weight=1)
        for j in range(20):
            parent_frame.grid_columnconfigure(j, weight=1)

        for i, row in enumerate(rows):
            current_col = 0
            for (key, span) in row:
                if key == 'pad':
                    frm = ttk.Frame(parent_frame, style='Dark.TFrame')
                    frm.grid(row=i, column=current_col, columnspan=span, sticky='nsew')
                else:
                    if key in ('OK', 'CANCEL', 'DEL'):
                        style_name = 'KbRed.TButton'
                    elif key in ('CAPS', '123', 'abc', 'SPACE'):
                        style_name = 'KbDanger.TButton'
                    else:
                        style_name = 'KbGray.TButton'

                    display_text = " " if key == 'SPACE' else key
                    btn = ttk.Button(
                        parent_frame, text=display_text, style=style_name,
                        command=lambda k=key: self._process_key(k)
                    )
                    btn.grid(row=i, column=current_col, columnspan=span, sticky='nsew', padx=1, pady=1)

                current_col += span

    def _process_key(self, key):
        current = self.display_var.get()
        if key == 'OK':
            self.target_var.set(current)
            self.destroy()
        elif key == 'CANCEL':
            self.target_var.set("CANCELLED")
            self.destroy()
        elif key == 'DEL':
            self.display_var.set(current[:-1])
        elif key == 'SPACE':
            self.display_var.set(current + " ")
        elif key == 'CAPS':
            self.switch_mode("uppercase")
        elif key == 'abc':
            self.switch_mode("lowercase")
        elif key == '123':
            self.switch_mode("symbols")
        else:
            self.display_var.set(current + key)
