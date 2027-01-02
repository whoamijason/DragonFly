"""
dragonfly/ui/raspi/app.py - Root kiosk controller for DragonFly Raspberry Pi Edition.

Engineered for Raspberry Pi Zero 2 WH (512 MB RAM) + SHCHV 2.4" 320x240 SPI TFT:
- Global TaskCoordinator for exclusive hardware locks & conflict prevention.
- Monotonic nav_token to drop stale background worker callbacks cleanly.
- Shared 200 ms TouchDebouncer against XPT2046 resistive contact bounce.
- Persistent 300-line log ring buffer + slide-over [LOG] drawer accessible anywhere.
- Non-blocking background HUD refresher (IP, USB OTG profile, primary interface).
- Supports DRAGONFLY_WINDOWED=1 / DRAGONFLY_GEOMETRY=320x240 for local verification.
"""

from __future__ import annotations

import collections
import gc
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk

from dragonfly.services import ServiceContainer
from dragonfly.ui.raspi.task_coordinator import TaskCoordinator, TouchDebouncer
from dragonfly.ui.raspi.theme import (
    COLOR_BG_MAIN,
    CONSOLE_FLUSH_MS,
    CONSOLE_MAX_LINES,
    SCREEN_H,
    SCREEN_W,
    TOUCH_DEBOUNCE_MS,
    setup_ttk_styles,
)
from dragonfly.ui.raspi.widgets import (
    IconRegistry,
    LiveConsoleWidget,
    LogDrawer,
    create_statusbar,
)
from dragonfly.ui.raspi.views import (
    DuckyView,
    ExplorerView,
    GadgetsView,
    HomeView,
    MacView,
    PoisonView,
    ReconView,
    UtilsView,
    WiFiView,
)


_USB_SHORT_MAP = {
    "hid": "HID",
    "ecm": "ECM",
    "rndis": "RNDIS",
    "hid_ecm": "H+ECM",
    "hid_rndis": "H+RND",
    "host": "HOST",
}


