"""
dragonfly/ui/raspi/views/home_view.py - Monolith Deck 2x2 Paged Home & Splash Screen.

Implements approved Option B (Monolith Deck):
- Brief (~500 ms) tap-to-skip startup splash using DragonFly ASCII art.
- Zero-scroll 2x2 giant tactile cards (151x72 px) across 2 clean pages (CORE 1/2, MORE 2/2).
- Zero 1 MB PNG decoding: crisp geometric Pillow icons from IconRegistry (< 200 KB RAM).
- Live RUNNING tag directly on any module with an active background task.
- Tier-3 Self-Destruct confirmation screen with ArmedButton 2-step guard.
"""

from __future__ import annotations

import random
import tkinter as tk

from dragonfly.config import DRAGON_ART
from dragonfly.ui.raspi.task_coordinator import RES_POWER
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_CRIMSON_D,
    COLOR_ACCENT_EMERALD,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_BG_ELEVATED,
    COLOR_BG_MAIN,
    COLOR_BG_PRESSED,
    COLOR_BORDER_DEFAULT,
    COLOR_BORDER_FOCUS,
    COLOR_TEXT_ON_ACCENT,
    COLOR_TEXT_ON_AMBER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    FONT_BODY_B,
    FONT_MICRO,
    FONT_MONO,
    FONT_MONO_B,
    FONT_SMALL,
    FONT_TITLE,
    SAFE_PAD_X,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ArmedButton, InfoCard, TouchButton


