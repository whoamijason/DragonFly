"""
dragonfly/ui/raspi/views/wifi/internet_nat_flow.py - Evil Twin + Internet (NAT) flow.

Preserves 100% of dynamic AP/upstream role swapping, hardware-gated deauth availability
(none/single/dual), custom SSID via FullKeyboard or cloned scan, DFS/5 GHz handling,
optional tcpdump .pcap toggle, SSH-drop notice, Tier-2 ArmedButton, and LiveRunScreen.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.core.wifi_interfaces import (
    build_internet_candidate,
    get_internet_ap_interfaces,
    get_internet_scan_interface,
    get_internet_upstream_options,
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
    TASK_WIFI_INTERNET,
    show_progress_screen,
    show_wifi_error,
)
from dragonfly.ui.raspi.widgets import (
    ArmedButton,
    EmptyState,
    FullKeyboard,
    InfoCard,
    NavRow,
    SegmentedToggle,
    TouchButton,
)


class WiFiInternetNatFlow:
    """Modular sub-controller for Evil Twin + Internet (NAT) sessions."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._stop_btn = None

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    @staticmethod
    def _band_text(bands) -> str:
        bands = bands or {}
        if bands.get("2.4") and bands.get("5"):
            return "2.4/5G"
        if bands.get("5"):
            return "5G"
        return "2.4G"

    def start(self):
        if self.tasks.is_running(TASK_WIFI_INTERNET) and self.services.evil_twin.is_running:
            self._render_live()
            return

        interfaces = get_internet_ap_interfaces()
        shell, _token = self.v.mount_shell(
            title="EVIL NAT: AP",
            on_back=self.v.render,
            right_pill="1/5",
            scrollable=True,
            check_resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ}) is not None

        if not interfaces:
            EmptyState(
                shell.content,
                title="No AP radio + upstream available",
                detail="Connect upstream via WiFi/Ethernet or attach another AP-capable adapter.",
            ).pack(fill="x")
            return

        card = InfoCard(shell.content, title="STEP 1 - AP RADIO", stripe=COLOR_ACCENT_AMBER)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text="Pick the AP radio. Warning: picking the SSH interface drops remote SSH while active.",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x")

        for opt in interfaces:
            ap_iface = opt["ap_iface"]
            band_txt = self._band_text(opt.get("bands"))
            NavRow(
                shell.content,
                text=f"AP: {ap_iface}",
                badge=band_txt,
                stripe=COLOR_ACCENT_CRIMSON,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=ap_iface: self._select_upstream(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_upstream(self, ap_iface: str):
        self.state["inet_ap_iface"] = ap_iface
        upstreams = get_internet_upstream_options(ap_iface)
        shell, _token = self.v.mount_shell(
            title="UPSTREAM NET",
            on_back=self.start,
            right_pill="2/5",
            scrollable=True,
            check_resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ},
        )
        if not upstreams:
            EmptyState(
                shell.content,
                title="No Internet upstream found",
                detail=f"Connect an upstream link distinct from AP {ap_iface}.",
            ).pack(fill="x")
            return

        for up in upstreams:
            iface = up.get("iface", "?")
            ip = up.get("ip", "?")
            NavRow(
                shell.content,
                text=f"Internet: {iface}",
                subtitle=f"IP: {ip}  |  AP: {ap_iface}",
                badge="WAN",
                stripe=COLOR_ACCENT_EMERALD,
                height=38,
                command=lambda u=up: self._select_roles(ap_iface, u),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_roles(self, ap_iface: str, upstream: dict):
        candidate = build_internet_candidate(ap_iface, upstream)
        if not candidate:
            show_wifi_error(
                self.v,
                "INVALID PAIR",
                "AP and upstream cannot be the same interface or share a radio.",
                self.start,
            )
            return
        self.state["inet_candidate"] = candidate
        self._select_mode(candidate)

    def _select_mode(self, candidate: dict):
        self.state["inet_candidate"] = candidate
        upstream = candidate.get("upstream") or {}
        monitors = candidate.get("monitor_ifaces") or []

        shell, _token = self.v.mount_shell(
            title="DEAUTH MODE",
            on_back=lambda: self._select_upstream(candidate["ap_iface"]),
            right_pill="3/5",
            scrollable=True,
        )
        card = InfoCard(shell.content, stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text=f"AP: {candidate['ap_iface']}  |  WAN: {upstream.get('iface', '?')}",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
        ).pack(fill="x")

        NavRow(
            shell.content,
            text="No Deauth (Recommended)",
            subtitle="Clean NAT AP with custom or cloned SSID",
            badge="SAFE",
            stripe=COLOR_ACCENT_EMERALD,
            height=40,
            command=lambda: self._select_ssid_mode(candidate, "none", []),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        has_single = bool(monitors)
        NavRow(
            shell.content,
            text=f"Single Deauth ({monitors[0]})" if has_single else "Single Deauth",
            subtitle="Must clone target SSID" if has_single else "Requires a free monitor radio",
            badge="1 MON" if has_single else "N/A",
            stripe=COLOR_ACCENT_AMBER,
            height=40,
            disabled=not has_single,
            command=lambda: self._select_ssid_mode(candidate, "single", monitors[:1]),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        has_dual = len(monitors) >= 2
        NavRow(
            shell.content,
            text="Dual Deauth (2 Monitors)",
            subtitle="Must clone 2 target channels" if has_dual else "Requires 2 free monitor radios",
            badge="2 MON" if has_dual else "N/A",
            stripe=COLOR_ACCENT_CRIMSON,
            height=40,
            disabled=not has_dual,
            command=lambda: self._select_ssid_mode(candidate, "dual", monitors[:2]),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _select_ssid_mode(self, candidate: dict, mode: str, monitors: list[str]):
        self.state["inet_mode"] = mode
        self.state["inet_monitors"] = list(monitors)
        shell, _token = self.v.mount_shell(
            title="AP SSID",
            on_back=lambda: self._select_mode(candidate),
            right_pill="4/5",
            scrollable=True,
        )
        if mode == "none":
            NavRow(
                shell.content,
                text="Custom SSID Name",
                subtitle="Type SSID on touch keyboard",
                badge="EDIT",
                stripe=COLOR_ACCENT_STEEL,
                height=40,
                command=lambda: self._custom_ssid(candidate, mode, monitors),
            ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

            NavRow(
                shell.content,
                text="Clone Scanned Network",
                subtitle="Scan spectrum (15s) and pick an AP",
                badge="SCAN",
                stripe=COLOR_ACCENT_AMBER,
                height=40,
                command=lambda: self._scan_targets(candidate, mode, monitors),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))
        else:
            card = InfoCard(shell.content, stripe=COLOR_ACCENT_AMBER)
            card.pack(fill="x", padx=2, pady=(2, 5))
            tk.Label(
                card.body,
                text="With deauth active, the AP must clone the SSID of the disconnected network.",
                bg=COLOR_BG_CARD,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_MONO,
                anchor="w",
                justify="left",
                wraplength=274,
            ).pack(fill="x")
            NavRow(
                shell.content,
                text="Scan & Clone Target Network",
                badge="SCAN",
                stripe=COLOR_ACCENT_CRIMSON,
                height=40,
                command=lambda: self._scan_targets(candidate, mode, monitors),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _cancel_scan(self, candidate: dict, mode: str, monitors: list[str]):
        mon = self.state.pop("inet_scan_mon", None)
        temporary = bool(self.state.pop("inet_scan_temp", False))
        if not mon or not temporary:
            self._select_ssid_mode(candidate, mode, monitors)
            return

        self.v.write_console(f"[*] Restoring scan radio {mon}...")

        def _worker():
            try:
                self.services.wifi.disable_monitor_mode(mon)
            except Exception as exc:
                self.v.write_console(f"[!] Could not restore {mon}: {exc}")
            self.v.run_on_ui(lambda: self._select_ssid_mode(candidate, mode, monitors))

        threading.Thread(target=_worker, daemon=True).start()

    def _custom_ssid(self, candidate: dict, mode: str, monitors: list[str]):
        var = tk.StringVar(value="")
        kb = FullKeyboard(self.v.app, var, title="CUSTOM SSID")
        self.v.app.wait_window(kb)
        ssid = (var.get() or "").strip()
        if not ssid or ssid == "CANCELLED":
            return
        try:
            ssid = self.services.evil_twin.validate_ssid(ssid)
        except ValueError as exc:
            show_wifi_error(self.v, "INVALID SSID", exc, lambda: self._select_ssid_mode(candidate, mode, monitors))
            return
        self._select_band(candidate, mode, monitors, ssid)

    def _select_band(self, candidate: dict, mode: str, monitors: list[str], ssid: str, deauth_targets=None):
        bands = candidate.get("bands") or {}
        options = [("2.4 GHz (CH 6)", 6)]
        if bands.get("5"):
            options.append(("5 GHz (CH 36)", 36))

        if len(options) == 1:
            ch = options[0][1]
            self._show_options(
                candidate, mode, monitors,
                {"essid": ssid, "ch": ch, "band": "5 GHz" if ch > 14 else "2.4 GHz",
                 "band_short": "5GHz" if ch > 14 else "2.4GHz"},
                deauth_targets=deauth_targets,
            )
            return

        shell, _token = self.v.mount_shell(
            title="AP BAND",
            on_back=lambda: self._cancel_scan(candidate, mode, monitors),
            right_pill="4/5",
            scrollable=True,
        )
        for label, ch in options:
            NavRow(
                shell.content,
                text=label,
                subtitle=f"SSID: {ssid}",
                badge=f"CH{ch}",
                stripe=COLOR_ACCENT_STEEL,
                height=38,
                command=lambda channel=ch: self._show_options(
                    candidate, mode, monitors,
                    {"essid": ssid, "ch": channel,
                     "band": "5 GHz" if channel > 14 else "2.4 GHz",
                     "band_short": "5GHz" if channel > 14 else "2.4GHz"},
                    deauth_targets=deauth_targets,
                ),
            ).pack(fill="x", padx=2, pady=(2, ROW_GAP))

    def _scan_targets(self, candidate: dict, mode: str, monitors: list[str],
                      deauth_targets=None, second_target: bool = False):
        upstream = candidate.get("upstream") or {}
        scan_iface, temporary = get_internet_scan_interface(
            candidate["ap_iface"], monitors, upstream.get("iface")
        )
        if not scan_iface:
            show_wifi_error(
                self.v,
                "NO MONITOR RADIO",
                "No free monitor radio to scan. Use a custom SSID or attach another adapter.",
                lambda: self._select_ssid_mode(candidate, mode, monitors),
            )
            return

        title = "SCAN 2ND TARGET" if second_target else "SCAN TARGET AP"
        _shell, token = show_progress_screen(
            self.v,
            title=title,
            step_pill="4/5",
            heading=f"Scanning with {scan_iface} (15s)...",
            detail="Collecting visible SSIDs to clone.",
            on_back=lambda: self._cancel_scan(candidate, mode, monitors),
            back_locked=True,
            stripe=COLOR_ACCENT_AMBER,
        )

        def _worker():
            try:
                mon = self.services.wifi.enable_monitor_mode(scan_iface)
                self.state["inet_scan_mon"] = mon
                self.state["inet_scan_temp"] = bool(temporary)
                networks = self.services.wifi.scan_networks(mon, duration=15)
                self.v.run_on_ui(
                    lambda: self._show_scanned_networks(
                        networks, candidate, mode, monitors, temporary, deauth_targets, second_target
                    ),
                    token=token,
                )
            except Exception as exc:
                show_wifi_error(
                    self.v, "SCAN ERROR", exc,
                    lambda: self._select_ssid_mode(candidate, mode, monitors),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _show_scanned_networks(self, networks, candidate, mode, monitors, temporary,
                               deauth_targets=None, second_target: bool = False):
        title = "2ND DEAUTH TARGET" if second_target else "NETWORK TO CLONE"
        valid = [n for n in (networks or []) if str(n.get("essid") or "").strip()]

        shell, _token = self.v.mount_shell(
            title=title,
            on_back=lambda: self._cancel_scan(candidate, mode, monitors),
            right_pill=f"{len(valid)} AP",
            scrollable=True,
            max_items=60,
        )
        if not valid:
            EmptyState(
                shell.content,
                title="No visible SSIDs detected",
                action_text="BACK",
                action_cmd=lambda: self._cancel_scan(candidate, mode, monitors),
            ).pack(fill="x")
            return

        for net in valid:
            essid = str(net.get("essid") or "").strip()
            ch = net.get("ch", "?")
            NavRow(
                shell.content,
                text=essid[:20],
                subtitle=f"CH {ch} | {net.get('bssid', '')}",
                badge=f"CH{ch}",
                stripe=COLOR_ACCENT_AMBER,
                height=38,
                command=lambda n=net: self._on_target_picked(
                    n, candidate, mode, monitors, temporary, deauth_targets, second_target
                ),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _on_target_picked(self, net, candidate, mode, monitors, temporary,
                          deauth_targets=None, second_target: bool = False):
        original = dict(net)
        try:
            essid = self.services.evil_twin.validate_ssid(original.get("essid"))
        except ValueError as exc:
            show_wifi_error(self.v, "INVALID SSID", exc, lambda: self._select_ssid_mode(candidate, mode, monitors))
            return

        if mode == "dual" and not second_target:
            self.state["inet_dual_first"] = original
            self._scan_targets(candidate, mode, monitors, deauth_targets=[original], second_target=True)
            return

        if mode == "dual":
            first = self.state.get("inet_dual_first") or original
            try:
                first_essid = self.services.evil_twin.validate_ssid(first.get("essid"))
            except ValueError as exc:
                show_wifi_error(self.v, "INVALID SSID", exc, lambda: self._select_ssid_mode(candidate, mode, monitors))
                return
            ap_source = dict(first, essid=first_essid)
            targets = [dict(first), dict(original)]
        elif mode == "single":
            ap_source = dict(original, essid=essid)
            targets = [dict(original)]
        else:
            ap_source = dict(original, essid=essid)
            targets = []

        ap_target = dict(ap_source)
        bands = candidate.get("bands") or {}
        try:
            ch = int(ap_source.get("ch") or 6)
        except (TypeError, ValueError):
            ch = 6
        if ch > 14 and not bands.get("5"):
            self.v.write_console(f"[!] {candidate['ap_iface']} lacks 5 GHz; falling back to CH 6.")
            ch = 6
        elif 52 <= ch <= 144:
            self.v.write_console("[!] DFS channel detected; using CH 36 to avoid CAC wait.")
            ch = 36
        ap_target["ch"] = ch
        ap_target["band"] = "5 GHz" if ch > 14 else "2.4 GHz"
        ap_target["band_short"] = "5GHz" if ch > 14 else "2.4GHz"

        scan_mon = self.state.get("inet_scan_mon")
        if temporary and scan_mon and scan_mon != candidate["ap_iface"]:
            self.v.write_console(f"[*] Restoring temporary scan radio {scan_mon}...")

            def _restore():
                try:
                    self.services.wifi.disable_monitor_mode(scan_mon)
                except Exception as exc:
                    self.v.write_console(f"[!] Could not restore {scan_mon}: {exc}")
                self.state["inet_scan_mon"] = None
                self.state["inet_scan_temp"] = False
                self.v.run_on_ui(
                    lambda: self._show_options(candidate, mode, monitors, ap_target, deauth_targets=targets)
                )

            threading.Thread(target=_restore, daemon=True).start()
            return

        self._show_options(candidate, mode, monitors, ap_target, deauth_targets=targets)

    def _show_options(self, candidate, mode, monitors, target, deauth_targets=None):
        self.state["inet_target"] = target
        self.state["inet_deauth_targets"] = list(deauth_targets or [])
        capture = bool(self.state.get("inet_capture", False))
        capture_avail = self.services.evil_twin.capture_available()
        upstream = candidate.get("upstream") or {}

        shell, _token = self.v.mount_shell(
            title="CONFIRM NAT AP",
            on_back=lambda: self._cancel_scan(candidate, mode, monitors),
            right_pill="5/5",
            scrollable=True,
            check_resources={RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ}) is not None

        card = InfoCard(shell.content, title="EVIL TWIN + NAT SUMMARY", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text=(
                f"SSID: {target.get('essid')}  (CH {target.get('ch')})\n"
                f"AP: {candidate['ap_iface']}  |  WAN: {upstream.get('iface', '?')}\n"
                f"Deauth: {mode.upper()}  |  HTTPS remains encrypted"
            ),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x")

        if capture_avail:
            pcap_card = InfoCard(shell.content, title="TRAFFIC CAPTURE (TCPDUMP)", stripe=COLOR_ACCENT_STEEL)
            pcap_card.pack(fill="x", padx=2, pady=(0, 5))
            SegmentedToggle(
                pcap_card.body,
                options=[("PCAP: OFF", "off"), ("PCAP: ON (.pcap)", "on")],
                selected_value="on" if capture else "off",
                on_change=lambda v: self.state.__setitem__("inet_capture", v == "on"),
                height=28,
                accent=COLOR_ACCENT_CRIMSON,
            ).pack(fill="x")
        else:
            tk.Label(
                shell.content,
                text="PCAP unavailable (tcpdump not installed).",
                bg="#0A0A0C",
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_MICRO,
                anchor="w",
            ).pack(fill="x", padx=4, pady=(0, 4))

        ArmedButton(
            shell.content,
            text="START EVIL TWIN + INTERNET",
            confirm_text="CONFIRM NAT AP LAUNCH",
            command=lambda: self._launch(
                candidate, mode, monitors, target, deauth_targets, bool(self.state.get("inet_capture", False))
            ),
            variant="offensive",
            timeout_s=5,
            badge="NAT",
            height=40,
            disabled=blocked,
        ).pack(fill="x", padx=2, pady=(2, 4))

    def _launch(self, candidate, mode, monitors, target, deauth_targets, capture: bool):
        ap_iface = candidate["ap_iface"]
        resources = {RES_WIFI_RF, RES_IPTABLES, RES_DNSMASQ, iface_resource(ap_iface)}
        for m in monitors:
            resources.add(iface_resource(m))

        acq = self.tasks.acquire(
            task_id=TASK_WIFI_INTERNET,
            label=f"Evil NAT ({str(target.get('essid'))[:10]})",
            short_label="NAT AP",
            module_key="wifi",
            resources=resources,
            stop_fn=self._stop,
            open_fn=self._render_live,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        upstream = candidate.get("upstream") or {}
        self.state["inet_live_info"] = {
            "ssid": target.get("essid", "?"),
            "ch": target.get("ch", "?"),
            "ap": ap_iface,
            "wan": upstream.get("iface", "?"),
            "mode": mode,
            "pcap": capture,
        }
        self._render_live()

        self.v.write_console(
            f"[*] AP {ap_iface} | Internet {upstream.get('iface', '?')} "
            f"| SSID {target.get('essid')} | Deauth {mode}"
        )

        def _worker():
            actual_monitors = []
            try:
                for base in monitors:
                    actual_monitors.append(self.services.wifi.enable_monitor_mode(base))
            except Exception as exc:
                self.tasks.release(TASK_WIFI_INTERNET)
                show_wifi_error(
                    self.v, "MONITOR ERROR", exc,
                    lambda: self._select_ssid_mode(candidate, mode, monitors),
                )
                return

            mon1 = actual_monitors[0] if actual_monitors else None
            mon2 = actual_monitors[1] if len(actual_monitors) > 1 else None
            self.services.evil_twin.start_internet_ap(
                ap_iface=ap_iface,
                target_net=target,
                upstream_iface=upstream.get("iface"),
                deauth_mode=mode,
                mon_deauth=mon1,
                mon_deauth2=mon2,
                deauth_targets=deauth_targets,
                capture=bool(capture),
                on_output=self.v.write_console,
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _render_live(self):
        info = self.state.get("inet_live_info") or {}
        pills = [
            (f"WAN: {info.get('wan', '?')}", COLOR_BG_ELEVATED, COLOR_ACCENT_EMERALD),
            (f"DEAUTH: {str(info.get('mode', 'none')).upper()}", COLOR_BG_ELEVATED, COLOR_ACCENT_AMBER),
            ("PCAP ON" if info.get("pcap") else "PCAP OFF", COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY),
        ]
        _shell, stop_btn, _console, _token = self.v.mount_live_run(
            title="EVIL NAT LIVE",
            task_id=TASK_WIFI_INTERNET,
            summary_title=f"SSID: {info.get('ssid', '?')}  (CH {info.get('ch', '?')})",
            summary_detail=f"AP: {info.get('ap', '?')} -> NAT -> {info.get('wan', '?')}",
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
        self.tasks.update(TASK_WIFI_INTERNET, atomic=True)
        self.v.write_console("[*] Stopping Evil Twin + Internet...")

        def _stopper():
            try:
                self.services.evil_twin.stop_evil_twin()
                self.services.evil_twin.wait_until_stopped(timeout=30)
            finally:
                self.tasks.release(TASK_WIFI_INTERNET)
                self.v.app.refresh_hud_now()
                self.v.run_on_ui(self.v.render)

        threading.Thread(target=_stopper, daemon=True).start()
