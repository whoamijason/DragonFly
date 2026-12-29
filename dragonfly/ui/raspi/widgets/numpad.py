"""
dragonfly/ui/raspi/widgets/numpad.py - Popup touch numeric keypad (modal dialog).
Optimized for entering IP addresses and CIDR ranges by finger on 320x240 touchscreens.
"""

import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.theme import COLOR_BG_MAIN


class NumericKeypad(tk.Toplevel):
    """
    Integrated fullscreen virtual touch numeric keypad.
    """

    def __init__(self, parent, target_var, title="Enter IP/Range"):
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

        main_frame = ttk.Frame(self, style='Dark.TFrame')
        main_frame.pack(fill='both', expand=True, padx=4, pady=4)

        self.display_var = tk.StringVar(value=target_var.get())
        display = ttk.Entry(
            main_frame,
            textvariable=self.display_var,
            font=('Helvetica', 13, 'bold'),
            justify='center',
            style='Dark.TEntry'
        )
        display.pack(fill='x', pady=(0, 4))

        grid_frame = ttk.Frame(main_frame, style='Dark.TFrame')
        grid_frame.pack(fill='both', expand=True)

        for i in range(4):
            grid_frame.grid_columnconfigure(i, weight=1)
            grid_frame.grid_rowconfigure(i, weight=1)

        buttons = [
            ('7', 0, 0), ('8', 0, 1), ('9', 0, 2), ('DEL', 0, 3),
            ('4', 1, 0), ('5', 1, 1), ('6', 1, 2), ('/', 1, 3),
            ('1', 2, 0), ('2', 2, 1), ('3', 2, 2), ('.', 2, 3),
            ('0', 3, 0), ('-', 3, 1), ('CANCEL', 3, 2), ('OK', 3, 3)
        ]

        for (text, row, col) in buttons:
            style_name = 'Red.TButton' if text in ('OK', 'CANCEL', 'DEL') else 'Gray.TButton'
            btn = ttk.Button(
                grid_frame,
                text=text,
                style=style_name,
                command=lambda k=text: self._process_key(k)
            )
            btn.grid(row=row, column=col, sticky='nsew', padx=2, pady=2)

    def _process_key(self, key):
        current = self.display_var.get()
        if key == 'OK':
            self.target_var.set(current)
            self.destroy()
        elif key == 'CANCEL':
            self.destroy()
        elif key == 'DEL':
            self.display_var.set(current[:-1])
        else:
            self.display_var.set(current + key)
