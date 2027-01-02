"""
dragonfly/ui/raspi/widgets/controls.py - Monolith Deck touch-native components.

Provides consistent, resistive-touch-safe building blocks for all 320x240 views:
- TouchButton: Debounced, drag-safe flat button with instant press feedback & crisp states.
- NavRow: Standardized 36-38 px menu/list row with optional subtitle, icon, stripe & badge.
- ArmedButton: Tier-2 2-step arm-to-confirm button with 5 s visual countdown bar.
- SegmentedToggle: Touch-friendly pill switcher replacing unstyled Checkbutton/Radiobutton.
- InfoCard / ConflictBanner / EmptyState / ConfirmSheet: Standardized screen blocks.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Iterable, Optional

from dragonfly.ui.raspi.task_coordinator import TouchDebouncer
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_AMBER_P,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_CRIMSON_D,
    COLOR_ACCENT_CRIMSON_P,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_EMERALD_D,
    COLOR_ACCENT_STEEL,
    COLOR_ACCENT_STEEL_D,
    COLOR_BG_CARD,
    COLOR_BG_DISABLED,
    COLOR_BG_ELEVATED,
    COLOR_BG_MAIN,
    COLOR_BG_PRESSED,
    COLOR_BORDER_ACTIVE,
    COLOR_BORDER_DEFAULT,
    COLOR_BORDER_FOCUS,
    COLOR_BORDER_SUBTLE,
    COLOR_TEXT_DISABLED,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    FONT_MONO_B,
    FONT_SMALL,
    FONT_SMALL_B,
    ROW_GAP,
    ROW_H_DEFAULT,
    SAFE_PAD_X,
    TOUCH_DEBOUNCE_MS,
)


# Semantic visual palettes for TouchButton variants
VARIANT_STYLES: dict[str, dict[str, str]] = {
    "nav": {
        "bg": COLOR_BG_CARD,
        "bg_pressed": COLOR_BG_PRESSED,
        "fg": COLOR_TEXT_PRIMARY,
        "sub_fg": COLOR_TEXT_SECONDARY,
        "border": COLOR_BORDER_DEFAULT,
        "stripe": COLOR_BORDER_DEFAULT,
        "badge_bg": COLOR_BG_ELEVATED,
        "badge_fg": COLOR_TEXT_PRIMARY,
    },
    "primary": {
        "bg": COLOR_BG_ELEVATED,
        "bg_pressed": COLOR_BG_PRESSED,
        "fg": COLOR_TEXT_PRIMARY,
        "sub_fg": COLOR_TEXT_SECONDARY,
        "border": COLOR_ACCENT_STEEL,
        "stripe": COLOR_ACCENT_STEEL,
        "badge_bg": COLOR_ACCENT_STEEL_D,
        "badge_fg": COLOR_ACCENT_STEEL,
    },
    "secondary": {
        "bg": COLOR_BG_ELEVATED,
        "bg_pressed": COLOR_BG_PRESSED,
        "fg": COLOR_TEXT_PRIMARY,
        "sub_fg": COLOR_TEXT_SECONDARY,
        "border": COLOR_BORDER_DEFAULT,
        "stripe": "",
        "badge_bg": COLOR_BG_CARD,
        "badge_fg": COLOR_TEXT_SECONDARY,
    },
    "offensive": {
        "bg": COLOR_ACCENT_CRIMSON_D,
        "bg_pressed": COLOR_ACCENT_CRIMSON_P,
        "fg": "#FFE4E6",
        "sub_fg": "#FDA4AF",
        "border": COLOR_ACCENT_CRIMSON,
        "stripe": COLOR_ACCENT_CRIMSON,
        "badge_bg": COLOR_ACCENT_CRIMSON,
        "badge_fg": COLOR_TEXT_ON_ACCENT,
    },
    "crimson": {
        "bg": COLOR_ACCENT_CRIMSON,
        "bg_pressed": COLOR_ACCENT_CRIMSON_P,
        "fg": COLOR_TEXT_ON_ACCENT,
        "sub_fg": "#FFE4E6",
        "border": "#FB7185",
        "stripe": "",
        "badge_bg": COLOR_ACCENT_CRIMSON_P,
        "badge_fg": COLOR_TEXT_ON_ACCENT,
    },
    "amber": {
        "bg": COLOR_ACCENT_AMBER,
        "bg_pressed": COLOR_ACCENT_AMBER_P,
        "fg": COLOR_TEXT_ON_AMBER,
        "sub_fg": "#451A03",
        "border": "#FDE68A",
        "stripe": "",
        "badge_bg": "#B45309",
        "badge_fg": "#FFFFFF",
    },
    "emerald": {
        "bg": COLOR_ACCENT_EMERALD_D,
        "bg_pressed": "#065F46",
        "fg": "#D1FAE5",
        "sub_fg": COLOR_ACCENT_EMERALD,
        "border": COLOR_ACCENT_EMERALD,
        "stripe": COLOR_ACCENT_EMERALD,
        "badge_bg": COLOR_ACCENT_EMERALD,
        "badge_fg": COLOR_TEXT_ON_AMBER,
    },
}


def _find_scroll_parent(widget):
    """Walks widget ancestry to find an enclosing TouchScrollFrame, if any."""
    curr = widget
    while curr is not None:
        if hasattr(curr, "begin_touch") and hasattr(curr, "move_touch") and hasattr(curr, "end_touch"):
            return curr
        curr = getattr(curr, "master", None)
    return None


def _get_debouncer(widget) -> TouchDebouncer:
    """Resolves the shared app TouchDebouncer or creates a per-root fallback."""
    root = widget.winfo_toplevel()
    debouncer = getattr(root, "debouncer", None)
    if debouncer is None:
        debouncer = TouchDebouncer(cooldown_ms=TOUCH_DEBOUNCE_MS)
        setattr(root, "debouncer", debouncer)
    return debouncer


class TouchButton(tk.Frame):
    """
    Touch-native Monolith Deck button with:
    - Fixed touch-safe height (>= 34-38 px by default)
    - Instant resistive pressed visual feedback
    - Automatic 200 ms bounce debouncing
    - Automatic drag-vs-tap cancellation inside TouchScrollFrame
    - Clean disabled/locked visual state
    """

    _manages_scroll = True

    def __init__(
        self,
        parent,
        text: str,
        command: Optional[Callable[[], None]] = None,
        *,
        variant: str = "nav",
        subtitle: Optional[str] = None,
        badge: Optional[str] = None,
        badge_bg: Optional[str] = None,
        badge_fg: Optional[str] = None,
        chevron: bool = False,
        stripe: Optional[str] = None,
        icon=None,
        height: int = ROW_H_DEFAULT,
        align: str = "center",
        font=None,
        disabled: bool = False,
        debounce_ms: Optional[int] = None,
    ):
        self._variant = variant if variant in VARIANT_STYLES else "nav"
        self._custom_stripe = stripe
        self._custom_badge_bg = badge_bg
        self._custom_badge_fg = badge_fg
        self._command = command
        self._disabled = bool(disabled)
        self._pressed = False
        self._debounce_ms = debounce_ms
        self._scroll_parent = _find_scroll_parent(parent)
        self._text_value = text
        self._subtitle_value = subtitle
        self._badge_value = badge

        palette = self._palette()
        super().__init__(
            parent,
            bg=palette["bg"],
            height=height,
            highlightthickness=1,
            highlightbackground=palette["border"],
            highlightcolor=palette["border"],
            bd=0,
        )
        self.pack_propagate(False)

        self._stripe_frame = None
        stripe_color = self._effective_stripe(palette)
        if stripe_color:
            self._stripe_frame = tk.Frame(self, bg=stripe_color, width=3, bd=0)
            self._stripe_frame.pack(side="left", fill="y")

        self._inner = tk.Frame(self, bg=palette["bg"], bd=0)
        self._inner.pack(side="left", fill="both", expand=True, padx=(7, 6), pady=2)

        self._icon_lbl = None
        if icon is not None:
            self._icon_lbl = tk.Label(self._inner, image=icon, bg=palette["bg"], bd=0)
            self._icon_lbl._icon_ref = icon
            self._icon_lbl.pack(side="left", padx=(0, 6))

        # Right side: chevron and/or badge pill
        self._chevron_lbl = None
        if chevron:
            self._chevron_lbl = tk.Label(
                self._inner,
                text=">",
                bg=palette["bg"],
                fg=palette["sub_fg"],
                font=FONT_MONO_B,
                bd=0,
            )
            self._chevron_lbl.pack(side="right", padx=(4, 0))

        self._badge_lbl = None
        if badge:
            self._badge_lbl = tk.Label(
                self._inner,
                text=f" {badge} ",
                bg=badge_bg or palette["badge_bg"],
                fg=badge_fg or palette["badge_fg"],
                font=FONT_MICRO,
                padx=2,
                pady=1,
                bd=0,
            )
            self._badge_lbl.pack(side="right", padx=(4, 0))

        # Center/left text column
        self._text_box = tk.Frame(self._inner, bg=palette["bg"], bd=0)
        self._text_box.pack(side="left", fill="both", expand=True)

        anchor = "w" if align == "left" else "center"
        title_font = font or FONT_BODY_B
        self._title_lbl = tk.Label(
            self._text_box,
            text=text,
            bg=palette["bg"],
            fg=palette["fg"],
            font=title_font,
            anchor=anchor,
            justify="left" if align == "left" else "center",
            bd=0,
        )
        if subtitle:
            self._title_lbl.pack(fill="x", anchor=anchor, pady=(1, 0))
            self._sub_lbl = tk.Label(
                self._text_box,
                text=subtitle,
                bg=palette["bg"],
                fg=palette["sub_fg"],
                font=FONT_MONO,
                anchor=anchor,
                bd=0,
            )
            self._sub_lbl.pack(fill="x", anchor=anchor)
        else:
            self._sub_lbl = None
            self._title_lbl.pack(fill="both", expand=True, anchor=anchor)

        self._bind_all_parts()
        self._apply_visual_state()

    def _palette(self) -> dict[str, str]:
        return VARIANT_STYLES[self._variant]

    def _effective_stripe(self, palette: dict[str, str]) -> str:
        if self._custom_stripe is not None:
            return self._custom_stripe
        return palette.get("stripe", "")

    def _bind_all_parts(self):
        parts = [self, self._inner, self._text_box, self._title_lbl]
        for w in (self._stripe_frame, self._icon_lbl, self._sub_lbl, self._badge_lbl, self._chevron_lbl):
            if w is not None:
                parts.append(w)
        for w in parts:
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<B1-Motion>", self._on_motion)
            w.bind("<ButtonRelease-1>", self._on_release)
            if self._scroll_parent is not None:
                w.bind("<Button-4>", lambda _e: self._scroll_parent.scroll_by_pixels(-28))
                w.bind("<Button-5>", lambda _e: self._scroll_parent.scroll_by_pixels(28))
                w.bind("<MouseWheel>", self._scroll_parent._on_mousewheel)

    def _on_press(self, event):
        if self._scroll_parent is not None:
            self._scroll_parent.begin_touch(event.y_root, on_cancel_press=self._cancel_press)
        if self._disabled:
            return
        self._pressed = True
        self._apply_visual_state()

    def _on_motion(self, event):
        if self._scroll_parent is not None:
            self._scroll_parent.move_touch(event.y_root)

    def _cancel_press(self):
        if self._pressed:
            self._pressed = False
            self._apply_visual_state()

    def _on_release(self, event):
        was_drag = False
        if self._scroll_parent is not None:
            was_drag = self._scroll_parent.end_touch()

        was_pressed = self._pressed
        self._pressed = False
        self._apply_visual_state()

        if was_drag or self._disabled or not was_pressed:
            return

        # Resistive lift tolerance: accept release within +/- 10 px of button box
        try:
            x0, y0 = self.winfo_rootx(), self.winfo_rooty()
            x1, y1 = x0 + self.winfo_width(), y0 + self.winfo_height()
            if not (x0 - 10 <= event.x_root <= x1 + 10 and y0 - 10 <= event.y_root <= y1 + 10):
                return
        except Exception:
            pass

        debouncer = _get_debouncer(self)
        if not debouncer.allow(key=str(id(self)), cooldown_ms=self._debounce_ms):
            return

        if callable(self._command):
            self._command()

    def invoke(self):
        """Programmatically triggers the button (for automated tests)."""
        if self._disabled:
            return
        if callable(self._command):
            self._command()

    def set_disabled(self, disabled: bool, badge: Optional[str] = None):
        self._disabled = bool(disabled)
        self._pressed = False
        if badge is not None and self._badge_lbl is not None:
            self._badge_value = badge
            self._badge_lbl.configure(text=f" {badge} " if badge else "")
        self._apply_visual_state()

    def is_disabled(self) -> bool:
        return self._disabled

    def set_variant(self, variant: str):
        if variant in VARIANT_STYLES:
            self._variant = variant
            self._apply_visual_state()

    def set_text(self, text: str, subtitle: Optional[str] = None):
        self._text_value = text
        if self._title_lbl.winfo_exists():
            self._title_lbl.configure(text=text)
        if subtitle is not None and self._sub_lbl is not None and self._sub_lbl.winfo_exists():
            self._subtitle_value = subtitle
            self._sub_lbl.configure(text=subtitle)

    def set_badge(self, badge: str, bg: Optional[str] = None, fg: Optional[str] = None):
        self._badge_value = badge
        if bg is not None:
            self._custom_badge_bg = bg
        if fg is not None:
            self._custom_badge_fg = fg
        if self._badge_lbl is not None and self._badge_lbl.winfo_exists():
            self._badge_lbl.configure(text=f" {badge} " if badge else "")
        self._apply_visual_state()

    def _apply_visual_state(self):
        if not self.winfo_exists():
            return
        pal = self._palette()
        if self._disabled:
            bg = COLOR_BG_DISABLED
            fg = COLOR_TEXT_DISABLED
            sub_fg = COLOR_TEXT_DISABLED
            border = COLOR_BORDER_SUBTLE
            stripe = COLOR_BORDER_SUBTLE
            b_bg = COLOR_BG_DISABLED
            b_fg = COLOR_TEXT_DISABLED
        elif self._pressed:
            bg = pal["bg_pressed"]
            fg = pal["fg"]
            sub_fg = pal["sub_fg"]
            border = COLOR_BORDER_FOCUS
            stripe = self._effective_stripe(pal) or COLOR_BORDER_FOCUS
            b_bg = self._custom_badge_bg or pal["badge_bg"]
            b_fg = self._custom_badge_fg or pal["badge_fg"]
        else:
            bg = pal["bg"]
            fg = pal["fg"]
            sub_fg = pal["sub_fg"]
            border = pal["border"]
            stripe = self._effective_stripe(pal)
            b_bg = self._custom_badge_bg or pal["badge_bg"]
            b_fg = self._custom_badge_fg or pal["badge_fg"]

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._inner.configure(bg=bg)
        self._text_box.configure(bg=bg)
        self._title_lbl.configure(bg=bg, fg=fg)
        if self._sub_lbl is not None:
            self._sub_lbl.configure(bg=bg, fg=sub_fg)
        if self._icon_lbl is not None:
            self._icon_lbl.configure(bg=bg)
        if self._chevron_lbl is not None:
            self._chevron_lbl.configure(bg=bg, fg=sub_fg)
        if self._badge_lbl is not None:
            self._badge_lbl.configure(bg=b_bg, fg=b_fg)
        if self._stripe_frame is not None and stripe:
            self._stripe_frame.configure(bg=stripe)


def NavRow(
    parent,
    text: str,
    command: Optional[Callable[[], None]] = None,
    *,
    subtitle: Optional[str] = None,
    badge: Optional[str] = None,
    badge_bg: Optional[str] = None,
    badge_fg: Optional[str] = None,
    stripe: Optional[str] = None,
    variant: str = "nav",
    chevron: bool = True,
    icon=None,
    height: int = ROW_H_DEFAULT,
    disabled: bool = False,
) -> TouchButton:
    """Factory for standardized left-aligned 36-38 px Monolith Deck menu/list rows."""
    return TouchButton(
        parent,
        text=text,
        command=command,
        variant=variant,
        subtitle=subtitle,
        badge=badge,
        badge_bg=badge_bg,
        badge_fg=badge_fg,
        chevron=chevron,
        stripe=stripe,
        icon=icon,
        height=height,
        align="left",
        disabled=disabled,
    )


class ArmedButton(tk.Frame):
    """
    Tier-2 Anti-Human-Error 2-step Arm-to-Confirm touch button.

    Tap 1 arms the action (switches to high-visibility amber with live 5s countdown bar).
    Tap 2 executes `command`. Auto-disarms safely after `timeout_s` seconds.
    """

    _manages_scroll = True

    def __init__(
        self,
        parent,
        text: str,
        command: Callable[[], None],
        *,
        confirm_text: str = "TAP AGAIN TO CONFIRM",
        variant: str = "offensive",
        timeout_s: int = 5,
        badge: Optional[str] = "TX",
        height: int = 40,
        disabled: bool = False,
    ):
        self._idle_text = text
        self._confirm_text = confirm_text
        self._idle_variant = variant
        self._idle_badge = badge
        self._command = command
        self._timeout_s = max(2, int(timeout_s))
        self._armed = False
        self._remaining = 0
        self._timer_id = None
        self._disabled = bool(disabled)
        self._scroll_parent = _find_scroll_parent(parent)

        super().__init__(parent, bg=COLOR_BG_MAIN, height=height, bd=0, highlightthickness=0)
        self.pack_propagate(False)

        self._btn = TouchButton(
            self,
            text=text,
            command=self._on_tap,
            variant=variant,
            badge=badge,
            height=height,
            align="center",
            disabled=disabled,
        )
        self._btn.pack(fill="both", expand=True)

        # Countdown progress strip embedded cleanly at the bottom of the armed button.
        # Forward touch events to self._btn so tapping the bottom 6 px still confirms.
        self._progress_track = tk.Frame(self, bg=COLOR_ACCENT_AMBER_P, height=4, bd=0)
        self._progress_fill = tk.Frame(self._progress_track, bg=COLOR_TEXT_ON_AMBER, height=4, bd=0)
        for strip in (self._progress_track, self._progress_fill):
            strip.bind("<ButtonPress-1>", self._btn._on_press)
            strip.bind("<B1-Motion>", self._btn._on_motion)
            strip.bind("<ButtonRelease-1>", self._btn._on_release)

    @property
    def is_armed(self) -> bool:
        return self._armed

    def is_disabled(self) -> bool:
        return self._disabled

    def set_disabled(self, disabled: bool, badge: Optional[str] = None):
        self._disabled = bool(disabled)
        if self._disabled:
            self.disarm()
        self._btn.set_disabled(self._disabled, badge=badge)

    def _on_tap(self):
        if self._disabled:
            return
        if self._armed:
            self.disarm()
            if callable(self._command):
                try:
                    self._command()
                except Exception as exc:
                    root = self.winfo_toplevel()
                    if hasattr(root, "write_console"):
                        root.write_console(f"[!] Action error: {exc}")
                    raise
            return
        self.arm()

    def arm(self):
        if self._disabled:
            return
        self._cancel_timer()
        self._armed = True
        self._remaining = self._timeout_s
        self._btn.set_variant("amber")
        if self._btn._badge_lbl is not None:
            self._btn.set_badge("ARMED")
        self._btn.set_text(f"{self._confirm_text} ({self._remaining}s)")
        self._progress_track.place(relx=0.02, rely=1.0, relwidth=0.96, y=-6, anchor="sw")
        self._update_progress_bar()
        self._timer_id = self.after(1000, self._tick)

    def _tick(self):
        self._timer_id = None
        if not self._armed or not self.winfo_exists():
            return
        self._remaining -= 1
        if self._remaining <= 0:
            self.disarm()
            return
        self._btn.set_text(f"{self._confirm_text} ({self._remaining}s)")
        self._update_progress_bar()
        self._timer_id = self.after(1000, self._tick)

    def _update_progress_bar(self):
        frac = max(0.0, min(1.0, self._remaining / float(self._timeout_s)))
        self._progress_fill.place(relx=0.0, rely=0.0, relwidth=frac, relheight=1.0)

    def disarm(self):
        self._cancel_timer()
        self._armed = False
        self._remaining = 0
        try:
            self._progress_track.place_forget()
        except Exception:
            pass
        if self.winfo_exists():
            self._btn.set_variant(self._idle_variant)
            self._btn.set_text(self._idle_text)
            if self._btn._badge_lbl is not None:
                self._btn.set_badge(self._idle_badge or "")

    def _cancel_timer(self):
        if self._timer_id is not None:
            try:
                self.after_cancel(self._timer_id)
            except Exception:
                pass
            self._timer_id = None

    def invoke(self):
        """Programmatically triggers one tap (for automated tests)."""
        self._on_tap()

    def destroy(self):
        self._cancel_timer()
        super().destroy()


class SegmentedToggle(tk.Frame):
    """
    Touch-friendly horizontal pill selector replacing default Checkbutton/Radiobutton.
    """

    _manages_scroll = True

    def __init__(
        self,
        parent,
        options: Iterable[tuple[str, str]],
        selected_value: str,
        on_change: Optional[Callable[[str], None]] = None,
        *,
        height: int = 34,
        accent: str = COLOR_ACCENT_CRIMSON,
    ):
        super().__init__(parent, bg=COLOR_BG_CARD, height=height, highlightthickness=1,
                         highlightbackground=COLOR_BORDER_DEFAULT, bd=0)
        self.pack_propagate(False)
        self._choices = list(options)
        self._value = selected_value
        self._on_change = on_change
        self._accent = accent
        self._disabled = False
        self._buttons: dict[str, tk.Label] = {}

        for idx, (label, val) in enumerate(self._choices):
            lbl = tk.Label(
                self,
                text=label,
                font=FONT_SMALL_B,
                anchor="center",
                bd=0,
            )
            lbl.pack(side="left", fill="both", expand=True, padx=(0 if idx == 0 else 1, 0), pady=1)
            lbl.bind("<ButtonRelease-1>", lambda _e, v=val: self._select(v))
            self._buttons[val] = lbl

        self._render_state()

    @property
    def value(self) -> str:
        return self._value

    def set_value(self, value: str):
        self._value = value
        self._render_state()

    def set_disabled(self, disabled: bool):
        self._disabled = bool(disabled)
        self._render_state()

    def _select(self, value: str):
        if self._disabled or value == self._value:
            return
        debouncer = _get_debouncer(self)
        if not debouncer.allow(key=f"seg:{id(self)}", cooldown_ms=150):
            return
        self._value = value
        self._render_state()
        if callable(self._on_change):
            self._on_change(value)

    def _render_state(self):
        for val, lbl in self._buttons.items():
            if not lbl.winfo_exists():
                continue
            if self._disabled:
                lbl.configure(bg=COLOR_BG_DISABLED, fg=COLOR_TEXT_DISABLED)
            elif val == self._value:
                lbl.configure(bg=self._accent, fg=COLOR_TEXT_ON_ACCENT)
            else:
                lbl.configure(bg=COLOR_BG_CARD, fg=COLOR_TEXT_SECONDARY)


class InfoCard(tk.Frame):
    """Standard Monolith Deck dark stone card with optional left semantic stripe & header."""

    def __init__(
        self,
        parent,
        title: Optional[str] = None,
        *,
        stripe: Optional[str] = None,
        bg: str = COLOR_BG_CARD,
        border: str = COLOR_BORDER_DEFAULT,
    ):
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=1,
            highlightbackground=border,
            highlightcolor=border,
            bd=0,
        )
        if stripe:
            tk.Frame(self, bg=stripe, width=3, bd=0).pack(side="left", fill="y")
        self.body = tk.Frame(self, bg=bg, bd=0)
        self.body.pack(side="left", fill="both", expand=True, padx=7, pady=5)
        if title:
            tk.Label(
                self.body,
                text=title.upper(),
                bg=bg,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_MICRO,
                anchor="w",
                bd=0,
            ).pack(fill="x", pady=(0, 2))


class ConflictBanner(tk.Frame):
    """
    Prominent alert banner shown whenever another task locks conflicting hardware.
    Offers a one-tap VIEW TASK jump directly to the active operation's screen.
    """

    def __init__(self, parent, task_label: str, detail: str, on_open_task=None):
        super().__init__(
            parent,
            bg=COLOR_ACCENT_CRIMSON_D,
            highlightthickness=1,
            highlightbackground=COLOR_ACCENT_CRIMSON,
            bd=0,
        )
        tk.Frame(self, bg=COLOR_ACCENT_CRIMSON, width=3, bd=0).pack(side="left", fill="y")
        inner = tk.Frame(self, bg=COLOR_ACCENT_CRIMSON_D, bd=0)
        inner.pack(side="left", fill="both", expand=True, padx=6, pady=4)

        top = tk.Frame(inner, bg=COLOR_ACCENT_CRIMSON_D, bd=0)
        top.pack(fill="x")
        tk.Label(
            top,
            text=f"LOCKED: {task_label}",
            bg=COLOR_ACCENT_CRIMSON_D,
            fg="#FFE4E6",
            font=FONT_SMALL_B,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        if callable(on_open_task):
            btn = TouchButton(
                top,
                text="VIEW",
                command=on_open_task,
                variant="crimson",
                height=22,
                font=FONT_MICRO,
            )
            btn.configure(width=54)
            btn.pack(side="right", padx=(4, 0))

        tk.Label(
            inner,
            text=detail,
            bg=COLOR_ACCENT_CRIMSON_D,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_MONO,
            anchor="w",
            justify="left",
            wraplength=286,
        ).pack(fill="x", pady=(2, 0))


class EmptyState(tk.Frame):
    """Consistent empty / hardware-missing state panel."""

    def __init__(self, parent, title: str, detail: str = "", action_text: str = None, action_cmd=None):
        super().__init__(parent, bg=COLOR_BG_MAIN, bd=0)
        card = InfoCard(self, border=COLOR_BORDER_SUBTLE)
        card.pack(fill="x", padx=SAFE_PAD_X, pady=8)
        tk.Label(
            card.body,
            text=title,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="center",
            justify="center",
        ).pack(fill="x", pady=(4, 2))
        if detail:
            tk.Label(
                card.body,
                text=detail,
                bg=COLOR_BG_CARD,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_SMALL,
                anchor="center",
                justify="center",
                wraplength=280,
            ).pack(fill="x", pady=(0, 4))
        if action_text and callable(action_cmd):
            TouchButton(
                self,
                text=action_text,
                command=action_cmd,
                variant="primary",
                height=ROW_H_DEFAULT,
            ).pack(fill="x", padx=SAFE_PAD_X, pady=(4, 0))


class ConfirmSheet(tk.Frame):
    """
    Inline 320x240 confirmation sheet (used for safe Back prompts during active attacks).
    Covers the viewport without spawning flaky external window-manager dialogs.
    """

    def __init__(self, parent, title: str, body: str, actions: list[tuple[str, str, Callable[[], None]]]):
        super().__init__(parent, bg=COLOR_BG_MAIN, bd=0)
        card = InfoCard(self, title="ACTIVE TASK GUARD", stripe=COLOR_ACCENT_AMBER)
        card.pack(fill="x", padx=SAFE_PAD_X, pady=(6, 6))
        tk.Label(
            card.body,
            text=title,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
        ).pack(fill="x")
        if body:
            tk.Label(
                card.body,
                text=body,
                bg=COLOR_BG_CARD,
                fg=COLOR_TEXT_SECONDARY,
                font=FONT_SMALL,
                anchor="w",
                justify="left",
                wraplength=286,
            ).pack(fill="x", pady=(2, 0))

        for label, variant, cb in actions:
            TouchButton(
                self,
                text=label,
                command=cb,
                variant=variant,
                height=36,
            ).pack(fill="x", padx=SAFE_PAD_X, pady=(0, ROW_GAP))
