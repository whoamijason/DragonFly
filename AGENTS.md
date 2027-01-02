# AGENTS.md — DragonFly System (Project Memory & Engineering Rules)

> Living project memory for AI agents and contributors working on **DragonFly System**,
> with special focus on the **Raspberry Pi Edition (`raspi.py`) UI/UX redesign**.

---

## 1. Project Overview

**DragonFly** is a modular Red Team auditing and offensive security suite built in Python 3 with clean separation between offensive/system logic and presentation:

- **Raspberry Pi Edition (`raspi.py` -> `dragonfly/ui/raspi/`)**: Headless kiosk touch UI running on Raspberry Pi OS 32-bit Lite (X11 + Openbox + native `tkinter`/`ttk` + `Pillow`).
- **Desktop Edition (`desktop.py` -> `dragonfly/ui/desktop/`)**: Workstation GUI built with `customtkinter`. **Do not break or alter `desktop.py` / `dragonfly/ui/desktop/` during the Raspi redesign unless explicitly requested.**
- **Shared Core & Services**: `dragonfly/core/`, `dragonfly/services/`, and `modules/` are shared by both editions. Preserve existing service signatures and behavior (`ServiceContainer` in `dragonfly/services/__init__.py`).

---

## 2. Raspberry Pi Target Hardware & Runtime Constraints

All UI, interaction, and performance decisions for `dragonfly/ui/raspi/` MUST respect this exact envelope:

| Parameter | Specification |
|---|---|
| Board | **Raspberry Pi Zero 2 WH** (Quad-core ARM Cortex-A53, **512 MB RAM**) |
| Power | PiSugar 3 battery (portable field operation) |
| Display | **SHCHV 2.4" SPI TFT — 320x240 px landscape** (`ILI9340/ILI9341`, 16-bit RGB565, `fbtft` @ 32 MHz, `rotate=270`, max 30 fps) |
| Touch | **XPT2046 / ADS7846 resistive single-touch** via X11 `evdev` (no hover state, edge nonlinearity, contact bounce) |
| OS & Windowing | Raspberry Pi OS 32-bit Lite (headless), Xorg (`fbdev`) + Openbox kiosk (`~/.xinitrc`, `df-tft-recover.service`) |
| Allowed GUI Stack | `python3-tk` (`ttk` `clam`), `python3-pil`, `python3-pil.imagetk`, `xfonts-base`, `xfonts-75dpi` |
| Forbidden on Pi | Heavy GUI toolkits (`customtkinter`, `PyQt`, `PySide`, `Kivy`, `Electron`, `WebView`) or pip-compiled C extensions that break 32-bit ARMv7 Lite installs |
| Resource Budget | `raspi.py` RSS **<= 45 MB** idle, **<= 65 MB** active peak; idle CPU **< 3%**; icon cache **< 2 MB** |

---

## 3. Repository Architecture Map

```text
DragonFly/
├── raspi.py                        # Pi Zero 2 W kiosk entrypoint
├── desktop.py                      # Workstation entrypoint (CustomTkinter)
├── dragonfly/
│   ├── config.py                   # Paths, NMAP_PROFILES, themes, ASCII art
│   ├── core/                       # executor, process_manager, wifi_interfaces,
│   │                               # routing, network_manager, usb_gadget, hardware,
│   │                               # session, subprocess_utils
│   ├── services/                   # ServiceContainer + 11 domain services
│   │                               # (recon, mac, wifi, wifi_audit, evil_twin,
│   │                               #  jammer, sub1ghz, ducky, poison, cracking, system)
│   └── ui/
│       ├── desktop/                # Desktop UI (keep untouched during Raspi redesign)
│       └── raspi/
│           ├── app.py              # Root Tk app, UI queue, HUD, view registry
│           ├── theme.py            # Design tokens & ttk styles
│           ├── widgets/            # Reusable touch components (shell, scroll, HUD, keyboard, numpad, guards)
│           └── views/              # Modular views (home, recon, mac, wifi/*, gadgets, ducky, poison, utils, explorer)
├── modules/                        # ducky_logic, poison_logic, gadget_handler, sub1ghz_logic
├── payloads/                       # Rubber Ducky .txt scripts
├── evil_portals/                   # Self-contained captive portal templates
├── icons/                          # UI icons (WARNING: legacy 1 MB 1024x1024 PNGs — pre-scale small sprites for Pi!)
├── installers/                     # install_raspi.sh, install_desktop.sh
├── tests/                          # unittest suite (note: currently listed in .gitignore)
└── .agents/skills/                 # Project-local agent skills
```

