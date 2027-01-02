"""
dragonfly/ui/raspi/views/wifi/evil_twin_flow.py - Evil Twin Captive Portal flow.

Supports Single-band (broadcast or directed client deauth) and Dual-band (2 deauth
radios + 1 AP) with captive portal selection, Tier-2 ArmedButton confirmation,
TaskCoordinator locks (RES_WIFI_RF + RES_IPTABLES + RES_DNSMASQ), and live credential stream.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.core.wifi_interfaces import (
    get_deauth_interfaces,
    get_evil_twin_ap_interfaces,
)
from dragonfly.ui.raspi.task_coordinator import (
    RES_DNSMASQ,
    RES_IPTABLES,
    RES_WIFI_RF,
    iface_resource,
)
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_CRIMSON_D,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.wifi.common import (
    TASK_WIFI_EVIL,
    group_dual_band_pairs,
    restore_wifi_async,
    show_progress_screen,
    show_wifi_error,
)
from dragonfly.ui.raspi.widgets import ArmedButton, EmptyState, InfoCard, NavRow, TouchButton


class WiFiEvilTwinFlow:
    """Modular sub-controller for Evil Twin Captive Portal attacks."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._stop_btn = None
        self._creds_count = 0

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    def start(self):
        if self.tasks.is_running(TASK_WIFI_EVIL) and self.services.evil_twin.is_running:
            self._render_live()
            return

        interfaces = get_evil_twin_ap_interfaces()
        shell, _token = self.v.mount_shell(
            title="EVIL TWIN: AP",
            on_back=self.v.render,
            right_pill="1/5",
            scrollable=True,
            check_resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ}) is not None

        if not interfaces:
            EmptyState(
                shell.content,
                title="2 Wi-Fi radios required",
                detail="Evil Twin requires one AP-capable radio and one separate monitor radio for deauth.",
            ).pack(fill="x")
            return

        for iface in interfaces:
            NavRow(
                shell.content,
                text=f"AP Radio: {iface}",
                badge="AP",
                stripe=COLOR_ACCENT_CRIMSON,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=iface: self._select_deauth_iface(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_deauth_iface(self, ap_iface: str):
        self.state["ap_iface"] = ap_iface
        deauth_ifaces = get_deauth_interfaces(ap_iface)
        shell, _token = self.v.mount_shell(
            title="DEAUTH RADIO",
            on_back=self.start,
            right_pill="2/5",
            scrollable=True,
            check_resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ},
        )
        if not deauth_ifaces:
            EmptyState(
                shell.content,
                title="No monitor radio available",
                detail=f"Attach a second monitor-capable radio distinct from AP {ap_iface}.",
            ).pack(fill="x")
            return

        for iface in deauth_ifaces:
            NavRow(
                shell.content,
                text=iface,
                subtitle=f"AP: {ap_iface} | Deauth: {iface}",
                badge="MON",
                stripe=COLOR_ACCENT_AMBER,
                height=38,
                command=lambda i=iface: self._scan_targets(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _scan_targets(self, deauth_iface: str):
        ap_iface = self.state.get("ap_iface", "")
        acq = self.tasks.acquire(
            task_id=TASK_WIFI_EVIL,
            label="Evil Twin Setup",
            short_label="EVIL",
            module_key="wifi",
            resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ, iface_resource(ap_iface), iface_resource(deauth_iface)},
            open_fn=self.start,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        self.state["deauth_iface"] = deauth_iface
        _shell, token = show_progress_screen(
            self.v,
            title="SCAN TARGETS",
            step_pill="2/5",
            heading=f"Preparing monitor on {deauth_iface}...",
            detail="Scanning nearby networks for 15 seconds.",
            on_back=self._abort_setup,
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(deauth_iface)
                self.state["mon_deauth"] = mon
                self.v.write_console(f"[*] Scanning networks on {mon} (15s)...")
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                self.v.run_on_ui(lambda: self._show_networks(networks), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_EVIL)
                show_wifi_error(self.v, "MONITOR ERROR", exc, self.start)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_networks(self, networks):
        self.state["evil_networks"] = networks or []
        shell, _token = self.v.mount_shell(
            title="CLONE TARGET",
            on_back=self._abort_setup,
            right_pill="3/5",
            scrollable=True,
            max_items=60,
            show_active_task_pill=False,
        )
        if not networks:
            EmptyState(
                shell.content,
                title="No networks detected",
                action_text="RESTORE & EXIT",
                action_cmd=self._abort_setup,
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
                command=lambda n=net: self._select_portal(n),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_portal(self, net: dict):
        self.state["evil_target"] = net
        portals = self.services.evil_twin.list_portals()
        shell, _token = self.v.mount_shell(
            title="CAPTIVE PORTAL",
            on_back=lambda: self._show_networks(self.state.get("evil_networks", [net])),
            right_pill="4/5",
            scrollable=True,
            max_items=50,
            show_active_task_pill=False,
        )
        if not portals:
            EmptyState(
                shell.content,
                title="No portals in evil_portals/",
                detail="Add a folder containing index.html inside evil_portals/.",
            ).pack(fill="x")
            return

        for portal in portals:
            NavRow(
                shell.content,
                text=portal,
                badge="HTML",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                command=lambda p=portal: self._select_deauth_mode(net, p),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_deauth_mode(self, net: dict, portal: str):
        self.state["portal_name"] = portal
        deauth_ifaces = get_deauth_interfaces(self.state.get("ap_iface", ""))
        has_dual = len(deauth_ifaces) >= 2

        shell, _token = self.v.mount_shell(
            title="DEAUTH MODE",
            on_back=lambda: self._select_portal(net),
            right_pill="5/5",
            scrollable=True,
            show_active_task_pill=False,
        )
        NavRow(
            shell.content,
            text="Single-Band Deauth",
            subtitle="Broadcast or specific client on 1 monitor",
            badge="1 MON",
            stripe=COLOR_ACCENT_CRIMSON,
            height=40,
            command=lambda: self._single_mode(net, portal),
        ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

        NavRow(
            shell.content,
            text="Dual-Band Deauth",
            subtitle="2 monitor radios simultaneously" if has_dual else "Requires 2 separate monitor radios",
            badge="2 MON" if has_dual else "N/A",
            stripe=COLOR_ACCENT_AMBER,
            height=40,
            disabled=not has_dual,
            command=lambda: self._dual_select_ifaces(net, portal),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_mode(self, net: dict, portal: str):
        shell, _token = self.v.mount_shell(
            title="SINGLE DEAUTH",
            on_back=lambda: self._select_deauth_mode(net, portal),
            scrollable=True,
            show_active_task_pill=False,
        )
        NavRow(
            shell.content,
            text="Broadcast (All Clients)",
            subtitle="Disconnect all associated clients",
            badge="ALL",
            variant="offensive",
            stripe=COLOR_ACCENT_CRIMSON,
            height=40,
            command=lambda: self._confirm_single(net, portal, "broadcast", None),
        ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

        NavRow(
            shell.content,
            text="Specific Client MAC",
            subtitle="Scan associated stations (10s) and pick 1",
            badge="STA",
            stripe=COLOR_ACCENT_STEEL,
            height=40,
            command=lambda: self._scan_clients(net, portal),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _scan_clients(self, net: dict, portal: str):
        self.tasks.update(TASK_WIFI_EVIL, atomic=True)
        _shell, token = show_progress_screen(
            self.v,
            title="SCAN CLIENTS",
            heading=f"Tracking clients on {net['essid']}",
            detail="Listening for associated MACs (10s)...",
            on_back=lambda: self._single_mode(net, portal),
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon = self.state.get("mon_deauth")
                if not mon:
                    deauth_iface = self.state.get("deauth_iface")
                    if deauth_iface:
                        mon = self.services.wifi.enable_monitor_mode(deauth_iface)
                        self.state["mon_deauth"] = mon
                if not mon:
                    self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                    self.v.run_on_ui(
                        lambda: self._show_clients(net, portal, [], "No monitor interface available."),
                        token=token,
                    )
                    return
                clients = self.services.wifi.scan_clients(mon, net["bssid"], net["ch"], duration=10)
                self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                self.v.run_on_ui(lambda: self._show_clients(net, portal, clients), token=token)
            except Exception as exc:
                self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                show_wifi_error(self.v, "SCAN ERROR", exc, lambda: self._single_mode(net, portal))

        threading.Thread(target=_worker, daemon=True).start()

    def _show_clients(self, net: dict, portal: str, clients: list[str], error: str | None = None):
        shell, _token = self.v.mount_shell(
            title="SELECT TARGET MAC",
            on_back=lambda: self._single_mode(net, portal),
            right_pill=f"{len(clients)} STA",
            scrollable=True,
            max_items=60,
            show_active_task_pill=False,
        )
        NavRow(
            shell.content,
            text="All Clients (Broadcast)",
            badge="ALL",
            variant="offensive",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            command=lambda: self._confirm_single(net, portal, "broadcast", None),
        ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

        if clients:
            for mac in clients:
                NavRow(
                    shell.content,
                    text=mac,
                    badge="STA",
                    stripe=COLOR_ACCENT_STEEL,
                    height=ROW_H_COMPACT,
                    command=lambda m=mac: self._confirm_single(net, portal, "directed", m),
                ).pack(fill="x", padx=2, pady=(0, ROW_GAP))
        else:
            EmptyState(
                shell.content,
                title=error or "No clients detected",
                detail="Retry scan or continue with Broadcast deauth.",
                action_text="RETRY SCAN",
                action_cmd=lambda: self._scan_clients(net, portal),
            ).pack(fill="x")

    def _confirm_single(self, net: dict, portal: str, deauth_mode: str, client_mac: str | None):
        shell, _token = self.v.mount_shell(
            title="CONFIRM EVIL TWIN",
            on_back=lambda: self._single_mode(net, portal),
            scrollable=True,
            show_active_task_pill=False,
        )
        ap_iface = self.state.get("ap_iface", "?")
        card = InfoCard(shell.content, title="ATTACK PARAMETERS", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(2, 6))
        target_str = f"Directed ({client_mac})" if (deauth_mode == "directed" and client_mac) else "Broadcast (All)"
        tk.Label(
            card.body,
            text=(
                f"SSID: {net['essid']} (CH {net['ch']})\n"
                f"AP: {ap_iface} | Portal: {portal}\n"
                f"Deauth: {target_str}"
            ),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x")

        ArmedButton(
            shell.content,
            text="LAUNCH EVIL TWIN",
            confirm_text="CONFIRM EVIL TWIN TX",
            command=lambda: self._launch_single(net, portal, deauth_mode, client_mac),
            variant="offensive",
            timeout_s=5,
            badge="TX",
            height=40,
        ).pack(fill="x", padx=2, pady=(2, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RESTORE",
            command=self._abort_setup,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _launch_single(self, net: dict, portal: str, deauth_mode: str, client_mac: str | None):
        ap_iface = self.state.get("ap_iface")
        mon_deauth = self.state.get("mon_deauth")
        if not ap_iface:
            self.tasks.release(TASK_WIFI_EVIL)
            show_wifi_error(self.v, "EVIL TWIN ERROR", "No AP interface selected.", self.start)
            return

        self._creds_count = 0
        self.state["evil_live_info"] = {
            "title": "EVIL TWIN LIVE",
            "ssid": net["essid"],
            "ch": net["ch"],
            "ap": ap_iface,
            "portal": portal,
            "mode": deauth_mode,
        }
        self.tasks.update(
            TASK_WIFI_EVIL,
            label=f"Evil Twin ({net['essid'][:10]})",
            short_label="EVIL",
            stop_fn=self._stop,
            open_fn=self._render_live,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        self._render_live()

        def _on_cred(line):
            self._creds_count += 1
            self.v.write_console(f"[!] CREDENTIAL: {line}")

        self.services.evil_twin.start_evil_twin(
            ap_iface=ap_iface,
            mon_deauth=mon_deauth,
            target_net=net,
            portal_name=portal,
            deauth_mode=deauth_mode,
            client_mac=client_mac,
            on_output=self.v.write_console,
            on_cred=_on_cred,
        )

    # ------------------------------------------------------------------
    # DUAL-BAND EVIL TWIN (2 DEAUTH RADIOS + 1 AP)
    # ------------------------------------------------------------------
    def _dual_select_ifaces(self, net: dict, portal: str):
        ap_iface = self.state.get("ap_iface", "")
        avail = get_deauth_interfaces(ap_iface)
        self.state["dual_evil"] = {"selected_ifaces": [], "rows": {}}

        shell, _token = self.v.mount_shell(
            title="2 DEAUTH RADIOS",
            on_back=lambda: self._select_deauth_mode(net, portal),
            right_pill="0/2",
            scrollable=True,
            show_active_task_pill=False,
        )
        for iface in avail:
            row = NavRow(
                shell.content,
                text=iface,
                badge="PICK",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                command=lambda i=iface, s=shell: self._dual_pick_iface(i, net, portal, s),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
            self.state["dual_evil"]["rows"][iface] = row

    def _dual_pick_iface(self, iface: str, net: dict, portal: str, shell):
        st = self.state["dual_evil"]
        selected = st["selected_ifaces"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)
        st["rows"][iface].set_disabled(True, badge=f"#{len(selected)}")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(selected)}/2")
        if len(selected) == 2:
            self._dual_scan(net, portal, selected[0], selected[1])

    def _dual_scan(self, net: dict, portal: str, iface1: str, iface2: str):
        self.state["dual_evil"]["deauth_iface1"] = iface1
        self.state["dual_evil"]["deauth_iface2"] = iface2
        self.tasks.update(
            TASK_WIFI_EVIL,
            atomic=True,
            add_resources={iface_resource(iface1), iface_resource(iface2)},
        )
        _shell, token = show_progress_screen(
            self.v,
            title="DUAL SCAN",
            heading=f"Enabling monitor on {iface1} & {iface2}...",
            detail="Scanning spectrum for dual-band targets (15s)...",
            on_back=lambda: self._dual_select_ifaces(net, portal),
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon1 = self.services.wifi.enable_monitor_mode(iface1)
                mon2 = self.services.wifi.enable_monitor_mode(iface2)
                self.state["dual_evil"]["mon1"] = mon1
                self.state["dual_evil"]["mon2"] = mon2
                networks = self.services.wifi.scan_networks(mon1, duration=15)
                self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                self.v.run_on_ui(lambda: self._dual_show_targets(networks, net, portal), token=token)
            except Exception as exc:
                self.tasks.update(TASK_WIFI_EVIL, atomic=False)
                show_wifi_error(self.v, "MONITOR ERROR", exc, lambda: self._dual_select_ifaces(net, portal))

        threading.Thread(target=_worker, daemon=True).start()

    def _dual_show_targets(self, networks, ap_net: dict, portal: str):
        dual_pairs, singles = group_dual_band_pairs(networks)
        self.state["dual_evil"]["manual_sel"] = []
        self.state["dual_evil"]["manual_rows"] = {}

        shell, _token = self.v.mount_shell(
            title="DUAL TARGETS",
            on_back=lambda: self._dual_select_ifaces(ap_net, portal),
            right_pill="PICK 2",
            scrollable=True,
            max_items=80,
            show_active_task_pill=False,
        )
        if not networks:
            EmptyState(
                shell.content,
                title="No networks detected",
                action_text="RESTORE & EXIT",
                action_cmd=self._abort_setup,
            ).pack(fill="x")
            return

        if dual_pairs:
            tk.Label(
                shell.content, text="AUTO DUAL-BAND PAIRS", bg="#0A0A0C",
                fg=COLOR_ACCENT_EMERALD, font=FONT_MICRO, anchor="w"
            ).pack(fill="x", padx=4, pady=(2, 2))
            for n1, n2 in dual_pairs:
                NavRow(
                    shell.content,
                    text=str(n1["essid"])[:20],
                    subtitle=f"CH {n1['ch']} + CH {n2['ch']}",
                    badge="PAIR",
                    stripe=COLOR_ACCENT_EMERALD,
                    height=38,
                    command=lambda a=n1, b=n2: self._confirm_dual(a, b, ap_net, portal),
                ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        if singles:
            tk.Label(
                shell.content, text="MANUAL SELECTION (PICK 2)", bg="#0A0A0C",
                fg=COLOR_TEXT_SECONDARY, font=FONT_MICRO, anchor="w"
            ).pack(fill="x", padx=4, pady=(6, 2))
            for net in singles:
                row = NavRow(
                    shell.content,
                    text=str(net["essid"])[:20],
                    subtitle=f"CH {net['ch']} | {net['bssid']}",
                    badge=f"CH{net['ch']}",
                    stripe=COLOR_ACCENT_STEEL,
                    height=38,
                    command=lambda n=net, s=shell: self._dual_add_manual(n, ap_net, portal, s),
                )
                row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
                self.state["dual_evil"]["manual_rows"][net["bssid"]] = row

    def _dual_add_manual(self, target_net: dict, ap_net: dict, portal: str, shell):
        st = self.state["dual_evil"]
        manual = st.setdefault("manual_sel", [])
        if any(n["bssid"] == target_net["bssid"] for n in manual) or len(manual) >= 2:
            return
        manual.append(target_net)
        row = st["manual_rows"].get(target_net["bssid"])
        if row is not None:
            row.set_disabled(True, badge=f"#{len(manual)}")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(manual)}/2")
        if len(manual) == 2:
            self._confirm_dual(manual[0], manual[1], ap_net, portal)

    def _confirm_dual(self, t1: dict, t2: dict, ap_net: dict, portal: str):
        shell, _token = self.v.mount_shell(
            title="CONFIRM DUAL",
            on_back=self._abort_setup,
            scrollable=True,
            show_active_task_pill=False,
        )
        card = InfoCard(shell.content, title="DUAL EVIL TWIN", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(2, 6))
        tk.Label(
            card.body,
            text=(
                f"AP: {ap_net['essid']} on {self.state.get('ap_iface')}\n"
                f"Portal: {portal}\n"
                f"T1: {t1['essid']} (CH {t1['ch']})\n"
                f"T2: {t2['essid']} (CH {t2['ch']})"
            ),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x")

        ArmedButton(
            shell.content,
            text="LAUNCH DUAL EVIL TWIN",
            confirm_text="CONFIRM DUAL TX",
            command=lambda: self._launch_dual(t1, t2, ap_net, portal),
            variant="offensive",
            timeout_s=5,
            badge="2xTX",
            height=40,
        ).pack(fill="x", padx=2, pady=(2, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RESTORE",
            command=self._abort_setup,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _launch_dual(self, target1: dict, target2: dict, ap_net: dict, portal: str):
        ap_iface = self.state.get("ap_iface")
        mon1 = self.state.get("dual_evil", {}).get("mon1")
        mon2 = self.state.get("dual_evil", {}).get("mon2")
        if not ap_iface or not mon1 or not mon2:
            self.tasks.release(TASK_WIFI_EVIL)
            show_wifi_error(self.v, "DUAL ERROR", "Missing AP or monitor interfaces.", self.v.render)
            return

        self._creds_count = 0
        self.state["evil_live_info"] = {
            "title": "DUAL EVIL TWIN",
            "ssid": ap_net["essid"],
            "ch": ap_net["ch"],
            "ap": ap_iface,
            "portal": portal,
            "mode": "dual",
        }
        self.tasks.update(
            TASK_WIFI_EVIL,
            label=f"Dual Evil ({ap_net['essid'][:8]})",
            short_label="EVIL2",
            stop_fn=self._stop,
            open_fn=self._render_live,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        self._render_live()

        def _on_cred(line):
            self._creds_count += 1
            self.v.write_console(f"[!] CREDENTIAL: {line}")

        self.services.evil_twin.start_evil_twin_dual(
            ap_iface=ap_iface,
            mon1=mon1,
            mon2=mon2,
            ap_net=ap_net,
            target1=target1,
            target2=target2,
            portal_name=portal,
            on_output=self.v.write_console,
            on_cred=_on_cred,
        )

    def _render_live(self):
        info = self.state.get("evil_live_info") or {}
        pills = [
            (f"PORTAL: {info.get('portal', '?')}", COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY),
            (f"MODE: {info.get('mode', '?').upper()}", COLOR_BG_ELEVATED, COLOR_ACCENT_AMBER),
            (f"CREDS: {self._creds_count}", COLOR_ACCENT_CRIMSON_D, "#FFE4E6"),
        ]
        _shell, stop_btn, _console, _token = self.v.mount_live_run(
            title=info.get("title", "EVIL TWIN LIVE"),
            task_id=TASK_WIFI_EVIL,
            summary_title=f"SSID: {info.get('ssid', '?')}  (CH {info.get('ch', '?')})",
            summary_detail=f"AP: {info.get('ap', '?')} | Captive Portal + HTTP Listener",
            pills=pills,
            stop_label="STOP EVIL TWIN & RESTORE",
            on_stop=self._stop,
            on_hide=self.v.render,
            stripe=COLOR_ACCENT_CRIMSON,
        )
        self._stop_btn = stop_btn

    def _stop(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING & RESTORING...")
            self._stop_btn.set_disabled(True)
        self.tasks.update(TASK_WIFI_EVIL, atomic=True)
        self.v.write_console("[*] Stopping Evil Twin and restoring network...")

        def _stopper():
            try:
                self.services.evil_twin.stop_evil_twin()
                self.services.evil_twin.wait_until_stopped(timeout=25)
            finally:
                self.state.pop("mon_deauth", None)
                self.tasks.release(TASK_WIFI_EVIL)
                self.v.app.refresh_hud_now()
                self.v.run_on_ui(self.v.render)

        threading.Thread(target=_stopper, daemon=True).start()

    def _abort_setup(self):
        mons = [
            self.state.pop("mon_deauth", None),
            self.state.get("dual_evil", {}).pop("mon1", None),
            self.state.get("dual_evil", {}).pop("mon2", None),
        ]
        restore_wifi_async(
            self.v, mons, release_task_ids=[TASK_WIFI_EVIL], on_done=self.v.render
        )
