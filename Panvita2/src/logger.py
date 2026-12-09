# File: logger.py
# Description: Structured logging for PanViTa (replaces scattered print calls)
#
# Design notes
# 
# * Every record goes to STDOUT, never to STDERR. The graphical interface
#   (Interface.py) reads STDOUT line by line to drive the progress bar and flags
#   anything arriving on STDERR as "Running with warnings/errors". Keeping the
#   stream stable preserves that behaviour.
# * The console format is intentionally plain (no timestamps, no logger names) so
#   the terminal output stays as readable as the original print() based output.
#   WARNING/ERROR/DEBUG records get a short prefix.
# * The optional log file uses a verbose format, which is what you want when
#   PanViTa runs unattended on a cluster.

import logging
import sys

ROOT_LOGGER_NAME = "panvita"

_configured = False
_collector = None


class ErrorCollector(logging.Handler):
    """Keeps a copy of every error so the run summary can report them.

    Figures and reports are deliberately allowed to fail without aborting the
    analysis, but the failures used to be logged and then forgotten: a run that
    lost three plots still finished with "No error reported!". Everything logged
    at ERROR level is collected here and merged into the run's error list.
    """

    def __init__(self):
        super().__init__(logging.ERROR)
        self.messages = []

    def emit(self, record):
        try:
            self.messages.append(record.getMessage())
        except Exception:  # noqa: BLE001 - logging must never raise
            self.handleError(record)


class PlainConsoleFormatter(logging.Formatter):
    """Human friendly formatter that keeps informational lines untouched."""

    _PREFIXES = {
        logging.DEBUG: "DEBUG: ",
        logging.WARNING: "WARNING: ",
        logging.ERROR: "ERROR: ",
        logging.CRITICAL: "CRITICAL: ",
    }

    def format(self, record):
        message = record.getMessage()
        prefix = self._PREFIXES.get(record.levelno, "")

        # Messages frequently start with newlines to separate blocks on screen.
        # The prefix must come after those newlines, otherwise the blank line
        # separation is lost.
        if prefix and message:
            stripped = message.lstrip("\n")
            leading = message[: len(message) - len(stripped)]
            message = f"{leading}{prefix}{stripped}"
        elif prefix:
            message = prefix.strip()

        if record.exc_info:
            message = f"{message}\n{self.formatException(record.exc_info)}"
        return message


def setup_logging(quiet=False, verbose=False, log_file=None):
    """Configure the PanViTa logger tree.

    Parameters
    ----------
    quiet : bool
        Only warnings and errors are printed on the console.
    verbose : bool
        Enable DEBUG records (external command lines, stack traces, ...).
    log_file : str or None
        When given, a detailed copy of the log is also written to this file.
    """
    global _configured, _collector

    logger = logging.getLogger(ROOT_LOGGER_NAME)
    logger.handlers.clear()
    logger.propagate = False

    if verbose:
        console_level = logging.DEBUG
    elif quiet:
        console_level = logging.WARNING
    else:
        console_level = logging.INFO

    # The console handler stays first: everything the user sees comes from it.
    # Several messages carry emoji (✅ / ❌ / 🐧). A Windows console defaults to
    # cp1252 and raises UnicodeEncodeError on them, which turned into a
    # "--- Logging error ---" traceback in the middle of the run, so the stream
    # is switched to UTF-8 with replacement when the platform allows it.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):  # pragma: no cover
        pass

    console = logging.StreamHandler(stream=sys.stdout)
    console.setLevel(console_level)
    console.setFormatter(PlainConsoleFormatter())
    logger.addHandler(console)

    _collector = ErrorCollector()
    logger.addHandler(_collector)

    logger.setLevel(logging.DEBUG if log_file else console_level)

    if log_file:
        try:
            file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s %(levelname)-8s %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logger.addHandler(file_handler)
        except OSError as exc:  # pragma: no cover - depends on the filesystem
            logger.warning("Could not open the log file %s: %s", log_file, exc)

    _configured = True
    return logger


def collected_errors():
    """Every message logged at ERROR level since the last setup_logging()."""
    return list(_collector.messages) if _collector else []


def get_logger(name=None):
    """Return a child logger, configuring sane defaults on first use.

    Worker processes spawned by ``concurrent.futures`` re-import the modules
    without going through :func:`setup_logging`; the auto configuration keeps
    their messages visible instead of being swallowed by ``logging.lastResort``.
    """
    if not _configured:
        setup_logging()
    if not name:
        return logging.getLogger(ROOT_LOGGER_NAME)
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{name}")