**Known architectural debt to eliminate during redesign:**
- `dragonfly/ui/raspi/views/wifi_view.py` is 2,658 lines in a single file — split into cohesive sub-flow modules under `dragonfly/ui/raspi/views/wifi/` while preserving `WiFiView` as the controller facade.
- `icons/*.png` are ~850 KB–1 MB each (6.7 MB total) decoded at runtime on the Pi's UI thread — generate pre-scaled small assets (<= 32x32 / 44x44 px, < 4 KB each) or vector Pillow sprites.
- `ExplorerView.view_file` runs `aircrack-ng` synchronously on the UI thread — move to worker thread.
- `hud.py` updates once at boot and `create_card`/`create_separator` are unused — replace with a live, standardized shell & component system.

---

## 4. Raspberry Pi UI/UX Standard (Non-Negotiable Rules)

### 4.1 Unified Screen Shell (`320x240`)
Every screen under `dragonfly/ui/raspi/views/` MUST compose the shared layout shell instead of building ad-hoc headers/buttons:
- **TopBar (`28 px`)**: Left Back button (`>= 48x28 px` hit zone, never stacked above title), View Title, and Right Context/Active-Task Pill (`[RUN]` / step indicator `2/4`).
- **Viewport (`192 px`, or `156 px` with ActionDock)**: Safe horizontal margins (`4–6 px`), standardized list/card/form templates, smooth touch scrolling.
- **Sticky ActionDock (`36 px`, optional)**: Pins critical actions (`STOP`, `FINISH AUDIT`, `START`, `CONFIRM`) so the operator NEVER scrolls to stop an active attack.
- **StatusBar (`20 px`)**: Live IP/net indicator, active USB OTG profile (`HID`/`ECM`/`RNDIS`/`HOST`), active task pill or quick `[LOG]` drawer toggle, and primary interface indicator.

### 4.2 Resistive Touch Ergonomics
- **Tap targets**: Primary row/action height **>= 36 px** (`34 px` absolute minimum for dense lists); vertical/horizontal gap **4–6 px** between interactive controls.
- **Drag-vs-Tap scrolling**: Touch drag scrolling MUST work when starting a gesture on top of buttons (using a `10 px` vertical threshold that cancels button release on scroll), paired with a touch-friendly scrollbar (`14–16 px`) or compact `UP`/`DN` paging controls.
- **No hover reliance**: Resistive screens have no hover; always provide instant **pressed** visual feedback.
- **Touch debounce**: Enforce `200 ms` debounce on interactive buttons to absorb XPT2046 contact bounce.

### 4.3 Zero-Tofu Typography & RGB565 Contrast
- **NO Unicode emojis** (`📶`, `🔵`, `📁`, `📄`, `⚡`, `⌨`) anywhere in `dragonfly/ui/raspi/` — Pi OS Lite (`xfonts-base`, `xfonts-75dpi`) lacks emoji fonts and renders broken tofu boxes.
- **Font stack**: Probe available `tkinter.font.families()` at startup with deterministic fallback (`DejaVu Sans` / `Liberation Sans` / `Helvetica` for UI; `DejaVu Sans Mono` / `Courier` for technical values & logs). Minimum size: `8 pt`.
- **16-bit RGB565 surface separation**: Adjacent dark surfaces MUST differ by at least `+16..+24` luminance steps so cards, borders, and disabled controls remain distinct on the 2.4" TFT.
- **Semantic colors**: Never color every navigation button bright red. Reserve red for destructive/active offensive triggers, amber for warning/arming/stop, green for active/connected/ready, and dark graphite/slate for navigation and neutral items.
- **Tkinter `ttk` rules**: Always disable with `btn.state(['disabled'])` (never only `configure(state='disabled')`), define explicit `disabled` style maps, and never use unstyled default `ttk.Checkbutton` / `ttk.Radiobutton`.

