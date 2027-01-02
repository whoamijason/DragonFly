---
name: dragonfly-raspi-ui
description: >-
  Native Python Tkinter/ttk + Pillow UI engineering guidelines for DragonFly
  Raspberry Pi Edition on a Pi Zero 2 WH (512 MB RAM) with a 2.4-inch 320x240
  SPI TFT resistive touchscreen (ILI9340/ILI9341 + XPT2046). Use whenever
  designing, refactoring, or styling any screen, widget, layout, theme, or icon
  under dragonfly/ui/raspi/.
---

# DragonFly Raspberry Pi UI Engineering (`320x240` SPI TFT + Tkinter)

## Hardware & Runtime Constraints (Non-Negotiable)

| Constraint | Value / Rule |
|---|---|
| Board | Raspberry Pi Zero 2 WH (ARM Cortex-A53, **512 MB RAM**) |
| Display | SHCHV 2.4" **320x240 px** SPI TFT (`ILI9340/ILI9341`, 16-bit RGB565, `fbtft` @ 32 MHz, 30 fps max) |
| Touch | XPT2046 / ADS7846 **resistive** single-touch via X11 `evdev` (no hover, edge jitter, contact bounce) |
| Graphics stack | X11 + Openbox + `python3-tk` (`ttk` `clam` theme) + `python3-pil` / `python3-pil.imagetk` |
| Dependencies | **Zero new heavy GUI frameworks.** Do not introduce CustomTkinter, PyQt, Kivy, Electron, or WebView on Pi. |
| RAM target | `raspi.py` RSS <= 45 MB idle, <= 65 MB peak UI; idle CPU < 3%. |

## Standard Screen Anatomy (`320x240` Viewport Budget)

Every screen MUST use the shared shell (`ScreenScaffold` / `BaseView` layout contract) rather than ad-hoc packing:

```text
+--------------------------------------------------+  y = 0
| [<]  SCREEN TITLE             [STATUS / BUSY]    |  TopBar: 28 px fixed
+--------------------------------------------------+  y = 28
|                                                  |
|  Scrollable Body / Paginated Content / Cards     |  Viewport: 192 px
|  (or 156 px when Sticky Footer Dock is shown)    |  (safe inset: 4 px L/R)
|                                                  |
+--------------------------------------------------+  y = 184 (optional)
|  [ FIXED PRIMARY / STOP ACTION DOCK ]            |  ActionDock: 36 px (opt.)
+--------------------------------------------------+  y = 220
|  NET 192.168.1.x  |  USB:HID  |  [LOG]  |  wlan0 |  StatusBar: 20 px fixed
+--------------------------------------------------+  y = 240
```

- **Never stack the Back button above the Title.** Put Back (`[<]` or `<-`) on the left of the `28 px` TopBar and the screen title next to it.
- **Never bury STOP / FINISH or critical output at the bottom of a long scroll list.** Keep primary stop/confirm actions in the fixed `ActionDock` and expose live logs via a dedicated toggleable **Console Drawer / Log View** (`[LOG]` in StatusBar) or dedicated **Active Run View** rather than cramming a 4-line console below 13 buttons.

## Resistive Touchscreen Ergonomics (`~166 PPI`, `~6.5 px/mm`)

- **Minimum tap target height**: `36 px` for primary menu/action rows (`34 px` absolute floor for compact list items; `28 px` only for full-width/corner header controls with generous horizontal hit width >= `48 px`).
- **Minimum inter-button gap**: `4–6 px` vertically and horizontally so resistive finger pressure never triggers adjacent actions.
- **Safe screen margin**: `4–6 px` from physical screen edges (bezel occlusion + resistive edge nonlinearity).
- **Drag-vs-Tap scrolling**:
  - Binding drag only on `Canvas` breaks whenever the finger starts on a child button.
  - Route scroll gestures through a shared touch-scroll controller with a **10 px vertical drag threshold**: once dragged > 10 px, scroll the viewport and suppress the child button's click release.
  - Always keep a wide touch scrollbar (`14–16 px` trough) or explicit compact `UP` / `DN` page controls for effortless single-thumb / stylus navigation.

## Zero-Tofu Typography & Iconography (Raspberry Pi OS Lite)

- Raspberry Pi OS Lite only installs `xfonts-base` and `xfonts-75dpi` (no emoji font).
- **FORBIDDEN**: Unicode emojis (`📶`, `🔵`, `📁`, `📄`, `⚡`, `⌨`) in any `raspi` label or button — they render as tofu boxes (`□□`).
- **Fonts**: Resolve a validated fallback chain at startup via `tkinter.font.families()`:
  - UI sans: `DejaVu Sans` -> `Liberation Sans` -> `Helvetica` -> `TkDefaultFont`
  - Technical mono (IP, MAC, BSSID, channel, console): `DejaVu Sans Mono` -> `Liberation Mono` -> `Courier` -> `TkFixedFont`
  - Minimum readable size on 2.4": `8 pt` micro/HUD, `9 pt` body, `10–11 pt bold` titles.
- **Icons**:
  - Never decode 1 MB (`1024x1024`) PNGs at runtime on a 512 MB Pi Zero 2 W.
  - Pre-bake crisp icons sized for the target UI (`16x16`, `24x24`, `32x32` px, < 4 KB each) or draw crisp pixel-aligned Pillow/Canvas geometric glyphs cached once in a bounded `IconRegistry` (total cached image memory < 2 MB).

## Tkinter / `ttk` (`clam`) Pitfalls & Performance Rules

1. **Disabling `ttk.Button`**: ALWAYS use `btn.state(['disabled'])` and `btn.state(['!disabled'])`, AND explicitly style `'disabled'` states in `style.map(...)`. Never rely only on `btn.configure(state='disabled')`.
2. **Style ALL `ttk` widgets**: Never place bare `ttk.Checkbutton` or `ttk.Radiobutton` without dark styles; prefer custom high-contrast touch toggles / segmented selectors (`36 px` tall) that are far easier to hit than tiny 12 px radio circles.
3. **RGB565 Contrast**: 16-bit SPI TFTs crush dark grays (`#0c0c0c` vs `#121212` look identical!). Separate surface tiers by at least `+16..+24` luminance steps (`#0B0D10` base, `#161B22` surface/card, `#222934` elevated/button, `#303846` border) so hierarchy stays crisp even under bright indoor/outdoor light.
4. **SPI Redraw & RAM Discipline**:
   - Batch console flushes (`250–500 ms`) and cap `tk.Text` scrollback to **300 lines** max (trim oldest lines so multi-hour Evil Twin/Nmap runs never leak RAM).
   - Never run high-FPS animations (avoid 30 fps canvas loops; keep splash <= 600 ms or skippable with a tap).
   - Call `gc.collect()` only on full view transitions, never inside scroll or button handlers.
5. **Color Semantics**: Reserve red (`accent/danger`) for **destructive or active RF/offensive transmission**, amber for **warning/arming/stop**, green for **connected/ready/safe**, and neutral slate/graphite for **navigation & passive choices**. Never paint an entire menu of passive options solid bright red.
