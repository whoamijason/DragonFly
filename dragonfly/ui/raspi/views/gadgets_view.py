"""
dragonfly/ui/raspi/views/gadgets_view.py - NRF24 and Sub-1GHz hardware view for Raspberry Pi.
Optimized for 320x240 TFT screens with async detection, hot-plug support, and error handling.
"""

import gc
import threading
import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame
from dragonfly.ui.raspi.theme import FONT_BODY_B


class GadgetsView(BaseView):
    """
    Control view for NRF24 (ESP32) and Sub-1GHz (CC1101) RF hardware modules.
    """

    def render(self):
        """NRF24 Jammer menu with non-blocking async detection."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="NRF24 JAMMER (ESP32)", style='Title.TLabel').pack(pady=2)

        loading_lbl = ttk.Label(self.main_frame, text="Detecting/syncing USB gadget...", style='Gray.TLabel')
        loading_lbl.pack(pady=20)

        def async_check():
            connected = self.services.jammer.is_connected()
            if connected:
                # Validate the handle with a real round-trip: prevents showing
                # "Connected" on a stale port (hot-unplug) or if the ESP32
                # rebooted since the last sync.
                connected = self.services.jammer.ping()
            if not connected:
                g = self.services.jammer.get_gadget(force_reconnect=True)
                connected = g.is_available() if g else False
            port = self.services.jammer.get_port()
            self.run_on_ui(lambda: self._build_interface(connected, port, loading_lbl))

        threading.Thread(target=async_check, daemon=True).start()

    def _build_interface(self, connected: bool, port: str = None, loading_lbl=None):
        """Builds the interface according to the ESP32 connection state."""
        if loading_lbl is not None and loading_lbl.winfo_exists():
            loading_lbl.destroy()

        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)
        ttk.Label(self.main_frame, text="NRF24 JAMMER (ESP32)", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=12)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        if connected and port:
            status_txt = f"Connected ({port})"
        elif connected:
            status_txt = "Connected"
        else:
            status_txt = "Disconnected"

        status_clr = "#00ff00" if connected else "#ff4d4d"
        ttk.Label(
            scroll.scrollable_frame,
            text=f"Status: {status_txt}",
            foreground=status_clr,
            font=FONT_BODY_B
        ).pack(pady=(2, 8))

        if connected:
            scroll.add_button("Start Jamming", self._on_start_jam, style='Red.TButton', width=28)
            scroll.add_button("Stop Jamming", self._on_stop_jam, style='Danger.TButton', width=28)
            scroll.add_button("Check Status", self._on_status, style='Gray.TButton', width=28)
            scroll.add_button("Reconnect / Reset", self._async_reconnect, style='Gray.TButton', width=28)
        else:
            ttk.Label(scroll.scrollable_frame, text="Connect the ESP32 via USB.", style='Gray.TLabel').pack(pady=5)
            scroll.add_button("Search Device", self._async_reconnect, style='Red.TButton', width=28)

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _async_reconnect(self):
        """Handles reconnection by forcing serial link teardown and reset."""
        self.write_console("[*] Searching for device...")

        def do_reconnect():
            g = self.services.jammer.get_gadget(force_reconnect=True)
            connected = g.is_available() if g else False
            port = self.services.jammer.get_port()

            if not connected:
                hint = self.services.jammer.get_usb_mode_hint()

                def _notify():
                    self.write_console("[!] Hardware not detected.")
                    if hint:
                        self.write_console(hint)

                self.run_on_ui(_notify)
            else:
                p_text = f" on {port}" if port else ""
                self.run_on_ui(lambda: self.write_console(f"[+] NRF24 gadget connected{p_text}."))

            self.run_on_ui(lambda: self._build_interface(connected, port))

        threading.Thread(target=do_reconnect, daemon=True).start()

    def _on_start_jam(self):
        """Starts the RF sweep on a background thread."""
        threading.Thread(
            target=lambda: self.services.jammer.start_sweep_jam(on_output=self.write_console),
            daemon=True
        ).start()

    def _on_stop_jam(self):
        """Stops the RF sweep on a background thread."""
        threading.Thread(
            target=lambda: self.services.jammer.stop_sweep_jam(on_output=self.write_console),
            daemon=True
        ).start()

    def _on_status(self):
        """Queries the microcontroller status on a background thread."""
        threading.Thread(
            target=lambda: self.services.jammer.get_status(on_output=self.write_console),
            daemon=True
        ).start()

    def render_sub1ghz(self):
        """Sub-1GHz RF (CC1101) menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="SUB-1GHZ RF (CC1101)", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        scroll.add_button("Scan Frequencies", lambda: self.services.sub1ghz.send_rf_command("SCAN", on_output=self.write_console), style='Red.TButton', width=28)
        scroll.add_button("Frequency 433.92 MHz", lambda: self.services.sub1ghz.send_rf_command("FREQ 433920000", on_output=self.write_console), style='Red.TButton', width=28)
        scroll.add_button("Frequency 315.00 MHz", lambda: self.services.sub1ghz.send_rf_command("FREQ 315000000", on_output=self.write_console), style='Red.TButton', width=28)
        scroll.add_button("Frequency 868.35 MHz", lambda: self.services.sub1ghz.send_rf_command("FREQ 868350000", on_output=self.write_console), style='Red.TButton', width=28)
        scroll.add_button("Stop Transmission", lambda: self.services.sub1ghz.send_rf_command("STOP", on_output=self.write_console), style='Danger.TButton', width=28)

        self.show_console(parent=scroll.scrollable_frame)
