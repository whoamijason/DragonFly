"""
dragonfly/ui/raspi/views/recon_view.py - Nmap scanning view for Raspberry Pi.
Uses touch NumericKeypad to enter IP addresses on the 320x240 screen.
"""

import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame, NumericKeypad
from dragonfly.config import NMAP_PROFILES, BASE_DIR_NMAP


class ReconView(BaseView):
    """
    Controller and touch view for Nmap network scans on Raspberry Pi.
    """

    def __init__(self, app):
        super().__init__(app)
        self.target_ip_var = tk.StringVar(value="127.0.0.1")
        self.use_range_var = tk.BooleanVar(value=False)
        self.cidr_range_var = tk.StringVar(value="/24")
        self.scan_buttons = []
        self.btn_stop = None
        # Atomic anti-double-tap flag: prevents simultaneous Nmap scans
        self.is_scanning = False

    def render(self):
        """Renders the Nmap menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="RECONNAISSANCE (NMAP)", style='Title.TLabel').pack(pady=2)

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        # IP input with popup numeric keypad button
        ip_frame = ttk.Frame(scroll.scrollable_frame, style='Dark.TFrame')
        ip_frame.pack(fill='x', padx=10, pady=3)

        ttk.Label(ip_frame, text="IP: ", style='Dark.TLabel').pack(side='left')
        ent_ip = ttk.Entry(ip_frame, textvariable=self.target_ip_var, width=15, style='Dark.TEntry')
        ent_ip.pack(side='left', padx=2)

        def open_keypad():
            keypad = NumericKeypad(self.app, self.target_ip_var)
            self.app.wait_window(keypad)

        ttk.Button(ip_frame, text="⌨", width=3, style='Gray.TButton', command=open_keypad).pack(side='left', padx=2)

        # CIDR Range
        range_frame = ttk.Frame(scroll.scrollable_frame, style='Dark.TFrame')
        range_frame.pack(fill='x', padx=10, pady=2)

        ttk.Checkbutton(range_frame, text="Range", variable=self.use_range_var).pack(side='left')
        ttk.OptionMenu(range_frame, self.cidr_range_var, self.cidr_range_var.get(),
                       "/24", "/16", "/8", "/32", style='Dark.TMenubutton').pack(side='left', padx=4)

        self.scan_buttons = []
        # Nmap scan buttons
        for i, (name, _) in enumerate(NMAP_PROFILES):
            btn = scroll.add_button(
                text=name,
                command=lambda idx=i: self._on_execute_scan(idx),
                style='Red.TButton',
                width=28
            )
            self.scan_buttons.append(btn)

        # Stop button (starts disabled until a scan is running)
        self.btn_stop = scroll.add_button(
            text="STOP SCAN",
            command=self._on_stop_scan,
            style='Gray.TButton',
            width=28
        )
        if self.btn_stop:
            self.btn_stop.state(['disabled'])

        # Browse button
        scroll.add_button(
            text="View Saved Results",
            command=lambda: self.app.views['explorer'].show_sessions(BASE_DIR_NMAP, "Nmap Results", self.render),
            style='Gray.TButton',
            width=28
        )

        self.show_console(parent=scroll.scrollable_frame)

        # If re-entering the view while a scan is active, reflect the locked state
        if self.is_scanning:
            self._apply_scanning_state(True)

        if self.target_ip_var.get() == "127.0.0.1":
            auto_ip = self.services.recon.get_auto_ip()
            if auto_ip != "127.0.0.1":
                self.target_ip_var.set(auto_ip)
                self.write_console(f"[*] Detected IP: {auto_ip}")

    def _apply_scanning_state(self, scanning: bool):
        """
        Locks or restores scan buttons and the Stop button.
        Uses btn.state([...]) (not configure(state=...)) to consistently block
        touch events on flat ttk styles.
        """
        for btn in self.scan_buttons:
            if btn and btn.winfo_exists():
                if scanning:
                    btn.config(style='Gray.TButton')
                    btn.state(['disabled'])
                else:
                    btn.config(style='Red.TButton')
                    btn.state(['!disabled'])
        if self.btn_stop and self.btn_stop.winfo_exists():
            if scanning:
                self.btn_stop.config(style='Danger.TButton')
                self.btn_stop.state(['!disabled'])
            else:
                self.btn_stop.config(style='Gray.TButton')
                self.btn_stop.state(['disabled'])

    def _on_execute_scan(self, profile_index: int):
        # Guard against queued touch events: without it, multiple simultaneous
        # Nmap instances could launch and exhaust the Zero 2 WH's 512MB RAM.
        if self.is_scanning:
            self.write_console("[!] A scan is already running.")
            return

        target = self.services.recon.format_target(
            self.target_ip_var.get(),
            self.use_range_var.get(),
            self.cidr_range_var.get()
        )
        if not target:
            self.write_console("[!] Invalid target.")
            return

        self.is_scanning = True
        self._apply_scanning_state(True)

        def on_finish(rc):
            def restore():
                self.is_scanning = False
                self._apply_scanning_state(False)
            self.run_on_ui(restore)

        self.services.recon.start_scan(
            target=target,
            profile_index=profile_index,
            on_output=self.write_console,
            on_finish=on_finish
        )

    def _on_stop_scan(self):
        # Disable immediately to prevent double taps; the scan's on_finish
        # callback restores the buttons once the process terminates (pkill).
        if self.btn_stop and self.btn_stop.winfo_exists():
            self.btn_stop.config(style='Gray.TButton')
            self.btn_stop.state(['disabled'])
        self.services.recon.stop_scan(on_output=self.write_console)
