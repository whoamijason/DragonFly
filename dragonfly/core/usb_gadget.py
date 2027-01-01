"""
dragonfly/core/usb_gadget.py - Composite USB gadget profile engine (configfs) for Raspberry Pi Zero.

Builds, tears down, and HOT-SWAPS USB gadget functions (HID keyboard, ECM/RNDIS
network, or composite combinations) without rebooting, as long as the OTG port
is in peripheral mode. Switching between host and peripheral still requires a
reboot because ``dr_mode`` is set in /boot/firmware/config.txt at boot time.

Management CLI:

    python3 -m dragonfly.core.usb_gadget status            # current status
    python3 -m dragonfly.core.usb_gadget list              # available profiles
    python3 -m dragonfly.core.usb_gadget apply <profile>   # live hot-swap
    python3 -m dragonfly.core.usb_gadget teardown          # remove gadget
    python3 -m dragonfly.core.usb_gadget dr-mode host|peripheral
    python3 -m dragonfly.core.usb_gadget enable|disable    # boot service
    python3 -m dragonfly.core.usb_gadget persist <profile> # persisted profile
    python3 -m dragonfly.core.usb_gadget install-assets    # script + systemd unit
    python3 -m dragonfly.core.usb_gadget boot              # rebuild on boot
"""

import contextlib
import glob
import os
import random
import subprocess
import sys
import time

from dragonfly.core.subprocess_utils import safe_run

# -------------------------------------------------------------
# PATHS AND CONSTANTS
# -------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

GADGET_NAME = "dragonfly"
CONFIGFS_ROOT = "/sys/kernel/config"
GADGET_DIR = os.path.join(CONFIGFS_ROOT, "usb_gadget", GADGET_NAME)
HIDG_DEVICE = "/dev/hidg0"

BOOT_SCRIPT = "/usr/local/bin/usb_gadget.sh"
SERVICE_NAME = "usb_gadget.service"
SERVICE_PATH = "/etc/systemd/system/usb_gadget.service"
PROFILE_STATE_DIR = "/etc/dragonfly"
PROFILE_STATE_FILE = os.path.join(PROFILE_STATE_DIR, "gadget_profile")

DEFAULT_PROFILE = "hid"

# Standard HID keyboard report descriptor (45 bytes, report length 8).
HID_REPORT_DESCRIPTOR = bytes([
    0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7,
    0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02, 0x95, 0x01,
    0x75, 0x08, 0x81, 0x03, 0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x25, 0x65,
    0x05, 0x07, 0x19, 0x00, 0x29, 0x65, 0x81, 0x00, 0xC0,
])

# Available profiles. Distinct PIDs prevent Windows from caching a driver
# for one function set and reusing it for another after a hot-swap.
PROFILES = {
    "hid": {
        "id_vendor": 0x1D6B,
        "id_product": 0x0104,
        "product": "HID (Keyboard)",
        "functions": ("hid",),
    },
    "ecm": {
        "id_vendor": 0x0525,
        "id_product": 0xA4A1,
        "product": "CDC ECM Ethernet",
        "functions": ("ecm",),
    },
    "rndis": {
        "id_vendor": 0x0525,
        "id_product": 0xA4A2,
        "product": "RNDIS Ethernet",
        "functions": ("rndis",),
    },
    "hid_ecm": {
        "id_vendor": 0x0525,
        "id_product": 0xA4A3,
        "product": "HID + CDC ECM Gadget",
        "functions": ("hid", "ecm"),
    },
    "hid_rndis": {
        "id_vendor": 0x0525,
        "id_product": 0xA4A4,
        "product": "HID + RNDIS Gadget",
        "functions": ("hid", "rndis"),
    },
}

# Human-readable labels for the GUI (display order included).
PROFILE_LABELS = {
    "hid": "Rubber Ducky (HID)",
    "rndis": "Poison Windows (RNDIS)",
    "ecm": "Poison Mac/Linux (ECM)",
    "hid_rndis": "Ducky + Poison Windows (HID+RNDIS)",
    "hid_ecm": "Ducky + Poison Linux (HID+ECM)",
}
PROFILE_ORDER = ["hid", "rndis", "ecm", "hid_rndis", "hid_ecm"]

