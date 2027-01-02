"""
dragonfly/ui/raspi/views/utils_view.py - Monolith Deck OS Utilities & USB OTG view.

Upgrades:
- Standardized Menu + Sub-flows (Wi-Fi client, Bluetooth, USB OTG hot-swap, Telemetry, Power).
- Zero emoji tofu (legacy Wi-Fi/BT emojis replaced by clean signal bars, BT icon & semantic badges).
- Telemetry outputs open in a full-viewport DataViewerScreen instead of a 4-line box.
- TaskCoordinator locks across Wi-Fi scan/connect, BT scan/pair, USB OTG hot-swap (atomic Back lock),
  and Power Controls.
- Shared Tier-2 ArmedButton (5 s) for USB Host Mode, Reboot, Power Off, and Close Interface.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.core import usb_gadget
from dragonfly.core.hardware import get_wifi_interfaces
from dragonfly.ui.raspi.task_coordinator import (
    RES_BT,
    RES_NET_MGMT,
    RES_POWER,
    RES_USB_OTG,
)
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import (
    ArmedButton,
    EmptyState,
    FullKeyboard,
    InfoCard,
    NavRow,
    SegmentedToggle,
    TouchButton,
)

TASK_ID_WIFI_CLIENT = "utils_wifi_client"
TASK_ID_BT = "utils_bluetooth"
TASK_ID_USB_OTG = "utils_usb_otg"


class UtilsView(BaseView):
    """System administration utilities, connectivity managers, telemetry, and USB OTG profiles."""

    def __init__(self, app):
        super().__init__(app)
        self.wifi_iface_var = tk.StringVar(value="")
        self._usb_last_message = ""
        self._icon_refs = []

    def render(self):
        """Main OS Utilities menu."""
        shell, _token = self.mount_shell(
            title="OS UTILITIES",
            on_back=lambda: self.app.views["home"].render(1),
            scrollable=True,
        )

        # Connectivity & Hardware
        self._section_label(shell.content, "CONNECTIVITY & HARDWARE")
        NavRow(
            shell.content,
            text="Wi-Fi Manager",
            subtitle="Scan & connect via nmcli",
            badge="NET",
            stripe=COLOR_ACCENT_STEEL,
            height=38,
            command=self._flow_wifi_select,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Bluetooth Manager",
            subtitle="Scan, pair & connect",
            badge="BT",
            stripe=COLOR_ACCENT_STEEL,
            height=38,
            command=self._flow_bt_scan,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="USB OTG Profiles",
            subtitle="Live gadget hot-swap / Host",
            badge="OTG",
            stripe=COLOR_ACCENT_AMBER,
            height=38,
            command=self._flow_usb_profiles,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Telemetry
        self._section_label(shell.content, "SYSTEM TELEMETRY")
        metrics = [
            ("Storage Usage", "df -h", "storage"),
            ("RAM Memory Usage", "free -h", "memory"),
            ("Top CPU Processes", "ps top", "cpu"),
            ("Network Connections", "ss -tulnp", "connections"),
        ]
        for label, badge, key in metrics:
            NavRow(
                shell.content,
                text=label,
                badge=badge,
                height=ROW_H_COMPACT,
                command=lambda k=key, t=label: self._show_metric(k, t),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Power controls (Tier-2 ArmedButton 5s)
        self._section_label(shell.content, "POWER CONTROL (2-STEP)")
        ArmedButton(
            shell.content,
            text="REBOOT SYSTEM",
            confirm_text="CONFIRM REBOOT",
            command=self.services.system.reboot,
            variant="offensive",
            timeout_s=5,
            badge="PWR",
            height=38,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        ArmedButton(
            shell.content,
            text="POWER OFF SYSTEM",
            confirm_text="CONFIRM POWER OFF",
            command=self.services.system.power_off,
            variant="crimson",
            timeout_s=5,
            badge="OFF",
            height=38,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        ArmedButton(
            shell.content,
            text="CLOSE INTERFACE",
            confirm_text="CONFIRM EXIT UI",
            command=self.app.destroy,
            variant="secondary",
            timeout_s=5,
            badge="EXIT",
            height=36,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    @staticmethod
    def _section_label(parent, text: str):
        tk.Label(
            parent,
            text=text,
            bg="#0A0A0C",
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
        ).pack(fill="x", padx=4, pady=(5, 2))

    # ------------------------------------------------------------------
    # TELEMETRY VIEWER (Full-Viewport DataViewerScreen)
    # ------------------------------------------------------------------
    def _show_metric(self, metric_type: str, title: str):
        _shell, viewer, token = self.mount_data_viewer(
            title=title.upper()[:18],
            content=f"[*] Querying {metric_type}...",
            on_back=self.render,
            right_pill="REFRESH",
            on_right_pill=lambda: self._show_metric(metric_type, title),
        )
        lines: list[str] = []

        def _on_out(line: str):
            self.write_console(line)
            lines.append(line)

        def _on_done(_rc):
            self.run_on_ui(lambda: viewer.set_lines(lines), token=token)

        self.services.system.get_system_metrics(metric_type, on_output=_on_out, on_finish=_on_done)

    # ------------------------------------------------------------------
    # SUBFLOW: WI-FI CLIENT (NMCLI + FULLKEYBOARD)
    # ------------------------------------------------------------------
    def _flow_wifi_select(self):
        interfaces = get_wifi_interfaces() or []
        if not interfaces:
            self.mount_message_screen(
                title="WI-FI MANAGER",
                heading="No Wi-Fi interfaces found",
                body="No wireless adapters are available for nmcli client mode.",
                on_back=self.render,
                stripe=COLOR_ACCENT_AMBER,
            )
            return

        if not self.wifi_iface_var.get() or self.wifi_iface_var.get() not in interfaces:
            self.wifi_iface_var.set(interfaces[0])

        shell, _token = self.mount_shell(
            title="WI-FI CLIENT",
            on_back=self.render,
            scrollable=True,
            check_resources={RES_NET_MGMT},
        )
        blocked = self.tasks.check_conflict({RES_NET_MGMT}) is not None

        card = InfoCard(shell.content, title="SELECT WI-FI INTERFACE", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(4, 6))

        seg = SegmentedToggle(
            card.body,
            options=[(i[:10], i) for i in interfaces[:4]],
            selected_value=self.wifi_iface_var.get(),
            on_change=lambda v: self.wifi_iface_var.set(v),
            height=30,
            accent=COLOR_ACCENT_STEEL,
        )
        seg.pack(fill="x")

        TouchButton(
            shell.content,
            text="SCAN AVAILABLE NETWORKS",
            command=self._flow_wifi_scan,
            variant="primary",
            height=38,
            disabled=blocked,
        ).pack(fill="x", padx=2, pady=(4, 0))

    def _flow_wifi_scan(self):
        iface = self.wifi_iface_var.get()
        acq = self.tasks.acquire(
            task_id=TASK_ID_WIFI_CLIENT,
            label=f"Wi-Fi Scan ({iface})",
            short_label="NMCLI",
            module_key="utils",
            resources={RES_NET_MGMT},
            open_fn=self._flow_wifi_select,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self._flow_wifi_select()
            return

        shell, token = self.mount_shell(
            title="SCANNING WI-FI",
            on_back=self._flow_wifi_select,
            back_locked=True,
            scrollable=False,
        )
        card = InfoCard(shell.content, title="NMCLI RESCAN", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=6, pady=12)
        tk.Label(
            card.body,
            text=f"Scanning nearby networks on {iface}...",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")

        def _worker():
            try:
                networks = self.services.system.scan_wifi_networks(iface)
            finally:
                self.tasks.release(TASK_ID_WIFI_CLIENT)
            self.run_on_ui(lambda: self._flow_wifi_show_networks(networks), token=token)

        threading.Thread(target=_worker, daemon=True).start()

    def _flow_wifi_show_networks(self, networks):
        iface = self.wifi_iface_var.get()
        shell, _token = self.mount_shell(
            title=f"WI-FI ({len(networks)})",
            on_back=self._flow_wifi_select,
            right_pill="RESCAN",
            on_right_pill=self._flow_wifi_scan,
            scrollable=True,
            max_items=60,
        )
        if not networks:
            EmptyState(
                shell.content,
                title="No Wi-Fi networks detected",
                detail=f"Interface {iface} returned 0 APs.",
                action_text="RESCAN",
                action_cmd=self._flow_wifi_scan,
            ).pack(fill="x")
            return

        self._icon_refs = []
        for net in networks:
            ssid = str(net.get("ssid") or "<Hidden>")
            sec = str(net.get("security") or "Open")
            sig_raw = str(net.get("signal") or "").strip()
            try:
                sig_pct = int(sig_raw)
                bars = 4 if sig_pct >= 75 else (3 if sig_pct >= 50 else (2 if sig_pct >= 25 else 1))
            except ValueError:
                bars = 2
            icon = self.icons.get(f"sig_{bars}", size=18, fg=COLOR_TEXT_PRIMARY, accent=COLOR_ACCENT_EMERALD if bars >= 3 else COLOR_ACCENT_AMBER, bg=COLOR_BG_CARD)
            if icon is not None:
                self._icon_refs.append(icon)
            sec_short = "OPEN" if sec.lower() in ("open", "--", "") else sec[:8].upper()
            sub = f"{sec}  |  Signal: {sig_raw}%" if sig_raw else sec
            NavRow(
                shell.content,
                text=ssid[:20],
                subtitle=sub,
                badge=sec_short,
                icon=icon,
                stripe=COLOR_ACCENT_EMERALD if sec_short == "OPEN" else COLOR_ACCENT_STEEL,
                height=38,
                command=lambda s=ssid, sc=sec: self._flow_wifi_connect_prompt(iface, s, sc),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _flow_wifi_connect_prompt(self, iface: str, ssid: str, security: str):
        password = None
        if "WPA" in security.upper() or "WEP" in security.upper():
            pass_var = tk.StringVar()
            keyboard = FullKeyboard(self.app, pass_var, title=f"Pass: {ssid[:10]}")
            self.app.wait_window(keyboard)
            entered = pass_var.get()
            if entered == "CANCELLED" or not entered:
                return
            password = entered

        acq = self.tasks.acquire(
            task_id=TASK_ID_WIFI_CLIENT,
            label=f"Connect {ssid[:12]}",
            short_label="NMCLI",
            module_key="utils",
            resources={RES_NET_MGMT},
            open_fn=self._flow_wifi_select,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            return

        _shell, stop_btn, _console, token = self.mount_live_run(
            title="CONNECTING",
            task_id=TASK_ID_WIFI_CLIENT,
            summary_title=f"SSID: {ssid}",
            summary_detail=f"Interface: {iface}  |  Applying via NetworkManager",
            stop_label="CONNECTING...",
            on_stop=None,
            on_hide=self._flow_wifi_select,
            stripe=COLOR_ACCENT_STEEL,
            back_locked=True,
        )
        self.write_console(f"[*] Connecting to '{ssid}' on {iface}...")

        def _on_done(_rc):
            self.tasks.release(TASK_ID_WIFI_CLIENT)
            self.app.refresh_hud_now()

            def _unlock():
                if stop_btn.winfo_exists():
                    stop_btn.set_text("DONE - RETURN")
                    stop_btn.set_variant("emerald")
                    stop_btn.set_disabled(False)
                    stop_btn._command = self._flow_wifi_select
                if self.app.active_shell and self.app.active_shell.winfo_exists():
                    self.app.active_shell.topbar.set_back_locked(False)

            self.run_on_ui(_unlock, token=token)

        self.services.system.connect_wifi(
            iface, ssid, password, on_output=self.write_console, on_finish=_on_done
        )

    # ------------------------------------------------------------------
    # SUBFLOW: BLUETOOTH MANAGER
    # ------------------------------------------------------------------
    def _flow_bt_scan(self):
        acq = self.tasks.acquire(
            task_id=TASK_ID_BT,
            label="Bluetooth Scan",
            short_label="BT SCAN",
            module_key="utils",
            resources={RES_BT},
            open_fn=self.render,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self.render()
            return

        shell, token = self.mount_shell(
            title="BT SCAN (10s)",
            on_back=self.render,
            back_locked=True,
            scrollable=False,
        )
        card = InfoCard(shell.content, title="BLUETOOTH DISCOVERY", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=6, pady=12)
        tk.Label(
            card.body,
            text="Scanning nearby Bluetooth devices (10s)...",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
            wraplength=274,
        ).pack(fill="x")

        def _worker():
            try:
                devs = self.services.system.scan_bluetooth(duration=10)
            finally:
                self.tasks.release(TASK_ID_BT)
            self.run_on_ui(lambda: self._flow_bt_show(devs), token=token)

        threading.Thread(target=_worker, daemon=True).start()

    def _flow_bt_show(self, devs):
        shell, _token = self.mount_shell(
            title=f"BLUETOOTH ({len(devs)})",
            on_back=self.render,
            right_pill="RESCAN",
            on_right_pill=self._flow_bt_scan,
            scrollable=True,
        )
        if not devs:
            EmptyState(
                shell.content,
                title="No Bluetooth devices found",
                detail="Ensure target device is in pairing/discoverable mode.",
                action_text="SCAN AGAIN",
                action_cmd=self._flow_bt_scan,
            ).pack(fill="x")
            return

        self._icon_refs = []
        bt_icon = self.icons.get("bt", size=18, fg=COLOR_TEXT_PRIMARY, accent=COLOR_ACCENT_STEEL, bg=COLOR_BG_CARD)
        if bt_icon is not None:
            self._icon_refs.append(bt_icon)

        for mac, name in devs:
            NavRow(
                shell.content,
                text=(name or mac)[:20],
                subtitle=mac,
                badge="PAIR",
                icon=bt_icon,
                stripe=COLOR_ACCENT_STEEL,
                height=38,
                command=lambda m=mac, n=name: self._flow_bt_connect(m, n),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _flow_bt_connect(self, mac: str, name: str):
        acq = self.tasks.acquire(
            task_id=TASK_ID_BT,
            label=f"BT Pair ({mac[-8:]})",
            short_label="BT PAIR",
            module_key="utils",
            resources={RES_BT},
            open_fn=self.render,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            return

        _shell, stop_btn, _console, token = self.mount_live_run(
            title="BT PAIRING",
            task_id=TASK_ID_BT,
            summary_title=name or mac,
            summary_detail=f"MAC: {mac}",
            stop_label="PAIRING...",
            on_stop=None,
            on_hide=self.render,
            stripe=COLOR_ACCENT_STEEL,
            back_locked=True,
        )

        def _worker():
            try:
                res = self.services.system.pair_and_connect_bluetooth(mac, on_output=self.write_console)
                self.write_console(f"[*] Result: {res}")
            finally:
                self.tasks.release(TASK_ID_BT)

                def _done():
                    if stop_btn.winfo_exists():
                        stop_btn.set_text("DONE - RETURN")
                        stop_btn.set_variant("emerald")
                        stop_btn.set_disabled(False)
                        stop_btn._command = self.render
                    if self.app.active_shell and self.app.active_shell.winfo_exists():
                        self.app.active_shell.topbar.set_back_locked(False)

                self.run_on_ui(_done, token=token)

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # SUBFLOW: USB OTG PROFILES (LIVE HOT-SWAP + HOST MODE)
    # ------------------------------------------------------------------
    def _flow_usb_profiles(self):
        busy = self.tasks.is_running(TASK_ID_USB_OTG)
        conflict = self.tasks.check_conflict({RES_USB_OTG}, ignore_task_id=TASK_ID_USB_OTG)
        locked = busy or (conflict is not None)

        status = {}
        try:
            status = self.services.system.get_usb_gadget_status() or {}
        except Exception:
            pass
        active = status.get("profile") or "none"
        mode = "PERIPHERAL" if status.get("peripheral") else "HOST"

        shell, _token = self.mount_shell(
            title="USB OTG PROFILES",
            on_back=self.render,
            back_locked=busy,
            right_pill=mode[:6],
            right_pill_bg=COLOR_ACCENT_EMERALD_D if mode == "PERIPHERAL" else COLOR_BG_ELEVATED,
            right_pill_fg=COLOR_ACCENT_EMERALD if mode == "PERIPHERAL" else COLOR_TEXT_PRIMARY,
            scrollable=True,
            check_resources={RES_USB_OTG},
            ignore_task_id=TASK_ID_USB_OTG,
        )

        card = InfoCard(shell.content, title="OTG CONTROLLER", stripe=COLOR_ACCENT_AMBER)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text=f"Active: {active.upper()}  |  Mode: {mode}",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        note = self._usb_last_message or "Gadget profiles apply live. Host Mode powers off Pi."
        self._usb_last_message = ""
        tk.Label(
            card.body,
            text=note,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x", pady=(2, 0))

        for key in usb_gadget.PROFILE_ORDER:
            label = usb_gadget.PROFILE_LABELS.get(key, key)
            is_active = key == active and mode == "PERIPHERAL"
            NavRow(
                shell.content,
                text=label,
                badge="ACTIVE" if is_active else ("BUSY" if busy else "LIVE"),
                badge_bg=COLOR_ACCENT_EMERALD if is_active else None,
                badge_fg="#0A0A0C" if is_active else None,
                stripe=COLOR_ACCENT_EMERALD if is_active else COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                disabled=locked,
                command=lambda k=key: self._apply_usb_profile(k),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        ArmedButton(
            shell.content,
            text="HOST MODE (Wi-Fi / Hub)",
            confirm_text="CONFIRM HOST POWEROFF",
            command=lambda: self._apply_usb_profile("host"),
            variant="offensive",
            timeout_s=5,
            badge="REBOOT",
            height=40,
            disabled=locked,
        ).pack(fill="x", padx=2, pady=(4, 4))

    def _apply_usb_profile(self, mode: str):
        acq = self.tasks.acquire(
            task_id=TASK_ID_USB_OTG,
            label=f"USB OTG -> {mode}",
            short_label="USB OTG",
            module_key="utils",
            resources={RES_USB_OTG},
            open_fn=self._flow_usb_profiles,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self._flow_usb_profiles()
            return

        self._usb_last_message = f"Applying USB profile '{mode}'..."
        self.write_console(f"[*] Applying USB profile: {mode}...")
        self._flow_usb_profiles()

        def _worker():
            try:
                result = self.services.system.configure_usb_gadget_profile(
                    mode, on_output=self.write_console
                )
            finally:
                self.tasks.release(TASK_ID_USB_OTG)
            self.run_on_ui(lambda: self._after_usb_profile(mode, result))

        threading.Thread(target=_worker, daemon=True).start()

    def _after_usb_profile(self, mode: str, result: dict):
        result = result or {}
        messages = []

        if result.get("mode") == "reboot":
            if mode == "host":
                messages.append("[!] Host mode ready. Powering off in 5s to reconnect USB peripherals...")
            else:
                messages.append("[!] Peripheral mode scheduled. Powering off in 5s; future switches will be live.")
        elif result.get("ok"):
            messages.append(result.get("message", "[+] Profile applied live."))
            if mode != "host":
                status = self.services.system.get_usb_gadget_status()
                if status.get("hidg"):
                    messages.append("[+] /dev/hidg0 available (Rubber Ducky ready).")
                if status.get("net_ifaces"):
                    messages.append(f"[+] Gadget net: {', '.join(status['net_ifaces'])}.")
        else:
            messages.append(result.get("message", "[!] Could not apply profile."))

        self._usb_last_message = messages[0] if messages else ""
        for msg in messages:
            self.write_console(msg)

        self.app.refresh_hud_now()
        self._flow_usb_profiles()

        if result.get("mode") == "reboot":
            self.app.after(5000, self.services.system.power_off)
