"""
dragonfly/ui/raspi/views/wifi/handshake_flow.py - WPA/WPA2 Handshake Capture flow.

Flow:
1. Select monitor-capable interface -> 15s AP scan.
2. Select target AP -> 10s client scan.
3. Choose Broadcast (All) or specific client MAC -> Tier-2 ArmedButton launch.
4. Dedicated LiveRunScreen with sticky FINISH AUDIT & RESTORE dock (non-blocking cleanup).
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.core.wifi_interfaces import get_monitor_interfaces
from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF, iface_resource
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.wifi.common import (
    TASK_WIFI_HANDSHAKE,
    restore_wifi_async,
    show_progress_screen,
    show_wifi_error,
)
from dragonfly.ui.raspi.widgets import ArmedButton, EmptyState, InfoCard, NavRow, TouchButton


class WiFiHandshakeFlow:
    """Modular sub-controller for WPA/WPA2 Handshake Capture."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._finish_btn = None

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    def start(self):
        if self.tasks.is_running(TASK_WIFI_HANDSHAKE) and self.state.get("handshake_capturing"):
            self._render_live_capture()
            return

        interfaces = get_monitor_interfaces(unique_phys=True)
        shell, _token = self.v.mount_shell(
            title="HANDSHAKE: IFACE",
            on_back=self.v.render,
            right_pill="1/4",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None

        if not interfaces:
            EmptyState(
                shell.content,
                title="No monitor-capable radios",
                detail="Attach a monitor-capable Wi-Fi adapter and retry.",
            ).pack(fill="x")
            return

        for iface in interfaces:
            NavRow(
                shell.content,
                text=iface,
                badge="MON",
                stripe=COLOR_ACCENT_CRIMSON,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=iface: self._scan_networks(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _scan_networks(self, iface: str):
        acq = self.tasks.acquire(
            task_id=TASK_WIFI_HANDSHAKE,
            label=f"Handshake Setup ({iface})",
            short_label="HSHAKE",
            module_key="wifi",
            resources={RES_WIFI_RF, iface_resource(iface)},
            open_fn=self.start,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        self.state["iface"] = iface
        self.state["handshake_capturing"] = False
        _shell, token = show_progress_screen(
            self.v,
            title="SCANNING APS",
            step_pill="2/4",
            heading=f"Enabling monitor mode on {iface}...",
            detail="Scanning nearby networks for 15 seconds.",
            on_back=self._abort_and_restore,
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(iface)
                self.state["mon_iface"] = mon
                self.v.write_console(f"[*] Scanning 15s on {mon}...")
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.tasks.update(TASK_WIFI_HANDSHAKE, atomic=False)
                self.v.run_on_ui(lambda: self._show_networks(networks), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_HANDSHAKE)
                show_wifi_error(self.v, "MONITOR ERROR", exc, self.start)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_networks(self, networks):
        self.state["handshake_networks"] = networks or []
        shell, _token = self.v.mount_shell(
            title="SELECT TARGET AP",
            on_back=self._abort_and_restore,
            right_pill="3/4",
            scrollable=True,
            max_items=60,
            show_active_task_pill=False,
        )
        if not networks:
            EmptyState(
                shell.content,
                title="No networks detected",
                action_text="RESTORE & EXIT",
                action_cmd=self._abort_and_restore,
            ).pack(fill="x")
            return

        for net in networks:
            NavRow(
                shell.content,
                text=str(net.get("essid") or "<Hidden>")[:20],
                subtitle=f"CH {net['ch']} | {net.get('bssid', '')}",
                badge=f"CH{net['ch']}",
                stripe=COLOR_ACCENT_CRIMSON,
                height=38,
                command=lambda n=net: self._scan_clients(n),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _scan_clients(self, net: dict):
        self.state["target"] = net
        self.tasks.update(TASK_WIFI_HANDSHAKE, atomic=True)
        _shell, token = show_progress_screen(
            self.v,
            title="SCAN CLIENTS",
            step_pill="4/4",
            heading=f"Tracking clients on {net['essid']}",
            detail=f"Listening on CH {net['ch']} for 10 seconds...",
            on_back=lambda: self._show_networks(self.state.get("handshake_networks", [net])),
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            mon = self.state.get("mon_iface")
            try:
                clients = self.services.wifi.scan_clients(mon, net["bssid"], net["ch"], duration=10)
                self.tasks.update(TASK_WIFI_HANDSHAKE, atomic=False)
                self.v.run_on_ui(lambda: self._show_clients(net, clients), token=token)
            except Exception as exc:
                self.tasks.update(TASK_WIFI_HANDSHAKE, atomic=False)
                show_wifi_error(
                    self.v,
                    "SCAN ERROR",
                    exc,
                    lambda: self._show_networks(self.state.get("handshake_networks", [net])),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _show_clients(self, net: dict, clients: list[str]):
        shell, _token = self.v.mount_shell(
            title="SELECT CLIENT",
            on_back=lambda: self._show_networks(self.state.get("handshake_networks", [net])),
            right_pill=f"{len(clients)} STA",
            scrollable=True,
            max_items=60,
            show_active_task_pill=False,
        )

        NavRow(
            shell.content,
            text="All Clients (Broadcast)",
            subtitle="FF:FF:FF:FF:FF:FF",
            badge="ALL",
            variant="offensive",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            command=lambda: self._confirm_launch(net, "FF:FF:FF:FF:FF:FF"),
        ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

        for mac in clients:
            NavRow(
                shell.content,
                text=mac,
                badge="STA",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                command=lambda m=mac: self._confirm_launch(net, m),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        dock = shell.show_dock()
        TouchButton(
            dock,
            text="FINISH & RESTORE WIFI",
            command=self._abort_and_restore,
            variant="secondary",
            height=32,
        ).pack(fill="both", expand=True)

    def _confirm_launch(self, net: dict, client_mac: str):
        shell, _token = self.v.mount_shell(
            title="LAUNCH CAPTURE",
            on_back=lambda: self._scan_clients(net),
            scrollable=True,
            show_active_task_pill=False,
        )
        card = InfoCard(shell.content, title="HANDSHAKE + DEAUTH", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(4, 6))
        target_txt = "Broadcast (All)" if client_mac == "FF:FF:FF:FF:FF:FF" else client_mac
        tk.Label(
            card.body,
            text=f"AP: {net['essid']} (CH {net['ch']})\nBSSID: {net['bssid']}\nClient: {target_txt}",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x")

        ArmedButton(
            shell.content,
            text="START HANDSHAKE CAPTURE",
            confirm_text="CONFIRM CAPTURE + DEAUTH",
            command=lambda: self._launch(net, client_mac),
            variant="offensive",
            timeout_s=5,
            badge="TX",
            height=40,
        ).pack(fill="x", padx=2, pady=(2, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RESTORE WIFI",
            command=self._abort_and_restore,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _launch(self, net: dict, client_mac: str):
        if self.state.get("handshake_capturing"):
            return
        self.tasks.update(
            TASK_WIFI_HANDSHAKE,
            label=f"Handshake ({net['essid'][:10]})",
            short_label="HSHAKE",
            stop_fn=self._finish_capture,
            open_fn=self._render_live_capture,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        self.state["handshake_capturing"] = True
        self.state["handshake_client"] = client_mac
        self._render_live_capture()

        mon = self.state.get("mon_iface")

        def _worker():
            try:
                session_dir = self.services.wifi.start_handshake_capture(
                    mon_iface=mon,
                    target_net=net,
                    client_mac=client_mac,
                    on_output=self.v.write_console,
                )
                self.v.write_console(f"[+] Capture saving to {session_dir}")
            except Exception as exc:
                self.v.write_console(f"[!] Capture start error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _render_live_capture(self):
        net = self.state.get("target") or {}
        client = self.state.get("handshake_client") or "Broadcast"
        _shell, stop_btn, _console, _token = self.v.mount_live_run(
            title="HANDSHAKE LIVE",
            task_id=TASK_WIFI_HANDSHAKE,
            summary_title=f"AP: {net.get('essid', '?')} (CH {net.get('ch', '?')})",
            summary_detail=f"Client: {client} | Saving to Results_Handshake/",
            stop_label="FINISH AUDIT & RESTORE",
            on_stop=self._finish_capture,
            on_hide=self.v.render,
            stripe=COLOR_ACCENT_CRIMSON,
        )
        self._finish_btn = stop_btn

    def _finish_capture(self):
        if self.state.get("handshake_finishing"):
            return
        self.state["handshake_finishing"] = True
        if self._finish_btn is not None and self._finish_btn.winfo_exists():
            self._finish_btn.set_text("STOPPING & RESTORING...")
            self._finish_btn.set_disabled(True)
        self.tasks.update(TASK_WIFI_HANDSHAKE, atomic=True)
        self.v.write_console("[*] Stopping handshake capture...")

        def _cleanup():
            try:
                self.services.wifi.stop_handshake_capture()
                self.v.write_console("[+] Capture stopped. Restoring network...")
            except Exception as exc:
                self.v.write_console(f"[!] Error stopping capture: {exc}")
            try:
                mon = self.state.pop("mon_iface", None)
                if mon:
                    self.services.wifi.restore_wifi_system(mon)
            except Exception as exc:
                self.v.write_console(f"[!] Restore error: {exc}")
            finally:
                self.state["handshake_capturing"] = False
                self.state["handshake_finishing"] = False
                self.tasks.release(TASK_WIFI_HANDSHAKE)
                self.v.app.refresh_hud_now()
                self.v.run_on_ui(self.v.render)

        threading.Thread(target=_cleanup, daemon=True).start()

    def _abort_and_restore(self):
        mon = self.state.pop("mon_iface", None)
        self.state["handshake_capturing"] = False
        restore_wifi_async(
            self.v, [mon], release_task_ids=[TASK_WIFI_HANDSHAKE], on_done=self.v.render
        )