# Tolerant aliases for legacy or CLI invocations.
ALIASES = {
    "gadget": "hid",
    "ducky": "hid",
    "keyboard": "hid",
    "teclado": "hid",
    "windows": "rndis",
    "win": "rndis",
    "linux": "ecm",
    "mac": "ecm",
    "hid+ecm": "hid_ecm",
    "hid-ecm": "hid_ecm",
    "hid+rndis": "hid_rndis",
    "hid-rndis": "hid_rndis",
}


def _logger(log):
    return log if callable(log) else (lambda _msg: None)


def normalize_profile(name) -> str:
    """Normalizes a profile name ('gadget' -> 'hid', lowercase, stripped)."""
    key = str(name or "").strip().lower()
    return ALIASES.get(key, key)


# -------------------------------------------------------------
# CONFIGFS WRITE / CLEANUP
# -------------------------------------------------------------
def _write_bytes(path: str, data: bytes):
    with open(path, "wb") as f:
        f.write(data)


def _write_str(path: str, value):
    _write_bytes(path, str(value).encode())


def _rmdir(path: str, retries: int = 5, delay: float = 0.3) -> bool:
    """rmdir tolerant of transient configfs EBUSY/ENOTEMPTY errors."""
    for _attempt in range(retries):
        try:
            os.rmdir(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(delay)
    return not os.path.exists(path)


# -------------------------------------------------------------
# SYSTEM STATUS
# -------------------------------------------------------------
def configfs_available() -> bool:
    """
    True if configfs is mounted at /sys/kernel/config.

    Note: the 'usb_gadget' subdirectory only appears once libcomposite is
    loaded, so the actual mount is verified in /proc/mounts.
    """
    if not os.path.isdir(CONFIGFS_ROOT):
        return False
    try:
        with open("/proc/mounts", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3 and parts[1] == CONFIGFS_ROOT and parts[2] == "configfs":
                    return True
    except OSError:
        pass
    return False


def udc_controllers():
    """Registered UDC controllers. Only present in peripheral mode."""
    return sorted(glob.glob("/sys/class/udc/*"))


def is_peripheral_mode() -> bool:
    """True if the OTG port is in peripheral (gadget) mode and can emulate functions."""
    return bool(udc_controllers())


def current_profile():
    """Active profile inferred from functions present in configfs."""
    if not os.path.isdir(GADGET_DIR):
        return None
    functions = set()
    for entry in glob.glob(os.path.join(GADGET_DIR, "functions", "*")):
        name = os.path.basename(entry)
        if name.startswith("hid"):
            functions.add("hid")
        elif name.startswith("ecm"):
            functions.add("ecm")
        elif name.startswith("rndis"):
            functions.add("rndis")
    if not functions:
        return None
    for key, meta in PROFILES.items():
        if set(meta["functions"]) == functions:
            return key
    return "unknown"


def gadget_net_interfaces():
    """Network interfaces created by the gadget (usb0 / enx*)."""
    interfaces = []
    try:
        for iface in sorted(os.listdir("/sys/class/net")):
            if iface == "lo":
                continue
            if iface.startswith("usb") or iface.startswith("enx"):
                interfaces.append(iface)
    except OSError:
        pass

    # Fallback: any netdev whose device symlink points to the gadget subsystem.
    try:
        for iface in sorted(os.listdir("/sys/class/net")):
            if iface in interfaces or iface == "lo":
                continue
            link = os.path.realpath(f"/sys/class/net/{iface}/device")
            if "gadget" in link:
                interfaces.append(iface)
    except OSError:
        pass
    return interfaces


def service_enabled() -> bool:
    try:
        proc = subprocess.run(
            ["systemctl", "is-enabled", SERVICE_NAME],
            capture_output=True, text=True, timeout=5,
            stdin=subprocess.DEVNULL,
        )
        return proc.stdout.strip() == "enabled"
    except Exception:
        return False


def status() -> dict:
    """Full gadget status for diagnostics and the graphical interface."""
    return {
        "configfs": configfs_available(),
        "peripheral": is_peripheral_mode(),
        "udc": [os.path.basename(u) for u in udc_controllers()],
        "profile": current_profile(),
        "persisted": load_persisted_profile(),
        "hidg": os.path.exists(HIDG_DEVICE),
        "net_ifaces": gadget_net_interfaces(),
        "service_enabled": service_enabled(),
        "boot_script": os.path.exists(BOOT_SCRIPT),
    }


# -------------------------------------------------------------
# BOOT PROFILE PERSISTENCE
# -------------------------------------------------------------
def load_persisted_profile() -> str:
    try:
        with open(PROFILE_STATE_FILE, "r", encoding="utf-8") as f:
            key = normalize_profile(f.read())
        if key in PROFILES:
            return key
    except OSError:
        pass
    return DEFAULT_PROFILE


def persist_profile(profile: str, log=None) -> bool:
    key = normalize_profile(profile)
    if key not in PROFILES:
        _logger(log)(f"[!] Unknown profile: {profile}")
        return False
    try:
        os.makedirs(PROFILE_STATE_DIR, exist_ok=True)
        _write_str(PROFILE_STATE_FILE, key + "\n")
        _logger(log)(f"[+] Profile '{key}' saved for next boot.")
        return True
    except OSError as exc:
        _logger(log)(f"[!] Could not persist profile: {exc}")
        return False


# -------------------------------------------------------------
# GADGET CONSTRUCTION
# -------------------------------------------------------------
def _ensure_modules(log=None):
    """Loads required kernel modules. modprobe is idempotent."""
    for module in ("libcomposite", "usb_f_hid", "usb_f_ecm", "usb_f_rndis", "u_ether"):
        try:
            safe_run(["modprobe", module], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except Exception:
            _logger(log)(f"[!] Warning: could not load module {module}")


def _random_mac() -> str:
    return "02:%02x:%02x:%02x:%02x:%02x" % tuple(random.randint(0, 255) for _ in range(5))


def _create_hid_function(log=None):
    path = os.path.join(GADGET_DIR, "functions", "hid.usb0")
    os.mkdir(path)
    _write_str(os.path.join(path, "protocol"), "1")
    _write_str(os.path.join(path, "subclass"), "1")
    _write_str(os.path.join(path, "report_length"), "8")
    _write_bytes(os.path.join(path, "report_desc"), HID_REPORT_DESCRIPTOR)
    return path


def _create_ecm_function(log=None):
    path = os.path.join(GADGET_DIR, "functions", "ecm.usb0")
    os.mkdir(path)
    # Random host MAC per session: prevents NetworkManager from ignoring the interface.
    _write_str(os.path.join(path, "host_addr"), _random_mac())
    _write_str(os.path.join(path, "dev_addr"), "02:11:22:33:44:56")
    return path


def _create_rndis_function(log=None):
    path = os.path.join(GADGET_DIR, "functions", "rndis.usb0")
    os.mkdir(path)
    return path


def _configure_rndis_os_desc(log=None):
    """Microsoft OS descriptors so Windows binds the RNDIS driver without signing."""
    os_desc = os.path.join(GADGET_DIR, "os_desc")
    _write_str(os.path.join(os_desc, "use"), "1")
    _write_str(os.path.join(os_desc, "b_vendor_code"), "0xcd")
    _write_str(os.path.join(os_desc, "qw_sign"), "MSFT100")

    interface = os.path.join(GADGET_DIR, "functions", "rndis.usb0", "os_desc", "interface.rndis")
    os.makedirs(interface, exist_ok=True)
    _write_str(os.path.join(interface, "compatible_id"), "RNDIS")
    _write_str(os.path.join(interface, "sub_compatible_id"), "5162001")


@contextlib.contextmanager
def _chdir(path):
    """Temporary directory change (configfs resolves symlinks relative to cwd)."""
    previous = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def _link_function(function_name: str):
    """
    Links a function to configuration c.1.

    Important: configfs resolves symlink targets via kern_path() using the
    process cwd, so the symlink must be created from inside the gadget directory
    (equivalent to `ln -s functions/hid.usb0 configs/c.1/`).
    """
    with _chdir(GADGET_DIR):
        os.symlink(
            os.path.join("functions", function_name),
            os.path.join("configs", "c.1", function_name),
        )


def _link_os_desc():
    """
    Publishes the configuration carrying Microsoft OS descriptors for RNDIS.

    On modern kernels the 'os_desc' group already exists inside the gadget and
    cannot be removed (EPERM); the proper symlink is created INSIDE the group:
    ``os_desc/c.1 -> configs/c.1`` (equivalent to `cd gadget && ln -s configs/c.1 os_desc/`).
    """
    with _chdir(GADGET_DIR):
        os.symlink(os.path.join("configs", "c.1"), os.path.join("os_desc", "c.1"))


def _bind_udc(log=None, retries: int = 3):
    """Binds the gadget to the first available UDC controller."""
    udcs = udc_controllers()
    if not udcs:
        raise RuntimeError(
            "No UDC controller found: the OTG port is in host mode. "
            "dr_mode=peripheral is required (changes take effect after reboot)."
        )

    last_error = None
    for _attempt in range(retries):
        try:
            _write_str(os.path.join(GADGET_DIR, "UDC"), os.path.basename(udcs[0]))
            return
        except OSError as exc:
            last_error = exc
            time.sleep(1.0)
    raise RuntimeError(f"Could not bind gadget to UDC {udcs[0]}: {last_error}")


def _bring_up_network_interfaces(log=None, timeout: float = 5.0) -> list:
    """
    Brings up gadget network interfaces IMMEDIATELY after binding the UDC.

    Critical on Linux: if ``usb0`` stays down, the host sees carrier drop within
    seconds and NetworkManager aborts DHCP. Bringing the link up later (e.g.,
    when clicking "Launch Poison Attack") causes a carrier-off/on cycle that on
    dwc2 leaves the OUT endpoint stuck in EPENA+EPDIS: the host transmits, URBs
    never complete, and NETDEV WATCHDOG fires. Therefore, the link is brought up
    here before the host drops the interface, with no subsequent down/up flaps.
    """
    log = _logger(log)
    deadline = time.monotonic() + timeout
    interfaces = []

    while time.monotonic() < deadline:
        interfaces = gadget_net_interfaces()
        if interfaces:
            break
        time.sleep(0.1)

    if not interfaces:
        log("[!] Profile did not create any gadget network interfaces.")
        return []

    active = []
    for iface in interfaces:
        try:
            safe_run(
                ["ip", "link", "set", iface, "up"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            active.append(iface)
        except Exception:
            pass

    if active:
        log(f"[+] Gadget network link active: {', '.join(active)}.")
    else:
        log("[!] Could not bring up gadget network interfaces.")
    return active


def build(profile: str, log=None) -> bool:
    """Creates the complete gadget for the given profile and binds it to the UDC."""
    log = _logger(log)
    key = normalize_profile(profile)
    if key not in PROFILES:
        log(f"[!] Unknown profile: {profile}")
        return False
    if not configfs_available():
        log("[!] configfs is not available at /sys/kernel/config.")
        return False

    meta = PROFILES[key]
    log(f"[*] Building composite USB gadget: {key} ({', '.join(meta['functions'])})...")
    _ensure_modules(log)

    if not os.path.isdir(os.path.join(CONFIGFS_ROOT, "usb_gadget")):
        log("[!] configfs usb_gadget subsystem is unavailable (is libcomposite loaded?).")
        return False

    os.mkdir(GADGET_DIR)
    _write_str(os.path.join(GADGET_DIR, "idVendor"), "0x%04x" % meta["id_vendor"])
    _write_str(os.path.join(GADGET_DIR, "idProduct"), "0x%04x" % meta["id_product"])
    _write_str(os.path.join(GADGET_DIR, "bcdDevice"), "0x0100")
    _write_str(os.path.join(GADGET_DIR, "bcdUSB"), "0x0200")

    strings = os.path.join(GADGET_DIR, "strings", "0x409")
    os.makedirs(strings)
    _write_str(os.path.join(strings, "serialnumber"), "fedcba9876543210")
    _write_str(os.path.join(strings, "manufacturer"), "DragonFly")
    _write_str(os.path.join(strings, "product"), meta["product"])

    config = os.path.join(GADGET_DIR, "configs", "c.1")
    os.makedirs(os.path.join(config, "strings", "0x409"))
    _write_str(os.path.join(config, "strings", "0x409", "configuration"), "DragonFly config")
    _write_str(os.path.join(config, "MaxPower"), "250")

    for func in meta["functions"]:
        if func == "hid":
            _create_hid_function(log)
        elif func == "ecm":
            _create_ecm_function(log)
        elif func == "rndis":
            _create_rndis_function(log)

    # RNDIS OS descriptors must be configured before symlinking the function.
    if "rndis" in meta["functions"]:
        _configure_rndis_os_desc(log)

    for func in meta["functions"]:
        _link_function({"hid": "hid.usb0", "ecm": "ecm.usb0", "rndis": "rndis.usb0"}[func])

    if "rndis" in meta["functions"]:
        _link_os_desc()

    # Settling delay before binding the UDC (avoids intermittent enumeration failures).
    time.sleep(2.0)
    _bind_udc(log)
    time.sleep(0.4)

    # Network-enabled profiles must bring their interface up immediately: Linux
    # hosts only start (and keep) DHCP if carrier does not drop shortly after.
    if {"ecm", "rndis"} & set(meta["functions"]):
        _bring_up_network_interfaces(log)

    log(f"[+] Gadget '{key}' active on {os.path.basename(udc_controllers()[0])}.")
    return True


def teardown(log=None) -> bool:
    """
    Unbinds the gadget from the UDC and removes its configfs tree.

    Verified mechanics on kernel 6.18 / Pi Zero 2 W:
      - Default kernel groups (functions, configs, strings, os_desc, webusb)
        CANNOT be removed individually (EPERM); they vanish when removing the
        gadget's root directory.
      - A function cannot be rmdir'd while symlinked in a config (EBUSY):
        symlinks must be unlinked first.
    """
    log = _logger(log)
    if not os.path.isdir(GADGET_DIR):
        return True

    # 1. Unbind from UDC so the kernel releases functions.
    udc = os.path.join(GADGET_DIR, "UDC")
    if os.path.exists(udc):
        try:
            _write_str(udc, "")
        except OSError:
            pass
    time.sleep(0.5)

    # 2. Remove symlinks: functions -> config, config -> os_desc.
    for link in glob.glob(os.path.join(GADGET_DIR, "configs", "*", "*")):
        if os.path.islink(link):
            try:
                os.unlink(link)
            except OSError:
                pass
    for link in glob.glob(os.path.join(GADGET_DIR, "os_desc", "*")):
        if os.path.islink(link):
            try:
                os.unlink(link)
            except OSError:
                pass
    os_desc = os.path.join(GADGET_DIR, "os_desc")
    if os.path.islink(os_desc):
        # Legacy kernel layout: os_desc itself was a symlink to the config.
        try:
            os.unlink(os_desc)
        except OSError:
            pass

    # 3. Configurations (their default 'strings' group disappears with rmdir).
    for config in glob.glob(os.path.join(GADGET_DIR, "configs", "*")):
        if not os.path.isdir(config):
            continue
        for sub in glob.glob(os.path.join(config, "strings", "*")):
            _rmdir(sub)
        _rmdir(config)

    # 4. Functions, now unreferenced by any configuration.
    for func in glob.glob(os.path.join(GADGET_DIR, "functions", "*")):
        _rmdir(func)

    # 5. Gadget strings.
    for sub in glob.glob(os.path.join(GADGET_DIR, "strings", "*")):
        _rmdir(sub)

    # 6. Root directory: automatically removes default kernel groups.
    _rmdir(GADGET_DIR, retries=10, delay=0.5)
    if os.path.isdir(GADGET_DIR):
        log("[!] Could not completely remove the previous gadget.")
        return False
    return True


def apply(profile: str, log=None) -> bool:
    """
    Live hot-swap: tears down the active gadget and builds the requested profile.
    No reboot required while the OTG port is in peripheral mode.
    """
    log = _logger(log)
    key = normalize_profile(profile)
    if key not in PROFILES:
        log(f"[!] Unknown profile: {profile}")
        return False
    if not is_peripheral_mode():
        log("[!] The OTG port is not in peripheral mode (host mode?). A reboot is required.")
        return False

    try:
        teardown(log)
        return build(key, log)
    except Exception as exc:
        log(f"[!] Error applying profile '{key}': {exc}")
        try:
            teardown(log)
        except Exception:
            pass
        return False


# -------------------------------------------------------------
# HOST / PERIPHERAL MODE AND BOOT SERVICE
# -------------------------------------------------------------
def _config_txt_path() -> str:
    for candidate in ("/boot/firmware/config.txt", "/boot/config.txt"):
        if os.path.exists(candidate):
            return candidate
    return "/boot/firmware/config.txt"


def set_dr_mode(mode: str, log=None) -> bool:
    """
    Sets dr_mode (host|peripheral) in config.txt. Takes effect after reboot.
    Creates a one-time backup of the original file.
    """
    log = _logger(log)
    mode = str(mode).strip().lower()
    if mode not in ("host", "peripheral"):
        log(f"[!] Invalid dr_mode: {mode}")
        return False

    cfg = _config_txt_path()
    try:
        with open(cfg, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as exc:
        log(f"[!] Could not read {cfg}: {exc}")
        return False

    backup = cfg + ".dragonfly.bak"
    if not os.path.exists(backup):
        try:
            with open(backup, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except OSError:
            pass

    filtered = [line for line in lines if not line.strip().startswith("dtoverlay=dwc2")]
    while filtered and not filtered[-1].strip():
        filtered.pop()

    # Ensure dtoverlay=dwc2 never lands inside a conditional section (e.g. [cm5]/[pi5]).
    last_section = ""
    for line in filtered:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            last_section = stripped

    if filtered:
        filtered.append("")
    if last_section and last_section != "[all]":
        filtered.append("[all]")
    filtered.append(f"dtoverlay=dwc2,dr_mode={mode}")

    try:
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("\n".join(filtered) + "\n")
    except OSError as exc:
        log(f"[!] Could not write {cfg}: {exc}")
        return False

    log(f"[+] config.txt updated: dtoverlay=dwc2,dr_mode={mode} (effective after reboot).")
    return True


def _write_if_changed(path: str, content: str, mode=None) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as f:
            if f.read() == content:
                return False
    except OSError:
        pass

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    if mode is not None:
        os.chmod(path, mode)
    return True


def install_boot_assets(log=None) -> dict:
    """
    Generates/updates the boot script and systemd unit that rebuild the
    persisted profile at startup. Idempotent: writes only when changed.
    """
    log = _logger(log)
    script = (
        "#!/bin/bash\n"
        "# DragonFly System - Build USB gadget on boot (auto-generated)\n"
        "set -u\n"
        f'cd "{PROJECT_ROOT}" || exit 1\n'
        "exec /usr/bin/python3 -m dragonfly.core.usb_gadget boot\n"
    )
    unit = (
        "[Unit]\n"
        "Description=DragonFly USB Gadget (persisted profile)\n"
        "After=systemd-modules-load.service\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        "ExecStart=/bin/bash " + BOOT_SCRIPT + "\n"
        "RemainAfterExit=yes\n"
        "\n"
        "[Install]\n"
        "WantedBy=sysinit.target\n"
    )

    changes = {
        "script": _write_if_changed(BOOT_SCRIPT, script, mode=0o755),
        "unit": _write_if_changed(SERVICE_PATH, unit, mode=0o644),
    }
    if changes["unit"]:
        safe_run(["systemctl", "daemon-reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if any(changes.values()):
        log("[+] Gadget boot assets installed/updated (/usr/local/bin/usb_gadget.sh + usb_gadget.service).")
    return changes


def enable_service(log=None) -> bool:
    _logger(log)("[*] Enabling gadget rebuild on boot...")
    proc = safe_run(["systemctl", "enable", SERVICE_NAME], capture_output=True, text=True)
    return proc.returncode == 0


def disable_service(log=None) -> bool:
    _logger(log)("[*] Disabling gadget rebuild on boot...")
    proc = safe_run(["systemctl", "disable", SERVICE_NAME], capture_output=True, text=True)
    return proc.returncode == 0


# -------------------------------------------------------------
# BOOT (systemd oneshot)
# -------------------------------------------------------------
def boot(log=None) -> bool:
    """
    Entry point for the systemd service: waits for configfs and UDC readiness
    and builds the persisted profile.
    """
    log = _logger(log)
    for _ in range(30):
        if configfs_available() and udc_controllers():
            break
        time.sleep(1.0)
    else:
        log("[!] configfs/UDC unavailable: OTG port is in host mode. Nothing to build.")
        return False

    key = load_persisted_profile()
    log(f"[*] Boot: rebuilding persisted USB profile '{key}'...")
    try:
        # Defensive cleanup: leftovers may remain from a hot service restart or
        # an interrupted previous boot.
        teardown(log)
        return build(key, log)
    except Exception as exc:
        log(f"[!] Failed to build boot gadget: {exc}")
        return False


# -------------------------------------------------------------
# CLI
# -------------------------------------------------------------
def _print_status():
    st = status()
    print("=== DragonFly USB Gadget ===")
    print(f"  configfs available  : {st['configfs']}")
    print(f"  peripheral mode     : {st['peripheral']}  (UDC: {', '.join(st['udc']) or 'none'})")
    print(f"  active profile      : {st['profile'] or 'none'}")
    print(f"  persisted profile   : {st['persisted']}")
    print(f"  /dev/hidg0          : {st['hidg']}")
    print(f"  network interfaces  : {', '.join(st['net_ifaces']) or 'none'}")
    print(f"  service enabled     : {st['service_enabled']}")
    print(f"  boot script         : {st['boot_script']}")


def _main(argv):
    cmd = argv[0] if argv else "status"

    if cmd == "status":
        _print_status()
        return 0
    if cmd == "list":
        for key in PROFILE_ORDER:
            print(f"  {key:10s} - {PROFILE_LABELS.get(key, key)}")
        return 0
    if cmd == "apply":
        if len(argv) < 2:
            print("Usage: apply <profile>")
            return 2
        return 0 if apply(argv[1], log=print) else 1
    if cmd == "teardown":
        return 0 if teardown(log=print) else 1
    if cmd == "dr-mode":
        if len(argv) < 2:
            print("Usage: dr-mode host|peripheral")
            return 2
        return 0 if set_dr_mode(argv[1], log=print) else 1
    if cmd == "enable":
        return 0 if enable_service(log=print) else 1
    if cmd == "disable":
        return 0 if disable_service(log=print) else 1
    if cmd == "persist":
        if len(argv) < 2:
            print("Usage: persist <profile>")
            return 2
        return 0 if persist_profile(argv[1], log=print) else 1
    if cmd == "install-assets":
        install_boot_assets(log=print)
        return 0
    if cmd == "boot":
        return 0 if boot(log=print) else 1

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
