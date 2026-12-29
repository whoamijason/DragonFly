"""
dragonfly/services/recon_service.py - Network discovery and Nmap scanning service.
Validates CIDR/IP targets, orchestrates the 13 audit profiles, and stores reports.
"""

import os
import re
from dragonfly.config import BASE_DIR_NMAP, NMAP_PROFILES
from dragonfly.core.executor import CommandExecutor
from dragonfly.core.session import SessionManager
from dragonfly.core.hardware import get_local_ip
from dragonfly.core.subprocess_utils import safe_run


class ReconService:
    """
    Manages the lifecycle of Nmap network scans.
    """

    IP_PATTERN = r'^((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$'
    CIDR_PATTERN = r'^/(8|16|24|32)$'

    def __init__(self, executor: CommandExecutor = None):
        self.executor = executor or CommandExecutor()
        self.current_session_dir = None

    @classmethod
    def validate_target(cls, ip: str, use_range: bool = False, cidr: str = "/24") -> bool:
        """
        Syntactically validates the IPv4 address and its CIDR mask.
        """
        ip = ip.strip() if ip else ""
        if use_range:
            cidr = cidr.strip() if cidr else ""
            return bool(re.match(cls.IP_PATTERN, ip) and re.match(cls.CIDR_PATTERN, cidr))
        return bool(re.match(cls.IP_PATTERN, ip))

    @classmethod
    def format_target(cls, ip: str, use_range: bool = False, cidr: str = "/24") -> str:
        """
        Returns the formatted target string for Nmap, or None if invalid.
        """
        if not cls.validate_target(ip, use_range, cidr):
            return None
        ip_clean = ip.strip()
        if use_range:
            return f"{ip_clean}{cidr.strip()}"
        return ip_clean

    def get_auto_ip(self) -> str:
        """Returns the IP address detected on the local network."""
        return get_local_ip()

    def start_scan(self, target: str, profile_index: int, on_output=None, on_finish=None):
        """
        Starts an Nmap scan in the background using the selected profile.
        :param target: Validated target string (e.g., '192.168.1.1' or '192.168.1.0/24').
        :param profile_index: Index into NMAP_PROFILES (0 to 12).
        :param on_output: Callback (str) for console streaming.
        :param on_finish: Callback (int) invoked upon completion.
        """
        if not (0 <= profile_index < len(NMAP_PROFILES)):
            if on_output:
                on_output("[!] Invalid Nmap profile index.")
            if on_finish:
                on_finish(-1)
            return None

        # Reuse session folder or create a new one for this scan batch
        if not self.current_session_dir:
            self.current_session_dir = SessionManager.create_session(BASE_DIR_NMAP)

        profile_name, template = NMAP_PROFILES[profile_index]
        resolved_cmd = template.replace("{TARGET}", target).replace("{SESSION}", self.current_session_dir)
        full_cmd = f"nmap {resolved_cmd}"

        if on_output:
            on_output(f"[*] Starting profile: {profile_name}")
            on_output(f"[*] Session saved to: {self.current_session_dir}")

        return self.executor.run_async(
            command=full_cmd,
            on_output=on_output,
            on_finish=on_finish,
            use_shell=True
        )

    def stop_scan(self, on_output=None):
        """Forcibly stops the running Nmap scan."""
        if on_output:
            on_output("\n[!] Stopping active Nmap process...")
        self.executor.stop_current()
        # Additional safety cleanup for orphan processes
        import subprocess
        safe_run(["sudo", "pkill", "-f", "nmap"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def list_saved_sessions(self):
        """Returns available Nmap audit sessions."""
        return SessionManager.list_sessions(BASE_DIR_NMAP)

    def list_session_reports(self, session_name: str):
        """Returns the .txt reports generated in a session."""
        session_path = os.path.join(BASE_DIR_NMAP, session_name)
        return SessionManager.list_session_files(session_path)

    def read_report(self, session_name: str, file_name: str) -> str:
        """Reads the contents of an Nmap report."""
        file_path = os.path.join(BASE_DIR_NMAP, session_name, file_name)
        return SessionManager.read_file(file_path)
