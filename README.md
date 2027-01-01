<div align="center">

<img src="images/logo.png" alt="logo" width="800" height="auto" />

<h1>DragonFly System</h1>

**Red Team Toolbox** — Wireless Auditing, HID Attack & Network Offensive

<br/>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Bash](https://img.shields.io/badge/Bash-4EAA25?style=for-the-badge&logo=gnubash&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black)
![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-A22846?style=for-the-badge&logo=Raspberry%20Pi&logoColor=white)
![Espressif](https://img.shields.io/badge/ESP32-E7352C?style=for-the-badge&logo=espressif&logoColor=white)


<br/>


<h4>
  <a href="https://github.com/whoamijason/DragonFly/">[-]  View Demo</a>
  &nbsp;|&nbsp;
  <a href="https://github.com/whoamijason/DragonFly">[-]  Documentation</a>
  &nbsp;|&nbsp;
  <a href="https://github.com/whoamijason/DragonFly/issues/new">[-]  Report Bug</a>
  &nbsp;|&nbsp;
  <a href="https://github.com/whoamijason/DragonFly/issues/new">[-]  Request Feature</a>
</h4>

</div>

<br/>

DragonFly is a modular auditing and penetration testing suite designed for Red Team operations in controlled environments. It provides a unified interface for running reconnaissance techniques, wireless attacks, HID keystroke injection, and RF/Bluetooth signal manipulation, with native support for portable SBC-based hardware as well as conventional workstations.

The system architecture cleanly separates attack logic from the presentation layer, enabling scalable deployments ranging from a Raspberry Pi Zero with a touchscreen to a full Kali Linux desktop environment.


<div align="center">
  
## Raspberry Pi Edition (`raspi.py`)

</div>

### Technical Description

This variant is optimized for resource-constrained hardware with low-resolution touch interfaces (320x240 pixels). It implements a hierarchical menu navigation system with real-time visual feedback, explicit garbage-collected memory management, and asynchronous command execution to keep the interface responsive.

The Home menu provides one-tap access to **Recon**, **MAC Changer**, **WiFi Audit**, **NRF24 Jammer**, **Rubber Ducky**, **PoisonTap**, **OS Utilities**, and **Self-Destruct**.

### Hardware and Operating System

The recommended runtime environment is as follows:





| Component | Specification |
|---|---|
| Board | Raspberry Pi Zero 2 WH |
| Power | PiSugar 3 battery (or compatible) |
| Display | 2.4" resistive/capacitive touchscreen (320x240) |
| Operating System | Raspberry Pi OS 32-bit Lite (headless, no desktop environment) |




> The following links are sample references to guide hardware sourcing. Prices and availability may vary.
>
> - Raspberry Pi Zero 2 WH: [https://a.co/d/0gV3rUaV](https://a.co/d/0gV3rUaV)
> - PiSugar 3 Battery: [https://a.co/d/0bZ2SinO](https://a.co/d/0bZ2SinO)
> - 2.4" Touchscreen Display: [https://es.aliexpress.com/i/1005005770033042.html?gatewayAdapt=glo2esp](https://es.aliexpress.com/i/1005005770033042.html?gatewayAdapt=glo2esp)

---


<div align="center">

<img src="images/raspi-zero.png" alt="raspi-zero" width="800" height="auto" />

</div>

---

### Tool Breakdown

#### 1. Reconnaissance / Recon (Nmap)

Network scanning module powered by `nmap`. The operator enters a target IP using a popup touch numeric keypad and can optionally enable CIDR range mode (`/8`, `/16`, `/24`, `/32`). The available scan profiles cover the most common reconnaissance workflows in a penetration test:



| Option | Description |
|---|---|
| Host discovery | Active host detection (`-sn`) |
| Common ports | Top 1000 TCP ports (`-sS -T3 --top-ports 1000`) |
| Full TCP | Complete scan of all 65,535 TCP ports |
| Services/versions | Service version detection (`-sV`) |
| OS detection | Operating system fingerprinting (`-O`) |
| Common UDP | Top 100 UDP ports |
| NSE vulnerabilities | Nmap `vuln` and `exploit` scripts |
| Full aggressive | Combined aggressive scan (`-A -p-`) |
| Firewall/IDS | ACK scan firewall filtering rules probe |
| Service scripts | HTTP, SMB, FTP, and SSH enumeration |
| SSL/TLS | Cipher suite and certificate audit |
| Traceroute | Route mapping to the target |
| Automated | Full pipeline: discovery, ports, and services in sequence |



Each scan automatically creates a timestamped session folder inside `Results_Nmap/Audit-YYYY-MM-DD-HH-MM-SS/` and saves the output into numbered `.txt` files. The "View Saved Results" button lets you browse and read these files directly from the touch interface.

#### 2. MAC Changer

Changes the MAC address of any network interface detected on the system. Available operations:

- **Show Status**: displays the current MAC address and the original factory MAC.
- **Random MAC**: generates and applies a completely random address.
- **Reset Original**: restores the adapter's factory MAC address.
- **Same Vendor**: randomizes only the device-specific portion while preserving the manufacturer OUI.
- **Custom MAC**: lets the operator enter a custom MAC address via the on-screen keyboard.

Each operation brings the interface down, applies the change using `macchanger`, and brings it back up automatically.

#### 3. WiFi Audit

Core wireless auditing module combining passive reconnaissance and active offensive workflows:

- **Passive WiFi Recon (WiFi Audit 2.0 v1)**: single-band or dual-band passive scan using one or two interfaces. Records SSID, BSSID, channel, band, signal in dBm and percentage, security/cipher/authentication, beacons, data/IVs, clients observed per network, AP manufacturer via OUI, and a heuristic honeypot score with reasons. It injects zero traffic and does not identify the real ISP (which is only possible with an authorized connection). Reports are saved in `Results_Audit/Audit-YYYY-MM-DD-HH-MM-SS/` as `networks.json`, `networks.csv`, and `report.txt`, and can be inspected from "Browse WiFi Audits". Dual-band scanning requires two radios on separate `phy` devices (e.g., onboard 2.4 GHz Wi-Fi + 5 GHz USB adapter).
- **Enable Monitor Mode**: switches the selected interface into monitor mode using `airmon-ng`, terminating conflicting processes first.
- **Handshake Capture**: scans available networks for 15 seconds, lets you select the target AP and a client (or broadcast), and launches `airodump-ng` for capture alongside `aireplay-ng -0` to force reauthentication. Captured `.cap` files are stored in `Results_Handshake/Audit-YYYY-MM-DD-HH-MM-SS/`.
- **Evil Twin Attack**: complete rogue AP workflow with a captive portal (see dedicated section below).
- **Evil Twin + Internet**: open AP with NAT, real DHCP/DNS, and clients browsing through the Raspberry Pi; supports custom or cloned SSIDs, optional deauth depending on hardware, and optional `.pcap` capture (see dedicated section below).
- **Deauth Attack**: sends deauthentication frames targeting a specific client or broadcast against a target BSSID.
- **Browse Handshakes / Browse Evil Twin / Browse Clients / Browse WiFi Audits**: built-in file browser for reviewing captures, credentials, client lists, and reconnaissance reports from previous sessions.

#### 4. NRF24 Jammer Gadget

Control interface for the external Blue-Fly (ESP32) hardware. The application automatically detects the serial port (`/dev/ttyACM*`, `/dev/ttyUSB*`) and synchronizes with the firmware by waiting for the `Gadget ready` message (also compatible with legacy `Gadget listo`). If the device is disconnected mid-session, the module handles automatic reconnection without blocking the GUI. Available controls: start Sweep Jam, stop jamming, and query active module status.

#### 5. Rubber Ducky

Executes keystroke injection scripts through the configured USB HID device (`/dev/hidg0`). The module automatically lists all `.txt` files inside the `payloads/` folder and executes them with a single tap. Before running any payload, it waits 2 seconds so the operator can focus the target window on the host machine.

#### 6. PoisonTap (USB Network Poisoning)

Module designed to intercept traffic by emulating a USB Ethernet adapter (PoisonTap-style attack). Before using it, the Raspberry Pi must be switched to the appropriate USB network mode from **OS Utilities** (RNDIS for Windows targets or CDC ECM for Mac/Linux).

The interface manages the full lifecycle of the underlying attack (executed via `poison_logic.py`):
- **Start Poison Attack**: Rebuilds the active USB network profile (ECM/RNDIS) to clear the `dwc2` controller endpoints, brings `usb0` up immediately, and launches DHCP + Responder. Do not manually bring `usb0` down/up: on Linux targets that cycle stalls the OUT endpoint (`NETDEV WATCHDOG`). If the active profile does not include networking, the attack is rejected with a warning prompting the operator to pick a Poison profile.
- **Stop Attack**: Safely terminates interception processes, cleans up network rules, restores previously stopped system services, and saves the session.
- **Browse Saved Logs**: Opens the built-in file browser pointing to `Results_Poison/`, letting you inspect timestamped session folders and read captured logs directly on the touchscreen.

#### 7. OS Utilities

Operational support toolkit extended to natively manage hardware profiles and network connections:

- **Switch USB Profile (Composite Gadget)**: Reconfigures the Pi Zero's OTG port. Gadget profiles are built and **hot-swapped live without rebooting**, and can combine multiple functions:
  - **Host Mode**: Connects external Wi-Fi adapters or USB peripherals (the only mode requiring a reboot).
  - **Rubber Ducky (HID)**: Emulates a USB keyboard.
  - **Poison Windows (RNDIS)** / **Poison Mac/Linux (CDC ECM)**: Emulates a USB network adapter.
  - **Ducky + Poison (HID+RNDIS / HID+ECM)**: Simultaneous keyboard and network adapter in a single composite gadget.
  The active profile is persisted and automatically rebuilt on every boot via `usb_gadget.service`.
- **Wi-Fi Network Manager**: Network scanning, touch-based connection (with a popup alphanumeric keyboard), and saved network management via `nmcli`.
- **Bluetooth Manager**: Scanning, pairing, and connecting to Bluetooth devices directly from the GUI using `bluetoothctl`.
- **System**: Storage, RAM, CPU usage, active connections monitoring, system updates (APT), and power controls (Reboot / Power Off).



---

### File and Session Management

DragonFly creates and maintains output root directories in the project directory:


| Directory | Contents |
|---|---|
| `Results_Nmap/` | Session folders containing Nmap `.txt` scan outputs |
| `Results_Handshake/` | WPA/WPA2 handshake `.cap` captures |
| `Results_Audit/` | Passive WiFi reconnaissance JSON/CSV/TXT reports (`networks.json`, `networks.csv`, `report.txt`) |
| `Results_EvilTwin/` | Captive portal `credentials.log` captures and `EvilTwin-NAT-{timestamp}/` NAT sessions |
| `Results_Poison/` | USB network poisoning (PoisonTap / Responder) session logs |
| `Results_Clients/` | Connected client enumeration results |
| `Results_BLE/` | Bluetooth / BLE audit outputs |
| `Results_RF/` | Sub-1 GHz RF signal captures |


Each standard session creates its own subfolder named `Audit-YYYY-MM-DD-HH-MM-SS` (and `EvilTwin-NAT-{timestamp}/` for Evil Twin + Internet sessions), ensuring repeated runs never overwrite previous evidence.

---

### Evil Twin and Captive Portals

The Evil Twin attack workflow runs in four coordinated phases:

1. **AP interface selection**: the operator selects the wireless interface that will broadcast the rogue AP.
2. **Target network selection**: the tool scans and lists nearby networks. Selecting one clones its SSID and channel.
3. **Captive portal selection**: the script reads the `evil_portals/` folder and lists every subdirectory containing an `index.html` file. Each subdirectory is a standalone portal.
4. **Deauthentication mode**: the operator chooses between broadcast deauth (disconnects all clients simultaneously) or targeted deauth (scans associated clients and selects one or more).

During the attack, DragonFly starts `hostapd` for the rogue AP, `dnsmasq` as a DHCP/DNS server resolving all domains to the AP IP, and an embedded Python web server on port 80 serving the selected portal. Any HTTP request that does not match a local file is redirected to `index.html`, completing the captive portal trap. Credentials submitted through GET or POST forms are logged in real time to `Results_EvilTwin/Audit-YYYY-MM-DD-HH-MM-SS/credentials.log`.

#### Structure of `evil_portals/`


```
evil_portals/
└── portal_name/
    ├── index.html          # Main portal page (required)
    ├── success.html        # Post-credential redirect page (optional)
    ├── assets/             # Static resources: CSS, JS, images (optional)
    └── capture.php         # Optional backend alternative for credential processing
```


The repository includes generic portals in English as well as regional ISP portals tailored for major providers in El Salvador (intentionally kept in Spanish for regional realism).

#### Included Captive Portals

**Regional ISP portals (El Salvador — Spanish):**

| Portal | Provider / Profile | Admin IP | Primary Fields |
|---|---|---|---|
| `cablesat/` | CableSat | `192.168.100.1` | `wifi_password` |
| `claro/` | Claro Hogar | `192.168.100.1` | `wifi_password` |
| `digicel/` | Digicel Home | `192.168.0.1` | `wifi_password` |
| `movistar/` | Movistar Fibra | `192.168.1.1` | `wifi_password` |
| `tigo/` | Tigo Smart WiFi | `192.168.1.1` | `wifi_password` |

**Generic portals (English):**

| Portal | Profile | Admin IP | Primary Fields |
|---|---|---|---|
| `generic_router/` | Generic router / gateway | `192.168.0.1` | `username`, `password` |
| `verification/` | WiFi security verification | — | `password` |
| `firmware/` | Router firmware update prompt | — | `wifi_password` |

The ISP portals and `generic_router/` also submit hidden fields (`isp`, `router_ip`, `router_model`, and `portal`) so `credentials.log` preserves provider and emulated device context. To add a functional custom portal, follow these requirements:

- Create a subdirectory inside `evil_portals/` with any name containing no spaces.
- The directory must contain an `index.html` file at its root. Without it, the portal will not appear in the UI.
- The capture form must submit data via `method="GET"` or `method="POST"` with `action="/"` or no action attribute. The capture server records both methods.
- Static assets (CSS, images, JS) must use relative paths. The server copies the portal directory contents to `/tmp/` before serving them.
- The portal must be fully self-contained: do not rely on external resources (CDNs, APIs) because victim devices have no internet access during the attack.

---

### Evil Twin + Internet (NAT)

In addition to captive portals, the Raspberry Pi view includes **Evil Twin + Internet**. In this mode, the rogue AP does not redirect clients to a portal: clients receive real DHCP and DNS leases, and their IPv4 traffic is routed to the Internet via NAT through the Raspberry Pi's upstream interface.

Workflow:

1. Radios capable of AP mode and interfaces with Internet access (`wlan0`, `wlan1`, `eth0`, etc.) are automatically detected.
2. The operator selects the AP radio first and then the upstream interface. Roles can be swapped freely between radios; nothing is hardcoded.
3. The operator chooses the deauth mode: no deauth, single, or dual.
4. The SSID can be typed on the virtual keyboard or cloned from a scanned network.
5. Band and channel are selected if the AP radio supports 5 GHz.
6. AP traffic can optionally be captured to `traffic.pcap` (requires `tcpdump`).

If the interface carrying the active SSH session is selected as the AP, the application warns you before continuing; remote SSH access over that interface will drop while the AP is running.

The session is stored in `Results_EvilTwin/EvilTwin-NAT-{timestamp}/` with `session.json`, `README.txt`, `hostapd`/`dnsmasq` logs, and—if enabled—`traffic.pcap`. The AP is open and clients browse through the Pi; HTTPS remains encrypted and is not decrypted.

**Hardware limitation:** the reference USB adapter can operate in either AP or monitor mode, but not both simultaneously. Likewise, the onboard radio cannot broadcast a true AP on a secondary `vif` while maintaining a STA connection. Consequently, when using WiFi as upstream, only **no deauth** mode is available. Enabling single deauth requires a third radio (for example, Ethernet/USB upstream, AP on `wlan0`, and monitor on `wlan1`); dual deauth requires two independent monitor radios. The UI automatically disables modes unsupported by the current hardware.

---

### Rubber Ducky — Payloads and Syntax

Injection scripts are stored as `.txt` files inside the `payloads/` folder. The `ducky_logic.py` module reads them line by line and translates each instruction into 8-byte HID reports written directly to `/dev/hidg0`.

#### Supported Basic Syntax


| Command | Argument | Description |
|---|---|---|
| `STRING` | text | Types the string character by character |
| `DELAY` | milliseconds | Pauses execution for the specified duration |
| `ENTER` | — | Enter key |
| `GUI` | key | Windows/Super key + additional key |
| `ALT` | key | Alt + additional key |
| `CTRL` | key | Control + additional key |
| `SHIFT` | key | Shift + additional key |
| `TAB` | — | Tab key |
| `ESC` | — | Escape key |
| `UP / DOWN / LEFT / RIGHT` | — | Arrow keys |
| `SPACE` | — | Spacebar |
| `BACKSPACE` | — | Backspace key |
| `DELETE` | — | Delete key |
| `REM` | comment | Ignored line (comment) |


Uppercase characters are automatically handled as `Shift + lowercase`. Special characters requiring Shift on a US keyboard layout (`:` `?` `_` `+` `"` `>` `<` `|` `{` `}` `~`) are properly mapped. Two-key combinations are written on a single line separated by spaces (`GUI r`, `CTRL ALT t`).

**Example payload:**

```
REM Open terminal on Windows
DELAY 500
GUI r
DELAY 400
STRING cmd
ENTER
DELAY 800
STRING whoami
ENTER
```

---
### USB Interface Switching: Composite Gadget (Host, HID, and Network)

The Pi Zero 2 W has a single USB OTG port. DragonFly uses the Linux kernel's `libcomposite` framework and `configfs` subsystem to dynamically rewrite USB descriptors, allowing the board to assume different device identities on the target machine.

The `dragonfly/core/usb_gadget.py` engine builds, tears down, and **hot-swaps gadget functions live without rebooting** as long as the port is in peripheral mode. Each switch takes a few seconds and appears to the host as a USB disconnect/reconnect. The only change requiring a reboot is switching between **host** and **peripheral** mode, because `dr_mode` is set in `/boot/firmware/config.txt` at boot time.

Profiles available from the **OS Utilities** menu (gadget profiles apply immediately):

- **Host Mode (`dr_mode=host`)**: The Pi acts as a USB host controller, enabling external wireless adapters or USB hubs. Requires a reboot.
- **Rubber Ducky (HID)**: Emulates a generic USB keyboard (`idVendor=0x1d6b`, `idProduct=0x0104`). Exposes `/dev/hidg0` for Rubber Ducky keystroke injection.
- **Poison Windows (RNDIS)**: Emulates a network adapter compatible with Microsoft's Remote NDIS protocol (`idVendor=0x0525`, `idProduct=0xa4a2`), including Microsoft OS descriptors for automatic Windows driver binding.
- **Poison Mac/Linux (CDC ECM)**: Emulates a standard CDC ECM network adapter (`idVendor=0x0525`, `idProduct=0xa4a1`). A **random MAC address** (`host_addr`) is assigned on every initialization—an essential countermeasure preventing strict network managers (such as NetworkManager on modern Linux distributions) from blocking or ignoring the interface across repeated connections.
- **Ducky + Poison Windows (HID+RNDIS)** / **Ducky + Poison Linux (HID+ECM)**: Simultaneous keyboard and network adapter within a single composite gadget (enabling remote control and exfiltration workflows).

*Technical note: the selected profile is persisted in `/etc/dragonfly/gadget_profile` and automatically rebuilt at boot via `/usr/local/bin/usb_gadget.sh` and the oneshot `usb_gadget.service` unit. Manual administration is also available via CLI:*

```bash
sudo python3 -m dragonfly.core.usb_gadget status
sudo python3 -m dragonfly.core.usb_gadget apply hid_rndis
```

---

<div align="center">
  
## Desktop Edition — `desktop.py`

</div>

### Technical Description

The desktop edition is designed for conventional desktop environments, workstations, and higher-performance boards. Unlike the Raspberry Pi edition, this variant is cross-platform across the Linux ecosystem and supports **Kali Linux, Parrot OS, Debian, Ubuntu, Arch Linux, Manjaro, and Fedora**. This broad compatibility is handled by the unified auto-installer script (`installers/install_desktop.sh`), which automatically detects the host OS and deploys all matching dependencies (detailed below).

The GUI is built with `customtkinter`, providing modern widgets, rounded styling, and a refined *Dark Mode* aesthetic. The window launches fullscreen with the *topmost* attribute enabled, featuring a fixed left navigation *sidebar* (**Home**, **Reconnaissance**, **MAC Changer**, **WiFi Audit**, **WPA Cracking**, **NRF24 Jammer**, **OS Utilities**) and a scrollable main content panel on the right.

This edition intentionally omits physical and proximity attack vectors (**Rubber Ducky**, **PoisonTap**, Bluetooth gadget profiles) that rely on the Raspberry Pi Zero's dedicated USB OTG controller, focusing instead on leveraging local workstation hardware for wireless auditing and offline brute-force cracking.

### Differences Compared to the Raspberry Pi Edition

| Feature | Raspi Edition (`raspi.py`) | Desktop Edition (`desktop.py`) |
|---|---|---|
| GUI Framework | Native `tkinter` (Touch-optimized) | `customtkinter` (Modern, Dark Mode) |
| Layout | Stacked menus in a single panel | Fixed sidebar + main content panel |
| Rubber Ducky / PoisonTap | Natively supported (OTG hardware) | **Unavailable** (standard hardware without OTG) |
| WPA Cracking (Brute Force) | **Unavailable** (CPU constraints) | **Supported** (`aircrack-ng` + wordlist browser) |
| NRF24 Jammer (Blue-Fly) | Via USB serial | Via USB serial |
| USB Profile Switching | Available (Host, Gadget, RNDIS, ECM) | Not applicable |

---

### Exclusive Modules and Modifications

#### 1. WPA Cracking (Dictionary Attack)
Taking advantage of workstation CPU performance, the desktop edition includes a dedicated module for cracking previously captured handshakes:
- **Capture Browser**: Select a session folder inside `Results_Handshake/` and pick the target `.cap` file.
- **Wordlist Browser**: Opens a native file dialog (`filedialog`) to select custom `.txt` wordlists, defaulting to `/usr/share/wordlists/rockyou.txt`.
- **Controlled Execution**: Runs `aircrack-ng` in a background thread, streaming real-time cracking output to the console with safe start/stop controls that keep the UI responsive.

#### 2. Adapted NRF24 Jammer
Full control of the external Blue-Fly (ESP32) hardware gadget is retained. The interface is redesigned with `customtkinter` components featuring live status indicators (green when connected, red when disconnected) and quick-action buttons to start or stop the 2.4 GHz RF sweep.

#### 3. Streamlined OS Utilities
The utilities module removes Pi Zero-specific hardware tools and focuses strictly on:
- **Wireless Management**: Scanning and connecting to Wi-Fi networks via `nmcli`, prompting for credentials using native dialogs (`CTkInputDialog`).
- **Resource Monitoring**: Quick-access buttons for disk usage (`df -h`), RAM (`free -h`), top CPU processes, and active network connections (`ss -tulnp`).
- **Power Control**: Direct commands to reboot or power off the machine.

---

<div align="center">

## Installation

</div>

DragonFly ships with **two standalone installers** located in `installers/`, one for each edition of the suite. They are kept separate because the target environments differ fundamentally: the Raspberry Pi edition deploys onto a headless OS (Raspberry Pi OS Lite) and constructs a kiosk GUI from scratch, whereas the desktop edition must work across multiple Linux distributions and register a global system executable.

Both scripts share the same project-root resolution logic: because they live in `installers/`, they automatically resolve the parent directory via `$(dirname "$0")/..`, so **you do not need to move or copy them** before running.

### Clone the Repository

```bash
git clone https://github.com/whoamijason/DragonFly.git
cd DragonFly
```

From here, follow the installation guide matching your target hardware.

---

<div align="center">

## Installation — `installers/install_raspi.sh`
### Raspberry Pi OS Lite Edition (Headless)

</div>

### Overview

This installer automates the complete deployment of `raspi.py` on **Raspberry Pi OS 32-bit Lite**, an image with no preinstalled desktop environment. Unlike earlier versions (which relied on LXDE and `lxterminal`), the current architecture builds its own minimal graphical environment using **X11 + Openbox** that boots straight into kiosk mode—no taskbar, no file manager, and no extra desktop daemons competing for Pi Zero 2 W resources.

Kiosk mode activates automatically on boot: the Pi performs console autologin on `tty1` and executes `startx`, which launches `openbox` in the background and runs `raspi.py` as the primary X session process. If the app exits, the X session ends cleanly with it.

Run the script with root privileges. It automatically detects the real user (even under `sudo`) via `$SUDO_USER` so all user-space configuration files (`.xinitrc`, `.profile`) are written to the proper home directory with correct ownership.

```bash
sudo ./installers/install_raspi.sh
```

---

### Installer Menu Options (`install_raspi.sh`)

| Option | Description |
|---|---|
| **1) Full Installation (All-in-One OS Lite)** | Runs all five phases in sequence (dependencies, USB gadget, SHCHV 2.4" SPI TFT & touch, kiosk, Responder). Recommended for a clean deployment from scratch. |
| **2) Install Dependencies Only (APT + X11)** | Installs only APT packages (base system, X11 graphics stack, `xinput`/`xinput-calibrator`, networking, and auditing tools). |
| **3) Configure USB Gadget Only** | Creates and registers `/usr/local/bin/usb_gadget.sh` and `usb_gadget.service` for persistent USB gadget profiles. |
| **4) Configure SHCHV 2.4" SPI TFT Display & Touch Only** | Enables SPI and configures stock Raspberry Pi OS `fbtft` (ILI9340/ILI9341) + `ads7846` (XPT2046) overlays in `/boot/firmware/config.txt`, X11 `evdev` touch calibration, `99-fbdev.conf`, and `df-tft-recover.service`. |
| **5) Configure Kiosk Environment & Sudoers Only** | Generates `.xinitrc`, configures TFT framebuffer recovery when a TFT overlay is active, enables console autologin, and adds the `sudoers` rules. |
| **6) Install and Configure Responder** | Clones or updates Responder in `/opt/Responder` and generates its SSL certificates. |
| **7) Calibrate Touchscreen (xinput-calibrator)** | Launches interactive 4-point touch calibration on the 2.4" TFT and persists the updated `evdev` calibration to `/etc/X11/xorg.conf.d/99-dragonfly-touch.conf`. |
| **8) Remove Full Installation (Uninstall)** | Selectively reverses all installer changes (including the managed TFT block in `config.txt` and touch config) without removing system APT packages. |
| **9) Exit** | Exits without making any changes. |

