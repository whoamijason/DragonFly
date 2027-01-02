"""
dragonfly/ui/raspi/views/wifi/deauth_flow.py - Single & Dual-Band Deauth Attack flow.

Fixes the legacy Dual-Band Configure screen 320x240 overflow by running inside the
standardized scrollable ScreenShell, adds Tier-2 ArmedButton confirmation, and routes
all active transmissions through TaskCoordinator + LiveRunScreen.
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
    FONT_MICRO,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.wifi.common import (
    TASK_WIFI_DEAUTH,
    group_dual_band_pairs,
    restore_wifi_async,
    show_progress_screen,
    show_wifi_error,
)
from dragonfly.ui.raspi.widgets import (
    ArmedButton,
    EmptyState,
    InfoCard,
    NavRow,
    SegmentedToggle,
    TouchButton,
)


class WiFiDeauthFlow:
    """Modular sub-controller for Single-Band and Dual-Band Deauth Attacks."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._stop_btn = None

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    def start(self):
        if self.tasks.is_running(TASK_WIFI_DEAUTH) and self.state.get("deauth_active"):
            self._render_live()
            return

        shell, _token = self.v.mount_shell(
            title="DEAUTH ATTACK",
            on_back=self.v.render,
            right_pill="TX",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None

        NavRow(
            shell.content,
            text="Single-Band Deauth",
            subtitle="1 monitor radio (Broadcast or Client)",
            badge="1 PHY",
            stripe=COLOR_ACCENT_CRIMSON,
            height=40,
            disabled=blocked,
            command=self._single_start,
        ).pack(fill="x", padx=2, pady=(4, ROW_GAP))

        NavRow(
            shell.content,
            text="Dual-Band Deauth",
            subtitle="2 monitor radios on 2 channels simultaneously",
            badge="2 PHY",
            stripe=COLOR_ACCENT_AMBER,
            height=40,
            disabled=blocked,
            command=self._dual_start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    # ------------------------------------------------------------------
    # SINGLE-BAND DEAUTH
    # ------------------------------------------------------------------
    def _single_start(self):
        ifaces = get_monitor_interfaces(unique_phys=True)
        shell, _token = self.v.mount_shell(
            title="DEAUTH: IFACE",
            on_back=self.start,
            right_pill="1/4",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        if not ifaces:
            EmptyState(
                shell.content,
                title="No monitor-capable radios",
                detail="Attach a monitor-capable Wi-Fi adapter.",
            ).pack(fill="x")
            return

        for iface in ifaces:
            NavRow(
                shell.content,
                text=iface,
                badge="MON",
                stripe=COLOR_ACCENT_CRIMSON,
                height=ROW_H_COMPACT,
                command=lambda i=iface: self._single_scan(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_scan(self, iface: str):
        acq = self.tasks.acquire(
            task_id=TASK_WIFI_DEAUTH,
            label=f"Deauth Setup ({iface})",
            short_label="DEAUTH",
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
        self.state["deauth_active"] = False
        self.state["deauth_is_dual"] = False
        _shell, token = show_progress_screen(
            self.v,
            title="SCAN TARGETS",
            step_pill="2/4",
            heading=f"Enabling monitor on {iface}...",
            detail="Scanning targets for 15 seconds.",
            on_back=self._abort_and_restore,
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(iface)
                self.state["mon_iface"] = mon
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.tasks.update(TASK_WIFI_DEAUTH, atomic=False)
                self.v.run_on_ui(lambda: self._single_show_networks(networks), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_DEAUTH)
                show_wifi_error(self.v, "MONITOR ERROR", exc, self._single_start)

        threading.Thread(target=_worker, daemon=True).start()

    def _single_show_networks(self, networks):
        self.state["deauth_networks"] = networks or []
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
                command=lambda n=net: self._single_select_mode(n),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_select_mode(self, net: dict):
        self.state["target"] = net
        shell, _token = self.v.mount_shell(
            title="DEAUTH TARGET",
            on_back=lambda: self._single_show_networks(self.state.get("deauth_networks", [net])),
            right_pill="4/4",
            scrollable=True,
            show_active_task_pill=False,
        )
        NavRow(
            shell.content,
            text="Broadcast (All Clients)",
            subtitle="FF:FF:FF:FF:FF:FF",
            badge="ALL",
            variant="offensive",
            stripe=COLOR_ACCENT_CRIMSON,
            height=40,
            command=lambda: self._single_configure(net, "FF:FF:FF:FF:FF:FF"),
        ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

        NavRow(
            shell.content,
            text="Specific Client MAC",
            subtitle="Scan channel (10s) to pick 1 station",
            badge="STA",
            stripe=COLOR_ACCENT_STEEL,
            height=40,
            command=lambda: self._single_scan_clients(net),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_scan_clients(self, net: dict):
        self.tasks.update(TASK_WIFI_DEAUTH, atomic=True)
        _shell, token = show_progress_screen(
            self.v,
            title="TRACKING MACS",
            heading=f"Scanning stations on {net['essid']}",
            detail=f"Channel {net['ch']} (10s)...",
            on_back=lambda: self._single_select_mode(net),
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon = self.state.get("mon_iface")
                clients = self.services.wifi.scan_clients(mon, net["bssid"], net["ch"], duration=10)
                self.tasks.update(TASK_WIFI_DEAUTH, atomic=False)
                self.v.run_on_ui(lambda: self._single_show_clients(net, clients), token=token)
            except Exception as exc:
                self.tasks.update(TASK_WIFI_DEAUTH, atomic=False)
                show_wifi_error(self.v, "SCAN ERROR", exc, lambda: self._single_select_mode(net))

        threading.Thread(target=_worker, daemon=True).start()

    def _single_show_clients(self, net: dict, clients: list[str]):
        shell, _token = self.v.mount_shell(
            title="SELECT CLIENT",
            on_back=lambda: self._single_select_mode(net),
            right_pill=f"{len(clients)} STA",
            scrollable=True,
            max_items=60,
            show_active_task_pill=False,
        )
        if not clients:
            EmptyState(
                shell.content,
                title="No clients observed",
                detail="Use Broadcast mode or retry client scan.",
                action_text="USE BROADCAST",
                action_cmd=lambda: self._single_configure(net, "FF:FF:FF:FF:FF:FF"),
            ).pack(fill="x")
            return

        for mac in clients:
            NavRow(
                shell.content,
                text=mac,
                badge="STA",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                command=lambda m=mac: self._single_configure(net, m),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_configure(self, net: dict, client_mac: str):
        burst_state = {"val": "0"}
        shell, _token = self.v.mount_shell(
            title="CONFIRM DEAUTH",
            on_back=lambda: self._single_select_mode(net),
            scrollable=True,
            show_active_task_pill=False,
        )
        card = InfoCard(shell.content, title="DEAUTH PARAMETERS", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(2, 5))
        c_txt = "Broadcast (All)" if client_mac == "FF:FF:FF:FF:FF:FF" else client_mac
        tk.Label(
            card.body,
            text=f"AP: {net['essid']} (CH {net['ch']})\nClient: {c_txt}",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(0, 4))

        SegmentedToggle(
            card.body,
            options=[("Cont (0)", "0"), ("1 Burst (5)", "5"), ("3 Burst (15)", "15")],
            selected_value="0",
            on_change=lambda v: burst_state.__setitem__("val", v),
            height=28,
            accent=COLOR_ACCENT_CRIMSON,
        ).pack(fill="x")

        ArmedButton(
            shell.content,
            text="START DEAUTH ATTACK",
            confirm_text="CONFIRM DEAUTH TX",
            command=lambda: self._single_launch(net, client_mac, burst_state["val"]),
            variant="offensive",
            timeout_s=5,
            badge="TX",
            height=40,
        ).pack(fill="x", padx=2, pady=(2, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RESTORE",
            command=self._abort_and_restore,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _single_launch(self, net: dict, client: str, count: str):
        mon = self.state.get("mon_iface")
        self.state["deauth_active"] = True
        self.state["deauth_is_dual"] = False
        self.state["deauth_summary"] = (
            f"Deauth: {net['essid']} (CH {net['ch']})",
            f"Client: {client} | Burst: {'Continuous' if count == '0' else count}",
        )
        self.tasks.update(
            TASK_WIFI_DEAUTH,
            label=f"Deauth ({net['essid'][:10]})",
            short_label="DEAUTH",
            stop_fn=self._stop,
            open_fn=self._render_live,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        self._render_live()

        try:
            self.services.wifi.start_deauth_attack(
                mon_iface=mon,
                target_net=net,
                client_mac=client,
                count=count,
                on_output=self.v.write_console,
            )
        except Exception as exc:
            self.state["deauth_active"] = False
            show_wifi_error(self.v, "DEAUTH ERROR", exc, self._abort_and_restore)

    # ------------------------------------------------------------------
    # DUAL-BAND DEAUTH
    # ------------------------------------------------------------------
    def _dual_start(self):
        ifaces = get_monitor_interfaces(unique_phys=True)
        if len(ifaces) < 2:
            self.v.mount_message_screen(
                title="DUAL DEAUTH",
                heading="2 monitor radios required",
                body="Dual-band deauth requires 2 independent monitor-capable adapters.",
                on_back=self.start,
                stripe=COLOR_ACCENT_AMBER,
            )
            return

        self.state["dual_deauth"] = {"selected": [], "rows": {}}
        shell, _token = self.v.mount_shell(
            title="DUAL: 2 RADIOS",
            on_back=self.start,
            right_pill="0/2",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        for iface in ifaces:
            row = NavRow(
                shell.content,
                text=iface,
                badge="PICK",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                command=lambda i=iface, s=shell: self._dual_pick_iface(i, s),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
            self.state["dual_deauth"]["rows"][iface] = row

    def _dual_pick_iface(self, iface: str, shell):
        st = self.state["dual_deauth"]
        selected = st["selected"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)
        st["rows"][iface].set_disabled(True, badge=f"#{len(selected)}")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(selected)}/2")
        if len(selected) == 2:
            self._dual_scan(selected[0], selected[1])

    def _dual_scan(self, iface1: str, iface2: str):
        acq = self.tasks.acquire(
            task_id=TASK_WIFI_DEAUTH,
            label="Dual Deauth Setup",
            short_label="DEAUTH2",
            module_key="wifi",
            resources={RES_WIFI_RF, iface_resource(iface1), iface_resource(iface2)},
            open_fn=self.start,
            cancellable=False,
            atomic=True,
            show_in_topbar=False,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        self.state["dual_deauth"]["iface1"] = iface1
        self.state["dual_deauth"]["iface2"] = iface2
        self.state["deauth_is_dual"] = True
        self.state["deauth_active"] = False

        _shell, token = show_progress_screen(
            self.v,
            title="DUAL SCAN",
            heading=f"Enabling monitor on {iface1} & {iface2}...",
            detail="Scanning spectrum for 15 seconds.",
            on_back=self._abort_and_restore,
            back_locked=True,
            stripe=COLOR_ACCENT_CRIMSON,
        )

        def _worker():
            try:
                mon1 = self.services.wifi.enable_monitor_mode(iface1)
                mon2 = self.services.wifi.enable_monitor_mode(iface2)
                self.state["dual_deauth"]["mon1"] = mon1
                self.state["dual_deauth"]["mon2"] = mon2
                networks = self.services.wifi.scan_networks(mon1, duration=15)
                self.tasks.update(TASK_WIFI_DEAUTH, atomic=False)
                self.v.run_on_ui(lambda: self._dual_show_networks(networks), token=token)
            except Exception as exc:
                self.tasks.release(TASK_WIFI_DEAUTH)
                show_wifi_error(self.v, "MONITOR ERROR", exc, self._dual_start)

        threading.Thread(target=_worker, daemon=True).start()

    def _dual_show_networks(self, networks):
        dual_pairs, singles = group_dual_band_pairs(networks)
        self.state["dual_deauth"]["manual_selection"] = []
        self.state["dual_deauth"]["manual_rows"] = {}

        shell, _token = self.v.mount_shell(
            title="SELECT TARGETS",
            on_back=self._abort_and_restore,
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
                action_cmd=self._abort_and_restore,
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
                    command=lambda a=n1, b=n2: self._dual_configure(a, b),
                ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        if singles:
            tk.Label(
                shell.content, text="OTHER NETWORKS (PICK 2)", bg="#0A0A0C",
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
                    command=lambda n=net, s=shell: self._dual_add_manual(n, s),
                )
                row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
                self.state["dual_deauth"]["manual_rows"][net["bssid"]] = row

    def _dual_add_manual(self, net: dict, shell):
        st = self.state["dual_deauth"]
        manual = st.setdefault("manual_selection", [])
        if len(manual) >= 2 or any(n["bssid"] == net["bssid"] for n in manual):
            return
        manual.append(net)
        row = st["manual_rows"].get(net["bssid"])
        if row is not None:
            row.set_disabled(True, badge=f"#{len(manual)}")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(manual)}/2")
        if len(manual) == 2:
            self._dual_configure(manual[0], manual[1])

    def _dual_configure(self, net1: dict, net2: dict):
        burst_state = {"val": "0"}
        iface1 = self.state["dual_deauth"]["iface1"]
        iface2 = self.state["dual_deauth"]["iface2"]

        shell, _token = self.v.mount_shell(
            title="CONFIG DUAL TX",
            on_back=self._abort_and_restore,
            scrollable=True,
            show_active_task_pill=False,
        )
        card = InfoCard(shell.content, title="DUAL TARGET ASSIGNMENT", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text=(
                f"{net1['essid'][:14]} (CH {net1['ch']}) <- {iface1}\n"
                f"{net2['essid'][:14]} (CH {net2['ch']}) <- {iface2}"
            ),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(0, 4))

        SegmentedToggle(
            card.body,
            options=[("Cont (0)", "0"), ("Burst 5", "5"), ("Burst 15", "15")],
            selected_value="0",
            on_change=lambda v: burst_state.__setitem__("val", v),
            height=28,
            accent=COLOR_ACCENT_CRIMSON,
        ).pack(fill="x")

        ArmedButton(
            shell.content,
            text="START DUAL DEAUTH",
            confirm_text="CONFIRM DUAL TX",
            command=lambda: self._dual_launch(net1, net2, burst_state["val"]),
            variant="offensive",
            timeout_s=5,
            badge="2xTX",
            height=40,
        ).pack(fill="x", padx=2, pady=(2, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RESTORE",
            command=self._abort_and_restore,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _dual_launch(self, net1: dict, net2: dict, burst: str):
        mon1 = self.state["dual_deauth"]["mon1"]
        mon2 = self.state["dual_deauth"]["mon2"]
        self.state["deauth_active"] = True
        self.state["deauth_is_dual"] = True
        self.state["deauth_summary"] = (
            f"Dual Deauth ({'Cont' if burst == '0' else f'Burst {burst}'})",
            f"{net1['essid'][:12]}(CH{net1['ch']}) + {net2['essid'][:12]}(CH{net2['ch']})",
        )
        self.tasks.update(
            TASK_WIFI_DEAUTH,
            label="Dual Deauth",
            short_label="DEAUTH2",
            stop_fn=self._stop,
            open_fn=self._render_live,
            atomic=False,
            show_in_topbar=True,
            reset_timer=True,
        )
        self._render_live()

        try:
            self.services.wifi.start_dual_deauth(
                mon1, mon2, net1, net2, burst=burst, callback=self.v.write_console
            )
        except Exception as exc:
            self.state["deauth_active"] = False
            show_wifi_error(self.v, "DUAL DEAUTH ERROR", exc, self._abort_and_restore)

    def _render_live(self):
        s_title, s_detail = self.state.get("deauth_summary", ("Deauth Active", "Injecting 802.11 deauth frames"))
        _shell, stop_btn, _console, _token = self.v.mount_live_run(
            title="DEAUTH LIVE",
            task_id=TASK_WIFI_DEAUTH,
            summary_title=s_title,
            summary_detail=s_detail,
            stop_label="STOP DEAUTH & RESTORE",
            on_stop=self._stop,
            on_hide=self.v.render,
            stripe=COLOR_ACCENT_CRIMSON,
        )
        self._stop_btn = stop_btn

    def _stop(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING & RESTORING...")
            self._stop_btn.set_disabled(True)
        self.tasks.update(TASK_WIFI_DEAUTH, atomic=True)

        is_dual = bool(self.state.get("deauth_is_dual"))
        if is_dual:
            self.services.wifi.stop_dual_deauth()
            mons = [
                self.state.get("dual_deauth", {}).pop("mon1", None),
                self.state.get("dual_deauth", {}).pop("mon2", None),
            ]
        else:
            self.services.wifi.stop_deauth_attack()
            mons = [self.state.pop("mon_iface", None)]

        self.state["deauth_active"] = False
        restore_wifi_async(
            self.v, mons, release_task_ids=[TASK_WIFI_DEAUTH], on_done=self.v.render
        )

    def _abort_and_restore(self):
        mons = [
            self.state.pop("mon_iface", None),
            self.state.get("dual_deauth", {}).pop("mon1", None),
            self.state.get("dual_deauth", {}).pop("mon2", None),
        ]
        self.state["deauth_active"] = False
        restore_wifi_async(
            self.v, mons, release_task_ids=[TASK_WIFI_DEAUTH], on_done=self.v.render
        )
