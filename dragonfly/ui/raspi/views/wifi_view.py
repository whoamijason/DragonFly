"""
dragonfly/ui/raspi/views/wifi_view.py - Full WiFi auditing view for Raspberry Pi.
Restores all original options:
- Connected Clients (Single and Dual-Band with 30s passive enumeration)
- Handshake Capture (WPA/WPA2 with deauth injection)
- Evil Twin Attack (Single-Band and Dual-Band with 2 deauth interfaces + 1 AP)
- Deauth Attack (Single-Band and Dual-Band)
- Handshakes, Evil Twin, and Clients browsers
"""

import os
import time
import threading
import gc
import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame, FullKeyboard
from dragonfly.config import BASE_DIR_WIFI, BASE_DIR_EVIL, BASE_DIR_CLIENTS, BASE_DIR_WIFI_AUDIT
from dragonfly.core.wifi_interfaces import (
    build_internet_candidate,
    get_deauth_interfaces,
    get_evil_twin_ap_interfaces,
    get_internet_ap_interfaces,
    get_internet_scan_interface,
    get_internet_upstream_options,
    get_monitor_interfaces,
)
from dragonfly.services.wifi_audit_service import (
    format_network_compact,
    format_network_detail,
    format_summary,
)
from dragonfly.ui.raspi.theme import (
    COLOR_TEXT_SUCCESS,
    COLOR_TEXT_SECONDARY,
    COLOR_TEXT_WARNING
)


