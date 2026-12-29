"""
dragonfly/ui/raspi/views/base_view.py - Base class for Raspberry Pi views (Tkinter).
"""

import threading
import tkinter as tk
from tkinter import ttk


class BaseView:
    """
    Base view providing helper methods to access the main app, container, and console.
    """

    def __init__(self, app):
        self.app = app
        self.services = app.services
        self.main_frame = app.main_frame

    def render(self):
        """Abstract method to be implemented by each view."""
        raise NotImplementedError

    def clear_frame(self):
        """Clears the main container."""
        self.app.clear_main_frame()

    def add_back_button(self, callback):
        """Adds the top-left Back button."""
        self.app.add_back_button(callback)

    def show_console(self, parent=None):
        """Packs the graphical console into the specified container or the main frame."""
        self.app.show_console(parent=parent)

    def write_console(self, text: str):
        """Sends a line to the console buffer."""
        self.app.write_console(text)

    def run_on_ui(self, callback):
        """Invokes a callback on the GUI thread in a thread-safe manner."""
        if threading.current_thread() is threading.main_thread():
            callback()
        elif hasattr(self.app, '_ui_queue'):
            self.app._ui_queue.put(callback)
        else:
            try:
                self.app.after(0, callback)
            except Exception:
                pass
