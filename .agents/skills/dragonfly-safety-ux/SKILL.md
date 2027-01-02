---
name: dragonfly-safety-ux
description: >-
  Operational safety, concurrency locking, and human-error prevention rules for
  DragonFly Raspberry Pi Edition. Use whenever wiring buttons, async workers,
  navigation callbacks, destructive actions, or long-running offensive/system
  operations in dragonfly/ui/raspi/.
---

# DragonFly Operational Safety & Anti-Human-Error UX

DragonFly runs offensive RF/network/USB tools on a 512 MB Pi Zero 2 W with a
resistive 2.4" touchscreen. Accidental double-taps, stray bezel presses, or
overlapping operations can exhaust RAM (OOM), corrupt `iptables`/NetworkManager,
or leave radios stuck in monitor mode.

## 1. Global Operation Lock (`TaskCoordinator`)

Every long-running or hardware-mutating operation MUST register with a single
app-level `TaskCoordinator` (`app.tasks`) rather than ad-hoc boolean flags
scattered across views.

### Resource Conflict Matrix

Each task declares a `task_id`, `label`, `view_key`, `stop_fn`, and `resources: set[str]`:

| Operation | Resources Acquired | Conflicts With |
|---|---|---|
| Nmap Scan | `{"cpu_heavy", "net_active"}` | Other Nmap scans, WiFi monitor/AP attacks, Power off |
| MAC Changer (`iface`) | `{f"iface:{iface}"}` | Any task using the same `iface`, Evil Twin, Monitor scans |
| WiFi Audit / Clients / Handshake / Deauth | `{"wifi_rf", f"iface:{i}"...}` | Other WiFi RF ops on same radio, WiFi Client connect, MAC change on same radio |
| Evil Twin / Evil Twin + NAT | `{"wifi_rf", "iptables", "dnsmasq", f"iface:{ap}"...}` | PoisonTap (`dnsmasq`/`iptables`), other Evil Twin/Deauth/Monitor ops |
| Rubber Ducky HID | `{"usb_hid"}` | Other Ducky payloads, USB OTG Profile switch |
| PoisonTap | `{"usb_net", "dnsmasq"}` | Other PoisonTap, Evil Twin (`dnsmasq`), USB OTG Profile switch |
| USB OTG Profile Switch | `{"usb_otg", "usb_hid", "usb_net", "serial_usb"}` | Ducky, PoisonTap, NRF24 Jammer, other OTG switch |
| NRF24 Jammer (ESP32) | `{"serial_usb"}` | Concurrent serial reconnect/commands, USB OTG Profile switch |
| Wi-Fi Connect / BT Scan / Explorer `.cap` | `{"net_mgmt"}` / `{"bt"}` / `{"cpu_heavy"}` | Duplicate runs of same operation |
| Reboot / Power Off / Self-Destruct | `{"system_power"}` | Warns if ANY active task is running (requires confirm) |

- If a requested task conflicts with an active task, **block execution** and show
  a clear inline banner/dialog explaining what is running + a one-tap jump to
  that task's control screen.
- When ANY task is active, the persistent TopBar / StatusBar MUST display an
  unmistakable live indicator (e.g., `[RUN: NMAP]`) that returns the operator to
  the active task view with one tap.

## 2. Touch Debounce & Single-Flight Protection

- Every interactive button MUST enforce a **200 ms touch debounce** (ignore rapid
  repeat triggers from XPT2046 resistive contact bounce).
- Before spawning a background thread, immediately transition the triggering
  button (and sibling mutually exclusive buttons) into a disabled visual state
  using `btn.state(['disabled'])` + clear busy text (e.g., `Working...`).
- Never leave a button clickable while a serial reconnect, `macchanger`,
  `nmcli`, `bluetoothctl`, `aircrack-ng`, or USB profile hot-swap is in flight.

## 3. View Generation Token (Zero Stale Callbacks)

- Maintain a monotonically increasing `app.nav_token` incremented on every view
  render / navigation transition.
- Worker threads capture `token = app.nav_token` before starting (or bind to a
  task-scoped view).
- Inside `run_on_ui(...)`, compare `token == app.nav_token` before mutating or
  replacing widgets. Late scan completions MUST NEVER hijack the screen if the
  operator navigated elsewhere (instead, notify quietly via the status/toast bar
  and persist results to disk).

## 4. Safe `Back` Navigation During Active Operations

- **Transitional / Atomic operations** (enabling monitor mode, tearing down
  `hostapd`/`iptables`, applying USB gadget profile, `macchanger`): lock `Back`
  until the transition completes so hardware is never left half-configured.
- **Long-running attacks / scans** (Nmap, Evil Twin, PoisonTap, Deauth,
  Handshake, WiFi Audit, Ducky):
  - Tapping `Back` NEVER silently abandons processes.
  - Either return to parent/Home while keeping the active task alive AND clearly
    pinned in the global TopBar (`● ACTIVE — TAP TO CONTROL`), OR prompt a compact
    3-choice sheet: **`Keep Running`** | **`Stop & Exit`** | **`Cancel`**.

## 5. Tiered Confirmation & Destructive Guards

Use the shared `ArmedButton` / `ConfirmSheet` widgets everywhere — never invent
one-off confirmation logic per view:

- **Tier 0 (Navigation / Read-only)**: 1 tap, immediate.
- **Tier 1 (Reversible quick action — Nmap scan, MAC randomize, Status query)**:
  1 tap + immediate busy lock + fixed `STOP` button in ActionDock.
- **Tier 2 (High-impact RF/Network/System — Evil Twin launch, Deauth, PoisonTap,
  Ducky payload injection, USB Host Mode, Reboot, Power Off)**:
  **2-step Arm-to-Confirm** (`Tap to Arm` -> button turns amber `CONFIRM? (5s)`
  -> second tap executes; auto-disarms after 5 s).
- **Tier 3 (Irreversible — Self-Destruct)**: Dedicated warning screen + explicit
  2-step confirmation (Arm + Confirm) with prominent `CANCEL` default focus.

## 6. Main-Thread Purity

- **NEVER run subprocesses synchronously on the Tkinter UI thread.**
  (Specifically fix legacy synchronous calls such as `ExplorerView.view_file`
  running `aircrack-ng`, and synchronous `get_interfaces()`/`get_auto_ip()` calls
  that can stall under slow `iw`/sysfs operations.)
- All subprocess I/O runs on daemon worker threads and communicates back to UI
  exclusively through `app.run_on_ui(...)`.