---

### Recommended Workflow: Raspberry Pi OS Lite Edition

Deploying onto a Pi Zero 2 W involves **five phases**. Running option `1` (All-in-One) executes them in order, or you can invoke individual phases modularly.

---

#### Phase 1 — System Dependencies (Option 2)

Updates APT repositories and installs all required packages so `raspi.py` operates with full functionality, including the complete X11 graphics stack built from scratch:

**Application and auditing packages:**
```
python3  python3-tk  python3-serial  python3-pil  python3-pil.imagetk
python3-netifaces  python3-aioquic
nmap  macchanger  aircrack-ng  iw  ieee-data  hostapd  dnsmasq  iptables  tcpdump
network-manager  bluez  rfkill
git  openssl
```

**X11 graphics stack and drivers:**
```
xserver-xorg  xinit  x11-xserver-utils
xserver-xorg-input-libinput  xserver-xorg-input-evdev
xinput  xinput-calibrator
openbox
xfonts-base  xfonts-75dpi
xserver-xorg-video-fbdev
```

> **Note on `python3-aioquic` and `python3-netifaces`:** these libraries are installed directly via APT (rather than `pip`) to ensure compatibility with 32-bit ARMv7 on OS Lite, where compiling C extensions from PyPI can fail without build toolchains.

> **Note on `lxterminal`:** the legacy `lxterminal` dependency has been removed. The kiosk setup no longer requires a terminal emulator because `raspi.py` runs directly as an X11 process managed by Openbox.

