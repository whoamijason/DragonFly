"""
dragonfly/ui/desktop/views/gadgets_view.py - External RF hardware and NRF24 gadget view for Desktop.
"""

import threading
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    COLOR_STATUS_ACTIVE,
    COLOR_STATUS_INACTIVE
)


class GadgetsView(BaseView):
    """
    View for interacting with external microcontroller hardware (ESP32 / NRF24).
    """

    def __init__(self, app):
        super().__init__(app)
        self.btn_jam_start = None
        self.btn_jam_stop = None

    def render(self):
        """Displays the NRF24 Jammer control panel with asynchronous hardware detection."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="NRF24 JAMMER (ESP32 BLUE-FLY)",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(10, 5))

        loading_lbl = ctk.CTkLabel(self.main_frame, text="Detecting/synchronizing hardware over USB...", text_color="#aaaaaa")
        loading_lbl.pack(pady=20)
        self.show_console()

        def async_check():
            connected = self.services.jammer.is_connected()
            if connected:
                # Validate the handle with a real round-trip: avoids showing
                # "Connected" on a stale port or after an ESP32 reset.
                connected = self.services.jammer.ping()
            if not connected:
                g = self.services.jammer.get_gadget(force_reconnect=True)
                connected = g.is_available() if g else False
            port = self.services.jammer.get_port()
            self.run_on_ui(lambda: self._build_interface(connected, port))

        threading.Thread(target=async_check, daemon=True).start()

    def _build_interface(self, connected: bool, port: str = None):
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="NRF24 JAMMER (ESP32 BLUE-FLY)",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=10)

        status_text = f"Connected ({port})" if (connected and port) else ("Connected" if connected else "Disconnected")
        status_color = COLOR_STATUS_ACTIVE if connected else COLOR_STATUS_INACTIVE

        ctk.CTkLabel(
            self.main_frame,
            text=f"Device Status: {status_text}",
            text_color=status_color,
            font=ctk.CTkFont(size=15, weight="bold")
        ).pack(pady=(2, 15))

        if connected:
            self.btn_jam_start = ctk.CTkButton(
                self.main_frame,
                text="Activate Sweep Jamming (2.4 GHz)",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                height=40,
                command=self._on_start_jam
            )
            self.btn_jam_start.pack(fill="x", padx=40, pady=5)

            self.btn_jam_stop = ctk.CTkButton(
                self.main_frame,
                text="Stop Jamming",
                fg_color=COLOR_BTN_DANGER,
                hover_color=COLOR_BTN_DANGER_HOVER,
                height=40,
                command=self._on_stop_jam
            )
            self.btn_jam_stop.pack(fill="x", padx=40, pady=5)

            ctk.CTkButton(
                self.main_frame,
                text="Check Status",
                fg_color=COLOR_BTN_GRAY,
                hover_color=COLOR_BTN_GRAY_HOVER,
                height=40,
                command=self._on_status
            ).pack(fill="x", padx=40, pady=5)

            ctk.CTkButton(
                self.main_frame,
                text="Reconnect / Sync",
                fg_color=COLOR_BTN_GRAY,
                hover_color=COLOR_BTN_GRAY_HOVER,
                height=40,
                command=self._async_reconnect
            ).pack(fill="x", padx=40, pady=5)
        else:
            ctk.CTkLabel(
                self.main_frame,
                text="Connect the ESP32 flashed with the NRF24 firmware to the USB port.",
                text_color="#aaaaaa"
            ).pack(pady=10)

            ctk.CTkButton(
                self.main_frame,
                text="Search Device",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                height=40,
                command=self._async_reconnect
            ).pack(fill="x", padx=40, pady=10)

        self.show_console()

    def _async_reconnect(self):
        self.write_console("[*] Searching for device...")

        def do_reconnect():
            g = self.services.jammer.get_gadget(force_reconnect=True)
            connected = g.is_available() if g else False
            port = self.services.jammer.get_port()
            if not connected:
                self.run_on_ui(lambda: self.write_console("[!] Hardware not detected."))
            else:
                port_text = f" on {port}" if port else ""
                self.run_on_ui(lambda: self.write_console(f"[+] NRF24 gadget connected{port_text}."))
            self.run_on_ui(lambda: self._build_interface(connected, port))

        threading.Thread(target=do_reconnect, daemon=True).start()

    def _on_start_jam(self):
        threading.Thread(
            target=lambda: self.services.jammer.start_sweep_jam(on_output=self.write_console),
            daemon=True
        ).start()

    def _on_stop_jam(self):
        threading.Thread(
            target=lambda: self.services.jammer.stop_sweep_jam(on_output=self.write_console),
            daemon=True
        ).start()

    def _on_status(self):
        threading.Thread(
            target=lambda: self.services.jammer.get_status(on_output=self.write_console),
            daemon=True
        ).start()
