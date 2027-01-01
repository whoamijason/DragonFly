#!/bin/bash

# ==============================================================================
# DRAGON FLY SYSTEM - AUTO INSTALLER (LITE KIOSK EDITION)
# ==============================================================================

# Colors
RED='\033[0;31m'
DARK_GRAY='\033[1;30m'
WHITE='\033[1;37m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Detect real user (even when executed with sudo)
TARGET_USER=${SUDO_USER:-$(whoami)}
TARGET_HOME=$(getent passwd "$TARGET_USER" | cut -d: -f6)
PROJECT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

# Managed TFT display configuration constants (overridable for automated tests)
TFT_BLOCK_START='# >>> DragonFly TFT Display (SHCHV 2.4" SPI) >>>'
TFT_BLOCK_END='# <<< DragonFly TFT Display <<<'
TFT_DEFAULT_ROTATE=270
TFT_DEFAULT_SPEED=32000000
TFT_DEFAULT_FPS=30
TFT_DEFAULT_TXBUFLEN=32768
TOUCH_CONF_FILE="${DRAGONFLY_TOUCH_CONF:-/etc/X11/xorg.conf.d/99-dragonfly-touch.conf}"
FBDEV_CONF_FILE="${DRAGONFLY_FBDEV_CONF:-/usr/share/X11/xorg.conf.d/99-fbdev.conf}"
TFT_SETUP_SKIPPED=0

# Function to center single-line text in the terminal
print_center() {
    local text="$1"
    local color="$2"
    local term_width=$(tput cols 2>/dev/null || echo 80)
    local padding="$(printf '%0.1s' ' '{1..500})"
    local text_len=${#text}
    local pad_len=$(( (term_width - text_len) / 2 ))
    [[ $pad_len -lt 0 ]] && pad_len=0
    printf "${color}%*.*s%s${NC}\n" 0 "$pad_len" "$padding" "$text"
}

# Dynamically centered ASCII art banner
draw_banner() {
    clear
    local term_width=$(tput cols 2>/dev/null || echo 80)

    # The longest line of this ASCII art is 61 characters
    local max_len=61
    local pad_len=$(( (term_width - max_len) / 2 ))
    [[ $pad_len -lt 0 ]] && pad_len=0

    # Create left margin padding
    local padding=$(printf '%*s' "$pad_len" "")

    echo -e "${RED}"
    # Read ASCII art line by line and prepend left margin
    while IFS= read -r line; do
        echo "${padding}${line}"
    done << 'EOF'


     ·▄▄▄▄  ▄▄▄   ▄▄▄·  ▄▄ •        ▐ ▄ ·▄▄▄▄▄▌   ▄· ▄▌
     ██▪ ██ ▀▄ █·▐█ ▀█ ▐█ ▀ ▪▪     •█▌▐█▐▄▄·██•  ▐█▪██▌
     ▐█· ▐█▌▐▀▀▄ ▄█▀▀█ ▄█ ▀█▄ ▄█▀▄ ▐█▐▐▌██▪ ██▪  ▐█▌▐█▪
     ██. ██ ▐█•█▌▐█ ▪▐▌▐█▄▪▐█▐█▌.▐▌██▐█▌██▌.▐█▌▐▌ ▐█▀·.
     ▀▀▀▀▀• .▀  ▀ ▀  ▀ ·▀▀▀▀  ▀█▄▀▪▀▀ █▪▀▀▀ .▀▀▀   ▀ • 

EOF
    echo -e "${NC}"

    print_center "=== AUTOMATED INSTALLER - RED TEAM TOOLBOX ===" "${WHITE}"
    print_center "Preparing environment to automate your audits (OS Lite)" "${DARK_GRAY}"
    echo ""
}

# ------------------------------------------------------------------------------
# Boot config & SHCHV 2.4" SPI TFT helpers
# ------------------------------------------------------------------------------

# Detect active Raspberry Pi boot config.txt path (Bookworm/Trixie vs legacy)
detect_boot_config() {
    if [ -n "${DRAGONFLY_BOOT_CONFIG:-}" ]; then
        echo "$DRAGONFLY_BOOT_CONFIG"
        return 0
    fi
    if [ -f "/boot/firmware/config.txt" ]; then
        echo "/boot/firmware/config.txt"
    elif [ -f "/boot/config.txt" ]; then
        echo "/boot/config.txt"
    else
        echo "/boot/firmware/config.txt"
    fi
}

# Detect boot overlays directory matching the active config.txt
detect_overlays_dir() {
    if [ -n "${DRAGONFLY_OVERLAYS_DIR:-}" ]; then
        echo "$DRAGONFLY_OVERLAYS_DIR"
        return 0
    fi
    local cfg
    cfg=$(detect_boot_config)
    echo "$(dirname "$cfg")/overlays"
}

# Return default XPT2046/ADS7846 calibration values ("min_x max_x min_y max_y|swap_axes")
touch_defaults_for_rotation() {
    local rotate="${1:-$TFT_DEFAULT_ROTATE}"
    case "$rotate" in
        270) echo "115 3700 3865 155|1" ;;
        90)  echo "3700 115 155 3865|1" ;;
        0)   echo "155 3865 115 3700|0" ;;
        180) echo "3865 155 3700 115|0" ;;
        *)   echo "115 3700 3865 155|1" ;;
    esac
}

