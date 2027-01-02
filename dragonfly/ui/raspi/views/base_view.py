"""
dragonfly/ui/raspi/views/base_view.py - Standardized base controller for Raspberry Pi views.

Provides shared helpers for Monolith Deck ScreenShell mounting, LiveRunScreen rendering,
DataViewerScreen rendering, TaskCoordinator conflict banners, nav_token guards, and
safe Back navigation during active tasks.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Iterable, Optional

from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BG_MAIN,
    COLOR_BORDER_DEFAULT,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    FONT_MONO_B,
    FONT_SMALL,
    ROW_GAP,
    SAFE_PAD_X,
)
from dragonfly.ui.raspi.widgets import (
    ConfirmSheet,
    InfoCard,
    LiveConsoleWidget,
    ScreenShell,
    TouchButton,
)


class BaseView:
    """Base view with unified ScreenShell, safety locks, and thread-safe UI dispatch."""

    def __init__(self, app):
        self.app = app
        self.services = app.services
        self.main_frame = app.main_frame
        self.tasks = app.tasks
        self.icons = app.icons

    def render(self):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Frame & Navigation Helpers
    # ------------------------------------------------------------------
    def clear_frame(self) -> int:
        """Clears the main container and returns the newly allocated nav_token."""
        return self.app.clear_main_frame()

    def current_token(self) -> int:
        return self.app.nav_token

    def is_token_valid(self, token: int) -> bool:
        return token == self.app.nav_token

    def run_on_ui(self, callback, *, token: Optional[int] = None):
        """Runs callback on the Tk thread; skips silently if `token` is stale."""
        self.app.run_on_ui(callback, expected_token=token)

    def write_console(self, text: str):
        self.app.write_console(text)

    def show_console(self, parent=None, height_lines: int = 4):
        return self.app.show_console(parent=parent, height_lines=height_lines)

    def add_back_button(self, callback):
        self.app.add_back_button(callback)

    # ------------------------------------------------------------------
    # Unified Screen Templates
    # ------------------------------------------------------------------
    def mount_shell(
        self,
        title: str,
        *,
        on_back: Optional[Callable[[], None]] = None,
        back_label: str = "< BACK",
        back_locked: bool = False,
        right_pill: Optional[str] = None,
        right_pill_bg: Optional[str] = None,
        right_pill_fg: Optional[str] = None,
        on_right_pill: Optional[Callable[[], None]] = None,
        scrollable: bool = True,
        max_items: int = 100,
        show_active_task_pill: bool = True,
        check_resources: Optional[Iterable[str]] = None,
        ignore_task_id: Optional[str] = None,
    ) -> tuple[ScreenShell, int]:
        """
        Clears the screen and mounts a standardized Monolith Deck ScreenShell.
        If `check_resources` conflicts with a running task, automatically renders
        the ConflictBanner with a one-tap jump to the active task.
        Returns `(shell, nav_token)`.
        """
        token = self.clear_frame()
        shell = ScreenShell(
            self.main_frame,
            self.app,
            title=title,
            on_back=on_back,
            back_label=back_label,
            back_locked=back_locked,
            right_pill=right_pill,
            right_pill_bg=right_pill_bg,
            right_pill_fg=right_pill_fg,
            on_right_pill=on_right_pill,
            scrollable=scrollable,
            max_items=max_items,
            show_active_task_pill=show_active_task_pill,
        )
        shell.pack(fill="both", expand=True)
        self.app.active_shell = shell

        if check_resources:
            self.apply_conflict_banner(shell, check_resources, ignore_task_id=ignore_task_id)

        return shell, token

    def apply_conflict_banner(
        self,
        shell: ScreenShell,
        resources: Iterable[str],
        *,
        ignore_task_id: Optional[str] = None,
    ):
        """Checks `TaskCoordinator` for conflicts and displays the banner if blocked."""
        conflict = self.tasks.check_conflict(resources, ignore_task_id=ignore_task_id)
        if conflict is None:
            shell.clear_conflict_banner()
            return None
        blocker, _ = conflict
        shell.show_conflict_banner(
            task_label=blocker.label,
            detail="Stop active task before launching conflicting operations.",
            on_open_task=blocker.open_fn,
        )
        return blocker

    def mount_live_run(
        self,
        title: str,
        *,
        task_id: str,
        summary_title: str,
        summary_detail: str,
        pills: Optional[list[tuple[str, str, str]]] = None,
        stop_label: str = "STOP OPERATION",
        on_stop: Optional[Callable[[], None]] = None,
        on_hide: Optional[Callable[[], None]] = None,
        stripe: str = COLOR_ACCENT_CRIMSON,
        back_locked: bool = False,
        preload_lines: int = 16,
    ) -> tuple[ScreenShell, TouchButton, LiveConsoleWidget, int]:
        """
        Mounts the standardized LiveRunScreen template:
        - TopBar with < HIDE (or locked Back during atomic transitions) + live elapsed timer pill
        - Compact telemetry card (summary + optional metric pills)
        - Embedded live monospace console (capped at 300 lines)
        - Sticky 36 px Amber/Crimson STOP ActionDock that NEVER scrolls off-screen
        """
        back_cb = None
        if on_hide is not None:
            back_cb = lambda: self._on_live_back(task_id, on_hide, on_stop)

        shell, token = self.mount_shell(
            title=title,
            on_back=back_cb,
            back_label="< HIDE",
            back_locked=back_locked,
            scrollable=False,
            show_active_task_pill=False,
        )
        shell.topbar.set_accent_line(stripe)

        # Telemetry summary card
        card = InfoCard(shell.content, stripe=stripe)
        card.pack(fill="x", padx=SAFE_PAD_X, pady=(4, 3))
        tk.Label(
            card.body,
            text=summary_title,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        if summary_detail:
            tk.Label(
                card.body,
                text=summary_detail,
                bg=COLOR_BG_CARD,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_MONO,
                anchor="w",
                wraplength=286,
                justify="left",
            ).pack(fill="x", pady=(1, 0))

        if pills:
            pill_row = tk.Frame(card.body, bg=COLOR_BG_CARD, bd=0)
            pill_row.pack(fill="x", pady=(3, 0))
            for text, pbg, pfg in pills:
                tk.Label(
                    pill_row,
                    text=f" {text} ",
                    bg=pbg,
                    fg=pfg,
                    font=FONT_MICRO,
                    padx=3,
                    pady=1,
                ).pack(side="left", padx=(0, 4))

        # Live console fills remaining viewport height cleanly
        console = LiveConsoleWidget(shell.content, height_lines=4, show_scrollbar=True)
        console.pack(fill="both", expand=True, padx=SAFE_PAD_X, pady=(0, 2))
        self.app.attach_console(console, preload_lines=preload_lines)

        # Sticky STOP ActionDock
        dock = shell.show_dock()
        stop_btn = TouchButton(
            dock,
            text=stop_label,
            command=on_stop,
            variant="amber",
            height=32,
            disabled=(on_stop is None),
        )
        stop_btn.pack(fill="both", expand=True)

        # Live elapsed timer in TopBar right pill (low overhead 1 Hz tick)
        def _tick_timer():
            if not self.is_token_valid(token) or not shell.winfo_exists():
                return
            task = self.tasks.get(task_id)
            if task is not None:
                shell.topbar.set_right_pill(
                    f"RUN {task.elapsed_mmss}",
                    bg=COLOR_ACCENT_CRIMSON,
                    fg=COLOR_TEXT_ON_ACCENT,
                )
                shell.after(1000, _tick_timer)
            else:
                shell.topbar.set_right_pill(
                    "DONE",
                    bg=COLOR_BG_ELEVATED,
                    fg=COLOR_ACCENT_EMERALD,
                )

        _tick_timer()
        return shell, stop_btn, console, token

    def _on_live_back(
        self,
        task_id: str,
        on_hide: Callable[[], None],
        on_stop: Optional[Callable[[], None]],
    ):
        """
        Safe Back handler during active operations:
        - If task is no longer running, navigates directly.
        - If task is in an atomic hardware transition, ignores Back.
        - Otherwise shows an inline ConfirmSheet (Keep Running / Stop & Exit / Cancel).
        """
        task = self.tasks.get(task_id)
        if task is None:
            on_hide()
            return
        if task.atomic:
            self.write_console("[*] Wait for current hardware transition to finish.")
            return

        shell = self.app.active_shell
        if shell is None or not shell.winfo_exists():
            on_hide()
            return

        overlay = tk.Frame(shell.viewport, bg=COLOR_BG_MAIN, bd=0)
        overlay.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
        overlay.lift()

        def _cancel():
            if overlay.winfo_exists():
                overlay.destroy()

        def _keep():
            _cancel()
            on_hide()

        def _stop_and_exit():
            _cancel()
            if callable(on_stop):
                on_stop()
            else:
                on_hide()

        actions = [("KEEP RUNNING IN BACKGROUND", "primary", _keep)]
        if callable(on_stop):
            actions.append(("STOP TASK & EXIT", "crimson", _stop_and_exit))
        actions.append(("CANCEL (STAY HERE)", "secondary", _cancel))

        sheet = ConfirmSheet(
            overlay,
            title=f"{task.label} is running",
            body="Leave running (accessible from TopBar) or stop safely?",
            actions=actions,
        )
        sheet.pack(fill="both", expand=True)

    def mount_message_screen(
        self,
        title: str,
        heading: str,
        body: str,
        *,
        on_back: Callable[[], None],
        stripe: str = COLOR_ACCENT_CRIMSON,
        action_label: Optional[str] = None,
        action_cmd: Optional[Callable[[], None]] = None,
    ) -> tuple[ScreenShell, int]:
        """Standardized error / status notice screen with zero dead-ends."""
        shell, token = self.mount_shell(title=title, on_back=on_back, scrollable=True)
        card = InfoCard(shell.content, stripe=stripe)
        card.pack(fill="x", padx=2, pady=6)
        tk.Label(
            card.body,
            text=heading,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card.body,
            text=str(body),
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x", pady=(4, 2))

        if action_label and callable(action_cmd):
            dock = shell.show_dock()
            TouchButton(dock, text=action_label, command=action_cmd, variant="primary", height=32).pack(
                fill="both", expand=True
            )
        return shell, token

    def mount_data_viewer(
        self,
        title: str,
        content: str,
        *,
        on_back: Callable[[], None],
        subtitle: Optional[str] = None,
        right_pill: Optional[str] = None,
        on_right_pill: Optional[Callable[[], None]] = None,
        dock_label: Optional[str] = None,
        dock_cmd: Optional[Callable[[], None]] = None,
        dock_variant: str = "amber",
    ) -> tuple[ScreenShell, LiveConsoleWidget, int]:
        """Full-viewport touch-readable text viewer (Explorer, Telemetry, WiFi Detail)."""
        shell, token = self.mount_shell(
            title=title,
            on_back=on_back,
            right_pill=right_pill,
            on_right_pill=on_right_pill,
            scrollable=False,
        )
        if subtitle:
            tk.Label(
                shell.content,
                text=subtitle,
                bg=COLOR_BG_MAIN,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_MICRO,
                anchor="w",
            ).pack(fill="x", padx=SAFE_PAD_X + 1, pady=(3, 1))

        viewer = LiveConsoleWidget(shell.content, height_lines=8, show_scrollbar=True)
        viewer.pack(fill="both", expand=True, padx=SAFE_PAD_X, pady=(3, 2))
        viewer.set_lines(str(content or "").splitlines())

        if dock_label and callable(dock_cmd):
            dock = shell.show_dock()
            TouchButton(dock, text=dock_label, command=dock_cmd, variant=dock_variant, height=32).pack(
                fill="both", expand=True
            )

        return shell, viewer, token
