"""
dragonfly/services/jammer_service.py - NRF24 hardware gadget service (Blue-Fly ESP32).
Manages USB serial communication, hot-plug auto-reconnection, status queries, and RF control.
"""

import os
import time
import threading


class JammerService:
    """
    Service abstraction for the external ESP32-based NRF24 hardware module.
    """

    def __init__(self):
        self._gadget = None
        self._lock = threading.Lock()

    def _destroy_gadget(self):
        """
        Completely releases the serial instance: closes the port descriptor
        (preventing stale handles after hot-unplug) and discards the object.
        """
        if self._gadget is not None:
            try:
                self._gadget.close()
            except Exception:
                pass
            self._gadget = None

    def get_gadget(self, force_reconnect: bool = False):
        """
        Returns the BLE/NRF24 gadget instance, reconnecting if needed.
        Each reconnection destroys the previous instance to ensure the serial
        descriptor is fully released before re-instantiating.
        """
        try:
            from modules.gadget_handler import BLEGadget
        except ImportError:
            return None

        with self._lock:
            try:
                if self._gadget is None:
                    self._gadget = BLEGadget()
                elif force_reconnect or not self._gadget.is_available():
                    # Full teardown: closes the port and discards the stale handle
                    self._destroy_gadget()
                    time.sleep(0.3)  # settling delay for USB bus / udev
                    self._gadget = BLEGadget()
            except Exception:
                self._gadget = None
            return self._gadget

    def get_usb_mode_hint(self) -> str:
        """
        Returns a diagnostic hint if the OTG port is occupied by a USB gadget
        (dr_mode=peripheral): in that state it neither powers nor enumerates
        the ESP32's /dev/ttyUSB* / /dev/ttyACM* serial ports.
        """
        try:
            udc_dir = "/sys/class/udc"
            if os.path.isdir(udc_dir) and os.listdir(udc_dir):
                return ("[!] The OTG port is in gadget (peripheral) mode. "
                        "Switch to the 'Host' USB profile and reconnect the ESP32.")
        except Exception:
            pass
        return ""

    def is_connected(self) -> bool:
        """Checks whether the ESP32 is connected and synchronized over serial."""
        try:
            g = self.get_gadget()
            return g.is_available() if g else False
        except Exception:
            return False

    def ping(self, timeout_secs: float = 1.5) -> bool:
        """
        Real STATUS round-trip against the firmware.

        Returns True only if the chip responds with 'JAMMING_*'. Used to
        validate existing handles before trusting them (avoids showing
        'Connected' on a stale port after hot-unplug or an ESP32 reset).
        """
        try:
            g = self.get_gadget()
            if not g or not g.is_available():
                return False
            return g.ping(timeout_secs=timeout_secs)
        except Exception:
            return False

    def get_port(self) -> str:
        """Returns the serial port assigned to the device."""
        try:
            g = self.get_gadget()
            if g and g.is_available():
                return getattr(g, 'port', getattr(g, '_port', None))
            return None
        except Exception:
            return None

    def start_sweep_jam(self, module: int = 0, duration: int = 0, on_output=None) -> bool:
        """
        Starts continuous 2.4 GHz RF sweep via the external module.
        If the link fails to confirm startup, the serial connection is rebuilt
        and retried once (self-healing, equivalent to the Reconnect button).
        """
        try:
            import serial
        except ImportError:
            if on_output:
                on_output("[!] Requires 'pyserial'. Install with: sudo apt install python3-serial")
            return False

        g = self.get_gadget()
        if not g or not g.is_available():
            if on_output:
                on_output("[!] NRF24 gadget not connected. Connect the ESP32 via USB.")
                hint = self.get_usb_mode_hint()
                if hint:
                    on_output(hint)
            return False

        port_name = self.get_port() or "USB"
        if on_output:
            on_output(f"[*] Starting Sweep Jammer on {port_name}...")

        try:
            if g.sweep_jam(module, duration):
                if on_output:
                    on_output("[+] Jamming activated.")
                return True

            # Self-healing: the link may have become unusable (ESP32 reset from
            # current spikes, stale descriptor, etc.).
            if on_output:
                on_output("[*] No confirmation from gadget; resyncing link...")
            self._destroy_gadget()
            time.sleep(0.3)
            g = self.get_gadget()
            if g and g.is_available() and g.sweep_jam(module, duration):
                if on_output:
                    on_output("[+] Jamming activated.")
                return True

            if on_output:
                on_output("[!] Could not confirm jamming start.")
            return False
        except Exception as e:
            if on_output:
                on_output(f"[!] Error starting Jammer: {e}")
            return False

    def stop_sweep_jam(self, module: int = 0, on_output=None) -> bool:
        """Stops the RF sweep."""
        g = self.get_gadget()
        if not g or not g.is_available():
            if on_output:
                on_output("[!] Gadget disconnected.")
            return False

        if on_output:
            on_output("[*] Stopping transmissions...")

        try:
            g.stop(module)
            if on_output:
                on_output("[+] Transmission stopped.")
            return True
        except Exception as e:
            if on_output:
                on_output(f"[!] Error stopping Jammer: {e}")
            return False

    def get_status(self, on_output=None) -> str:
        """Queries the ESP32 firmware status."""
        g = self.get_gadget()
        if not g or not g.is_available():
            msg = "[!] Gadget disconnected."
            if on_output:
                on_output(msg)
                hint = self.get_usb_mode_hint()
                if hint:
                    on_output(hint)
            return msg

        try:
            st = g.status()
            if on_output:
                on_output(f"[+] ESP32 Status: {st}")
            return st
        except Exception as e:
            msg = f"[!] Error querying status: {e}"
            if on_output:
                on_output(msg)
            return msg