# Return 0 if an SPI TFT overlay is configured in config.txt, active in DT, or bound to fbdev
has_tft_overlay_configured() {
    local boot_cfg="${1:-$(detect_boot_config)}"
    local dt_root="${2:-/proc/device-tree}"
    local fb_root="${3:-/sys/class/graphics}"

    if [ -f "$boot_cfg" ] && grep -qE '^[[:space:]]*dtoverlay=(fbtft|tft9341|piscreen|pitft|waveshare32b|ili9341|mipi-dbi-spi)([,[:space:]]|$)' "$boot_cfg" 2>/dev/null; then
        return 0
    fi

    local compat
    for compat in "$dt_root"/soc/spi@*/*/compatible; do
        [ -r "$compat" ] || continue
        case "$(tr '\0' '\n' < "$compat" 2>/dev/null)" in
            *ilitek,ili9340*|*ilitek,ili9341*) return 0 ;;
        esac
    done

    local fbdir
    for fbdir in "$fb_root"/fb[0-9]*; do
        [ -e "$fbdir/name" ] || continue
        case "$(tr -d '\0\r\n' < "$fbdir/name" 2>/dev/null)" in
            fb_ili9340|fb_ili9341) return 0 ;;
        esac
    done

    return 1
}

# Strip the managed DragonFly TFT block from a config.txt file (idempotent)
remove_tft_config_block() {
    local cfg="$1"
    [ -f "$cfg" ] || return 0

    local tmp
    tmp=$(mktemp)
    awk -v start="$TFT_BLOCK_START" -v end="$TFT_BLOCK_END" '
        $0 == start { skip = 1; next }
        $0 == end { skip = 0; next }
        !skip { print }
    ' "$cfg" > "$tmp"

    # Trim extra trailing blank lines while keeping a single newline if non-empty
    awk '
        { lines[NR] = $0 }
        END {
            last = NR
            while (last > 0 && lines[last] ~ /^[[:space:]]*$/) last--
            for (i = 1; i <= last; i++) print lines[i]
        }
    ' "$tmp" > "${tmp}.clean"

    cat "${tmp}.clean" > "$cfg"
    rm -f "$tmp" "${tmp}.clean"
}

# Insert or update the managed SHCHV 2.4" SPI TFT & touch block under [all]
apply_tft_config_block() {
    local cfg="$1"
    local rotate="${2:-$TFT_DEFAULT_ROTATE}"
    local speed="${3:-$TFT_DEFAULT_SPEED}"
    local fps="${4:-$TFT_DEFAULT_FPS}"
    local txbuflen="${5:-$TFT_DEFAULT_TXBUFLEN}"

    case "$rotate" in
        0|90|180|270) ;;
        *)
            echo "Invalid rotation value: $rotate (expected 0, 90, 180, or 270)" >&2
            return 1
            ;;
    esac

    if [ ! -f "$cfg" ]; then
        mkdir -p "$(dirname "$cfg")"
        : > "$cfg"
    fi

    # Create a one-time backup of the original config.txt before modifying
    local backup="${cfg}.dragonfly-tft.bak"
    if [ ! -f "$backup" ]; then
        cp "$cfg" "$backup" 2>/dev/null || true
    fi

    # Remove any previous DragonFly TFT block before re-inserting
    remove_tft_config_block "$cfg"

    # Check whether the last conditional section header is something other than [all]
    local last_section
    last_section=$(awk '/^[[:space:]]*\[[^]]+\][[:space:]]*$/ { gsub(/^[[:space:]]+|[[:space:]]+$/, ""); s = $0 } END { print s }' "$cfg")

    local tmp
    tmp=$(mktemp)
    cat "$cfg" > "$tmp"

    if [ -s "$tmp" ]; then
        echo "" >> "$tmp"
    fi

    if [ -n "$last_section" ] && [ "$last_section" != "[all]" ]; then
        echo "[all]" >> "$tmp"
    fi

    # Empty dtoverlay= lines explicitly reset Raspberry Pi firmware dtparam scope
    # to the base DTB before dtparam=spi=on and after ads7846 parameters.
    # Every directive line stays well below the RPi firmware 98-char limit.
    cat << EOF >> "$tmp"
$TFT_BLOCK_START
dtoverlay=
dtparam=spi=on
dtoverlay=fbtft,spi0-0,ili9340,bgr
dtparam=reset_pin=27,dc_pin=22,rotate=${rotate}
dtparam=speed=${speed},fps=${fps},txbuflen=${txbuflen}
dtoverlay=ads7846,cs=1,penirq=17,penirq_pull=2
dtparam=speed=2000000,xohms=60,pmax=255
dtoverlay=
$TFT_BLOCK_END
EOF

    cat "$tmp" > "$cfg"
    rm -f "$tmp"
}

# Write X11 evdev InputClass configuration exclusively for ADS7846 Touchscreen
write_touch_calibration_conf() {
    local conf_path="$1"
    local calibration="$2"
    local swap_axes="${3:-1}"

    mkdir -p "$(dirname "$conf_path")"
    cat << EOF > "$conf_path"
# Managed by DragonFly installer (SHCHV 2.4" SPI XPT2046/ADS7846 touchscreen)
# Explicitly binds evdev only to ADS7846 so libinput remains active for other devices.
Section "InputClass"
    Identifier      "DragonFly SHCHV 2.4 Touchscreen"
    MatchProduct    "ADS7846 Touchscreen"
    MatchDevicePath "/dev/input/event*"
    Driver          "evdev"
    Option          "Calibration" "${calibration}"
    Option          "SwapAxes" "${swap_axes}"
EndSection
EOF
}

# Write X11 fbdev configuration pointing to the detected (or fallback) TFT framebuffer
write_fbdev_conf() {
    local conf_path="${1:-$FBDEV_CONF_FILE}"
    local fb_root="${2:-/sys/class/graphics}"
    local tft_fb=""
    local fbdir

    for fbdir in "$fb_root"/fb[0-9]*; do
        [ -e "$fbdir/name" ] || continue
        case "$(tr -d '\0\r\n' < "$fbdir/name" 2>/dev/null)" in
            fb_ili9340|fb_ili9341)
                tft_fb=$(basename "$fbdir")
                break
                ;;
        esac
    done

    mkdir -p "$(dirname "$conf_path")"
    cat << EOF > "$conf_path"
Section "Device"
    Identifier "TFT Screen"
    Driver "fbdev"
    Option "fbdev" "/dev/${tft_fb:-fb1}"
EndSection
EOF
}

# Install the TFT framebuffer recovery script, systemd unit, and sudoers entry
install_tft_recovery_assets() {
    # Create/update X11 fbdev configuration for the TFT framebuffer
    print_center "[*] Configuring framebuffer for TFT screen..." "${RED}"
    write_fbdev_conf "$FBDEV_CONF_FILE"

    # Install automatic TFT framebuffer recovery (script + service)
    print_center "[*] Installing automatic TFT recovery..." "${RED}"
    cat << EOF > /usr/local/bin/df-tft-recover.sh
#!/bin/bash
# DragonFly - Ensures the TFT framebuffer and X (fbdev) configuration.
# Generated by install_raspi.sh for user: $TARGET_USER
TARGET_USER="$TARGET_USER"
TARGET_HOME="$TARGET_HOME"
EOF
    cat << 'EOF' >> /usr/local/bin/df-tft-recover.sh
#
# The X fbdev driver only accepts /dev/fbN paths corresponding to a real
# framebuffer in /sys/class/graphics/fbN (it checks the basename against
# sysfs), so the number must be accurate on every boot: the kernel may
# register the TFT as fb0 or fb1 depending on boot timing and HDMI state.
#
# This script:
#   1) locates the TFT framebuffer (name "fb_ili9340" or "fb_ili9341")
#   2) if missing and a TFT DT node exists, reloads the matching fbtft driver
#   3) updates /usr/share/X11/xorg.conf.d/99-fbdev.conf to /dev/fbN
# Runs at boot before the kiosk (df-tft-recover.service) and also before
# startx from ~/.profile.
set -u

CONF=/usr/share/X11/xorg.conf.d/99-fbdev.conf
READY=/run/df-display-ready

log() {
    echo "df-tft-recover: $*" >&2
    timeout 3 logger -t df-tft-recover "$*" 2>/dev/null || true
}

tft_fb() {
    local f name
    for f in /sys/class/graphics/fb[0-9]*; do
        [ -e "$f/name" ] || continue
        name=$(timeout 2 tr -d '\0\r\n' < "$f/name" 2>/dev/null || true)
        case "$name" in
            fb_ili9340|fb_ili9341)
                basename "$f"
                return 0
                ;;
        esac
    done
    return 1
}

detect_tft_module() {
    local compat
    for compat in /proc/device-tree/soc/spi@*/*/compatible; do
        [ -r "$compat" ] || continue
        case "$(tr '\0' '\n' < "$compat" 2>/dev/null)" in
            *ilitek,ili9341*) echo "fb_ili9341"; return 0 ;;
            *ilitek,ili9340*) echo "fb_ili9340"; return 0 ;;
        esac
    done
    return 1
}

