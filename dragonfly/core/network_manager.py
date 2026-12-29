"""
dragonfly/core/network_manager.py - Coordination with NetworkManager.

When NetworkManager manages a WiFi interface, it holds an active wpa_supplicant
connection and, on many drivers, blocks nl80211 mode switches with
``Device or resource busy``. Attacks requiring monitor mode or AP mode must
release the interface first and return it to NetworkManager once finished.

This module encapsulates those operations to avoid restarting NetworkManager
(which would also drop the operator's SSH interface) and waits within bounded
timeouts for device state transitions.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time

from dragonfly.core.subprocess_utils import safe_run

_NMCLI_CANDIDATES = ("/usr/bin/nmcli", "/usr/sbin/nmcli", "/bin/nmcli", "/sbin/nmcli")
_UNMANAGED = "unmanaged"


def get_nmcli_binary() -> str | None:
    """Returns the path to ``nmcli`` or ``None`` if NetworkManager is not installed."""
    found = shutil.which("nmcli")
    if found:
        return found
    for candidate in _NMCLI_CANDIDATES:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def is_available() -> bool:
    """True if ``nmcli`` is available on the system."""
    return get_nmcli_binary() is not None


def _run_nmcli(args, timeout=8):
    """Runs ``nmcli`` capturing output. Returns ``CompletedProcess`` or ``None``."""
    binary = get_nmcli_binary()
    if not binary:
        return None
    try:
        return safe_run(
            ["sudo", binary, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _split_terse_fields(line: str) -> list[str]:
    """
    Splits an ``nmcli -t`` line while honoring ``\\:`` and ``\\\\`` escapes.
    """
    fields = []
    current = []
    escaped = False
    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(char)
    fields.append("".join(current))
    return fields


def parse_device_status(output: str) -> dict[str, dict[str, str]]:
    """
    Parses the output of ``nmcli -t -f DEVICE,STATE,CONNECTION device status``.

    Returns ``{iface: {"state": "connected", "connection": "profile"}}``.
    """
    devices = {}
    for line in (output or "").splitlines():
        if not line.strip():
            continue
        fields = _split_terse_fields(line)
        if len(fields) < 2:
            continue
        iface = fields[0].strip()
        state = fields[1].strip().lower()
        connection = fields[2].strip() if len(fields) > 2 else ""
        if not iface:
            continue
        devices[iface] = {"state": state, "connection": connection}
    return devices


def get_device_status() -> dict[str, dict[str, str]]:
    """Returns the status of all devices known to NetworkManager."""
    result = _run_nmcli(["-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"], timeout=5)
    if result is None or result.returncode != 0:
        return {}
    return parse_device_status(result.stdout or "")


def get_device_state(iface: str) -> str | None:
    """Returns an interface's state according to NetworkManager, or ``None`` if unknown."""
    status = get_device_status()
    entry = status.get(iface)
    return entry["state"] if entry else None


def is_managed(iface: str) -> bool | None:
    """
    True if NetworkManager manages the interface, False if ``unmanaged``.

    ``None`` means it could not be determined (nmcli missing or interface not
    listed), in which case callers should continue in best-effort mode.
    """
    state = get_device_state(iface)
    if state is None:
        return None
    return state != _UNMANAGED


def _wait_for_state(iface: str, states: set[str], timeout: float, interval: float = 0.25) -> str | None:
    """Waits until the interface reaches one of ``states``. Returns the final state."""
    deadline = time.monotonic() + max(0.0, timeout)
    last_state = None
    while True:
        last_state = get_device_state(iface)
        if last_state in states:
            return last_state
        if time.monotonic() >= deadline:
            return last_state
        time.sleep(interval)


def release_device(iface: str, timeout: float = 6.0) -> bool:
    """
    Releases an interface from NetworkManager (``managed no``) and waits until it
    becomes ``unmanaged``.

    Never restarts NetworkManager: all other interfaces and SSH sessions remain
    intact. Returns True if the interface was released or if nmcli is unavailable
    (nothing to release).
    """
    if not iface:
        return False
    if not is_available():
        return True

    state = get_device_state(iface)
    if state == _UNMANAGED:
        return True

    result = _run_nmcli(["device", "set", iface, "managed", "no"], timeout=8)
    if result is None or result.returncode != 0:
        # If NetworkManager does not know the interface, it is effectively free.
        current = get_device_state(iface)
        return current == _UNMANAGED

    final_state = _wait_for_state(iface, {_UNMANAGED}, timeout=timeout)
    return final_state == _UNMANAGED


def restore_device(iface: str, timeout: float = 10.0, connect: bool = True) -> bool:
    """
    Returns an interface to NetworkManager (``managed yes``).

    Waits until it leaves the ``unmanaged`` state and, if left disconnected,
    attempts to reconnect using its saved profile. Returns True if the interface
    is managed again.
    """
    if not iface:
        return False
    if not is_available():
        return True

    state = get_device_state(iface)
    if state is not None and state != _UNMANAGED:
        return True

    result = _run_nmcli(["device", "set", iface, "managed", "yes"], timeout=8)
    if result is None or result.returncode != 0:
        return False

    deadline = time.monotonic() + max(0.0, timeout)
    final_state = None
    while time.monotonic() < deadline:
        final_state = get_device_state(iface)
        if final_state is not None and final_state != _UNMANAGED:
            break
        time.sleep(0.3)

    if final_state is None or final_state == _UNMANAGED:
        return False

    if connect and final_state == "disconnected":
        # Best-effort: NM may take a moment to apply autoconnect. Does not block
        # beyond the timeout and a failure here does not invalidate restoration.
        _run_nmcli(["device", "connect", iface], timeout=max(10, int(timeout)))
    return True
