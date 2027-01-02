"""
dragonfly/ui/raspi/views/gadgets_view.py - Monolith Deck NRF24 (ESP32) & Sub-1GHz view.

Upgrades:
- Non-blocking async detection & serial ping gated by nav_token (no stale redraws).
- Single-flight TaskCoordinator lock (`RES_SERIAL_USB`) preventing overlapping serial
  reconnects/commands and USB OTG profile collisions.
- Tier-2 ArmedButton (5s) for starting 2.4 GHz RF sweep jamming.
- Theme-compliant status cards (zero raw hex `#00ff00` / `#ff4d4d`).
- Preserves `render_sub1ghz()` for CC1101 hardware parity.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.ui.raspi.task_coordinator import RES_SERIAL_USB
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
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ArmedButton, InfoCard, NavRow, TouchButton

TASK_ID_JAMMER_IO = "jammer_serial_io"
TASK_ID_JAMMER_TX = "jammer_rf_tx"


class GadgetsView(BaseView):
    """Control view for external Blue-Fly ESP32 (NRF24) and Sub-1GHz (CC1101) gadgets."""

    def __init__(self, app):
        super().__init__(app)
        self._connected = False
        self._port = None
        self._last_msg = ""

    def render(self):
        """Detects/pings the ESP32 gadget off the UI thread and builds the control screen."""
        shell, token = self.mount_shell(
            title="NRF24 JAMMER",
            on_back=lambda: self.app.views["home"].render(1),
            right_pill="SYNC",
            scrollable=False,
            check_resources={RES_SERIAL_USB},
            ignore_task_id=TASK_ID_JAMMER_TX,
        )

        card = InfoCard(shell.content, title="HARDWARE LINK", stripe=COLOR_ACCENT_AMBER)
        card.pack(fill="x", padx=6, pady=12)
        tk.Label(
            card.body,
            text="Probing USB serial gadget...",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text="Validating ESP32 firmware handshake.",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        def _async_check():
            connected = self.services.jammer.is_connected()
            if connected:
                connected = self.services.jammer.ping()
            if not connected:
                g = self.services.jammer.get_gadget(force_reconnect=True)
                connected = g.is_available() if g else False
            port = self.services.jammer.get_port()
            hint = "" if connected else (self.services.jammer.get_usb_mode_hint() or "")
            self._connected = connected
            self._port = port
            if hint:
                self._last_msg = hint
            self.run_on_ui(lambda: self._build_interface(connected, port), token=token)

        threading.Thread(target=_async_check, daemon=True).start()

    def _build_interface(self, connected: bool, port: str | None = None):
        busy_io = self.tasks.is_running(TASK_ID_JAMMER_IO)
        tx_active = self.tasks.is_running(TASK_ID_JAMMER_TX)
        conflict = self.tasks.check_conflict({RES_SERIAL_USB}, ignore_task_id=TASK_ID_JAMMER_TX)
        locked = busy_io or (conflict is not None and not tx_active)

        pill_txt = "TX LIVE" if tx_active else ("LINK OK" if connected else "OFFLINE")
        pill_bg = COLOR_ACCENT_CRIMSON if tx_active else (COLOR_ACCENT_EMERALD_D if connected else COLOR_BG_ELEVATED)
        pill_fg = COLOR_TEXT_ON_ACCENT if tx_active else (COLOR_ACCENT_EMERALD if connected else COLOR_TEXT_SECONDARY)

        shell, _token = self.mount_shell(
            title="NRF24 JAMMER",
            on_back=lambda: self.app.views["home"].render(1),
            back_locked=busy_io,
            right_pill=pill_txt,
            right_pill_bg=pill_bg,
            right_pill_fg=pill_fg,
            scrollable=True,
            check_resources={RES_SERIAL_USB},
            ignore_task_id=TASK_ID_JAMMER_TX,
        )

        # Status card
        stripe = COLOR_ACCENT_CRIMSON if tx_active else (COLOR_ACCENT_EMERALD if connected else COLOR_ACCENT_AMBER)
        card = InfoCard(shell.content, title="ESP32 SERIAL STATUS", stripe=stripe)
        card.pack(fill="x", padx=2, pady=(2, 5))

        status_line = f"Connected ({port})" if (connected and port) else ("Connected" if connected else "Disconnected")
        tk.Label(
            card.body,
            text=status_line,
            bg=COLOR_BG_CARD,
            fg=COLOR_ACCENT_EMERALD if connected else COLOR_ACCENT_CRIMSON,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")

        detail_text = self._last_msg or (
            "RF Sweep active on 2.4 GHz" if tx_active else (
                "Ready for 2.4 GHz sweep control." if connected else "Connect Blue-Fly ESP32 via USB Host port."
            )
        )
        tk.Label(
            card.body,
            text=detail_text,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x", pady=(2, 0))

        if connected:
            if not tx_active:
                ArmedButton(
                    shell.content,
                    text="START 2.4GHZ SWEEP JAM",
                    confirm_text="CONFIRM RF JAMMING",
                    command=self._on_start_jam,
                    variant="offensive",
                    timeout_s=5,
                    badge="RF",
                    height=40,
                    disabled=locked,
                ).pack(fill="x", padx=2, pady=(2, 5))
            else:
                dock = shell.show_dock()
                TouchButton(
                    dock,
                    text="STOP RF JAMMING",
                    command=self._on_stop_jam,
                    variant="amber",
                    height=32,
                    disabled=busy_io,
                ).pack(fill="both", expand=True)

            NavRow(
                shell.content,
                text="Stop Jamming",
                badge="STOP",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                disabled=busy_io,
                command=self._on_stop_jam,
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

            NavRow(
                shell.content,
                text="Query ESP32 Status",
                badge="STAT",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                disabled=busy_io,
                command=self._on_status,
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

            NavRow(
                shell.content,
                text="Reconnect / Reset Link",
                badge="SYNC",
                height=ROW_H_COMPACT,
                disabled=busy_io or tx_active,
                command=self._async_reconnect,
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))
        else:
            TouchButton(
                shell.content,
                text="SEARCH ESP32 DEVICE",
                command=self._async_reconnect,
                variant="primary",
                height=38,
                disabled=locked,
            ).pack(fill="x", padx=2, pady=(4, 4))

    def _run_serial_op(self, label: str, worker_fn, *, allow_during_tx: bool = False):
        if self.tasks.is_running(TASK_ID_JAMMER_IO):
            return
        if not allow_during_tx:
            acq = self.tasks.acquire(
                task_id=TASK_ID_JAMMER_IO,
                label=f"ESP32 {label}",
                short_label="ESP32",
                module_key="gadgets",
                resources={RES_SERIAL_USB},
                open_fn=lambda: self._build_interface(self._connected, self._port),
                cancellable=False,
                atomic=True,
                show_in_topbar=False,
            )
            if not acq.ok:
                self.write_console(f"[!] {acq.message}")
                self._build_interface(self._connected, self._port)
                return
        else:
            self.tasks.acquire(
                task_id=TASK_ID_JAMMER_IO,
                label=f"ESP32 {label}",
                short_label="ESP32",
                module_key="gadgets",
                resources=set(),
                open_fn=lambda: self._build_interface(self._connected, self._port),
                cancellable=False,
                atomic=True,
                show_in_topbar=False,
            )

        self._last_msg = f"{label}..."
        self._build_interface(self._connected, self._port)

        def _worker():
            try:
                worker_fn()
            finally:
                self.tasks.release(TASK_ID_JAMMER_IO)
                self.run_on_ui(lambda: self._build_interface(self._connected, self._port))

        threading.Thread(target=_worker, daemon=True).start()

    def _async_reconnect(self):
        def _do():
            self.write_console("[*] Searching for ESP32 device...")
            g = self.services.jammer.get_gadget(force_reconnect=True)
            connected = g.is_available() if g else False
            port = self.services.jammer.get_port()
            self._connected = connected
            self._port = port
            if not connected:
                hint = self.services.jammer.get_usb_mode_hint()
                self.write_console("[!] Hardware not detected.")
                if hint:
                    self.write_console(hint)
                self._last_msg = hint or "Hardware not detected."
            else:
                self._last_msg = f"Connected on {port}." if port else "Connected."
                self.write_console(f"[+] NRF24 gadget {self._last_msg}")

        self._run_serial_op("Reconnect", _do)

    def _on_start_jam(self):
        def _do():
            ok = self.services.jammer.start_sweep_jam(on_output=self.write_console)
            if ok:
                self._last_msg = "2.4 GHz RF sweep active."
                self.tasks.release(TASK_ID_JAMMER_IO)
                self.tasks.acquire(
                    task_id=TASK_ID_JAMMER_TX,
                    label="NRF24 RF Jammer",
                    short_label="JAMMER",
                    module_key="gadgets",
                    resources={RES_SERIAL_USB},
                    stop_fn=self._on_stop_jam,
                    open_fn=lambda: self._build_interface(self._connected, self._port),
                )
            else:
                self._last_msg = "Failed to confirm RF start."

        self._run_serial_op("Start Jam", _do)

    def _on_stop_jam(self):
        def _do():
            self.services.jammer.stop_sweep_jam(on_output=self.write_console)
            self.tasks.release(TASK_ID_JAMMER_TX)
            self._last_msg = "RF transmission stopped."

        self._run_serial_op("Stop Jam", _do, allow_during_tx=True)

    def _on_status(self):
        def _do():
            st = self.services.jammer.get_status(on_output=self.write_console)
            self._last_msg = str(st)[:90]

        self._run_serial_op("Status", _do, allow_during_tx=True)

    def render_sub1ghz(self):
        """Sub-1GHz RF (CC1101) control menu (preserved for hardware parity)."""
        shell, _token = self.mount_shell(
            title="SUB-1GHZ (CC1101)",
            on_back=lambda: self.app.views["home"].render(1),
            scrollable=True,
            check_resources={RES_SERIAL_USB},
        )
        items = [
            ("Scan Frequencies", "SCAN", COLOR_ACCENT_STEEL),
            ("Set 433.92 MHz", "FREQ 433920000", COLOR_ACCENT_AMBER),
            ("Set 315.00 MHz", "FREQ 315000000", COLOR_ACCENT_AMBER),
            ("Set 868.35 MHz", "FREQ 868350000", COLOR_ACCENT_AMBER),
            ("Stop Transmission", "STOP", COLOR_ACCENT_CRIMSON),
        ]
        for label, cmd_str, stripe in items:
            NavRow(
                shell.content,
                text=label,
                badge=cmd_str.split()[0],
                stripe=stripe,
                height=ROW_H_COMPACT,
                command=lambda c=cmd_str: threading.Thread(
                    target=lambda: self.services.sub1ghz.send_rf_command(c, on_output=self.write_console),
                    daemon=True,
                ).start(),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))
