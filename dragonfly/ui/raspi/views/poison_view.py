"""
dragonfly/ui/raspi/views/poison_view.py - USB network poisoning (PoisonTap) view for Raspberry Pi.
"""

import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame
from dragonfly.config import BASE_DIR_POISON


class PoisonView(BaseView):
    """
    Touch view to control the USB network poisoning attack (PoisonTap).
    """

    def __init__(self, app):
        super().__init__(app)
        self.btn_start = None
        self.btn_stop = None

    def render(self):
        """PoisonTap control menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="POISON (USB NET)", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        self.btn_start = scroll.add_button(
            "Start Poison Attack",
            self._on_start_attack,
            style='Danger.TButton',
            width=28
        )
        self.btn_stop = scroll.add_button(
            "Stop Attack",
            self._on_stop_attack,
            style='Gray.TButton',
            width=28
        )
        # Stop button starts disabled in gray
        if self.btn_stop:
            self.btn_stop.state(['disabled'])

        scroll.add_button("Browse Saved Logs", lambda: self.app.views['explorer'].show_sessions(BASE_DIR_POISON, "Poison Logs", self.render), style='Gray.TButton', width=28)

        self.show_console(parent=scroll.scrollable_frame)

        # If re-entering the view while an attack is active, reflect the running state
        if self.services.poison.is_running:
            self._apply_attack_state(True)

    def _apply_attack_state(self, running: bool):
        """Visually toggles Start/Stop buttons according to the attack state."""
        if self.btn_start and self.btn_start.winfo_exists():
            if running:
                self.btn_start.config(style='Gray.TButton')
                self.btn_start.state(['disabled'])
            else:
                self.btn_start.config(style='Danger.TButton')
                self.btn_start.state(['!disabled'])
        if self.btn_stop and self.btn_stop.winfo_exists():
            if running:
                self.btn_stop.config(style='Danger.TButton')
                self.btn_stop.state(['!disabled'])
            else:
                self.btn_stop.config(style='Gray.TButton')
                self.btn_stop.state(['disabled'])

    def _on_start_attack(self):
        if self.services.poison.is_running:
            return

        # Lock Start and enable Stop BEFORE launching the attack
        self._apply_attack_state(True)

        started = self.services.poison.start_attack(
            on_output=self.write_console,
            on_finish=lambda: self.run_on_ui(lambda: self._apply_attack_state(False))
        )
        if not started:
            self._apply_attack_state(False)

    def _on_stop_attack(self):
        # Disable immediately to prevent double taps
        if self.btn_stop and self.btn_stop.winfo_exists():
            self.btn_stop.config(style='Gray.TButton')
            self.btn_stop.state(['disabled'])

        self.services.poison.stop_attack(on_output=self.write_console)
        self._apply_attack_state(False)
