"""
dragonfly/ui/raspi/views/ducky_view.py - Monolith Deck Rubber Ducky (HID) view.

Upgrades:
- Replaces unstyled ttk.Radiobutton with touch-friendly ES | US SegmentedToggle.
- Displays live /dev/hidg0 availability status clearly at top of screen.
- Removes legacy emoji characters that render as tofu boxes on Pi OS Lite.
- Enforces Tier-2 2-step Arm-to-Confirm (ArmedButton, 5s) before USB HID injection
  to prevent accidental keystroke injection on target machines.
- Dedicated LiveRunScreen with sticky STOP PAYLOAD ActionDock & TaskCoordinator lock.
"""

from __future__ import annotations

import threading
import tkinter as tk

from dragonfly.ui.raspi.task_coordinator import RES_USB_HID
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_BG_CARD,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import (
    ArmedButton,
    EmptyState,
    InfoCard,
    NavRow,
    SegmentedToggle,
    TouchButton,
)

TASK_ID_DUCKY = "ducky_payload"


class DuckyView(BaseView):
    """Touch view for executing Rubber Ducky HID payloads on /dev/hidg0."""

    def __init__(self, app):
        super().__init__(app)
        self.layout_var = tk.StringVar(value="ES")
        self._active_payload = ""
        self._stop_btn = None

    @property
    def is_running(self) -> bool:
        return self.tasks.is_running(TASK_ID_DUCKY) or bool(self.services.ducky.is_running)

    def render(self):
        if self.is_running:
            self._render_live_payload()
            return

        hid_ok = self.services.ducky.is_hid_available()
        shell, _token = self.mount_shell(
            title="RUBBER DUCKY",
            on_back=self.app.views["home"].render,
            right_pill="HID OK" if hid_ok else "NO HID",
            right_pill_bg=COLOR_ACCENT_EMERALD_D if hid_ok else COLOR_ACCENT_AMBER,
            right_pill_fg=COLOR_ACCENT_EMERALD if hid_ok else COLOR_TEXT_ON_AMBER,
            scrollable=True,
            check_resources={RES_USB_HID},
        )
        blocked = self.tasks.check_conflict({RES_USB_HID}) is not None

        # Layout & HID readiness card
        card = InfoCard(
            shell.content,
            title="KEYBOARD LAYOUT & USB HID",
            stripe=COLOR_ACCENT_EMERALD if hid_ok else COLOR_ACCENT_AMBER,
        )
        card.pack(fill="x", padx=2, pady=(2, 5))

        seg = SegmentedToggle(
            card.body,
            options=[("ES (Spanish)", "ES"), ("US (English)", "US")],
            selected_value=self.layout_var.get(),
            on_change=lambda v: self.layout_var.set(v),
            height=28,
            accent=COLOR_ACCENT_CRIMSON,
        )
        seg.pack(fill="x")

        if not hid_ok:
            tk.Label(
                card.body,
                text="/dev/hidg0 missing. Enable HID profile in OS Utils.",
                bg=COLOR_BG_CARD,
                fg=COLOR_ACCENT_AMBER,
                font=FONT_MONO,
                anchor="w",
                wraplength=274,
            ).pack(fill="x", pady=(3, 0))

        payloads = self.services.ducky.list_payloads()
        if not payloads:
            EmptyState(
                shell.content,
                title="No payloads found",
                detail="Place .txt DuckyScript files inside payloads/.",
            ).pack(fill="x")
            return

        for p in payloads:
            row = NavRow(
                shell.content,
                text=p[:24],
                badge="HID",
                stripe=COLOR_ACCENT_CRIMSON,
                height=ROW_H_COMPACT,
                disabled=blocked,
                command=lambda name=p: self._render_confirm_payload(name),
            )
            row.pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def _render_confirm_payload(self, payload_name: str):
        """Tier-2 confirmation screen with 5 s ArmedButton before HID keystroke injection."""
        hid_ok = self.services.ducky.is_hid_available()
        layout = self.layout_var.get()

        shell, _token = self.mount_shell(
            title="LAUNCH PAYLOAD",
            on_back=self.render,
            scrollable=True,
            check_resources={RES_USB_HID},
        )
        blocked = self.tasks.check_conflict({RES_USB_HID}) is not None

        card = InfoCard(shell.content, title="HID INJECTION SUMMARY", stripe=COLOR_ACCENT_CRIMSON)
        card.pack(fill="x", padx=2, pady=(4, 6))
        tk.Label(
            card.body,
            text=payload_name,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text=f"Layout: {layout}  |  Device: {'/dev/hidg0 READY' if hid_ok else 'MISSING (/dev/hidg0)'}",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY if hid_ok else COLOR_ACCENT_AMBER,
            font=FONT_MONO,
            anchor="w",
            wraplength=274,
        ).pack(fill="x", pady=(2, 0))
        tk.Label(
            card.body,
            text="Focus target window. Payload waits 2 s before typing.",
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MICRO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x", pady=(3, 0))

        ArmedButton(
            shell.content,
            text="INJECT PAYLOAD (2-STEP)",
            confirm_text="CONFIRM HID INJECT",
            command=lambda: self._on_execute_payload(payload_name),
            variant="offensive",
            timeout_s=5,
            badge="HID",
            height=40,
            disabled=blocked,
        ).pack(fill="x", padx=2, pady=(4, 5))

        TouchButton(
            shell.content,
            text="CANCEL",
            command=self.render,
            variant="secondary",
            height=36,
        ).pack(fill="x", padx=2)

    def _on_execute_payload(self, payload_name: str):
        acq = self.tasks.acquire(
            task_id=TASK_ID_DUCKY,
            label=f"Ducky ({payload_name[:14]})",
            short_label="DUCKY",
            module_key="ducky",
            resources={RES_USB_HID},
            stop_fn=self._on_stop_payload,
            open_fn=self.render,
        )
        if not acq.ok:
            self.write_console(f"[!] {acq.message}")
            self.render()
            return

        layout = self.layout_var.get()
        self._active_payload = payload_name
        self._render_live_payload()

        def _worker():
            try:
                self.services.ducky.execute_payload(
                    payload_name, layout=layout, on_output=self.write_console
                )
            finally:
                self.tasks.release(TASK_ID_DUCKY)

                def _done():
                    if self._stop_btn is not None and self._stop_btn.winfo_exists():
                        self._stop_btn.set_text("FINISHED - RETURN")
                        self._stop_btn.set_variant("emerald")
                        self._stop_btn.set_disabled(False)
                        self._stop_btn._command = self.render

                self.run_on_ui(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_live_payload(self):
        _shell, stop_btn, _console, _token = self.mount_live_run(
            title="DUCKY ACTIVE",
            task_id=TASK_ID_DUCKY,
            summary_title=self._active_payload or "HID Payload",
            summary_detail=f"Layout: {self.layout_var.get()}  |  Target: /dev/hidg0",
            stop_label="STOP PAYLOAD",
            on_stop=self._on_stop_payload,
            on_hide=self.app.views["home"].render,
            stripe=COLOR_ACCENT_CRIMSON,
        )
        self._stop_btn = stop_btn

    def _on_stop_payload(self):
        if self._stop_btn is not None and self._stop_btn.winfo_exists():
            self._stop_btn.set_text("STOPPING...")
            self._stop_btn.set_disabled(True)

        def _stopper():
            self.services.ducky.stop_payload(on_output=self.write_console)
            self.tasks.release(TASK_ID_DUCKY)
            self.run_on_ui(self.render)

        threading.Thread(target=_stopper, daemon=True).start()
