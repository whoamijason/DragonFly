#!/usr/bin/env python3
"""
DragonFly System - Red Team Toolbox (Desktop Edition)
Entry point for Linux workstations (Kali, Parrot, Ubuntu, Arch, Fedora).
"""

import sys
import os

# Ensure the project root is in PYTHONPATH
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from dragonfly.core.subprocess_utils import ignore_job_control_signals
from dragonfly.ui.desktop.app import run_desktop_app

# Prevent sudo/children using use_pty from freezing the UI with SIGTTIN/SIGTTOU.
ignore_job_control_signals()

if __name__ == "__main__":
    run_desktop_app()