# Ensure kiosk autostart in ~/.profile: a power outage can leave the file
# empty (lost write) and startx would not trigger.
PROF="${TARGET_HOME}/.profile"
if [ -d "${TARGET_HOME}" ] && ! grep -qE "Automatically start graphical environment for DragonFly|Iniciar entorno grafico para DragonFly" "$PROF" 2>/dev/null; then
    cat >> "$PROF" <<'EOF3'

# Automatically start graphical environment for DragonFly
if [[ -z $DISPLAY ]] && [[ $(tty) = /dev/tty1 ]]; then
    [ -x /usr/local/bin/df-tft-recover.sh ] && sudo -n /usr/local/bin/df-tft-recover.sh >/dev/null 2>&1 || true
    startx
fi
EOF3
    chown --reference="${TARGET_HOME}" "$PROF" 2>/dev/null || true
    log "autostart block re-inserted into $PROF"
fi

FB=$(tft_fb || true)

# Fast-fail if no SPI TFT Device Tree node is present (avoids stalling boot
# when TFT overlay has not been enabled yet or before first reboot).
TFT_MOD=$(detect_tft_module || true)
if [ -z "${FB:-}" ] && [ -z "${TFT_MOD:-}" ]; then
    log "WARNING: no ILI9340/ILI9341 Device Tree node found (configure TFT overlay in config.txt and reboot)"
    exit 1