---

#### Phase 2 — Composite USB Gadget (Option 3)

Generates `/usr/local/bin/usb_gadget.sh` and installs the `usb_gadget.service` systemd unit, persisting the default profile (`hid`) in `/etc/dragonfly/gadget_profile`. At boot—and whenever the operator switches profiles live from **OS Utilities**—the `dragonfly.core.usb_gadget` engine performs the following steps:

1. **Clean up previous gadget:** if an existing gadget is present in `/sys/kernel/config/usb_gadget/`, unbinds its UDC and removes the directory tree to guarantee a clean state.
2. **Load kernel modules:** loads `libcomposite` and the required function modules (`usb_f_hid`, `usb_f_ecm`, `usb_f_rndis`).
3. **Create USB descriptors:**
   - Default HID profile: `idVendor=0x1d6b` (Linux Foundation), `idProduct=0x0104` (Multifunction Composite Gadget)
   - Distinct PIDs for `ecm`, `rndis`, `hid_ecm`, and `hid_rndis` so Windows does not reuse stale cached drivers after hot-swaps.
4. **Register HID report descriptor:** embeds the standard 45-byte keyboard report descriptor (report length 8) directly into `functions/hid.usb0/report_desc` with no external file dependencies.
5. **Bind and activate:** links the requested functions to configuration `c.1` and writes the active UDC name (detected from `/sys/class/udc`) into the `UDC` file to activate the gadget.