class WiFiView(BaseView):
    """
    Comprehensive touch-friendly wireless auditing view for 320x240 Raspberry Pi screen.
    """

    def __init__(self, app):
        super().__init__(app)
        self.wifi_state = {}
        self.handshake_iface_btns = []
        self.handshake_client_btns = []
        self.handshake_target_btns = []
        self.btn_handshake_finish = None
        self.client_iface_btns = []
        self.client_scan_btns = []
        self.deauth_iface_btns = []
        self.evil_ap_btns = []
        self.evil_deauth_btns = []
        self.btn_stop_client_enum = None
        self.btn_stop_dual = None
        self.btn_stop_deauth = None
        self.btn_stop_evil = None

    def render(self):
        """Main WiFi auditing menu with passive reconnaissance and offensive workflows."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="WIFI AUDIT", style='Title.TLabel').pack(pady=2)

        scroll_wifi = ScrollableFrame(self.main_frame, max_items=10)
        scroll_wifi.pack(fill='both', expand=True, padx=2, pady=2)

        options = [
            ("WiFi Reconnaissance", self._flow_audit_menu),
            ("Connected Clients", self._flow_client_list),
            ("Handshake Capture", self._flow_handshake_start),
            ("Evil Twin Attack", self._flow_evil_twin_start),
            ("Evil Twin + Internet", self._flow_internet_start),
            ("Deauth Attack", self._flow_deauth_menu),
            ("Browse Handshakes", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_WIFI, "Handshakes", self.render)),
            ("Browse Evil Twin", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_EVIL, "Evil Twin", self.render)),
            ("Browse Clients", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_CLIENTS, "Clients", self.render)),
            ("Browse WiFi Audits", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_WIFI_AUDIT, "WiFi Audits", self.render)),
        ]

        for text, cmd in options:
            scroll_wifi.add_button(text=text, command=cmd, style='Red.TButton', width=28)

        self.show_console(parent=scroll_wifi.scrollable_frame)

    # =========================================================================
    # 1. CONNECTED CLIENTS (SINGLE & DUAL-BAND)
    # =========================================================================
    def _flow_client_list(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="ENUMERATE CLIENTS", style='Title.TLabel').pack(pady=2)

        interfaces = get_monitor_interfaces(unique_phys=True)
        if not interfaces:
            ttk.Label(self.main_frame, text="No monitor-capable interfaces.", style='Dark.TLabel').pack(pady=10)
            self.show_console()
            return

        if len(interfaces) < 2:
            self._flow_client_single_select_iface(from_direct=True)
        else:
            scroll = ScrollableFrame(self.main_frame, max_items=10)
            scroll.pack(fill='both', expand=True, padx=2, pady=2)
            ttk.Label(scroll.scrollable_frame, text="Select mode:", style='Gray.TLabel').pack(pady=(0, 4))

            scroll.add_button(text="Single-band (1 Interface)", command=self._flow_client_single_select_iface, style='Red.TButton', width=28)
            scroll.add_button(text="Dual-band (2 Interfaces)", command=self._flow_client_dual_select_ifaces, style='Danger.TButton', width=28)
            self.show_console(parent=scroll.scrollable_frame)

    def _flow_client_single_select_iface(self, from_direct=False):
        self.clear_frame()
        self.add_back_button(self.render if from_direct else self._flow_client_list)
        ttk.Label(self.main_frame, text="SINGLE-BAND: IFACE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.client_iface_btns = []
        for iface in get_monitor_interfaces(unique_phys=True):
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_client_scan(i, mode='single'),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.client_iface_btns.append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_client_dual_select_ifaces(self):
        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="DUAL-BAND: IFACES", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        ttk.Label(scroll.scrollable_frame, text="Select 2 interfaces:", style='Gray.TLabel').pack(pady=(0, 4))

        self.wifi_state.setdefault("dual_client", {})["selected"] = []
        self.wifi_state["dual_client"]["btns"] = []

        for iface in get_monitor_interfaces(unique_phys=True):
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_client_dual_add(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.wifi_state["dual_client"]["btns"].append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_client_dual_add(self, iface):
        state = self.wifi_state["dual_client"]
        selected = state["selected"]
        if iface in selected:
            return
        selected.append(iface)

        for btn in state["btns"]:
            if btn.cget("text") == iface:
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])
                break

        if len(selected) == 2:
            self.write_console(f"[*] Selected interfaces: {selected[0]}, {selected[1]}")
            self._flow_client_scan(selected[0], iface_5g=selected[1], mode='dual')

    def _flow_client_scan(self, iface, iface_5g=None, mode='single'):
        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="SCANNING NETWORKS...", style='Title.TLabel').pack(pady=2)
        self.show_console()

        self.wifi_state["client_scan_mode"] = mode
        self.wifi_state["iface_2g"] = iface
        self.wifi_state["iface_5g"] = iface_5g

        def worker():
            try:
                mon_2g = self.services.wifi.enable_monitor_mode(iface)
                self.wifi_state["mon_iface_2g"] = mon_2g

                mon_5g = None
                if mode == 'dual' and iface_5g:
                    mon_5g = self.services.wifi.enable_monitor_mode(iface_5g)
                    self.wifi_state["mon_iface_5g"] = mon_5g

                self.run_on_ui(lambda: self.write_console("[*] Scanning spectrum (20s)..."))

                if mode == 'dual' and mon_5g:
                    unique_networks, iface_map = self.services.wifi.scan_networks_dual(mon_2g, mon_5g, duration=20)
                else:
                    networks = self.services.wifi.scan_networks(mon_2g, duration=20)
                    unique_networks = list({v['bssid']: v for v in networks}.values())
                    iface_map = {n['bssid']: mon_2g for n in unique_networks}

                self.run_on_ui(lambda: self._flow_client_show_networks(unique_networks, iface_map))
            except Exception as exc:
                self._flow_worker_error("MONITOR ERROR", exc, self._flow_client_list)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_client_show_networks(self, networks, iface_map):
        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="TARGET NETWORK", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack(pady=10)
            return

        mode = self.wifi_state.get("client_scan_mode", "single")
        scroll = ScrollableFrame(self.main_frame, max_items=80)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        if mode == 'dual':
            state = self.wifi_state["dual_client"]
            state["selected_networks"] = []
            state["network_btns"] = []

            self.lbl_dual_selected = ttk.Label(
                scroll.scrollable_frame,
                text="Selected: 0 of 2",
                style='Mono.TLabel',
                foreground=COLOR_TEXT_WARNING
            )
            self.lbl_dual_selected.pack(anchor='w', padx=5, pady=(5, 0))

            self.btn_dual_enum = ttk.Button(
                scroll.scrollable_frame,
                text="Start Dual Enumeration (2 nets)",
                style='Gray.TButton',
                command=self._flow_client_dual_start_enumeration,
                state='disabled'
            )
            self.btn_dual_enum.pack(pady=5, fill='x', padx=20)

            for net in sorted(networks, key=lambda x: (x.get('band_short', x.get('band', '')), x.get('essid', ''))):
                associated_mon = iface_map.get(net['bssid'])
                text = f"{net.get('essid', 'Hidden')} (Ch:{net['ch']}, {net.get('band_short', net.get('band', ''))})"
                btn = ttk.Button(
                    scroll.scrollable_frame,
                    text=text,
                    style='Gray.TButton',
                    command=lambda n=net, m=associated_mon: self._flow_client_dual_network_selected(n, m)
                )
                btn.pack(fill='x', padx=10, pady=3)
                state["network_btns"].append(btn)
        else:
            for net in sorted(networks, key=lambda x: (x.get('band_short', x.get('band', '')), x.get('essid', ''))):
                text = f"{net.get('essid', 'Hidden')} (Ch:{net['ch']}, {net.get('band_short', net.get('band', ''))})"
                associated_mon = iface_map.get(net['bssid'])
                scroll.add_button(
                    text=text,
                    command=lambda n=net, m=associated_mon: self._flow_client_select_target(n, m),
                    style='Gray.TButton',
                    width=28
                )

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_client_dual_network_selected(self, net, iface_mon):
        state = self.wifi_state["dual_client"]
        selected = state.setdefault("selected_networks", [])
        if any(n['bssid'] == net['bssid'] for n, _ in selected) or len(selected) >= 2:
            return
        selected.append((net, iface_mon))
        count = len(selected)
        if hasattr(self, 'lbl_dual_selected'):
            self.lbl_dual_selected.config(text=f"Selected: {count} of 2")
        self.write_console(f"[*] Network added: {net['essid']} ({net.get('band_short', net.get('band', ''))})")
        if count == 2:
            self.btn_dual_enum.config(style='Red.TButton', state='normal')

    def _flow_client_dual_start_enumeration(self):
        state = self.wifi_state["dual_client"]
        selected = state.get("selected_networks", [])
        if len(selected) != 2:
            self.write_console("[!] Select exactly 2 networks.")
            return

        self.btn_dual_enum.config(state='disabled', style='Gray.TButton')
        for btn in state.get("network_btns", []):
            btn.config(state='disabled')

        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="DUAL ENUMERATING (30s)...", style='Title.TLabel').pack(pady=5)

        scroll = ScrollableFrame(self.main_frame, max_items=5)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.btn_stop_client_enum = scroll.add_button(
            text="STOP ENUMERATION",
            command=self._flow_client_enum_stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)
        self.write_console("[*] Starting dual enumeration (30s)...")

        def worker():
            try:
                results = self.services.wifi.scan_clients_dual(selected, duration=30)
                self.services.wifi.save_client_results(results, is_dual=True)
                self.run_on_ui(lambda: self._flow_client_dual_show_results(results))
            except Exception as exc:
                self._flow_worker_error("ENUMERATION ERROR", exc, self._flow_client_list)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_client_dual_show_results(self, results):
        self.clear_frame()
        self.add_back_button(self._flow_client_restore)
        ttk.Label(self.main_frame, text="DUAL RESULTS", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=15)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        def action_save_restore():
            btn_save.config(style='Gray.TButton')
            btn_save.state(['disabled'])
            self._flow_client_restore()

        btn_save = scroll.add_button(text="Save and return to menu", command=action_save_restore, style='Red.TButton', width=28)
        self.show_console(parent=scroll.scrollable_frame)

        self.write_console("[+] Dual enumeration completed. Data saved to Results_Clients/")
        for net, macs in results:
            self.write_console(f"\n[+] {net['essid']} ({net.get('band_short', net.get('band', ''))}) - {len(macs)} clients")
            if macs:
                for mac in macs:
                    self.write_console(f"  -> {mac}")
            else:
                self.write_console("  -> (none)")
        gc.collect()

    def _flow_client_select_target(self, net, iface_mon):
        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="CONFIRM ENUMERATION", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        info = f"ESSID: {net['essid']}\nBSSID: {net['bssid']}\nChannel: {net['ch']} ({net.get('band_short', net.get('band', ''))})"
        ttk.Label(scroll.scrollable_frame, text=info, style='Mono.TLabel', justify='center').pack(pady=10)

        self.client_scan_btns = []
        btn_start = scroll.add_button(
            text="Start Enumeration (30s)",
            command=lambda: self._flow_client_start_enum(net, iface_mon),
            style='Red.TButton',
            width=28
        )
        if btn_start:
            self.client_scan_btns.append(btn_start)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_client_start_enum(self, net, iface_mon):
        self.clear_frame()
        self.add_back_button(self._flow_client_list)
        ttk.Label(self.main_frame, text="ENUMERATING CLIENTS...", style='Title.TLabel').pack(pady=5)

        scroll = ScrollableFrame(self.main_frame, max_items=5)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.btn_stop_client_enum = scroll.add_button(
            text="STOP ENUMERATION",
            command=self._flow_client_enum_stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)
        self.write_console("[*] Passively collecting MACs (30s)...")

        def worker():
            try:
                clients = self.services.wifi.scan_clients_passive(iface_mon, net['bssid'], net['ch'], duration=30)
                self.run_on_ui(lambda: self._flow_client_show_results(clients, net))
            except Exception as exc:
                self._flow_worker_error("ENUMERATION ERROR", exc, self._flow_client_list)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_client_show_results(self, clients, net):
        self.clear_frame()
        self.add_back_button(self._flow_client_restore)
        ttk.Label(self.main_frame, text="CLIENTS FOUND", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        if not clients:
            ttk.Label(scroll.scrollable_frame, text="0 clients detected.", style='Dark.TLabel').pack(pady=10)
        else:
            for mac in clients:
                scroll.add_button(text=f"{mac} (Detected)", command=lambda: None, style='Gray.TButton', width=28)

        def action_save_restore():
            btn_save.config(style='Gray.TButton')
            btn_save.state(['disabled'])
            try:
                res_dir = self.services.wifi.save_client_results((net, clients), is_dual=False)
                self.write_console(f"[+] Results saved to {res_dir}/")
            except Exception as e:
                self.write_console(f"[!] Error saving results: {e}")
            self._flow_client_restore()

        btn_save = scroll.add_button(text="Save and return", command=action_save_restore, style='Red.TButton', width=28)
        self.show_console(parent=scroll.scrollable_frame)
        self.write_console(f"[+] Total clients: {len(clients)}. Tap Save and return.")
        gc.collect()

    def _flow_client_enum_stop(self):
        self.write_console("\n[!] Aborting client enumeration...")
        if self.btn_stop_client_enum and self.btn_stop_client_enum.winfo_exists():
            self.btn_stop_client_enum.config(style='Gray.TButton')
            self.btn_stop_client_enum.state(['disabled'])
        self.services.wifi.stop_client_enum()
        self._flow_client_restore()

    def _flow_client_restore(self):
        self.write_console("[*] Stopping monitor mode and restoring network...")

        def worker():
            mons = [self.wifi_state.get("mon_iface_2g"), self.wifi_state.get("mon_iface_5g")]
            self.services.wifi.restore_wifi_system([m for m in mons if m])
            self.run_on_ui(self.render)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_worker_error(self, title, message, back_callback):
        """Displays a worker error without leaving the screen blocked."""
        message = str(message) or "Unknown error."

        def show():
            self.clear_frame()
            self.add_back_button(back_callback)
            ttk.Label(self.main_frame, text=title, style='Title.TLabel').pack(pady=2)
            ttk.Label(
                self.main_frame,
                text=message,
                style='Mono.TLabel',
                justify='left',
                wraplength=290,
            ).pack(padx=8, pady=10)
            self.show_console()
            self.write_console(f"[!] {message}")

        self.run_on_ui(show)

    # =========================================================================
    # 2. HANDSHAKE CAPTURE
    # =========================================================================
    def _flow_handshake_start(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="CAPTURE: Select IFace", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        interfaces = get_monitor_interfaces(unique_phys=True)
        if not interfaces:
            ttk.Label(scroll.scrollable_frame, text="No monitor-capable interfaces.", style='Dark.TLabel').pack()
            self.show_console(parent=scroll.scrollable_frame)
            return

        self.handshake_iface_btns = []
        for iface in interfaces:
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_handshake_scan_networks(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.handshake_iface_btns.append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_handshake_scan_networks(self, iface):
        for btn in getattr(self, 'handshake_iface_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        self.wifi_state["iface"] = iface
        self.write_console(f"[*] Preparing monitor mode on {iface}...")

        def worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(iface)
                self.wifi_state["mon_iface"] = mon
                self.run_on_ui(lambda: self.write_console(f"[*] Scanning 15s on {mon}..."))
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.run_on_ui(lambda: self._flow_handshake_show_networks(networks))
            except Exception as exc:
                self._flow_worker_error("MONITOR ERROR", exc, self._flow_handshake_start)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_handshake_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self._flow_handshake_start)
        ttk.Label(self.main_frame, text="SELECT NETWORK", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        for net in networks:
            text = f"{net['essid']} (CH:{net['ch']})"
            scroll.add_button(
                text=text,
                style='Gray.TButton',
                width=28,
                command=lambda n=net: self._flow_handshake_select_client(n)
            )

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_handshake_select_client(self, net):
        self.wifi_state["target"] = net
        self.wifi_state["handshake_capturing"] = False
        self.clear_frame()
        self.add_back_button(lambda: self._flow_handshake_show_networks([net]))
        ttk.Label(self.main_frame, text=f"SCANNING CLIENTS\n{net['essid']}", style='Title.TLabel', justify='center').pack(pady=10)
        self.show_console()
        self.write_console(f"[*] Capturing traffic from {net['essid']} for 10s...")

        def worker():
            mon = self.wifi_state["mon_iface"]
            try:
                clients = self.services.wifi.scan_clients(mon, net['bssid'], net['ch'], duration=10)
            except Exception as exc:
                self._flow_worker_error(
                    "SCAN ERROR",
                    exc,
                    lambda: self._flow_handshake_show_networks([net]),
                )
                return

            def on_back_handshake():
                if self.wifi_state.get("handshake_capturing"):
                    if self.wifi_state.get("handshake_finishing"):
                        return
                    self.wifi_state["handshake_finishing"] = True
                    self.wifi_state["handshake_capturing"] = False
                    self.write_console("[*] Stopping handshake capture...")

                    def cleanup_and_back():
                        try:
                            self.services.wifi.stop_handshake_capture()
                            self.write_console("[+] Handshake capture stopped.")
                        except Exception as e:
                            self.write_console(f"[!] Error stopping capture: {e}")
                        finally:
                            self.wifi_state["handshake_finishing"] = False
                            self.run_on_ui(lambda: self._flow_handshake_show_networks([net]))

                    threading.Thread(target=cleanup_and_back, daemon=True).start()
                    return

                self._flow_handshake_show_networks([net])

            def update_gui():
                self.clear_frame()
                self.add_back_button(on_back_handshake)
                ttk.Label(self.main_frame, text="CLIENTS FOUND", style='Title.TLabel').pack(pady=2)

                scroll = ScrollableFrame(self.main_frame, max_items=50)
                scroll.pack(fill='both', expand=True, padx=5, pady=2)

                self.handshake_client_btns = []
                self.handshake_target_btns = []

                # Finish Audit button: always enabled and visible
                btn_finish = scroll.add_button(text="FINISH AUDIT", style='Danger.TButton', width=28,
                                               command=self._flow_handshake_finish)
                self.btn_handshake_finish = btn_finish
                if btn_finish:
                    self.handshake_client_btns.append(btn_finish)

                # Broadcast option
                btn_broad = scroll.add_button(text="All (Broadcast)", style='Danger.TButton', width=28,
                                              command=lambda: self._flow_handshake_launch("FF:FF:FF:FF:FF:FF"))
                if btn_broad:
                    self.handshake_target_btns.append(btn_broad)
                    self.handshake_client_btns.append(btn_broad)

                # Detected clients
                for mac in clients:
                    btn = scroll.add_button(text=mac, style='Gray.TButton', width=28,
                                            command=lambda m=mac: self._flow_handshake_launch(m))
                    if btn:
                        self.handshake_target_btns.append(btn)
                        self.handshake_client_btns.append(btn)

                self.show_console(parent=scroll.scrollable_frame)
                gc.collect()

            self.run_on_ui(update_gui)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_handshake_launch(self, client_mac):
        if self.wifi_state.get("handshake_capturing"):
            return

        self.wifi_state["handshake_capturing"] = True

        # Disable client and broadcast buttons in gray so another client cannot be selected
        for btn in getattr(self, 'handshake_target_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        # The finish audit button must ALWAYS remain enabled
        if getattr(self, 'btn_handshake_finish', None) and self.btn_handshake_finish.winfo_exists():
            self.btn_handshake_finish.config(style='Danger.TButton')
            self.btn_handshake_finish.state(['!disabled'])

        net = self.wifi_state["target"]
        mon = self.wifi_state["mon_iface"]

        # Launch in background to avoid freezing the GUI during wait periods
        def launch_worker():
            try:
                session_dir = self.services.wifi.start_handshake_capture(
                    mon_iface=mon,
                    target_net=net,
                    client_mac=client_mac,
                    on_output=self.write_console
                )
                self.write_console(f"[+] Active capture saving to {session_dir}")
            except Exception as e:
                self.write_console(f"[!] Error starting capture: {e}")

        threading.Thread(target=launch_worker, daemon=True).start()

    def _flow_handshake_finish(self):
        # Prevent double taps while cleanup is in progress
        if self.wifi_state.get("handshake_finishing"):
            return
        self.wifi_state["handshake_finishing"] = True

        # Disable finish button to prevent double-click and provide immediate tactile feedback
        if getattr(self, 'btn_handshake_finish', None) and self.btn_handshake_finish.winfo_exists():
            self.btn_handshake_finish.config(style='Gray.TButton')
            self.btn_handshake_finish.state(['disabled'])

        # Ensure target buttons remain disabled in gray
        for btn in getattr(self, 'handshake_target_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        self.write_console("[*] Stopping handshake capture...")

        def cleanup():
            # stop_handshake_capture() waits on sudo/airodump-ng: never run on the Tkinter thread.
            try:
                self.services.wifi.stop_handshake_capture()
                self.write_console("[+] Handshake capture stopped. Restoring network...")
            except Exception as e:
                self.write_console(f"[!] Error stopping capture: {e}")

            try:
                mon = self.wifi_state.get("mon_iface")
                self.services.wifi.restore_wifi_system(mon)
            except Exception as e:
                self.write_console(f"[!] Error restoring network: {e}")
            finally:
                self.wifi_state["mon_iface"] = None
                self.wifi_state["handshake_capturing"] = False
                self.wifi_state["handshake_finishing"] = False
                self.run_on_ui(self.render)

        threading.Thread(target=cleanup, daemon=True).start()

    # =========================================================================
    # 3. EVIL TWIN ATTACK (SINGLE & DUAL-BAND)
    # =========================================================================
    def _flow_evil_twin_start(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="EVIL TWIN - AP IFace", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        interfaces = get_evil_twin_ap_interfaces()
        if not interfaces:
            ttk.Label(
                scroll.scrollable_frame,
                text="2 WiFi radios required:\none for AP and one for deauth.",
                style='Mono.TLabel',
                justify='center',
            ).pack(pady=10)
            self.show_console(parent=scroll.scrollable_frame)
            return

        self.evil_ap_btns = []
        for iface in interfaces:
            btn = scroll.add_button(
                text=f"AP: {iface}",
                command=lambda i=iface: self._flow_evil_twin_select_deauth(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.evil_ap_btns.append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_evil_twin_select_deauth(self, ap_iface):
        for btn in getattr(self, 'evil_ap_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        self.wifi_state["ap_iface"] = ap_iface
        self.clear_frame()
        self.add_back_button(self._flow_evil_twin_start)
        ttk.Label(self.main_frame, text="Deauth IFace", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.evil_deauth_btns = []
        deauth_ifaces = get_deauth_interfaces(ap_iface)
        if not deauth_ifaces:
            ttk.Label(
                scroll.scrollable_frame,
                text="No other monitor-capable radio\navailable for deauth.",
                style='Mono.TLabel',
                justify='center',
            ).pack(pady=10)
        for iface in deauth_ifaces:
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_evil_twin_scan(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.evil_deauth_btns.append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_evil_twin_scan(self, deauth_iface):
        for btn in getattr(self, 'evil_deauth_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        self.wifi_state["deauth_iface"] = deauth_iface
        self.write_console("[*] Preparing interfaces for Evil Twin...")

        def worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(deauth_iface)
                self.wifi_state["mon_deauth"] = mon
                self.run_on_ui(lambda: self.write_console(f"[*] Scanning networks on {mon}..."))
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.run_on_ui(lambda: self._flow_evil_twin_show_networks(networks))
            except Exception as exc:
                self._flow_worker_error(
                    "MONITOR ERROR",
                    exc,
                    self._flow_evil_twin_start,
                )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_evil_twin_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self._flow_evil_twin_start)
        ttk.Label(self.main_frame, text="TARGET NETWORK", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        for net in networks:
            scroll.add_button(
                text=f"{net['essid']} (CH:{net['ch']})",
                command=lambda n=net: self._flow_evil_twin_select_portal(n),
                style='Gray.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_evil_twin_select_portal(self, net):
        self.wifi_state["evil_target"] = net
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_show_networks([net]))
        ttk.Label(self.main_frame, text="CAPTIVE PORTAL", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        portals = self.services.evil_twin.list_portals()
        for p in portals:
            scroll.add_button(
                text=p,
                command=lambda portal=p: self._flow_evil_twin_deauth_mode(net, portal),
                style='Gray.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_evil_twin_deauth_mode(self, net, portal):
        self.wifi_state["portal_name"] = portal
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_select_portal(net))
        ttk.Label(self.main_frame, text="DEAUTH MODE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        scroll.add_button(
            text="Single-band Deauth",
            command=lambda: self._flow_evil_twin_single_mode(net, portal),
            style='Red.TButton',
            width=28
        )

        deauth_ifaces = get_deauth_interfaces(self.wifi_state.get("ap_iface", ""))
        if len(deauth_ifaces) >= 2:
            scroll.add_button(
                text="Dual-band Deauth",
                command=lambda: self._flow_evil_twin_dual_select_ifaces(net, portal),
                style='Danger.TButton',
                width=28
            )
        else:
            btn = ttk.Button(
                scroll.scrollable_frame,
                text="Dual-band Deauth (needs 2 radios)",
                style='Gray.TButton',
                state='disabled'
            )
            btn.pack(fill='x', padx=10, pady=4)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_evil_twin_single_mode(self, net, portal):
        self.wifi_state["evil_scan_pending"] = False
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_deauth_mode(net, portal))
        ttk.Label(self.main_frame, text="SINGLE DEAUTH MODE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        scroll.add_button(
            text="Broadcast (All)",
            command=lambda: self._flow_evil_twin_launch_single(net, portal, "broadcast"),
            style='Danger.TButton',
            width=28
        )
        scroll.add_button(
            text="Specific Client",
            command=lambda: self._flow_evil_twin_scan_clients(net, portal),
            style='Red.TButton',
            width=28
        )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_evil_twin_scan_clients(self, net, portal):
        """Scans associated clients on the target network in the background."""
        self.wifi_state["evil_scan_pending"] = True
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_cancel_client_scan(net, portal))
        ttk.Label(self.main_frame, text=f"SEARCHING CLIENTS\n{net['essid']}",
                  style='Title.TLabel', justify='center').pack(pady=10)
        self.show_console()
        self.write_console("[*] Tracking associated clients (10s)...")

        def worker():
            try:
                mon = self.wifi_state.get("mon_deauth")
                if not mon:
                    deauth_iface = self.wifi_state.get("deauth_iface")
                    if deauth_iface:
                        mon = self.services.wifi.enable_monitor_mode(deauth_iface)
                        self.wifi_state["mon_deauth"] = mon
                if not mon:
                    self.run_on_ui(lambda: self._flow_evil_twin_show_clients(
                        net, portal, [], error="No monitor-mode interface available."))
                    return
                clients = self.services.wifi.scan_clients(mon, net['bssid'], net['ch'], duration=10)
                self.run_on_ui(lambda: self._flow_evil_twin_show_clients(net, portal, clients))
            except Exception as exc:
                self._flow_worker_error(
                    "SCAN ERROR",
                    exc,
                    lambda: self._flow_evil_twin_single_mode(net, portal),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_evil_twin_cancel_client_scan(self, net, portal):
        """Aborts waiting for the scan and discards late results."""
        self.wifi_state["evil_scan_pending"] = False
        self._flow_evil_twin_single_mode(net, portal)

    def _flow_evil_twin_show_clients(self, net, portal, clients, error=None):
        """Displays detected MACs to choose the target for directed deauth."""
        if not self.wifi_state.get("evil_scan_pending"):
            # The operator left the scan screen: discard late results.
            return
        self.wifi_state["evil_scan_pending"] = False

        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_single_mode(net, portal))
        ttk.Label(self.main_frame, text="SELECT MAC", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        scroll.add_button(
            text="All (Broadcast)",
            command=lambda: self._flow_evil_twin_launch_single(net, portal, "broadcast"),
            style='Danger.TButton',
            width=28
        )

        if clients:
            for mac in clients:
                scroll.add_button(
                    text=mac,
                    command=lambda m=mac: self._flow_evil_twin_launch_single(net, portal, "directed", client_mac=m),
                    style='Gray.TButton',
                    width=28
                )
        else:
            scroll.add_button(
                text="Retry scan",
                command=lambda: self._flow_evil_twin_scan_clients(net, portal),
                style='Red.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)

        if error:
            self.write_console(f"[!] {error} Use Broadcast or retry scan.")
        elif clients:
            self.write_console(f"[+] Clients detected: {len(clients)}. Tap target MAC.")
        else:
            self.write_console("[!] No clients detected. Retry scan or use Broadcast.")

        gc.collect()

    def _flow_evil_twin_launch_single(self, net, portal, deauth_mode, client_mac=None):
        self.wifi_state["evil_scan_pending"] = False
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="EVIL TWIN ACTIVE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.btn_stop_evil = scroll.add_button(
            text="STOP EVIL TWIN",
            command=self._flow_evil_twin_stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

        ap_iface = self.wifi_state.get("ap_iface")
        mon_deauth = self.wifi_state.get("mon_deauth")
        if not ap_iface:
            self._flow_worker_error(
                "EVIL TWIN ERROR",
                "No AP interface selected.",
                self._flow_evil_twin_start,
            )
            return
        if not mon_deauth:
            self.write_console("[!] No monitor interface: AP will start without deauth.")

        if deauth_mode == "directed" and client_mac:
            self.write_console(f"[*] Directed deauth to client: {client_mac}")
        else:
            self.write_console("[*] Broadcast deauth mode (all clients).")

        def on_cred(line):
            self.write_console(f"[!] CREDENTIAL: {line}")

        self.services.evil_twin.start_evil_twin(
            ap_iface=ap_iface,
            mon_deauth=mon_deauth,
            target_net=net,
            portal_name=portal,
            deauth_mode=deauth_mode,
            client_mac=client_mac,
            on_output=self.write_console,
            on_cred=on_cred
        )

    def _flow_evil_twin_dual_select_ifaces(self, net, portal):
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_deauth_mode(net, portal))
        ttk.Label(self.main_frame, text="SELECT 2 DEAUTH IFACES", style='Title.TLabel').pack(pady=2)

        ap_iface = self.wifi_state.get("ap_iface")
        available_ifaces = get_deauth_interfaces(ap_iface) if ap_iface else []

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        ttk.Label(scroll.scrollable_frame, text="Select two interfaces:", style='Gray.TLabel').pack(pady=(0, 4))

        self.wifi_state.setdefault("dual_evil", {})["selected_ifaces"] = []
        self.wifi_state["dual_evil"]["iface_btns"] = {}

        for iface in available_ifaces:
            btn = ttk.Button(
                scroll.scrollable_frame,
                text=iface,
                style='Red.TButton',
                command=lambda i=iface: self._flow_evil_twin_dual_add_iface(i, net, portal)
            )
            btn.pack(fill='x', padx=10, pady=3)
            self.wifi_state["dual_evil"]["iface_btns"][iface] = btn

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_evil_twin_dual_add_iface(self, iface, net, portal):
        state = self.wifi_state["dual_evil"]
        selected = state["selected_ifaces"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)

        if iface in state["iface_btns"]:
            state["iface_btns"][iface].config(style='Gray.TButton', state='disabled')

        if len(selected) == 2:
            self.write_console(f"[*] Deauth interfaces: {selected[0]}, {selected[1]}")
            self._flow_evil_twin_dual_scan(net, portal, selected[0], selected[1])

    def _flow_evil_twin_dual_scan(self, net, portal, iface1, iface2):
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_dual_select_ifaces(net, portal))
        ttk.Label(self.main_frame, text="SCANNING NETWORKS...", style='Title.TLabel').pack(pady=2)
        self.show_console()

        self.wifi_state["dual_evil"]["deauth_iface1"] = iface1
        self.wifi_state["dual_evil"]["deauth_iface2"] = iface2

        def worker():
            try:
                mon1 = self.services.wifi.enable_monitor_mode(iface1)
                mon2 = self.services.wifi.enable_monitor_mode(iface2)
                self.wifi_state["dual_evil"]["mon1"] = mon1
                self.wifi_state["dual_evil"]["mon2"] = mon2

                self.run_on_ui(lambda: self.write_console(f"[*] Scanning with {mon1} (15s)..."))
                networks = self.services.wifi.scan_networks(mon1, duration=15)
                self.run_on_ui(lambda: self._flow_evil_twin_dual_show_networks(networks, net, portal))
            except Exception as exc:
                self._flow_worker_error(
                    "MONITOR ERROR",
                    exc,
                    lambda: self._flow_evil_twin_dual_select_ifaces(net, portal),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_evil_twin_dual_show_networks(self, networks, ap_net, portal):
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_dual_scan(
            ap_net, portal,
            self.wifi_state["dual_evil"]["deauth_iface1"],
            self.wifi_state["dual_evil"]["deauth_iface2"]
        ))
        ttk.Label(self.main_frame, text="SELECT TARGETS", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack()
            return

        groups = {}
        for n in networks:
            groups.setdefault(n['essid'].lower(), []).append(n)

        dual_pairs = []
        singles = []
        used = set()
        for essid_lower, items in groups.items():
            if len(items) >= 2:
                for i in range(len(items)):
                    for j in range(i + 1, len(items)):
                        if items[i]['ch'] != items[j]['ch']:
                            dual_pairs.append((items[i], items[j]))
                            used.add(items[i]['bssid'])
                            used.add(items[j]['bssid'])
            for item in items:
                if item['bssid'] not in used:
                    singles.append(item)

        scroll = ScrollableFrame(self.main_frame, max_items=80)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        if dual_pairs:
            ttk.Label(scroll.scrollable_frame, text="── Auto dual-band networks ──",
                      style='Mono.TLabel', foreground=COLOR_TEXT_SUCCESS).pack(anchor='w', padx=5, pady=(5, 2))
            for n1, n2 in dual_pairs:
                text = f"{n1['essid']}  (CH{n1['ch']} + CH{n2['ch']})"
                btn = ttk.Button(
                    scroll.scrollable_frame,
                    text=text,
                    style='Gray.TButton',
                    command=lambda n1=n1, n2=n2: self._flow_evil_twin_dual_launch(n1, n2, ap_net, portal)
                )
                btn.pack(fill='x', padx=10, pady=3)

        if singles:
            ttk.Label(scroll.scrollable_frame, text="── Other networks (pick 2) ──",
                      style='Mono.TLabel', foreground=COLOR_TEXT_SECONDARY).pack(anchor='w', padx=5, pady=(8, 2))
            self.wifi_state["dual_evil"]["manual_sel"] = []
            self.wifi_state["dual_evil"]["manual_btns"] = []
            for net in singles:
                btn = ttk.Button(
                    scroll.scrollable_frame,
                    text=f"{net['essid']} (CH{net['ch']})",
                    style='Gray.TButton',
                    command=lambda n=net: self._flow_evil_twin_dual_add_manual(n, ap_net, portal)
                )
                btn.pack(fill='x', padx=10, pady=2)
                self.wifi_state["dual_evil"]["manual_btns"].append(btn)

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_evil_twin_dual_add_manual(self, target_net, ap_net, portal):
        state = self.wifi_state["dual_evil"]
        manual = state.setdefault("manual_sel", [])
        if any(n['bssid'] == target_net['bssid'] for n in manual) or len(manual) >= 2:
            return
        manual.append(target_net)
        self.write_console(f"[*] Manual network added: {target_net['essid']} (CH{target_net['ch']})")
        if len(manual) == 2:
            self._flow_evil_twin_dual_launch(manual[0], manual[1], ap_net, portal)

    def _flow_evil_twin_dual_launch(self, target1, target2, ap_net, portal):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="DUAL EVIL TWIN ACTIVE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.btn_stop_evil = scroll.add_button(
            text="STOP DUAL ATTACK",
            command=self._flow_evil_twin_stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

        ap_iface = self.wifi_state.get("ap_iface")
        mon1 = self.wifi_state.get("dual_evil", {}).get("mon1")
        mon2 = self.wifi_state.get("dual_evil", {}).get("mon2")
        if not ap_iface or not mon1 or not mon2:
            self._flow_worker_error(
                "DUAL EVIL TWIN ERROR",
                "Missing AP or deauth interfaces.",
                self.render,
            )
            return

        def on_cred(line):
            self.write_console(f"[!] CREDENTIAL: {line}")

        self.services.evil_twin.start_evil_twin_dual(
            ap_iface=ap_iface,
            mon1=mon1,
            mon2=mon2,
            ap_net=ap_net,
            target1=target1,
            target2=target2,
            portal_name=portal,
            on_output=self.write_console,
            on_cred=on_cred
        )

    def _flow_evil_twin_stop(self):
        self.write_console("[*] Stopping Evil Twin and restoring network...")
        if self.btn_stop_evil and self.btn_stop_evil.winfo_exists():
            self.btn_stop_evil.config(style='Gray.TButton')
            self.btn_stop_evil.state(['disabled'])

        def stopper():
            self.services.evil_twin.stop_evil_twin()
            self.services.evil_twin.wait_until_stopped(timeout=25)
            self.run_on_ui(self.render)

        threading.Thread(target=stopper, daemon=True).start()

    # =========================================================================
    # 3b. EVIL TWIN + INTERNET (NAT)
    # =========================================================================
    @staticmethod
    def _internet_band_text(bands):
        bands = bands or {}
        if bands.get("2.4") and bands.get("5"):
            return "2.4/5G"
        if bands.get("5"):
            return "5G"
        return "2.4G"

    def _flow_internet_start(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="EVIL TWIN + INTERNET",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        interfaces = get_internet_ap_interfaces()
        if not interfaces:
            ttk.Label(
                scroll.scrollable_frame,
                text=("No free AP radio with Internet upstream.\n"
                      "Connect upstream via WiFi/Ethernet or add another adapter."),
                style='Mono.TLabel',
                justify='center',
                wraplength=290,
            ).pack(pady=10)
            self.show_console(parent=scroll.scrollable_frame)
            return

        ttk.Label(
            scroll.scrollable_frame,
            text=("Choose the radio that will broadcast the AP. Next pick\n"
                  "the upstream Internet interface.\n"
                  "Using the SSH interface as AP will drop remote access."),
            style='Gray.TLabel',
            justify='center',
            wraplength=290,
        ).pack(pady=(0, 4))

        for option in interfaces:
            ap_iface = option["ap_iface"]
            scroll.add_button(
                text=(f"AP: {ap_iface} "
                      f"({self._internet_band_text(option.get('bands'))})"),
                command=lambda i=ap_iface: self._flow_internet_select_upstream(i),
                style='Red.TButton',
                width=30,
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_select_upstream(self, ap_iface):
        self.wifi_state["inet_ap_iface"] = ap_iface
        self.clear_frame()
        self.add_back_button(self._flow_internet_start)
        ttk.Label(self.main_frame, text="INTERNET (UPSTREAM)",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        upstreams = get_internet_upstream_options(ap_iface)
        if not upstreams:
            ttk.Label(
                scroll.scrollable_frame,
                text=("No interface with Internet access for this AP.\n"
                      "Connect upstream or choose another AP radio."),
                style='Mono.TLabel',
                justify='center',
                wraplength=290,
            ).pack(pady=10)
            self.show_console(parent=scroll.scrollable_frame)
            return

        ttk.Label(
            scroll.scrollable_frame,
            text=f"Selected AP: {ap_iface}",
            style='Gray.TLabel',
            justify='center',
            wraplength=290,
        ).pack(pady=(0, 4))

        for upstream in upstreams:
            iface = upstream.get("iface", "?")
            ip = upstream.get("ip", "?")
            scroll.add_button(
                text=f"Internet: {iface} ({ip})",
                command=lambda u=upstream: self._flow_internet_select_roles(
                    ap_iface, u
                ),
                style='Red.TButton',
                width=30,
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_select_roles(self, ap_iface, upstream):
        candidate = build_internet_candidate(ap_iface, upstream)
        if not candidate:
            self._flow_worker_error(
                "INVALID COMBINATION",
                "AP and upstream cannot be the same interface or "
                "share a radio.",
                self._flow_internet_start,
            )
            return
        self.wifi_state["inet_candidate"] = candidate
        self._flow_internet_select_mode(candidate)

    def _flow_internet_select_mode(self, candidate):
        self.wifi_state["inet_candidate"] = candidate
        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_internet_select_upstream(candidate["ap_iface"])
        )
        ttk.Label(self.main_frame, text="DEAUTH MODE",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        upstream = candidate.get("upstream") or {}
        ttk.Label(
            scroll.scrollable_frame,
            text=f"AP {candidate['ap_iface']} | Internet {upstream.get('iface', '?')}",
            style='Gray.TLabel',
            justify='center',
            wraplength=290,
        ).pack(pady=(0, 4))

        scroll.add_button(
            text="No deauth (recommended)",
            command=lambda: self._flow_internet_ssid_mode(candidate, "none", []),
            style='Red.TButton',
            width=30,
        )

        monitors = candidate.get("monitor_ifaces") or []
        if monitors:
            scroll.add_button(
                text=f"Single deauth ({monitors[0]})",
                command=lambda: self._flow_internet_ssid_mode(
                    candidate, "single", monitors[:1]
                ),
                style='Danger.TButton',
                width=30,
            )
        else:
            ttk.Label(
                scroll.scrollable_frame,
                text="Single deauth: requires a free monitor radio.",
                style='Gray.TLabel',
                wraplength=290,
            ).pack(pady=2)

        if len(monitors) >= 2:
            scroll.add_button(
                text="Dual deauth (2 monitors)",
                command=lambda: self._flow_internet_ssid_mode(
                    candidate, "dual", monitors[:2]
                ),
                style='Danger.TButton',
                width=30,
            )
        else:
            ttk.Label(
                scroll.scrollable_frame,
                text="Dual deauth: requires 2 free monitor radios.",
                style='Gray.TLabel',
                wraplength=290,
            ).pack(pady=2)

        ttk.Label(
            scroll.scrollable_frame,
            text="With deauth, you must clone the target network's SSID.",
            style='Gray.TLabel',
            justify='center',
            wraplength=290,
        ).pack(pady=(4, 0))
        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_ssid_mode(self, candidate, mode, monitors):
        self.wifi_state["inet_mode"] = mode
        self.wifi_state["inet_monitors"] = list(monitors)
        self.clear_frame()
        self.add_back_button(lambda: self._flow_internet_select_mode(candidate))
        ttk.Label(self.main_frame, text="AP SSID",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        if mode == "none":
            scroll.add_button(
                text="Custom name",
                command=lambda: self._flow_internet_custom_ssid(
                    candidate, mode, monitors
                ),
                style='Red.TButton',
                width=30,
            )
            scroll.add_button(
                text="Clone scanned network",
                command=lambda: self._flow_internet_scan(
                    candidate, mode, monitors
                ),
                style='Danger.TButton',
                width=30,
            )
        else:
            ttk.Label(
                scroll.scrollable_frame,
                text=("Deauth only makes sense if the AP clones the network\n"
                      "whose clients are being disconnected."),
                style='Mono.TLabel',
                justify='center',
                wraplength=290,
            ).pack(pady=4)
            scroll.add_button(
                text="Clone target network",
                command=lambda: self._flow_internet_scan(
                    candidate, mode, monitors
                ),
                style='Danger.TButton',
                width=30,
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_cancel_scan(self, candidate, mode, monitors):
        """Returns to SSID selection while restoring the scan radio."""
        mon = self.wifi_state.pop("inet_scan_mon", None)
        temporary = bool(self.wifi_state.pop("inet_scan_temp", False))
        if not mon or not temporary:
            self._flow_internet_ssid_mode(candidate, mode, monitors)
            return

        self.write_console(f"[*] Restoring scan radio {mon}...")

        def worker():
            try:
                self.services.wifi.disable_monitor_mode(mon)
            except Exception as exc:
                self.write_console(f"[!] Could not restore {mon}: {exc}")
            self.run_on_ui(
                lambda: self._flow_internet_ssid_mode(candidate, mode, monitors)
            )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_internet_custom_ssid(self, candidate, mode, monitors):
        variable = tk.StringVar(value="")
        keyboard = FullKeyboard(
            self.app, variable, title="Custom SSID"
        )
        self.app.wait_window(keyboard)

        ssid = (variable.get() or "").strip()
        if not ssid or ssid == "CANCELLED":
            return
        try:
            ssid = self.services.evil_twin.validate_ssid(ssid)
        except ValueError as exc:
            self._flow_worker_error(
                "INVALID SSID",
                exc,
                lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
            )
            return

        self._flow_internet_select_band(candidate, mode, monitors, ssid)

    def _flow_internet_select_band(self, candidate, mode, monitors, ssid,
                                   deauth_targets=None):
        bands = candidate.get("bands") or {}
        options = [("2.4 GHz (CH 6)", 6)]
        if bands.get("5"):
            options.append(("5 GHz (CH 36)", 36))

        if len(options) == 1:
            ch = options[0][1]
            self._flow_internet_options(
                candidate, mode, monitors,
                {
                    "essid": ssid,
                    "ch": ch,
                    "band": "5 GHz" if ch > 14 else "2.4 GHz",
                    "band_short": "5GHz" if ch > 14 else "2.4GHz",
                },
                deauth_targets=deauth_targets,
            )
            return

        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_internet_cancel_scan(candidate, mode, monitors)
        )
        ttk.Label(self.main_frame, text="AP BAND",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        ttk.Label(
            scroll.scrollable_frame,
            text=f"SSID: {ssid}",
            style='Gray.TLabel',
            wraplength=290,
        ).pack(pady=(0, 4))
        for label, channel in options:
            scroll.add_button(
                text=label,
                command=lambda ch=channel: self._flow_internet_options(
                    candidate, mode, monitors,
                    {
                        "essid": ssid,
                        "ch": ch,
                        "band": "5 GHz" if ch > 14 else "2.4 GHz",
                        "band_short": "5GHz" if ch > 14 else "2.4GHz",
                    },
                    deauth_targets=deauth_targets,
                ),
                style='Red.TButton',
                width=30,
            )
        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_scan(self, candidate, mode, monitors,
                            deauth_targets=None, second_target=False):
        upstream = candidate.get("upstream") or {}
        scan_iface, temporary = get_internet_scan_interface(
            candidate["ap_iface"], monitors, upstream.get("iface")
        )
        if not scan_iface:
            self._flow_worker_error(
                "NO MONITOR RADIO",
                "No free monitor radio to scan. "
                "Use a custom SSID or add another adapter.",
                lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
            )
            return

        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_internet_cancel_scan(candidate, mode, monitors)
        )
        title = "SECOND NETWORK (DEAUTH)" if second_target else "SCANNING NETWORKS..."
        ttk.Label(self.main_frame, text=title, style='Title.TLabel').pack(pady=2)
        self.show_console()
        self.write_console(f"[*] Scanning with {scan_iface} (15s)...")

        def worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(scan_iface)
                self.wifi_state["inet_scan_mon"] = mon
                self.wifi_state["inet_scan_temp"] = bool(temporary)
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.run_on_ui(lambda: self._flow_internet_show_networks(
                    networks, candidate, mode, monitors,
                    temporary, deauth_targets, second_target,
                ))
            except Exception as exc:
                self._flow_worker_error(
                    "SCAN ERROR",
                    exc,
                    lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_internet_show_networks(self, networks, candidate, mode, monitors,
                                     temporary, deauth_targets=None,
                                     second_target=False):
        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_internet_cancel_scan(candidate, mode, monitors)
        )
        title = "SECOND NETWORK (DEAUTH)" if second_target else "NETWORK TO CLONE"
        ttk.Label(self.main_frame, text=title, style='Title.TLabel').pack(pady=2)

        valid_networks = [net for net in (networks or []) if str(net.get("essid") or "").strip()]
        if not valid_networks:
            ttk.Label(
                self.main_frame,
                text="No networks with visible SSID detected.",
                style='Dark.TLabel',
            ).pack(pady=6)
            self.show_console()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)
        for net in valid_networks:
            essid = str(net.get("essid") or "").strip()
            channel = net.get("ch", "?")
            scroll.add_button(
                text=f"{essid[:19]} (CH:{channel})",
                command=lambda n=net: self._flow_internet_target_selected(
                    n, candidate, mode, monitors,
                    temporary, deauth_targets, second_target,
                ),
                style='Gray.TButton',
                width=30,
            )
        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_internet_target_selected(self, net, candidate, mode, monitors,
                                       temporary, deauth_targets=None,
                                       second_target=False):
        original = dict(net)
        try:
            essid = self.services.evil_twin.validate_ssid(original.get("essid"))
        except ValueError as exc:
            self._flow_worker_error(
                "INVALID SSID", exc,
                lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
            )
            return

        if mode == "dual" and not second_target:
            self.wifi_state["inet_dual_first"] = original
            self._flow_internet_scan(
                candidate, mode, monitors,
                deauth_targets=[original], second_target=True,
            )
            return

        if mode == "dual":
            first = self.wifi_state.get("inet_dual_first") or original
            try:
                first_essid = self.services.evil_twin.validate_ssid(
                    first.get("essid")
                )
            except ValueError as exc:
                self._flow_worker_error(
                    "INVALID SSID", exc,
                    lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
                )
                return
            ap_source = dict(first)
            ap_source["essid"] = first_essid
            targets = [dict(first), dict(original)]
        elif mode == "single":
            ap_source = dict(original)
            ap_source["essid"] = essid
            targets = [dict(original)]
        else:
            ap_source = dict(original)
            ap_source["essid"] = essid
            targets = []

        ap_target = dict(ap_source)
        bands = candidate.get("bands") or {}
        channel = ap_source.get("ch") or 6
        try:
            channel = int(channel)
        except (TypeError, ValueError):
            channel = 6
        if channel > 14 and not bands.get("5"):
            self.write_console(
                f"[!] {candidate['ap_iface']} does not support 5 GHz; AP will use CH 6."
            )
            channel = 6
        elif 52 <= channel <= 144:
            self.write_console(
                "[!] Cloned DFS channel; AP will use CH 36 to avoid CAC."
            )
            channel = 36
        ap_target["ch"] = channel
        ap_target["band"] = "5 GHz" if channel > 14 else "2.4 GHz"
        ap_target["band_short"] = "5GHz" if channel > 14 else "2.4GHz"

        # If scanning used a temporary radio distinct from the AP, return it to NM.
        scan_mon = self.wifi_state.get("inet_scan_mon")
        if temporary and scan_mon and scan_mon != candidate["ap_iface"]:
            def restore_scan():
                try:
                    self.services.wifi.disable_monitor_mode(scan_mon)
                except Exception as exc:
                    self.write_console(f"[!] Could not restore {scan_mon}: {exc}")
                self.wifi_state["inet_scan_mon"] = None
                self.wifi_state["inet_scan_temp"] = False
                self.run_on_ui(lambda: self._flow_internet_options(
                    candidate, mode, monitors, ap_target,
                    deauth_targets=targets,
                ))
            self.write_console(f"[*] Restoring scan radio {scan_mon}...")
            threading.Thread(target=restore_scan, daemon=True).start()
            return

        self._flow_internet_options(
            candidate, mode, monitors, ap_target, deauth_targets=targets
        )

    def _flow_internet_options(self, candidate, mode, monitors, target,
                               deauth_targets=None):
        self.wifi_state["inet_target"] = target
        self.wifi_state["inet_deauth_targets"] = list(deauth_targets or [])
        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_internet_cancel_scan(candidate, mode, monitors)
        )
        ttk.Label(self.main_frame, text="CONFIRM EVIL TWIN",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        upstream = candidate.get("upstream") or {}
        deauth_text = {"none": "no deauth", "single": "single",
                       "dual": "dual"}.get(mode, mode)
        ttk.Label(
            scroll.scrollable_frame,
            text=(f"SSID: {target.get('essid')}\n"
                  f"AP: {candidate['ap_iface']}  CH: {target.get('ch')}\n"
                  f"Internet: {upstream.get('iface', '?')}\n"
                  f"Deauth: {deauth_text}"),
            style='Mono.TLabel',
            justify='left',
            wraplength=292,
        ).pack(anchor='w', padx=4, pady=3)

        capture = bool(self.wifi_state.get("inet_capture", False))
        capture_available = self.services.evil_twin.capture_available()
        if capture_available:
            scroll.add_button(
                text=f"PCAP capture: {'YES' if capture else 'NO'}",
                command=lambda: self._flow_internet_toggle_capture(
                    candidate, mode, monitors, target, deauth_targets
                ),
                style='Gray.TButton',
                width=30,
            )
        else:
            ttk.Label(
                scroll.scrollable_frame,
                text="PCAP capture: unavailable (install tcpdump).",
                style='Gray.TLabel',
                wraplength=290,
            ).pack(pady=2)

        scroll.add_button(
            text="START EVIL TWIN + INTERNET",
            command=lambda: self._flow_internet_launch(
                candidate, mode, monitors, target, deauth_targets, capture
            ),
            style='Danger.TButton',
            width=30,
        )
        ttk.Label(
            scroll.scrollable_frame,
            text=("Clients browse via NAT. HTTPS is not decrypted;\n"
                  "pcap capture only stores encrypted traffic."),
            style='Gray.TLabel',
            justify='center',
            wraplength=290,
        ).pack(pady=(4, 0))
        self.show_console(parent=scroll.scrollable_frame)

    def _flow_internet_toggle_capture(self, candidate, mode, monitors, target,
                                      deauth_targets):
        self.wifi_state["inet_capture"] = not bool(
            self.wifi_state.get("inet_capture", False)
        )
        self._flow_internet_options(
            candidate, mode, monitors, target, deauth_targets=deauth_targets
        )

    def _flow_internet_launch(self, candidate, mode, monitors, target,
                              deauth_targets, capture):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="EVIL TWIN + INTERNET",
                  style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        self.btn_stop_internet = scroll.add_button(
            text="STOP EVIL TWIN",
            command=self._flow_internet_stop,
            style='Danger.TButton',
            width=30,
        )
        self.show_console(parent=scroll.scrollable_frame)

        upstream = candidate.get("upstream") or {}
        self.write_console(
            f"[*] AP {candidate['ap_iface']} | Internet {upstream.get('iface', '?')} "
            f"| SSID {target.get('essid')} | Deauth {mode}"
        )

        def worker():
            actual_monitors = []
            try:
                for base in monitors:
                    actual_monitors.append(
                        self.services.wifi.enable_monitor_mode(base)
                    )
            except Exception as exc:
                self._flow_worker_error(
                    "MONITOR ERROR",
                    exc,
                    lambda: self._flow_internet_ssid_mode(candidate, mode, monitors),
                )
                return

            mon1 = actual_monitors[0] if actual_monitors else None
            mon2 = actual_monitors[1] if len(actual_monitors) > 1 else None
            self.services.evil_twin.start_internet_ap(
                ap_iface=candidate["ap_iface"],
                target_net=target,
                upstream_iface=upstream.get("iface"),
                deauth_mode=mode,
                mon_deauth=mon1,
                mon_deauth2=mon2,
                deauth_targets=deauth_targets,
                capture=bool(capture),
                on_output=self.write_console,
            )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_internet_stop(self):
        self.write_console("[*] Stopping Evil Twin + Internet...")
        if (getattr(self, "btn_stop_internet", None)
                and self.btn_stop_internet.winfo_exists()):
            self.btn_stop_internet.config(style='Gray.TButton')
            self.btn_stop_internet.state(['disabled'])

        def stopper():
            self.services.evil_twin.stop_evil_twin()
            self.services.evil_twin.wait_until_stopped(timeout=30)
            self.run_on_ui(self.render)

        threading.Thread(target=stopper, daemon=True).start()

    # =========================================================================
    # 4. DEAUTH ATTACK (SINGLE & DUAL-BAND)
    # =========================================================================
    def _flow_deauth_menu(self):
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="DEAUTH MENU", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        ttk.Label(scroll.scrollable_frame, text="Select mode:", style='Gray.TLabel').pack(pady=(0, 4))

        scroll.add_button(text="Single-band (1 Interface)", command=self._flow_deauth_single_start, style='Red.TButton', width=28)
        scroll.add_button(text="Dual-band (2 Interfaces)", command=self._flow_deauth_dual_start, style='Danger.TButton', width=28)

        self.show_console(parent=scroll.scrollable_frame)

    # --- SINGLE-BAND DEAUTH ---
    def _flow_deauth_single_start(self):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_menu)
        ttk.Label(self.main_frame, text="DEAUTH - IFace", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.deauth_iface_btns = []
        monitor_ifaces = get_monitor_interfaces(unique_phys=True)
        if not monitor_ifaces:
            ttk.Label(
                scroll.scrollable_frame,
                text="No monitor-capable interfaces.",
                style='Dark.TLabel',
            ).pack(pady=10)
        for iface in monitor_ifaces:
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_deauth_single_scan(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.deauth_iface_btns.append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_deauth_single_scan(self, iface):
        for btn in getattr(self, 'deauth_iface_btns', []):
            if btn and btn.winfo_exists():
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])

        self.wifi_state["iface"] = iface
        self.write_console(f"[*] Preparing monitor mode for Deauth on {iface}...")

        def worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(iface)
                self.wifi_state["mon_iface"] = mon
                self.run_on_ui(lambda: self.write_console("[*] Scanning targets..."))
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.run_on_ui(lambda: self._flow_deauth_single_show_networks(networks))
            except Exception as exc:
                self._flow_worker_error("MONITOR ERROR", exc, self._flow_deauth_single_start)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_deauth_single_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_single_start)
        ttk.Label(self.main_frame, text="SELECT NETWORK", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=50)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        for net in networks:
            text = f"{net['essid']} (CH:{net['ch']})"
            scroll.add_button(
                text=text,
                command=lambda n=net: self._flow_deauth_single_select_mode(n),
                style='Gray.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_deauth_single_select_mode(self, net):
        self.wifi_state["target"] = net
        self.clear_frame()
        self.add_back_button(self._flow_deauth_single_start)
        ttk.Label(self.main_frame, text="ATTACK MODE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        scroll.add_button(
            text="Broadcast (All)",
            command=lambda: self._flow_deauth_single_intensity("FF:FF:FF:FF:FF:FF"),
            style='Danger.TButton',
            width=28
        )
        scroll.add_button(
            text="Specific Client",
            command=lambda: self._flow_deauth_single_scan_clients(net),
            style='Red.TButton',
            width=28
        )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_deauth_single_scan_clients(self, net):
        self.clear_frame()
        self.add_back_button(lambda: self._flow_deauth_single_select_mode(net))
        ttk.Label(self.main_frame, text=f"TRACKING MACs\n{net['essid']}", style='Title.TLabel', justify='center').pack(pady=10)
        self.show_console()
        self.write_console("[*] Scanning active clients on channel (10s)...")

        def worker():
            mon = self.wifi_state["mon_iface"]
            try:
                clients = self.services.wifi.scan_clients(mon, net['bssid'], net['ch'], duration=10)
            except Exception as exc:
                self._flow_worker_error(
                    "SCAN ERROR",
                    exc,
                    lambda: self._flow_deauth_single_select_mode(net),
                )
                return

            def update_gui():
                self.clear_frame()
                self.add_back_button(lambda: self._flow_deauth_single_select_mode(net))
                ttk.Label(self.main_frame, text="SELECT CLIENT", style='Title.TLabel').pack(pady=2)

                scroll = ScrollableFrame(self.main_frame, max_items=50)
                scroll.pack(fill='both', expand=True, padx=5, pady=2)

                for mac in clients:
                    scroll.add_button(
                        text=mac,
                        command=lambda m=mac: self._flow_deauth_single_intensity(m),
                        style='Gray.TButton',
                        width=28
                    )

                self.show_console(parent=scroll.scrollable_frame)
                gc.collect()

            self.run_on_ui(update_gui)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_deauth_single_intensity(self, client):
        net = self.wifi_state["target"]
        self.clear_frame()
        self.add_back_button(self._flow_deauth_single_start)
        ttk.Label(self.main_frame, text="INTENSITY", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        for text, count in [("Continuous (0)", "0"), ("1 burst (5)", "5"), ("3 bursts (15)", "15")]:
            scroll.add_button(
                text=text,
                command=lambda n=net, c=client, cnt=count: self._flow_deauth_single_launch(n, c, cnt),
                style='Red.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_deauth_single_launch(self, net, client, count):
        mon = self.wifi_state["mon_iface"]
        self.clear_frame()
        self.add_back_button(lambda: self._flow_deauth_single_select_mode(net))
        ttk.Label(self.main_frame, text="DEAUTH IN PROGRESS", style='Title.TLabel').pack(pady=5)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        def stop():
            if self.btn_stop_deauth and self.btn_stop_deauth.winfo_exists():
                self.btn_stop_deauth.config(style='Gray.TButton')
                self.btn_stop_deauth.state(['disabled'])

            self.services.wifi.stop_deauth_attack()
            self.write_console("[+] Deauth attack stopped. Restoring network...")

            def restore():
                self.services.wifi.restore_wifi_system(self.wifi_state.get("mon_iface"))
                self.run_on_ui(self.render)

            threading.Thread(target=restore, daemon=True).start()

        self.btn_stop_deauth = scroll.add_button(
            text="STOP DEAUTH",
            command=stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

        try:
            self.services.wifi.start_deauth_attack(
                mon_iface=mon,
                target_net=net,
                client_mac=client,
                count=count,
                on_output=self.write_console
            )
        except Exception as exc:
            self._flow_worker_error(
                "DEAUTH ERROR",
                exc,
                lambda: self._flow_deauth_single_select_mode(net),
            )

    # --- DUAL-BAND DEAUTH ---
    def _flow_deauth_dual_start(self):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_menu)
        ttk.Label(self.main_frame, text="DUAL-BAND DEAUTH", style='Title.TLabel').pack(pady=2)

        interfaces = get_monitor_interfaces(unique_phys=True)
        if len(interfaces) < 2:
            ttk.Label(self.main_frame, text="2 monitor-capable radios are required.",
                      style='Dark.TLabel', foreground=COLOR_TEXT_WARNING).pack(pady=10)
            self.show_console()
            self.write_console("[!] Not enough monitor interfaces for dual attack.")
            return

        self.wifi_state.setdefault("dual_deauth", {})["selected"] = []
        self.wifi_state["dual_deauth"]["iface_btns"] = []

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        ttk.Label(scroll.scrollable_frame, text="Select TWO interfaces:", style='Gray.TLabel').pack(pady=(0, 4))
        for iface in interfaces:
            btn = scroll.add_button(
                text=iface,
                style='Red.TButton',
                width=28,
                command=lambda i=iface: self._flow_deauth_dual_select_iface(i)
            )
            if btn:
                self.wifi_state["dual_deauth"]["iface_btns"].append(btn)

        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_deauth_dual_select_iface(self, iface):
        state = self.wifi_state["dual_deauth"]
        selected = state["selected"]
        if iface in selected:
            return
        selected.append(iface)

        for btn in state["iface_btns"]:
            if btn.cget("text") == iface:
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])
                break

        if len(selected) == 2:
            self.write_console(f"[*] Selected interfaces: {selected[0]}, {selected[1]}")
            self._flow_deauth_dual_scan(selected[0], selected[1])

    def _flow_deauth_dual_scan(self, iface1, iface2):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_dual_start)
        ttk.Label(self.main_frame, text="SCANNING NETWORKS...", style='Title.TLabel').pack(pady=2)
        self.show_console()

        self.wifi_state["dual_deauth"]["iface1"] = iface1
        self.wifi_state["dual_deauth"]["iface2"] = iface2

        def worker():
            try:
                mon1 = self.services.wifi.enable_monitor_mode(iface1)
                mon2 = self.services.wifi.enable_monitor_mode(iface2)
                self.wifi_state["dual_deauth"]["mon1"] = mon1
                self.wifi_state["dual_deauth"]["mon2"] = mon2

                self.run_on_ui(lambda: self.write_console(f"[*] Scanning with {mon1} (15 s)..."))
                networks = self.services.wifi.scan_networks(mon1, duration=15)
                self.run_on_ui(lambda: self._flow_deauth_dual_show_networks(networks))
            except Exception as exc:
                self._flow_worker_error("MONITOR ERROR", exc, self._flow_deauth_dual_start)

        threading.Thread(target=worker, daemon=True).start()

    def _flow_deauth_dual_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_dual_start)
        ttk.Label(self.main_frame, text="SELECT TARGETS", style='Title.TLabel').pack(pady=2)

        if not networks:
            ttk.Label(self.main_frame, text="No networks detected.", style='Dark.TLabel').pack()
            return

        groups = {}
        for n in networks:
            groups.setdefault(n['essid'].lower(), []).append(n)

        dual_pairs = []
        singles = []
        used = set()
        for essid_lower, items in groups.items():
            if len(items) >= 2:
                for i in range(len(items)):
                    for j in range(i + 1, len(items)):
                        if items[i]['ch'] != items[j]['ch']:
                            dual_pairs.append((items[i], items[j]))
                            used.add(items[i]['bssid'])
                            used.add(items[j]['bssid'])
            for item in items:
                if item['bssid'] not in used:
                    singles.append(item)

        scroll = ScrollableFrame(self.main_frame, max_items=80)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        if dual_pairs:
            ttk.Label(scroll.scrollable_frame, text="── Detected dual-band networks ──",
                      style='Mono.TLabel', foreground=COLOR_TEXT_SUCCESS).pack(anchor='w', padx=5, pady=(5, 2))
            for net1, net2 in dual_pairs:
                text = f"{net1['essid']}  (CH{net1['ch']} + CH{net2['ch']})"
                btn = ttk.Button(
                    scroll.scrollable_frame,
                    text=text,
                    style='Gray.TButton',
                    command=lambda n1=net1, n2=net2: self._flow_deauth_dual_configure(n1, n2)
                )
                btn.pack(fill='x', padx=10, pady=3)

        if singles:
            ttk.Label(scroll.scrollable_frame, text="── Other available networks ──",
                      style='Mono.TLabel', foreground=COLOR_TEXT_SECONDARY).pack(anchor='w', padx=5, pady=(8, 2))
            for net in singles:
                text = f"{net['essid']}  (CH{net['ch']})"
                btn = ttk.Button(
                    scroll.scrollable_frame,
                    text=text,
                    style='Gray.TButton',
                    command=lambda n=net: self._flow_deauth_dual_add_manual(n)
                )
                btn.pack(fill='x', padx=10, pady=2)

        self.wifi_state["dual_deauth"]["manual_selection"] = []
        self.show_console(parent=scroll.scrollable_frame)
        gc.collect()

    def _flow_deauth_dual_add_manual(self, net):
        state = self.wifi_state["dual_deauth"]
        manual = state.setdefault("manual_selection", [])
        if len(manual) >= 2 or any(n['bssid'] == net['bssid'] for n in manual):
            return

        manual.append(net)
        self.write_console(f"[*] Manually selected: {net['essid']} (CH{net['ch']})")

        if len(manual) == 2:
            self._flow_deauth_dual_configure(manual[0], manual[1])

    def _flow_deauth_dual_configure(self, net1, net2):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_dual_start)
        ttk.Label(self.main_frame, text="CONFIGURE DUAL ATTACK", style='Title.TLabel').pack(pady=2)

        iface1 = self.wifi_state["dual_deauth"]["iface1"]
        iface2 = self.wifi_state["dual_deauth"]["iface2"]

        summary = (f"Dual attack:\n"
                   f"{net1['essid']} (CH {net1['ch']}) ← {iface1}\n"
                   f"{net2['essid']} (CH {net2['ch']}) ← {iface2}")
        ttk.Label(self.main_frame, text=summary, style='Mono.TLabel', justify='center').pack(pady=10)

        ttk.Label(self.main_frame, text="Packets per burst:", style='Gray.TLabel').pack(pady=(10, 2))
        burst_var = tk.StringVar(value="0")
        burst_menu = ttk.OptionMenu(self.main_frame, burst_var, "0",
                                    "Continuous (0)", "5", "15", style='Dark.TMenubutton')
        burst_menu.pack()

        def start():
            burst_str = burst_var.get()
            burst = "0" if burst_str == "Continuous (0)" else burst_str
            self._flow_deauth_dual_launch(net1, net2, burst)

        ttk.Button(self.main_frame, text="START DUAL ATTACK", style='Red.TButton',
                   command=start).pack(pady=15, fill='x', padx=30)

        self.show_console()
        gc.collect()

    def _flow_deauth_dual_launch(self, net1, net2, burst):
        mon1 = self.wifi_state["dual_deauth"]["mon1"]
        mon2 = self.wifi_state["dual_deauth"]["mon2"]

        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="DUAL ATTACK IN PROGRESS", style='Title.TLabel').pack(pady=5)

        scroll = ScrollableFrame(self.main_frame, max_items=5)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        def stop():
            if self.btn_stop_dual and self.btn_stop_dual.winfo_exists():
                self.btn_stop_dual.config(style='Gray.TButton')
                self.btn_stop_dual.state(['disabled'])

            self.services.wifi.stop_dual_deauth()
            self.write_console("[*] Dual attack stopped. Restoring interfaces...")

            def restore():
                self.services.wifi.restore_wifi_system([mon1, mon2])
                self.run_on_ui(self.render)

            threading.Thread(target=restore, daemon=True).start()

        self.btn_stop_dual = scroll.add_button(
            text="STOP DUAL DEAUTH",
            command=stop,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

        try:
            self.services.wifi.start_dual_deauth(mon1, mon2, net1, net2, burst=burst, callback=self.write_console)
        except Exception as exc:
            self._flow_worker_error("DUAL DEAUTH ERROR", exc, self._flow_deauth_dual_start)

    # =========================================================================
    # 8. WIFI RECONNAISSANCE (WIFI AUDIT 2.0 - V1)
    # =========================================================================
    def _ensure_audit_report_saved(self, force=False):
        """Ensures the current result exists in the audit directory."""
        result = self.wifi_state.get("audit_result") or {}
        networks = result.get("networks") or []
        if not networks:
            return result.get("session_dir", "")

        session_dir = result.get("session_dir")
        report_path = os.path.join(session_dir, "networks.json") if session_dir else ""
        if not force and report_path and os.path.isfile(report_path):
            return session_dir

        session_dir = self.services.wifi_audit.save_report(
            networks,
            result.get("summary"),
            session_dir=session_dir,
        )
        result["session_dir"] = session_dir
        self.wifi_state["audit_result"] = result
        return session_dir

    def _flow_audit_finish(self):
        """Stops the scan, saves collected data, and returns to the main WiFi menu."""
        if self.wifi_state.get("audit_finishing"):
            return
        self.wifi_state["audit_finishing"] = True
        self.wifi_state["audit_token"] = None
        self.write_console("[*] Finishing WiFi audit...")

        try:
            session_dir = self._ensure_audit_report_saved()
            if session_dir:
                self.write_console(f"[+] Results saved to {session_dir}")
        except Exception as exc:
            self.write_console(f"[!] Error saving results: {exc}")

        def cleanup():
            try:
                self.services.wifi_audit.cancel_scan()
                if not self.services.wifi_audit.wait_for_idle(timeout=15):
                    self.write_console("[!] Scan is still stopping.")
            except Exception as exc:
                self.write_console(f"[!] Error finishing audit: {exc}")
            finally:
                self.run_on_ui(self._finish_audit_return)

        threading.Thread(target=cleanup, daemon=True).start()

    def _finish_audit_return(self):
        self.wifi_state["audit_finishing"] = False
        self.wifi_state["audit_result"] = {}
        self.render()

    def _flow_audit_menu(self):
        """Passive reconnaissance menu: single-band or dual-band."""
        self.wifi_state["audit_token"] = None
        self.clear_frame()
        self.add_back_button(self.render)
        ttk.Label(self.main_frame, text="WIFI RECONNAISSANCE", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=8)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        scroll.add_button(
            text="Single-band (1 interface)",
            command=self._flow_audit_single_select_iface,
            style='Red.TButton',
            width=28
        )
        scroll.add_button(
            text="Dual-band (2 interfaces)",
            command=self._flow_audit_dual_select_ifaces,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

    def _flow_audit_single_select_iface(self):
        self.clear_frame()
        self.add_back_button(self._flow_audit_menu)
        ttk.Label(self.main_frame, text="SINGLE-BAND: IFACE", style='Title.TLabel').pack(pady=2)

        interfaces = get_monitor_interfaces(unique_phys=True)
        if not interfaces:
            ttk.Label(self.main_frame, text="No monitor-capable interfaces.", style='Dark.TLabel').pack(pady=10)
            self.show_console()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        ttk.Label(scroll.scrollable_frame, text="Select interface:", style='Gray.TLabel').pack(pady=(0, 4))

        for iface in interfaces:
            scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_audit_select_band(i),
                style='Red.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_audit_select_band(self, iface):
        self.clear_frame()
        self.add_back_button(self._flow_audit_single_select_iface)
        ttk.Label(self.main_frame, text=f"BAND: {iface}", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=8)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        ttk.Label(
            scroll.scrollable_frame,
            text="Auto does not filter the band and may take longer.",
            style='Gray.TLabel',
            wraplength=290,
            justify='center'
        ).pack(anchor='center', padx=6, pady=(0, 4))

        for label, band in (("2.4 GHz", "2.4"), ("5 GHz", "5"), ("Auto", None)):
            scroll.add_button(
                text=label,
                command=lambda b=band: self._flow_audit_scan(iface, band=b),
                style='Red.TButton',
                width=28
            )

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_audit_dual_select_ifaces(self):
        interfaces = get_monitor_interfaces(unique_phys=True)
        if len(interfaces) < 2:
            self.clear_frame()
            self.add_back_button(self._flow_audit_menu)
            ttk.Label(self.main_frame, text="DUAL-BAND", style='Title.TLabel').pack(pady=2)
            ttk.Label(
                self.main_frame,
                text="2 independent monitor-capable\nWiFi radios are required:\n"
                     "1 for 2.4 GHz and 1 for 5 GHz.",
                style='Mono.TLabel',
                justify='left',
                wraplength=290
            ).pack(padx=8, pady=10)
            self.show_console()
            return

        self.clear_frame()
        self.add_back_button(self._flow_audit_menu)
        ttk.Label(self.main_frame, text="DUAL-BAND: IFACES", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        ttk.Label(
            scroll.scrollable_frame,
            text="1st = 2.4 GHz | 2nd = 5 GHz\nSelect in that order.",
            style='Mono.TLabel',
            justify='center'
        ).pack(pady=(0, 4))

        self.wifi_state["audit_dual"] = {"selected": [], "btns": []}
        for iface in interfaces:
            btn = scroll.add_button(
                text=iface,
                command=lambda i=iface: self._flow_audit_dual_add(i),
                style='Red.TButton',
                width=28
            )
            if btn:
                self.wifi_state["audit_dual"]["btns"].append(btn)

        self.show_console(parent=scroll.scrollable_frame)

    def _flow_audit_dual_add(self, iface):
        state = self.wifi_state.get("audit_dual")
        if not state:
            return
        selected = state["selected"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)

        for btn in state["btns"]:
            if btn.cget("text") == iface:
                btn.config(style='Gray.TButton')
                btn.state(['disabled'])
                break

        if len(selected) == 2:
            self.write_console(f"[*] 2.4 GHz interface: {selected[0]}")
            self.write_console(f"[*] 5 GHz interface: {selected[1]}")
            self._flow_audit_scan(selected[0], band="2.4", iface_5g=selected[1])

    def _flow_audit_scan(self, iface, band=None, iface_5g=None):
        token = object()
        self.wifi_state["audit_token"] = token
        self.wifi_state["audit_result"] = {}
        self.clear_frame()
        self.add_back_button(self._flow_audit_menu)
        ttk.Label(self.main_frame, text="RECONNAISSANCE...", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=4)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)
        ttk.Label(
            scroll.scrollable_frame,
            text="Passive scan: no traffic is injected.\nThe interface is restored when finished.",
            style='Gray.TLabel',
            justify='center',
            wraplength=290
        ).pack(anchor='center', padx=6, pady=(2, 4))
        scroll.add_button(
            text="FINISH AUDIT",
            command=self._flow_audit_finish,
            style='Danger.TButton',
            width=28
        )
        self.show_console(parent=scroll.scrollable_frame)

        def worker():
            try:
                if iface_5g:
                    result = self.services.wifi_audit.scan_dual(
                        iface, iface_5g, duration=20, on_output=self.write_console
                    )
                else:
                    result = self.services.wifi_audit.scan_single(
                        iface, duration=20, band=band, on_output=self.write_console
                    )
                self.run_on_ui(
                    lambda: self._flow_audit_show_networks(result)
                    if self.wifi_state.get("audit_token") is token else None
                )
            except Exception as exc:
                message = str(exc)
                self.run_on_ui(
                    lambda e=message: self._flow_audit_error(e)
                    if self.wifi_state.get("audit_token") is token else None
                )

        threading.Thread(target=worker, daemon=True).start()

    def _flow_audit_show_networks(self, result):
        result = result or {}
        self.wifi_state["audit_result"] = result
        networks = result.get("networks", [])
        summary = result.get("summary", {})
        session_dir = result.get("session_dir", "")

        self.clear_frame()
        self.add_back_button(self._flow_audit_menu)
        ttk.Label(self.main_frame, text=f"DETECTED NETWORKS ({len(networks)})", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=80)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)

        ttk.Label(
            scroll.scrollable_frame,
            text=format_summary(summary),
            style='Gray.TLabel',
            justify='center',
            wraplength=290
        ).pack(anchor='center', padx=6, pady=(2, 4))

        scroll.add_button(
            text="FINISH AUDIT",
            command=self._flow_audit_finish,
            style='Danger.TButton',
            width=28
        )

        if not networks:
            ttk.Label(
                scroll.scrollable_frame,
                text="No networks detected in range.",
                style='Dark.TLabel'
            ).pack(pady=10)
        else:
            for net in networks:
                score = int(net.get("honeypot_score") or 0)
                if score >= 50:
                    style = 'Red.TButton'
                elif score >= 25:
                    style = 'Danger.TButton'
                else:
                    style = 'Gray.TButton'
                scroll.add_button(
                    text=format_network_compact(net),
                    command=lambda n=net: self._flow_audit_detail(n),
                    style=style,
                    width=28
                )

        self.show_console(parent=scroll.scrollable_frame)
        if session_dir:
            self.write_console(f"[+] Report: {session_dir}")
        gc.collect()

    def _flow_audit_detail(self, net):
        try:
            session_dir = self._ensure_audit_report_saved(force=True)
        except Exception as exc:
            session_dir = ""
            self.write_console(f"[!] Error saving results: {exc}")

        self.clear_frame()
        self.add_back_button(
            lambda: self._flow_audit_show_networks(self.wifi_state.get("audit_result", {}))
        )
        ttk.Label(
            self.main_frame,
            text=str(net.get("essid", "Detail"))[:22],
            style='Title.TLabel'
        ).pack(pady=2)

        scroll = ScrollableFrame(self.main_frame, max_items=8)
        scroll.pack(fill='both', expand=True, padx=5, pady=2)
        ttk.Label(
            scroll.scrollable_frame,
            text=format_network_detail(net),
            style='Mono.TLabel',
            justify='left',
            wraplength=292
        ).pack(anchor='w', padx=5, pady=3)
        if session_dir:
            ttk.Label(
                scroll.scrollable_frame,
                text=f"Saved: {os.path.basename(session_dir)}",
                style='Gray.TLabel',
                justify='left',
                wraplength=292
            ).pack(anchor='w', padx=5, pady=(0, 3))
        gc.collect()

    def _flow_audit_error(self, message):
        self.clear_frame()
        self.add_back_button(self._flow_audit_menu)
        ttk.Label(self.main_frame, text="RECONNAISSANCE ERROR", style='Title.TLabel').pack(pady=2)
        ttk.Label(
            self.main_frame,
            text=str(message),
            style='Mono.TLabel',
            justify='left',
            wraplength=290
        ).pack(padx=8, pady=10)
        self.show_console()
        self.write_console(f"[!] {message}")
