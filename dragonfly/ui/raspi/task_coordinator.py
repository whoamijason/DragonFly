"""
dragonfly/ui/raspi/task_coordinator.py - Global operation lock & resource conflict guard.

Prevents human errors on the Raspberry Pi Zero 2 WH (512 MB RAM, 2.4" resistive TFT):
- Blocks concurrent heavy scans (OOM prevention).
- Blocks hardware/service collisions (e.g., Evil Twin vs PoisonTap dnsmasq/iptables,
  USB OTG hot-swap vs Ducky/Poison/ESP32, MAC change vs active WiFi RF on same radio).
- Tracks active tasks so the TopBar/Home always expose a one-tap return to control/stop them.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional


# Canonical resource tags used across DragonFly Raspi modules:
RES_CPU_HEAVY = "cpu_heavy"      # Nmap, aircrack-ng .cap analysis, intensive scans
RES_NET_ACTIVE = "net_active"    # Active network scanning/probing
RES_NET_MGMT = "net_mgmt"        # nmcli connect/scan
RES_WIFI_RF = "wifi_rf"          # Monitor mode, airodump, aireplay, hostapd
RES_IPTABLES = "iptables"        # Global iptables NAT/filter mutations
RES_DNSMASQ = "dnsmasq"          # Local dnsmasq instances (Evil Twin / PoisonTap)
RES_USB_OTG = "usb_otg"          # configfs / dr_mode gadget transitions
RES_USB_HID = "usb_hid"          # /dev/hidg0 Rubber Ducky injection
RES_USB_NET = "usb_net"          # usb0 PoisonTap / Responder
RES_SERIAL_USB = "serial_usb"    # ESP32 / CC1101 USB serial
RES_BT = "bluetooth"             # bluetoothctl scan/pair
RES_POWER = "system_power"       # Reboot / poweroff / self-destruct


def iface_resource(iface: str) -> str:
    """Returns a normalized resource lock identifier for a network interface."""
    return f"iface:{(iface or '').strip()}"


# Cross-resource incompatibility rules (symmetric expansion applied at lookup time).
# Two tasks conflict if they share ANY exact resource tag OR if a resource from one
# appears in the incompatible set of a resource held by the other.
_CROSS_CONFLICTS: dict[str, set[str]] = {
    RES_USB_OTG: {RES_USB_HID, RES_USB_NET, RES_SERIAL_USB},
    RES_WIFI_RF: {RES_NET_MGMT},
    RES_POWER: {
        RES_CPU_HEAVY, RES_NET_ACTIVE, RES_NET_MGMT, RES_WIFI_RF,
        RES_IPTABLES, RES_DNSMASQ, RES_USB_OTG, RES_USB_HID,
        RES_USB_NET, RES_SERIAL_USB, RES_BT,
    },
}


def _resources_conflict(res_a: set[str], res_b: set[str]) -> set[str]:
    """Returns the set of conflicting resource identifiers between two resource sets."""
    overlap = set(res_a & res_b)
    for ra in res_a:
        incompat = _CROSS_CONFLICTS.get(ra)
        if incompat:
            overlap.update(res_b & incompat)
    for rb in res_b:
        incompat = _CROSS_CONFLICTS.get(rb)
        if incompat:
            overlap.update(res_a & incompat)
    return overlap


@dataclass
class TaskHandle:
    """Represents one active or transitional task registered in the coordinator."""
    task_id: str
    label: str
    short_label: str
    module_key: str
    resources: set[str] = field(default_factory=set)
    stop_fn: Optional[Callable[[], None]] = None
    open_fn: Optional[Callable[[], None]] = None
    cancellable: bool = True
    atomic: bool = False  # True during hardware transitions where Back must be locked
    show_in_topbar: bool = True  # False for wizard setup / pre-scans / transient atomic locks
    started_at: float = field(default_factory=time.monotonic)
    status_text: str = "Running..."
    meta: dict = field(default_factory=dict)

    @property
    def elapsed_seconds(self) -> int:
        return max(0, int(time.monotonic() - self.started_at))

    @property
    def elapsed_mmss(self) -> str:
        secs = self.elapsed_seconds
        return f"{secs // 60:02d}:{secs % 60:02d}"


@dataclass
class AcquireResult:
    """Outcome of attempting to acquire a task lock."""
    ok: bool
    handle: Optional[TaskHandle] = None
    conflict_task: Optional[TaskHandle] = None
    conflict_resources: set[str] = field(default_factory=set)
    message: str = ""


class TaskCoordinator:
    """
    Thread-safe registry and conflict arbitrator for active DragonFly operations.
    """

    def __init__(self, on_change: Optional[Callable[[], None]] = None):
        self._lock = threading.RLock()
        self._tasks: dict[str, TaskHandle] = {}
        self._listeners: list[Callable[[], None]] = []
        if on_change is not None:
            self._listeners.append(on_change)

    def add_listener(self, callback: Callable[[], None]):
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]):
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def _notify(self):
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb()
            except Exception:
                pass

    def check_conflict(
        self,
        resources: Iterable[str],
        ignore_task_id: Optional[str] = None,
    ) -> Optional[tuple[TaskHandle, set[str]]]:
        """Checks whether acquiring `resources` conflicts with any active task."""
        req = {r for r in resources if r}
        with self._lock:
            for tid, task in self._tasks.items():
                if ignore_task_id and tid == ignore_task_id:
                    continue
                conflicts = _resources_conflict(req, task.resources)
                if conflicts:
                    return task, conflicts
        return None

    def acquire(
        self,
        task_id: str,
        label: str,
        short_label: str,
        module_key: str,
        resources: Iterable[str],
        stop_fn: Optional[Callable[[], None]] = None,
        open_fn: Optional[Callable[[], None]] = None,
        cancellable: bool = True,
        atomic: bool = False,
        show_in_topbar: bool = True,
        status_text: str = "Running...",
        meta: Optional[dict] = None,
    ) -> AcquireResult:
        """
        Atomically checks for resource conflicts and registers a running task.
        Returns AcquireResult(ok=False, conflict_task=...) if blocked.
        """
        req = {r for r in resources if r}
        with self._lock:
            if task_id in self._tasks:
                existing = self._tasks[task_id]
                return AcquireResult(
                    ok=False,
                    conflict_task=existing,
                    conflict_resources=set(existing.resources),
                    message=f"{existing.label} is already running.",
                )

            conflict = self.check_conflict(req)
            if conflict is not None:
                blocker, conf_res = conflict
                return AcquireResult(
                    ok=False,
                    conflict_task=blocker,
                    conflict_resources=conf_res,
                    message=f"Blocked by active task: {blocker.label}.",
                )

            handle = TaskHandle(
                task_id=task_id,
                label=label,
                short_label=short_label[:12],
                module_key=module_key,
                resources=req,
                stop_fn=stop_fn,
                open_fn=open_fn,
                cancellable=cancellable,
                atomic=atomic,
                show_in_topbar=show_in_topbar,
                status_text=status_text,
                meta=dict(meta or {}),
            )
            self._tasks[task_id] = handle

        self._notify()
        return AcquireResult(ok=True, handle=handle)

    def update(
        self,
        task_id: str,
        *,
        label: Optional[str] = None,
        short_label: Optional[str] = None,
        status_text: Optional[str] = None,
        atomic: Optional[bool] = None,
        show_in_topbar: Optional[bool] = None,
        reset_timer: bool = False,
        stop_fn: Optional[Callable[[], None]] = None,
        open_fn: Optional[Callable[[], None]] = None,
        add_resources: Optional[Iterable[str]] = None,
        meta_updates: Optional[dict] = None,
    ) -> Optional[TaskHandle]:
        """Updates metadata or lock state of an already-registered task."""
        changed = False
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return None
            if label is not None:
                task.label = label
                changed = True
            if short_label is not None:
                task.short_label = short_label[:12]
                changed = True
            if status_text is not None:
                task.status_text = status_text
                changed = True
            if atomic is not None:
                task.atomic = atomic
                changed = True
            if show_in_topbar is not None:
                task.show_in_topbar = bool(show_in_topbar)
                changed = True
            if reset_timer:
                task.started_at = time.monotonic()
                changed = True
            if stop_fn is not None:
                task.stop_fn = stop_fn
                changed = True
            if open_fn is not None:
                task.open_fn = open_fn
                changed = True
            if add_resources:
                task.resources.update(r for r in add_resources if r)
                changed = True
            if meta_updates:
                task.meta.update(meta_updates)
                changed = True
        if changed:
            self._notify()
        return task

    def release(self, task_id: str) -> Optional[TaskHandle]:
        """Releases a task lock and notifies listeners."""
        with self._lock:
            removed = self._tasks.pop(task_id, None)
        if removed is not None:
            self._notify()
        return removed

    def get(self, task_id: str) -> Optional[TaskHandle]:
        with self._lock:
            return self._tasks.get(task_id)

    def is_running(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._tasks

    def list_active(self) -> list[TaskHandle]:
        with self._lock:
            return sorted(self._tasks.values(), key=lambda t: t.started_at)

    def primary_task(self, *, topbar_only: bool = False) -> Optional[TaskHandle]:
        """Returns the most critical/recent active task for global HUD display."""
        active = self.list_active()
        if topbar_only:
            active = [t for t in active if t.show_in_topbar]
        return active[-1] if active else None

    def has_active(self) -> bool:
        with self._lock:
            return bool(self._tasks)

    def has_atomic_transition(self) -> bool:
        with self._lock:
            return any(t.atomic for t in self._tasks.values())

    def active_for_module(self, module_key: str, *, topbar_only: bool = False) -> Optional[TaskHandle]:
        with self._lock:
            for task in self._tasks.values():
                if task.module_key == module_key:
                    if topbar_only and not task.show_in_topbar:
                        continue
                    return task
        return None


class TouchDebouncer:
    """
    Absorbs XPT2046 resistive touchscreen contact bounce by rejecting duplicate
    triggers within a short cooldown window (default 200 ms).
    """

    def __init__(self, cooldown_ms: int = 200, clock: Callable[[], float] = time.monotonic):
        self._cooldown_s = max(0.0, cooldown_ms / 1000.0)
        self._clock = clock
        self._last_any = 0.0
        self._last_by_key: dict[str, float] = {}

    def allow(self, key: Optional[str] = None, cooldown_ms: Optional[int] = None) -> bool:
        """Returns True if the touch should be accepted, False if debounced."""
        now = self._clock()
        window = self._cooldown_s if cooldown_ms is None else max(0.0, cooldown_ms / 1000.0)
        if key is None:
            if (now - self._last_any) < window:
                return False
            self._last_any = now
            return True

        last = self._last_by_key.get(key, -1e9)
        if (now - last) < window:
            return False
        self._last_by_key[key] = now
        self._last_any = now
        return True

    def reset(self):
        self._last_any = 0.0
        self._last_by_key.clear()