fi

# Initial grace period: after boot the driver/udev may take a few seconds.
if [ -z "${FB:-}" ]; then
    for _ in $(seq 1 10); do
        sleep 1
        FB=$(tft_fb || true)
        [ -n "${FB:-}" ] && break
    done
fi

# Plan B: reload the matching fbtft driver up to 3 times.
if [ -z "${FB:-}" ]; then
    TFT_MOD="${TFT_MOD:-fb_ili9340}"
    for attempt in 1 2 3; do
        log "TFT not detected; reloading ${TFT_MOD} driver (attempt $attempt)"
        modprobe -r "$TFT_MOD" >/dev/null 2>&1 || true
        sleep 1
        modprobe -r fbtft >/dev/null 2>&1 || true
        modprobe "$TFT_MOD" >/dev/null 2>&1 || true
        for _ in $(seq 1 10); do
            sleep 1
            FB=$(tft_fb || true)
            [ -n "${FB:-}" ] && break 2
        done
    done
fi

if [ -z "${FB:-}" ]; then
    log "WARNING: could not detect TFT (check hardware/overlay)"
    exit 1
fi

N=${FB#fb}

# Update Xorg config to the current framebuffer number (write the file first,
# then log: logging must never prevent applying the fix).
if ! grep -q "\"/dev/fb$N\"" "$CONF" 2>/dev/null; then
    cat > "$CONF" <<EOF2
Section "Device"
    Identifier "TFT Screen"
    Driver "fbdev"
    Option "fbdev" "/dev/fb$N"
EndSection
EOF2
    log "configured Xorg -> /dev/fb$N"
fi

touch "$READY"
exit 0
EOF
    chmod +x /usr/local/bin/df-tft-recover.sh

    cat << 'EOF' > /etc/systemd/system/df-tft-recover.service
[Unit]
Description=DragonFly - TFT Framebuffer and X (fbdev) config
After=systemd-udevd.service local-fs.target
Before=getty@tty1.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/df-tft-recover.sh
TimeoutStartSec=90

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable df-tft-recover.service > /dev/null 2>&1

    echo "$TARGET_USER ALL=(ALL) NOPASSWD: /usr/local/bin/df-tft-recover.sh" | tee /etc/sudoers.d/020_dragonfly_display > /dev/null
    chmod 0440 /etc/sudoers.d/020_dragonfly_display
}

# Parse xinput_calibrator --output-type xorg.conf.d output into "min_x max_x min_y max_y|swap_axes"
parse_xinput_calibrator_output() {
    local raw_output="$1"
    local fallback_swap="${2:-1}"
    local cal swap

    cal=$(printf '%s\n' "$raw_output" | sed -nE 's/.*Option[[:space:]]+"Calibration"[[:space:]]+"([0-9-]+[[:space:]]+[0-9-]+[[:space:]]+[0-9-]+[[:space:]]+[0-9-]+)".*/\1/p' | tail -n 1)
    swap=$(printf '%s\n' "$raw_output" | sed -nE 's/.*Option[[:space:]]+"SwapAxes"[[:space:]]+"([01])".*/\1/p' | tail -n 1)

    if [ -z "$cal" ]; then
        return 1
    fi
    if [ -z "$swap" ]; then
        swap="$fallback_swap"
    fi
    echo "${cal}|${swap}"
}

# Read current SwapAxes option from existing touch config (defaults to 1)
current_touch_swap_axes() {
    local conf_path="${1:-$TOUCH_CONF_FILE}"
    local swap
    if [ -f "$conf_path" ]; then
        swap=$(sed -nE 's/.*Option[[:space:]]+"SwapAxes"[[:space:]]+"([01])".*/\1/p' "$conf_path" | tail -n 1)
    fi
    echo "${swap:-1}"
}

