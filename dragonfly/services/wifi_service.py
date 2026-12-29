"""
dragonfly/services/wifi_service.py - Core wireless auditing (WiFi) service.
Implements monitor mode, Airodump parsing, handshake capture, and single/dual deauth flows.
"""

import os
import time
import random
import shutil
import subprocess
import threading
from datetime import datetime
from dragonfly.config import BASE_DIR_WIFI, BASE_DIR_CLIENTS
from dragonfly.core.executor import CommandExecutor
from dragonfly.core.network_manager import release_device, restore_device
from dragonfly.core.process_manager import ProcessManager
from dragonfly.core.subprocess_utils import safe_popen, safe_run
from dragonfly.core.session import SessionManager
from dragonfly.core.wifi_interfaces import (
    get_interface_channel,
    get_interface_info,
    get_interface_type,
    get_phy_name,
    get_wifi_interfaces,
    share_phy,
    supports_monitor,
)
from dragonfly.services.wifi_audit_service import (
    enrich_networks,
    normalize_mac,
    parse_airodump_csv,
)

# aireplay-ng outputs indicating the interface is not actually in monitor mode
# or is held by another process. Used to retry once after recovering the
# interface instead of surfacing a cryptic error to the operator.
_DEAUTH_ERROR_PATTERNS = (
    ("no such bssid available", "bssid_unavailable"),
    ("device or resource busy", "device_busy"),
    ("ioctl(siocsiwmode) failed", "mode_change_blocked"),
    ("operation not permitted", "permission_denied"),
    ("no such device", "interface_not_found"),
    ("interface doesn't support", "mode_unsupported"),
    ("monitor mode not enabled", "monitor_inactive"),
)


def classify_deauth_output(line: str) -> str | None:
    """
    Classifies an aireplay-ng output line. Returns an error key or ``None``.

    Kept as a module-level function so it can be tested without spawning processes.
    """
    lowered = (line or "").lower()
    for pattern, kind in _DEAUTH_ERROR_PATTERNS:
        if pattern in lowered:
            return kind
    return None


def line_buffered_command(cmd: list[str]) -> list[str]:
    """
    Forces line-buffered output for tools that buffer stdout on a pipe.

    ``aireplay-ng`` writes with ``printf`` and without a TTY may buffer output
    throughout a continuous run. ``stdbuf`` enables real-time error visibility
    and classification. If unavailable, returns the original command unchanged.
    """
    if not cmd or cmd[0] != "sudo" or not shutil.which("stdbuf"):
        return cmd
    return ["sudo", "stdbuf", "-oL", "-eL", *cmd[1:]]


class MultiDeauthAttack:
    """
    Manages two parallel aireplay-ng processes for dual-band / dual-adapter sessions.
    """
    def __init__(self, mon_ifaces, bssids, channels, burst, callback=None):
        self.mon_ifaces = mon_ifaces
        self.bssids = bssids
        self.channels = channels
        self.burst = burst
        self.callback = callback or (lambda msg: None)
        self.procs = []
        self.threads = []
        self._stop_flag = False

    def start(self):
        self._stop_flag = False
        for i in range(min(2, len(self.mon_ifaces))):
            cmd = line_buffered_command([
                "sudo", "aireplay-ng",
                "--deauth", str(self.burst),
                "-a", self.bssids[i],
                self.mon_ifaces[i]
            ])
            self.callback(f"[*] Starting: {' '.join(cmd)}")
            proc = safe_popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            self.procs.append(proc)
            t = threading.Thread(target=self._reader, args=(proc, i), daemon=True)
            t.start()
            self.threads.append(t)

    def _reader(self, proc, idx):
        try:
            for line in iter(proc.stdout.readline, ''):
                if self._stop_flag:
                    break
                if line:
                    kind = classify_deauth_output(line)
                    if kind:
                        self.callback(f"[!] if{idx+1}: {line.rstrip()} ({kind})")
                    else:
                        self.callback(f"[if{idx+1}] {line.rstrip()}")
        except Exception as e:
            self.callback(f"[!] Reader {idx+1} error: {e}")
        finally:
            proc.stdout.close()

    def stop(self):
        self._stop_flag = True
        for proc in self.procs:
            try:
                proc.terminate()
            except Exception:
                pass
        for proc in self.procs:
            try:
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self.procs.clear()
        self.threads.clear()


