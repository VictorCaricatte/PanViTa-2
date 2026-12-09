# File: utils.py
# Description: File handling utilities (download, extract, validate, clean)

import gzip
import os
import shutil
import stat
import tarfile
import time
import urllib.error
import urllib.request

from .config import USER_AGENT, PanViTaConfig
from .logger import get_logger

try:  # the wget module only provides a nicer progress bar; it is optional
    import wget
except ImportError:  # pragma: no cover - depends on the environment
    wget = None

LOGGER = get_logger("download")


class DownloadError(RuntimeError):
    """Raised when a file could not be downloaded from any known location."""


#: Socket timeout of a single read. The reference databases are up to 10 MB, so a
#: congested link needs more than the usual 30 seconds.
DOWNLOAD_TIMEOUT = 120

#: A timed out read is transient; the same URL is retried before giving up on it.
DOWNLOAD_RETRIES = 3
DOWNLOAD_BACKOFF = 2.0

class FileHandler:
    #: Set once from the command line (--insecure-ssl). Kept as a class
    #: attribute so the policy is explicit instead of hidden in a global SSL
    #: monkeypatch.
    allow_insecure_ssl = False

    @staticmethod
    def reset_directory(path, attempts=4, delay=0.4):
        """Empty a working directory, tolerating locked files.

        ``shutil.rmtree`` + ``os.mkdir`` is enough on Linux, but on Windows any
        program holding a handle on a file that was just written (antivirus,
        file indexer, backup agent) makes the directory refuse to go away with
        "WinError 5: Access denied" or "WinError 32: file in use" — and that
        used to abort the whole analysis at the very end.

        The strategy is: clear read-only flags and retry a few times; if the
        directory still cannot be removed, empty its contents and keep the
        directory itself; and if even that fails, carry on with a warning,
        because every file inside is about to be overwritten anyway.
        """
        if not os.path.isdir(path):
            os.makedirs(path, exist_ok=True)
            return path

        def force_writable(function, target, exception):
            try:
                os.chmod(target, stat.S_IWRITE)
                function(target)
            except OSError:
                pass

        for attempt in range(1, attempts + 1):
            try:
                try:  # Python 3.12+ renamed the callback
                    shutil.rmtree(path, onexc=lambda f, t, e: force_writable(f, t, e))
                except TypeError:  # pragma: no cover - Python < 3.12
                    shutil.rmtree(path, onerror=force_writable)
            except OSError as exc:
                if attempt == attempts:
                    LOGGER.debug("Could not remove %s: %s", path, exc)
                    break
                time.sleep(delay * attempt)
                continue

            if not os.path.exists(path):
                break
            time.sleep(delay * attempt)

        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
            return path

        # The directory survived: empty it instead of failing the run.
        leftovers = 0
        for name in os.listdir(path):
            target = os.path.join(path, name)
            try:
                if os.path.isdir(target) and not os.path.islink(target):
                    shutil.rmtree(target, ignore_errors=True)
                else:
                    os.chmod(target, stat.S_IWRITE)
                    os.remove(target)
            except OSError:
                leftovers += 1

        if leftovers:
            LOGGER.warning(
                "%s could not be emptied completely (%s file(s) are locked by "
                "another program). The analysis continues and those files will "
                "be overwritten.",
                path, leftovers,
            )
        return path

    @staticmethod
    def configure_ssl(insecure=False):
        """Record and install the TLS policy for every later download."""
        FileHandler.allow_insecure_ssl = bool(insecure)
        PanViTaConfig.setup_ssl_context(insecure=insecure)

    @staticmethod
    def safe_download(url, filename=None, insecure=None, timeout=DOWNLOAD_TIMEOUT,
                      compression=None, retries=DOWNLOAD_RETRIES):
        """Download ``url`` into ``filename`` and return the local path.

        Certificate verification follows the run wide policy: it is only skipped
        when the user passed ``--insecure-ssl`` (or ``insecure=True`` here).

        A slow or congested link makes ``urlopen`` raise "The read operation
        timed out" halfway through a large database. That is transient, so each
        URL is retried a few times with a growing pause before the caller moves
        on to the next mirror.

        ``compression="gz"`` decompresses the download and returns the
        decompressed file.
        """
        if insecure is None:
            insecure = FileHandler.allow_insecure_ssl

        if filename is None:
            filename = url.split('/')[-1]

        target = filename
        if compression == "gz":
            # Keep the compressed download beside the final file.
            target = filename if filename.endswith(".gz") else filename + ".gz"

        errors = []

        # Method 1: urllib with the configured SSL context. Deterministic and
        # honours the certificate policy.
        for attempt in range(1, max(1, retries) + 1):
            try:
                LOGGER.info(
                    "Downloading %s%s", url,
                    f" (attempt {attempt}/{retries})" if attempt > 1 else "",
                )
                context = PanViTaConfig.build_ssl_context(insecure=insecure)
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(
                    request, context=context, timeout=timeout
                ) as response:
                    with open(target, 'wb') as handle:
                        shutil.copyfileobj(response, handle)
                LOGGER.debug("Download finished: %s", target)
                break
            except (urllib.error.URLError, OSError, ValueError) as exc:
                errors.append(f"urllib attempt {attempt}: {exc}")
                if attempt < retries:
                    pause = DOWNLOAD_BACKOFF * attempt
                    LOGGER.warning(
                        "Download failed (%s); retrying in %.0fs...", exc, pause
                    )
                    time.sleep(pause)
                    continue

                LOGGER.warning("Download with urllib failed (%s)", exc)

                # Method 2: the wget module, when installed. It follows the
                # opener installed by PanViTaConfig.setup_ssl_context, so the
                # certificate policy is the same.
                if wget is None:
                    raise DownloadError(
                        f"Could not download {url}: " + "; ".join(errors)
                    ) from exc
                try:
                    LOGGER.info("Retrying with the wget module: %s", url)
                    if os.path.exists(target):
                        os.remove(target)
                    target = wget.download(url, out=target)
                    print("")  # wget writes a progress bar without a newline
                except Exception as wget_exc:  # noqa: BLE001 - wget raises Exception
                    errors.append(f"wget: {wget_exc}")
                    raise DownloadError(
                        f"Could not download {url}: " + "; ".join(errors)
                    ) from wget_exc

        if compression == "gz":
            decompressed = filename[:-3] if filename.endswith(".gz") else filename
            FileHandler.extract_gz_file(target, decompressed)
            os.remove(target)
            return decompressed

        return target

    @staticmethod
    def validate_file(path, min_bytes=0, expected_prefix=None):
        """Sanity check a downloaded file.

        There is no published checksum for most of these databases, so this
        guards against the common failure modes instead: a truncated transfer,
        an empty file, or an HTML error page saved under a .fasta name.

        Raises
        ------
        DownloadError
            When the file is missing, too small or does not start as expected.
        """
        if not os.path.exists(path):
            raise DownloadError(f"{path} was not created")

        size = os.path.getsize(path)
        if size < min_bytes:
            raise DownloadError(
                f"{os.path.basename(path)} is only {size} bytes "
                f"(expected at least {min_bytes}); the download looks truncated"
            )

        if expected_prefix:
            with open(path, encoding='utf-8', errors='replace') as handle:
                head = handle.read(len(expected_prefix) + 512).lstrip()
            if not head.startswith(expected_prefix):
                raise DownloadError(
                    f"{os.path.basename(path)} does not start with "
                    f"'{expected_prefix}'; the server probably returned an "
                    "error page instead of the database"
                )
        return True

    @staticmethod
    def extract_gz_file(gz_file, output_file=None):
        """Extract a .gz file, works on both Windows and Unix"""
        if output_file is None:
            output_file = gz_file[:-3]  # Remove .gz extension

        with gzip.open(gz_file, 'rb') as f_in:
            with open(output_file, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        return output_file

    @staticmethod
    def extract_tar_file(tar_file, extract_dir='.'):
        """Extract tar files using Python's tarfile module"""
        with tarfile.open(tar_file, 'r:*') as tar:
            # filter="data" refuses absolute paths and links escaping the
            # destination (default in Python 3.14, explicit here for 3.9+).
            try:
                tar.extractall(extract_dir, filter="data")
            except TypeError:  # pragma: no cover - Python < 3.11.4
                tar.extractall(extract_dir)

    @staticmethod
    def clean_up_files(current_files, exceptions=None):
        """Clean up temporary files"""
        if exceptions is None:
            exceptions = []

        for i in os.listdir():
            if i not in current_files and i not in exceptions:
                if os.path.isfile(i):
                    try:
                        os.remove(i)
                    except OSError as exc:
                        LOGGER.debug("Could not remove %s: %s", i, exc)
                elif os.path.isdir(i):
                    try:
                        shutil.rmtree(i)
                    except OSError as exc:
                        LOGGER.debug("Could not remove the directory %s: %s", i, exc)
