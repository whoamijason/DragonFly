"""
dragonfly/ui/desktop/views/explorer_view.py - Generic results and evidence explorer.
Allows browsing session folders and reading report, capture, and credential files.
"""

import os
import customtkinter as ctk
from dragonfly.ui.desktop.views.base_view import BaseView
from dragonfly.ui.desktop.theme import (
    COLOR_BTN_RED,
    COLOR_BTN_HOVER,
    COLOR_BTN_GRAY,
    COLOR_BTN_GRAY_HOVER,
    COLOR_BTN_DANGER
)
from dragonfly.core.session import SessionManager


class ExplorerView(BaseView):
    """
    Modular view for browsing audit sessions and viewing saved evidence.
    """

    def show_sessions(self, base_dir: str, title: str, on_back_callback):
        """Displays the list of saved audit folders."""
        self.clear_frame()
        self.add_back_button(on_back_callback)

        ctk.CTkLabel(self.main_frame, text=title.upper(), font=ctk.CTkFont(size=20, weight="bold")).pack(pady=10)

        sessions = SessionManager.list_sessions(base_dir)
        if not sessions:
            ctk.CTkLabel(self.main_frame, text="No sessions recorded in this directory.",
                         text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=350)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for session in sessions:
            path = os.path.join(base_dir, session)
            btn = ctk.CTkButton(
                frame,
                text=f"📁 {session}",
                fg_color=COLOR_BTN_GRAY,
                hover_color=COLOR_BTN_GRAY_HOVER,
                anchor="w",
                command=lambda p=path, s_title=title, cb=on_back_callback: self.show_files(p, s_title, cb)
            )
            btn.pack(fill="x", pady=3)

    def show_files(self, session_path: str, title: str, on_back_callback):
        """Displays the files contained inside a session folder."""
        self.clear_frame()
        base_dir = os.path.dirname(session_path)
        self.add_back_button(lambda: self.show_sessions(base_dir, title, on_back_callback))

        session_name = os.path.basename(session_path)
        ctk.CTkLabel(self.main_frame, text=f"FILES IN: {session_name}",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=10)

        files = SessionManager.list_session_files(session_path)
        if not files:
            ctk.CTkLabel(self.main_frame, text="This session contains no files.", text_color="#aaaaaa").pack(pady=20)
            return

        frame = ctk.CTkScrollableFrame(self.main_frame, height=300)
        frame.pack(fill="both", expand=True, padx=20, pady=10)

        for filename in files:
            file_path = os.path.join(session_path, filename)
            btn = ctk.CTkButton(
                frame,
                text=f"📄 {filename}",
                fg_color=COLOR_BTN_RED,
                hover_color=COLOR_BTN_HOVER,
                anchor="w",
                command=lambda fp=file_path: self.view_file_content(fp)
            )
            btn.pack(fill="x", pady=3)

        self.show_console()

    def view_file_content(self, file_path: str):
        """Displays the contents of a file in the console."""
        content = SessionManager.read_file(file_path)
        self.write_console("\n=======================================================")
        self.write_console(f"[*] Viewing: {os.path.basename(file_path)}")
        self.write_console("=======================================================\n")
        self.write_console(content)
