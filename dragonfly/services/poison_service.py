"""
dragonfly/services/poison_service.py - USB network service (PoisonTap).
Emulates a USB Ethernet adapter and manages session logs.
The task ALWAYS runs in a background thread because its read loop is blocking
and must never run on the main Tkinter thread (which would freeze the UI).
"""

import os
import subprocess
import threading
from dragonfly.config import BASE_DIR_POISON
from dragonfly.core.session import SessionManager
from dragonfly.core.subprocess_utils import safe_run
import modules.poison_logic as poison_logic


class PoisonService:
    """
    Manages the lifecycle of the USB Ethernet (RNDIS / CDC ECM) service.
    """

    def __init__(self):
        self._attack_instance = None
        self.worker_thread = None
        self.is_running = False

    def start_attack(self, interface: str = None, on_output=None, on_finish=None) -> bool:
        """
        Starts the USB network session in a background thread and returns
        immediately without blocking the main GUI thread.
        """
        if self.is_running:
            if on_output:
                on_output("[!] A Poison session is already running.")
            return False

        session_dir = SessionManager.create_session(BASE_DIR_POISON)
        if on_output:
            on_output(f"[*] Starting PoisonTap session in {session_dir}...")

        try:
            self._attack_instance = poison_logic.PoisonAttack(
                interface=interface,
                console_callback=on_output,
                session_dir=session_dir
            )
        except Exception as e:
            if on_output:
                on_output(f"[!] Error preparing Poison: {e}")
            self._attack_instance = None
            self.is_running = False
            return False

        attack = self._attack_instance

        def run():
            try:
                if hasattr(attack, 'iniciar'):
                    attack.iniciar()
                elif hasattr(attack, 'start'):
                    attack.start()
            except Exception as e:
                if on_output:
                    on_output(f"[!] Error in Poison session: {e}")
            finally:
                self.is_running = False
                if on_finish:
                    on_finish()

        self.is_running = True
        self.worker_thread = threading.Thread(target=run, daemon=True)
        self.worker_thread.start()
        return True

    def stop_attack(self, on_output=None) -> bool:
        """Stops the session, waits for the worker thread, and restores interfaces."""
        if on_output:
            on_output("\n[!] Stopping Poison session...")

        attack = self._attack_instance
        if attack:
            try:
                if hasattr(attack, 'detener'):
                    attack.detener()
                elif hasattr(attack, 'stop'):
                    attack.stop()
            except Exception as e:
                if on_output:
                    on_output(f"[!] Error stopping Poison: {e}")

        # The thread will exit the blocking loop and run _cleanup() (finally)
        thread = self.worker_thread
        if thread and thread.is_alive():
            thread.join(timeout=3)

        # Safety cleanup for any orphan processes still listening.
        # Only Poison's dnsmasq is touched: the system service was stopped
        # and restored inside PoisonAttack._cleanup().
        safe_run(["sudo", "pkill", "-f", "[Rr]esponder"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        safe_run(["sudo", "pkill", "-f", "dragonfly_poison_dnsmasq"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        safe_run(["sudo", "pkill", "-f", "dnsmasq_temp.conf"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        self._attack_instance = None
        self.worker_thread = None
        self.is_running = False
        if on_output:
            on_output("[+] Poison session stopped.")
        return True

    def list_saved_sessions(self):
        """Returns recorded Poison audit sessions."""
        return SessionManager.list_sessions(BASE_DIR_POISON)

    def list_session_logs(self, session_name: str):
        """Returns the log files for a Poison session."""
        session_path = os.path.join(BASE_DIR_POISON, session_name)
        return SessionManager.list_session_files(session_path)
