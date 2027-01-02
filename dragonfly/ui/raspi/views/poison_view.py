"""
dragonfly/ui/raspi/views/poison_view.py - Monolith Deck PoisonTap (USB Network) view.

Upgrades:
- Displays live USB OTG network profile readiness (ECM / RNDIS / Composite).
- Uses Tier-2 ArmedButton (5 s 2-step confirmation) to prevent accidental network poisoning.
- Acquires TaskCoordinator locks (`RES_USB_NET`, `RES_DNSMASQ`) preventing collision with
  Evil Twin or USB OTG hot-swap.
- Dedicated LiveRunScreen with sticky STOP POISON ActionDock and direct Results browser.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.config import BASE_DIR_POISON
from dragonfly.ui.raspi.task_coordinator import RES_DNSMASQ, RES_USB_NET
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ArmedButton, InfoCard, NavRow, TouchButton

TASK_ID_POISON = "poison_attack"
_NET_PROFILES = {"ecm", "rndis", "hid_ecm", "hid_rndis"}


class PoisonView(BaseView):
    """Touch view controlling the USB Ethernet poisoning attack (PoisonTap / Responder)."""

    def __init__(self, app):
        super().__init__(app)
        self._stop_btn = None

    @property
    def is_running(self) -> bool:
        return self.tasks.is_running(TASK_ID_POISON) or bool(self.services.poison.is_running)

    def render(self):
        if self.is_running:
            self._render_live_poison()
            return

        status = {}
        try:
            status = self.services.system.get_usb_gadget_status() or {}
        except Exception:
            pass
        profile = str(status.get("profile") or "none")
        is_periph = bool(status.get("peripheral"))
        net_ready = is_periph and profile in _NET_PROFILES

        shell, _token = self.mount_shell(
            title="POISONTAP",
            on_back=lambda: self.app.views["home"].render(1),
            right_pill="LOGS",
            right_pill_bg=COLOR_BG_ELEVATED,
            right_pill_fg=COLOR_TEXT_PRIMARY,
            on_right_pill=lambda: self.app.views["explorer"].show_sessions(
                BASE_DIR_POISON, "Poison Logs", self.render
            ),
            scrollable=True,
            check_resources={RES_USB_NET, RES_DNSMASQ},
        )
        blocked = self.tasks.check_conflict({RES_USB_NET, RES_DNSMASQ}) is not None

        # USB network profile status card
        card = InfoCard(
            shell.content,
            title="USB ETHERNET GADGET STATUS",
            stripe=COLOR_ACCENT_EMERALD if net_ready else COLOR_ACCENT_AMBER,
        )
        card.pack(fill="x", padx=2, pady=(2, 6))

        mode_str = f"OTG: {'PERIPHERAL' if is_periph else 'HOST'}  |  Profile: {profile.upper()}"
        tk.Label(
            card.body,
            text="USB NET READY" if net_ready else "REQUIRES ECM / RNDIS PROFILE",
            bg=COLOR_BG_CARD,
            fg=COLOR_ACCENT_EMERALD if net_ready else COLOR_ACCENT_AMBER,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text=mode_str,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
        ).pack(fill="x", pady=(1, 0))

        # Tier-2 Arm-to-Confirm launch button
        ArmedButton(
            shell.content,
            text="START POISON ATTACK",
            confirm_text="CONFIRM POISON START",
            command=self._on_start_attack,
            variant="offensive",
            timeout_s=5,
            badge="USB",
            height=40,
            disabled=blocked,
        ).pack(fill="x", padx=2, pady=(2, 5))

        if not net_ready:
            NavRow(
                shell.content,
                text="Switch USB OTG Profile",
                subtitle="Select Poison Windows (RNDIS) or Mac/Linux (ECM)",
                badge="OTG",
                stripe=COLOR_ACCENT_AMBER,
                height=38,
                command=self.app.views["utils"]._flow_usb_profiles,
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

        NavRow(
            shell.content,
            text="Browse Saved Logs",
            badge="FILES",
            height=ROW_H_COMPACT,
            command=lambda: self.app.views["explorer"].show_sessions(
                BASE_DIR_POISON, "Poison Logs", self.render
            ),
        ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _on_start_attack(self):
        if self.is_running:
            self._render_live_poison()
            return

        acq = self.tasks.acquire(
            task_id=TASK_ID_POISON,
            label="PoisonTap (USB Net)",
            short_label="POISON",
            module_key="poison",
            resources={RES_USB_NET, RES_DNSMASQ},
            stop_fn=self._on_stop_attack,
            open_fn=self.render,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self.render()
            return

        self._render_live_poison()

        def _on_finish():
            self.tasks.release(TASK_ID_POISON)

            def _done():
                if self._stop_btn is not None and self._stop_btn.winfo_exists():
                    self._stop_btn.set_text("SESSION ENDED - RETURN")
                    self._stop_btn.set_variant("emerald")
                    self._stop_btn.set_disabled(False)
                    self._stop_btn._command = self.render

            self.run_on_ui(_done)

        started = self.services.poison.start_attack(
            on_output=self.write_console,
            on_finish=_on_finish,
        )
        if not started:
            self.tasks.release(TASK_ID_POISON)
            self.render()

    def _render_live_poison(self):
        _shell, stop_btn, _console, _token = self.mount_live_run(
            title="POISON ACTIVE",
            task_id=TASK_ID_POISON,
            summary_title="USB Network Poisoning (Responder + DHCP)",
            summary_detail="Intercepting LLMNR/NBT-NS/mDNS traffic on usb0",
            stop_label="STOP POISON & RESTORE",
            on_stop=self._on_stop_attack,
            on_hide=lambda: self.app.views["home"].render(1),
            stripe=COLOR_ACCENT_CRIMSON,
        )
        self._stop_btn = stop_btn

    def _on_stop_attack(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING & RESTORING...")
            self._stop_btn.set_disabled(True)
        self.tasks.update(TASK_ID_POISON, atomic=True)

        def _stopper():
            try:
                self.services.poison.stop_attack(on_output=self.write_console)
            finally:
                self.tasks.release(TASK_ID_POISON)
                self.app.refresh_hud_now()
                self.run_on_ui(self.render)

        threading.Thread(target=_stopper, daemon=True).start()
