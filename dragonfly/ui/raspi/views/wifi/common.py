"""
dragonfly/ui/raspi/views/wifi/common.py - Shared helpers & task constants for WiFi flows.
"""

from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable, Iterable, Optional

from dragonfly.ui.raspi.task_coordinator import RES_WIFI_RF
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MONO,
    SAFE_PAD_X,
)
from dragonfly.ui.raspi.widgets import InfoCard

TASK_WIFI_AUDIT = "wifi_audit"
TASK_WIFI_CLIENTS = "wifi_clients"
TASK_WIFI_HANDSHAKE = "wifi_handshake"
TASK_WIFI_EVIL = "wifi_evil_twin"
TASK_WIFI_INTERNET = "wifi_evil_internet"
TASK_WIFI_DEAUTH = "wifi_deauth"
TASK_WIFI_PREP = "wifi_prep"


def signal_bars_for_dbm(dbm) -> int:
    """Maps dBm strength to 1..4 signal bars for IconRegistry('sig_N')."""
    if dbm is None:
        return 1
    try:
        v = int(dbm)
    except (TypeError, ValueError):
        return 1
    if v >= -55:
        return 4
    if v >= -68:
        return 3
    if v >= -80:
        return 2
    return 1


def group_dual_band_pairs(networks: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict]]:
    """Groups scanned APs sharing ESSID across distinct channels into dual-band pairs."""
    groups: dict[str, list[dict]] = {}
    for net in networks or []:
        key = str(net.get("essid") or "").lower()
        groups.setdefault(key, []).append(net)

    dual_pairs: list[tuple[dict, dict]] = []
    singles: list[dict] = []
    used: set[str] = set()
    for items in groups.values():
        if len(items) >= 2:
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    if items[i].get("ch") != items[j].get("ch"):
                        dual_pairs.append((items[i], items[j]))
                        used.add(str(items[i].get("bssid")))
                        used.add(str(items[j].get("bssid")))
        for item in items:
            if str(item.get("bssid")) not in used:
                singles.append(item)
    return dual_pairs, singles


def show_progress_screen(
    view,
    title: str,
    heading: str,
    detail: str,
    *,
    on_back: Callable[[], None],
    step_pill: Optional[str] = None,
    back_locked: bool = True,
    stripe: str = COLOR_ACCENT_STEEL,
):
    """Standard non-scrolling progress screen during monitor setup or RF scans."""
    shell, token = view.mount_shell(
        title=title,
        on_back=on_back,
        back_locked=back_locked,
        right_pill=step_pill or "WAIT",
        scrollable=False,
        show_active_task_pill=False,
    )
    card = InfoCard(shell.content, title="IN PROGRESS", stripe=stripe)
    card.pack(fill="x", padx=SAFE_PAD_X, pady=(10, 6))
    tk.Label(
        card.body,
        text=heading,
        bg=COLOR_BG_CARD,
        fg=COLOR_TEXT_PRIMARY,
        font=FONT_BODY_B,
        anchor="w",
        wraplength=274,
    ).pack(fill="x")
    tk.Label(
        card.body,
        text=detail,
        bg=COLOR_BG_CARD,
        fg=COLOR_TEXT_SECONDARY,
        font=FONT_MONO,
        anchor="w",
        justify="left",
        wraplength=274,
    ).pack(fill="x", pady=(3, 0))
    return shell, token


def show_wifi_error(view, title: str, exc, on_back: Callable[[], None]):
    """Displays a worker exception safely on the UI thread without deadlocking."""
    message = str(exc) or "Unknown wireless error."
    view.write_console(f"[!] {title}: {message}")
    view.run_on_ui(
        lambda: view.mount_message_screen(
            title=title[:18],
            heading=title,
            body=message,
            on_back=on_back,
            stripe=COLOR_ACCENT_CRIMSON,
        )
    )


def restore_wifi_async(
    view,
    mon_ifaces: Iterable[Optional[str]],
    *,
    release_task_ids: Iterable[str] = (),
    on_done: Optional[Callable[[], None]] = None,
):
    """Disables monitor mode and restores NetworkManager off the Tk thread."""
    mons = [m for m in mon_ifaces if m]
    view.write_console("[*] Stopping monitor mode and restoring network...")

    def _worker():
        try:
            if mons:
                view.services.wifi.restore_wifi_system(mons if len(mons) > 1 else mons[0])
        except Exception as exc:
            view.write_console(f"[!] Error restoring WiFi: {exc}")
        finally:
            for tid in release_task_ids:
                view.tasks.release(tid)
            view.app.refresh_hud_now()
            if callable(on_done):
                view.run_on_ui(on_done)

    threading.Thread(target=_worker, daemon=True).start()


def wifi_rf_blocked(view, ignore_task_id: Optional[str] = None) -> bool:
    return view.tasks.check_conflict({RES_WIFI_RF}, ignore_task_id=ignore_task_id) is not None
