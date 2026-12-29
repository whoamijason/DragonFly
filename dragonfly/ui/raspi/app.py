"""
dragonfly/ui/raspi/app.py - Root window and controller for the Raspberry Pi edition (Tkinter).
Designed specifically for a 320x240 TFT touchscreen (GPIO/SPI) on Raspberry Pi OS Lite.
"""

import gc
import queue
import threading
import tkinter as tk
from tkinter import ttk
from dragonfly.services import ServiceContainer
from dragonfly.ui.raspi.theme import (
    COLOR_BG_MAIN,
    COLOR_BG_BASE,
    COLOR_TEXT_TERMINAL,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    setup_ttk_styles
)
from dragonfly.ui.raspi.widgets import create_statusbar
from dragonfly.ui.raspi.views import (
    HomeView,
    ReconView,
    MacView,
    WiFiView,
    GadgetsView,
    DuckyView,
    PoisonView,
    UtilsView,
    ExplorerView
)


class RaspiApp(tk.Tk):
    """
    Main application for Raspberry Pi Zero 2 WH optimized for a 320x240 touchscreen.
    """

    def __init__(self):
        super().__init__()

        self.title("DRAGON FLY - RED TEAM TOOLBOX")

        screen_width = self.winfo_screenwidth() or 320
        screen_height = self.winfo_screenheight() or 240
        self.geometry(f"{screen_width}x{screen_height}")
        self.resizable(True, True)
        self.configure(bg=COLOR_BG_MAIN)

        # Configure ttk clam styles
        self.style = setup_ttk_styles()

        # Fullscreen Kiosk (removes OS title bar, minimize, maximize, and borders)
        def apply_kiosk():
            try:
                self.attributes('-fullscreen', True)
                self.attributes('-topmost', True)
                self.lift()
                self.focus_force()
            except Exception:
                pass
        try:
            self.attributes('-fullscreen', True)
        except Exception:
            pass
        self.after(500, apply_kiosk)
        self.after(1500, apply_kiosk)

        # Escape key to exit
        self.bind("<Escape>", lambda event: self.destroy())

        # Shared backend services container
        self.services = ServiceContainer()

        # Bottom HUD status bar
        self.statusbar_frame, self.lbl_ip, self.lbl_iface = create_statusbar(self)

        # Main container for views
        self.main_frame = tk.Frame(self, bg=COLOR_BG_MAIN)
        self.main_frame.pack(fill='both', expand=True)

        # Thread-safe queue for synchronizing background threads
        self._ui_queue = queue.Queue()
        self.after(30, self._poll_ui_queue)

        # Touch console buffer variables
        self.console_frame = None
        self.console_textbox = None
        self.console_scrollbar = None
        self.console_buffer = []
        self.console_pending = False
        self._console_after_id = None
        self._console_drag_start_y = 0

        # Back button
        self.back_btn = None

        # Instantiate views
        self.views = {
            'home': HomeView(self),
            'recon': ReconView(self),
            'mac': MacView(self),
            'wifi': WiFiView(self),
            'gadgets': GadgetsView(self),
            'ducky': DuckyView(self),
            'poison': PoisonView(self),
            'utils': UtilsView(self),
            'explorer': ExplorerView(self)
        }

        # Update status HUD in the background
        self._update_hud()

        # Start with splash animation
        self.views['home'].render_splash()

    def _poll_ui_queue(self):
        """Processes pending callbacks queued from worker threads on the main Tkinter thread."""
        try:
            while True:
                callback = self._ui_queue.get_nowait()
                try:
                    callback()
                except Exception:
                    pass
        except queue.Empty:
            pass
        finally:
            self.after(30, self._poll_ui_queue)

    def _update_hud(self):
        """Updates the active IP and interface in the bottom HUD."""
        try:
            ip = self.services.recon.get_auto_ip()
            self.lbl_ip.config(text=f" [NET] {ip}")
            ifaces = self.services.mac.get_interfaces()
            if ifaces:
                self.lbl_iface.config(text=f"{ifaces[0]} ●")
        except Exception:
            pass

    def clear_main_frame(self):
        """Clears the main frame contents and triggers garbage collection."""
        if self._console_after_id:
            try:
                self.after_cancel(self._console_after_id)
            except Exception:
                pass
            self._console_after_id = None
        self.console_pending = False
        self.console_buffer.clear()

        for widget in self.main_frame.winfo_children():
            widget.destroy()
        self.back_btn = None
        self.console_frame = None
        self.console_textbox = None
        gc.collect()

    def add_back_button(self, callback):
        """Adds a Back button to the top-left corner."""
        self.back_btn = ttk.Button(self.main_frame, text="← Back", style='Gray.TButton', command=callback)
        self.back_btn.pack(anchor="nw", padx=2, pady=2)

    def show_console(self, parent=None):
        """Creates the buffered, scrollable touch console inside the specified container."""
        if parent is None:
            parent = self.main_frame

        self.console_frame = tk.Frame(
            parent,
            bg='#050505',
            highlightbackground="#333333",
            highlightcolor="#333333",
            highlightthickness=1
        )
        self.console_frame.pack(fill='x', padx=4, pady=4)

        self.console_textbox = tk.Text(
            self.console_frame,
            height=4,
            bg='#050505',
            fg=COLOR_TEXT_TERMINAL,
            font=('Courier', 8, 'bold'),
            state='disabled',
            highlightthickness=0,
            borderwidth=0,
            relief='flat'
        )

        self.console_scrollbar = ttk.Scrollbar(
            self.console_frame,
            orient="vertical",
            command=self.console_textbox.yview,
            style='Dark.Vertical.TScrollbar'
        )

        self.console_textbox.configure(yscrollcommand=self.console_scrollbar.set)
        self.console_scrollbar.pack(side="right", fill="y")
        self.console_textbox.pack(side="left", fill="x", expand=True, padx=(3, 0), pady=1)

        self.console_textbox.bind("<Button-1>", self._on_console_touch_start)
        self.console_textbox.bind("<B1-Motion>", self._on_console_touch_drag)

    def _on_console_touch_start(self, event):
        self._console_drag_start_y = event.y

    def _on_console_touch_drag(self, event):
        dy = self._console_drag_start_y - event.y
        if abs(dy) > 3:
            fraction = 1 if dy > 0 else -1
            if self.console_textbox:
                self.console_textbox.yview_scroll(fraction, "units")
            self._console_drag_start_y = event.y

    def write_console(self, text: str):
        """Appends text to the buffer in a thread-safe way and schedules a batch flush."""
        if threading.current_thread() is not threading.main_thread():
            self._ui_queue.put(lambda: self.write_console(text))
            return

        self.console_buffer.append(text)
        if not self.console_pending:
            self.console_pending = True
            self._console_after_id = self.after(500, self._flush_console)

    def _flush_console(self):
        """Flushes buffered lines into the console text widget."""
        self.console_pending = False
        self._console_after_id = None
        if not self.console_textbox or not self.console_textbox.winfo_exists():
            return
        lines = "\n".join(self.console_buffer) + "\n"
        self.console_buffer.clear()
        try:
            self.console_textbox.configure(state='normal')
            self.console_textbox.insert('end', lines)
            self.console_textbox.see('end')
            self.console_textbox.configure(state='disabled')
        except Exception:
            pass


def run_raspi_app():
    """Entry point for the Raspberry Pi application."""
    app = RaspiApp()
    app.mainloop()


if __name__ == "__main__":
    run_raspi_app()
