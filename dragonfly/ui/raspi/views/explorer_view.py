"""
dragonfly/ui/raspi/views/explorer_view.py - Touch evidence explorer for Raspberry Pi.
"""

import os
import tkinter as tk
from tkinter import ttk
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import ScrollableFrame
from dragonfly.core.session import SessionManager
from dragonfly.core.subprocess_utils import safe_check_output


class ExplorerView(BaseView):
    """
    Touch view to browse saved sessions and inspect .txt and .log files.
    """

    def show_sessions(self, base_dir: str, title: str, on_back_callback):
        """Lists session folders inside the touch ScrollableFrame."""
        self.clear_frame()
        self.add_back_button(on_back_callback)

        ttk.Label(self.main_frame, text=title.upper(), style='Title.TLabel').pack(pady=2)

        sessions = SessionManager.list_sessions(base_dir)
        if not sessions:
            ttk.Label(self.main_frame, text="No sessions.", style='Gray.TLabel').pack(pady=10)
            return

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        for s in sessions:
            path = os.path.join(base_dir, s)
            scroll.add_button(
                text=f"📁 {s}",
                style='Gray.TButton',
                command=lambda p=path, s_title=title, cb=on_back_callback: self.show_files(p, s_title, cb)
            )

    def show_files(self, session_path: str, title: str, on_back_callback):
        """Lists files in a specific session."""
        self.clear_frame()
        base_dir = os.path.dirname(session_path)
        self.add_back_button(lambda: self.show_sessions(base_dir, title, on_back_callback))

        session_name = os.path.basename(session_path)
        ttk.Label(self.main_frame, text=session_name[:25], style='Title.TLabel').pack(pady=2)

        files = SessionManager.list_session_files(session_path)
        if not files:
            ttk.Label(self.main_frame, text="Empty session.", style='Gray.TLabel').pack(pady=10)
            return

        scroll = ScrollableFrame(self.main_frame)
        scroll.pack(fill='both', expand=True, padx=2, pady=2)

        for filename in files:
            file_path = os.path.join(session_path, filename)
            scroll.add_button(
                text=f"📄 {filename}",
                style='Red.TButton',
                command=lambda fp=file_path: self.view_file(fp)
            )

        self.show_console(parent=scroll.scrollable_frame)

    def view_file(self, file_path: str):
        """Dumps file contents to the console or inspects .cap captures with aircrack-ng."""
        if file_path.endswith('.cap'):
            self.write_console(f"[*] Analyzing {os.path.basename(file_path)} with aircrack-ng...")
            import subprocess
            try:
                out = safe_check_output(f"aircrack-ng '{file_path}'", shell=True, text=True, stderr=subprocess.STDOUT)
                self.write_console(out)
            except subprocess.CalledProcessError as e:
                self.write_console(e.output or str(e))
            except Exception as e:
                self.write_console(f"[!] Error: {e}")
        else:
            content = SessionManager.read_file(file_path)
            self.write_console(f"--- {os.path.basename(file_path)} ---")
            self.write_console(content)
