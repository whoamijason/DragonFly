"""
ducky_logic.py - Module for executing Rubber Ducky payloads via USB Gadget HID.
Works by writing keyboard HID reports directly to /dev/hidg0.
Requires the g_hid/libcomposite gadget module to be loaded and the HID device to exist.
"""

import os
import time

# Key mapping to HID usage codes (Keyboard/Keypad Page, 0x07)
# Based on the USB HID Usage Tables specification
HID_KEY_CODES = {
    'a': 0x04, 'b': 0x05, 'c': 0x06, 'd': 0x07, 'e': 0x08, 'f': 0x09, 'g': 0x0a,
    'h': 0x0b, 'i': 0x0c, 'j': 0x0d, 'k': 0x0e, 'l': 0x0f, 'm': 0x10, 'n': 0x11,
    'o': 0x12, 'p': 0x13, 'q': 0x14, 'r': 0x15, 's': 0x16, 't': 0x17, 'u': 0x18,
    'v': 0x19, 'w': 0x1a, 'x': 0x1b, 'y': 0x1c, 'z': 0x1d,
    '1': 0x1e, '2': 0x1f, '3': 0x20, '4': 0x21, '5': 0x22, '6': 0x23, '7': 0x24,
    '8': 0x25, '9': 0x26, '0': 0x27,
    'enter': 0x28, 'esc': 0x29, 'backspace': 0x2a, 'tab': 0x2b, 'space': 0x2c, ' ': 0x2c,
    '-': 0x2d, '=': 0x2e, '[': 0x2f, ']': 0x30, '\\': 0x31, ';': 0x33, "'": 0x34,
    '`': 0x35, ',': 0x36, '.': 0x37, '/': 0x38,
    'capslock': 0x39, 'f1': 0x3a, 'f2': 0x3b, 'f3': 0x3c, 'f4': 0x3d, 'f5': 0x3e,
    'f6': 0x3f, 'f7': 0x40, 'f8': 0x41, 'f9': 0x42, 'f10': 0x43, 'f11': 0x44,
    'f12': 0x45, 'printscreen': 0x46, 'scrolllock': 0x47, 'pause': 0x48,
    'insert': 0x49, 'home': 0x4a, 'pageup': 0x4b, 'delete': 0x4c, 'end': 0x4d,
    'pagedown': 0x4e, 'right': 0x4f, 'left': 0x50, 'down': 0x51, 'up': 0x52,
    'numlock': 0x53, 'kp/': 0x54, 'kp*': 0x55, 'kp-': 0x56, 'kp+': 0x57,
    'kpenter': 0x58, 'kp1': 0x59, 'kp2': 0x5a, 'kp3': 0x5b, 'kp4': 0x5c,
    'kp5': 0x5d, 'kp6': 0x5e, 'kp7': 0x5f, 'kp8': 0x60, 'kp9': 0x61, 'kp0': 0x62,
    'kp.': 0x63, 'application': 0x65, 'power': 0x66, 'kp=': 0x67,
    'f13': 0x68, 'f14': 0x69, 'f15': 0x6a, 'f16': 0x6b, 'f17': 0x6c,
    'f18': 0x6d, 'f19': 0x6e, 'f20': 0x6f, 'f21': 0x70, 'f22': 0x71,
    'f23': 0x72, 'f24': 0x73,
    '102nd': 0x64,
    # Modifiers
    'leftctrl': 0xe0, 'leftshift': 0xe1, 'leftalt': 0xe2, 'leftgui': 0xe3,
    'rightctrl': 0xe4, 'rightshift': 0xe5, 'rightalt': 0xe6, 'rightgui': 0xe7,
}

# Full shift mapping for US (English) layout
SHIFT_CHARS_US = {
    '~': '`', '!': '1', '@': '2', '#': '3', '$': '4', '%': '5',
    '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
    '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\',
    ':': ';', '"': "'", '<': ',', '>': '.', '?': '/'
}

