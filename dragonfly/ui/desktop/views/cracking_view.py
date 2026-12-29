"""
dragonfly/ui/desktop/views/cracking_view.py - Offline WPA/WPA2 wordlist audit view with aircrack-ng for Desktop.
"""

import os
from tkinter import filedialog
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_DANGER,
    COLOR_BTN_DANGER_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    COLOR_BTN_DISABLED
)
from dragonfly.config import BASE_DIR_WIFI, DEFAULT_WORDLIST
from dragonfly.core.session import SessionManager


class CrackingView(BaseView):
    """
    Offline wordlist audit view for captured .cap handshake files.
    """

    def __init__(self, app):
        super().__init__(app)
        self.wordlist_var = ctk.StringVar(value=DEFAULT_WORDLIST if os.path.exists(DEFAULT_WORDLIST) else "")
        self.btn_start = None
        self.btn_stop = None

    def render(self):
        """Step 1: Select the handshake session folder."""
        self.clear_frame()
        self.add_back_button(self.app.views['home'].render)

        ctk.CTkLabel(self.main_frame, text="WPA CRACKING (AIRCRACK-NG)", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=10)
        ctk.CTkLabel(self.main_frame, text="Select the session with the target .cap file:", text_color="#aaaaaa").pack(pady=5)

        sessions = SessionManager.list_sessions(BASE_DIR_WIFI)
        if not sessions:
            ctk.CTkLabel(self.main_frame, text="No captures saved in Results_Handshake/.", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for session in sessions:
            path = os.path.join(BASE_DIR_WIFI, session)
            ctk.CTkButton(
                frame,
                text=f"📁 {session}",
                fg_color=COLOR_BTN_GRAY,
                hover_color=COLOR_BTN_GRAY_HOVER,
                anchor="w",
                command=lambda p=path: self._select_cap_file(p)
            ).pack(fill="x", pady=3)

    def _select_cap_file(self, session_path: str):
        """Step 2: Select a .cap file inside the session."""
        self.clear_frame()
        self.add_back_button(self.render)

        session_name = os.path.basename(session_path)
        ctk.CTkLabel(self.main_frame, text=f"SELECT .CAP FILE\n({session_name})",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        files = [f for f in SessionManager.list_session_files(session_path) if f.endswith(".cap")]
        if not files:
            ctk.CTkLabel(self.main_frame, text="No .cap files found in this session.", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=250)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for filename in files:
            cap_path = os.path.join(session_path, filename)
            ctk.CTkButton(
                frame,
                text=f"🔑 {filename}",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda cp=cap_path: self._configure_attack(cp)
            ).pack(fill="x", pady=3)

    def _configure_attack(self, cap_path: str):
        """Step 3: Configure wordlist and launch the offline audit."""
        self.clear_frame()
        self.add_back_button(lambda: self._select_cap_file(os.path.dirname(cap_path)))

        ctk.CTkLabel(self.main_frame, text="CONFIGURE WPA WORDLIST AUDIT", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=10)
        ctk.CTkLabel(self.main_frame, text=f"Target File: {os.path.basename(cap_path)}",
                     font=ctk.CTkFont(size=14), text_color="#aaaaaa").pack(pady=5)

        # Wordlist configuration
        wordlist_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        wordlist_frame.pack(fill="x", padx=40, pady=10)

        ctk.CTkLabel(wordlist_frame, text="Wordlist:").pack(side="left", padx=5)
        entry_wordlist = ctk.CTkEntry(wordlist_frame, textvariable=self.wordlist_var, width=350)
        entry_wordlist.pack(side="left", padx=5)

        def browse():
            path = filedialog.askopenfilename(
                title="Select Wordlist",
                filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
            )
            if path:
                self.wordlist_var.set(path)

        ctk.CTkButton(
            wordlist_frame,
            text="Browse...",
            width=80,
            fg_color=COLOR_BTN_GRAY,
            hover_color=COLOR_BTN_GRAY_HOVER,
            command=browse
        ).pack(side="left", padx=5)

        # Control buttons
        ctrl_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=40, pady=15)

        self.btn_start = ctk.CTkButton(
            ctrl_frame,
            text="START WORDLIST AUDIT",
            fg_color=COLOR_BTN_DANGER,
            hover_color=COLOR_BTN_DANGER_HOVER,
            height=40,
            command=lambda: self._start_crack(cap_path)
        )
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.btn_stop = ctk.CTkButton(
            ctrl_frame,
            text="STOP AUDIT",
            fg_color=COLOR_BTN_DISABLED,
            state="disabled",
            height=40,
            command=self._stop_crack
        )
        self.btn_stop.pack(side="left", fill="x", expand=True, padx=(5, 0))

        self.show_console()

    def _start_crack(self, cap_path: str):
        wordlist = self.wordlist_var.get().strip()
        if not wordlist or not os.path.exists(wordlist):
            self.write_console(f"\n[!] ERROR: Wordlist does not exist: {wordlist}")
            return

        if self.btn_start and self.btn_start.winfo_exists():
            self.btn_start.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
        if self.btn_stop and self.btn_stop.winfo_exists():
            self.btn_stop.configure(state="normal", fg_color=COLOR_BTN_DANGER)

        def on_finish(rc):
            def restore():
                if self.btn_start and self.btn_start.winfo_exists():
                    self.btn_start.configure(state="normal", fg_color=COLOR_BTN_DANGER)
                if self.btn_stop and self.btn_stop.winfo_exists():
                    self.btn_stop.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
            self.run_on_ui(restore)

        self.services.cracking.start_crack(
            cap_path=cap_path,
            wordlist_path=wordlist,
            on_output=self.write_console,
            on_finish=on_finish
        )

    def _stop_crack(self):
        if self.btn_stop and self.btn_stop.winfo_exists():
            self.btn_stop.configure(state="disabled", fg_color=COLOR_BTN_DISABLED)
        self.services.cracking.stop_crack(on_output=self.write_console)