# 1. Install Dependencies
install_dependencies() {
    print_center "[*] Updating repositories and installing base dependencies..." "${RED}"
    apt-get update -y

    # Adds xserver-xorg, xinit, and x11-xserver-utils for the graphics engine on OS Lite
    # Includes openbox, X11 fonts, fbdev for the TFT screen, evdev/libinput + xinput-calibrator
    # for resistive touch calibration, netifaces, aioquic, and git/openssl
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
        python3 python3-tk python3-serial \
        nmap macchanger aircrack-ng iw ieee-data hostapd dnsmasq iptables tcpdump \
        network-manager bluez rfkill \
        xserver-xorg xinit x11-xserver-utils \
        xserver-xorg-input-libinput xserver-xorg-input-evdev \
        xinput xinput-calibrator \
        openbox xfonts-base xfonts-75dpi xserver-xorg-video-fbdev \
        python3-pil python3-pil.imagetk \
        python3-netifaces python3-aioquic git openssl

    print_center "[+] Dependencies installed successfully." "${GREEN}"
    sleep 2
}

# 2. Configure Composite USB Gadget (Rubber Ducky / Poison)
configure_gadget() {
    print_center "[*] Installing composite USB Gadget engine..." "${RED}"

    cat << EOF > /usr/local/bin/usb_gadget.sh
#!/bin/bash
# DragonFly System - Build USB gadget at boot (generated by installer)
set -u
cd "$PROJECT_DIR" || exit 1
exec /usr/bin/python3 -m dragonfly.core.usb_gadget boot
EOF
    chmod +x /usr/local/bin/usb_gadget.sh

    cat << 'EOF' > /etc/systemd/system/usb_gadget.service
[Unit]
Description=DragonFly USB Gadget (persistent profile)
After=systemd-modules-load.service

[Service]
Type=oneshot
ExecStart=/bin/bash /usr/local/bin/usb_gadget.sh
RemainAfterExit=yes

[Install]
WantedBy=sysinit.target
EOF
    systemctl daemon-reload

    mkdir -p /etc/dragonfly
    [ -f /etc/dragonfly/gadget_profile ] || echo "hid" > /etc/dragonfly/gadget_profile

    print_center "[+] Gadget engine installed. Profiles can be switched live from the app." "${GREEN}"
    sleep 2
}

# 3. Configure SHCHV 2.4" 320x240 SPI TFT Display & XPT2046 Touchscreen
configure_tft_display() {
    local non_interactive="${1:-0}"
    local rotate="${2:-$TFT_DEFAULT_ROTATE}"
    local boot_cfg overlays_dir choice defaults cal swap

    boot_cfg=$(detect_boot_config)
    overlays_dir=$(detect_overlays_dir)

    print_center "[*] Configuring SHCHV 2.4\" 320x240 SPI TFT display & touchscreen..." "${RED}"

    # Verify stock Raspberry Pi OS overlays are available
    if [ ! -f "$overlays_dir/fbtft.dtbo" ] || [ ! -f "$overlays_dir/ads7846.dtbo" ]; then
        print_center "[!] Missing stock overlays in $overlays_dir (fbtft.dtbo / ads7846.dtbo)." "${YELLOW}"
        print_center "[!] Ensure Raspberry Pi OS firmware packages are installed." "${YELLOW}"
        sleep 3
        return 1
    fi

    if [ "$non_interactive" != "1" ]; then
        echo ""
        echo "  Select SHCHV 2.4\" SPI display orientation:"
        echo "    1) Landscape 270 deg (Default - matches standard Pi Zero 2 W mounting)"
        echo "    2) Landscape 90 deg  (Flipped 180 deg)"
        echo "    3) Skip TFT overlay  (Use HDMI or a manually configured display)"
        echo ""
        read -p "  Select an option [1-3, default 1]: " choice
        case "${choice:-1}" in
            1) rotate=270 ;;
            2) rotate=90 ;;
            3)
                TFT_SETUP_SKIPPED=1
                print_center "[!] Skipping SHCHV 2.4\" SPI TFT overlay setup." "${DARK_GRAY}"
                sleep 1
                return 0
                ;;
            *)
                print_center "[!] Unrecognized option; using default rotation (270 deg)." "${YELLOW}"
                rotate=270
                ;;
        esac
    fi

    TFT_SETUP_SKIPPED=0
    apply_tft_config_block "$boot_cfg" "$rotate" "$TFT_DEFAULT_SPEED" "$TFT_DEFAULT_FPS" "$TFT_DEFAULT_TXBUFLEN"

    defaults=$(touch_defaults_for_rotation "$rotate")
    cal="${defaults%|*}"
    swap="${defaults#*|}"
    write_touch_calibration_conf "$TOUCH_CONF_FILE" "$cal" "$swap"

    # Keep Option 4 self-sufficient by ensuring fbdev & boot recovery are installed
    if [ "$non_interactive" != "1" ] || [ "${DRAGONFLY_SKIP_SYSTEM_ASSETS:-0}" != "1" ]; then
        install_tft_recovery_assets
    fi

    print_center "[+] Updated $boot_cfg with fbtft (ILI9340/ILI9341) + ads7846 (rotate=${rotate})." "${GREEN}"
    print_center "[+] Installed X11 evdev touch calibration at $TOUCH_CONF_FILE." "${GREEN}"
    print_center "[*] A reboot is required for Device Tree overlay changes to take effect." "${WHITE}"
    sleep 2
}

