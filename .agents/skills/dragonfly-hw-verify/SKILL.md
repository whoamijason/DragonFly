---
name: dragonfly-hw-verify
description: >-
  Two-tier testing and verification workflow for DragonFly Raspberry Pi Edition:
  local headless Python/Tk automated checks plus real-hardware deployment, live
  320x240 display verification, and RAM/CPU profiling on Raspberry Pi Zero 2 WH
  over SSH. Use before and after implementing UI redesign phases.
---

# DragonFly Raspberry Pi Verification Workflow

Always validate redesign changes in two tiers: **fast local automated tests**
first, then **real-hardware verification on the Raspberry Pi Zero 2 WH**.

## Security Rule for Credentials

- **NEVER commit SSH or `sudo` passwords** into `AGENTS.md`, skills, scripts, or
  any git-tracked file (this repo pushes to public GitHub).
- Pass target host via environment variable or local `~/.ssh/config` alias
  (e.g., `DRAGONFLY_PI_HOST=raspi@192.168.1.222`) and prefer SSH key auth.

## Tier 1: Local Verification (No Hardware Needed)

1. **Existing service & installer test suite**:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
2. **UI contract & static checks** (add under `tests/` as phases land):
   - Zero emoji characters inside `dragonfly/ui/raspi/` (prevents tofu on Pi OS Lite).
   - `TaskCoordinator` lock acquisition, conflict rejection, and release on error.
   - `nav_token` stale-callback suppression tests.
   - `ArmedButton` arm/disarm timeout and touch debounce tests.
   - `320x240` geometry audit (if `DISPLAY` or `xvfb-run` is available): render
     each view at fixed `320x240`, assert all visible interactive widgets fit
     within `0..320` width, touch targets >= `34 px` height (header >= `28 px`),
     and no unhandled TclError occurs across all navigation flows.
3. **Local 320x240 desktop preview** (optional fast visual check before Pi deploy):
   Launch `raspi.py` in windowed `320x240` preview mode (e.g., via
   `DRAGONFLY_WINDOWED=1 DRAGONFLY_GEOMETRY=320x240 python3 raspi.py`) so visual
   hierarchy and wrapping can be checked rapidly on the dev workstation.

## Tier 2: Real Hardware Verification (Raspberry Pi Zero 2 WH)

Target reference: Raspberry Pi Zero 2 WH, Raspberry Pi OS 32-bit Lite, SHCHV
2.4" 320x240 SPI TFT (`ILI9340/ILI9341` + `ADS7846` evdev).

### Step 1 — Environment & Font Discovery (Run Once Before Styling)

Query exact available Tk font families, framebuffer device, resolution, and baseline memory:

```bash
ssh "$DRAGONFLY_PI_HOST" '
  free -m
  cat /sys/class/graphics/fb*/name 2>/dev/null
  DISPLAY=:0 xdpyinfo 2>/dev/null | grep -E "dimensions|depth of root"
  DISPLAY=:0 python3 -c "import tkinter as tk, tkinter.font as f; r=tk.Tk(); r.withdraw(); print(sorted(set(f.families()))); r.destroy()"
'
```

### Step 2 — Safe Sync & Launch

- Sync only tracked/working changes (never overwrite `Results_*` or `/etc/dragonfly/`).
- Restart kiosk app cleanly or launch on `DISPLAY=:0` while capturing stderr logs to `/tmp/dragonfly_ui.log`.

### Step 3 — Live Visual & Memory Inspection

1. **Measure live footprint**:
   ```bash
   ssh "$DRAGONFLY_PI_HOST" 'ps -o pid,rss,vsz,pcpu,pmem,comm -p $(pgrep -f "raspi.py" | head -n 1)'
   ```
   - Pass criteria: RSS <= 45 MB idle (<= 65 MB during image/view activity), idle CPU < 3%.
2. **Capture actual 320x240 screen**:
   Use `DISPLAY=:0 python3` (or `import -window root` / `fbgrab` if installed) to
   snapshot each key screen (`Home`, `Recon`, `MAC`, `WiFi`, `Evil Twin`,
   `Ducky`, `Poison`, `Utils`, `Explorer`, `Keyboard`, `Numpad`, `Active Task`)
   and inspect at 1:1 and 2x scale for clipping, contrast, and wrapping.
3. **Physical touch checklist** (confirm with operator on the 2.4" screen):
   - Every Back button, list row, and Stop dock registers reliably on resistive touch.
   - Dragging vertically over a button list scrolls smoothly without firing clicks.
   - Rapid double-tapping a scan/attack button executes only once.
   - Navigating away while an attack runs keeps the active-task indicator visible and reachable.
   - All 8 Home modules + Explorer + Virtual Keyboard + Numpad work end-to-end with zero functional regressions.
