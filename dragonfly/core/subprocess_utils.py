"""
dragonfly/core/subprocess_utils.py - Safe subprocess launching and job control signals.

All external commands are launched without a controlling terminal (closed stdin
and dedicated session). This prevents any child process from reading from the TTY
or suspending the application via SIGTTIN/SIGTTOU when sudo forwards signals to
its process group.
"""

import os
import signal
import subprocess


def ignore_job_control_signals():
    """
    Ignores SIGTTIN/SIGTTOU so the application is never suspended by TTY access.

    On Raspberry Pi the app runs as root on a virtual console; sudo with
    ``use_pty`` may forward these signals to Python's process group and freeze
    the UI. Ignoring them is harmless for Tkinter.
    """
    for name in ("SIGTTIN", "SIGTTOU"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, signal.SIG_IGN)
        except (OSError, ValueError):
            pass


def _with_safe_defaults(kwargs):
    """Adds closed stdin and a new session unless the caller overrides them."""
    safe = dict(kwargs)
    safe.setdefault("stdin", subprocess.DEVNULL)
    if os.name == "posix":
        # start_new_session creates a new process group and session: killpg on
        # the child never hits the app and sudo cannot forward terminal signals.
        safe.setdefault("start_new_session", True)
    return safe


def safe_popen(args, **kwargs):
    """subprocess.Popen without a controlling terminal."""
    return subprocess.Popen(args, **_with_safe_defaults(kwargs))


def safe_run(args, **kwargs):
    """subprocess.run without a controlling terminal."""
    return subprocess.run(args, **_with_safe_defaults(kwargs))


def safe_check_output(args, **kwargs):
    """subprocess.check_output without a controlling terminal."""
    return subprocess.check_output(args, **_with_safe_defaults(kwargs))


def signal_process_group(proc, sig):
    """
    Sends ``sig`` to the target process's process group.

    Never signals our own process group: if the child ended up in our group
    (e.g. a legacy Popen without a new session), the signal is sent only to the
    child so the app is never frozen.
    """
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except Exception:
        pass

    if os.name == "posix":
        try:
            pgid = os.getpgid(proc.pid)
        except (ProcessLookupError, PermissionError, OSError):
            pgid = None
        if pgid is not None and pgid != os.getpgrp():
            try:
                os.killpg(pgid, sig)
                return
            except (ProcessLookupError, PermissionError, OSError):
                pass

    try:
        proc.send_signal(sig)
    except (ProcessLookupError, ValueError, OSError):
        pass


def terminate_process_group(proc, timeout=3):
    """Terminates the process and its group with SIGTERM, then SIGKILL if unresponsive."""
    if proc is None:
        return
    signal_process_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=timeout)
        return
    except subprocess.TimeoutExpired:
        pass
    except Exception:
        return

    signal_process_group(proc, signal.SIGKILL)
    try:
        proc.wait(timeout=1)
    except Exception:
        pass