# 4. Configure Kiosk Auto-Start and Permissions (Sudoers)
configure_system() {
    print_center "[*] Configuring Kiosk Mode (Openbox + X11)..." "${RED}"

    # 4.1. X11 startup file (.xinitrc)
    cat << EOF > "$TARGET_HOME/.xinitrc"
#!/bin/sh
# Disable power saving and screen blanking
xset -dpms
xset s off
xset s noblank

# Start lightweight window manager in the background
openbox &

# Launch DragonFly directly
cd $PROJECT_DIR
exec sudo /usr/bin/python3 $PROJECT_DIR/raspi.py
EOF

    chown "$TARGET_USER:$TARGET_USER" "$TARGET_HOME/.xinitrc"
    chmod +x "$TARGET_HOME/.xinitrc"

    # 4.2. Configure TFT framebuffer and automatic boot recovery only when a TFT
    # overlay is active/configured; otherwise leave Xorg on default HDMI/DRM output.
    if has_tft_overlay_configured; then
        install_tft_recovery_assets
    elif [ "$TFT_SETUP_SKIPPED" = "1" ]; then
        rm -f "$FBDEV_CONF_FILE"
        if [ -f /etc/systemd/system/df-tft-recover.service ]; then
            systemctl disable df-tft-recover.service >/dev/null 2>&1 || true
        fi
        print_center "[*] No SPI TFT overlay detected; leaving Xorg on default HDMI/DRM output." "${DARK_GRAY}"
    else
        print_center "[*] No SPI TFT overlay detected in config.txt; skipping 99-fbdev.conf to keep HDMI functional." "${YELLOW}"
        print_center "[*] Run Option 4 to configure the SHCHV 2.4\" SPI TFT display." "${WHITE}"
    fi

    # 4.3. Configure console autologin using raspi-config
    print_center "[*] Enabling autologin on tty1..." "${RED}"
    if command -v raspi-config >/dev/null 2>&1; then
        raspi-config nonint do_boot_behaviour B2
    else
        echo -e "${DARK_GRAY}[!] raspi-config not found. Skipping autologin.${NC}"
    fi

    # 4.4. Trigger startx on login from .profile
    PROFILE_FILE="$TARGET_HOME/.profile"
    if ! grep -q "startx" "$PROFILE_FILE" 2>/dev/null; then
        cat << 'EOF' >> "$PROFILE_FILE"

# Automatically start graphical environment for DragonFly
if [[ -z $DISPLAY ]] && [[ $(tty) = /dev/tty1 ]]; then
    [ -x /usr/local/bin/df-tft-recover.sh ] && sudo -n /usr/local/bin/df-tft-recover.sh >/dev/null 2>&1 || true
    startx
fi
EOF
    fi

    # 4.5. Grant execution permissions
    print_center "[*] Granting NOPASSWD execution permissions in sudoers..." "${RED}"
    echo "$TARGET_USER ALL=(ALL) NOPASSWD: /usr/bin/python3 $PROJECT_DIR/raspi.py" | tee /etc/sudoers.d/010_dragonfly > /dev/null
    chmod 0440 /etc/sudoers.d/010_dragonfly

    print_center "[+] Kiosk environment configured successfully." "${GREEN}"
    sleep 2
}

# 5. Clone and install Responder
configure_responder() {
    print_center "[*] Installing and configuring Responder in /opt/Responder..." "${RED}"

    if [ ! -d "/opt/Responder" ]; then
        git clone https://github.com/lgandx/Responder.git /opt/Responder
    else
        print_center "[!] Responder is already cloned. Updating repository..." "${DARK_GRAY}"
        cd /opt/Responder && git pull
    fi

    # Set directory permissions
    chmod -R 755 /opt/Responder

    print_center "[*] Generating SSL certificates for Responder..." "${RED}"
    mkdir -p /opt/Responder/certs

    # Generate SSL key and certificate unattended
    openssl req -x509 -nodes -newkey rsa:2048 \
        -keyout /opt/Responder/certs/responder.key \
        -out /opt/Responder/certs/responder.crt \
        -days 3650 -subj "/CN=DragonFly" 2>/dev/null

    # Set proper permissions so Responder can read them
    chmod 644 /opt/Responder/certs/responder.crt
    chmod 600 /opt/Responder/certs/responder.key

    print_center "[+] Responder configured successfully." "${GREEN}"
    sleep 2
}

