"""
dragonfly/ui/raspi/views/mac_view.py - Monolith Deck MAC Changer view.

Upgrades over legacy view:
- Touch SegmentedToggle interface picker (no clunky Tk OptionMenu popup).
- Atomic TaskCoordinator lock (`iface:<name>`) blocking double-taps and WiFi RF collisions
  while `ifconfig down && macchanger && ifconfig up` runs.
- Live status readout card right above actions + FullKeyboard for custom MAC entry.
"""

from __future__ import annotations

import tkinter as tk

from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF, iface_resource
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import (
    EmptyState,
    FullKeyboard,
    InfoCard,
    NavRow,
    SegmentedToggle,
)

TASK_ID_MAC = "mac_changer"


class MacView(BaseView):
    """Hardware MAC address inspection & spoofing view for Raspberry Pi."""

    def __init__(self, app):
        super().__init__(app)
        self.iface_var = tk.StringVar(value="")
        self._last_result = "Select an action below."
        self._action_rows: list = []

    def render(self):
        interfaces = self.services.mac.get_interfaces() or []
        if not interfaces:
            shell, _ = self.mount_shell(
                title="MAC SPOOF",
                on_back=self.app.views["home"].render,
                scrollable=False,
            )
            EmptyState(
                shell.content,
                title="No network interfaces detected",
                detail="Connect a Wi-Fi or Ethernet adapter and retry.",
                action_text="RETRY",
                action_cmd=self.render,
            ).pack(fill="both", expand=True)
            return

        if not self.iface_var.get() or self.iface_var.get() not in interfaces:
            self.iface_var.set(interfaces[0])

        iface = self.iface_var.get()
        busy = self.tasks.is_running(TASK_ID_MAC)
        conflict = self.tasks.check_conflict({iface_resource(iface), RES_WIFI_RF}, ignore_task_id=TASK_ID_MAC)

        shell, _token = self.mount_shell(
            title="MAC SPOOF",
            on_back=self.app.views["home"].render,
            back_locked=busy,
            scrollable=True,
            check_resources={iface_resource(iface), RES_WIFI_RF},
            ignore_task_id=TASK_ID_MAC,
        )
        locked = busy or (conflict is not None)

        # Interface picker + live status card
        card = InfoCard(shell.content, title="TARGET INTERFACE", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(2, 5))

        opts = [(i[:8], i) for i in interfaces[:4]]
        seg = SegmentedToggle(
            card.body,
            options=opts,
            selected_value=iface,
            on_change=self._on_iface_change,
            height=28,
            accent=COLOR_ACCENT_STEEL,
        )
        seg.set_disabled(busy)
        seg.pack(fill="x", pady=(0, 4))

        self._status_lbl = tk.Label(
            card.body,
            text="WORKING..." if busy else self._last_result,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY if not busy else COLOR_ACCENT_AMBER,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        )
        self._status_lbl.pack(fill="x")

        actions = [
            ("Show Current MAC", "INFO", COLOR_ACCENT_STEEL, self._on_status),
            ("Random MAC Address", "RAND", COLOR_ACCENT_AMBER, self._on_random),
            ("Same Vendor (OUI)", "OUI", COLOR_ACCENT_AMBER, self._on_same_vendor),
            ("Reset Factory MAC", "ORIG", COLOR_ACCENT_STEEL, self._on_reset),
            ("Custom MAC (Keyboard)", "EDIT", COLOR_ACCENT_AMBER, self._on_custom),
        ]

        self._action_rows = []
        for label, badge, stripe, fn in actions:
            row = NavRow(
                shell.content,
                text=label,
                badge="BUSY" if busy else badge,
                stripe=stripe,
                height=ROW_H_COMPACT,
                disabled=locked,
                command=fn,
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
            self._action_rows.append(row)

    def _on_iface_change(self, new_iface: str):
        self.iface_var.set(new_iface)
        self._last_result = f"Selected {new_iface}."
        self.render()

    def _run_mac_op(self, label: str, runner):
        iface = self.iface_var.get()
        acq = self.tasks.acquire(
            task_id=TASK_ID_MAC,
            label=f"MAC {label} ({iface})",
            short_label="MAC",
            module_key="mac",
            resources={iface_resource(iface), RES_WIFI_RF},
            open_fn=self.render,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self.render()
            return

        self._last_result = f"{label} on {iface}..."
        self.render()

        captured_lines: list[str] = []

        def _on_out(line: str):
            self.write_console(line)
            clean = str(line).strip()
            if clean and not clean.startswith("root@"):
                captured_lines.append(clean)

        def _on_finish(_rc):
            self.tasks.release(TASK_ID_MAC)
            summary = "\n".join(captured_lines[-3:]) if captured_lines else f"{label} finished."
            self._last_result = summary[:140]
            self.app.refresh_hud_now()
            self.run_on_ui(self.render)

        runner(iface, _on_out, _on_finish)

    def _on_status(self):
        self._run_mac_op("Status", lambda i, o, f: self.services.mac.show_status(i, on_output=o, on_finish=f))

    def _on_random(self):
        self._run_mac_op("Random", lambda i, o, f: self.services.mac.set_random(i, on_output=o, on_finish=f))

    def _on_reset(self):
        self._run_mac_op("Reset", lambda i, o, f: self.services.mac.reset_original(i, on_output=o, on_finish=f))

    def _on_same_vendor(self):
        self._run_mac_op("Same OUI", lambda i, o, f: self.services.mac.set_same_vendor(i, on_output=o, on_finish=f))

    def _on_custom(self):
        mac_var = tk.StringVar()
        keyboard = FullKeyboard(self.app, mac_var, title="MAC XX:XX:...")
        self.app.wait_window(keyboard)
        new_mac = mac_var.get().strip()
        if new_mac == "CANCELLED" or not new_mac:
            self.write_console("[*] Custom MAC cancelled.")
            return
        self._run_mac_op(
            "Custom",
            lambda i, o, f: self.services.mac.set_custom(i, new_mac, on_output=o, on_finish=f),
        )
