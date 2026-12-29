"""
dragonfly/ui/desktop/app.py - Main window and controller for the desktop edition.
Integrates the sidebar, view container, and unified console with CustomTkinter.
"""

import os
import customtkinter as ctk
from dragonfly.services import ServiceContainer
from dragonfly.ui.desktop.theme import (
    COLOR_BG_SIDEBAR,
    COLOR_BG_MAIN,
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_TEXT_TERMINAL,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER
)
from dragonfly.ui.desktop.views import (
    HomeView,
    ReconView,
    MacView,
    WiFiView,
    GadgetsView,
    CrackingView,
    UtilsView,
    ExplorerView
)


class DesktopApp(ctk.CTk):
    """
    DragonFly System desktop application with a Dark Mode Red Team interface.
    """

    def __init__(self):
        super().__init__()

        self.title("DRAGON FLY - RED TEAM TOOLBOX")

        # Window dimensions and fullscreen mode configuration
        self.withdraw()
        width = self.winfo_screenwidth()
        height = self.winfo_screenheight()
        self.geometry(f"{width}x{height}+0+0")
        self.deiconify()

        def apply_kiosk_mode():
            try:
                self.attributes('-fullscreen', True)
                self.attributes('-topmost', True)
                self.lift()
                self.focus_force()
                self.update_idletasks()
                self.event_generate('<Motion>', warp=True, x=width // 2, y=height // 2)
            except Exception:
                pass

        self.after(1000, apply_kiosk_mode)
        self.bind("<Escape>", lambda event: self.destroy())

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # 1. Instantiate shared services container
        self.services = ServiceContainer()

        # 2. Build sidebar
        self.sidebar_frame = ctk.CTkFrame(self, width=220, corner_radius=15, fg_color=COLOR_BG_SIDEBAR)
        self.sidebar_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(9, weight=1)

        self.logo_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="DRAGON FLY\nSYSTEM",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#ff4d4d"
        )
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 15))

        # 3. Build main container (Main Frame)
        self.main_frame = ctk.CTkScrollableFrame(self, corner_radius=15, fg_color=COLOR_BG_MAIN)
        self.main_frame.grid(row=0, column=1, padx=(0, 10), pady=10, sticky="nsew")

        # 4. Dynamic elements (Console and Back button)
        self.console_textbox = None
        self.back_btn = None

        # 5. Instantiate modular views
        self.views = {
            'home': HomeView(self),
            'recon': ReconView(self),
            'mac': MacView(self),
            'wifi': WiFiView(self),
            'gadgets': GadgetsView(self),
            'cracking': CrackingView(self),
            'utils': UtilsView(self),
            'explorer': ExplorerView(self)
        }

        # 6. Register navigation buttons
        self._create_sidebar_buttons()

        # 7. Start with Splash Screen
        self.views['home'].render_splash()

    def _create_sidebar_buttons(self):
        """Creates the left sidebar navigation buttons."""
        buttons = [
            ("0. Home", lambda: self.views['home'].render, 1),
            ("1. Reconnaissance", lambda: self.views['recon'].render, 2),
            ("2. MAC Changer", lambda: self.views['mac'].render, 3),
            ("3. WiFi Audit", lambda: self.views['wifi'].render, 4),
            ("4. WPA Cracking", lambda: self.views['cracking'].render, 5),
            ("5. NRF24 Jammer", lambda: self.views['gadgets'].render, 6),
            ("6. OS Utilities", lambda: self.views['utils'].render, 7),
        ]

        for label, cmd_factory, row in buttons:
            btn = ctk.CTkButton(
                self.sidebar_frame,
                text=label,
                command=cmd_factory(),
                fg_color="transparent",
                border_width=2,
                border_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                font=ctk.CTkFont(size=14, weight="bold")
            )
            btn.grid(row=row, column=0, padx=15, pady=8, sticky="ew")

    def clear_main_frame(self):
        """Clears all widgets from the main panel."""
        for widget in self.main_frame.winfo_children():
            widget.destroy()
        self.back_btn = None
        self.console_textbox = None

    def add_back_button(self, callback):
        """Adds a Back navigation button at the top."""
        self.back_btn = ctk.CTkButton(
            self.main_frame,
            text="← Back",
            width=80,
            fg_color=COLOR_BTN_GRAY,
            hover_color=COLOR_BTN_GRAY_HOVER,
            command=callback
        )
        self.back_btn.pack(anchor="nw", padx=10, pady=5)

    def show_console(self):
        """Initializes and packs the graphical output console."""
        if self.console_textbox is None or not self.console_textbox.winfo_exists():
            self.console_textbox = ctk.CTkTextbox(
                self.main_frame,
                font=ctk.CTkFont(family="Courier", size=13),
                fg_color="#0a0a0a",
                text_color=COLOR_TEXT_TERMINAL,
                corner_radius=12,
                height=250
            )
            self.console_textbox.pack(fill="both", expand=True, padx=20, pady=(15, 20))

    def write_console(self, text: str):
        """Safely appends text to the console."""
        def append():
            try:
                if self.console_textbox and self.console_textbox.winfo_exists():
                    self.console_textbox.insert("end", text + "\n")
                    self.console_textbox.see("end")
            except Exception:
                pass
        self.after(0, append)


def run_desktop_app():
    """Entry point for launching the desktop application."""
    app = DesktopApp()
    app.mainloop()


if __name__ == "__main__":
    run_desktop_app()
