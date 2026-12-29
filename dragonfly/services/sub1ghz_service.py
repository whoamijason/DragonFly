"""
dragonfly/services/sub1ghz_service.py - Sub-1GHz RF hardware service (CC1101 + ESP32).
Manages serial communication with the Sub-1GHz firmware for RF signal reception and transmission.
"""


class Sub1GHzService:
    """
    Service abstraction for the Sub-1GHz RF module.
    """

    def __init__(self):
        self._controller = None

    def get_controller(self, port: str = None, on_output=None):
        """
        Returns the connected and listening Sub-1GHz controller instance.
        """
        try:
            from modules.sub1ghz_logic import Sub1GHzController
        except ImportError:
            if on_output:
                on_output("[!] Requires 'pyserial'. Install with: sudo apt install python3-serial or pip install pyserial")
            return None

        if self._controller is None or not self._controller.running:
            self._controller = Sub1GHzController(port=port, callback=on_output)
        return self._controller

    def is_connected(self) -> bool:
        """Checks whether the RF module is connected and active."""
        return self._controller is not None and self._controller.running

    def send_rf_command(self, cmd: str, on_output=None) -> bool:
        """
        Sends an RF control command to the microcontroller.
        """
        ctrl = self.get_controller(on_output=on_output)
        if not ctrl or not ctrl.running:
            if on_output:
                on_output("[!] Sub-1GHz module not connected.")
            return False

        try:
            if hasattr(ctrl, 'send_command'):
                ctrl.send_command(cmd)
            elif ctrl.ser and ctrl.ser.is_open:
                ctrl.ser.write((cmd + "\n").encode())
            return True
        except Exception as e:
            if on_output:
                on_output(f"[!] Error transmitting Sub-1GHz command: {e}")
            return False
