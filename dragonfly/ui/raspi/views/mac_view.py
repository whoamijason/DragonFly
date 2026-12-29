"""
dragonfly/ui/raspi/views/mac_view.py - MAC Changer view for Raspberry Pi.
Allows setting a random, factory, same-vendor, or manual MAC address via FullKeyboard.
"""

import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame, FullKeyboard


class MacView(BaseView):
    """
    Hardware (MAC) address spoofing view for Raspberry Pi.
    """

    def __init__(self, app):
        super().__init__(app)
        self.iface_var = tk.StringVar(value="")

    def render(self):
        """Renders the MAC Changer menu."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ttk.Label(self.main_frame, text="MAC ADDRESS", style='Title.TLabel').pack(pady=2)

        interfaces = self.services.mac.get_interfaces()
        if not interfaces:
            ttk.Label(self.main_frame, text="No interfaces.", style='Dark.TLabel').pack()
            return

        scroll = ScrollableFrame(self.main_frame, max_items=10)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        if not self.iface_var.get() or self.iface_var.get() not in interfaces:
            self.iface_var.set(interfaces[0])

        sel_frame = ttk.Frame(scroll.scrollable_frame, style='Dark.TFrame')
        sel_frame.pack(pady=3)
        ttk.Label(sel_frame, text="Iface: ", style='Dark.TLabel').pack(side='left')
        ttk.OptionMenu(sel_frame, self.iface_var, self.iface_var.get(),
                       *interfaces, style='Dark.TMenubutton').pack(side='left')

        scroll.add_button("Show Status", self._on_status, style='Red.TButton', width=28)
        scroll.add_button("Random MAC", self._on_random, style='Red.TButton', width=28)
        scroll.add_button("Reset Original", self._on_reset, style='Red.TButton', width=28)
        scroll.add_button("Same Vendor", self._on_same_vendor, style='Red.TButton', width=28)
        scroll.add_button("Custom MAC", self._on_custom, style='Danger.TButton', width=28)

        self.show_console(parent=scroll.scrollable_frame)

    def _on_status(self):
        self.services.mac.show_status(self.iface_var.get(), on_output=self.write_console)

    def _on_random(self):
        self.services.mac.set_random(self.iface_var.get(), on_output=self.write_console)

    def _on_reset(self):
        self.services.mac.reset_original(self.iface_var.get(), on_output=self.write_console)

    def _on_same_vendor(self):
        self.services.mac.set_same_vendor(self.iface_var.get(), on_output=self.write_console)

    def _on_custom(self):
        mac_var = tk.StringVar()
        keyboard = FullKeyboard(self.app, mac_var, title="MAC (e.g. 00:11...)")
        self.app.wait_window(keyboard)
        new_mac = mac_var.get().strip()

        if new_mac == "CANCELLED" or not new_mac:
            self.write_console("[*] Cancelled.")
            return

        self.services.mac.set_custom(self.iface_var.get(), new_mac, on_output=self.write_console)
