"""
dragonfly/services/system_service.py - Operating system and hardware support service.
Manages Wi-Fi networks (nmcli), Bluetooth (bluetoothctl), hardware metrics, and USB OTG profiles.
"""

import os
import re
import subprocess
from dragonfly.core.executor import CommandExecutor
from dragonfly.core.hardware import get_network_interfaces, get_bluetooth_interfaces
from dragonfly.core.subprocess_utils import safe_run, safe_check_output
from dragonfly.core import usb_gadget


class SystemService:
    """
    Manages OS utilities, wireless connections, and peripheral configuration.
    """

    def __init__(self, executor: CommandExecutor = None):
        self.executor = executor or CommandExecutor()

    # -------------------------------------------------------------
    # WI-FI NETWORK MANAGEMENT (NMCLI CLIENT)
    # -------------------------------------------------------------
    def scan_wifi_networks(self, iface: str):
        """
        Scans available access points for connection using nmcli.
        Returns a list of dicts [{'ssid': ..., 'security': ..., 'signal': ...}].
        """
        cmd = f"sudo nmcli -t -f SSID,SECURITY,SIGNAL dev wifi list ifname {iface} --rescan yes"
        stdout, stderr, rc = self.executor.run_sync(cmd)
        networks = []
        seen_ssids = set()
        for line in stdout.splitlines():
            parts = line.split(":")
            if parts and parts[0].strip():
                ssid = parts[0].strip()
                if ssid not in seen_ssids:
                    seen_ssids.add(ssid)
                    sec = parts[1].strip() if len(parts) > 1 else "Open"
                    sig = parts[2].strip() if len(parts) > 2 else ""
                    networks.append({"ssid": ssid, "security": sec, "signal": sig})
        return networks

    def connect_wifi(self, iface: str, ssid: str, password: str = None, on_output=None, on_finish=None):
        """
        Connects the Wi-Fi interface to an access point via NetworkManager.
        """
        if password:
            cmd = f"sudo nmcli dev wifi connect '{ssid}' password '{password}' ifname '{iface}'"
        else:
            cmd = f"sudo nmcli dev wifi connect '{ssid}' ifname '{iface}'"
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    # -------------------------------------------------------------
    # BLUETOOTH MANAGEMENT (BLUETOOTHCTL)
    # -------------------------------------------------------------
    def get_bluetooth_adapters(self):
        """Returns local Bluetooth adapters."""
        return get_bluetooth_interfaces()

    def scan_bluetooth(self, duration: int = 10):
        """
        Scans nearby Bluetooth devices for the specified duration.
        Returns a list of (mac, name) tuples.
        """
        try:
            safe_run(f"sudo bluetoothctl --timeout {duration} scan on", shell=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            output = safe_check_output("sudo bluetoothctl devices", shell=True, text=True)
            devices = []
            for line in output.splitlines():
                parts = line.split(" ")
                if len(parts) >= 3 and parts[0] == "Device":
                    mac = parts[1]
                    name = " ".join(parts[2:])
                    devices.append((mac, name))
            return devices
        except Exception:
            return []

    def pair_and_connect_bluetooth(self, mac: str, on_output=None) -> str:
        """
        Pairs and establishes a connection with a Bluetooth device by MAC address.
        """
        try:
            if on_output:
                on_output(f"[*] Pairing with {mac}...")
            pair = safe_run(f"sudo bluetoothctl -- pair {mac}", shell=True, capture_output=True, text=True, timeout=30)
            if "Pairing successful" in pair.stdout or "Paired: yes" in pair.stdout:
                if on_output:
                    on_output("[+] Pairing successful. Connecting...")
                conn = safe_run(f"sudo bluetoothctl -- connect {mac}", shell=True, capture_output=True, text=True, timeout=30)
                if "Connection successful" in conn.stdout or "Connected: yes" in conn.stdout:
                    return "SUCCESS: Device connected."
                return f"ERROR: Connection failed ({conn.stderr.strip()})"
            return f"ERROR: Pairing failed ({pair.stderr.strip()})"
        except Exception as e:
            return f"EXCEPTION: {e}"

    # -------------------------------------------------------------
    # METRICS AND POWER CONTROL
    # -------------------------------------------------------------
    def get_system_metrics(self, metric_type: str, on_output=None, on_finish=None):
        """
        Runs OS telemetry commands:
        'storage', 'memory', 'cpu', 'connections'.
        """
        commands = {
            "storage": "df -h",
            "memory": "free -h",
            "cpu": "ps aux --sort=-%cpu | head -n 15",
            "connections": "ss -tulnp"
        }
        cmd = commands.get(metric_type, "uptime")
        return self.executor.run_async(cmd, on_output=on_output, on_finish=on_finish)

    def power_off(self):
        """Safely shuts down the system."""
        safe_run("sudo poweroff", shell=True)

    def reboot(self):
        """Safely reboots the system."""
        safe_run("sudo reboot", shell=True)

    # -------------------------------------------------------------
    # USB OTG PROFILES (RASPBERRY PI ZERO) - COMPOSITE GADGET
    # -------------------------------------------------------------
    def get_usb_gadget_status(self) -> dict:
        """
        Returns the current USB gadget status (active profile, OTG mode,
        interfaces, boot service) for display in the UI.
        """
        return usb_gadget.status()

    def configure_usb_gadget_profile(self, mode: str, on_output=None) -> dict:
        """
        Applies a USB OTG profile.

        - Gadget profiles (hid, ecm, rndis, hid_ecm, hid_rndis): built and
          HOT-SWAPPED when the port is already in peripheral mode (no reboot).
        - Host profile: updates config.txt, disables the gadget, and requires reboot.
        - If the port was in host mode and a gadget profile is requested, it is
          scheduled for the next boot and a single reboot is requested.

        Returns {'ok': bool, 'mode': 'live'|'reboot'|'error', 'message': str}.
        """
        log = on_output if callable(on_output) else (lambda _m: None)
        key = usb_gadget.normalize_profile(mode)

        if key == "host":
            usb_gadget.teardown(log)
            usb_gadget.set_dr_mode("host", log)
            usb_gadget.disable_service(log)
            return {
                "ok": True,
                "mode": "reboot",
                "message": "[!] Host mode configured. The system will shut down so you can reconnect USB peripherals.",
            }

        if key not in usb_gadget.PROFILES:
            log(f"[!] Unsupported profile: {mode}")
            return {"ok": False, "mode": "error", "message": f"Unsupported profile: {mode}"}

        # Keep boot assets (script + systemd) and persisted profile up to date.
        usb_gadget.install_boot_assets(log)
        usb_gadget.persist_profile(key, log)

        if not usb_gadget.is_peripheral_mode():
            # OTG is in host mode: schedule profile and request ONE reboot.
            usb_gadget.set_dr_mode("peripheral", log)
            usb_gadget.enable_service(log)
            label = usb_gadget.PROFILE_LABELS.get(key, key)
            message = (
                f"[!] OTG port was in Host mode. Profile '{label}' scheduled: "
                "REBOOT the Raspberry Pi to activate it. Subsequent profile switches will be live."
            )
            log(message)
            return {"ok": True, "mode": "reboot", "message": message}

        # Peripheral mode: live hot-swap without rebooting.
        if usb_gadget.current_profile() == key:
            log(f"[*] Profile '{key}' is already active.")
            return {"ok": True, "mode": "live", "message": f"Profile '{key}' was already active."}

        log(f"[*] Hot-swapping USB gadget to profile '{key}'...")
        ok = usb_gadget.apply(key, log)
        if ok:
            label = usb_gadget.PROFILE_LABELS.get(key, key)
            message = f"[+] Profile '{label}' active live (no reboot required)."
            log(message)
            return {"ok": True, "mode": "live", "message": message}

        message = f"[!] Could not apply profile '{key}'. Check the console."
        log(message)
        return {"ok": False, "mode": "error", "message": message}
