"""
dragonfly/core/executor.py - Asynchronous and synchronous system command executor.
Isolates OS interaction and manages output streaming to the graphical interface.
"""

import subprocess
import threading
import signal
from dragonfly.core.subprocess_utils import safe_popen, safe_run, signal_process_group


class CommandExecutor:
    """
    Executes system commands synchronously or asynchronously in dedicated threads.
    Supports line-by-line output streaming and safe forced cancellation.
    """

    def __init__(self):
        self._active_proc = None
        self._lock = threading.Lock()
        self._is_running = False

    @property
    def is_running(self):
        with self._lock:
            return self._is_running

    def run_async(self, command, on_output=None, on_finish=None, use_shell=True):
        """
        Launches a command in a background (daemon) thread.
        :param command: Command string or list of arguments.
        :param on_output: Callback (text: str) for each generated line.
        :param on_finish: Callback (returncode: int) invoked upon completion.
        :param use_shell: Boolean indicating whether to use the shell interpreter.
        :return: The started threading.Thread object.
        """
        def worker():
            with self._lock:
                self._is_running = True

            cmd_display = command if isinstance(command, str) else " ".join(command)
            if on_output:
                on_output(f"\nroot@dragonfly:~# {cmd_display}")

            proc = None
            try:
                proc = safe_popen(
                    command,
                    shell=use_shell,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )

                with self._lock:
                    self._active_proc = proc

                # Real-time line-by-line reading
                for line in iter(proc.stdout.readline, ''):
                    if line:
                        cleaned = line.rstrip()
                        if on_output:
                            on_output(cleaned)

                proc.stdout.close()
                returncode = proc.wait()

                if on_output:
                    on_output("\n[+] Task completed.")

                if on_finish:
                    on_finish(returncode)

            except Exception as e:
                if on_output:
                    on_output(f"\n[!] Execution ERROR: {e}")
                if on_finish:
                    on_finish(-1)
            finally:
                with self._lock:
                    self._active_proc = None
                    self._is_running = False

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def stop_current(self):
        """
        Forcibly stops the currently running process and its process group.
        """
        with self._lock:
            proc = self._active_proc

        if proc is None:
            return

        # SIGTERM to child process group; signal_process_group never reaches our own group.
        signal_process_group(proc, signal.SIGTERM)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            signal_process_group(proc, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    def run_sync(self, command, use_shell=True, timeout=None):
        """
        Executes a command synchronously and returns (stdout, stderr, returncode).
        """
        try:
            res = safe_run(
                command,
                shell=use_shell,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return res.stdout, res.stderr, res.returncode
        except subprocess.TimeoutExpired:
            return "", "Timeout expired", -1
        except Exception as e:
            return "", str(e), -1