---

#### Phase 3 — SHCHV 2.4" 320x240 SPI TFT Display & Touch (Option 4)

Automatically configures the SHCHV 2.4" resistive touchscreen (ILI9341 display + XPT2046 touch controller on SPI0) using **stock Raspberry Pi OS Device Tree overlays**—no external `LCD-show` repository or third-party `.dtbo` blobs required:

1. **Boot config management (`/boot/firmware/config.txt` or legacy `/boot/config.txt`):**
   - Creates a one-time backup (`config.txt.dragonfly-tft.bak`).
   - Idempotently writes a delimited block under `[all]` with explicit `dtoverlay=` scope resets (preserving `dtoverlay=dwc2` managed by `usb_gadget.py`):
     ```ini
     # >>> DragonFly TFT Display (SHCHV 2.4" SPI) >>>
     dtoverlay=
     dtparam=spi=on
     dtoverlay=fbtft,spi0-0,ili9340,bgr
     dtparam=reset_pin=27,dc_pin=22,rotate=270
     dtparam=speed=32000000,fps=30,txbuflen=32768
     dtoverlay=ads7846,cs=1,penirq=17,penirq_pull=2
     dtparam=speed=2000000,xohms=60,pmax=255
     dtoverlay=
     # <<< DragonFly TFT Display <<<
     ```
   - Supports interactive orientation selection: **270° landscape** (default, matching standard Pi Zero 2 W mounting), **90° flipped landscape**, or **skip** (for HDMI or a manually configured display).
