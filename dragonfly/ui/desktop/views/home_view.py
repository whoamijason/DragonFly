"""
dragonfly/ui/desktop/views/home_view.py - Home screen and splash animation for Desktop.
"""

import random
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.config import DRAGON_ART


class HomeView(BaseView):
    """
    Welcome view with animation and red ASCII art.
    """

    def __init__(self, app):
        super().__init__(app)
        self.noise_chars = ["░", "▒", "▓", "█", "#", "@", "%", "*"]
        self.total_frames = 18
        self.current_frame = 0
        self.splash_label = None
        self.splash_font = None

    def render_splash(self):
        """Displays the initial digital decoding animation."""
        self.clear_frame()
        container = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        container.pack(expand=True, fill="both", padx=20, pady=20)

        self.splash_font = ctk.CTkFont(family="Courier", size=14, weight="bold")
        self.splash_label = ctk.CTkLabel(
            container,
            text="",
            font=self.splash_font,
            text_color="#ff4d4d",
            justify="center"
        )
        self.splash_label.pack(pady=10, fill="both", expand=True)

        ascii_lines = DRAGON_ART.split('\n')
        max_chars = max(len(line) for line in ascii_lines) if ascii_lines else 100

        def resize_ascii_art(event):
            if event.width > 50:
                new_size = int((event.width * 0.95) / (max_chars * 0.6))
                new_size = max(3, min(new_size, 18))
                if self.splash_font.cget("size") != new_size:
                    self.splash_font.configure(size=new_size)

        container.bind("<Configure>", resize_ascii_art)
        self.current_frame = 0
        self._animate_splash()

    def _animate_splash(self):
        if self.current_frame > self.total_frames:
            self.app.after(500, self.render)
            return

        noise_level = 1.0 - (self.current_frame / self.total_frames)
        scrambled_text = ""

        for char in DRAGON_ART:
            if char not in (" ", "\n"):
                if random.random() < noise_level:
                    scrambled_text += random.choice(self.noise_chars)
                else:
                    scrambled_text += char
            else:
                scrambled_text += char

        if self.splash_label and self.splash_label.winfo_exists():
            self.splash_label.configure(text=scrambled_text)
            self.current_frame += 1
            self.app.after(80, self._animate_splash)

    def render(self):
        """Displays the main home screen."""
        self.clear_frame()
        container = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        container.pack(expand=True, fill="both", padx=20, pady=20)

        title_label = ctk.CTkLabel(
            container,
            text="WELCOME TO DRAGONFLY SYSTEM",
            font=ctk.CTkFont(size=28, weight="bold"),
            text_color="#ff4d4d"
        )
        title_label.pack(pady=(30, 10))

        subtitle_label = ctk.CTkLabel(
            container,
            text="Red Team Toolbox - Auditing & Pentesting",
            font=ctk.CTkFont(size=16),
            text_color="#aaaaaa"
        )
        subtitle_label.pack(pady=(0, 30))

        ascii_font = ctk.CTkFont(family="Courier", size=14, weight="bold")
        ascii_label = ctk.CTkLabel(
            container,
            text=DRAGON_ART,
            font=ascii_font,
            text_color="#ff4d4d",
            justify="center"
        )
        ascii_label.pack(pady=10, fill="x", expand=True)

        ascii_lines = DRAGON_ART.split('\n')
        max_chars = max(len(line) for line in ascii_lines) if ascii_lines else 100

        def resize_ascii_art(event):
            if event.width > 50:
                new_size = int((event.width * 0.95) / (max_chars * 0.6))
                new_size = max(3, min(new_size, 18))
                if ascii_font.cget("size") != new_size:
                    ascii_font.configure(size=new_size)

        container.bind("<Configure>", resize_ascii_art)

        ctk.CTkFrame(container, height=2, fg_color="#ff4d4d").pack(fill="x", padx=50, pady=20)

        footer = ctk.CTkLabel(
            container,
            text="Select a tool from the sidebar menu to get started.",
            font=ctk.CTkFont(size=14),
            text_color="#888888"
        )
        footer.pack(pady=20)