### 4.4 RAM & SPI Redraw Hygiene
- Cap console `tk.Text` buffer to **300 lines max** (prune oldest lines on flush); batch flushes every `250–500 ms`.
- Keep startup splash brief (`<= 600 ms`) and tap-to-skip.
- Avoid high-FPS continuous animations that saturate the 32 MHz SPI bus.

---

## 5. Operational Safety & Anti-Human-Error Contract

1. **Global `TaskCoordinator` (`app.tasks`)**: Single source of truth for running tasks and locked resources (`wifi_rf`, `iface:<name>`, `iptables`, `dnsmasq`, `usb_hid`, `usb_net`, `usb_otg`, `serial_usb`, `cpu_heavy`, `system_power`). Block conflicting actions with a clear explanation and one-tap jump to the active task.
2. **View Generation Tokens (`app.nav_token`)**: Increment on every navigation transition; background callbacks check token match before mutating UI so late scan results never hijack a new screen.
3. **Safe `Back` Navigation**: Lock `Back` during atomic hardware transitions (monitor toggle, teardown, USB hot-swap, `macchanger`). During long-running attacks, `Back` must never silently orphan processes — either keep alive with global active-task banner or prompt (`Keep Running` / `Stop & Exit` / `Cancel`).
4. **Tiered Confirmation**:
   - Tier 0 (Navigate / Read): 1 tap.
   - Tier 1 (Reversible scan / query): 1 tap + immediate lock + sticky `STOP`.
   - Tier 2 (Evil Twin, Deauth, PoisonTap, Rubber Ducky, USB Host Mode, Reboot, Power Off): **2-step Arm-to-Confirm (`ArmedButton`, 5 s auto-disarm)**.
   - Tier 3 (Self-Destruct): Dedicated screen + explicit 2-step confirmation.
5. **Main-Thread Purity**: Never run blocking subprocesses (`aircrack-ng`, `nmcli`, `bluetoothctl`, `macchanger`, `iw`) on the Tkinter thread.

---

## 6. Functional Parity Contract (Zero Feature Loss)

The redesign MUST preserve 100% of existing Raspberry Pi functionality:
- **Home**: Access to all 8 modules (`Recon`, `MAC Changer`, `WiFi Audit`, `NRF24 Jammer`, `Rubber Ducky`, `PoisonTap`, `OS Utilities`, `Self-Destruct`) plus active-task recovery banner. (Preserve `GadgetsView.render_sub1ghz()` support.)
- **Recon (Nmap)**: Auto local IP detection, touch `NumericKeypad`, CIDR toggle (`/8`, `/16`, `/24`, `/32`), all 13 `NMAP_PROFILES`, Stop Scan, Saved Results explorer.
- **MAC Changer**: Interface selector, Show Status, Random MAC, Reset Original, Same Vendor, Custom MAC via `FullKeyboard`.
- **WiFi Audit**:
  - Passive WiFi Recon (single-band 2.4/5/Auto + dual-band 2-radio, honeypot score color coding, compact + detail view, JSON/CSV/TXT saving).
  - Connected Clients (single & dual-band 30 s passive enum + save + restore).
  - Handshake Capture (scan APs -> scan clients -> broadcast or targeted capture + safe Finish Audit & restore).
  - Evil Twin Captive Portal (single-band broadcast/directed & dual-band 2-deauth + `evil_portals/` picker + live credential stream).
  - Evil Twin + Internet (NAT) (AP radio picker, upstream picker, none/single/dual deauth availability gating, custom or cloned SSID, band/channel selection, optional `tcpdump` `.pcap` toggle, SSH-drop warning).
  - Deauth Attack (single-band broadcast/client + burst options; dual-band auto pairs or manual 2-target).
  - All 4 Explorers (`Results_Handshake`, `Results_EvilTwin`, `Results_Clients`, `Results_Audit`).