2. **X11 resistive touch configuration (`/etc/X11/xorg.conf.d/99-dragonfly-touch.conf`):**
   - Explicitly binds `Driver "evdev"` solely to `MatchProduct "ADS7846 Touchscreen"` (leaving `libinput` untouched for USB keyboards and mice) and writes rotation-matched default calibration values.
   - If a specific unit exhibits touch offset, run option `7` (`Calibrate Touchscreen`) after rebooting. It launches `xinput_calibrator` on the 2.4" screen, persists the measured coordinates into `/etc/X11/xorg.conf.d/99-dragonfly-touch.conf`, and applies them immediately to the active X11 session.
3. **Self-sufficient framebuffer recovery:**
   - Configures `/usr/share/X11/xorg.conf.d/99-fbdev.conf`, `/usr/local/bin/df-tft-recover.sh`, `df-tft-recover.service`, and `/etc/sudoers.d/020_dragonfly_display` so running option `4` standalone is sufficient to bring up the TFT display on reboot.

---

#### Phase 4 — X11 Kiosk Environment and Permissions (Option 5)

Constructs a minimal graphical boot environment from scratch in five sub-steps:

**4.1 — `.xinitrc` file**

Creates `~/.xinitrc` in the real user's home directory. Invoked by `startx`, it defines the entire X session:

```sh
xset -dpms        # Disable monitor power management (DPMS)
xset s off        # Disable screensaver
xset s noblank    # Prevent screen blanking

openbox &         # Start lightweight window manager in the background

# Run raspi.py as the primary X session process
exec sudo /usr/bin/python3 /path/to/project/raspi.py
```

