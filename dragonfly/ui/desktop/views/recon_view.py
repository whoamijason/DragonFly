"""
dragonfly/ui/desktop/views/recon_view.py - Reconnaissance and intelligence view using Nmap for Desktop.
"""

import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DISABLED,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER
)
from dragonfly.config import NMAP_PROFILES, BASE_DIR_NMAP


class ReconView(BaseView):
    """
    Interactive view for launching and monitoring Nmap scans.
    """

    def __init__(self, app):
        super().__init__(app)
        self.target_ip_var = ctk.StringVar(value="127.0.0.1")
        self.use_range_var = ctk.BooleanVar(value=False)
        self.cidr_range_var = ctk.StringVar(value="/24")
        self.scan_buttons = []
        self.btn_stop = None

    def render(self):
        """Draws the target configuration panel and Nmap scan profiles."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="RECONNAISSANCE & INTELLIGENCE (NMAP)",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(10, 5))

        # Target configuration
        config_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        config_frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(config_frame, text="Target IP:").pack(side="left", padx=5)
        entry_target = ctk.CTkEntry(config_frame, textvariable=self.target_ip_var, width=150)
        entry_target.pack(side="left", padx=5)

        chk_range = ctk.CTkCheckBox(config_frame, text="Use range", variable=self.use_range_var)
        chk_range.pack(side="left", padx=10)

        ctk.CTkOptionMenu(config_frame, values=["/24", "/16", "/8"],
                          variable=self.cidr_range_var, width=60).pack(side="left", padx=5)

        ctk.CTkButton(
            config_frame,
            text="Update",
            width=80,
            fg_color=COLOR_BTN_RED,
            command=self._on_update_target
        ).pack(side="left", padx=10)

        # Nmap profile buttons
        btn_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=10)
        btn_frame.grid_columnconfigure((0, 1), weight=1)

        self.scan_buttons = []
        for i, (name, _) in enumerate(NMAP_PROFILES):
            row = i // 2
            col = i % 2
            btn = ctk.CTkButton(
                btn_frame,
                text=name,
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                command=lambda idx=i: self._on_execute_scan(idx)
            )
            btn.grid(row=row, column=col, padx=5, pady=5, sticky="ew")
            self.scan_buttons.append({"widget": btn, "color": COLOR_BTN_RED})

        # Stop button
        self.btn_stop = ctk.CTkButton(
            self.main_frame,
            text="STOP SCAN",
            fg_color=COLOR_BTN_DISABLED,
            state="disabled",
            command=self._on_stop_scan
        )
        self.btn_stop.pack(pady=(10, 5))

        # Browse button
        btn_explore = ctk.CTkButton(
            self.main_frame,
            text="BROWSE SAVED RESULTS",
            fg_color=COLOR_BTN_GRAY,
            hover_color=COLOR_BTN_GRAY_HOVER,
            height=40,
            command=lambda: self.app.views['explorer'].show_sessions(BASE_DIR_NMAP, "Nmap Results", self.render)
        )
        btn_explore.pack(pady=(5, 15))
        self.scan_buttons.append({"widget": btn_explore, "color": COLOR_BTN_GRAY})

        self.show_console()

        # Auto-detect local IP if still set to 127.0.0.1
        if self.target_ip_var.get() == "127.0.0.1":
            auto_ip = self.services.recon.get_auto_ip()
            if auto_ip != "127.0.0.1":
                self.target_ip_var.set(auto_ip)
                self.write_console(f"[*] Local network auto-detected: {auto_ip}")

    def _on_update_target(self):
        target = self.services.recon.format_target(
            self.target_ip_var.get(),
            self.use_range_var.get(),
            self.cidr_range_var.get()
        )
        if target:
            self.write_console(f"[+] Target updated: {target}")
        else:
            self.write_console("[!] Invalid target. Use IPv4 format and mask /8, /16, /24, /32.")

    def _on_execute_scan(self, profile_index: int):
        target = self.services.recon.format_target(
            self.target_ip_var.get(),
            self.use_range_var.get(),
            self.cidr_range_var.get()
        )
        if not target:
            self.write_console("[!] Invalid target. Command will not be executed.")
            return

        # Lock buttons
        for item in self.scan_buttons:
            try:
                item["widget"].configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
            except Exception:
                pass

        if self.btn_stop and self.btn_stop.winfo_exists():
            self.btn_stop.configure(state="normal", fg_color=COLOR_BTN_DANGER)

        def on_finish(rc):
            def restore():
                for item in self.scan_buttons:
                    try:
                        item["widget"].configure(state="normal", fg_color=item["color"])
                    except Exception:
                        pass
                if self.btn_stop and self.btn_stop.winfo_exists():
                    self.btn_stop.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
            self.run_on_ui(restore)

        self.services.recon.start_scan(
            target=target,
            profile_index=profile_index,
            on_output=self.write_console,
            on_finish=on_finish
        )

    def _on_stop_scan(self):
        self.services.recon.stop_scan(on_output=self.write_console)
