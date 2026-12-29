"""
dragonfly/services/mac_service.py - MAC address inspection and management service.
Supports randomized MAC, factory reset, same-vendor OUI, and custom MAC assignment.
"""

import re
from dragonfly.core.executor import CommandExecutor
from dragonfly.core.hardware import get_network_interfaces


class MacService:
    """
    Manages inspection and modification of hardware (MAC) addresses on network interfaces.
    """

    MAC_PATTERN = r"^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$"

    def __init__(self, executor: CommandExecutor = None):
        self.executor = executor or CommandExecutor()

    def get_interfaces(self):
        """Returns available network interfaces."""
        return get_network_interfaces()

    @classmethod
    def validate_mac(cls, mac: str) -> bool:
        """Validates that a string matches a 48-bit MAC address format."""
        if not mac:
            return False
        return bool(re.match(cls.MAC_PATTERN, mac.strip()))

    def show_status(self, iface: str, on_output=None, on_finish=None):
        """Shows the current and permanent hardware MAC address of the interface."""
        cmd = f"sudo macchanger -s {iface}"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    def set_random(self, iface: str, on_output=None, on_finish=None):
        """Assigns a fully randomized MAC address."""
        cmd = f"sudo ifconfig {iface} down && sudo macchanger -r {iface} && sudo ifconfig {iface} up"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    def reset_original(self, iface: str, on_output=None, on_finish=None):
        """Restores the factory hardware MAC address."""
        cmd = f"sudo ifconfig {iface} down && sudo macchanger -p {iface} && sudo ifconfig {iface} up"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    def set_same_vendor(self, iface: str, on_output=None, on_finish=None):
        """Generates a random MAC address while preserving the original vendor OUI prefix."""
        cmd = f"sudo ifconfig {iface} down && sudo macchanger -a {iface} && sudo ifconfig {iface} up"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    def set_custom(self, iface: str, custom_mac: str, on_output=None, on_finish=None):
        """
        Assigns a specific MAC address after validating its syntax.
        """
        mac_clean = custom_mac.strip() if custom_mac else ""
        if not self.validate_mac(mac_clean):
            if on_output:
                on_output(f"[!] Invalid MAC format: '{custom_mac}'. Use format XX:XX:XX:XX:XX:XX.")
            if on_finish:
                on_finish(-1)
            return None

        cmd = f"sudo ifconfig {iface} down && sudo macchanger -m {mac_clean} {iface} && sudo ifconfig {iface} up"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)
