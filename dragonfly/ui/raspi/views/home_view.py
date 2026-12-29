"""
dragonfly/ui/raspi/views/home_view.py - Home menu and splash screen for Raspberry Pi.
Designed for thumb touch navigation on 320x240 screens.
"""

import os
import random
import tkinter as tk
from tkinter import ttk
try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame, create_separator
from dragonfly.ui.raspi.theme import (
    COLOR_BG_MAIN,
    COLOR_RED_BRIGHT,
    COLOR_TEXT_SECONDARY,
    COLOR_TEXT_TERMINAL,
    FONT_TITLE,
    FONT_MICRO,
    FONT_BODY_B
)
from dragonfly.config import DRAGON_ART, DIR_ICONS


class HomeView(BaseView):
    """
    Home screen with startup glitch animation and main touch icon menu.
    """

    def __init__(self, app):
        super().__init__(app)
        self.noise_chars = ["░", "▒", "▓", "█", "#", "@", "%", "*"]
        self.total_frames = 14
        self.current_frame = 0
        self.splash_label = None
        self.icon_cache = {}
        self.current_icon_refs = []

    def render_splash(self):
        """Startup animation."""
        self.clear_frame()
        self.splash_label = tk.Label(
            self.main_frame,
            text="",
            font=('Courier', 6, 'bold'),
            bg=COLOR_BG_MAIN,
            fg=COLOR_RED_BRIGHT,
            justify="center"
        )
        self.splash_label.pack(expand=True, fill="both")
        self.current_frame = 0
        self._animate_splash()

    def _animate_splash(self):
        if self.current_frame > self.total_frames:
            self.app.after(300, self.render)
            return

        noise_level = 1.0 - (self.current_frame / self.total_frames)
        text = ""
        # Take a subset of lines from the ASCII art so it fits on 320x240
        lines = DRAGON_ART.strip().split("\n")[20:45]
        reduced_art = "\n".join(lines)

        for char in reduced_art:
            if char not in (" ", "\n"):
                text += random.choice(self.noise_chars) if random.random() < noise_level else char
            else:
                text += char

        if self.splash_label and self.splash_label.winfo_exists():
            self.splash_label.configure(text=text)
            self.current_frame += 1
            self.app.after(70, self._animate_splash)

    def render(self):
        """Main touch menu with responsive icons."""
        self.clear_frame()

        # Header
        ttk.Label(self.main_frame, text="DRAGON FLY SYSTEM", style='Title.TLabel').pack(pady=(8, 2))
        ttk.Label(self.main_frame, text="Red Team Toolbox", style='Gray.TLabel').pack(pady=(0, 6))

        # Dynamic resolution detection
        current_width = self.app.winfo_width()
        if current_width <= 1:
            current_width = self.app.winfo_screenwidth()

        if current_width <= 320:
            columns = 2
            icon_size = (44, 44)
            cell_padding = 6
        elif current_width <= 480:
            columns = 3
            icon_size = (54, 54)
            cell_padding = 10
        else:
            columns = 4
            icon_size = (72, 72)
            cell_padding = 16

        # ScrollableFrame to enable scrolling on vertical overflow
        scroll_menu = ScrollableFrame(self.main_frame)
        scroll_menu.pack(fill='both', expand=True, padx=2, pady=2)

        # Main grid
        grid_frame = ttk.Frame(scroll_menu.scrollable_frame, style='Dark.TFrame')
        grid_frame.pack(fill='both', expand=True, padx=4, pady=4)

        options = [
            ("Recon", self.app.views['recon'].render, "recon.png"),
            ("MAC Changer", self.app.views['mac'].render, "mac.png"),
            ("WiFi Audit", self.app.views['wifi'].render, "wifi.png"),
            ("NRF24 Jammer", self.app.views['gadgets'].render, "jammer.png"),
            ("Rubber Ducky", self.app.views['ducky'].render, "ducky.png"),
            ("PoisonTap", self.app.views['poison'].render, "poison.png"),
            ("OS Utilities", self.app.views['utils'].render, "utils.png"),
            ("Self-Destruct", self.show_self_destruct_menu, "destroy.png")
        ]

        # Prevent GC from discarding image references
        self.current_icon_refs = []

        for index, (label_text, command, icon_file) in enumerate(options):
            row = index // columns
            col = index % columns

            photo = None
            if HAS_PIL:
                icon_path = os.path.join(DIR_ICONS, icon_file)
                cache_key = (icon_path, icon_size)

                if cache_key in self.icon_cache:
                    photo = self.icon_cache[cache_key]
                else:
                    try:
                        img = Image.open(icon_path).resize(icon_size, Image.Resampling.LANCZOS)
                        photo = ImageTk.PhotoImage(img)
                        self.icon_cache[cache_key] = photo
                    except Exception:
                        try:
                            img = Image.new('RGBA', icon_size, (0, 0, 0, 0))
                            photo = ImageTk.PhotoImage(img)
                            self.icon_cache[cache_key] = photo
                        except Exception:
                            photo = None

            if photo is not None:
                self.current_icon_refs.append(photo)
                spaced_text = f"\n{label_text}"
                btn = ttk.Button(grid_frame, text=spaced_text, image=photo, compound="top",
                                 style='AppIcon.TButton', command=command)
            else:
                btn = ttk.Button(grid_frame, text=label_text, style='Menu.TButton', command=command)

            btn.grid(row=row, column=col, padx=cell_padding, pady=cell_padding, sticky="nsew")

            grid_frame.grid_columnconfigure(col, weight=1)
            grid_frame.grid_rowconfigure(row, weight=1)

    def show_self_destruct_menu(self):
        """Self-destruct confirmation submenu."""
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="SELF-DESTRUCT", style='Title.TLabel').pack(pady=2)

        scroll_destruct = ScrollableFrame(self.main_frame, max_items=10)
        scroll_destruct.pack(fill='both', expand=True, padx=2, pady=2)

        message = ("This will WIPE ALL DATA\nfrom the SD card.\n\n"
                   "The system will become UNUSABLE.\n\n"
                   "Are you ABSOLUTELY SURE?")

        lbl_warning = ttk.Label(scroll_destruct.scrollable_frame, text=message,
                                style='Dark.TLabel', wraplength=280, justify='center')
        scroll_destruct.add_widget(lbl_warning, pady=(10, 15))

        def execute_destruction():
            self.write_console("[!] Initiating self-destruct...")
            self.app.destroy()

        scroll_destruct.add_button(text="YES, DESTROY ALL",
                                   command=execute_destruction,
                                   style='Red.TButton', width=28)
        scroll_destruct.add_button(text="NO, BACK TO MENU",
                                   command=self.render,
                                   style='Gray.TButton', width=28)
        self.show_console(parent=scroll_destruct.scrollable_frame)
