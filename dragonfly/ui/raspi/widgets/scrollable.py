"""
dragonfly/ui/raspi/widgets/scrollable.py - Resistive touch-safe ScrollableFrame.

Key ergonomic upgrade for the SHCHV 2.4" XPT2046 resistive touchscreen:
- Intercepts vertical drags even when the finger starts on top of a child button.
- Enforces a 10 px vertical drag threshold: once exceeded, switches cleanly into
  pixel-smooth scrolling and flags `was_dragged` so child button releases are suppressed.
- Keeps a wide 14 px scrollbar for thumb/stylus fallback.
"""

from __future__ import annotations

import gc
import tkinter as tk
from tkinter import ttk

from dragonfly.ui.raspi.theme import (
    COLOR_BG_MAIN,
    COLOR_TEXT_DANGER,
    DRAG_THRESHOLD_PX,
    FONT_SMALL,
)


class TouchScrollFrame(tk.Frame):
    """
    Vertically scrollable container with resistive drag-vs-tap gesture disambiguation.
    """

    def __init__(self, parent, max_items: int = 80, bg: str = COLOR_BG_MAIN, *args, **kwargs):
        super().__init__(parent, bg=bg, highlightthickness=0, borderwidth=0, *args, **kwargs)
        self.bg_color = bg
        self.max_items = max_items

        self.canvas = tk.Canvas(
            self,
            width=1,
            height=1,
            bg=self.bg_color,
            highlightthickness=0,
            borderwidth=0,
            yscrollincrement=1,
        )
        self.scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.scrollable_frame = tk.Frame(
            self.canvas,
            bg=self.bg_color,
            highlightthickness=0,
            borderwidth=0,
        )

        self.scrollable_frame.bind("<Configure>", self._on_inner_configure)
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.scrollable_frame, anchor="nw", tags="scrollable_frame"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        # Drag-vs-tap state
        self._press_y_root: int = 0
        self._last_y_root: int = 0
        self._dragging: bool = False
        self._suppress_click: bool = False
        self._active_press_cancel = None

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.bind_scroll_widget(self.canvas)
        self.bind_scroll_widget(self.scrollable_frame)

    # ------------------------------------------------------------------
    # Geometry & Scrollbar
    # ------------------------------------------------------------------
    def _on_inner_configure(self, _event=None):
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=bbox)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)
        self._on_inner_configure()

    def _content_height(self) -> int:
        bbox = self.canvas.bbox("all")
        return int(bbox[3] - bbox[1]) if bbox else 0

    def _viewport_height(self) -> int:
        return max(1, int(self.canvas.winfo_height()))

    def can_scroll(self) -> bool:
        return self._content_height() > self._viewport_height() + 2

    def scroll_by_pixels(self, dy_pixels: int):
        """Scrolls viewport smoothly by pixel offset (positive = scroll down)."""
        total = self._content_height()
        view = self._viewport_height()
        if total <= view:
            return
        top_frac, _ = self.canvas.yview()
        current_px = top_frac * total
        new_px = max(0.0, min(float(total - view), current_px + dy_pixels))
        self.canvas.yview_moveto(new_px / total)

    def scroll_to_top(self):
        try:
            self.canvas.yview_moveto(0.0)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Touch Drag-vs-Tap Protocol
    # ------------------------------------------------------------------
    @property
    def is_dragging(self) -> bool:
        return self._dragging or self._suppress_click

    def begin_touch(self, y_root: int, on_cancel_press=None):
        self._press_y_root = y_root
        self._last_y_root = y_root
        self._dragging = False
        self._suppress_click = False
        self._active_press_cancel = on_cancel_press

    def move_touch(self, y_root: int) -> bool:
        """Processes pointer motion; returns True once drag threshold is crossed."""
        if not self._dragging:
            if abs(y_root - self._press_y_root) >= DRAG_THRESHOLD_PX and self.can_scroll():
                self._dragging = True
                self._suppress_click = True
                if callable(self._active_press_cancel):
                    try:
                        self._active_press_cancel()
                    except Exception:
                        pass
                self._last_y_root = y_root
                return True
            return False

        dy = self._last_y_root - y_root
        if dy != 0:
            self.scroll_by_pixels(dy)
            self._last_y_root = y_root
        return True

    def end_touch(self) -> bool:
        """Ends a touch sequence. Returns True if it was a drag (click must be cancelled)."""
        was_drag = self._dragging or self._suppress_click
        self._dragging = False
        self._active_press_cancel = None
        if was_drag:
            # Keep suppression active briefly for the same event cycle
            self.after_idle(self._clear_suppress)
        else:
            self._suppress_click = False
        return was_drag

    def _clear_suppress(self):
        self._suppress_click = False

    def bind_scroll_widget(self, widget):
        """Attaches scroll & mouse-wheel handlers recursively without breaking existing bindings."""
        widget.bind("<ButtonPress-1>", lambda e: self.begin_touch(e.y_root), add="+")
        widget.bind("<B1-Motion>", lambda e: self.move_touch(e.y_root), add="+")
        widget.bind("<ButtonRelease-1>", lambda e: self.end_touch(), add="+")
        widget.bind("<Button-4>", lambda _e: self.scroll_by_pixels(-28), add="+")
        widget.bind("<Button-5>", lambda _e: self.scroll_by_pixels(28), add="+")
        widget.bind("<MouseWheel>", self._on_mousewheel, add="+")

    def bind_tree(self, root_widget):
        """Recursively binds scroll gestures to a widget and all its children."""
        self.bind_scroll_widget(root_widget)
        for child in root_widget.winfo_children():
            self.bind_tree(child)

    def _on_mousewheel(self, event):
        delta = -28 if getattr(event, "delta", 0) > 0 else 28
        self.scroll_by_pixels(delta)

    # ------------------------------------------------------------------
    # Child Management
    # ------------------------------------------------------------------
    def clear(self):
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
        self.canvas.configure(scrollregion=(0, 0, 0, 0))
        self.scroll_to_top()
        gc.collect()

    def add_widget(self, widget, **pack_options):
        current_children = len(self.scrollable_frame.winfo_children())
        if current_children >= self.max_items:
            return None
        widget.pack(**pack_options)
        if not getattr(widget, "_manages_scroll", False):
            self.bind_tree(widget)
        return widget

    def add_button(self, text: str, command, style: str = "Gray.TButton", width=None):
        """Backward-compatible helper adding a touch-safe button row."""
        current_children = len(self.scrollable_frame.winfo_children())
        if current_children >= self.max_items:
            lbl = tk.Label(
                self.scrollable_frame,
                text="[!] Item limit reached.",
                bg=self.bg_color,
                fg=COLOR_TEXT_DANGER,
                font=FONT_SMALL,
            )
            lbl.pack(fill="x", padx=6, pady=2)
            return None

        btn = ttk.Button(self.scrollable_frame, text=text, style=style, command=command)
        btn.pack(fill="x", padx=5, pady=2)
        self.bind_scroll_widget(btn)
        return btn


# Backward-compatible class alias
ScrollableFrame = TouchScrollFrame
