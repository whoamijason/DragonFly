"""
dragonfly/ui/raspi/views/wifi/clients_flow.py - Connected Clients passive enumeration flow.

Supports Single-band and Dual-band (30s passive client enumeration), saving to
Results_Clients/, and safe monitor-mode restoration via TaskCoordinator.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.core.wifi_interfaces import get_monitor_interfaces
from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF, iface_resource
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.wifi.common import (
    TASK_WIFI_CLIENTS,
    restore_wifi_async,
    show_progress_screen,
    show_wifi_error,
)
from dragonfly.ui.raspi.widgets import EmptyState, InfoCard, NavRow, TouchButton


class WiFiClientsFlow:
    """Modular sub-controller for Single & Dual-Band Connected Clients enumeration."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._stop_btn = None

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    def start(self):
        if self.tasks.is_running(TASK_WIFI_CLIENTS):
            self._render_live_enum()
            return

        interfaces = get_monitor_interfaces(unique_phys=True)
        if not interfaces:
            self.v.mount_message_screen(
                title="CLIENTS",
                heading="No monitor-capable radios",
                body="Connect a monitor-capable Wi-Fi adapter to enumerate clients.",
                on_back=self.v.render,
                stripe=COLOR_ACCENT_AMBER,
            )
            return

        if len(interfaces) < 2:
            self._single_select_iface(from_direct=True)
            return

        shell, _token = self.v.mount_shell(
            title="CLIENT ENUM",
            on_back=self.v.render,
            right_pill="PASSIVE",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None

        NavRow(
            shell.content,
            text="Single-Band (1 Radio)",
            subtitle="Enumerate clients on 1 target AP",
            badge="1 PHY",
            stripe=COLOR_ACCENT_STEEL,
            height=40,
            disabled=blocked,
            command=self._single_select_iface,
        ).pack(fill="x", padx=2, pady=(4, ROW_GAP))

        NavRow(
            shell.content,
            text="Dual-Band (2 Radios)",
            subtitle="Enumerate clients on 2 APs in parallel",
            badge="2 PHY",
            stripe=COLOR_ACCENT_AMBER,
            height=40,
            disabled=blocked,
            command=self._dual_select_ifaces,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_select_iface(self, from_direct: bool = False):
        shell, _token = self.v.mount_shell(
            title="CLIENTS: IFACE",
            on_back=self.v.render if from_direct else self.start,
            right_pill="1/3",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None
        for iface in get_monitor_interfaces(unique_phys=True):
            NavRow(
                shell.content,
                text=iface,
                badge="MON",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=iface: self._scan_networks(i, mode="single"),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _dual_select_ifaces(self):
        self.state["dual_client"] = {"selected": [], "rows": {}}
        shell, _token = self.v.mount_shell(
            title="DUAL: 2 RADIOS",
            on_back=self.start,
            right_pill="0/2",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None
        for iface in get_monitor_interfaces(unique_phys=True):
            row = NavRow(
                shell.content,
                text=iface,
                badge="PICK",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=iface, s=shell: self._dual_pick_iface(i, s),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
            self.state["dual_client"]["rows"][iface] = row

    def _dual_pick_iface(self, iface: str, shell):
        st = self.state["dual_client"]
        selected = st["selected"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)
        st["rows"][iface].set_disabled(True, badge=f"#{len(selected)}")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(selected)}/2")
        if len(selected) == 2:
            self._scan_networks(selected[0], iface_5g=selected[1], mode="dual")

    def _scan_networks(self, iface: str, iface_5g=None, mode: str = "single"):
        resources = {RES_WIFI_RF, iface_resource(iface)}
        if iface_5g:
            resources.add(iface_resource(iface_5g))
        acq = self.tasks.acquire(
            task_id=TASK_WIFI_CLIENTS,
            label="Client Enum Setup",
            short_label="CLIENTS",
            module_key="wifi",
            resources=resources,
            open_fn=self.start,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        self.state["client_scan_mode"] = mode
        self.state["iface_2g"] = iface
        self.state["iface_5g"] = iface_5g

        _shell, token = show_progress_screen(
            self.v,
            title="SCANNING APS",
            step_pill="2/3",
            heading="Enabling monitor mode & scanning (20s)...",
            detail=f"Radio(s): {iface}" + (f" + {iface_5g}" if iface_5g else ""),
            on_back=self._restore_and_exit,
            back_locked=True,
        )

        def _worker():
            try:
                mon_2g = self.services.wifi.enable_monitor_mode(iface)
                self.state["mon_iface_2g"] = mon_2g
                mon_5g = None
                if mode == "dual" and iface_5g:
                    mon_5g = self.services.wifi.enable_monitor_mode(iface_5g)
                    self.state["mon_iface_5g"] = mon_5g

                self.v.write_console("[*] Scanning spectrum (20s)...")
                if mode == "dual" and mon_5g:
                    unique_nets, iface_map = self.services.wifi.scan_networks_dual(mon_2g, mon_5g, duration=20)
                else:
                    nets = self.services.wifi.scan_networks(mon_2g, duration=20)
                    unique_nets = list({v["bssid"]: v for v in nets}.values())
                    iface_map = {n["bssid"]: mon_2g for n in unique_nets}

                self.tasks.update(TASK_WIFI_CLIENTS, atomic=False)
                self.v.run_on_ui(lambda: self._show_networks(unique_nets, iface_map), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_CLIENTS)
                show_wifi_error(self.v, "MONITOR ERROR", exc, self.start)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_networks(self, networks, iface_map):
        mode = self.state.get("client_scan_mode", "single")
        shell, _token = self.v.mount_shell(
            title="TARGET NETWORK",
            on_back=self._restore_and_exit,
            right_pill="0/2" if mode == "dual" else f"{len(networks)} AP",
            scrollable=True,
            max_items=80,
            show_active_task_pill=False,
        )

        if not networks:
            EmptyState(
                shell.content,
                title="No networks detected",
                detail="Monitor mode will be restored on Back.",
                action_text="RESTORE & EXIT",
                action_cmd=self._restore_and_exit,
            ).pack(fill="x")
            return

        sorted_nets = sorted(
            networks, key=lambda x: (x.get("band_short", x.get("band", "")), str(x.get("essid", "")))
        )

        if mode == "dual":
            st = self.state.setdefault("dual_client", {})
            st["selected_networks"] = []
            st["net_rows"] = {}

            dock = shell.show_dock()
            self._btn_dual_start = TouchButton(
                dock,
                text="SELECT 2 NETWORKS (0/2)",
                command=self._dual_start_enum,
                variant="primary",
                height=32,
                disabled=True,
            )
            self._btn_dual_start.pack(fill="both", expand=True)

            for net in sorted_nets:
                mon = iface_map.get(net["bssid"])
                band = net.get("band_short", net.get("band", ""))
                row = NavRow(
                    shell.content,
                    text=str(net.get("essid") or "<Hidden>")[:20],
                    subtitle=f"CH {net['ch']} | {band} | {net['bssid']}",
                    badge="PICK",
                    stripe=COLOR_ACCENT_STEEL,
                    height=38,
                    command=lambda n=net, m=mon, s=shell: self._dual_select_net(n, m, s),
                )
                row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
                st["net_rows"][net["bssid"]] = row
        else:
            for net in sorted_nets:
                mon = iface_map.get(net["bssid"])
                band = net.get("band_short", net.get("band", ""))
                NavRow(
                    shell.content,
                    text=str(net.get("essid") or "<Hidden>")[:20],
                    subtitle=f"CH {net['ch']} | {band} | {net['bssid']}",
                    badge=f"CH{net['ch']}",
                    stripe=COLOR_ACCENT_STEEL,
                    height=38,
                    command=lambda n=net, m=mon: self._confirm_single(n, m),
                ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _dual_select_net(self, net: dict, iface_mon: str, shell):
        st = self.state["dual_client"]
        selected = st.setdefault("selected_networks", [])
        if any(n["bssid"] == net["bssid"] for n, _ in selected) or len(selected) >= 2:
            return
        selected.append((net, iface_mon))
        row = st["net_rows"].get(net["bssid"])
        if row is not None:
            row.set_disabled(True, badge=f"#{len(selected)}")
        count = len(selected)
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{count}/2")
        if hasattr(self, "_btn_dual_start") and self._btn_dual_start.winfo_exists():
            if count == 2:
                self._btn_dual_start.set_text("START DUAL ENUM (30s)")
                self._btn_dual_start.set_variant("amber")
                self._btn_dual_start.set_disabled(False)
            else:
                self._btn_dual_start.set_text(f"SELECT 2 NETWORKS ({count}/2)")

    def _confirm_single(self, net: dict, iface_mon: str):
        shell, _token = self.v.mount_shell(
            title="CONFIRM ENUM",
            on_back=self._restore_and_exit,
            right_pill="3/3",
            scrollable=True,
            show_active_task_pill=False,
        )
        card = InfoCard(shell.content, title="TARGET ACCESS POINT", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(4, 8))
        info = (
            f"ESSID: {net['essid']}\n"
            f"BSSID: {net['bssid']}\n"
            f"Channel: {net['ch']} ({net.get('band_short', net.get('band', ''))})"
        )
        tk.Label(
            card.body,
            text=info,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x")

        dock = shell.show_dock()
        TouchButton(
            dock,
            text="START PASSIVE ENUM (30s)",
            command=lambda: self._start_single_enum(net, iface_mon),
            variant="primary",
            height=32,
        ).pack(fill="both", expand=True)

    def _start_single_enum(self, net: dict, iface_mon: str):
        self.state["client_enum_summary"] = (
            f"ESSID: {net['essid']}",
            f"BSSID: {net['bssid']} | CH {net['ch']} (30s passive)",
        )
        self.tasks.update(
            TASK_WIFI_CLIENTS,
            label=f"Clients ({net['essid'][:10]})",
            short_label="CLIENTS",
            stop_fn=self._stop_enum,
            open_fn=self._render_live_enum,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        token = self._render_live_enum()
        self.v.write_console("[*] Passively collecting station MACs (30s)...")

        def _worker():
            try:
                clients = self.services.wifi.scan_clients_passive(
                    iface_mon, net["bssid"], net["ch"], duration=30
                )
                self.v.run_on_ui(lambda: self._show_single_results(clients, net), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_CLIENTS)
                show_wifi_error(self.v, "ENUM ERROR", exc, self._restore_and_exit)

        threading.Thread(target=_worker, daemon=True).start()

    def _dual_start_enum(self):
        selected = self.state.get("dual_client", {}).get("selected_networks", [])
        if len(selected) != 2:
            return
        names = " + ".join(n["essid"][:12] for n, _ in selected)
        self.state["client_enum_summary"] = ("Dual-Band Enumeration (30s)", names)
        self.tasks.update(
            TASK_WIFI_CLIENTS,
            label="Dual Clients (30s)",
            short_label="CLIENTS",
            stop_fn=self._stop_enum,
            open_fn=self._render_live_enum,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        token = self._render_live_enum()
        self.v.write_console("[*] Starting dual enumeration (30s)...")

        def _worker():
            try:
                results = self.services.wifi.scan_clients_dual(selected, duration=30)
                self.services.wifi.save_client_results(results, is_dual=True)
                self.v.run_on_ui(lambda: self._show_dual_results(results), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_CLIENTS)
                show_wifi_error(self.v, "ENUM ERROR", exc, self._restore_and_exit)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_live_enum(self) -> int:
        s_title, s_detail = self.state.get(
            "client_enum_summary", ("Enumerating Clients", "Passive 30s collection")
        )
        _shell, stop_btn, _console, token = self.v.mount_live_run(
            title="CLIENT ENUM",
            task_id=TASK_WIFI_CLIENTS,
            summary_title=s_title,
            summary_detail=s_detail,
            stop_label="STOP ENUMERATION",
            on_stop=self._stop_enum,
            on_hide=self.v.render,
            stripe=COLOR_ACCENT_STEEL,
        )
        self._stop_btn = stop_btn
        return token

    def _show_single_results(self, clients: list[str], net: dict):
        self.tasks.update(TASK_WIFI_CLIENTS, show_in_topbar=False)
        lines = [f"ESSID: {net['essid']} (CH {net['ch']})", f"Detected clients: {len(clients)}", ""]
        if clients:
            lines.extend(f"  -> {mac}" for mac in clients)
        else:
            lines.append("  (0 clients observed)")

        def _save_and_restore():
            try:
                res_dir = self.services.wifi.save_client_results((net, clients), is_dual=False)
                self.v.write_console(f"[+] Clients saved to {res_dir}/")
            except Exception as exc:
                self.v.write_console(f"[!] Save error: {exc}")
            self._restore_and_exit()

        self.v.mount_data_viewer(
            title=f"CLIENTS ({len(clients)})",
            subtitle=net["essid"],
            content="\n".join(lines),
            on_back=self._restore_and_exit,
            dock_label="SAVE & RESTORE WIFI",
            dock_cmd=_save_and_restore,
            dock_variant="emerald",
        )

    def _show_dual_results(self, results):
        self.tasks.update(TASK_WIFI_CLIENTS, show_in_topbar=False)
        lines = ["[+] Dual enumeration saved to Results_Clients/", ""]
        for net, macs in results:
            band = net.get("band_short", net.get("band", ""))
            lines.append(f"[{net['essid']} ({band})] - {len(macs)} clients")
            if macs:
                lines.extend(f"  -> {mac}" for mac in macs)
            else:
                lines.append("  -> (none)")
            lines.append("")

        self.v.mount_data_viewer(
            title="DUAL CLIENTS",
            content="\n".join(lines),
            on_back=self._restore_and_exit,
            dock_label="RESTORE & RETURN",
            dock_cmd=self._restore_and_exit,
            dock_variant="emerald",
        )

    def _stop_enum(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING...")
            self._stop_btn.set_disabled(True)
        self.v.write_console("[!] Aborting client enumeration...")
        self.services.wifi.stop_client_enum()
        self._restore_and_exit()

    def _restore_and_exit(self):
        mons = [self.state.pop("mon_iface_2g", None), self.state.pop("mon_iface_5g", None)]
        restore_wifi_async(
            self.v, mons, release_task_ids=[TASK_WIFI_CLIENTS], on_done=self.v.render
        )