class RaspiApp(tk.Tk):
    """Main Tkinter application for Raspberry Pi Zero 2 WH (320x240 resistive TFT)."""

    def __init__(self, services: ServiceContainer | None = None, start_splash: bool = True):
        super().__init__()

        self.title("DRAGONFLY - RED TEAM TOOLBOX")

        windowed = os.environ.get("DRAGONFLY_WINDOWED", "").strip().lower() in ("1", "true", "yes")
        geom_env = os.environ.get("DRAGONFLY_GEOMETRY", "").strip()
        self.geometry(geom_env if geom_env else (f"{SCREEN_W}x{SCREEN_H}" if windowed else f"{self.winfo_screenwidth() or SCREEN_W}x{self.winfo_screenheight() or SCREEN_H}"))
        if windowed and not geom_env:
            self.minsize(SCREEN_W, SCREEN_H)
            self.maxsize(SCREEN_W, SCREEN_H)
        elif geom_env and "x" in geom_env:
            try:
                gw, gh = (int(p) for p in geom_env.split("+")[0].split("x"))
                self.minsize(gw, gh)
                self.maxsize(gw, gh)
            except Exception:
                pass

        self.resizable(windowed, windowed)
        self.configure(bg=COLOR_BG_MAIN)

        # Configure Monolith Deck ttk styles + probe real X11 fonts
        self.style = setup_ttk_styles(self)

        # Fullscreen Kiosk on Pi (skipped in windowed preview/test mode)
        if not windowed:
            def apply_kiosk():
                try:
                    self.attributes("-fullscreen", True)
                    self.attributes("-topmost", True)
                    self.lift()
                    self.focus_force()
                except Exception:
                    pass

            try:
                self.attributes("-fullscreen", True)
            except Exception:
                pass
            self.after(400, apply_kiosk)
            self.after(1400, apply_kiosk)

        self.bind("<Escape>", lambda _event: self.destroy())

        # Shared backend services container
        self.services = services or ServiceContainer()

        # Core safety, icon, and debouncing subsystems
        self._ui_queue: queue.Queue = queue.Queue()
        self.debouncer = TouchDebouncer(cooldown_ms=TOUCH_DEBOUNCE_MS)
        self.icons = IconRegistry()
        self.nav_token: int = 0
        self.active_shell = None
        self._closing = False

        self.tasks = TaskCoordinator(on_change=self._on_tasks_changed)

        # Bottom 20 px Live StatusBar
        self.statusbar, self.lbl_ip, self.lbl_iface = create_statusbar(
            self, on_toggle_log=self.toggle_log_drawer
        )
        self.statusbar_frame = self.statusbar

        # Main view container
        self.main_frame = tk.Frame(self, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
        self.main_frame.pack(fill="both", expand=True)

        # Global bounded 300-line log ring & batched flush state
        self.log_history: collections.deque[str] = collections.deque(maxlen=CONSOLE_MAX_LINES)
        self.console_buffer: list[str] = []
        self.console_pending = False
        self._console_after_id = None
        self._active_console: LiveConsoleWidget | None = None
        self._log_drawer: LogDrawer | None = None

        # Legacy attribute stubs for any code inspecting them
        self.console_frame = None
        self.console_textbox = None
        self.back_btn = None

        # Instantiate modular views
        self.views = {
            "home": HomeView(self),
            "recon": ReconView(self),
            "mac": MacView(self),
            "wifi": WiFiView(self),
            "gadgets": GadgetsView(self),
            "ducky": DuckyView(self),
            "poison": PoisonView(self),
            "utils": UtilsView(self),
            "explorer": ExplorerView(self),
        }

        # Start UI queue poller & non-blocking HUD loop
        self._poll_after_id = self.after(30, self._poll_ui_queue)
        self._hud_running = False
        self._hud_after_id = self.after(150, self._schedule_hud_refresh)

        skip_splash = os.environ.get("DRAGONFLY_SKIP_SPLASH", "").strip().lower() in ("1", "true", "yes")
        if start_splash and not skip_splash:
            self.views["home"].render_splash()
        else:
            self.views["home"].render()

    # ------------------------------------------------------------------
    # Thread-Safe UI Queue & Navigation Tokens
    # ------------------------------------------------------------------
    def _poll_ui_queue(self):
        if self._closing:
            return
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
            if not self._closing:
                try:
                    self._poll_after_id = self.after(30, self._poll_ui_queue)
                except Exception:
                    pass

    def run_on_ui(self, callback, *, expected_token: int | None = None):
        """Queues a callback onto the main Tkinter thread, optionally gated by nav_token."""
        def _wrapped():
            if self._closing:
                return
            if expected_token is not None and expected_token != self.nav_token:
                return
            callback()

        if threading.current_thread() is threading.main_thread():
            _wrapped()
        else:
            self._ui_queue.put(_wrapped)

    def _on_tasks_changed(self):
        """Refreshes active-task badges in the current ScreenShell whenever tasks start/stop."""
        def _refresh():
            if self.active_shell is not None and self.active_shell.winfo_exists():
                self.active_shell.refresh_active_task_pill()

        self.run_on_ui(_refresh)

    # ------------------------------------------------------------------
    # Live Non-Blocking HUD Telemetry
    # ------------------------------------------------------------------
    def _schedule_hud_refresh(self):
        if self._closing:
            return
        if not self._hud_running:
            self._hud_running = True
            threading.Thread(target=self._hud_worker, daemon=True).start()
        try:
            self._hud_after_id = self.after(6000, self._schedule_hud_refresh)
        except Exception:
            pass

    def _hud_worker(self):
        ip = ""
        iface = ""
        usb_short = "HOST"
        online = False
        try:
            ip = self.services.recon.get_auto_ip() or ""
            online = bool(ip and ip != "127.0.0.1")
        except Exception:
            pass
        try:
            ifaces = self.services.mac.get_interfaces() or []
            if ifaces:
                iface = ifaces[0]
        except Exception:
            pass
        try:
            st = self.services.system.get_usb_gadget_status() or {}
            if st.get("peripheral"):
                prof = st.get("profile") or "hid"
                usb_short = _USB_SHORT_MAP.get(prof, str(prof)[:5].upper())
            else:
                usb_short = "HOST"
        except Exception:
            usb_short = "---"

        def _apply():
            self._hud_running = False
            if self.statusbar.winfo_exists():
                self.statusbar.update_telemetry(
                    ip=ip, iface=iface, usb_short=usb_short, online=online
                )

        self.run_on_ui(_apply)

    def refresh_hud_now(self):
        """Triggers an immediate asynchronous HUD update (e.g., after USB OTG swap)."""
        if not self._hud_running and not self._closing:
            self._hud_running = True
            threading.Thread(target=self._hud_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Frame Lifecycle & Global Console / LogDrawer
    # ------------------------------------------------------------------
    def clear_main_frame(self) -> int:
        """Clears the current view, closes overlays, bumps nav_token, and returns the new token."""
        self.close_log_drawer()
        self.nav_token += 1
        self._active_console = None
        self.active_shell = None
        self.console_frame = None
        self.console_textbox = None
        self.back_btn = None

        for widget in self.main_frame.winfo_children():
            widget.destroy()
        gc.collect()
        return self.nav_token

    def attach_console(self, console_widget: LiveConsoleWidget, preload_lines: int = 24):
        """Registers an embedded LiveConsoleWidget to receive live log flushes."""
        self._active_console = console_widget
        self.console_frame = console_widget
        self.console_textbox = console_widget.text
        if preload_lines > 0 and self.log_history:
            console_widget.set_lines(list(self.log_history)[-preload_lines:])

    def show_console(self, parent=None, height_lines: int = 4):
        """Backward-compatible helper mounting a LiveConsoleWidget into a container."""
        container = parent if parent is not None else self.main_frame
        console = LiveConsoleWidget(container, height_lines=height_lines, show_scrollbar=True)
        console.pack(fill="x", padx=5, pady=3)
        self.attach_console(console, preload_lines=12)
        return console

    def add_back_button(self, callback):
        """Legacy compatibility fallback (new views use ScreenShell TopBar)."""
        self.back_btn = ttk.Button(self.main_frame, text="< BACK", style="Gray.TButton", command=callback)
        self.back_btn.pack(anchor="nw", padx=4, pady=2)

    def write_console(self, text: str):
        """Thread-safe log ingestion into the 300-line ring buffer + batched UI flush."""
        if threading.current_thread() is not threading.main_thread():
            self._ui_queue.put(lambda t=text: self.write_console(t))
            return

        if text is None:
            return
        raw_lines = str(text).splitlines() or [""]
        has_error = False
        for line in raw_lines:
            self.log_history.append(line)
            self.console_buffer.append(line)
            if line.lstrip().startswith("[!]") or "ERROR" in line:
                has_error = True

        if has_error and self._log_drawer is None and self.statusbar.winfo_exists():
            self.statusbar.set_log_state(False, unread_alert=True)

        if not self.console_pending:
            self.console_pending = True
            self._console_after_id = self.after(CONSOLE_FLUSH_MS, self._flush_console)

    def _flush_console(self):
        self.console_pending = False
        self._console_after_id = None
        if not self.console_buffer:
            return
        batch = list(self.console_buffer)
        self.console_buffer.clear()

        if self._active_console is not None and self._active_console.winfo_exists():
            self._active_console.append_lines(batch)
        if self._log_drawer is not None and self._log_drawer.winfo_exists():
            self._log_drawer.console.append_lines(batch)

    def clear_log_history(self):
        self.log_history.clear()
        self.console_buffer.clear()
        if self._active_console is not None and self._active_console.winfo_exists():
            self._active_console.clear()

    def toggle_log_drawer(self):
        if not self.debouncer.allow(key="hud:log", cooldown_ms=180):
            return
        if self._log_drawer is not None and self._log_drawer.winfo_exists():
            self.close_log_drawer()
        else:
            self.open_log_drawer()

    def open_log_drawer(self):
        if self._log_drawer is not None and self._log_drawer.winfo_exists():
            return
        self._flush_console()
        self._log_drawer = LogDrawer(self.main_frame, self, on_close=self.close_log_drawer)
        self._log_drawer.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
        self._log_drawer.lift()
        self.statusbar.set_log_state(True)

    def close_log_drawer(self):
        if self._log_drawer is not None:
            try:
                if self._log_drawer.winfo_exists():
                    self._log_drawer.destroy()
            except Exception:
                pass
            self._log_drawer = None
        if hasattr(self, "statusbar") and self.statusbar.winfo_exists():
            self.statusbar.set_log_state(False)

    def destroy(self):
        self._closing = True
        for attr in ("_console_after_id", "_poll_after_id", "_hud_after_id"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
        super().destroy()


def run_raspi_app():
    """Entry point for the Raspberry Pi application."""
    app = RaspiApp()
    app.mainloop()


if __name__ == "__main__":
    run_raspi_app()