class WiFiService:
    """
    Comprehensive wireless auditing service using the Aircrack-ng suite.
    """

    def __init__(self, executor: CommandExecutor = None, process_manager: ProcessManager = None):
        self.executor = executor or CommandExecutor()
        self.pm = process_manager or ProcessManager()
        self.active_mon_iface = None
        self.active_mon_base = None
        self._released_devices = set()
        self._deauth_proc = None
        self._deauth_stop = threading.Event()
        self._deauth_generation = 0
        self._deauth_lock = threading.Lock()
        self.multi_deauth_instance = None

    # ------------------------------------------------------------------
    # Monitor mode
    # ------------------------------------------------------------------

    @staticmethod
    def _interface_exists(iface: str) -> bool:
        return bool(iface) and os.path.exists(f"/sys/class/net/{iface}")

    @staticmethod
    def _base_name(iface: str) -> str:
        """
        Infers the base name of a monitor interface.

        Only strips the ``mon`` suffix when the base interface actually exists;
        this prevents misidentifying custom driver interface names.
        """
        if not iface:
            return iface
        if iface.endswith("mon"):
            base = iface[:-3]
            if os.path.exists(f"/sys/class/net/{base}"):
                return base
        return iface

    def _find_monitor_interface(self, base: str) -> str | None:
        """Finds a monitor-mode VIF associated with the ``phy`` of ``base``."""
        candidates = []
        if self._interface_exists(base) and get_interface_type(base) == "monitor":
            candidates.append(base)

        alt = f"{base}mon"
        if self._interface_exists(alt) and alt not in candidates:
            alt_type = get_interface_type(alt)
            if alt_type in (None, "monitor"):
                candidates.append(alt)

        phy = get_phy_name(base) if self._interface_exists(base) else None
        if phy:
            for iface in get_wifi_interfaces():
                if iface in candidates:
                    continue
                if get_phy_name(iface) == phy and get_interface_type(iface) == "monitor":
                    candidates.append(iface)

        return candidates[0] if candidates else None

    def _manual_enable_monitor(self, base: str) -> str | None:
        """Forces monitor mode using ``iw`` as a fallback to airmon-ng."""
        if not self._interface_exists(base):
            return None
        safe_run(["sudo", "ip", "link", "set", base, "down"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        safe_run(["sudo", "iw", "dev", base, "set", "type", "monitor"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        safe_run(["sudo", "ip", "link", "set", base, "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        return self._find_monitor_interface(base)

    @staticmethod
    def _last_meaningful_line(text: str) -> str:
        """Returns the last non-empty line of output formatted for error details."""
        for line in reversed((text or "").splitlines()):
            cleaned = line.strip()
            if cleaned:
                return f" Detail: {cleaned}"
        return ""

    def _set_monitor_channel(self, iface: str, channel) -> bool:
        """
        Sets the monitor interface channel. Returns True if applied.

        Failure here is an early indicator that the interface is still held by
        NetworkManager or wpa_supplicant ("Device or resource busy").
        """
        try:
            result = safe_run(
                ["sudo", "iw", "dev", iface, "set", "channel", str(int(channel))],
                capture_output=True,
                text=True,
                timeout=4,
            )
        except (OSError, subprocess.SubprocessError, ValueError):
            return False
        if result.returncode != 0:
            return False
        current = get_interface_channel(iface)
        return current is None or current == int(channel)

    def enable_monitor_mode(self, iface: str) -> str:
        """
        Switches an interface into monitor mode while coordinating with NetworkManager.

        Returns the actual monitor interface name (e.g., ``wlan0mon`` if airmon-ng
        created a new VIF). Raises ``RuntimeError`` if monitor mode is unsupported
        or could not be enabled.
        """
        if not iface:
            raise ValueError("Empty interface name.")

        base = self._base_name(iface)
        if not self._interface_exists(base) and not self._interface_exists(iface):
            raise RuntimeError(f"Interface {iface} does not exist.")

        if not supports_monitor(base):
            raise RuntimeError(
                f"{base} does not support monitor mode. Select a capable adapter "
                "(Raspberry Pi onboard WiFi typically does not support it)."
            )

        existing = self._find_monitor_interface(base)
        if existing:
            safe_run(["sudo", "ip", "link", "set", existing, "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            self.active_mon_iface = existing
            self.active_mon_base = base
            self._released_devices.add(base)
            return existing

        # 1. Release the radio: with wpa_supplicant/NM active the driver rejects
        #    mode switches with "Device or resource busy".
        released = release_device(base)

        # 2. airmon-ng handles driver quirks. Capture its output for diagnostics.
        airmon_output = ""
        try:
            result = safe_run(
                ["sudo", "airmon-ng", "start", base],
                capture_output=True,
                text=True,
                timeout=20,
            )
            airmon_output = f"{result.stdout or ''}\n{result.stderr or ''}"
        except (OSError, subprocess.SubprocessError) as exc:
            airmon_output = str(exc)

        # 3. Verify it actually entered monitor mode instead of trusting
        #    airmon-ng's exit code alone.
        mon = self._find_monitor_interface(base)
        if mon is None:
            mon = self._manual_enable_monitor(base)
        mon_type = get_interface_type(mon) if mon else None
        if mon is None or (mon_type is not None and mon_type != "monitor"):
            detail = self._last_meaningful_line(airmon_output)
            if not released:
                detail += " NetworkManager did not confirm interface release."
            raise RuntimeError(f"Could not enable monitor mode on {base}.{detail}")

        safe_run(["sudo", "ip", "link", "set", mon, "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        self.active_mon_iface = mon
        self.active_mon_base = base
        self._released_devices.add(base)
        return mon

    def ensure_monitor_ready(self, iface: str, channel=None) -> str:
        """
        Ensures ``iface`` is in monitor mode (and tuned to ``channel`` if given).

        Retries preparation if another service reclaimed the interface. Returns
        the actual monitor VIF name.
        """
        if not iface:
            raise RuntimeError("No monitor interface selected.")

        mon = iface
        iface_type = get_interface_type(iface) if self._interface_exists(iface) else None
        if not self._interface_exists(iface) or (iface_type is not None and iface_type != "monitor"):
            mon = self.enable_monitor_mode(iface)
        else:
            base = self._base_name(iface)
            self.active_mon_iface = mon
            self.active_mon_base = base
            self._released_devices.add(base)

        if channel is not None and not self._set_monitor_channel(mon, channel):
            base = self.active_mon_base or self._base_name(mon)
            # Recovery: release the radio again and re-enable monitor mode.
            release_device(base)
            self.disable_monitor_mode(mon)
            mon = self.enable_monitor_mode(base)
            if not self._set_monitor_channel(mon, channel):
                raise RuntimeError(
                    f"Could not set channel {channel} on {mon}: the interface "
                    "is still busy with another process."
                )

        return mon

    def disable_monitor_mode(self, mon_iface: str):
        """
        Stops monitor mode and returns the physical interface to NetworkManager.

        Accepts either the monitor VIF name (``wlan0mon``) or the base interface
        name (``wlan0``).
        """
        if not mon_iface:
            self.active_mon_iface = None
            return

        candidate_base = mon_iface[:-3] if mon_iface.endswith("mon") else mon_iface

        # Collect all monitor VIFs on this radio before stopping them.
        monitor_vifs = []

        def _remember(candidate):
            if candidate and candidate not in monitor_vifs:
                monitor_vifs.append(candidate)

        if self._interface_exists(mon_iface) and get_interface_type(mon_iface) == "monitor":
            _remember(mon_iface)
        if self._interface_exists(candidate_base):
            _remember(self._find_monitor_interface(candidate_base))
        if not monitor_vifs and self._interface_exists(mon_iface):
            _remember(mon_iface)

        for mon in monitor_vifs:
            try:
                safe_run(
                    ["sudo", "airmon-ng", "stop", mon],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
            except (OSError, subprocess.SubprocessError):
                pass

        # Determine the final physical interface after stopping monitor mode.
        base = candidate_base
        if not self._interface_exists(base):
            if self._interface_exists(mon_iface) and mon_iface != base:
                # airmon-ng may have left the VIF renamed: try restoring the
                # original name before returning it to NetworkManager.
                safe_run(["sudo", "ip", "link", "set", mon_iface, "down"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                try:
                    result = safe_run(
                        ["sudo", "ip", "link", "set", mon_iface, "name", base],
                        capture_output=True,
                        text=True,
                        timeout=3,
                    )
                    if result.returncode != 0 and self._interface_exists(mon_iface):
                        base = mon_iface
                except (OSError, subprocess.SubprocessError):
                    base = mon_iface if self._interface_exists(mon_iface) else base
            elif self._interface_exists(mon_iface):
                base = mon_iface

        if self._interface_exists(base):
            safe_run(["sudo", "ip", "link", "set", base, "down"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            safe_run(["sudo", "iw", "dev", base, "set", "type", "managed"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            safe_run(["sudo", "ip", "link", "set", base, "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            restore_device(base)

        self._released_devices.discard(base)
        active_base = self._base_name(self.active_mon_iface) if self.active_mon_iface else None
        if self.active_mon_iface == mon_iface or active_base == base:
            self.active_mon_iface = None
            self.active_mon_base = None

    def scan_networks(self, mon_iface: str, duration: int = 15, band=None):
        """
        Scans wireless networks using airodump-ng for the specified duration.

        Returns a list of enriched network dicts. Preserves ``bssid``, ``ch``,
        and ``essid`` keys for existing views while adding signal, security,
        clients, vendor, and honeypot score.
        """
        scan_prefix = f"/tmp/scan_wifi_{int(time.time())}_{random.randint(1000, 9999)}"
        mon_iface = self.ensure_monitor_ready(mon_iface)
        cmd = ["sudo", "timeout", "-k", "5", f"{int(duration)}s", "airodump-ng"]
        band_key = str(band or "").strip().lower()
        scan_band = ""
        if band_key in {"2.4", "2.4ghz", "2.4 ghz", "bg"}:
            cmd.extend(["--band", "bg"])
            scan_band = "2.4"
        elif band_key in {"5", "5ghz", "5 ghz", "a"}:
            cmd.extend(["--band", "a"])
            scan_band = "5"
        cmd.extend(["-w", scan_prefix, "--output-format", "csv", mon_iface])

        try:
            safe_run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            aps, stations = parse_airodump_csv(f"{scan_prefix}-01.csv")
            for ap in aps:
                ap["scan_band"] = scan_band
            return enrich_networks(aps, stations, interfaces=[mon_iface])
        except Exception:
            return []
        finally:
            for ext in ['-01.csv', '-01.cap', '-01.kismet.csv', '-01.kismet.netxml']:
                try:
                    os.remove(f"{scan_prefix}{ext}")
                except Exception:
                    pass

    def scan_clients(self, mon_iface: str, bssid: str, channel: str, duration: int = 10):
        """
        Captures clients connected to a specific access point.
        Returns a list of discovered client MAC addresses.
        """
        scan_prefix = f"/tmp/scan_clients_{int(time.time())}_{random.randint(1000, 9999)}"
        mon_iface = self.ensure_monitor_ready(mon_iface, channel=channel)
        cmd = [
            "sudo", "timeout", "-k", "5", f"{int(duration)}s", "airodump-ng",
            "--bssid", str(bssid), "-c", str(channel),
            "-w", scan_prefix, "--output-format", "csv", mon_iface,
        ]

        try:
            safe_run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _aps, stations = parse_airodump_csv(f"{scan_prefix}-01.csv")
            clients = [
                station["station_mac"]
                for station in stations
                if normalize_mac(station.get("bssid"))
            ]
            return list(dict.fromkeys(clients))
        except Exception:
            return []
        finally:
            for ext in ['-01.csv', '-01.cap', '-01.kismet.csv', '-01.kismet.netxml']:
                try:
                    os.remove(f"{scan_prefix}{ext}")
                except Exception:
                    pass

    def start_handshake_capture(self, mon_iface: str, target_net: dict, client_mac: str = "FF:FF:FF:FF:FF:FF",
                                on_output=None, on_finish=None):
        """
        Starts background airodump-ng capture and runs a deauth burst for handshake auditing.
        """
        session_dir = SessionManager.create_session(BASE_DIR_WIFI)
        ch = target_net['ch']
        bssid = target_net['bssid']
        mon_iface = self.ensure_monitor_ready(mon_iface, channel=ch)

        if on_output:
            on_output(f"[*] Starting airodump capture in {session_dir}...")

        # Start airodump-ng
        proc_airodump = safe_popen(
            ["sudo", "airodump-ng", "--channel", str(ch), "--bssid", bssid, "-w", f"{session_dir}/Capture", mon_iface],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        self.pm.register("airodump_handshake", proc_airodump)

        time.sleep(2)
        if proc_airodump.poll() is not None:
            raise RuntimeError(
                f"airodump-ng exited unexpectedly on {mon_iface}. "
                "Verify that the interface is still in monitor mode."
            )

        # Start deauth burst via aireplay-ng
        if client_mac and client_mac.upper() != "FF:FF:FF:FF:FF:FF":
            cmd_deauth = f"sudo aireplay-ng -0 10 -a {bssid} -c {client_mac} {mon_iface}"
            if on_output:
                on_output(f"[*] Sending deauth frames to {client_mac}...")
        else:
            cmd_deauth = f"sudo aireplay-ng -0 10 -a {bssid} {mon_iface}"
            if on_output:
                on_output("[*] Sending broadcast deauth frames...")

        def on_after_deauth(rc):
            if on_output:
                on_output(f"[+] CAP file saved to: {session_dir}")
                on_output("[*] You may now finish the audit")
            if on_finish:
                on_finish(session_dir)

        self.executor.run_async(cmd_deauth, on_output=on_output, on_finish=on_after_deauth)
        return session_dir

    def stop_handshake_capture(self):
        """
        Immediately stops airodump capture and handshake deauth processes.
        """
        try:
            self.executor.stop_current()
        except Exception:
            pass

        self.pm.terminate_proc("airodump_handshake", timeout=1)
        self.pm.pkill("airodump-ng")
        self.pm.pkill_force("airodump-ng")
        # Only stop the handshake burst (aireplay-ng -0 10 ...); do not touch
        # continuous deauth that may be running for Evil Twin.
        self.pm.pkill(r"aireplay-ng -0 10", full=True)
        self.pm.pkill_force(r"aireplay-ng -0 10", full=True)

    def stop_handshake_audit(self, mon_iface: str = None):
        """
        Finishes handshake capture and restores the network using the standard flow.
        """
        self.stop_handshake_capture()
        self.restore_wifi_system(mon_iface or self.active_mon_iface)

    def start_deauth_attack(self, mon_iface: str, target_net: dict, client_mac: str = None,
                            count: str = "0", on_output=None, on_finish=None):
        """
        Starts a directed or broadcast deauthentication session.

        Interface setup (releasing NetworkManager, verifying monitor mode, and
        setting channel) runs before launching aireplay-ng. On busy/unavailable
        BSSID errors, retries once after recovering the interface.
        """
        log = on_output or (lambda _msg: None)
        self.stop_deauth_attack()
        try:
            mon_iface = self.ensure_monitor_ready(mon_iface, channel=target_net['ch'])
        except Exception as exc:
            log(f"[!] Could not prepare deauth: {exc}")
            raise

        with self._deauth_lock:
            self._deauth_generation += 1
            generation = self._deauth_generation
            self._deauth_stop.clear()

        def build_cmd(iface):
            cmd = ["sudo", "aireplay-ng", "--deauth", str(count), "-a", target_net['bssid']]
            if client_mac and client_mac.upper() != "FF:FF:FF:FF:FF:FF":
                cmd.extend(["-c", client_mac])
            cmd.append(iface)
            return cmd

        def is_current():
            return (
                not self._deauth_stop.is_set()
                and generation == self._deauth_generation
            )

        def reader_loop(proc, attempt):
            failure = None
            try:
                for line in iter(proc.stdout.readline, ''):
                    if not is_current():
                        break
                    if not line:
                        continue
                    kind = classify_deauth_output(line)
                    if kind and failure is None:
                        failure = kind
                        log(f"[!] {line.rstrip()} ({kind})")
                    else:
                        log(line.rstrip())
                proc.stdout.close()
                rc = proc.wait()
            except Exception as exc:
                rc = -1
                failure = failure or "exception"
                log(f"[!] Error reading aireplay-ng: {exc}")

            if not is_current():
                return

            if failure and attempt == 0:
                log("[*] Retrying deauth after recovering interface...")
                try:
                    recovered = self.ensure_monitor_ready(mon_iface, channel=target_net['ch'])
                except Exception as exc:
                    log(f"[!] Could not recover interface: {exc}")
                    if on_finish:
                        on_finish(rc)
                    return
                if is_current():
                    launch(recovered, attempt + 1)
                return

            if failure:
                log("[!] Could not start deauth. Check the interface, channel, and AP visibility.")
            if on_finish:
                on_finish(rc)

        def launch(iface, attempt):
            cmd = line_buffered_command(build_cmd(iface))
            log(f"[*] Running: {' '.join(cmd)}")
            proc = safe_popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self._deauth_proc = proc
            self.pm.register("deauth_active", proc)
            threading.Thread(target=reader_loop, args=(proc, attempt), daemon=True).start()

        launch(mon_iface, 0)

    def stop_deauth_attack(self):
        """Stops the active deauth session and prevents pending retries."""
        self._deauth_stop.set()
        with self._deauth_lock:
            self._deauth_generation += 1
        self.pm.terminate_proc("deauth_active", timeout=2)
        self._deauth_proc = None

    def scan_networks_dual(self, mon1: str, mon2: str, duration: int = 20):
        """
        Scans the spectrum with two interfaces simultaneously (useful for 2.4GHz + 5GHz).
        Returns (unique_networks, iface_map).

        Keeps BSSID deduplication for existing views. WiFi Audit 2.0 uses its
        own (BSSID, band) merge.
        """
        prefix1 = f"/tmp/dual_scan1_{int(time.time())}_{random.randint(1000, 9999)}"
        prefix2 = f"/tmp/dual_scan2_{int(time.time())}_{random.randint(1000, 9999)}"
        if share_phy(mon1, mon2):
            raise RuntimeError(
                "Both interfaces share the same radio; use independent adapters."
            )
        mon1 = self.ensure_monitor_ready(mon1)
        mon2 = self.ensure_monitor_ready(mon2)

        cmd1 = [
            "sudo", "timeout", "-k", "5", f"{int(duration)}s", "airodump-ng",
            "-w", prefix1, "--output-format", "csv", mon1,
        ]
        cmd2 = [
            "sudo", "timeout", "-k", "5", f"{int(duration)}s", "airodump-ng",
            "-w", prefix2, "--output-format", "csv", mon2,
        ]

        raw_aps = []
        all_stations = []
        iface_by_bssid = {}
        try:
            p1 = safe_popen(cmd1, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p2 = safe_popen(cmd2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p1.wait()
            p2.wait()

            for prefix, mon_iface in ((prefix1, mon1), (prefix2, mon2)):
                aps, stations = parse_airodump_csv(f"{prefix}-01.csv")
                for ap in aps:
                    bssid = normalize_mac(ap.get("bssid"))
                    if not bssid:
                        continue
                    ap["source_iface"] = mon_iface
                    raw_aps.append(ap)
                    iface_by_bssid.setdefault(bssid, mon_iface)
                all_stations.extend(stations)
        finally:
            for prefix in (prefix1, prefix2):
                for ext in ['-01.csv', '-01.cap', '-01.kismet.csv', '-01.kismet.netxml']:
                    try:
                        os.remove(f"{prefix}{ext}")
                    except Exception:
                        pass

        # Deduplicate by BSSID keeping the reading with strongest signal.
        unique_aps = {}
        for ap in raw_aps:
            bssid = normalize_mac(ap.get("bssid"))
            if not bssid:
                continue
            previous = unique_aps.get(bssid)
            if previous is None:
                unique_aps[bssid] = ap
                continue
            new_power = ap.get("power")
            old_power = previous.get("power")
            if (
                isinstance(new_power, int) and new_power != -1
                and (not isinstance(old_power, int) or old_power == -1 or new_power > old_power)
            ):
                unique_aps[bssid] = ap
                iface_by_bssid[bssid] = ap.get("source_iface", iface_by_bssid.get(bssid, mon1))

        unique_networks = enrich_networks(
            list(unique_aps.values()),
            all_stations,
            interfaces=[mon1, mon2],
        )
        iface_map = {
            net["bssid"]: iface_by_bssid.get(net["bssid"], mon1)
            for net in unique_networks
        }
        return unique_networks, iface_map

    def scan_clients_passive(self, mon_iface: str, bssid: str, channel: str, duration: int = 30):
        """
        Passively collects clients associated with a BSSID on its channel for duration seconds.
        """
        prefix = f"/tmp/client_enum_{int(time.time())}_{random.randint(1000, 9999)}"
        mon_iface = self.ensure_monitor_ready(mon_iface, channel=channel)
        cmd = [
            "sudo", "timeout", "-k", "5", f"{int(duration)}s", "airodump-ng",
            "--bssid", str(bssid), "-c", str(channel),
            "-w", prefix, "--output-format", "csv", mon_iface,
        ]
        proc = safe_popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.pm.register("client_enum", proc)
        try:
            proc.wait()
            _aps, stations = parse_airodump_csv(f"{prefix}-01.csv")
            clients = [
                station["station_mac"]
                for station in stations
                if normalize_mac(station.get("bssid"))
            ]
            return list(dict.fromkeys(clients))
        except Exception:
            return []
        finally:
            for ext in ['-01.csv', '-01.cap', '-01.kismet.csv', '-01.kismet.netxml']:
                try:
                    os.remove(f"{prefix}{ext}")
                except Exception:
                    pass

    def scan_clients_dual(self, targets: list, duration: int = 30):
        """
        targets is [(net1, mon1), (net2, mon2)]
        Runs client scanning in parallel on both adapters.
        Returns [(net1, clients1), (net2, clients2)].
        """
        results = [None, None]
        if len(targets) >= 2 and share_phy(targets[0][1], targets[1][1]):
            raise RuntimeError(
                "Both interfaces share the same radio; use independent adapters."
            )

        def worker(idx, net, mon):
            clients = self.scan_clients_passive(mon, net['bssid'], net['ch'], duration=duration)
            results[idx] = (net, clients)

        threads = []
        for i, (net, mon) in enumerate(targets[:2]):
            t = threading.Thread(target=worker, args=(i, net, mon))
            t.start()
            threads.append(t)
        for t in threads:
            t.join()

        return [r for r in results if r is not None]

    def stop_client_enum(self):
        """Stops any active client enumeration airodump-ng process."""
        self.pm.terminate_proc("client_enum")
        self.pm.pkill("airodump-ng")

    def save_client_results(self, data, is_dual: bool = False) -> str:
        """
        Saves client enumeration results in Results_Clients/
        """
        timestamp = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
        prefix = "Clients_Dual" if is_dual else "Clients_Single"
        res_dir = os.path.join(BASE_DIR_CLIENTS, f"{prefix}-{timestamp}")
        os.makedirs(res_dir, exist_ok=True)

        if is_dual:
            filepath = os.path.join(res_dir, "clients_dual.txt")
            with open(filepath, "w") as f:
                for net, macs in data:
                    f.write(f"\n=== {net.get('essid', 'Unknown')} ({net.get('band_short', net.get('band', ''))}, CH{net.get('ch', '')}) ===\n")
                    f.write("\n".join(macs) if macs else "No clients detected\n")
                    f.write("\n")
        else:
            net, clients = data
            filepath = os.path.join(res_dir, "clients.txt")
            with open(filepath, "w") as f:
                f.write(f"ESSID: {net.get('essid', '')}\nBSSID: {net.get('bssid', '')}\n\nCONNECTED CLIENTS:\n")
                f.write("\n".join(clients) if clients else "No active clients detected.\n")

        return res_dir

    def restore_wifi_system(self, mon_ifaces=None):
        """
        Stops captures, disables monitor interfaces, and returns interfaces to
        NetworkManager without restarting the network service.
        """
        try:
            self.executor.stop_current()
        except Exception:
            pass
        self.stop_deauth_attack()
        self.pm.pkill("airodump-ng")
        self.pm.pkill_force("airodump-ng")
        self.pm.pkill("aireplay-ng")
        self.pm.pkill_force("aireplay-ng")

        targets = []
        if isinstance(mon_ifaces, str):
            targets = [mon_ifaces]
        elif mon_ifaces:
            targets = [iface for iface in mon_ifaces if iface]
        if self.active_mon_iface and self.active_mon_iface not in targets:
            targets.append(self.active_mon_iface)
        for base in sorted(self._released_devices):
            if base not in targets:
                targets.append(base)

        for iface in targets:
            try:
                self.disable_monitor_mode(iface)
            except Exception:
                pass

        # Safety net: restore any released radio that was not restored yet.
        for base in list(self._released_devices):
            try:
                restore_device(base)
            except Exception:
                pass
            self._released_devices.discard(base)

    def start_dual_deauth(self, mon1: str, mon2: str, net1: dict, net2: dict, burst: str = "0", callback=None):
        """
        Sets channels and starts dual deauthentication across two interfaces.
        """
        mon1 = self.ensure_monitor_ready(mon1, channel=net1['ch'])
        mon2 = self.ensure_monitor_ready(mon2, channel=net2['ch'])
        if share_phy(mon1, mon2):
            raise RuntimeError(
                "Both interfaces share the same radio; use independent adapters."
            )

        self.multi_deauth_instance = MultiDeauthAttack(
            mon_ifaces=[mon1, mon2],
            bssids=[net1['bssid'], net2['bssid']],
            channels=[str(net1['ch']), str(net2['ch'])],
            burst=burst,
            callback=callback
        )
        self.multi_deauth_instance.start()
        return self.multi_deauth_instance

    def stop_dual_deauth(self):
        """Stops the dual deauth session."""
        if self.multi_deauth_instance:
            self.multi_deauth_instance.stop()
            self.multi_deauth_instance = None
        self.pm.pkill("aireplay-ng")

    def list_saved_handshakes(self):
        """Returns saved handshake capture sessions."""
        return SessionManager.list_sessions(BASE_DIR_WIFI)

    def list_handshake_files(self, session_name: str):
        """Returns files (.cap, etc.) within a session."""
        session_path = os.path.join(BASE_DIR_WIFI, session_name)
        return SessionManager.list_session_files(session_path)