When `raspi.py` terminates (for instance, on shutdown from the GUI), `exec` ensures the X session exits alongside it, returning control to `tty1`.

**4.2 — TFT Framebuffer Configuration (`99-fbdev.conf` & `df-tft-recover.service`)**

When an SPI TFT overlay is configured, creates `/usr/share/X11/xorg.conf.d/99-fbdev.conf` along with `/usr/local/bin/df-tft-recover.sh` and `df-tft-recover.service` so Xorg always binds to the Pi's TFT framebuffer (`/dev/fb0` or `/dev/fb1`, depending on whether HDMI is connected). If TFT setup was skipped for an HDMI-only deployment, `99-fbdev.conf` is omitted so Xorg uses the default HDMI/DRM output:

```
Section "Device"
    Identifier "TFT Screen"
    Driver     "fbdev"
    Option     "fbdev" "/dev/fb0"
EndSection
```

At boot, `df-tft-recover.service` detects `fb_ili9340` / `fb_ili9341` in `/sys/class/graphics/fb*`, reloads the matching `fbtft` module if necessary, and updates `99-fbdev.conf` before `getty@tty1` triggers `startx`.

**4.3 — Console Autologin**

Runs `raspi-config nonint do_boot_behaviour B2` to enable **"Console Autologin"**, automatically logging the configured user into `tty1` without prompting for a password. If `raspi-config` is unavailable, this step prints a notice and must be configured manually (typically via `getty@tty1.service` in `systemd`).

**4.4 — Automatic `startx` Trigger in `.profile`**

Appends the following block to the real user's `~/.profile`:

```bash
# Automatically start graphical environment for DragonFly
if [[ -z $DISPLAY ]] && [[ $(tty) = /dev/tty1 ]]; then
    [ -x /usr/local/bin/df-tft-recover.sh ] && sudo -n /usr/local/bin/df-tft-recover.sh >/dev/null 2>&1 || true
    startx
fi
```

This ensures `startx` only triggers when:
- No `$DISPLAY` is currently set (no X session is already running).
- The login occurs specifically on `tty1` (the autologin console).

SSH sessions and logins on other TTYs will never attempt to launch X11.

The installer checks whether `startx` is already present in `.profile` before writing to avoid duplicate entries on re-runs.

**4.5 — Passwordless `sudoers` Rules**

Writes `/etc/sudoers.d/010_dragonfly` and `/etc/sudoers.d/020_dragonfly_display` with strict `0440` permissions:

```
<user> ALL=(ALL) NOPASSWD: /usr/bin/python3 /path/to/project/raspi.py
<user> ALL=(ALL) NOPASSWD: /usr/local/bin/df-tft-recover.sh
```

This is required because `.xinitrc` launches `raspi.py` via `sudo` inside an X11 session without a password agent and `.profile` runs `df-tft-recover.sh` prior to `startx`. Restricting the rules strictly to exact binary paths minimizes `NOPASSWD` exposure.

---

#### Phase 5 — Responder (Option 6)

Installs and configures **Responder** (LLMNR/NBT-NS/mDNS poisoner) under `/opt/Responder`:

1. **Clone/Update:** if `/opt/Responder` does not exist, clones `https://github.com/lgandx/Responder.git`. If it already exists, runs `git pull` to update to the latest commit.
2. **Permissions:** applies `chmod -R 755` so `raspi.py` can read and invoke Responder without permission issues.
3. **SSL Certificate Generation:** creates `/opt/Responder/certs/` and generates a self-signed RSA-2048 certificate valid for 10 years non-interactively:
   ```
   /opt/Responder/certs/responder.key   (chmod 600 — root only)
   /opt/Responder/certs/responder.crt   (chmod 644 — world readable)
   ```
   The certificate CN is set to `DragonFly`. Responder requires these certificates for its HTTPS and LDAPS modules before first launch.

---

#### Uninstallation (Option 8)

Uninstallation is **surgical**: it removes only components created by the installer while leaving APT packages intact so other operator tools on the system are never broken:

| Component | Action |
|---|---|
| `/opt/Responder` | Removed with `rm -rf` |
| `/usr/local/bin/usb_gadget.sh` & `usb_gadget.service` | Disabled and removed |
| Active gadget in `sysfs` | Unbound from UDC and removed from `/sys/kernel/config/usb_gadget/` |
| Managed TFT block in `/boot/firmware/config.txt` | Cleanly stripped (leaving other boot settings intact) |
| `/etc/X11/xorg.conf.d/99-dragonfly-touch.conf` | Removed |
| `~/.xinitrc` & `/usr/share/X11/xorg.conf.d/99-fbdev.conf` | Removed |
| `/usr/local/bin/df-tft-recover.sh` & `df-tft-recover.service` | Disabled and removed |
| Autostart block in `~/.profile` | Cleanly stripped line by line with `awk` |
| `/etc/sudoers.d/010_dragonfly` & `020_dragonfly_display` | Removed |
| APT packages | **Preserved** (by design) |

---

### First Boot After Installation

After completing all five phases, reboot the Pi:

```bash
sudo reboot
```

On the next startup, the entire boot sequence is automatic:

```
Power On → Console autologin on tty1 → .profile runs startx
→ .xinitrc starts X11 + Openbox → raspi.py launches fullscreen
```

The DragonFly touch interface appears directly with no manual intervention required.

---

<div align="center">

## Installation — `installers/install_desktop.sh`
### Desktop Edition — Cross-Platform

</div>

### Overview

This installer deploys `desktop.py` as a **system-wide application** on any supported desktop Linux distribution. Unlike the Raspberry Pi edition (which targets fixed hardware), the desktop edition runs on heterogeneous machines, so the installer handles different package managers and distribution-specific package names automatically.

It installs the application into `/opt/dragonfly_desktop/`, creates an isolated Python virtual environment inside that directory (preventing conflicts with system Python), and registers a global wrapper executable at `/usr/local/bin/dragonfly-gui`. Once installed, you can launch the tool from anywhere with a single command.

The installer requires root privileges:

```bash
sudo ./installers/install_desktop.sh
```

---

### Supported Distributions

OS auto-detection reads `/etc/os-release` and branches based on `$ID` or `$ID_LIKE`:

| Distribution / Family | Package Manager |
|---|---|
| Kali Linux | `apt-get` |
| Parrot OS | `apt-get` |
| Debian | `apt-get` |
| Ubuntu (and derivatives) | `apt-get` |
| Arch Linux | `pacman` |
| Manjaro | `pacman` |
| Fedora (and derivatives) | `dnf` |

If a distribution does not match any of these families, the installer prints an error and exits, asking the operator to install dependencies manually.

---

### Installer Menu Options (`install_desktop.sh`)

