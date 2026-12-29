"""
dragonfly/core/wifi_interfaces.py - Actual capabilities of WiFi interfaces.

Centralizes queries for the modes supported by each ``phy`` so views and
services never offer interfaces incapable of monitor mode or AP mode. On
FullMAC adapters (such as the Raspberry Pi's onboard brcmfmac), the onboard
``phy`` supports AP mode but not monitor mode, whereas a USB adapter may
support both. Picking the wrong interface triggers ``aireplay-ng`` failures
such as "No such BSSID available" or "Device or resource busy".
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from dragonfly.core.hardware import get_wifi_interfaces
from dragonfly.core.routing import (
    find_upstream,
    get_default_routes,
    get_dns_servers,
    get_interface_ipv4,
)
from dragonfly.core.subprocess_utils import safe_run

# Common paths when ``iw`` is not in the process PATH (e.g. app launched from a
# session without /sbin). ``shutil.which`` is checked first.
_IW_CANDIDATES = ("/sbin/iw", "/usr/sbin/iw", "/usr/bin/iw")
_MONITOR_MODE = "monitor"
_AP_MODE = "ap"


def get_iw_binary() -> str | None:
    """Returns the path to ``iw`` or ``None`` if not installed."""
    found = shutil.which("iw")
    if found:
        return found
    for candidate in _IW_CANDIDATES:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _run_iw(args, timeout=3):
    """Runs ``iw`` capturing output. Returns ``CompletedProcess`` or ``None``."""
    binary = get_iw_binary()
    if not binary:
        return None
    try:
        return safe_run(
            [binary, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def get_phy_name(iface: str) -> str | None:
    """Gets the ``phy`` name associated with an interface (``phy0``, ``phy1``...)."""
    phy_link = f"/sys/class/net/{iface}/phy80211"
    if os.path.islink(phy_link):
        try:
            return os.path.basename(os.readlink(phy_link))
        except OSError:
            pass

    result = _run_iw(["dev", iface, "info"])
    if result is None or result.returncode != 0:
        return None
    for line in (result.stdout or "").splitlines():
        match = re.match(r"^\s*wiphy\s+(\S+)", line)
        if match:
            return match.group(1)
    return None


def parse_supported_modes(phy_output: str) -> set[str]:
    """
    Extracts supported modes from the ``Supported interface modes`` section of ``iw phy``.

    Returns an empty set if the block is missing or empty.
    """
    if not phy_output:
        return set()

    lines = phy_output.splitlines()
    for index, line in enumerate(lines):
        if "Supported interface modes:" not in line:
            continue

        modes = set()
        cursor = index + 1
        # The block contains bulleted lines and ends at the next section
        # (Band, valid interface combinations, etc.).
        while cursor < len(lines):
            candidate = lines[cursor].strip()
            if not candidate:
                cursor += 1
                continue
            if not candidate.startswith("*"):
                break
            mode = candidate.lstrip("*").strip().lower()
            if mode:
                modes.add(mode)
            cursor += 1
        return modes

    return set()


def parse_iw_dev_info(dev_output: str) -> dict:
    """
    Parses the output of ``iw dev <iface> info``.

    Returns ``{"type": str|None, "channel": int|None, "ssid": str|None}``.
    """
    info = {"type": None, "channel": None, "ssid": None}
    if not dev_output:
        return info

    for line in dev_output.splitlines():
        stripped = line.strip()
        match = re.match(r"^type\s+(\S+)", stripped)
        if match:
            info["type"] = match.group(1).lower()
            continue

        match = re.match(r"^channel\s+(\d+)", stripped)
        if match:
            try:
                info["channel"] = int(match.group(1))
            except ValueError:
                info["channel"] = None
            continue

        match = re.match(r"^ssid\s+(.+)$", stripped)
        if match:
            info["ssid"] = match.group(1).strip()

    return info


def get_interface_info(iface: str) -> dict:
    """Current interface state: type, channel, and SSID (if applicable)."""
    result = _run_iw(["dev", iface, "info"])
    if result is None or result.returncode != 0:
        return {"type": None, "channel": None, "ssid": None}
    return parse_iw_dev_info(result.stdout or "")


def get_interface_type(iface: str) -> str | None:
    """Current nl80211 interface type in lowercase (``monitor``, ``ap``...)."""
    return get_interface_info(iface).get("type")


def get_interface_channel(iface: str) -> int | None:
    """Current interface channel or ``None`` if undetermined."""
    return get_interface_info(iface).get("channel")


def get_supported_modes(iface: str) -> set[str] | None:
    """
    Modes supported by the ``phy`` of ``iface``.

    Returns ``None`` when querying fails (iw missing or error), allowing callers
    to degrade to "unknown" instead of blocking the interface. An empty set
    means the section was queried but contained no modes.
    """
    if not iface or not os.path.exists(f"/sys/class/net/{iface}"):
        return None

    phy = get_phy_name(iface)
    if not phy:
        return None

    result = _run_iw(["phy", phy, "info"])
    if result is None or result.returncode != 0:
        return None
    return parse_supported_modes(result.stdout or "")


def supports_monitor(iface: str) -> bool:
    """True if the interface supports monitor mode (or could not be determined)."""
    modes = get_supported_modes(iface)
    return modes is None or _MONITOR_MODE in modes


def supports_ap(iface: str) -> bool:
    """True if the interface supports AP mode (or could not be determined)."""
    modes = get_supported_modes(iface)
    return modes is None or _AP_MODE in modes


def share_phy(iface1: str, iface2: str) -> bool:
    """
    True if both interfaces belong to the same physical radio.

    Two VIFs on the same ``phy`` cannot run monitor and AP simultaneously on
    adapters that do not advertise interface combinations (most USB adapters).
    """
    phy1 = get_phy_name(iface1)
    phy2 = get_phy_name(iface2)
    return bool(phy1 and phy2 and phy1 == phy2)


def unique_phy_interfaces(ifaces) -> list[str]:
    """Keeps a single interface per physical radio in stable order."""
    result = []
    seen = set()
    for iface in ifaces:
        phy = get_phy_name(iface) or f"iface:{iface}"
        if phy in seen:
            continue
        seen.add(phy)
        result.append(iface)
    return result


def get_monitor_interfaces(unique_phys: bool = False) -> list[str]:
    """WiFi interfaces usable for monitor mode, in stable order."""
    interfaces = [iface for iface in get_wifi_interfaces() if supports_monitor(iface)]
    return unique_phy_interfaces(interfaces) if unique_phys else interfaces


def get_ap_interfaces(unique_phys: bool = False) -> list[str]:
    """WiFi interfaces usable as an access point, in stable order."""
    interfaces = [iface for iface in get_wifi_interfaces() if supports_ap(iface)]
    return unique_phy_interfaces(interfaces) if unique_phys else interfaces


def get_deauth_interfaces(ap_iface: str) -> list[str]:
    """
    Monitor interfaces usable for deauth while ``ap_iface`` runs as an AP.

    Excludes the AP interface itself and any VIF sharing its physical radio.
    """
    return [
        iface for iface in get_monitor_interfaces(unique_phys=True)
        if iface != ap_iface and not share_phy(iface, ap_iface)
    ]


def get_evil_twin_ap_interfaces() -> list[str]:
    """
    Interfaces that can act as an AP while leaving at least one other radio for deauth.

    On a single-radio device (without AP+monitor combinations), an Evil Twin
    with deauth cannot run; it is better not to offer that combination than to
    launch an attack guaranteed to fail.
    """
    return [
        iface for iface in get_ap_interfaces()
        if get_deauth_interfaces(iface)
    ]


def parse_supported_bands(phy_output: str) -> dict:
    """
    Extracts 2.4 GHz and 5 GHz band support from ``iw phy`` output.

    Relies on advertised frequencies (2412 MHz, 5180 MHz...) rather than band
    indices, which vary by driver. Returns keys ``2.4`` and ``5``.
    """
    bands = {"2.4": False, "5": False}
    # ``iw`` may print "2412 MHz" or "2412.0 MHz" depending on the version.
    for match in re.finditer(r"\b(\d{4,5})(?:\.\d+)?\s+MHz\b", phy_output or ""):
        try:
            frequency = int(match.group(1))
        except ValueError:
            continue
        if 2400 <= frequency < 2500:
            bands["2.4"] = True
        elif 4900 <= frequency < 5925:
            bands["5"] = True
    return bands


def get_supported_bands(iface: str) -> dict:
    """
    Bands supported by an interface's ``phy``.

    If ``iw`` cannot be queried, conservatively assumes 2.4 GHz only so a 5 GHz
    AP that hardware might reject is not offered.
    """
    default = {"2.4": True, "5": False}
    if not iface or not os.path.exists(f"/sys/class/net/{iface}"):
        return default
    phy = get_phy_name(iface)
    if not phy:
        return default
    result = _run_iw(["phy", phy, "info"])
    if result is None or result.returncode != 0:
        return default
    return parse_supported_bands(result.stdout or "")


def get_internet_upstream_options(ap_iface: str) -> list[dict]:
    """
    Internet uplinks the operator can assign to a given AP interface.

    Lists all interfaces with a default route and IPv4 address, excluding the AP
    interface itself and any VIF sharing its physical radio. Sorted by route
    metric, while allowing the UI to pick any option.
    """
    options = []
    seen = set()
    routes = sorted(
        get_default_routes(),
        key=lambda item: (item.get("metric", 0), item.get("iface") or ""),
    )
    for route in routes:
        iface = route.get("iface")
        if not iface or iface in seen or iface == ap_iface:
            continue
        if share_phy(ap_iface, iface):
            continue
        interface = get_interface_ipv4(iface)
        if interface is None:
            continue
        seen.add(iface)
        options.append({
            **route,
            "ip": str(interface.ip),
            "cidr": str(interface),
            "network": str(interface.network),
            "dns": get_dns_servers(iface),
        })
    return options


def get_internet_ap_interfaces() -> list[dict]:
    """Radios that can act as an AP and have at least one selectable upstream."""
    result = []
    for ap_iface in get_ap_interfaces(unique_phys=True):
        upstreams = get_internet_upstream_options(ap_iface)
        if not upstreams:
            continue
        result.append({
            "ap_iface": ap_iface,
            "bands": get_supported_bands(ap_iface),
            "upstreams": upstreams,
        })
    return result


def build_internet_candidate(ap_iface: str, upstream: dict | None) -> dict | None:
    """Builds a validated AP/upstream combination."""
    if not ap_iface or not upstream:
        return None
    upstream_iface = upstream.get("iface")
    if not upstream_iface or upstream_iface == ap_iface:
        return None
    if share_phy(ap_iface, upstream_iface):
        return None

    monitors = []
    for iface in get_monitor_interfaces(unique_phys=True):
        if iface in (ap_iface, upstream_iface):
            continue
        if share_phy(iface, ap_iface) or share_phy(iface, upstream_iface):
            continue
        monitors.append(iface)

    return {
        "ap_iface": ap_iface,
        "upstream": dict(upstream),
        "monitor_ifaces": monitors,
        "bands": get_supported_bands(ap_iface),
        "single_deauth": bool(monitors),
        "dual_deauth": len(monitors) >= 2,
    }


def get_internet_ap_candidates() -> list[dict]:
    """
    Default AP + Internet combinations.

    For each AP-capable interface, picks the best distinct upstream and computes
    available monitor radios. The UI may substitute the upstream with any entry
    from ``get_internet_upstream_options()``.
    """
    candidates = []
    for ap_iface in get_ap_interfaces(unique_phys=True):
        upstream = find_upstream(ap_iface=ap_iface)
        candidate = build_internet_candidate(ap_iface, upstream)
        if candidate:
            candidates.append(candidate)
    return candidates


def get_internet_scan_interface(ap_iface: str, monitor_ifaces=None,
                                upstream_iface: str | None = None):
    """
    Selects a radio to scan networks before launching the AP.

    Returns ``(interface, temporary)``. ``temporary=True`` indicates the
    interface is used solely for scanning and must be returned to NetworkManager
    before starting the AP (for example, ``wlan1`` itself when it will become
    the AP). Returns ``(None, False)`` if no monitor radio is available.
    """
    monitors = list(monitor_ifaces or [])
    if monitors:
        return monitors[0], False

    if (ap_iface and ap_iface != upstream_iface
            and supports_monitor(ap_iface)):
        return ap_iface, True

    for iface in get_monitor_interfaces(unique_phys=True):
        if iface in (ap_iface, upstream_iface):
            continue
        if share_phy(iface, ap_iface):
            continue
        if upstream_iface and share_phy(iface, upstream_iface):
            continue
        return iface, True
    return None, False