# Complete mapping for Spanish (Spain - ISO) keyboard layout
# Format: 'char': (modifier_mask, 'physical_us_key', is_dead_key)
# Modifiers: 0 = None, 2 = Left Shift, 64 = AltGr (Right Alt)
LAYOUT_ES = {
    # Lowercase letters and digits (no modifier)
    **{chr(c): (0, chr(c), False) for c in range(97, 123) if chr(c) != 'ñ'},
    'ñ': (0, ';', False), ' ': (0, 'space', False),
    '1': (0, '1', False), '2': (0, '2', False), '3': (0, '3', False),
    '4': (0, '4', False), '5': (0, '5', False), '6': (0, '6', False),
    '7': (0, '7', False), '8': (0, '8', False), '9': (0, '9', False), '0': (0, '0', False),

    # Direct symbols
    "'": (0, '-', False),
    '¡': (0, '=', False),
    '`': (0, '[', True),    # Dead key (grave accent)
    '+': (0, ']', False),
    'ç': (0, '\\', False),
    '´': (0, "'", True),    # Dead key (acute accent)
    ',': (0, ',', False),
    '.': (0, '.', False),
    '-': (0, '/', False),
    '<': (0, '102nd', False),  # ISO-exclusive key
    'º': (0, '`', False),

    # Shifted symbols (Mask 2)
    '!': (2, '1', False),
    '"': (2, '2', False),
    '·': (2, '3', False),
    '$': (2, '4', False),
    '%': (2, '5', False),
    '&': (2, '6', False),
    '/': (2, '7', False),
    '(': (2, '8', False),
    ')': (2, '9', False),
    '=': (2, '0', False),
    '?': (2, '-', False),
    '¿': (2, '=', False),
    '^': (2, '[', True),    # Dead key (circumflex)
    '*': (2, ']', False),
    'Ç': (2, '\\', False),
    'Ñ': (2, ';', False),
    '¨': (2, "'", True),    # Dead key (diaeresis)
    ';': (2, ',', False),
    ':': (2, '.', False),
    '_': (2, '/', False),
    '>': (2, '102nd', False),
    'ª': (2, '`', False),

    # AltGr symbols (Mask 64)
    '|': (64, '1', False),
    '@': (64, '2', False),
    '#': (64, '3', False),
    '~': (64, '4', True),   # Dead key (tilde)
    '€': (64, 'e', False),
    '[': (64, '[', False),
    ']': (64, ']', False),
    '{': (64, "'", False),
    '}': (64, '\\', False),
    '\\': (64, '`', False),
}

# Dynamically add uppercase letters to ES layout
for c in range(65, 91):
    if chr(c) != 'Ñ':
        LAYOUT_ES[chr(c)] = (2, chr(c).lower(), False)

# Common key aliases
ALIASES = {
    'gui': 'leftgui', 'windows': 'leftgui', 'win': 'leftgui',
    'ctrl': 'leftctrl', 'control': 'leftctrl',
    'alt': 'leftalt',
    'shift': 'leftshift',
    'enter': 'enter', 'return': 'enter',
    'esc': 'esc', 'escape': 'esc',
    'tab': 'tab',
    'up': 'up', 'down': 'down', 'left': 'left', 'right': 'right',
    'space': 'space',
    'backspace': 'backspace', 'del': 'delete',
    'caps': 'capslock',
    'print': 'printscreen', 'prtsc': 'printscreen',
    'ins': 'insert',
    'pgup': 'pageup', 'pgdn': 'pagedown',
    'home': 'home', 'end': 'end',
}

HID_DEVICE = "/dev/hidg0"


def send_hid_report(modifier, key):
    """Sends an 8-byte keyboard HID report."""
    report = bytes([modifier, 0, key, 0, 0, 0, 0, 0])
    try:
        with open(HID_DEVICE, 'wb') as fd:
            fd.write(report)

            # CRITICAL DELAY: Gives the host time for USB polling
            time.sleep(0.015)

            # Send empty report to release key
            fd.write(b'\x00' * 8)
    except Exception as e:
        print(f"[!] Error writing to {HID_DEVICE}: {e}")
        raise


def press_key(key_str):
    """Presses a single key (without modifiers)."""
    key_str = key_str.lower()
    if key_str in ALIASES:
        key_str = ALIASES[key_str]
    if key_str not in HID_KEY_CODES:
        print(f"[!] Unmapped key: {key_str}")
        return
    code = HID_KEY_CODES[key_str]
    # If it is a modifier (code >= 0xE0), handle it as a modifier bit
    if code >= 0xE0:
        mod_bit = 1 << (code - 0xE0)
        send_hid_report(mod_bit, 0)
    else:
        send_hid_report(0, code)


