#!/usr/bin/env python3
"""
DragonFly System - Red Team Toolbox (Raspberry Pi Edition)
Entry point for Raspberry Pi Zero 2 WH with a 320x240 touchscreen on Raspberry Pi OS Lite.
"""

import sys
import os

# Ensure the working directory is the project root for relative paths
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

os.chdir(PROJECT_DIR)

from dragonfly.core.subprocess_utils import ignore_job_control_signals
from dragonfly.ui.raspi.app import run_raspi_app

# Prevent sudo/children using use_pty from freezing the UI with SIGTTIN/SIGTTOU.
ignore_job_control_signals()

if __name__ == "__main__":
    run_raspi_app()
