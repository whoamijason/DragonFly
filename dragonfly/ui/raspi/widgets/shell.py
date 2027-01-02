"""
dragonfly/ui/raspi/widgets/shell.py - Unified 320x240 ScreenShell, LiveRunPanel & LogDrawer.

Guarantees visual and behavioral consistency across every view in DragonFly Raspi:
- Fixed 28 px TopBar (never stacks Back above Title).
- Optional ConflictBanner when another task locks conflicting resources.
- Flexible Viewport (192 px, or 156 px with sticky ActionDock).
- Optional Sticky ActionDock (36 px) so STOP / CONFIRM / FINISH are always reachable.
- Global LogDrawer overlay accessible from any screen via [LOG] in the StatusBar.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from dragonfly.ui.raspi.theme import (
    ACTIONDOCK_H,
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_BG_CARD,
    COLOR_BG_CONSOLE,
    COLOR_BG_DISABLED,
    COLOR_BG_ELEVATED,
    COLOR_BG_MAIN,
    COLOR_BG_PRESSED,
    COLOR_BG_TOPBAR,
    COLOR_BORDER_DEFAULT,
    COLOR_BORDER_SUBTLE,
    COLOR_TEXT_DANGER,
    COLOR_TEXT_DISABLED,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_TEXT_SUCCESS,
    COLOR_TEXT_TERMINAL,
    COLOR_TEXT_WARNING,
    CONSOLE_MAX_LINES,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    FONT_MONO_B,
    FONT_SMALL_B,
    FONT_TITLE,
    SAFE_PAD_X,
    TOPBAR_H,
)
from dragonfly.ui.raspi.widgets.controls import ConflictBanner, InfoCard, TouchButton
from dragonfly.ui.raspi.widgets.scrollable import TouchScrollFrame


class TopBar(tk.Frame):
    """Fixed 28 px Monolith Deck header bar."""

    def __init__(
        self,
        parent,
        title: str,
        *,
        on_back: Optional[Callable[[], None]] = None,
        back_label: str = "< BACK",
        back_locked: bool = False,
        right_pill: Optional[str] = None,
        right_pill_bg: Optional[str] = None,
        right_pill_fg: Optional[str] = None,
        on_right_pill: Optional[Callable[[], None]] = None,
        accent_line: str = COLOR_BORDER_DEFAULT,
    ):
        super().__init__(parent, bg=COLOR_BG_TOPBAR, height=TOPBAR_H, bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._on_back = on_back
        self._back_locked = back_locked
        self._on_right_pill = on_right_pill
        self._back_btn = None
        self._right_lbl = None

        row = tk.Frame(self, bg=COLOR_BG_TOPBAR, bd=0)
        row.pack(fill="both", expand=True, padx=3, pady=(2, 1))

        if on_back is not None:
            self._back_btn = TouchButton(
                row,
                text=back_label,
                command=self._handle_back,
                variant="secondary",
                height=22,
                font=FONT_MICRO,
                disabled=back_locked,
            )
            self._back_btn.configure(width=60 if len(back_label) > 6 else 54)
            self._back_btn.pack(side="left", padx=(0, 5))
        else:
            # Brand crimson vertical bar on Home screen
            tk.Frame(row, bg=COLOR_ACCENT_CRIMSON, width=4, bd=0).pack(side="left", fill="y", padx=(2, 6), pady=3)

        # Right pill (status, step counter, active task, or action shortcut)
        self._right_holder = tk.Frame(row, bg=COLOR_BG_TOPBAR, bd=0)
        self._right_holder.pack(side="right", padx=(4, 1))

        self.title_lbl = tk.Label(
            row,
            text=title.upper()[:22],
            bg=COLOR_BG_TOPBAR,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_TITLE,
            anchor="w",
            bd=0,
        )
        self.title_lbl.pack(side="left", fill="x", expand=True)

        self._bottom_line = tk.Frame(self, bg=accent_line, height=1, bd=0)
        self._bottom_line.pack(side="bottom", fill="x")

        if right_pill:
            self.set_right_pill(right_pill, bg=right_pill_bg, fg=right_pill_fg, command=on_right_pill)

    def _handle_back(self):
        if self._back_locked:
            return
        if callable(self._on_back):
            self._on_back()

    def set_back_locked(self, locked: bool, label: Optional[str] = None):
        self._back_locked = bool(locked)
        if self._back_btn is not None and self._back_btn.winfo_exists():
            if label is not None:
                self._back_btn.set_text(label)
            self._back_btn.set_disabled(self._back_locked)

    def set_title(self, title: str):
        if self.title_lbl.winfo_exists():
            self.title_lbl.configure(text=title.upper()[:22])

    def set_accent_line(self, color: str):
        if self._bottom_line.winfo_exists():
            self._bottom_line.configure(bg=color)

    def set_right_pill(
        self,
        text: Optional[str],
        *,
        bg: Optional[str] = None,
        fg: Optional[str] = None,
        command: Optional[Callable[[], None]] = None,
    ):
        for w in self._right_holder.winfo_children():
            w.destroy()
        self._right_lbl = None
        self._on_right_pill = command
        if not text:
            return

        pill_bg = bg or COLOR_BG_ELEVATED
        pill_fg = fg or COLOR_TEXT_PRIMARY
        lbl = tk.Label(
            self._right_holder,
            text=f" {text} ",
            bg=pill_bg,
            fg=pill_fg,
            font=FONT_MICRO,
            padx=4,
            pady=2,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT if pill_bg == COLOR_BG_ELEVATED else pill_bg,
            bd=0,
        )
        lbl.pack(side="right", pady=1)
        if callable(command):
            lbl.bind("<ButtonRelease-1>", lambda _e: self._invoke_right())
        self._right_lbl = lbl

    def _invoke_right(self):
        if callable(self._on_right_pill):
            self._on_right_pill()


class ScreenShell(tk.Frame):
    """
    Standardized 320x240 layout container composed by every DragonFly Raspi view.
    """

    def __init__(
        self,
        parent,
        app,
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
    ):
        super().__init__(parent, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
        self.app = app
        self._show_active_task_pill = show_active_task_pill
        self._default_right_pill = (right_pill, right_pill_bg, right_pill_fg, on_right_pill)

        # 1. Fixed 28 px TopBar
        self.topbar = TopBar(
            self,
            title=title,
            on_back=on_back,
            back_label=back_label,
            back_locked=back_locked,
            right_pill=right_pill,
            right_pill_bg=right_pill_bg,
            right_pill_fg=right_pill_fg,
            on_right_pill=on_right_pill,
        )
        self.topbar.pack(side="top", fill="x")

        # 2. Optional Sticky ActionDock (packed bottom FIRST so viewport fills middle cleanly)
        self.dock_frame = tk.Frame(self, bg=COLOR_BG_MAIN, height=ACTIONDOCK_H, bd=0, highlightthickness=0)
        self._dock_visible = False

        # 3. Optional ConflictBanner slot
        self.banner_slot = tk.Frame(self, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
        self.banner_slot.pack(side="top", fill="x")

        # 4. Flexible Viewport
        self.viewport = tk.Frame(self, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
        self.viewport.pack(side="top", fill="both", expand=True)

        self.scroll: Optional[TouchScrollFrame] = None
        if scrollable:
            self.scroll = TouchScrollFrame(self.viewport, max_items=max_items, bg=COLOR_BG_MAIN)
            self.scroll.pack(fill="both", expand=True, padx=(SAFE_PAD_X, 2), pady=(3, 2))
            self.content = self.scroll.scrollable_frame
        else:
            self.content = tk.Frame(self.viewport, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
            self.content.pack(fill="both", expand=True)

        self.refresh_active_task_pill()

    def show_conflict_banner(self, task_label: str, detail: str, on_open_task=None):
        """Displays a resource conflict warning banner at the top of the viewport."""
        for w in self.banner_slot.winfo_children():
            w.destroy()
        banner = ConflictBanner(self.banner_slot, task_label, detail, on_open_task=on_open_task)
        banner.pack(fill="x", padx=SAFE_PAD_X, pady=(4, 2))

    def clear_conflict_banner(self):
        for w in self.banner_slot.winfo_children():
            w.destroy()

    def show_dock(self) -> tk.Frame:
        """Reveals and returns the fixed 36 px bottom ActionDock frame."""
        if not self._dock_visible:
            self.dock_frame.pack_propagate(False)
            self.dock_frame.pack(side="bottom", fill="x", before=self.viewport, padx=SAFE_PAD_X, pady=(2, 3))
            self._dock_visible = True
        else:
            for w in self.dock_frame.winfo_children():
                w.destroy()
        return self.dock_frame

    def hide_dock(self):
        for w in self.dock_frame.winfo_children():
            w.destroy()
        if self._dock_visible:
            self.dock_frame.pack_forget()
            self._dock_visible = False

    def refresh_active_task_pill(self):
        """Reflects any globally running task in the TopBar pill with one-tap return."""
        if not self.winfo_exists() or not self._show_active_task_pill:
            return
        task = self.app.tasks.primary_task(topbar_only=True) if hasattr(self.app, "tasks") else None
        if task is not None:
            self.topbar.set_accent_line(COLOR_ACCENT_CRIMSON)
            self.topbar.set_right_pill(
                f"RUN {task.short_label}",
                bg=COLOR_ACCENT_CRIMSON,
                fg=COLOR_TEXT_ON_ACCENT,
                command=task.open_fn,
            )
        else:
            self.topbar.set_accent_line(COLOR_BORDER_DEFAULT)
            txt, bg, fg, cmd = self._default_right_pill
            self.topbar.set_right_pill(txt, bg=bg, fg=fg, command=cmd)


class LiveConsoleWidget(tk.Frame):
    """
    Compact, touch-scrollable, 300-line capped monospace console embedded inside
    LiveRunPanel or full-screen LogDrawer.
    """

    def __init__(self, parent, height_lines: int = 5, show_scrollbar: bool = True):
        super().__init__(
            parent,
            bg=COLOR_BG_CONSOLE,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER_DEFAULT,
            bd=0,
        )
        self.text = tk.Text(
            self,
            width=1,
            height=height_lines,
            bg=COLOR_BG_CONSOLE,
            fg=COLOR_TEXT_TERMINAL,
            font=FONT_MONO,
            state="disabled",
            wrap="word",
            highlightthickness=0,
            borderwidth=0,
            relief="flat",
            padx=4,
            pady=2,
        )
        self.text.tag_configure("ok", foreground=COLOR_TEXT_SUCCESS)
        self.text.tag_configure("err", foreground=COLOR_TEXT_DANGER)
        self.text.tag_configure("warn", foreground=COLOR_TEXT_WARNING)
        self.text.tag_configure("meta", foreground=COLOR_TEXT_SECONDARY)

        if show_scrollbar:
            self.scrollbar = ttk.Scrollbar(
                self, orient="vertical", command=self.text.yview, style="Dark.Vertical.TScrollbar"
            )
            self.text.configure(yscrollcommand=self.scrollbar.set)
            self.scrollbar.pack(side="right", fill="y")
        else:
            self.scrollbar = None

        self.text.pack(side="left", fill="both", expand=True)

        self._drag_y = 0
        self.text.bind("<ButtonPress-1>", self._on_press)
        self.text.bind("<B1-Motion>", self._on_drag)

    def _on_press(self, event):
        self._drag_y = event.y_root

    def _on_drag(self, event):
        dy = self._drag_y - event.y_root
        if abs(dy) >= 6:
            self.text.yview_scroll(1 if dy > 0 else -1, "units")
            self._drag_y = event.y_root

    @staticmethod
    def _tag_for_line(line: str) -> str:
        s = line.lstrip()
        if s.startswith("[+]"):
            return "ok"
        if s.startswith("[!]") or "ERROR" in s or "CREDENTIAL" in s:
            return "err"
        if s.startswith("[*]"):
            return "meta"
        return ""

    def set_lines(self, lines: list[str]):
        if not self.text.winfo_exists():
            return
        try:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            for line in lines[-CONSOLE_MAX_LINES:]:
                tag = self._tag_for_line(line)
                if tag:
                    self.text.insert("end", line + "\n", tag)
                else:
                    self.text.insert("end", line + "\n")
            self.text.see("end")
            self.text.configure(state="disabled")
        except Exception:
            pass

    def append_lines(self, lines: list[str]):
        if not lines or not self.text.winfo_exists():
            return
        try:
            self.text.configure(state="normal")
            for line in lines:
                tag = self._tag_for_line(line)
                if tag:
                    self.text.insert("end", line + "\n", tag)
                else:
                    self.text.insert("end", line + "\n")
            # Enforce strict 300-line cap to prevent RAM growth on Pi Zero 2 W
            total_lines = int(self.text.index("end-1c").split(".")[0])
            if total_lines > CONSOLE_MAX_LINES:
                excess = total_lines - CONSOLE_MAX_LINES
                self.text.delete("1.0", f"{excess + 1}.0")
            self.text.see("end")
            self.text.configure(state="disabled")
        except Exception:
            pass

    def clear(self):
        if not self.text.winfo_exists():
            return
        try:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.configure(state="disabled")
        except Exception:
            pass


class LogDrawer(tk.Frame):
    """
    Full-viewport overlay toggled from the StatusBar [LOG] pill.
    Lets the operator inspect the live 300-line ring buffer from ANY screen without
    disrupting or destroying the current view underneath.
    """

    def __init__(self, parent, app, on_close: Callable[[], None]):
        super().__init__(parent, bg=COLOR_BG_MAIN, bd=0, highlightthickness=0)
        self.app = app
        self._on_close = on_close

        self.topbar = TopBar(
            self,
            title="SYSTEM CONSOLE",
            on_back=on_close,
            back_label="< CLOSE",
            right_pill="CLEAR",
            right_pill_bg=COLOR_BG_ELEVATED,
            right_pill_fg=COLOR_TEXT_PRIMARY,
            on_right_pill=self._clear_logs,
            accent_line=COLOR_ACCENT_CRIMSON,
        )
        self.topbar.pack(side="top", fill="x")

        self.console = LiveConsoleWidget(self, height_lines=10, show_scrollbar=True)
        self.console.pack(fill="both", expand=True, padx=SAFE_PAD_X, pady=4)
        self.console.set_lines(list(app.log_history))

    def _clear_logs(self):
        self.app.clear_log_history()
        self.console.clear()