# 6. Interactive Touchscreen Calibration (xinput-calibrator)
calibrate_touchscreen() {
    print_center "[*] Starting interactive touchscreen calibration..." "${RED}"

    if ! command -v xinput_calibrator >/dev/null 2>&1 || ! command -v xinput >/dev/null 2>&1; then
        print_center "[*] Installing xinput and xinput-calibrator..." "${YELLOW}"
        apt-get update -y && DEBIAN_FRONTEND=noninteractive apt-get install -y xinput xinput-calibrator
    fi

    if ! grep -qi "ADS7846 Touchscreen" /proc/bus/input/devices 2>/dev/null; then
        print_center "[!] ADS7846 Touchscreen device not detected by the kernel." "${YELLOW}"
        print_center "[!] Run 'Configure SHCHV 2.4\" SPI TFT Display & Touch' and reboot first." "${WHITE}"
        read -p "Press ENTER to return to menu..."
        return 1
    fi

    local cal_output parsed cal swap xauth_file
    local fallback_swap
    fallback_swap=$(current_touch_swap_axes "$TOUCH_CONF_FILE")
    xauth_file="$TARGET_HOME/.Xauthority"

    echo ""
    print_center "[*] Tap the 4 calibration crosshairs shown on the 2.4\" TFT screen..." "${WHITE}"
    echo ""

    if [ -S /tmp/.X11-unix/X0 ]; then
        # Reuse active Xorg session on :0 (works over SSH while kiosk is running)
        if [ -f "$xauth_file" ]; then
            cal_output=$(DISPLAY=:0 XAUTHORITY="$xauth_file" xinput_calibrator \
                --output-type xorg.conf.d \
                --device "ADS7846 Touchscreen" 2>&1)
        else
            cal_output=$(DISPLAY=:0 xinput_calibrator \
                --output-type xorg.conf.d \
                --device "ADS7846 Touchscreen" 2>&1)
        fi
    else
        # No X server running: launch a temporary X11 session on the TFT framebuffer
        if [ -x /usr/local/bin/df-tft-recover.sh ]; then
            /usr/local/bin/df-tft-recover.sh >/dev/null 2>&1 || true
        fi
        local cal_log
        cal_log=$(mktemp)
        xinit /bin/sh -c "xinput_calibrator --output-type xorg.conf.d --device 'ADS7846 Touchscreen' > '$cal_log' 2>&1" -- :0 vt1 >/dev/null 2>&1
        cal_output=$(cat "$cal_log")
        rm -f "$cal_log"
    fi

    parsed=$(parse_xinput_calibrator_output "$cal_output" "$fallback_swap" || true)
    if [ -z "$parsed" ]; then
        print_center "[!] Calibration was cancelled or did not return valid coordinates." "${RED}"
        echo "$cal_output" | tail -n 10
        read -p "Press ENTER to return to menu..."
        return 1
    fi

    cal="${parsed%|*}"
    swap="${parsed#*|}"
    write_touch_calibration_conf "$TOUCH_CONF_FILE" "$cal" "$swap"

    # Apply immediately to active X11 session when available
    if [ -S /tmp/.X11-unix/X0 ]; then
        local min_x max_x min_y max_y
        read -r min_x max_x min_y max_y <<< "$cal"
        if [ -f "$xauth_file" ]; then
            DISPLAY=:0 XAUTHORITY="$xauth_file" xinput set-prop "ADS7846 Touchscreen" "Evdev Axis Calibration" "$min_x" "$max_x" "$min_y" "$max_y" >/dev/null 2>&1 || true
            DISPLAY=:0 XAUTHORITY="$xauth_file" xinput set-prop "ADS7846 Touchscreen" "Evdev Axes Swap" "$swap" >/dev/null 2>&1 || true
        else
            DISPLAY=:0 xinput set-prop "ADS7846 Touchscreen" "Evdev Axis Calibration" "$min_x" "$max_x" "$min_y" "$max_y" >/dev/null 2>&1 || true
            DISPLAY=:0 xinput set-prop "ADS7846 Touchscreen" "Evdev Axes Swap" "$swap" >/dev/null 2>&1 || true
        fi
    fi

    print_center "[+] Touchscreen calibration saved to $TOUCH_CONF_FILE" "${GREEN}"
    print_center "    Calibration=\"${cal}\"  SwapAxes=\"${swap}\"" "${WHITE}"
    read -p "Press ENTER to continue..."
}

