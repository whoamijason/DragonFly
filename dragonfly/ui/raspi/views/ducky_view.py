"""
dragonfly/ui/raspi/views/ducky_view.py - Rubber Ducky HID injection view for Raspberry Pi.
Allows selecting payloads from payloads/ and executing them by emulating a USB keyboard (/dev/hidg0).
"""

import threading
import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame


class DuckyView(BaseView):
    """
    Touch view for executing Rubber Ducky payloads on the Raspberry Pi Zero 2 WH.
    """

    def __init__(self, app):
        super().__init__(app)
        self.layout_var = tk.StringVar(value="ES")
        self.payload_buttons = []
        self.btn_stop_ducky = None

    def render(self):
        """Lists available payloads and the keyboard layout selector."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="RUBBER DUCKY (HID)", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        # Layout selection
        lay_frame = ttk.Frame(scroll.scrollable_frame, style='Dark.TFrame')
        lay_frame.pack(fill='x', padx=10, pady=2)
        ttk.Label(lay_frame, text="Layout: ", style='Dark.TLabel').pack(side='left')
        ttk.Radiobutton(lay_frame, text="ES (Spanish)", variable=self.layout_var, value="ES").pack(side='left', padx=2)
        ttk.Radiobutton(lay_frame, text="US (English)", variable=self.layout_var, value="US").pack(side='left', padx=2)

        # Payload buttons (instance references to lock them while executing)
        self.payload_buttons = []
        payloads = self.services.ducky.list_payloads()
        if not payloads:
            ttk.Label(scroll.scrollable_frame, text="No .txt payloads in payloads/", style='Gray.TLabel').pack(pady=10)
        else:
            for p in payloads:
                btn = scroll.add_button(
                    text=f"⚡ {p[:22]}",
                    command=lambda name=p: self._on_execute_payload(name),
                    style='Red.TButton',
                    width=28
                )
                if btn:
                    self.payload_buttons.append(btn)

        # Stop Payload button (starts disabled in gray)
        self.btn_stop_ducky = scroll.add_button(
            text="STOP PAYLOAD",
            command=self._on_stop_payload,
            style='Gray.TButton',
            width=28
        )
        if self.btn_stop_ducky:
            self.btn_stop_ducky.state(['disabled'])

        self.show_console(parent=scroll.scrollable_frame)

        # If re-entering the view with an active payload, reflect the locked state
        if self.services.ducky.is_running:
            self._apply_payload_state(True)

    def _apply_payload_state(self, running: bool):
        """
        Locks or restores payload buttons and the Stop button.
        Uses btn.state([...]) for consistent touch locking with flat ttk styles.
        """
        for btn in self.payload_buttons:
            if btn and btn.winfo_exists():
                if running:
                    btn.config(style='Gray.TButton')
                    btn.state(['disabled'])
                else:
                    btn.config(style='Red.TButton')
                    btn.state(['!disabled'])
        if self.btn_stop_ducky and self.btn_stop_ducky.winfo_exists():
            if running:
                self.btn_stop_ducky.config(style='Danger.TButton')
                self.btn_stop_ducky.state(['!disabled'])
            else:
                self.btn_stop_ducky.config(style='Gray.TButton')
                self.btn_stop_ducky.state(['disabled'])

    def _on_execute_payload(self, payload_name: str):
        if self.services.ducky.is_running:
            self.write_console("[!] A payload is already running.")
            return

        layout = self.layout_var.get()

        # 1. Lock payload buttons and enable Stop
        self._apply_payload_state(True)

        def worker():
            # 2. Launch the payload (terminable subprocess) off the GUI thread
            try:
                self.services.ducky.execute_payload(
                    payload_name, layout=layout, on_output=self.write_console
                )
            finally:
                # 3. Restore visual states on the UI thread
                self.run_on_ui(lambda: self._apply_payload_state(False))

        threading.Thread(target=worker, daemon=True).start()

    def _on_stop_payload(self):
        """Aborts the running payload and restores buttons."""
        # Disable immediately to prevent double taps
        if self.btn_stop_ducky and self.btn_stop_ducky.winfo_exists():
            self.btn_stop_ducky.config(style='Gray.TButton')
            self.btn_stop_ducky.state(['disabled'])

        self.services.ducky.stop_payload(on_output=self.write_console)
        self._apply_payload_state(False)
