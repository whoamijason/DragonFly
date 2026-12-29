"""
dragonfly/services/ducky_service.py - Rubber Ducky HID script execution service.
Reads DuckyScript files from payloads/ and transmits them to /dev/hidg0.
Runs each script in an isolated (terminable) subprocess and streams stdout live.
"""

import os
import glob
import subprocess
import threading
from dragonfly.config import DIR_PAYLOADS
from dragonfly.core.subprocess_utils import safe_popen, safe_run


class DuckyService:
    """
    Manages execution of DuckyScript files through the USB HID gadget.
    """

    def __init__(self):
        self.current_process = None
        self.is_running = False
        self._stop_event = threading.Event()

    @staticmethod
    def is_hid_available() -> bool:
        """Checks whether the USB HID gadget device exists on the system."""
        return os.path.exists("/dev/hidg0")

    @staticmethod
    def list_payloads():
        """
        Lists all .txt scripts inside the payloads/ folder.
        """
        if not os.path.exists(DIR_PAYLOADS):
            return []
        try:
            files = glob.glob(os.path.join(DIR_PAYLOADS, "*.txt"))
            return sorted([os.path.basename(f) for f in files])
        except Exception:
            return []

    @staticmethod
    def get_payload_path(payload_name: str) -> str:
        """Returns the absolute path to a payload file."""
        return os.path.join(DIR_PAYLOADS, payload_name)

    def execute_payload(self, payload_name: str, layout: str = "ES", on_output=None) -> bool:
        """
        Runs a DuckyScript payload on /dev/hidg0 using the specified layout ('ES' or 'US').

        Execution runs in an isolated subprocess (sudo python3 -c ...) to:
          1. Stream stdout in real time to the visual console.
          2. Allow live cancellation via terminate()/kill() (stop_payload).
        Layout is normalized to lowercase ('es'/'us') as expected by ducky_logic.
        """
        path = self.get_payload_path(payload_name)
        if not os.path.exists(path):
            if on_output:
                on_output(f"[!] Payload file does not exist: {path}")
            return False

        if not self.is_hid_available():
            if on_output:
                on_output("[!] /dev/hidg0 not found. Verify that the Ducky USB profile is active.")
            return False

        if self.is_running:
            if on_output:
                on_output("[!] A payload is already running.")
            return False

        layout_lower = (layout or "us").lower()
        if on_output:
            on_output(f"[*] Running payload: {payload_name} (Layout: {layout_lower.upper()})")

        script_cmd = (
            f"from modules import ducky_logic; "
            f"ducky_logic.execute_ducky_script('{path}', layout='{layout_lower}')"
        )
        cmd = ["sudo", "python3", "-c", script_cmd]

        self._stop_event.clear()
        self.is_running = True
        proc = None
        try:
            proc = safe_popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            self.current_process = proc

            # Stream subprocess output line by line to the visual console
            for line in proc.stdout:
                if on_output:
                    on_output(line.rstrip())

            proc.wait()
            if self._stop_event.is_set():
                if on_output:
                    on_output("[!] Payload stopped by user.")
                return False
            if on_output:
                on_output("[+] HID execution completed successfully.")
            return True
        except Exception as e:
            if on_output:
                on_output(f"[!] Error running Rubber Ducky: {e}")
            return False
        finally:
            if self.current_process is proc:
                self.current_process = None
            self.is_running = False

    def stop_payload(self, on_output=None) -> bool:
        """
        Forcibly aborts the running payload.
        Terminates the subprocess and cleans up orphan ducky_logic processes.
        """
        if on_output:
            on_output("\n[!] Stopping Ducky execution...")

        self._stop_event.set()

        proc = self.current_process
        if proc is not None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            self.current_process = None

        # Global cleanup in case any process remained orphaned
        safe_run(
            ["sudo", "pkill", "-f", "ducky_logic"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        if on_output:
            on_output("[+] Payload stopped.")
        return True