| Option | Description |
|---|---|
| **1) Install DragonFly Desktop (Auto-detect OS)** | Runs the full workflow: dependencies → file copy → venv → global executable. |
| **2) Uninstall DragonFly Desktop** | Removes `/opt/dragonfly_desktop` and `/usr/local/bin/dragonfly-gui`. |
| **3) Exit** | Exits without making any changes. |

---

### Recommended Workflow: Desktop Edition

Select option `1` to run all **four internal phases** automatically in sequence.

---

#### Phase 1 — OS Auto-Detection and Dependency Installation

Reads `/etc/os-release` and calls the matching package manager. Equivalent packages are installed across all supported distributions:

**Debian/Ubuntu/Kali packages:**
```
python3  python3-pip  python3-tk  python3-venv
nmap  macchanger  aircrack-ng  hostapd  dnsmasq  tcpdump
net-tools  iptables  bluez  x11-xserver-utils
```

**Arch Linux equivalents:**
```
python  python-pip  tk
nmap  macchanger  aircrack-ng  hostapd  dnsmasq
net-tools  iptables-nft  bluez  bluez-utils  xorg-xhost
```

**Fedora equivalents:**
```
python3  python3-pip  python3-tkinter
nmap  macchanger  aircrack-ng  hostapd  dnsmasq
net-tools  iptables  bluez  xhost
```

> **Note on `python3-tk`:** on Debian/Ubuntu systems, `tkinter` is packaged separately from the Python interpreter. Missing it causes an opaque `ImportError` when launching `desktop.py`. The installer ensures it is present across all supported distributions.

---

#### Phase 2 — Copying Files to the Installation Directory

```
/opt/dragonfly_desktop/
```

The installer creates this directory if absent and copies the full repository contents into it via `cp -r`, including `desktop.py`, `dragonfly/`, `modules/`, `payloads/`, `evil_portals/`, and all other project assets.

`/opt/` follows the Filesystem Hierarchy Standard (FHS) for third-party applications not managed by the OS package manager, keeping the deployment cleanly separated from the system tree.

---

#### Phase 3 — Python Virtual Environment (`venv`) and Dependencies

Inside `/opt/dragonfly_desktop/`, the installer creates an isolated Python virtual environment:

```bash
cd /opt/dragonfly_desktop
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install customtkinter pyserial
```

Using a dedicated `venv` provides three key benefits on an auditing workstation:

1. **Full isolation:** `customtkinter` and its dependencies never pollute system Python or conflict with APT/pacman packages.
2. **Portability:** `/opt/dragonfly_desktop/venv` is self-contained; OS Python upgrades will not break the suite.
3. **Clean uninstallation:** deleting `/opt/dragonfly_desktop` removes the entire virtual environment with zero leftovers.

---

#### Phase 4 — Creating the Global `dragonfly-gui` Executable

The installer creates `/usr/local/bin/dragonfly-gui` and makes it executable. This **launcher wrapper** solves two common issues when running GUI tools as root on modern Linux systems:

**Issue 1 — Wayland/X11 display access as root:**
On modern distributions using Wayland or restricted Xauth setups, `root` is denied permission to open windows on the logged-in user's display by default. The wrapper handles this with:

```bash
xhost +SI:localuser:root > /dev/null 2>&1
export DISPLAY=${DISPLAY:-:0}
```

`xhost +SI:localuser:root` grants display access exclusively to `root` without opening the X server to all local users (unlike `xhost +`). `${DISPLAY:-:0}` falls back to `:0` if `$DISPLAY` is not preserved under `sudo`.

**Issue 2 — Activating the virtual environment:**
The wrapper activates the isolated venv before launching Python:

```bash
cd /opt/dragonfly_desktop
source venv/bin/activate
python3 desktop.py
```

**Post-exit cleanup:**
As soon as `desktop.py` closes, the wrapper immediately revokes root's display access:

```bash
xhost -SI:localuser:root > /dev/null 2>&1
```

This restores the exact display access policy that existed before launch, leaving no lingering permissions.

**Usage after installation:**

```bash
sudo dragonfly-gui
```

The command is globally available in `$PATH`—no need to navigate to the project directory or activate the venv manually.

---

#### Uninstallation (Option 2)

```bash
sudo ./installers/install_desktop.sh
# → Select option 2
```

Removes:

| Component | Path |
|---|---|
| Full installation directory (including venv) | `/opt/dragonfly_desktop/` |
| Global executable | `/usr/local/bin/dragonfly-gui` |
| System packages (APT/pacman/dnf) | **Preserved** (by design) |

---

### Installer Architecture Comparison

| Feature | `install_raspi.sh` | `install_desktop.sh` |
|---|---|---|
| Target OS | Raspberry Pi OS Lite 32-bit (headless) | Kali, Parrot, Debian, Ubuntu, Arch, Fedora |
| Graphics stack | X11 + Openbox (built by installer) | Existing system desktop environment |
| Auto-start on boot | Yes (console autologin → `startx` → kiosk) | No (manual launch via `dragonfly-gui`) |
| Install directory | Repository directory (in-place) | `/opt/dragonfly_desktop/` (system-wide) |
| Global executable | No (launched by `.xinitrc`) | Yes (`/usr/local/bin/dragonfly-gui`) |
| Python environment | System Python (APT) | Isolated venv in `/opt/dragonfly_desktop/venv/` |
| Extra Python dependencies | `python3-netifaces`, `python3-aioquic` (APT) | `customtkinter`, `pyserial` (pip inside venv) |
| Responder | Installed in `/opt/Responder/` | Not included |
| USB Gadget HID / Composite | Configured in `/usr/local/bin/usb_gadget.sh` | Not applicable |
| Uninstallation | Modular (individual components) | Full (directory + wrapper binary) |

---



<div align="center">



## Hardware Gadgets — Firmware


</div>

The `gadgets/` directory contains firmware extending DragonFly's physical capabilities beyond software alone. These hardware modules communicate with the main application over USB serial and are managed by `gadget_handler.py`.

---

### Blue-Fly

**Firmware file:** `BlueFly_Firmware.ino`
**Software handler:** `gadget_handler.py`

Blue-Fly is a 2.4 GHz RF jamming and analysis gadget built on an ESP32 with two nRF24L01 transceivers wired to the microcontroller's VSPI and HSPI buses. The firmware leverages the ESP32's dual-core architecture to maximize spectral coverage: Core 0 drives the VSPI module (starting on channel 45) while Core 1 independently drives the HSPI module (starting on channel 60) in parallel.

#### Capabilities

