"""
dragonfly/core/process_manager.py - Lifecycle manager for offensive processes.
Controls background processes such as hostapd, dnsmasq, airodump-ng, and iptables cleanup.
"""

import subprocess
from dragonfly.core.subprocess_utils import safe_run, terminate_process_group


class ProcessManager:
    """
    Tracks and terminates OS child processes in a controlled and safe manner.
    """

    def __init__(self):
        self._procs = {}

    def register(self, name: str, proc: subprocess.Popen):
        """Registers a Popen process under a unique identifier."""
        self._procs[name] = proc

    def get(self, name: str):
        """Retrieves the Popen process associated with the given name."""
        return self._procs.get(name)

    def is_running(self, name: str) -> bool:
        """Checks whether the specified process is still active."""
        proc = self._procs.get(name)
        return proc is not None and proc.poll() is None

    def terminate_proc(self, name: str, timeout: int = 5):
        """
        Stops a specific process with SIGTERM followed by SIGKILL if unresponsive.
        """
        proc = self._procs.get(name)
        if proc is not None:
            # Terminates the entire process group (sudo + binary) without touching our own group.
            terminate_process_group(proc, timeout=timeout)
            self._procs[name] = None

    def terminate_all(self, timeout: int = 5):
        """Terminates all registered processes."""
        for name in list(self._procs.keys()):
            self.terminate_proc(name, timeout=timeout)

    @staticmethod
    def pkill(pattern: str, full: bool = False):
        """Kills processes using pkill (SIGTERM). Uses -f for scripts, paths, or spaced patterns."""
        try:
            cmd = ["sudo", "pkill"]
            if full or " " in pattern or pattern.endswith((".py", ".conf")):
                cmd.append("-f")
            cmd.append(pattern)
            safe_run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    @staticmethod
    def pkill_force(pattern: str, full: bool = False):
        """Forcibly kills processes with SIGKILL (-9)."""
        try:
            cmd = ["sudo", "pkill", "-9"]
            if full or " " in pattern or pattern.endswith((".py", ".conf")):
                cmd.append("-f")
            cmd.append(pattern)
            safe_run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    @staticmethod
    def flush_iptables(ap_iface: str = None):
        """
        Flushes all NAT and filter iptables rules and restores interfaces.
        """
        try:
            safe_run(["sudo", "iptables", "--flush"], stderr=subprocess.DEVNULL)
            safe_run(["sudo", "iptables", "--table", "nat", "--flush"], stderr=subprocess.DEVNULL)
            safe_run(["sudo", "iptables", "-P", "FORWARD", "ACCEPT"], stderr=subprocess.DEVNULL)
            if ap_iface:
                safe_run(["sudo", "ip", "link", "set", ap_iface, "down"], stderr=subprocess.DEVNULL)
                safe_run(["sudo", "iw", "dev", ap_iface, "set", "type", "managed"], stderr=subprocess.DEVNULL)
                safe_run(["sudo", "ip", "link", "set", ap_iface, "up"], stderr=subprocess.DEVNULL)
                safe_run(["sudo", "ip", "addr", "flush", "dev", ap_iface], stderr=subprocess.DEVNULL)
        except Exception:
            pass

    @staticmethod
    def restart_network_manager(timeout: int = 15):
        """Restarts the NetworkManager service with a safety timeout."""
        try:
            safe_run(
                ["sudo", "systemctl", "restart", "NetworkManager"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout
            )
        except Exception:
            pass
