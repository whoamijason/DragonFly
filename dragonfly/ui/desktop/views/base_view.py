"""
dragonfly/ui/desktop/views/base_view.py - Base class for modular Desktop views.
Provides access to shared services and UI helper methods.
"""

import customtkinter as ctk
from dragonfly.ui.desktop.theme import (
    COLOR_BG_MAIN,
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_DANGER,
    COLOR_BTN_DISABLED,
    COLOR_TEXT_TERMINAL
)


class BaseView:
    """
    Base view with helpers for manipulating main_frame, console, and navigation.
    """

    def __init__(self, app):
        self.app = app
        self.services = app.services
        self.main_frame = app.main_frame

    def render(self):
        """Method to be implemented by each view to render its content."""
        raise NotImplementedError

    def clear_frame(self):
        """Clears the main container."""
        self.app.clear_main_frame()

    def add_back_button(self, callback):
        """Adds a Back navigation button."""
        self.app.add_back_button(callback)

    def show_console(self):
        """Ensures the console is visible."""
        self.app.show_console()

    def write_console(self, text: str):
        """Writes a line to the graphical console."""
        self.app.write_console(text)

    def run_on_ui(self, callback):
        """Executes a function on the main Tkinter thread."""
        self.app.after(0, callback)
