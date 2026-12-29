"""
dragonfly/ui/raspi/views/utils_view.py - OS utilities and USB profile switching view for Raspberry Pi.
Controls nmcli via FullKeyboard, Bluetooth, telemetry, and OTG port reconfiguration in config.txt.
"""

import threading
import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame, FullKeyboard
from dragonfly.core.hardware import get_wifi_interfaces
from dragonfly.core import usb_gadget


class UtilsView(BaseView):
    """
    System administration utilities and USB hardware profile switching view.
    """

    def __init__(self, app):
        super().__init__(app)
        self.wifi_iface_var = tk.StringVar(value="")
        self._usb_last_message = ""

    def render(self):
        """Main OS utilities menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="SYSTEM UTILITIES", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        # Category buttons
        scroll.add_button("Wi-Fi Manager (Connect)", self._flow_wifi_select, style='Red.TButton', width=28)
        scroll.add_button("Bluetooth Manager", self._flow_bt_scan, style='Red.TButton', width=28)
        scroll.add_button("Switch USB OTG Profile", self._flow_usb_profiles, style='Danger.TButton', width=28)

        # Telemetry
        scroll.add_button("Storage Usage", lambda: self.services.system.get_system_metrics("storage", on_output=self.write_console), style='Gray.TButton', width=28)
        scroll.add_button("RAM Memory Usage", lambda: self.services.system.get_system_metrics("memory", on_output=self.write_console), style='Gray.TButton', width=28)
        scroll.add_button("Top CPU Processes", lambda: self.services.system.get_system_metrics("cpu", on_output=self.write_console), style='Gray.TButton', width=28)
        scroll.add_button("Active Network Connections", lambda: self.services.system.get_system_metrics("connections", on_output=self.write_console), style='Gray.TButton', width=28)

        # Power Control (double tap: prevents accidental reboots/shutdowns from stray touches)
        self._danger_button(scroll, "REBOOT SYSTEM", self.services.system.reboot, "CONFIRM REBOOT")
        self._danger_button(scroll, "POWER OFF SYSTEM", self.services.system.power_off, "CONFIRM POWER OFF")
        self._danger_button(scroll, "Close Interface", self.app.destroy, "CONFIRM CLOSE", style='Gray.TButton')

        self.show_console(parent=scroll.scrollable_frame)

    # -------------------------------------------------------------
    # DESTRUCTIVE ACTIONS: DOUBLE-TAP CONFIRMATION (TOUCH)
    # -------------------------------------------------------------
    def _danger_button(self, scroll, text, action, confirm_text, style='Danger.TButton', seconds=8):
        """
        Double-tap button: the first tap arms the action and shows 'confirm_text';
        the second tap executes it. If unconfirmed within 'seconds', it resets.
        Prevents rebooting/shutting down the Pi from an accidental touchscreen brush.
        """
        button = scroll.add_button(text, None, style=style, width=28)
        if button is None:
            return None

        state = {"armed": False, "timer": None}

        def _restore():
            state["armed"] = False
            if button.winfo_exists():
                button.configure(text=text)

        def _on_press():
            if state["armed"]:
                if state["timer"] is not None:
                    try:
                        button.after_cancel(state["timer"])
                    except Exception:
                        pass
                    state["timer"] = None
                state["armed"] = False
                button.configure(text=text)
                action()
                return
            state["armed"] = True
            button.configure(text=confirm_text)
            state["timer"] = button.after(int(seconds * 1000), _restore)

        button.configure(command=_on_press)
        return button

    # -------------------------------------------------------------
    # SUBFLOW: WI-FI CLIENT WITH VIRTUAL KEYBOARD
    # -------------------------------------------------------------
    def _flow_wifi_select(self):
        interfaces = get_wifi_interfaces()
        if not interfaces:
            self.write_console("[!] No Wi-Fi interfaces found.")
            return

        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="WI-FI INTERFACE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        if not self.wifi_iface_var.get() or self.wifi_iface_var.get() not in interfaces:
            self.wifi_iface_var.set(interfaces[0])

        sel_f = ttk.Frame(scroll.scrollable_frame, style='Dark.TFrame')
        sel_f.pack(pady=3)
        ttk.Label(sel_f, text="Iface: ", style='Dark.TLabel').pack(side='left')
        ttk.OptionMenu(sel_f, self.wifi_iface_var, self.wifi_iface_var.get(), *interfaces, style='Dark.TMenubutton').pack(side='left')

        scroll.add_button("Scan Available Networks", self._flow_wifi_scan, style='Red.TButton', width=28)
        self.show_console(parent=scroll.scrollable_frame)

    def _flow_wifi_scan(self):
        iface = self.wifi_iface_var.get()
        self.clear_frame()
        self.add_back_button(self._flow_wifi_select)
        ttk.Label(self.main_frame, text="SCANNING WI-FI...", style='Title.TLabel').pack(pady=2)
        self.show_console()

        def worker():
            networks = self.services.system.scan_wifi_networks(iface)
            self.run_on_ui(lambda: self._flow_wifi_show_networks(networks))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_wifi_show_networks(self, networks):
        iface = self.wifi_iface_var.get()
        self.clear_frame()
        self.add_back_button(self._flow_wifi_select)
        ttk.Label(self.main_frame, text="DETECTED NETWORKS", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        for net in networks:
            label = f"📶 {net['ssid'][:16]}"
            scroll.add_button(
                text=label,
                command=lambda s=net['ssid'], sec=net['security']: self._flow_wifi_connect_prompt(iface, s, sec),
                style='Red.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_wifi_connect_prompt(self, iface: str, ssid: str, security: str):
        password = None
        if "WPA" in security or "WEP" in security:
            pass_var = tk.StringVar()
            keyboard = FullKeyboard(self.app, pass_var, title=f"Pass: {ssid[:10]}")
            self.app.wait_window(keyboard)
            entered = pass_var.get()
            if entered == "CANCELLED" or not entered:
                return
            password = entered

        self.write_console(f"[*] Connecting to '{ssid}'...")
        self.services.system.connect_wifi(iface, ssid, password, on_output=self.write_console)

    # -------------------------------------------------------------
    # SUBFLOW: BLUETOOTH
    # -------------------------------------------------------------
    def _flow_bt_scan(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="SCANNING BT (10s)", style='Title.TLabel').pack(pady=2)
        self.show_console()

        def worker():
            devs = self.services.system.scan_bluetooth(duration=10)
            self.run_on_ui(lambda: self._flow_bt_show(devs))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_bt_show(self, devs):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="BLUETOOTH DEVICES", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        if not devs:
            ttk.Label(scroll.scrollable_frame, text="No nearby devices.", style='Gray.TLabel').pack()
        else:
            for mac, name in devs:
                scroll.add_button(
                    text=f"🔵 {name[:14]}",
                    command=lambda m=mac: self.services.system.pair_and_connect_bluetooth(m, on_output=self.write_console),
                    style='Red.TButton',
                    width=28
                )

        self.show_console(parent=scroll.scrollable_frame)

    # -------------------------------------------------------------
    # SUBFLOW: USB OTG PROFILES (RASPBERRY PI ZERO)
    # -------------------------------------------------------------
    def _flow_usb_profiles(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="USB OTG PROFILES", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        status = self.services.system.get_usb_gadget_status()
        active = status.get("profile") or "none"
        mode = "peripheral" if status.get("peripheral") else "host"
        ttk.Label(
            scroll.scrollable_frame,
            text=f"Active: {active}  |  OTG: {mode}",
            style='Gray.TLabel'
        ).pack(pady=1)
        ttk.Label(
            scroll.scrollable_frame,
            text="Gadget profiles: live (no reboot).\n'Host Mode' powers off Pi (turn back on).",
            style='Gray.TLabel'
        ).pack(pady=1)

        if self._usb_last_message:
            ttk.Label(
                scroll.scrollable_frame,
                text=self._usb_last_message,
                style='Gray.TLabel',
                wraplength=290,
                justify='left'
            ).pack(pady=1, padx=4)
            self._usb_last_message = ""

        for key in usb_gadget.PROFILE_ORDER:
            label = usb_gadget.PROFILE_LABELS.get(key, key)
            marker = "● " if key == active else ""
            scroll.add_button(
                text=f"{marker}{label}",
                command=lambda k=key: self._apply_usb_profile(k),
                style='Red.TButton',
                width=28
            )

        self._danger_button(
            scroll,
            "Host Mode (Wi-Fi Dongle/Hub)",
            lambda: self._apply_usb_profile("host"),
            "CONFIRM HOST MODE"
        )

        self.show_console(parent=scroll.scrollable_frame)

    def _apply_usb_profile(self, mode: str):
        self.write_console(f"[*] Applying USB profile: {mode}...")

        def worker():
            result = self.services.system.configure_usb_gadget_profile(mode, on_output=self.write_console)
            self.run_on_ui(lambda: self._after_usb_profile(mode, result))

        threading.Thread(target=worker, daemon=True).start()

    def _after_usb_profile(self, mode: str, result: dict):
        result = result or {}
        messages = []

        if result.get("mode") == "reboot":
            if mode == "host":
                messages.append("[!] Host mode ready. Shutting down in 5 seconds to reconnect USB peripherals...")
            else:
                messages.append("[!] First gadget mode setup: shutting down in 5 seconds. Power on the Pi and the profile will be active (future switches will be live).")
        elif result.get("ok"):
            messages.append(result.get("message", "[+] Profile applied live."))
            if mode != "host":
                status = self.services.system.get_usb_gadget_status()
                if status.get("hidg"):
                    messages.append("[+] /dev/hidg0 available (Rubber Ducky ready).")
                if status.get("net_ifaces"):
                    messages.append(f"[+] Gadget network interface: {', '.join(status['net_ifaces'])}.")
        else:
            messages.append(result.get("message", "[!] Could not apply profile."))

        # Also display the latest message at the top (the console may be scrolled off-screen).
        self._usb_last_message = messages[0] if messages else ""

        # Re-render to refresh the active profile, then write to the console.
        self._flow_usb_profiles()
        for msg in messages:
            self.write_console(msg)

        # Host <-> peripheral requires a reboot: power off so the change takes effect.
        if result.get("mode") == "reboot":
            self.app.after(5000, self.services.system.power_off)