- **2.4 GHz Jammer (Sweep Jam)**: both nRF24L01 modules sweep across all 84 channels of the 2.4 GHz band at maximum output power (`RF24_PA_MAX`), 2 Mbps data rate, and CRC disabled, transmitting 5-byte noise payloads. Simultaneous saturation across complementary channels maximizes interference density against Wi-Fi, Bluetooth, and Zigbee communications operating in the band.
- **Frequency Hopping**: a physical toggle switch wired to GPIO 33 selects between **SWEEP** (sequential sweep) and **RANDOM** (random hopping) without reflashing or rebooting.
- **Duration Control**: `SWEEP_JAM <mode> <seconds>` enables jamming for a fixed duration and stops automatically once expired. Passing `0` seconds enables continuous mode.
- **OLED Display**: an I2C 128x64 SSD1306 display shows gadget status (`Started` / `Stopped`) with a blinking indicator during active transmission.
- **Serial Protocol**: communicates with the host software at 115200 baud. Supported commands are `SWEEP_JAM`, `STOP`, and `STATUS`. The firmware replies with `JAMMING_STARTED`, `STOPPED`, `JAMMING_ACTIVE`, or `JAMMING_INACTIVE` accordingly.

The `gadget_handler.py` module manages the serial link with automatic reconnection and hot-plugging support. On startup, it waits for the `Gadget ready` string (also compatible with legacy `Gadget listo`) emitted by the firmware during `setup()`. If the device is physically unplugged mid-session, the handler detects the missing `/dev/` node and safely resets state, enabling seamless reconnection without restarting the app.

---


<div align="center">

<img src="images/blue-fly.png" alt="jammer" width="700" height="auto" />

</div>


---

### Physical Pinout — Blue-Fly



### HSPI

| 1st nRF24L01 Module Pin | HSPI Pin (ESP32) | 10 µF Capacitor |
|---------------|------------------|--------------------|
| VCC           | 3.3V             | (+) capacitor |
| GND           | GND              | (-) capacitor |
| CE            | GPIO 16          |
| CSN           | GPIO 15          |
| SCK           | GPIO 14          |
| MOSI          | GPIO 13          |
| MISO          | GPIO 12          |
| IRQ           |                  |



### VSPI 



| 2nd nRF24L01 Module Pin | VSPI Pin (ESP32) | 10 µF Capacitor |
|---------------|------------------|--------------------|
| VCC           | 3.3V             | (+) capacitor |
| GND           | GND              | (-) capacitor |
| CE            | GPIO 22          |
| CSN           | GPIO 21          |
| SCK           | GPIO 18          |
| MOSI          | GPIO 23          |
| MISO          | GPIO 19          |
| IRQ           |                  |



> Placing a 100 µF electrolytic capacitor across VCC and GND on each nRF24L01 module is strongly recommended to stabilize power during peak full-power transmission spikes. Omitting this capacitor can cause unexpected ESP32 brownout resets or erratic radio behavior.

### OLED Display I2C 



| 0.96" OLED Display I2C | ESP32 |
|------------------------|-------|
|          GND           |  GND  |
|          VCC           | 3.3V  |
|          SCL           | GPIO 5 |
|          SDA           | GPIO 4 |


---

<div align="center">

## Repository Structure

</div>

```text
DragonFly/
├── LICENSE
├── README.md
├── requirements.txt
├── desktop.py              # Cross-platform desktop interface
├── raspi.py                # Touch interface for Raspberry Pi
├── dragonfly/              # Core application architecture (config, core, services, UI)
│   ├── config.py
│   ├── core/
│   ├── services/
│   └── ui/
├── evil_portals/           # HTML captive portals
│   ├── cablesat/           # CableSat (El Salvador — 192.168.100.1)
│   │   ├── index.html
│   │   └── success.html
│   ├── claro/              # Claro Hogar (El Salvador — 192.168.100.1)
│   │   ├── index.html
│   │   └── success.html
│   ├── digicel/            # Digicel Home (El Salvador — 192.168.0.1)
│   │   ├── index.html
│   │   └── success.html
│   ├── firmware/           # Generic router firmware update prompt
│   │   └── index.html
│   ├── generic_router/     # Generic router / gateway (192.168.0.1)
│   │   ├── index.html
│   │   └── success.html
│   ├── movistar/           # Movistar Fibra (El Salvador — 192.168.1.1)
│   │   ├── index.html
│   │   └── success.html
│   ├── tigo/               # Tigo Smart WiFi (El Salvador — 192.168.1.1)
│   │   ├── index.html
│   │   └── success.html
│   └── verification/       # Generic WiFi security verification
│       └── index.html
├── gadgets/                # External hardware firmware
│   ├── BlueFly_Firmware.ino
│   └── SubGHz_Firmware.ino
├── icons/                  # GUI icons
│   ├── destroy.png
│   ├── ducky.png
│   ├── jammer.png
│   ├── mac.png
│   ├── poison.png
│   ├── recon.png
│   ├── sub1ghz.png
│   ├── utils.png
│   └── wifi.png
├── images/                 # Documentation images
│   ├── blue-fly.png
│   ├── cover.png
│   ├── logo.png
│   └── raspi-zero.png
├── installers/             # Automated installers
│   ├── install_desktop.sh
│   └── install_raspi.sh
├── modules/                # Core logic and hardware integrations
│   ├── __init__.py
│   ├── ducky_logic.py      # Rubber Ducky HID injection engine
│   ├── gadget_handler.py   # ESP32 serial communication handler
│   ├── poison_logic.py     # USB network interception logic
│   └── sub1ghz_logic.py    # Sub-1 GHz RF logic
├── payloads/               # Rubber Ducky scripts (.txt)
│   ├── cmatrix_flood.txt
│   ├── key_test.txt
│   ├── rickroll.txt
│   ├── system_audit.txt
│   ├── windows_fake_update.txt
│   ├── windows_rickroll.txt
│   └── windows_tts.txt
└── tests/                  # Unit tests
    ├── test_evil_twin_internet.py
    ├── test_routing.py
    └── test_wifi_interfaces_internet.py
```

---

<div align="center">


## Top Contributors

</div>

<div align="center">

<a href="https://github.com/whoamijason/DragonFly/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=whoamijason/DragonFly" alt="contrib.rocks image" />
</a>

</div>

---


<div align="center">

## Legal Disclaimer


</div>

DragonFly was developed exclusively for educational purposes and authorized security audits backed by written permission. Using this tool against systems or networks without explicit authorization from the owner violates cybersecurity laws in most jurisdictions. The developers assume no liability for any misuse of this software. Professional ethics and regulatory compliance are solely the responsibility of the operator.

---

<div align="center">

## License

</div>

This project is distributed under the terms of the MIT License. See the `LICENSE` file in the repository root for full details.

---