# 7. Function to completely remove the installation
remove_installation() {
    print_center "[*] STARTING DRAGONFLY UNINSTALLATION..." "${RED}"

    # 7.1 Remove Responder
    if [ -d "/opt/Responder" ]; then
        rm -rf /opt/Responder
        print_center "[-] Directory /opt/Responder removed." "${DARK_GRAY}"
    fi

    # 7.2 Remove gadget script and clean it from sysfs
    if [ -f "/usr/local/bin/usb_gadget.sh" ]; then
        rm -f /usr/local/bin/usb_gadget.sh
        print_center "[-] USB Gadget script removed." "${DARK_GRAY}"
    fi
    for GADGET_DIR in /sys/kernel/config/usb_gadget/g1 /sys/kernel/config/usb_gadget/dragonfly; do
        if [ -d "$GADGET_DIR" ]; then
            echo "" > "$GADGET_DIR/UDC" 2>/dev/null
            sleep 1
            rm -rf "$GADGET_DIR"
        fi
    done
    if [ -f /etc/systemd/system/usb_gadget.service ]; then
        systemctl disable usb_gadget.service 2>/dev/null
        rm -f /etc/systemd/system/usb_gadget.service
        systemctl daemon-reload
        print_center "[-] Service usb_gadget removed." "${DARK_GRAY}"
    fi
    rm -f /etc/dragonfly/gadget_profile

    # 7.3 Clean up Kiosk, X11, and SHCHV 2.4" TFT configurations
    rm -f "$TARGET_HOME/.xinitrc"
    rm -f "$FBDEV_CONF_FILE"
    if [ -f "$TOUCH_CONF_FILE" ]; then
        rm -f "$TOUCH_CONF_FILE"
        print_center "[-] Touchscreen calibration removed ($TOUCH_CONF_FILE)." "${DARK_GRAY}"
    fi

    local boot_cfg tft_removed=0
    boot_cfg=$(detect_boot_config)
    if [ -f "$boot_cfg" ] && grep -qF "$TFT_BLOCK_START" "$boot_cfg" 2>/dev/null; then
        remove_tft_config_block "$boot_cfg"
        tft_removed=1
        print_center "[-] DragonFly TFT overlay block removed from $boot_cfg." "${DARK_GRAY}"
    fi

    # 7.3b Remove automatic TFT recovery
    if [ -f /etc/systemd/system/df-tft-recover.service ]; then
        systemctl disable df-tft-recover.service 2>/dev/null
        rm -f /etc/systemd/system/df-tft-recover.service
        systemctl daemon-reload
    fi
    rm -f /usr/local/bin/df-tft-recover.sh
    rm -f /run/df-display-ready

    # 7.4 Clean autostart from .profile
    PROFILE_FILE="$TARGET_HOME/.profile"
    if [ -f "$PROFILE_FILE" ]; then
        # Remove the exact 5-line DragonFly autostart block from .profile
        awk '/# (Automatically start graphical environment for DragonFly|Iniciar entorno grafico para DragonFly)/{skip=4; next} skip>0{skip--; next} 1' "$PROFILE_FILE" > "${PROFILE_FILE}.tmp" && mv "${PROFILE_FILE}.tmp" "$PROFILE_FILE"
        chown "$TARGET_USER:$TARGET_USER" "$PROFILE_FILE"
        print_center "[-] Auto-start configurations cleaned from .profile." "${DARK_GRAY}"
    fi

    # 7.5 Remove sudoers configuration
    if [ -f "/etc/sudoers.d/010_dragonfly" ]; then
        rm -f /etc/sudoers.d/010_dragonfly
        print_center "[-] Sudoers exceptions removed." "${DARK_GRAY}"
    fi
    rm -f /etc/sudoers.d/020_dragonfly_display

    print_center "[+] SYSTEM CLEANED." "${GREEN}"
    if [ "$tft_removed" = "1" ]; then
        print_center "[*] Reboot the Raspberry Pi to unload the TFT and touchscreen overlays." "${WHITE}"
    fi
    print_center "Note: Dependencies installed via APT were kept to avoid breaking other OS utilities." "${WHITE}"
    sleep 3
}

# Centered interactive menu
main_menu() {
    if [ "$EUID" -ne 0 ]; then
        echo -e "${RED}Please run this script as root (sudo ./installers/install_raspi.sh)${NC}"
        exit 1
    fi

    while true; do
        draw_banner

        # Visually centered options using left margin padding
        local term_width=$(tput cols 2>/dev/null || echo 80)
        local menu_width=56
        local pad_len=$(( (term_width - menu_width) / 2 ))
        [[ $pad_len -lt 0 ]] && pad_len=0
        local padding=$(printf '%*s' "$pad_len" "")

        echo "${padding}1) Full Installation (All-in-One OS Lite)"
        echo "${padding}2) Install Dependencies Only (APT + X11)"
        echo "${padding}3) Configure USB Gadget Only"
        echo "${padding}4) Configure SHCHV 2.4\" SPI TFT Display & Touch Only"
        echo "${padding}5) Configure Kiosk Environment & Sudoers Only"
        echo "${padding}6) Install and Configure Responder"
        echo "${padding}7) Calibrate Touchscreen (xinput-calibrator)"
        echo "${padding}8) Remove Full Installation (Uninstall)"
        echo "${padding}9) Exit"
        echo ""

        # Keep the prompt uncentered so the user can type naturally
        read -p "${padding}Select an option [1-9]: " option

        case $option in
            1)
                install_dependencies
                configure_gadget
                configure_tft_display
                configure_system
                configure_responder
                print_center "INSTALLATION COMPLETED SUCCESSFULLY!" "${GREEN}"
                echo ""
                print_center "Rebooting the Raspberry Pi is required to activate the TFT display." "${WHITE}"
                read -p "Press ENTER to continue..."
                break
                ;;
            2)
                install_dependencies
                ;;
            3)
                configure_gadget
                ;;
            4)
                configure_tft_display
                ;;
            5)
                configure_system
                ;;
            6)
                configure_responder
                ;;
            7)
                calibrate_touchscreen
                ;;
            8)
                remove_installation
                ;;
            9)
                echo ""
                print_center "Exiting..." "${DARK_GRAY}"
                exit 0
                ;;
            *)
                echo ""
                print_center "Invalid option." "${RED}"
                sleep 1
                ;;
        esac
    done
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main_menu
fi
