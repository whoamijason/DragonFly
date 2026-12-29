"""
dragonfly/ui/desktop/views/mac_view.py - MAC address management and spoofing view for Desktop.
"""

import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER
)


class MacView(BaseView):
    """
    View for inspecting and modifying the MAC address of network interfaces.
    """

    def __init__(self, app):
        super().__init__(app)
        self.selected_iface_var = ctk.StringVar(value="")

    def render(self):
        """Draws the interface selector and MAC action buttons."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="MAC ADDRESS (MAC CHANGER)",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(10, 15))

        interfaces = self.services.mac.get_interfaces()
        if not interfaces:
            ctk.CTkLabel(self.main_frame, text="No network interfaces detected.",
                         text_color="#aaaaaa").pack(pady=20)
            return

        if not self.selected_iface_var.get() or self.selected_iface_var.get() not in interfaces:
            self.selected_iface_var.set(interfaces[0])

        sel_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        sel_frame.pack(pady=5)
        ctk.CTkLabel(sel_frame, text="Interface: ").pack(side="left")
        ctk.CTkOptionMenu(
            sel_frame,
            variable=self.selected_iface_var,
            values=interfaces,
            fg_color=COLOR_BTN_RED,
            button_color=COLOR_BTN_HOVER
        ).pack(side="left")

        # Action buttons
        ctk.CTkButton(
            self.main_frame, text="View Status",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, width=320,
            command=self._on_status
        ).pack(pady=5)

        ctk.CTkButton(
            self.main_frame, text="Random MAC",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, width=320,
            command=self._on_random
        ).pack(pady=5)

        ctk.CTkButton(
            self.main_frame, text="Reset Original (Factory)",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, width=320,
            command=self._on_reset
        ).pack(pady=5)

        ctk.CTkButton(
            self.main_frame, text="Same Vendor MAC (OUI)",
            fg_color=COLOR_BTN_RED, hover_color=COLOR_BTN_HOVER, width=320,
            command=self._on_same_vendor
        ).pack(pady=5)

        ctk.CTkButton(
            self.main_frame, text="Custom MAC",
            fg_color=COLOR_BTN_DANGER, hover_color=COLOR_BTN_DANGER_HOVER, width=320,
            command=self._on_custom
        ).pack(pady=5)

        self.show_console()

    def _on_status(self):
        iface = self.selected_iface_var.get()
        self.services.mac.show_status(iface, on_output=self.write_console)

    def _on_random(self):
        iface = self.selected_iface_var.get()
        self.services.mac.set_random(iface, on_output=self.write_console)

    def _on_reset(self):
        iface = self.selected_iface_var.get()
        self.services.mac.reset_original(iface, on_output=self.write_console)

    def _on_same_vendor(self):
        iface = self.selected_iface_var.get()
        self.services.mac.set_same_vendor(iface, on_output=self.write_console)

    def _on_custom(self):
        dialog = ctk.CTkInputDialog(text="Enter the new MAC address (XX:XX:XX:XX:XX:XX):", title="Custom MAC")
        custom_mac = dialog.get_input()
        if custom_mac:
            iface = self.selected_iface_var.get()
            self.services.mac.set_custom(iface, custom_mac, on_output=self.write_console)
