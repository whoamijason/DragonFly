"""
dragonfly/ui/raspi/views/explorer_view.py - Monolith Deck Touch Evidence Explorer.

Upgrades over legacy view:
- Replaces legacy folder/file emoji prefixes with crisp zero-tofu Pillow geometric icons.
- Full-viewport readable DataViewerScreen instead of dumping files into a tiny 4-line box.
- Runs `aircrack-ng` for `.cap` inspection ASYNCHRONOUSLY off the Tkinter main thread
  (fixes legacy UI freeze) with TaskCoordinator lock (`RES_CPU_HEAVY`) & `nav_token`.
"""

from __future__ import annotations

import os
import subprocess
import threading

from dragonfly.core.session import SessionManager
from dragonfly.core.subprocess_utils import safe_check_output
from dragonfly.ui.raspi.task_coordinator import RES_CPU_HEAVY
from dragonfly.ui.raspi.theme import (
    COLOR_ACCENT_AMBER,
    COLOR_ACCENT_CRIMSON,
    COLOR_ACCENT_STEEL,
    COLOR_BG_CARD,
    COLOR_TEXT_PRIMARY,
    ROW_GAP,
    ROW_H_COMPACT,
)
from dragonfly.ui.raspi.views.base_view import BaseView
from dragonfly.ui.raspi.widgets import EmptyState, NavRow

TASK_ID_CAP_INSPECT = "explorer_cap_inspect"


class ExplorerView(BaseView):
    """Touch browser for saved audit sessions and full-screen file/capture inspection."""

    def __init__(self, app):
        super().__init__(app)
        self._icon_refs = []

    def render(self):
        self.app.views["home"].render()

    def show_sessions(self, base_dir: str, title: str, on_back_callback):
        """Lists timestamped session directories inside base_dir."""
        sessions = SessionManager.list_sessions(base_dir)
        shell, _token = self.mount_shell(
            title=title[:18],
            on_back=on_back_callback,
            right_pill=f"{len(sessions)} DIR",
            scrollable=True,
            max_items=80,
        )

        if not sessions:
            EmptyState(
                shell.content,
                title="No saved sessions",
                detail=f"Nothing recorded yet in {os.path.basename(base_dir)}/.",
            ).pack(fill="x")
            return

        self._icon_refs = []
        folder_icon = self.icons.get(
            "folder", size=18, fg=COLOR_TEXT_PRIMARY, accent=COLOR_ACCENT_AMBER, bg=COLOR_BG_CARD
        )
        if folder_icon is not None:
            self._icon_refs.append(folder_icon)

        for sess in sessions:
            path = os.path.join(base_dir, sess)
            short = sess.replace("Audit-", "").replace("EvilTwin-NAT-", "NAT ")
            NavRow(
                shell.content,
                text=short[:22],
                subtitle=sess if short != sess else None,
                icon=folder_icon,
                stripe=COLOR_ACCENT_AMBER,
                height=38 if short != sess else ROW_H_COMPACT,
                command=lambda p=path, s_title=title, cb=on_back_callback: self.show_files(p, s_title, cb),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def show_files(self, session_path: str, title: str, on_back_callback):
        """Lists evidence files inside a session directory."""
        base_dir = os.path.dirname(session_path)
        session_name = os.path.basename(session_path)
        files = SessionManager.list_session_files(session_path)

        shell, _token = self.mount_shell(
            title=session_name.replace("Audit-", "")[:18],
            on_back=lambda: self.show_sessions(base_dir, title, on_back_callback),
            right_pill=f"{len(files)} FILE",
            scrollable=True,
            max_items=80,
        )

        if not files:
            EmptyState(
                shell.content,
                title="Empty session",
                detail="No output files recorded in this folder.",
            ).pack(fill="x")
            return

        self._icon_refs = []
        file_icon = self.icons.get(
            "file", size=18, fg=COLOR_TEXT_PRIMARY, accent=COLOR_ACCENT_STEEL, bg=COLOR_BG_CARD
        )
        if file_icon is not None:
            self._icon_refs.append(file_icon)

        for filename in files:
            file_path = os.path.join(session_path, filename)
            ext = os.path.splitext(filename)[1].lstrip(".").upper() or "TXT"
            try:
                sz = os.path.getsize(file_path)
                sz_txt = f"{sz // 1024} KB" if sz >= 1024 else f"{sz} B"
            except OSError:
                sz_txt = ""
            is_cap = filename.endswith(".cap")
            NavRow(
                shell.content,
                text=filename[:22],
                subtitle=sz_txt or None,
                badge="CAP" if is_cap else ext[:4],
                icon=file_icon,
                stripe=COLOR_ACCENT_CRIMSON if is_cap else COLOR_ACCENT_STEEL,
                height=38 if sz_txt else ROW_H_COMPACT,
                command=lambda fp=file_path, sp=session_path, t=title, cb=on_back_callback: self.view_file(
                    fp, on_back=lambda: self.show_files(sp, t, cb)
                ),
            ).pack(fill="x", padx=2, pady=(0, ROW_GAP))

    def view_file(self, file_path: str, on_back=None):
        """
        Displays text/log/json files in a full-viewport DataViewerScreen, or analyzes
        .cap files with aircrack-ng asynchronously off the UI thread.
        """
        back_cb = on_back or self.app.views["home"].render
        fname = os.path.basename(file_path)

        if file_path.endswith(".cap"):
            acq = self.tasks.acquire(
                task_id=TASK_ID_CAP_INSPECT,
                label=f"Inspect {fname[:12]}",
                short_label="AIRCRK",
                module_key="explorer",
                resources={RES_CPU_HEAVY},
                open_fn=back_cb,
                cancellable=False,
                atomic=True,
                show_in_topbar=False,
            )
            if not acq.ok:
                self.mount_message_screen(
                    title="CAP INSPECT",
                    heading="Busy",
                    body=acq.message,
                    on_back=back_cb,
                    stripe=COLOR_ACCENT_AMBER,
                )
                return

            _shell, viewer, token = self.mount_data_viewer(
                title=fname[:18],
                subtitle="Analyzing capture with aircrack-ng (async)...",
                content=f"[*] Running aircrack-ng on {fname}...",
                on_back=back_cb,
            )
            self.write_console(f"[*] Analyzing {fname} with aircrack-ng...")

            def _worker():
                try:
                    out = safe_check_output(
                        ["aircrack-ng", file_path],
                        text=True,
                        stderr=subprocess.STDOUT,
                        timeout=25,
                    )
                except subprocess.CalledProcessError as exc:
                    out = exc.output or str(exc)
                except Exception as exc:
                    out = f"[!] Error analyzing capture: {exc}"
                finally:
                    self.tasks.release(TASK_ID_CAP_INSPECT)

                self.write_console(out)
                self.run_on_ui(lambda: viewer.set_lines(str(out).splitlines()), token=token)

            threading.Thread(target=_worker, daemon=True).start()
            return

        content = SessionManager.read_file(file_path)
        self.write_console(f"--- {fname} ---")
        self.mount_data_viewer(
            title=fname[:18],
            subtitle=os.path.basename(os.path.dirname(file_path)),
            content=content or "(empty file)",
            on_back=back_cb,
        )
