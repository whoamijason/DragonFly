"""
dragonfly/ui/raspi/views/recon_view.py - Monolith Deck Nmap reconnaissance view.

Features:
- Auto local IP detection (asynchronous, non-blocking).
- Compact Target Card with touch NumericKeypad (EDIT) + CIDR SegmentedToggle.
- All 13 NMAP_PROFILES rendered as clean neutral 36 px NavRows.
- Global TaskCoordinator lock (RES_CPU_HEAVY + RES_NET_ACTIVE) preventing OOM/overlap.
- Dedicated LiveRunScreen with sticky STOP SCAN ActionDock.
- Direct RESULTS button in TopBar to browse saved Nmap sessions.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.config import BASE_DIR_NMAP, NMAP_PROFILES
from dragonfly.ui.raspi.task_coordinator import RES_CPU_HEAVY, RES_NET_ACTIVE
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BORDER_DEFAULT,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_MICRO,
    FONT_MONO_LG,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import (
    InfoCard,
    NavRow,
    NumericKeypad,
    SegmentedToggle,
    TouchButton,
)

TASK_ID_NMAP = "recon_nmap"

_PROFILE_META = [
    "-sn", "Top 1000", "65535 TCP", "-sV", "-O", "Top 100 UDP",
    "vuln NSE", "-A -p-", "ACK FW", "enum NSE", "SSL/TLS", "route", "pipeline",
]


class ReconView(BaseView):
    """Controller and Monolith Deck view for Nmap network scans on Raspberry Pi."""

    def __init__(self, app):
        super().__init__(app)
        self.target_ip_var = tk.StringVar(value="127.0.0.1")
        self.cidr_mode_var = tk.StringVar(value="HOST")  # "HOST", "/8", "/16", "/24", "/32"
        self._active_target = ""
        self._active_profile = ""
        self._stop_btn = None

    @property
    def is_scanning(self) -> bool:
        return self.tasks.is_running(TASK_ID_NMAP)

    def _current_formatted_target(self) -> str:
        ip = self.target_ip_var.get().strip()
        mode = self.cidr_mode_var.get()
        if mode == "HOST":
            return ip
        return f"{ip}{mode}"

    def render(self):
        """Renders either the active LiveRunScreen or the standardized Recon menu."""
        if self.is_scanning:
            self._render_live_scan()
            return

        shell, token = self.mount_shell(
            title="RECON / NMAP",
            on_back=self.app.views["home"].render,
            right_pill="RESULTS",
            right_pill_bg=COLOR_BG_ELEVATED,
            right_pill_fg=COLOR_TEXT_PRIMARY,
            on_right_pill=lambda: self.app.views["explorer"].show_sessions(
                BASE_DIR_NMAP, "Nmap Results", self.render
            ),
            scrollable=True,
            max_items=40,
            check_resources={RES_CPU_HEAVY, RES_NET_ACTIVE},
        )
        blocked = self.tasks.check_conflict({RES_CPU_HEAVY, RES_NET_ACTIVE}) is not None

        # Target configuration card
        card = InfoCard(shell.content, title="TARGET SCOPE", stripe=COLOR_ACCENT_STEEL)
        card.pack(fill="x", padx=2, pady=(2, 5))

        top_row = tk.Frame(card.body, bg=COLOR_BG_CARD, bd=0)
        top_row.pack(fill="x", pady=(0, 4))

        self._target_lbl = tk.Label(
            top_row,
            text=self._current_formatted_target(),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO_LG,
            anchor="w",
        )
        self._target_lbl.pack(side="left", fill="x", expand=True)

        edit_btn = TouchButton(
            top_row,
            text="EDIT IP",
            command=self._open_keypad,
            variant="primary",
            height=28,
            font=FONT_MICRO,
        )
        edit_btn.configure(width=62)
        edit_btn.pack(side="right")

        # Touch-friendly CIDR SegmentedToggle (replaces unstyled Checkbutton + OptionMenu)
        cidr_seg = SegmentedToggle(
            card.body,
            options=[("HOST", "HOST"), ("/24", "/24"), ("/16", "/16"), ("/8", "/8"), ("/32", "/32")],
            selected_value=self.cidr_mode_var.get(),
            on_change=self._on_cidr_change,
            height=28,
            accent=COLOR_ACCENT_STEEL,
        )
        cidr_seg.pack(fill="x")

        # All 13 Nmap profiles as clean standardized rows
        for idx, (name, _) in enumerate(NMAP_PROFILES):
            meta = _PROFILE_META[idx] if idx < len(_PROFILE_META) else ""
            heavy = idx in (2, 6, 7, 12)
            row = NavRow(
                shell.content,
                text=name,
                badge=meta,
                stripe=COLOR_ACCENT_AMBER if heavy else COLOR_ACCENT_STEEL,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda i=idx: self._on_execute_scan(i),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))

        # Auto-detect local IP asynchronously on first open
        if self.target_ip_var.get() == "127.0.0.1":
            def _detect_ip():
                auto_ip = self.services.recon.get_auto_ip()
                if auto_ip and auto_ip != "127.0.0.1":
                    def _apply():
                        if self.target_ip_var.get() == "127.0.0.1":
                            self.target_ip_var.set(auto_ip)
                            self.write_console(f"[*] Detected IP: {auto_ip}")
                            if hasattr(self, "_target_lbl") and self._target_lbl.winfo_exists():
                                self._target_lbl.configure(text=self._current_formatted_target())
                    self.run_on_ui(_apply, token=token)

            threading.Thread(target=_detect_ip, daemon=True).start()

    def _on_cidr_change(self, val: str):
        self.cidr_mode_var.set(val)
        if hasattr(self, "_target_lbl") and self._target_lbl.winfo_exists():
            self._target_lbl.configure(text=self._current_formatted_target())

    def _open_keypad(self):
        keypad = NumericKeypad(self.app, self.target_ip_var, title="TARGET IP")
        self.app.wait_window(keypad)
        if hasattr(self, "_target_lbl") and self._target_lbl.winfo_exists():
            self._target_lbl.configure(text=self._current_formatted_target())

    def _on_execute_scan(self, profile_index: int):
        mode = self.cidr_mode_var.get()
        use_range = mode != "HOST"
        cidr = mode if use_range else "/24"
        target = self.services.recon.format_target(self.target_ip_var.get(), use_range, cidr)
        if not target:
            self.write_console(f"[!] Invalid target IP/CIDR: {self._current_formatted_target()}")
            self.app.open_log_drawer()
            return

        profile_name = NMAP_PROFILES[profile_index][0]
        acq = self.tasks.acquire(
            task_id=TASK_ID_NMAP,
            label=f"Nmap ({target})",
            short_label="NMAP",
            module_key="recon",
            resources={RES_CPU_HEAVY, RES_NET_ACTIVE},
            stop_fn=self._on_stop_scan,
            open_fn=self.render,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self.render()
            return

        self._active_target = target
        self._active_profile = profile_name
        self._render_live_scan()

        def _on_finish(_rc):
            self.tasks.release(TASK_ID_NMAP)

            def _restore():
                if self._stop_btn is not None and self._stop_btn.winfo_exists():
                    self._stop_btn.set_text("SCAN COMPLETE - RETURN")
                    self._stop_btn.set_variant("emerald")
                    self._stop_btn.set_disabled(False)
                    self._stop_btn._command = self.render
                if self.app.active_shell and self.app.active_shell.winfo_exists():
                    self.app.active_shell.topbar.set_right_pill(
                        "DONE", bg="#272730", fg="#10B981"
                    )

            self.run_on_ui(_restore)

        self.services.recon.start_scan(
            target=target,
            profile_index=profile_index,
            on_output=self.write_console,
            on_finish=_on_finish,
        )

    def _render_live_scan(self):
        _shell, stop_btn, _console, _token = self.mount_live_run(
            title="NMAP RUNNING",
            task_id=TASK_ID_NMAP,
            summary_title=self._active_profile or "Nmap Scan",
            summary_detail=f"Target: {self._active_target or self._current_formatted_target()}",
            stop_label="STOP NMAP SCAN",
            on_stop=self._on_stop_scan,
            on_hide=self.app.views["home"].render,
            stripe=COLOR_ACCENT_STEEL,
        )
        self._stop_btn = stop_btn

    def _on_stop_scan(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING NMAP...")
            self._stop_btn.set_disabled(True)

        def _stopper():
            self.services.recon.stop_scan(on_output=self.write_console)
            self.tasks.release(TASK_ID_NMAP)
            self.run_on_ui(self.render)

        threading.Thread(target=_stopper, daemon=True).start()