- **NRF24 Jammer (ESP32)**: Non-blocking async detection + ping validation, port display, Start/Stop/Status/Reconnect + USB peripheral mode hint.
- **Rubber Ducky**: ES/US layout toggle, `payloads/*.txt` listing, live output, Stop Payload.
- **PoisonTap**: Start/Stop attack, saved logs explorer (`Results_Poison`).
- **OS Utilities**: Wi-Fi client scan & connect (`nmcli` + `FullKeyboard`), Bluetooth scan/pair/connect, USB OTG live hot-swap profiles + Host Mode (poweroff flow), Telemetry (`storage`, `memory`, `cpu`, `connections`), Reboot, Power Off, Close Interface.
- **Explorer**: Browse sessions & files across all `Results_*` folders, readable full-viewport text viewer, async `.cap` inspection via `aircrack-ng`.

---

## 7. Project Skills Index (`.agents/skills/`)

Consult the matching skill before starting work in its domain:
- `dragonfly-raspi-ui` — 320x240 SPI TFT Tkinter/ttk + Pillow engineering, ergonomics, RAM/SPI budgets.
- `dragonfly-safety-ux` — Global `TaskCoordinator`, conflict matrix, debounce, `nav_token`, tiered confirmation.
- `dragonfly-hw-verify` — Local automated UI/unit tests + Raspberry Pi Zero 2 WH SSH hardware verification.
- `design-system` — Design token architecture, component APIs, consistency auditing.
- `ux-heuristics` — Nielsen's 10 heuristics & usability evaluation.
- `ux-copy` — Concise, high-clarity microcopy for constrained UI surfaces.
- `python-testing-patterns` — Python unit testing, mocking, fixtures, isolation.

---

## 8. Testing & Real-Hardware Verification

- **Local unit tests**: `python3 -m unittest discover -s tests -v`
- **Real hardware test target**: Raspberry Pi Zero 2 WH on LAN (`DRAGONFLY_PI_HOST=raspi@192.168.1.222`).
- **Security Policy**: NEVER commit SSH credentials or `sudo` passwords into `AGENTS.md`, skills, tests, or scripts. Use SSH keys or local untracked environment config when running hardware verification commands.

---

## 9. Redesign Decisions Log

| Decision | Status | Value |
|---|---|---|
| Git Branch | Active | `feat/raspi-ui-redesign` |
| Visual Direction | Approved | **Option B (`Monolith Deck`)** — obsidian/stone surfaces (`#0A0A0C` / `#1B1B21` / `#272730` / `#383846`), crimson `#E11D48` / amber `#F59E0B` / emerald `#10B981` signal tags, zero-scroll 2×2 paged Home (`151×74 px` giant cards across 2 pages) |
| Standard Shell Geometry | Approved | `TopBar 28px` + `Viewport 192px` + `StatusBar 20px` (+ optional sticky `ActionDock 36px`) |
| Console UX | Approved | Persistent `[LOG]` drawer/overlay + dedicated `LiveRunScreen` instead of buried 4-line inline box |
| Global Concurrency Guard | Approved | `TaskCoordinator` + resource lock matrix + `nav_token` + `200ms` debounce |
| Tier-2 Confirmation (`ArmedButton`, 5s) | Approved | Evil Twin, Deauth, PoisonTap, **Rubber Ducky**, USB Host Mode, Reboot, Power Off (Tier-3 dedicated screen for Self-Destruct) |
| Startup Splash | Approved | Brief (`~500 ms`) DragonFly art animation, tap-to-skip |
| Implementation Phase | Completed & Hardware-Verified | All phases implemented on `feat/raspi-ui-redesign`; 60/60 tests passing locally & on Pi Zero 2 WH (`26.9-27.9 MB` RSS on real 320x240 `fb_ili9340`) |
