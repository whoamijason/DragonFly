"""
dragonfly/services/cracking_service.py - Offline WPA/WPA2 handshake dictionary audit service.
Runs aircrack-ng against .cap capture files and password wordlists.
"""

import os
import subprocess
from dragonfly.config import DEFAULT_WORDLIST
from dragonfly.core.executor import CommandExecutor
from dragonfly.core.subprocess_utils import safe_run


class CrackingService:
    """
    Manages offline wordlist verification using desktop CPU resources.
    """

    def __init__(self, executor: CommandExecutor = None):
        self.executor = executor or CommandExecutor()
        self.is_running = False

    @staticmethod
    def get_default_wordlist() -> str:
        """Returns the path to the default wordlist if it exists."""
        if os.path.exists(DEFAULT_WORDLIST):
            return DEFAULT_WORDLIST
        return ""

    def start_crack(self, cap_path: str, wordlist_path: str, on_output=None, on_finish=None):
        """
        Runs aircrack-ng against the capture file with the given wordlist.
        """
        if not os.path.exists(wordlist_path):
            if on_output:
                on_output(f"\n[!] ERROR: Wordlist does not exist at: {wordlist_path}")
            if on_finish:
                on_finish(-1)
            return None

        if not os.path.exists(cap_path):
            if on_output:
                on_output(f"\n[!] ERROR: CAP file does not exist at: {cap_path}")
            if on_finish:
                on_finish(-1)
            return None

        cmd = ["sudo", "aircrack-ng", "-w", wordlist_path, cap_path]

        if on_output:
            on_output("\n[*] Starting offline wordlist audit with aircrack-ng...")
            on_output(f"[*] Wordlist: {wordlist_path}")
            on_output(f"[*] CAP file: {cap_path}")

        self.is_running = True

        def finish_wrapper(rc):
            self.is_running = False
            if on_finish:
                on_finish(rc)

        return self.executor.run_async(
            command=cmd,
            on_output=on_output,
            on_finish=finish_wrapper,
            use_shell=False
        )

    def stop_crack(self, on_output=None):
        """Forcibly stops the running aircrack-ng process."""
        if on_output:
            on_output("\n[!] Aborting wordlist audit...")
        self.executor.stop_current()
        safe_run(["sudo", "pkill", "aircrack-ng"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.is_running = False
