import serial
import serial.tools.list_ports
import threading
import time
import glob
import os


class BLEGadget:
    """Encapsulates the serial connection with the BLE/NRF24 gadget (ESP32). Supports safe reconnection and hot-plugging."""
    _CANDIDATE_PATTERNS = ['/dev/ttyUSB*', '/dev/ttyACM*']

    def __init__(self, baudrate=115200, timeout=2):
        self.baudrate = baudrate
        self.timeout = timeout
        self._ser = None
        self._available = False
        self._lock = threading.Lock()
        self._stop_events = {}
        self._scan_threads = {}
        self._port = None
        self.connect()

    def _handle_disconnect(self):
        """Cleans up state and safely closes any stale serial port."""
        self._available = False
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _auto_detect_port(self, retries=4, delay=0.35):
        """
        Scans serial ports with retries to tolerate kernel (udev) enumeration
        delay when the ESP32 is hot-plugged.
        """
        candidate_hints = [
            'cp210', 'ch340', 'ch341', 'ch910', 'usb2.0-serial', 'usb serial',
            'usb uart', 'ft232', 'ftdi', 'espressif', 'esp32', 'single serial',
            'cdc'
        ]

        for attempt in range(retries):
            # 1. Search by USB descriptors via comports()
            try:
                ports = list(serial.tools.list_ports.comports())
                for p in ports:
                    desc = f"{p.description or ''} {p.manufacturer or ''}".lower()
                    if any(hint in desc for hint in candidate_hints):
                        if os.path.exists(p.device):
                            return p.device
            except Exception:
                pass

            # 2. Direct search by device patterns in /dev/
            for pattern in self._CANDIDATE_PATTERNS:
                candidates = sorted(glob.glob(pattern))
                for cand in candidates:
                    if os.path.exists(cand):
                        return cand

            if attempt < retries - 1:
                time.sleep(delay)

        return None

    def connect(self):
        """
        Opens the port and synchronizes with the firmware (hot-plug support).

        Golden rule: NEVER consider the device "ready" based on ESP32 boot text
        (bootloader spam, radio banners, or pretty-details). The DTR/RTS pulse
        when opening the port resets the chip (~2.5-4.5 s boot), so the only
        valid proof of life is a real response to STATUS.
        """
        self._handle_disconnect()  # Guaranteed cleanup before reconnecting
        self._port = self._auto_detect_port(retries=4, delay=0.35)
        if not self._port:
            return False

        try:
            self._ser = serial.Serial()
            self._ser.port = self._port
            self._ser.baudrate = self.baudrate
            self._ser.timeout = 0.2  # Short non-blocking timeout for polling
            self._ser.write_timeout = 1

            self._ser.dtr = False
            self._ser.rts = False

            self._ser.open()

            # Brief UART stabilization delay after opening
            time.sleep(0.2)
            try:
                self._ser.reset_input_buffer()
                self._ser.reset_output_buffer()
            except Exception:
                pass

            if not self._sync_with_firmware(window=7.0):
                self._handle_disconnect()
                return False

            self._ser.timeout = self.timeout
            try:
                self._ser.reset_input_buffer()
            except Exception:
                pass
            self._available = True
            return True

        except Exception:
            self._handle_disconnect()
            return False

    def _sync_with_firmware(self, window=7.0) -> bool:
        """
        Strict synchronization window with the ESP32.

        Polls STATUS every 400 ms and ignores all boot spam (ROM logs,
        'VSPI/HSPI Started', printPrettyDetails, non-fatal errors).
        Only accepts the device as ready on:
          1. A real 'JAMMING_*' response (firmware is inside loop()).
          2. 'Gadget ready' (or legacy 'Gadget listo') confirmed by an
             immediate STATUS round-trip.
        The window covers the ESP32 reboot caused by the initial DTR/RTS pulse.
        """
        start = time.time()
        last_status_time = 0
        ready_candidate = False

        while time.time() - start < window:
            now = time.time()

            # Send STATUS query periodically (or immediately after ready banner)
            if ready_candidate or (now - last_status_time >= 0.4):
                try:
                    self._ser.write(b"STATUS\n")
                    self._ser.flush()
                except Exception:
                    return False
                last_status_time = now
                ready_candidate = False

            try:
                line = self._ser.readline().decode(errors='ignore').strip()
            except Exception:
                return False

            if not line:
                continue

            # 1. Real firmware response: proof of life and active loop()
            if line.startswith("JAMMING_"):
                return True

            # 2. End of setup(): candidate, still requires STATUS verification
            #    Accept both English and legacy Spanish firmware banners.
            if "Gadget ready" in line or "Gadget listo" in line:
                ready_candidate = True
                continue

            # 3. Any other line (boot spam, non-fatal ERROR):
            #    intentionally ignored while waiting for real proof of life.

        return False

    def reconnect(self):
        """Closes the current connection and attempts to reconnect."""
        return self.connect()

    def is_available(self) -> bool:
        """Checks both object state and physical existence of the USB device."""
        try:
            if not (self._available and self._ser is not None and self._ser.is_open):
                return False
            # Prevent hangs by checking if the USB device node still exists in the OS
            if self._port and not os.path.exists(self._port):
                self._handle_disconnect()
                return False
            return True
        except Exception:
            return False

    @property
    def is_connected(self) -> bool:
        """Compatibility alias for is_available."""
        return self.is_available()

    @property
    def port(self) -> str:
        """Returns the serial port assigned to the device."""
        return self._port

    def _send_command(self, cmd: str):
        if not self.is_available():
            raise RuntimeError("Gadget disconnected.")
        with self._lock:
            try:
                self._ser.write((cmd + "\n").encode())
                self._ser.flush()
            except (serial.SerialException, OSError) as e:
                self._handle_disconnect()
                raise RuntimeError(f"Abrupt USB disconnection: {e}")

    def _read_line(self):
        if not self.is_available():
            return ""
        try:
            line = self._ser.readline().decode(errors='ignore').strip()
        except (serial.SerialException, OSError):
            self._handle_disconnect()
            return ""
        return line

    def _flush_input(self):
        """Discards residual reads (boot spam, stale responses)."""
        if not self.is_available():
            return
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass

    def _wait_for_ack(self, expected_prefix, timeout_secs=5):
        start = time.time()
        while time.time() - start < timeout_secs:
            line = self._read_line()
            if line.startswith(expected_prefix):
                return True
        return False

    def ping(self, timeout_secs=1.5) -> bool:
        """
        Real STATUS round-trip: True only if firmware replies 'JAMMING_*'.
        Lightweight link liveness check (used to validate existing handles).
        """
        if not self.is_available():
            return False
        try:
            with self._lock:
                self._ser.reset_input_buffer()
                self._ser.timeout = 0.25
                self._ser.write(b"STATUS\n")
                self._ser.flush()
            start = time.time()
            while time.time() - start < timeout_secs:
                try:
                    line = self._ser.readline().decode(errors='ignore').strip()
                except (serial.SerialException, OSError):
                    self._handle_disconnect()
                    return False
                if line.startswith("JAMMING_"):
                    return True
            return False
        except Exception:
            self._handle_disconnect()
            return False
        finally:
            try:
                if self._ser and self._ser.is_open:
                    self._ser.timeout = self.timeout
            except Exception:
                pass

    def sweep_jam(self, module: int, duration_sec: int):
        """
        Sends SWEEP_JAM and waits for the 'JAMMING_STARTED' ACK.

        Retries once after flushing stale bytes: covers lost ACKs caused by
        ESP32 resets (RF startup current spikes / brownout) or buffered data.
        """
        cmd = f"SWEEP_JAM {module} {duration_sec}"
        for _ in range(2):
            try:
                self._flush_input()
                self._send_command(cmd)
            except RuntimeError:
                return False
            if self._wait_for_ack("JAMMING_STARTED", 3):
                return True
        return False

    def stop(self, module: int):
        try:
            if not self.is_available():
                return
            if module in self._stop_events:
                self._stop_events[module].set()
                self._send_command(f"STOP {module}")
            else:
                self._flush_input()
                self._send_command(f"STOP {module}")
                return self._wait_for_ack("STOPPED", 2)
        except RuntimeError:
            pass

    def status(self) -> str:
        """Queries STATUS expecting a real 'JAMMING_*' response."""
        try:
            self._flush_input()
            self._send_command("STATUS")
            start = time.time()
            while time.time() - start < 2.0:
                line = self._read_line()
                if line.startswith("JAMMING_"):
                    return line
            return "ERROR: no response"
        except RuntimeError:
            return "ERROR: Gadget disconnected"

    def close(self):
        self._available = False
        for ev in list(self._stop_events.values()):
            ev.set()
        self._handle_disconnect()