def press_combo(modifier, key):
    """Presses a modifier + key combination (e.g., GUI + r)."""
    mod_str = modifier.lower()
    if mod_str in ALIASES:
        mod_str = ALIASES[mod_str]
    key_str = key.lower()
    if key_str in ALIASES:
        key_str = ALIASES[key_str]
    if mod_str not in HID_KEY_CODES or HID_KEY_CODES[mod_str] < 0xE0:
        print(f"[!] Invalid modifier: {modifier}")
        return
    if key_str not in HID_KEY_CODES:
        print(f"[!] Unmapped key: {key}")
        return
    mod_code = HID_KEY_CODES[mod_str]
    mod_bit = 1 << (mod_code - 0xE0)
    key_code = HID_KEY_CODES[key_str]
    send_hid_report(mod_bit, key_code)


def write_text(text, layout="us"):
    """Types text ensuring multi-language, AltGr, and dead-key compatibility."""
    for char in text:
        if layout == "es" and char in LAYOUT_ES:
            mod_mask, key_name, is_dead_key = LAYOUT_ES[char]
            key_code = HID_KEY_CODES[key_name]

            # Send the key with the required modifier (Shift = 2, AltGr = 64)
            send_hid_report(mod_mask, key_code)

            # If it is a dead key (~, ^, ´, `), follow with space to output it
            if is_dead_key:
                send_hid_report(0, HID_KEY_CODES['space'])

        else:
            # US layout logic (default)
            if char.isupper():
                send_hid_report(2, HID_KEY_CODES[char.lower()])
            elif char in SHIFT_CHARS_US:
                base_char = SHIFT_CHARS_US[char]
                send_hid_report(2, HID_KEY_CODES[base_char])
            else:
                if char in HID_KEY_CODES:
                    send_hid_report(0, HID_KEY_CODES[char])
                else:
                    print(f"[!] Unsupported character: {char}")


def execute_ducky_script(file_path, layout="us"):
    """Reads and executes a Rubber Ducky script by writing to /dev/hidg0."""
    if not os.path.exists(HID_DEVICE):
        raise FileNotFoundError(
            f"HID device {HID_DEVICE} not found. Make sure the USB HID gadget is configured."
        )

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception as e:
        print(f"[!] Error reading file: {e}")
        return

    print(f"\n[+] Starting payload: {os.path.basename(file_path)}")
    print("[!] You have 2 seconds to place the cursor...")
    time.sleep(2)

    for line in lines:
        line = line.strip()
        if not line or line.upper().startswith("REM"):
            continue

        parts = line.split(maxsplit=1)
        command = parts[0].upper()
        argument = parts[1] if len(parts) > 1 else ""

        if command == "STRING":
            print(f"  [>] Typing: {argument}")
            write_text(argument, layout=layout)

        elif command == "DELAY":
            try:
                ms = int(argument)
                print(f"  [~] Waiting {ms}ms...")
                time.sleep(ms / 1000.0)
            except ValueError:
                print(f"[!] Invalid DELAY: {argument}")

        elif " " in line:
            # Contains a space and is neither STRING nor DELAY -> key combo (e.g., GUI r, CTRL c)
            mod, key = line.split(maxsplit=1)
            print(f"  [*] Key combo: {mod} + {key}")
            press_combo(mod, key)

        else:
            # No spaces -> standalone key (ENTER, GUI, F11, a, etc.)
            print(f"  [*] Pressing key: {command}")
            press_key(command)

    print("[#] Payload completed successfully.\n")


def menu(Menu, PythonAction):
    """Menu helper for UI integration (kept for compatibility)."""
    menu_d = Menu("MY PAYLOADS")
    folder = "payloads"
    if not os.path.exists(folder):
        os.makedirs(folder)
    files = [f for f in os.listdir(folder) if f.endswith(".txt")]
    for filename in files:
        path = os.path.join(folder, filename)
        menu_d.add_option(f"{filename}", PythonAction("Executing...", execute_ducky_script, path))
    return menu_d
