import os
import threading
import time
from datetime import datetime

import serial
import serial.tools.list_ports


class Sub1GHzController:
    """
    Manages the serial connection with the ESP32 (SubGHz_Firmware.ino firmware).
    Starts a background reader thread and provides methods for RF commands.
    """

    # Common USB-Serial adapter VID:PID pairs used with ESP32 boards
    _KNOWN_VID_PID = [
        (0x10C4, 0xEA60),  # Silabs CP210x
        (0x1A86, 0x7523),  # Qinheng CH340
        (0x0403, 0x6001),  # FTDI FT232
    ]

    def __init__(self, port=None, baudrate=115200, callback=None):
        """
        :param port:     Serial port (e.g., '/dev/ttyUSB0'). None -> auto-detect.
        :param baudrate: Baud rate (default 115200).
        :param callback: Log callback function (invoked from the reader thread).
        """
        self.baudrate = baudrate
        self.callback = callback
        self.ser = None
        self.running = False
        self.reader_thread = None

        # Auto-detect port if not provided
        if port is None:
            port = self._detect_esp32_port()

        if port is None:
            self._log("[!] No compatible USB serial adapter detected.")
            return

        try:
            self.ser = serial.Serial(port, baudrate, timeout=1)
            # Short pause to let the ESP32 finish booting
            time.sleep(1.0)
            self._log(f"[+] Connected to ESP32 on {port}")
        except serial.SerialException as e:
            self._log(f"[!] Error opening {port}: {e}")
            self.ser = None
            return

        # Start reader thread
        self.running = True
        self.reader_thread = threading.Thread(target=self._read_serial, daemon=True)
        self.reader_thread.start()

    # ------------------------------------------------------------------
    # Smart port auto-detection
    # ------------------------------------------------------------------
    @staticmethod
    def _detect_esp32_port():
        """Finds a serial port that looks like an ESP32."""
        ports = serial.tools.list_ports.comports()
        # Priority: ttyUSB first, then ttyACM, then known VID/PID
        for p in ports:
            if 'ttyUSB' in p.device or 'ttyACM' in p.device:
                return p.device

        for p in ports:
            if p.vid is not None and p.pid is not None:
                if (p.vid, p.pid) in Sub1GHzController._KNOWN_VID_PID:
                    return p.device

        return None

    # ------------------------------------------------------------------
    # Continuous serial reader thread
    # ------------------------------------------------------------------
    def _read_serial(self):
        """Reads lines from the ESP32 and processes DATA:HEX: frames."""
        while self.running and self.ser and self.ser.is_open:
            try:
                if self.ser.in_waiting == 0:
                    time.sleep(0.05)
                    continue

                line = self.ser.readline()
                if not line:
                    continue

                line_str = line.decode('utf-8', errors='replace').strip()
                if not line_str:
                    continue

                # Always display incoming lines (useful for debugging)
                self._log(f"[ESP32] {line_str}")

                # Process captured data frames
                if line_str.startswith("DATA:HEX:"):
                    parts = line_str.split(':', 2)
                    if len(parts) >= 3:
                        hex_code = parts[2].strip()
                        self._save_capture(hex_code)

            except (serial.SerialException, OSError) as e:
                self._log(f"[!] Serial read error: {e}")
                time.sleep(1)  # wait before retrying
            except Exception as e:
                self._log(f"[!] Reader thread exception: {e}")

        self._log("[*] Reader thread terminated.")

    # ------------------------------------------------------------------
    # Save captures to Results_RF/
    # ------------------------------------------------------------------
    def _save_capture(self, hex_data):
        """Saves the hexadecimal code to a timestamped file."""
        try:
            os.makedirs("Results_RF", exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Captures-{timestamp}.txt"
            filepath = os.path.join("Results_RF", filename)
            with open(filepath, "w") as f:
                f.write(hex_data + "\n")
            self._log(f"[✓] Code saved to {filepath}")
        except Exception as e:
            self._log(f"[!] Error saving capture: {e}")

    # ------------------------------------------------------------------
    # Send commands to ESP32
    # ------------------------------------------------------------------
    def _send(self, cmd):
        """Sends a command line (newline appended automatically)."""
        if not self.ser or not self.ser.is_open:
            self._log("[!] Serial port unavailable.")
            return
        try:
            self.ser.write((cmd + "\n").encode('utf-8'))
            self.ser.flush()
            self._log(f"[CMD] {cmd}")
        except serial.SerialException as e:
            self._log(f"[!] Error sending '{cmd}': {e}")

    def start_sniff(self):
        self._send("CMD:SNIFF:433")

    def start_jam(self, duration=10):
        self._send(f"CMD:JAM:433:{duration}")

    def start_rolljam(self):
        self._send("CMD:ROLLJAM:START")

    def stop_all(self):
        self._send("CMD:STOP")

    def transmit_hex(self, hex_data, freq="433"):
        self._send(f"CMD:SEND:{freq}:{hex_data}")

    # ------------------------------------------------------------------
    # Clean shutdown
    # ------------------------------------------------------------------
    def close(self):
        """Stops the reader thread and closes the serial port."""
        self.running = False
        if self.reader_thread and self.reader_thread.is_alive():
            self.reader_thread.join(timeout=2)
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
                self._log("[*] Serial port closed.")
            except Exception as e:
                self._log(f"[!] Error closing port: {e}")

    # ------------------------------------------------------------------
    # Internal logging helper
    # ------------------------------------------------------------------
    def _log(self, message):
        if self.callback:
            try:
                self.callback(message)
            except Exception:
                pass
        else:
            print(message)


# Small standalone test (run directly if desired)
if __name__ == "__main__":
    def print_cb(msg):
        print(f"UI: {msg}")

    ctrl = Sub1GHzController(callback=print_cb)
    if ctrl.ser is None:
        print("Could not connect.")
        exit(1)

    print("Sending sniff...")
    ctrl.start_sniff()
    time.sleep(3)
    ctrl.stop_all()
    ctrl.close()
