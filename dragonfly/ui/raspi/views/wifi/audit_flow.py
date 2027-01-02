"""
dragonfly/ui/raspi/views/wifi/audit_flow.py - Passive WiFi Reconnaissance (WiFi Audit 2.0 v1).

Preserves 100% of single-band (2.4/5/Auto) and dual-band passive scanning, honeypot
heuristic scoring, compact scannable AP cards, full detail viewer, and JSON/CSV/TXT reports.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk

from dragonfly.core.wifi_interfaces import get_monitor_interfaces
from dragonfly.services.wifi_audit_service import format_network_detail, format_summary
from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF, iface_resource
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BORDER_DEFAULT,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.wifi.common import (
    TASK_WIFI_AUDIT,
    signal_bars_for_dbm,
)
from dragonfly.ui.raspi.widgets import EmptyState, InfoCard, NavRow, TouchButton


class WiFiAuditFlow:
    """Modular sub-controller for Passive WiFi Recon."""

    def __init__(self, parent_view):
        self.v = parent_view
        self.services = parent_view.services
        self.tasks = parent_view.tasks
        self._icon_refs = []
        self._finish_btn = None

    @property
    def state(self) -> dict:
        return self.v.wifi_state

    def start(self):
        if self.tasks.is_running(TASK_WIFI_AUDIT):
            self._render_scanning_live()
            return

        shell, _token = self.v.mount_shell(
            title="WIFI RECON",
            on_back=self.v.render,
            right_pill="PASSIVE",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None

        card = InfoCard(shell.content, title="PASSIVE SPECTRUM AUDIT", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(2, 6))
        tk.Label(
            card.body,
            text="Zero traffic injected. Records SSID, BSSID, dBm, clients, OUI vendor & honeypot score.",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x")

        NavRow(
            shell.content,
            text="Single-Band Scan",
            subtitle="1 monitor radio (2.4 GHz, 5 GHz or Auto)",
            badge="1 PHY",
            stripe=COLOR_ACCENT_STEEL,
            height=40,
            disabled=blocked,
            command=self._single_select_iface,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Dual-Band Scan",
            subtitle="2 independent radios (2.4 GHz + 5 GHz)",
            badge="2 PHY",
            stripe=COLOR_ACCENT_AMBER,
            height=40,
            disabled=blocked,
            command=self._dual_select_ifaces,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_select_iface(self):
        interfaces = get_monitor_interfaces(unique_phys=True)
        shell, _token = self.v.mount_shell(
            title="RECON: IFACE",
            on_back=self.start,
            right_pill="1/2",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        if not interfaces:
            EmptyState(
                shell.content,
                title="No monitor-capable radios",
                detail="Attach a monitor-capable Wi-Fi adapter and retry.",
                action_text="RETRY",
                action_cmd=self._single_select_iface,
            ).pack(fill="x")
            return

        for iface in interfaces:
            NavRow(
                shell.content,
                text=iface,
                badge="MON",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                command=lambda i=iface: self._single_select_band(i),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _single_select_band(self, iface: str):
        shell, _token = self.v.mount_shell(
            title=f"BAND: {iface}",
            on_back=self._single_select_iface,
            right_pill="2/2",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        card = InfoCard(shell.content, stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(2, 5))
        tk.Label(
            card.body,
            text="Auto scans all supported bands and may take slightly longer.",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x")

        for label, sub, band in (
            ("2.4 GHz Band", "Channels 1-14 (fast)", "2.4"),
            ("5 GHz Band", "Channels 36-165", "5"),
            ("Auto (All Bands)", "Full spectrum sweep", None),
        ):
            NavRow(
                shell.content,
                text=label,
                subtitle=sub,
                badge=band or "ALL",
                stripe=COLOR_ACCENT_STEEL,
                height=38,
                command=lambda b=band: self._launch_scan(iface, band=b),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _dual_select_ifaces(self):
        interfaces = get_monitor_interfaces(unique_phys=True)
        if len(interfaces) < 2:
            self.v.mount_message_screen(
                title="DUAL-BAND RECON",
                heading="2 Wi-Fi radios required",
                body="Dual-band passive recon requires 2 independent monitor-capable adapters: 1 for 2.4 GHz and 1 for 5 GHz.",
                on_back=self.start,
                stripe=COLOR_ACCENT_AMBER,
            )
            return

        self.state["audit_dual"] = {"selected": [], "rows": {}}
        shell, _token = self.v.mount_shell(
            title="DUAL: 2 RADIOS",
            on_back=self.start,
            right_pill="0/2",
            scrollable=True,
            check_resources={RES_WIFI_RF},
        )
        card = InfoCard(shell.content, title="SELECT ORDER", stripe=COLOR_ACCENT_AMBER)
        card.pack(fill="x", padx=2, pady=(2, 5))
        self._dual_hint = tk.Label(
            card.body,
            text="1st = 2.4 GHz radio  |  2nd = 5 GHz radio",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
        )
        self._dual_hint.pack(fill="x")

        for iface in interfaces:
            row = NavRow(
                shell.content,
                text=iface,
                badge="PICK",
                stripe=COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                command=lambda i=iface, s=shell: self._dual_pick(i, s),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))
            self.state["audit_dual"]["rows"][iface] = row

    def _dual_pick(self, iface: str, shell):
        st = self.state.get("audit_dual")
        if not st:
            return
        selected = st["selected"]
        if iface in selected or len(selected) >= 2:
            return
        selected.append(iface)
        row = st["rows"].get(iface)
        if row is not None:
            row.set_disabled(True, badge="2.4G" if len(selected) == 1 else "5G")
        if shell.winfo_exists():
            shell.topbar.set_right_pill(f"{len(selected)}/2")
        if len(selected) == 2:
            self.v.write_console(f"[*] 2.4 GHz: {selected[0]} | 5 GHz: {selected[1]}")
            self._launch_scan(selected[0], band="2.4", iface_5g=selected[1])

    def _launch_scan(self, iface: str, band=None, iface_5g=None):
        resources = {RES_WIFI_RF, iface_resource(iface)}
        if iface_5g:
            resources.add(iface_resource(iface_5g))

        acq = self.tasks.acquire(
            task_id=TASK_WIFI_AUDIT,
            label="WiFi Passive Recon",
            short_label="RECON",
            module_key="wifi",
            resources=resources,
            stop_fn=self._finish_audit,
            open_fn=self._render_scanning_live,
        )
        if not acq.ok:
            self.v.write_console(f"[!] {acq.message}")
            self.start()
            return

        self.state["audit_meta"] = {
            "iface": iface,
            "band": band,
            "iface_5g": iface_5g,
        }
        self.state["audit_result"] = {}
        token = self._render_scanning_live()
        self.state["audit_token"] = token

        def _worker():
            try:
                if iface_5g:
                    result = self.services.wifi_audit.scan_dual(
                        iface, iface_5g, duration=20, on_output=self.v.write_console
                    )
                else:
                    result = self.services.wifi_audit.scan_single(
                        iface, duration=20, band=band, on_output=self.v.write_console
                    )
                self.tasks.release(TASK_WIFI_AUDIT)
                self.v.run_on_ui(
                    lambda: self._show_networks(result),
                    token=token,
                )
            except Exception as exc:
                self.tasks.release(TASK_WIFI_AUDIT)
                msg = str(exc)
                self.v.run_on_ui(
                    lambda m=msg: self.v.mount_message_screen(
                        title="RECON ERROR",
                        heading="WiFi Reconnaissance Error",
                        body=m,
                        on_back=self.start,
                        stripe=COLOR_ACCENT_CRIMSON,
                    ),
                    token=token,
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _render_scanning_live(self) -> int:
        meta = self.state.get("audit_meta") or {}
        if meta.get("iface_5g"):
            detail = f"Dual-Band: {meta.get('iface')} (2.4G) + {meta.get('iface_5g')} (5G)"
        else:
            b = meta.get("band") or "Auto"
            detail = f"Single-Band: {meta.get('iface')} | Band: {b} (20s passive)"

        _shell, stop_btn, _console, token = self.v.mount_live_run(
            title="WIFI RECON",
            task_id=TASK_WIFI_AUDIT,
            summary_title="Passive Spectrum Capture (0 TX)",
            summary_detail=detail,
            stop_label="FINISH & RESTORE",
            on_stop=self._finish_audit,
            on_hide=self.v.render,
            stripe=COLOR_ACCENT_STEEL,
        )
        self._finish_btn = stop_btn
        return token

    def _ensure_saved(self, force: bool = False) -> str:
        result = self.state.get("audit_result") or {}
        networks = result.get("networks") or []
        if not networks:
            return result.get("session_dir", "")
        session_dir = result.get("session_dir")
        report_path = os.path.join(session_dir, "networks.json") if session_dir else ""
        if not force and report_path and os.path.isfile(report_path):
            return session_dir
        session_dir = self.services.wifi_audit.save_report(
            networks, result.get("summary"), session_dir=session_dir
        )
        result["session_dir"] = session_dir
        self.state["audit_result"] = result
        return session_dir

    def _show_networks(self, result: dict):
        result = result or {}
        self.state["audit_result"] = result
        networks = result.get("networks", [])
        summary = result.get("summary", {})
        session_dir = result.get("session_dir", "")

        shell, _token = self.v.mount_shell(
            title=f"AUDIT ({len(networks)})",
            on_back=self.start,
            right_pill="SAVED",
            right_pill_bg=COLOR_ACCENT_EMERALD_D,
            right_pill_fg=COLOR_ACCENT_EMERALD,
            scrollable=True,
            max_items=90,
        )

        # Compact summary strip
        summary_card = InfoCard(shell.content, stripe=COLOR_ACCENT_STEEL)
        summary_card.pack(fill="x", padx=2, pady=(2, 4))
        tk.Label(
            summary_card.body,
            text=format_summary(summary),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x")

        if not networks:
            EmptyState(
                shell.content,
                title="No networks detected",
                detail="Try scanning again or switch band/adapter.",
            ).pack(fill="x")
        else:
            self._icon_refs = []
            for net in networks:
                score = int(net.get("honeypot_score") or 0)
                if score >= 50:
                    stripe = COLOR_ACCENT_CRIMSON
                    badge = f"HP {score}"
                    bbg, bfg = COLOR_ACCENT_CRIMSON, COLOR_TEXT_ON_ACCENT
                elif score >= 25:
                    stripe = COLOR_ACCENT_AMBER
                    badge = f"HP {score}"
                    bbg, bfg = COLOR_ACCENT_AMBER, COLOR_TEXT_ON_AMBER
                else:
                    stripe = COLOR_ACCENT_STEEL
                    badge = f"CL {net.get('clients_observed', 0)}"
                    bbg, bfg = COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY

                bars = signal_bars_for_dbm(net.get("signal_dbm"))
                icon = self.v.icons.get(
                    f"sig_{bars}", size=18, fg=COLOR_TEXT_PRIMARY, accent=stripe, bg=COLOR_BG_CARD
                )
                if icon is not None:
                    self._icon_refs.append(icon)

                dbm = net.get("signal_dbm")
                dbm_txt = "N/A" if dbm is None else f"{dbm}dBm"
                sec = str(net.get("security") or "Open")[:10]
                sub = f"CH {net.get('channel', '?')} | {dbm_txt} | {sec}"
                NavRow(
                    shell.content,
                    text=str(net.get("essid") or "<Hidden>")[:19],
                    subtitle=sub,
                    badge=badge,
                    badge_bg=bbg,
                    badge_fg=bfg,
                    icon=icon,
                    stripe=stripe,
                    height=39,
                    command=lambda n=net: self._show_detail(n),
                ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Sticky ActionDock: RESCAN | FINISH AUDIT
        dock = shell.show_dock()
        meta = self.state.get("audit_meta") or {}
        if meta.get("iface"):
            TouchButton(
                dock,
                text="RESCAN",
                command=lambda: self._launch_scan(
                    meta["iface"], band=meta.get("band"), iface_5g=meta.get("iface_5g")
                ),
                variant="secondary",
                height=32,
            ).pack(side="left", fill="both", expand=True, padx=(0, 3))

        TouchButton(
            dock,
            text="FINISH AUDIT",
            command=self._finish_audit,
            variant="amber",
            height=32,
        ).pack(side="right", fill="both", expand=True, padx=(3 if meta.get("iface") else 0, 0))

        if session_dir:
            self.v.write_console(f"[+] Report saved: {session_dir}")

    def _show_detail(self, net: dict):
        try:
            session_dir = self._ensure_saved(force=True)
        except Exception as exc:
            session_dir = ""
            self.v.write_console(f"[!] Save error: {exc}")

        sub = f"Saved: {os.path.basename(session_dir)}" if session_dir else None
        self.v.mount_data_viewer(
            title=str(net.get("essid", "AP Detail"))[:18],
            subtitle=sub,
            content=format_network_detail(net),
            on_back=lambda: self._show_networks(self.state.get("audit_result", {})),
            dock_label="FINISH AUDIT",
            dock_cmd=self._finish_audit,
            dock_variant="amber",
        )

    def _finish_audit(self):
        if self.state.get("audit_finishing"):
            return
        self.state["audit_finishing"] = True
        if self._finish_btn is not None and self._finish_btn.winfo_exists():
            self._finish_btn.set_text("RESTORING...")
            self._finish_btn.set_disabled(True)
        self.tasks.update(TASK_WIFI_AUDIT, atomic=True)
        self.v.write_console("[*] Finishing WiFi audit...")

        try:
            session_dir = self._ensure_saved()
            if session_dir:
                self.v.write_console(f"[+] Results saved to {session_dir}")
        except Exception as exc:
            self.v.write_console(f"[!] Save error: {exc}")

        def _cleanup():
            try:
                self.services.wifi_audit.cancel_scan()
                self.services.wifi_audit.wait_for_idle(timeout=15)
            except Exception as exc:
                self.v.write_console(f"[!] Audit stop error: {exc}")
            finally:
                self.tasks.release(TASK_WIFI_AUDIT)
                self.state["audit_finishing"] = False
                self.state["audit_result"] = {}
                self.v.app.refresh_hud_now()
                self.v.run_on_ui(self.v.render)

        threading.Thread(target=_cleanup, daemon=True).start()
