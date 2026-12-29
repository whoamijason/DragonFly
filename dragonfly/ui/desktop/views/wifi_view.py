"""
dragonfly/ui/desktop/views/wifi_view.py - Comprehensive wireless auditing view for Desktop.
Controls monitor mode, Handshake capture, Rogue AP Evil Twin, and Deauth testing.
"""

import os
import threading
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    COLOR_BTN_DISABLED,
    COLOR_TEXT_TERMINAL,
)
from dragonfly.config import BASE_DIR_WIFI, BASE_DIR_EVIL, BASE_DIR_CLIENTS, BASE_DIR_WIFI_AUDIT
from dragonfly.core.hardware import get_wifi_interfaces
from dragonfly.services.wifi_audit_service import (
    format_network_detail,
    format_network_line,
    format_summary,
)


class WiFiView(BaseView):
    """
    Controller and visual views for 802.11 wireless inspection and auditing.
    """

    def __init__(self, app):
        super().__init__(app)
        self.wifi_state = {}
        self.btn_stop_evil = None
        self.btn_stop_deauth = None

    def render(self):
        """Main wireless audit menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="WIRELESS AUDIT (WIFI)",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(10, 15))

        interfaces = get_wifi_interfaces()
        if not interfaces:
            ctk.CTkLabel(self.main_frame, text="No wireless Wi-Fi interfaces detected.",
                         text_color="#aaaaaa").pack(pady=20)
            return

        if "iface" not in self.wifi_state or self.wifi_state["iface"] not in interfaces:
            self.wifi_state["iface"] = interfaces[0]

        sel_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        sel_frame.pack(pady=5)
        ctk.CTkLabel(sel_frame, text="Wi-Fi Interface: ").pack(side="left")

        var_iface = ctk.StringVar(value=self.wifi_state["iface"])

        def on_change_iface(val):
            self.wifi_state["iface"] = val

        ctk.CTkOptionMenu(
            sel_frame,
            variable=var_iface,
            values=interfaces,
            command=on_change_iface,
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(side="left")

        # Main actions
        buttons = [
            ("WiFi Reconnaissance (Passive)", self._flow_audit_start, COLOR_BTN_RED),
            ("Enable / Disable Monitor Mode", self._toggle_monitor_mode, COLOR_BTN_RED),
            ("Handshake Capture (WPA/WPA2)", self._flow_handshake_start, COLOR_BTN_RED),
            ("Evil Twin Audit (Captive Portal)", self._flow_evil_twin_start, COLOR_BTN_DANGER),
            ("Deauthentication Test (Deauth)", self._flow_deauth_start, COLOR_BTN_RED),
            ("Browse Captured Handshakes", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_WIFI, "Handshakes", self.render), COLOR_BTN_GRAY),
            ("Browse Evil Twin Credentials", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_EVIL, "Evil Twin", self.render), COLOR_BTN_GRAY),
            ("Browse Connected Clients", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_CLIENTS, "Clients", self.render), COLOR_BTN_GRAY),
            ("Browse WiFi Audits", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_WIFI_AUDIT, "WiFi Audits", self.render), COLOR_BTN_GRAY)
        ]

        for label, cmd, color in buttons:
            ctk.CTkButton(
                self.main_frame,
                text=label,
                fg_color=color,
                hover_color=COLOR_BTN_HOVER if color == COLOR_BTN_RED else (COLOR_BTN_DANGER_HOVER if color == COLOR_BTN_DANGER else COLOR_BTN_GRAY_HOVER),
                width=350,
                height=40,
                command=cmd
            ).pack(pady=5)

        self.show_console()

    # -------------------------------------------------------------
    # MONITOR MODE
    # -------------------------------------------------------------
    def _toggle_monitor_mode(self):
        iface = self.wifi_state.get("iface")
        if not iface:
            return

        mon = self.wifi_state.get("mon_iface")
        if not mon:
            self.write_console(f"[*] Enabling monitor mode on {iface}...")
            mon_res = self.services.wifi.enable_monitor_mode(iface)
            self.wifi_state["mon_iface"] = mon_res
            self.write_console(f"[+] Monitor mode active on {mon_res}.")
        else:
            self.write_console(f"[*] Disabling monitor mode on {mon}...")
            self.services.wifi.disable_monitor_mode(mon)
            self.wifi_state["mon_iface"] = None
            self.write_console("[+] Monitor mode disabled. NetworkManager restarted.")

    # -------------------------------------------------------------
    # FLOW: HANDSHAKE CAPTURE
    # -------------------------------------------------------------
    def _flow_handshake_start(self):
        iface = self.wifi_state.get("iface")
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SCANNING NEARBY NETWORKS (15s)...",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=20)
        self.show_console()
        self.write_console(f"[*] Starting monitor mode and scan on {iface}...")

        def worker():
            mon = self.services.wifi.enable_monitor_mode(iface)
            self.wifi_state["mon_iface"] = mon
            self.write_console(f"[*] Scanning 15s on {mon}...")
            networks = self.services.wifi.scan_networks(mon, duration=15)
            self.run_on_ui(lambda: self._flow_handshake_show_networks(networks))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_handshake_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SELECT TARGET NETWORK", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        if not networks:
            ctk.CTkLabel(self.main_frame, text="No wireless networks detected in range.", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for net in networks:
            text = f"CH {net['ch']} | {net['bssid']} | {net['essid']}"
            ctk.CTkButton(
                frame,
                text=text,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda n=net: self._flow_handshake_scan_clients(n)
            ).pack(fill="x", pady=3)

    def _flow_handshake_scan_clients(self, net):
        self.wifi_state["target"] = net
        self.clear_frame()
        self.add_back_button(lambda: self._flow_handshake_start())
        ctk.CTkLabel(self.main_frame, text=f"SCANNING CLIENTS\n{net['essid']}", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)
        self.show_console()
        self.write_console(f"[*] Capturing traffic from {net['essid']} ({net['bssid']}) for 10s...")

        def worker():
            mon = self.wifi_state["mon_iface"]
            clients = self.services.wifi.scan_clients(mon, net['bssid'], net['ch'], duration=10)
            self.run_on_ui(lambda: self._flow_handshake_show_clients(clients))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_handshake_show_clients(self, clients):
        net = self.wifi_state["target"]
        self.clear_frame()
        self.add_back_button(lambda: self._flow_handshake_start())
        ctk.CTkLabel(self.main_frame, text=f"CLIENTS DETECTED ON {net['essid']}", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        ctk.CTkButton(
            frame,
            text="FINISH AUDIT & RESTORE NETWORK",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            command=self._flow_handshake_finish
        ).pack(fill="x", pady=5)

        ctk.CTkButton(
            frame,
            text="All (Broadcast - Deauthenticate all)",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            command=lambda: self._flow_handshake_launch_attack("FF:FF:FF:FF:FF:FF")
        ).pack(fill="x", pady=5)

        for client in clients:
            ctk.CTkButton(
                frame,
                text=f"Client: {client}",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                command=lambda mac=client: self._flow_handshake_launch_attack(mac)
            ).pack(fill="x", pady=3)

        self.show_console()

    def _flow_handshake_launch_attack(self, client_mac):
        net = self.wifi_state["target"]
        mon = self.wifi_state["mon_iface"]
        self.services.wifi.start_handshake_capture(
            mon_iface=mon,
            target_net=net,
            client_mac=client_mac,
            on_output=self.write_console
        )

    def _flow_handshake_finish(self):
        mon = self.wifi_state.get("mon_iface")
        self.write_console("[*] Finishing Handshake audit and restoring interfaces...")
        self.services.wifi.stop_handshake_audit(mon)
        self.wifi_state["mon_iface"] = None
        self.write_console("[+] Interfaces restored.")
        self.render()

    # -------------------------------------------------------------
    # FLOW: EVIL TWIN
    # -------------------------------------------------------------
    def _flow_evil_twin_start(self):
        interfaces = get_wifi_interfaces()
        if len(interfaces) < 2:
            self.clear_frame()
            self.add_back_button(self.render)
            ctk.CTkLabel(self.main_frame, text="EVIL TWIN AUDIT", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=10)
            ctk.CTkLabel(self.main_frame, text="At least 2 Wi-Fi interfaces are required:\n1 to broadcast the Access Point (AP)\n1 for client deauthentication.",
                         text_color="#ff4d4d", font=ctk.CTkFont(size=14)).pack(pady=20)
            return

        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="EVIL TWIN: INTERFACE SELECTION", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        ctk.CTkLabel(self.main_frame, text="1. Select adapter to broadcast the Rogue AP:").pack(pady=5)
        ap_var = ctk.StringVar(value=interfaces[0])
        ctk.CTkOptionMenu(self.main_frame, variable=ap_var, values=interfaces, fg_color=COLOR_BTN_RED).pack(pady=5)

        ctk.CTkLabel(self.main_frame, text="2. Select adapter for Deauthentication:").pack(pady=5)
        deauth_ifaces = [i for i in interfaces if i != interfaces[0]] or interfaces
        deauth_var = ctk.StringVar(value=deauth_ifaces[0])
        ctk.CTkOptionMenu(self.main_frame, variable=deauth_var, values=deauth_ifaces, fg_color=COLOR_BTN_RED).pack(pady=5)

        def proceed():
            self.wifi_state["ap_iface"] = ap_var.get()
            self.wifi_state["deauth_iface"] = deauth_var.get()
            self._flow_evil_twin_scan()

        ctk.CTkButton(self.main_frame, text="Continue to Scan", fg_color=COLOR_BTN_DANGER, height=40, command=proceed).pack(pady=20)

    def _flow_evil_twin_scan(self):
        deauth_iface = self.wifi_state["deauth_iface"]
        self.clear_frame()
        self.add_back_button(self._flow_evil_twin_start)
        ctk.CTkLabel(self.main_frame, text="SCANNING NETWORKS TO CLONE (15s)...", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=20)
        self.show_console()

        def worker():
            mon = self.services.wifi.enable_monitor_mode(deauth_iface)
            self.wifi_state["mon_deauth"] = mon
            networks = self.services.wifi.scan_networks(mon, duration=15)
            self.run_on_ui(lambda: self._flow_evil_twin_show_networks(networks))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_evil_twin_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self._flow_evil_twin_start)
        ctk.CTkLabel(self.main_frame, text="SELECT NETWORK TO CLONE", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for net in networks:
            text = f"CH {net['ch']} | {net['bssid']} | {net['essid']}"
            ctk.CTkButton(
                frame,
                text=text,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda n=net: self._flow_evil_twin_select_portal(n)
            ).pack(fill="x", pady=3)

    def _flow_evil_twin_select_portal(self, net):
        self.wifi_state["evil_target"] = net
        self.clear_frame()
        self.add_back_button(self._flow_evil_twin_scan)
        ctk.CTkLabel(self.main_frame, text="SELECT CAPTIVE PORTAL", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        portals = self.services.evil_twin.list_portals()
        if not portals:
            ctk.CTkLabel(self.main_frame, text="No portals found in evil_portals/ with index.html", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for p in portals:
            ctk.CTkButton(
                frame,
                text=f"🌐 Portal: {p}",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda portal_name=p: self._flow_evil_twin_select_deauth_mode(net, portal_name)
            ).pack(fill="x", pady=3)

    def _flow_evil_twin_select_deauth_mode(self, net, portal_name):
        self.wifi_state["evil_scan_pending"] = False
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_select_portal(net))
        ctk.CTkLabel(self.main_frame, text="DEAUTHENTICATION MODE", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        ctk.CTkButton(
            self.main_frame,
            text="Broadcast (deauthenticate all clients)",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            height=40,
            command=lambda: self._flow_evil_twin_launch(portal_name, "broadcast")
        ).pack(fill="x", padx=40, pady=6)

        ctk.CTkButton(
            self.main_frame,
            text="Specific client (scan and choose MAC)",
            fg_color=COLOR_BTN_RED,
            hover_color=COLOR_BTN_HOVER,
            height=40,
            command=lambda: self._flow_evil_twin_scan_clients(net, portal_name)
        ).pack(fill="x", padx=40, pady=6)

        self.show_console()

    def _flow_evil_twin_scan_clients(self, net, portal_name):
        self.wifi_state["evil_scan_pending"] = True
        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_cancel_client_scan(net, portal_name))
        ctk.CTkLabel(self.main_frame, text=f"SCANNING CLIENTS\n{net['essid']}", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)
        self.show_console()
        self.write_console(f"[*] Scanning clients associated with {net['bssid']} (10s)...")

        def worker():
            mon = self.wifi_state.get("mon_deauth")
            if not mon:
                deauth_iface = self.wifi_state.get("deauth_iface")
                if deauth_iface:
                    mon = self.services.wifi.enable_monitor_mode(deauth_iface)
                    self.wifi_state["mon_deauth"] = mon
            if not mon:
                self.run_on_ui(lambda: self._flow_evil_twin_show_clients(
                    net, portal_name, [], error="No interface in monitor mode."))
                return
            clients = self.services.wifi.scan_clients(mon, net['bssid'], net['ch'], duration=10)
            self.run_on_ui(lambda: self._flow_evil_twin_show_clients(net, portal_name, clients))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_evil_twin_cancel_client_scan(self, net, portal_name):
        self.wifi_state["evil_scan_pending"] = False
        self._flow_evil_twin_select_deauth_mode(net, portal_name)

    def _flow_evil_twin_show_clients(self, net, portal_name, clients, error=None):
        if not self.wifi_state.get("evil_scan_pending"):
            # Operator left the scan screen: discard late results.
            return
        self.wifi_state["evil_scan_pending"] = False

        self.clear_frame()
        self.add_back_button(lambda: self._flow_evil_twin_select_deauth_mode(net, portal_name))
        ctk.CTkLabel(self.main_frame, text="SELECT TARGET CLIENT", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        ctk.CTkButton(
            frame,
            text="All (Broadcast - deauthenticate all)",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            command=lambda: self._flow_evil_twin_launch(portal_name, "broadcast")
        ).pack(fill="x", pady=5)

        if clients:
            for mac in clients:
                ctk.CTkButton(
                    frame,
                    text=f"Client: {mac}",
                    fg_color=COLOR_BTN_RED,
                    hover_color=COLOR_BTN_HOVER,
                    command=lambda m=mac: self._flow_evil_twin_launch(portal_name, "directed", m)
                ).pack(fill="x", pady=3)
        else:
            ctk.CTkButton(
                frame,
                text="Retry scan (10s)",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                command=lambda: self._flow_evil_twin_scan_clients(net, portal_name)
            ).pack(fill="x", pady=5)

        self.show_console()

        if error:
            self.write_console(f"[!] {error} Use Broadcast or retry the scan.")
        elif clients:
            self.write_console(f"[+] Clients detected: {len(clients)}. Select the target MAC.")
        else:
            self.write_console("[!] No clients detected. You can retry the scan or use Broadcast.")

    def _flow_evil_twin_launch(self, portal_name, deauth_mode="broadcast", client_mac=None):
        self.wifi_state["evil_scan_pending"] = False
        self.clear_frame()
        ctk.CTkLabel(self.main_frame, text="EVIL TWIN RUNNING", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=COLOR_BTN_DANGER).pack(pady=10)

        self.btn_stop_evil = ctk.CTkButton(
            self.main_frame,
            text="STOP EVIL TWIN & RESTORE NETWORK",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            height=40,
            command=self._flow_evil_twin_stop
        )
        self.btn_stop_evil.pack(pady=10)

        self.show_console()

        ap_iface = self.wifi_state["ap_iface"]
        mon_deauth = self.wifi_state["mon_deauth"]
        target_net = self.wifi_state["evil_target"]

        def on_cred(cred_line):
            self.write_console(f"[!] *** CREDENTIAL CAPTURED ***: {cred_line}")

        if deauth_mode == "directed" and client_mac:
            self.write_console(f"[*] Directed deauth to client: {client_mac}")
        else:
            self.write_console("[*] Broadcast deauth mode (all clients).")

        self.services.evil_twin.start_evil_twin(
            ap_iface=ap_iface,
            mon_deauth=mon_deauth,
            target_net=target_net,
            portal_name=portal_name,
            deauth_mode=deauth_mode,
            client_mac=client_mac,
            on_output=self.write_console,
            on_cred=on_cred
        )

    def _flow_evil_twin_stop(self):
        if self.btn_stop_evil and self.btn_stop_evil.winfo_exists():
            self.btn_stop_evil.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
        self.write_console("[*] Stopping processes and restoring network...")
        self.services.evil_twin.stop_evil_twin()
        self.app.after(3000, self.render)

    # -------------------------------------------------------------
    # FLOW: STANDALONE DEAUTH
    # -------------------------------------------------------------
    def _flow_deauth_start(self):
        iface = self.wifi_state.get("iface")
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SCANNING TARGET NETWORKS (15s)...", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=20)
        self.show_console()

        def worker():
            mon = self.services.wifi.enable_monitor_mode(iface)
            self.wifi_state["mon_iface"] = mon
            networks = self.services.wifi.scan_networks(mon, duration=15)
            self.run_on_ui(lambda: self._flow_deauth_show_networks(networks))

        threading.Thread(target=worker, daemon=True).start()

    def _flow_deauth_show_networks(self, networks):
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(self.main_frame, text="SELECT NETWORK TO DEAUTHENTICATE", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for net in networks:
            text = f"CH {net['ch']} | {net['bssid']} | {net['essid']}"
            ctk.CTkButton(
                frame,
                text=text,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda n=net: self._flow_deauth_select_intensity(n)
            ).pack(fill="x", pady=3)

    def _flow_deauth_select_intensity(self, net):
        self.clear_frame()
        self.add_back_button(self._flow_deauth_start)
        ctk.CTkLabel(self.main_frame, text=f"DEAUTH INTENSITY FOR:\n{net['essid']}", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        options = [
            ("Continuous (Indefinite - 0 Packets)", "0"),
            ("1 Short Burst (5 Packets)", "5"),
            ("3 Bursts (15 Packets)", "15")
        ]
        for label, count in options:
            ctk.CTkButton(
                self.main_frame,
                text=label,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                height=40,
                command=lambda cnt=count: self._flow_deauth_launch(net, cnt)
            ).pack(fill="x", padx=40, pady=5)

    def _flow_deauth_launch(self, net, count):
        self.clear_frame()
        ctk.CTkLabel(self.main_frame, text="DEAUTH SESSION IN PROGRESS", font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLOR_BTN_DANGER).pack(pady=10)

        self.btn_stop_deauth = ctk.CTkButton(
            self.main_frame,
            text="STOP DEAUTH",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            height=40,
            command=self._flow_deauth_stop
        )
        self.btn_stop_deauth.pack(pady=10)

        self.show_console()
        mon = self.wifi_state["mon_iface"]

        def on_finish(rc):
            self.run_on_ui(lambda: self.write_console("\n[+] Deauth session finished."))

        self.services.wifi.start_deauth_attack(
            mon_iface=mon,
            target_net=net,
            client_mac="FF:FF:FF:FF:FF:FF",
            count=count,
            on_output=self.write_console,
            on_finish=on_finish
        )

    def _flow_deauth_stop(self):
        if self.btn_stop_deauth and self.btn_stop_deauth.winfo_exists():
            self.btn_stop_deauth.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
        self.write_console("[*] Stopping deauth frame transmission...")
        self.services.wifi.stop_deauth_attack()
        self.app.after(1000, self.render)

    # -------------------------------------------------------------
    # FLOW: PASSIVE WIFI RECONNAISSANCE (WIFI AUDIT 2.0 - V1)
    # -------------------------------------------------------------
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
        """Stops the scan, saves current results, and returns to the main WiFi menu."""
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

    def _flow_audit_start(self):
        self.wifi_state["audit_token"] = None
        interfaces = get_wifi_interfaces()
        self.clear_frame()
        self.add_back_button(self.render)
        ctk.CTkLabel(
            self.main_frame,
            text="PASSIVE WIFI RECONNAISSANCE",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(pady=(10, 5))
        if not interfaces:
            ctk.CTkLabel(
                self.main_frame,
                text="No wireless Wi-Fi interfaces detected.",
                text_color="#ff4d4d"
            ).pack(pady=20)
            return

        ctk.CTkButton(
            self.main_frame,
            text="Single-band (1 interface)",
            fg_color=COLOR_BTN_RED,
            hover_color=COLOR_BTN_HOVER,
            width=350,
            height=40,
            command=lambda: self._flow_audit_single_setup(interfaces)
        ).pack(pady=6)

        ctk.CTkButton(
            self.main_frame,
            text="Dual-band (2 interfaces)",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            width=350,
            height=40,
            command=lambda: self._flow_audit_dual_setup(interfaces)
        ).pack(pady=6)

        self.show_console()

    def _flow_audit_single_setup(self, interfaces):
        self.clear_frame()
        self.add_back_button(self._flow_audit_start)
        ctk.CTkLabel(
            self.main_frame,
            text="SINGLE-BAND RECONNAISSANCE",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=10)

        ctk.CTkLabel(self.main_frame, text="WiFi Interface:").pack(pady=(8, 2))
        iface_var = ctk.StringVar(value=interfaces[0])
        ctk.CTkOptionMenu(
            self.main_frame,
            variable=iface_var,
            values=interfaces,
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(pady=5)

        ctk.CTkLabel(self.main_frame, text="Band:").pack(pady=(8, 2))
        band_var = ctk.StringVar(value="Auto")
        ctk.CTkOptionMenu(
            self.main_frame,
            variable=band_var,
            values=["Auto", "2.4 GHz", "5 GHz"],
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(pady=5)

        def proceed():
            band = {"2.4 GHz": "2.4", "5 GHz": "5", "Auto": None}.get(band_var.get())
            self._flow_audit_scan(iface_var.get(), band=band)

        ctk.CTkButton(
            self.main_frame,
            text="START SCAN (20s)",
            fg_color=COLOR_BTN_RED,
            hover_color=COLOR_BTN_HOVER,
            width=300,
            height=40,
            command=proceed
        ).pack(pady=20)

        self.show_console()

    def _flow_audit_dual_setup(self, interfaces):
        if len(interfaces) < 2:
            self.clear_frame()
            self.add_back_button(self._flow_audit_start)
            ctk.CTkLabel(
                self.main_frame,
                text="DUAL-BAND RECONNAISSANCE",
                font=ctk.CTkFont(size=18, weight="bold")
            ).pack(pady=10)
            ctk.CTkLabel(
                self.main_frame,
                text="2 independent WiFi interfaces are required:\n"
                     "1 for 2.4 GHz and 1 for 5 GHz.",
                text_color="#ff4d4d",
                justify="center"
            ).pack(pady=20)
            return

        self.clear_frame()
        self.add_back_button(self._flow_audit_start)
        ctk.CTkLabel(
            self.main_frame,
            text="DUAL-BAND RECONNAISSANCE",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=10)
        ctk.CTkLabel(
            self.main_frame,
            text="The two interfaces must use different phys.",
            text_color="#aaaaaa"
        ).pack(pady=(0, 10))

        ctk.CTkLabel(self.main_frame, text="2.4 GHz Interface:").pack(pady=(5, 2))
        iface_2g_var = ctk.StringVar(value=interfaces[0])
        ctk.CTkOptionMenu(
            self.main_frame,
            variable=iface_2g_var,
            values=interfaces,
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(pady=5)

        ctk.CTkLabel(self.main_frame, text="5 GHz Interface:").pack(pady=(5, 2))
        iface_5g_var = ctk.StringVar(value=interfaces[1])
        ctk.CTkOptionMenu(
            self.main_frame,
            variable=iface_5g_var,
            values=interfaces,
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(pady=5)

        error_label = ctk.CTkLabel(self.main_frame, text="", text_color="#ff4d4d")
        error_label.pack(pady=5)

        def proceed():
            iface_2g = iface_2g_var.get()
            iface_5g = iface_5g_var.get()
            if iface_2g == iface_5g:
                error_label.configure(text="Please select two different interfaces.")
                return
            self._flow_audit_scan(iface_2g, band="2.4", iface_5g=iface_5g)

        ctk.CTkButton(
            self.main_frame,
            text="START DUAL SCAN (20s)",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            width=300,
            height=40,
            command=proceed
        ).pack(pady=20)

        self.show_console()

    def _flow_audit_scan(self, iface, band=None, iface_5g=None):
        token = object()
        self.wifi_state["audit_token"] = token
        self.wifi_state["audit_result"] = {}
        self.clear_frame()
        self.add_back_button(self._flow_audit_start)
        ctk.CTkLabel(
            self.main_frame,
            text="WIFI RECONNAISSANCE IN PROGRESS",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=10)
        ctk.CTkButton(
            self.main_frame,
            text="FINISH AUDIT",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            width=300,
            height=40,
            command=self._flow_audit_finish
        ).pack(pady=(0, 10))
        self.show_console()
        self.write_console("[*] Starting passive scan...")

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
        self.add_back_button(self._flow_audit_start)
        ctk.CTkLabel(
            self.main_frame,
            text=f"NETWORKS DETECTED ({len(networks)})",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=10)
        ctk.CTkLabel(
            self.main_frame,
            text=format_summary(summary),
            text_color="#aaaaaa",
            justify="center"
        ).pack(pady=(0, 8))

        ctk.CTkButton(
            self.main_frame,
            text="FINISH AUDIT",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            width=300,
            height=40,
            command=self._flow_audit_finish
        ).pack(pady=(0, 8))

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        if not networks:
            ctk.CTkLabel(
                frame,
                text="No networks detected in range.",
                text_color="#aaaaaa"
            ).pack(pady=20)
        else:
            for net in networks:
                score = int(net.get("honeypot_score") or 0)
                if score >= 50:
                    color, hover = COLOR_BTN_RED, COLOR_BTN_HOVER
                elif score >= 25:
                    color, hover = COLOR_BTN_DANGER, COLOR_BTN_DANGER_HOVER
                else:
                    color, hover = COLOR_BTN_GRAY, COLOR_BTN_GRAY_HOVER

                ctk.CTkButton(
                    frame,
                    text=format_network_line(net),
                    fg_color=color,
                    hover_color=hover,
                    anchor="w",
                    height=34,
                    command=lambda n=net: self._flow_audit_detail(n)
                ).pack(fill="x", pady=3)

        self.show_console()
        if session_dir:
            self.write_console(f"[+] Report: {session_dir}")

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
        ctk.CTkLabel(
            self.main_frame,
            text=str(net.get("essid", "Detail"))[:40],
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=10)

        if session_dir:
            ctk.CTkLabel(
                self.main_frame,
                text=f"Saved: {os.path.basename(session_dir)}",
                text_color="#aaaaaa"
            ).pack(pady=(0, 5))

        textbox = ctk.CTkTextbox(
            self.main_frame,
            font=ctk.CTkFont(family="Courier", size=13),
            fg_color="#0a0a0a",
            text_color=COLOR_TEXT_TERMINAL,
            corner_radius=12,
            height=400
        )
        textbox.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        textbox.insert("1.0", format_network_detail(net))
        textbox.configure(state="disabled")

    def _flow_audit_error(self, message):
        self.clear_frame()
        self.add_back_button(self._flow_audit_start)
        ctk.CTkLabel(
            self.main_frame,
            text="RECONNAISSANCE ERROR",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=COLOR_BTN_DANGER
        ).pack(pady=10)
        ctk.CTkLabel(
            self.main_frame,
            text=str(message),
            text_color="#ff4d4d",
            justify="center",
            wraplength=700
        ).pack(pady=10)
        self.show_console()
        self.write_console(f"[!] {message}")
