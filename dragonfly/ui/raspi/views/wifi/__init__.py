"""
dragonfly/ui/raspi/views/wifi/__init__.py - Modular WiFiView facade controller.

Replaces the legacy 2,658-line monolithic wifi_view.py with six cohesive sub-flows
while maintaining 100% functional parity and backward compatibility for WiFiView(app).
"""

from __future__ import annotations

import tkinter as tk

from dragonfly.config import (
    BASE_DIR_CLIENTS,
    BASE_DIR_EVIL,
    BASE_DIR_WIFI,
    BASE_DIR_WIFI_AUDIT,
)
from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_STEEL,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.views.wifi.audit_flow import WiFiAuditFlow
from dragonfly.ui.raspi.views.wifi.clients_flow import WiFiClientsFlow
from dragonfly.ui.raspi.views.wifi.deauth_flow import WiFiDeauthFlow
from dragonfly.ui.raspi.views.wifi.evil_twin_flow import WiFiEvilTwinFlow
from dragonfly.ui.raspi.views.wifi.handshake_flow import WiFiHandshakeFlow
from dragonfly.ui.raspi.views.wifi.internet_nat_flow import WiFiInternetNatFlow
from dragonfly.ui.raspi.widgets import NavRow


class WiFiView(BaseView):
    """
    Unified Monolith Deck WiFi Auditing controller delegating to modular sub-flows.
    """

    def __init__(self, app):
        super().__init__(app)
        self.wifi_state: dict = {}

        self.audit = WiFiAuditFlow(self)
        self.clients = WiFiClientsFlow(self)
        self.handshake = WiFiHandshakeFlow(self)
        self.evil_twin = WiFiEvilTwinFlow(self)
        self.internet_nat = WiFiInternetNatFlow(self)
        self.deauth = WiFiDeauthFlow(self)

    def render(self):
        """Renders the standardized WiFi Audit menu grouped by Passive / Offensive / Evidence."""
        shell, _token = self.mount_shell(
            title="WIFI AUDIT",
            on_back=self.app.views["home"].render,
            scrollable=True,
            max_items=30,
            check_resources={RES_WIFI_RF},
        )
        blocked = self.tasks.check_conflict({RES_WIFI_RF}) is not None

        # Section 1: Passive Recon
        self._section(shell.content, "PASSIVE RECON (0 TX)")
        NavRow(
            shell.content,
            text="WiFi Reconnaissance",
            subtitle="Single/Dual passive + honeypot",
            badge="PASSIVE",
            stripe=COLOR_ACCENT_STEEL,
            height=38,
            disabled=blocked,
            command=self.audit.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Connected Clients",
            subtitle="30s passive station MAC scan",
            badge="PASSIVE",
            stripe=COLOR_ACCENT_STEEL,
            height=38,
            disabled=blocked,
            command=self.clients.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Section 2: Active / Offensive TX
        self._section(shell.content, "OFFENSIVE / ACTIVE TX")
        NavRow(
            shell.content,
            text="Handshake Capture",
            subtitle="WPA/WPA2 capture + deauth injection",
            badge="TX",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            disabled=blocked,
            command=self.handshake.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Evil Twin Portal",
            subtitle="Rogue AP + captive portal + deauth",
            badge="AP+TX",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            disabled=blocked,
            command=self.evil_twin.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Evil Twin + Internet",
            subtitle="Open NAT AP + optional deauth & PCAP",
            badge="NAT",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            disabled=blocked,
            command=self.internet_nat.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Deauth Attack",
            subtitle="Single or dual-band 802.11 disconnect",
            badge="TX",
            stripe=COLOR_ACCENT_CRIMSON,
            height=38,
            disabled=blocked,
            command=self.deauth.start,
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Section 3: Saved Evidence Browsers (never locked by RF tasks!)
        self._section(shell.content, "SAVED EVIDENCE")
        browsers = [
            ("Browse WiFi Audits", BASE_DIR_WIFI_AUDIT, "WiFi Audits"),
            ("Browse Handshakes", BASE_DIR_WIFI, "Handshakes"),
            ("Browse Evil Twin", BASE_DIR_EVIL, "Evil Twin"),
            ("Browse Clients", BASE_DIR_CLIENTS, "Clients"),
        ]
        for label, base_dir, title in browsers:
            NavRow(
                shell.content,
                text=label,
                badge="FILES",
                stripe=COLOR_ACCENT_AMBER,
                height=ROW_H_COMPACT,
                command=lambda d=base_dir, t=title: self.app.views["explorer"].show_sessions(
                    d, t, self.render
                ),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    @staticmethod
    def _section(parent, text: str):
        tk.Label(
            parent,
            text=text,
            bg="#0A0A0C",
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
        ).pack(fill="x", padx=4, pady=(5, 2))


__all__ = ["WiFiView"]
