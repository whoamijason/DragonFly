"""
dragonfly/ui/desktop/views/utils_view.py - System utilities and connectivity view for Desktop.
Manages Wi-Fi networks (nmcli), Bluetooth (bluetoothctl), hardware metrics, and power options.
"""

import threading
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BG_MAIN,
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER
)
from dragonfly.core.hardware import get_wifi_interfaces


class UtilsView(BaseView):
    """
    View for system administration tools and wireless peripherals.
    """

    def __init__(self, app):
        super().__init__(app)
        self.var_iface_wifi = ctk.StringVar(value="")
        self.var_iface_bt = ctk.StringVar(value="")

    def render(self):
        """Main utilities menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="SYSTEM UTILITIES", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(10, 15))

        # Wi-Fi section
        wifi_frame = ctk.CTkFrame(self.main_frame, fg_color=COLOR_BG_MAIN, border_width=1, border_color="#333")
        wifi_frame.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(wifi_frame, text="WI-FI CONNECTIVITY (NMCLI)", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#ff4d4d").pack(pady=5)

        ctk.CTkButton(
            wifi_frame, text="Select Interface & Connect to Network",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, height=40,
            command=self._wifi_select_interface
        ).pack(fill="x", padx=40, pady=5)

        ctk.CTkButton(
            wifi_frame, text="View Current Wi-Fi Status",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, height=40,
            command=self._wifi_status
        ).pack(fill="x", padx=40, pady=5)

        # Bluetooth section
        bt_frame = ctk.CTkFrame(self.main_frame, fg_color=COLOR_BG_MAIN, border_width=1, border_color="#333")
        bt_frame.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(bt_frame, text="BLUETOOTH CONNECTIVITY", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#ff4d4d").pack(pady=5)

        ctk.CTkButton(
            bt_frame, text="Scan & Connect Bluetooth Device",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, height=40,
            command=self._bt_scan
        ).pack(fill="x", padx=40, pady=5)

        ctk.CTkButton(
            bt_frame, text="View Bluetooth Status",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, height=40,
            command=self._bt_status
        ).pack(fill="x", padx=40, pady=5)

        # System monitoring section
        ctk.CTkLabel(self.main_frame, text="SYSTEM MONITORING",
                     font=ctk.CTkFont(size=16, weight="bold"), text_color="#ff4d4d").pack(pady=(10, 5))

        btn_grid = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btn_grid.pack(fill="x", padx=15, pady=5)
        btn_grid.grid_columnconfigure((0, 1), weight=1)

        metrics = [
            ("Storage Usage", "storage"),
            ("RAM Usage", "memory"),
            ("Top CPU Processes", "cpu"),
            ("Active Connections", "connections")
        ]
        for i, (label, m_key) in enumerate(metrics):
            row = i // 2
            col = i % 2
            ctk.CTkButton(
                btn_grid, text=label, fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER,
                command=lambda k=m_key: self.services.system.get_system_metrics(k, on_output=self.write_console)
            ).grid(row=row, column=col, padx=5, pady=5, sticky="ew")

        # Power and exit buttons
        ctk.CTkButton(self.main_frame, text="REBOOT SYSTEM", fg_color=COLOR_BTN_DANGER,
                      hover_color=COLOR_BTN_DANGER_HOVER, width=220, command=self.services.system.reboot).pack(pady=10)
        ctk.CTkButton(self.main_frame, text="SHUT DOWN SYSTEM", fg_color=COLOR_BTN_DANGER,
                      hover_color=COLOR_BTN_DANGER_HOVER, width=220, command=self.services.system.power_off).pack(pady=5)
        ctk.CTkButton(self.main_frame, text="CLOSE INTERFACE (EXIT)", fg_color=COLOR_BTN_GRAY,
                      hover_color=COLOR_BTN_GRAY_HOVER, width=220, command=self.app.destroy).pack(pady=15)

        self.show_console()

    # -------------------------------------------------------------
    # SUBFLOW: WI-FI CLIENT
    # -------------------------------------------------------------
    def _wifi_select_interface(self):
        interfaces = get_wifi_interfaces()
        if not interfaces:
            self.write_console("[!] No Wi-Fi interfaces available.")
            return

        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SELECT WI-FI INTERFACE", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        if not self.var_iface_wifi.get() or self.var_iface_wifi.get() not in interfaces:
            self.var_iface_wifi.set(interfaces[0])

        ctk.CTkOptionMenu(self.main_frame, variable=self.var_iface_wifi, values=interfaces, fg_color=COLOR_BTN_RED).pack(pady=10)

        ctk.CTkButton(
            self.main_frame, text="Scan Networks", fg_color=COLOR_BTN_RED,
            command=self._wifi_scan_networks
        ).pack(pady=10)
        self.show_console()

    def _wifi_scan_networks(self):
        iface = self.var_iface_wifi.get()
        self.clear_frame()
        self.add_back_button(self._wifi_select_interface)
        ctk.CTkLabel(self.main_frame, text=f"SCANNING NETWORKS WITH {iface}...", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=20)
        self.show_console()
        self.write_console(f"[*] Searching for available access points on {iface}...")

        def worker():
            networks = self.services.system.scan_wifi_networks(iface)
            self.run_on_ui(lambda: self._wifi_show_networks(networks))

        threading.Thread(target=worker, daemon=True).start()

    def _wifi_show_networks(self, networks):
        iface = self.var_iface_wifi.get()
        self.clear_frame()
        self.add_back_button(self._wifi_select_interface)
        ctk.CTkLabel(self.main_frame, text=f"NETWORKS FOUND ({iface})", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for net in networks:
            text = f"📶 {net['ssid']} | Sec: {net['security']} | Signal: {net['signal']}"
            ctk.CTkButton(
                frame,
                text=text,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda s=net['ssid'], sec=net['security']: self._wifi_connect_prompt(iface, s, sec)
            ).pack(fill="x", pady=3)

        self.show_console()

    def _wifi_connect_prompt(self, iface: str, ssid: str, security: str):
        password = None
        if "WPA" in security or "WEP" in security:
            dialog = ctk.CTkInputDialog(text=f"Enter password for '{ssid}':", title="Connect Wi-Fi")
            password = dialog.get_input()
            if password is None:
                return

        self.write_console(f"[*] Connecting to '{ssid}' on {iface}...")
        self.services.system.connect_wifi(iface, ssid, password, on_output=self.write_console)

    def _wifi_status(self):
        self.services.executor.run_async("sudo nmcli dev wifi list", on_output=self.write_console)

    # -------------------------------------------------------------
    # SUBFLOW: BLUETOOTH
    # -------------------------------------------------------------
    def _bt_scan(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SCANNING BLUETOOTH DEVICES (10s)...", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=20)
        self.show_console()
        self.write_console("[*] Scanning nearby devices...")

        def worker():
            devices = self.services.system.scan_bluetooth(duration=10)
            self.run_on_ui(lambda: self._bt_show_devices(devices))

        threading.Thread(target=worker, daemon=True).start()

    def _bt_show_devices(self, devices):
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="BLUETOOTH DEVICES FOUND", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        if not devices:
            ctk.CTkLabel(self.main_frame, text="No nearby devices found.", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for mac, name in devices:
            ctk.CTkButton(
                frame,
                text=f"🔵 {name} ({mac})",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda m=mac: self.services.system.pair_and_connect_bluetooth(m, on_output=self.write_console)
            ).pack(fill="x", pady=3)

        self.show_console()

    def _bt_status(self):
        adapters = self.services.system.get_bluetooth_adapters()
        if not adapters:
            self.write_console("[!] No Bluetooth adapters detected.")
            return
        for adp in adapters:
            self.services.executor.run_async(f"hciconfig {adp} -a && bluetoothctl -- show {adp}", on_output=self.write_console)
