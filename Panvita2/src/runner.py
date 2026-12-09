# File: runner.py
# Description: Safe execution of external tools (DIAMOND, BLAST+, PROKKA)
#
# Replaces the previous os.system() calls. Building the command as a list and
# calling subprocess.run() without a shell means:
#   * paths containing spaces or shell metacharacters are no longer a problem
#     (no shell injection, no silently broken commands);
#   * the return code and stderr of the tool are available, so failures can be
#     reported instead of producing an empty output file.

import os
import shlex
import subprocess

from .logger import get_logger

LOGGER = get_logger("runner")


class ToolExecutionError(RuntimeError):
    """Raised when an external tool exits with a non-zero return code."""

    def __init__(self, command, returncode, stderr=""):
        self.command = command
        self.returncode = returncode
        self.stderr = stderr or ""
        super().__init__(
            f"{os.path.basename(str(command[0]))} failed with exit code {returncode}"
            + (f": {self.stderr.strip()}" if self.stderr.strip() else "")
        )


def format_command(command):
    """Return a copy/pasteable representation of an argument list."""
    return " ".join(shlex.quote(str(part)) for part in command)


def run_command(command, check=True, description=None, timeout=None, cwd=None):
    """Run an external command without a shell.

    Parameters
    ----------
    command : list
        Program plus arguments. Every element is converted with ``str()``.
    check : bool
        Raise :class:`ToolExecutionError` when the command fails.
    description : str or None
        Short human readable label used in the log messages.
    timeout : float or None
        Maximum run time in seconds.
    cwd : str or None
        Working directory for the child process.

    Returns
    -------
    subprocess.CompletedProcess
    """
    command = [str(part) for part in command]
    label = description or os.path.basename(command[0])

    LOGGER.debug("Running %s: %s", label, format_command(command))

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            check=False,
        )
    except FileNotFoundError as exc:
        LOGGER.error("%s was not found (%s)", label, command[0])
        if check:
            raise ToolExecutionError(command, 127, str(exc)) from exc
        return subprocess.CompletedProcess(command, 127, "", str(exc))
    except subprocess.TimeoutExpired as exc:
        LOGGER.error("%s timed out after %s seconds", label, timeout)
        if check:
            raise ToolExecutionError(command, 124, str(exc)) from exc
        return subprocess.CompletedProcess(command, 124, "", str(exc))

    if completed.stderr and completed.stderr.strip():
        level = LOGGER.error if completed.returncode != 0 else LOGGER.debug
        level("%s reported: %s", label, completed.stderr.strip())

    if completed.returncode != 0:
        LOGGER.error(
            "%s failed (exit code %s). Command: %s",
            label,
            completed.returncode,
            format_command(command),
        )
        if check:
            raise ToolExecutionError(command, completed.returncode, completed.stderr)

    return completed


def executable_available(path):
    """True when ``path`` points to an existing file or is on the PATH."""
    if not path:
        return False
    if os.path.isfile(path):
        return True
    import shutil

    return shutil.which(str(path)) is not None