class HomeView(BaseView):
    """Monolith Deck zero-scroll 2x2 paged dashboard and skippable splash screen."""

    def __init__(self, app):
        super().__init__(app)
        self._page = 0
        self._noise_chars = ["#", "%", "*", ":", "."]
        self._splash_frames = 5
        self._splash_idx = 0
        self._splash_after = None
        self._splash_active = False
        self._icon_refs = []

    # ------------------------------------------------------------------
    # BRIEF (~500 ms) TAP-TO-SKIP SPLASH
    # ------------------------------------------------------------------
    def render_splash(self):
        token = self.clear_frame()
        self._splash_active = True
        self._splash_idx = 0

        container = tk.Frame(self.main_frame, bg=COLOR_BG_MAIN, bd=0)
        container.pack(fill="both", expand=True)

        self._splash_art_lbl = tk.Label(
            container,
            text="",
            font=("DejaVu Sans Mono", 5, "bold"),
            bg=COLOR_BG_MAIN,
            fg=COLOR_ACCENT_CRIMSON,
            justify="center",
        )
        self._splash_art_lbl.pack(expand=True, fill="both", pady=(8, 0))

        title_lbl = tk.Label(
            container,
            text="DRAGONFLY SYSTEM",
            font=FONT_TITLE,
            bg=COLOR_BG_MAIN,
            fg=COLOR_TEXT_PRIMARY,
        )
        title_lbl.pack(pady=(0, 2))

        hint_lbl = tk.Label(
            container,
            text="TAP ANYWHERE TO SKIP",
            font=FONT_MICRO,
            bg=COLOR_BG_MAIN,
            fg=COLOR_TEXT_SECONDARY,
        )
        hint_lbl.pack(pady=(0, 6))

        def _skip(_event=None):
            if not self._splash_active:
                return
            self._splash_active = False
            if self._splash_after is not None:
                try:
                    self.app.after_cancel(self._splash_after)
                except Exception:
                    pass
                self._splash_after = None
            self.render()

        for w in (container, self._splash_art_lbl, title_lbl, hint_lbl):
            w.bind("<ButtonPress-1>", _skip)

        self._animate_splash(token)

    def _animate_splash(self, token: int):
        if not self._splash_active or not self.is_token_valid(token):
            return
        if self._splash_idx >= self._splash_frames:
            self._splash_active = False
            self._splash_after = self.app.after(75, lambda: self.render() if self.is_token_valid(token) else None)
            return

        noise_level = max(0.0, 1.0 - (self._splash_idx / float(self._splash_frames - 1)))
        raw_lines = DRAGON_ART.strip().splitlines()[8:28]
        # Trim outer whitespace for clean 320px fit
        art = "\n".join(line[22:102] for line in raw_lines)
        if noise_level > 0.01:
            out = "".join(
                (random.choice(self._noise_chars) if (ch not in (" ", "\n") and random.random() < noise_level * 0.6) else ch)
                for ch in art
            )
        else:
            out = art

        if self._splash_art_lbl.winfo_exists():
            self._splash_art_lbl.configure(text=out)
        self._splash_idx += 1
        self._splash_after = self.app.after(85, lambda: self._animate_splash(token))

    # ------------------------------------------------------------------
    # MONOLITH DECK 2x2 PAGED HOME (ZERO SCROLL)
    # ------------------------------------------------------------------
    def _pages_spec(self):
        return [
            [
                ("recon", "RECON", "Nmap Profiles", "recon", "PASSIVE", COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY, COLOR_ACCENT_STEEL,
                 self.app.views["recon"].render),
                ("wifi", "WIFI AUDIT", "Scan / Evil Twin", "wifi", "RF / AP", COLOR_ACCENT_CRIMSON, COLOR_TEXT_ON_ACCENT, COLOR_ACCENT_CRIMSON,
                 self.app.views["wifi"].render),
                ("mac", "MAC SPOOF", "Adapter OUI", "mac", "LOCAL", COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY, COLOR_ACCENT_STEEL,
                 self.app.views["mac"].render),
                ("ducky", "DUCKY HID", "USB Payloads", "ducky", "OTG", COLOR_ACCENT_CRIMSON, COLOR_TEXT_ON_ACCENT, COLOR_ACCENT_CRIMSON,
                 self.app.views["ducky"].render),
            ],
            [
                ("poison", "POISONTAP", "USB Network", "poison", "USB NET", COLOR_ACCENT_CRIMSON, COLOR_TEXT_ON_ACCENT, COLOR_ACCENT_CRIMSON,
                 self.app.views["poison"].render),
                ("gadgets", "NRF24 JAM", "ESP32 2.4G RF", "jammer", "RF JAM", COLOR_ACCENT_AMBER, COLOR_TEXT_ON_AMBER, COLOR_ACCENT_AMBER,
                 self.app.views["gadgets"].render),
                ("utils", "OS UTILS", "Net / BT / OTG", "utils", "SYSTEM", COLOR_BG_ELEVATED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
                 self.app.views["utils"].render),
                ("destruct", "DESTRUCT", "Wipe Device", "destroy", "DANGER", COLOR_ACCENT_CRIMSON, COLOR_TEXT_ON_ACCENT, COLOR_ACCENT_CRIMSON,
                 self.show_self_destruct_menu),
            ],
        ]

    def render(self, page: int | None = None):
        if page is not None:
            self._page = 0 if page == 0 else 1

        pages = self._pages_spec()
        page_label = f"PG {self._page + 1}/2"

        shell, _token = self.mount_shell(
            title="DRAGONFLY",
            on_back=None,
            right_pill=page_label,
            right_pill_bg=COLOR_BG_ELEVATED,
            right_pill_fg=COLOR_TEXT_PRIMARY,
            on_right_pill=lambda: self.render(1 - self._page),
            scrollable=False,
            show_active_task_pill=True,
        )

        # 2x2 Giant Card Grid (zero scrolling, ~151x72 px cards)
        grid = tk.Frame(shell.content, bg=COLOR_BG_MAIN, bd=0)
        grid.pack(fill="both", expand=True, padx=SAFE_PAD_X, pady=(4, 3))
        grid.grid_columnconfigure(0, weight=1, uniform="home_col")
        grid.grid_columnconfigure(1, weight=1, uniform="home_col")
        grid.grid_rowconfigure(0, weight=1, uniform="home_row")
        grid.grid_rowconfigure(1, weight=1, uniform="home_row")

        self._icon_refs = []
        items = pages[self._page]

        for idx, (mod_key, title, sub, icon_name, tag, tag_bg, tag_fg, icon_accent, cmd) in enumerate(items):
            r, c = divmod(idx, 2)
            active_task = self.tasks.active_for_module(mod_key, topbar_only=True)
            eff_tag = "RUNNING" if active_task else tag
            eff_bg = COLOR_ACCENT_CRIMSON if active_task else tag_bg
            eff_fg = COLOR_TEXT_ON_ACCENT if active_task else tag_fg
            border = COLOR_ACCENT_CRIMSON if active_task else COLOR_BORDER_DEFAULT

            card = self._build_deck_card(
                grid,
                title=title,
                subtitle=active_task.short_label if active_task else sub,
                icon_name=icon_name,
                icon_accent=icon_accent,
                tag=eff_tag,
                tag_bg=eff_bg,
                tag_fg=eff_fg,
                border=border,
                command=active_task.open_fn if (active_task and callable(active_task.open_fn)) else cmd,
            )
            px = (0, 3) if c == 0 else (3, 0)
            py = (0, 3) if r == 0 else (3, 0)
            card.grid(row=r, column=c, sticky="nsew", padx=px, pady=py)

        # Bottom 26 px Page Switcher Bar
        pager = tk.Frame(shell.content, bg=COLOR_BG_MAIN, height=26, bd=0)
        pager.pack(side="bottom", fill="x", padx=SAFE_PAD_X, pady=(0, 3))
        pager.pack_propagate(False)

        p1_active = self._page == 0
        btn_p1 = self._build_page_tab(pager, "CORE [1/2]", active=p1_active, command=lambda: self.render(0))
        btn_p1.pack(side="left", fill="both", expand=True, padx=(0, 3))

        btn_p2 = self._build_page_tab(pager, "MORE [2/2] >", active=not p1_active, command=lambda: self.render(1))
        btn_p2.pack(side="right", fill="both", expand=True, padx=(3, 0))

    def _build_deck_card(
        self,
        parent,
        *,
        title: str,
        subtitle: str,
        icon_name: str,
        icon_accent: str,
        tag: str,
        tag_bg: str,
        tag_fg: str,
        border: str,
        command,
    ) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=COLOR_BG_CARD,
            highlightthickness=1,
            highlightbackground=border,
            highlightcolor=border,
            bd=0,
        )

        top_row = tk.Frame(card, bg=COLOR_BG_CARD, bd=0)
        top_row.pack(fill="x", padx=7, pady=(6, 0))

        icon = self.icons.get(icon_name, size=20, fg=COLOR_TEXT_PRIMARY, accent=icon_accent, bg=COLOR_BG_CARD)
        icon_lbl = None
        if icon is not None:
            self._icon_refs.append(icon)
            icon_lbl = tk.Label(top_row, image=icon, bg=COLOR_BG_CARD, bd=0)
            icon_lbl._icon_ref = icon
            icon_lbl.pack(side="left")

        pill = tk.Label(
            top_row,
            text=f" {tag} ",
            bg=tag_bg,
            fg=tag_fg,
            font=FONT_MICRO,
            padx=2,
            pady=1,
            bd=0,
        )
        pill.pack(side="right", anchor="ne")

        title_lbl = tk.Label(
            card,
            text=title,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_BODY_B,
            anchor="w",
            bd=0,
        )
        title_lbl.pack(fill="x", padx=8, pady=(6, 0))

        sub_lbl = tk.Label(
            card,
            text=subtitle,
            bg=COLOR_BG_CARD,
            fg=COLOR_TEXT_SECONDARY,
            font=FONT_MONO,
            anchor="w",
            bd=0,
        )
        sub_lbl.pack(fill="x", padx=8, pady=(0, 4))

        parts = [card, top_row, title_lbl, sub_lbl]
        if icon_lbl is not None:
            parts.append(icon_lbl)
        all_parts = parts + [pill]

        pressed = {"v": False}

        def _set_bg(bg_col: str, bdr_col: str):
            if not card.winfo_exists():
                return
            card.configure(bg=bg_col, highlightbackground=bdr_col)
            for w in parts[1:]:
                w.configure(bg=bg_col)

        def _on_press(_e):
            pressed["v"] = True
            _set_bg(COLOR_BG_PRESSED, COLOR_BORDER_FOCUS)

        def _on_release(e):
            was = pressed["v"]
            pressed["v"] = False
            _set_bg(COLOR_BG_CARD, border)
            if not was:
                return
            try:
                x0, y0 = card.winfo_rootx(), card.winfo_rooty()
                x1, y1 = x0 + card.winfo_width(), y0 + card.winfo_height()
                if not (x0 - 10 <= e.x_root <= x1 + 10 and y0 - 10 <= e.y_root <= y1 + 10):
                    return
            except Exception:
                pass
            if not self.app.debouncer.allow(key=f"home:{title}"):
                return
            if callable(command):
                command()

        for w in all_parts:
            w.bind("<ButtonPress-1>", _on_press)
            w.bind("<ButtonRelease-1>", _on_release)

        card.invoke = lambda: command() if callable(command) else None
        return card

    def _build_page_tab(self, parent, text: str, *, active: bool, command) -> tk.Label:
        bg = COLOR_BG_ELEVATED if active else COLOR_BG_CARD
        fg = COLOR_TEXT_PRIMARY if active else COLOR_TEXT_SECONDARY
        border = COLOR_BORDER_FOCUS if active else COLOR_BORDER_DEFAULT
        lbl = tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=FONT_MONO_B,
            anchor="center",
            highlightthickness=1,
            highlightbackground=border,
            bd=0,
        )

        def _tap(_e):
            if active:
                return
            if self.app.debouncer.allow(key=f"pager:{text}", cooldown_ms=150):
                command()

        lbl.bind("<ButtonRelease-1>", _tap)
        lbl.invoke = command
        return lbl

    # ------------------------------------------------------------------
    # TIER-3 SELF-DESTRUCT CONFIRMATION SCREEN
    # ------------------------------------------------------------------
    def show_self_destruct_menu(self):
        shell, _token = self.mount_shell(
            title="SELF-DESTRUCT",
            on_back=lambda: self.render(1),
            scrollable=True,
            check_resources={RES_POWER},
        )
        shell.topbar.set_accent_line(COLOR_ACCENT_CRIMSON)

        card = InfoCard(
            shell.content,
            title="CRITICAL WARNING",
            stripe=COLOR_ACCENT_CRIMSON,
            bg=COLOR_ACCENT_CRIMSON_D,
            border=COLOR_ACCENT_CRIMSON,
        )
        card.pack(fill="x", padx=2, pady=(4, 6))
        tk.Label(
            card.body,
            text="This will WIPE ALL DATA from the SD card and render the device unusable.",
            bg=COLOR_ACCENT_CRIMSON_D,
            fg=COLOR_TEXT_PRIMARY,
            font=FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=274,
        ).pack(fill="x", pady=(2, 2))

        def _execute_destruction():
            self.write_console("[!] Initiating self-destruct...")
            self.app.destroy()

        ArmedButton(
            shell.content,
            text="ARM SELF-DESTRUCT",
            confirm_text="CONFIRM WIPE ALL",
            command=_execute_destruction,
            variant="crimson",
            timeout_s=5,
            badge="TIER 3",
            height=40,
        ).pack(fill="x", padx=2, pady=(4, 5))

        TouchButton(
            shell.content,
            text="CANCEL & RETURN TO HOME",
            command=lambda: self.render(1),
            variant="secondary",
            height=38,
        ).pack(fill="x", padx=2, pady=(0, 4))
