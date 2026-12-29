#!/bin/bash

# ==============================================================
# DRAGON FLY SYSTEM - UNIVERSAL INSTALLER FOR DESKTOP.PY
# Support: Kali, Parrot, Debian, Ubuntu, Arch Linux, Fedora
# ==============================================================

# Colors (Dark Red Theme & UI)
RED='\033[0;31m'
DARK_RED='\033[38;5;88m'
DARK_GRAY='\033[1;30m'
WHITE='\033[1;37m'
GREEN='\033[0;32m'
NC='\033[0m'
BOLD='\033[1m'

# Check root privileges
if [ "$EUID" -ne 0 ]; then
  echo -e "${RED}[!] Please run this installer as root (sudo ./install_desktop.sh)${NC}"
  exit 1
fi

# Installation directory
INSTALL_DIR="/opt/dragonfly_desktop"
BIN_PATH="/usr/local/bin/dragonfly-gui"
PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)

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
    
    print_center "=== DESKTOP UI INSTALLER - RED TEAM TOOLBOX ===" "${WHITE}"
    print_center "Universal Installer (Kali, Parrot, Debian, Arch, Fedora)" "${DARK_GRAY}"
    echo ""
}

# OS auto-detection function
detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
        OS_LIKE=$ID_LIKE
    else
        print_center "[!] Could not detect the operating system." "${RED}"
        exit 1
    fi
}

# Function to install system dependencies
install_dependencies() {
    detect_os
    echo ""
    print_center "[*] Detected system: ${OS} ${OS_LIKE}" "${DARK_RED}"
    print_center "[*] Installing system dependencies..." "${DARK_RED}"

    if [[ "$OS" == "kali" || "$OS" == "parrot" || "$OS" == "debian" || "$OS" == "ubuntu" || "$OS_LIKE" == *"debian"* || "$OS_LIKE" == *"ubuntu"* ]]; then
        apt-get update
        apt-get install -y python3 python3-pip python3-tk python3-venv nmap macchanger aircrack-ng iw ieee-data hostapd dnsmasq net-tools iptables bluez x11-xserver-utils
        
    elif [[ "$OS" == "arch" || "$OS_LIKE" == *"arch"* || "$OS" == "manjaro" ]]; then
        pacman -Sy --noconfirm python python-pip tk nmap macchanger aircrack-ng iw hostapd dnsmasq net-tools iptables-nft bluez bluez-utils xorg-xhost
        
    elif [[ "$OS" == "fedora" || "$OS_LIKE" == *"fedora"* ]]; then
        dnf install -y python3 python3-pip python3-tkinter nmap macchanger aircrack-ng iw hostapd dnsmasq net-tools iptables bluez xhost
        
    else
        print_center "[!] Operating system is not automatically supported." "${RED}"
        print_center "Please install dependencies manually." "${RED}"
        exit 1
    fi
}

# Main installation function
install_dragonfly() {
    install_dependencies

    print_center "[*] Setting up installation directory at $INSTALL_DIR..." "${DARK_RED}"
    mkdir -p "$INSTALL_DIR"
    cp -r "$PROJECT_DIR"/* "$INSTALL_DIR/"

    print_center "[*] Setting up Python Virtual Environment (VENV)..." "${DARK_RED}"
    cd "$INSTALL_DIR"
    python3 -m venv venv
    source venv/bin/activate

    print_center "[*] Installing Python dependencies (CustomTkinter, PySerial)..." "${DARK_RED}"
    pip install --upgrade pip
    pip install customtkinter pyserial

    print_center "[*] Creating global executable..." "${DARK_RED}"
    cat << 'EOF' > "$BIN_PATH"
#!/bin/bash
# Launch script with Wayland/X11 support as Root
if [ "$EUID" -ne 0 ]; then
  echo "Please run the tool as root: sudo dragonfly-gui"
  exit
fi

# Allow root to use the current user's display
xhost +SI:localuser:root > /dev/null 2>&1
export DISPLAY=${DISPLAY:-:0}

cd /opt/dragonfly_desktop
source venv/bin/activate
python3 desktop.py

# Revoke display permissions on exit
xhost -SI:localuser:root > /dev/null 2>&1
EOF

    chmod +x "$BIN_PATH"
    
    echo ""
    print_center "[+] Installation completed successfully." "${GREEN}"
    print_center "To launch the interface, run: sudo dragonfly-gui" "${WHITE}"
    echo ""
    read -p "Press ENTER to continue..."
}

# Uninstallation function
uninstall_dragonfly() {
    echo ""
    print_center "[*] STARTING DRAGONFLY DESKTOP UNINSTALLATION..." "${RED}"
    
    if [ -d "$INSTALL_DIR" ]; then
        rm -rf "$INSTALL_DIR"
        print_center "[-] Directory $INSTALL_DIR removed." "${DARK_GRAY}"
    fi
    
    if [ -f "$BIN_PATH" ]; then
        rm -f "$BIN_PATH"
        print_center "[-] Executable $BIN_PATH removed." "${DARK_GRAY}"
    fi

    echo ""
    print_center "[+] Uninstallation completed." "${GREEN}"
    echo ""
    read -p "Press ENTER to continue..."
}

# ==========================================
# INTERACTIVE MENU
# ==========================================
main_menu() {
    while true; do
        draw_banner
        
        # Visually centered options using left margin padding
        local term_width=$(tput cols 2>/dev/null || echo 80)
        local menu_width=58
        local pad_len=$(( (term_width - menu_width) / 2 ))
        [[ $pad_len -lt 0 ]] && pad_len=0
        local padding=$(printf '%*s' "$pad_len" "")

        echo "${padding}1) Install DragonFly Desktop (Auto-detect OS)"
        echo "${padding}2) Uninstall DragonFly Desktop"
        echo "${padding}3) Exit"
        echo ""
        
        # Keep the prompt uncentered so the user can type naturally
        read -p "${padding}Select an option [1-3]: " option

        case $option in
            1)
                install_dragonfly
                ;;
            2)
                uninstall_dragonfly
                ;;
            3)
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

main_menu
