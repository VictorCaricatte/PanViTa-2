# File: config.py
# Description: Configuration and system checks for PanViTa


import ctypes
import ctypes.util
import platform
import ssl
import urllib.request

from .logger import get_logger

LOGGER = get_logger("config")

USER_AGENT = "PanViTa/2.0 (+https://doi.org/10.3389/fbinf.2023.1070406)"


class PanViTaConfig:
    VERSION = "2.0.0"

    #: True when certificate verification has been disabled for this run.
    ssl_verification_disabled = False

    @staticmethod
    def is_windows():
        return platform.system().lower() == 'windows'

    @staticmethod
    def setup_ssl_context(insecure=False):
        """Install the HTTPS context used by every download.

        By default certificates ARE verified: PanViTa downloads databases over
        the network and a silent man-in-the-middle would poison every downstream
        result. Verification is only disabled when the user explicitly asks for
        it with ``--insecure-ssl`` (useful on corporate networks with a broken
        certificate store), and then it is announced loudly.

        Returns the installed :class:`ssl.SSLContext`.
        """
        if insecure:
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            PanViTaConfig.ssl_verification_disabled = True
            LOGGER.warning(
                "\n%s\n"
                "TLS certificate verification is DISABLED (--insecure-ssl).\n"
                "Downloaded databases cannot be trusted to come from the real\n"
                "source. Use this only on a network you control, and prefer\n"
                "fixing the local certificate store instead.\n%s",
                "=" * 60,
                "=" * 60,
            )
        else:
            ssl_context = ssl.create_default_context()
            PanViTaConfig.ssl_verification_disabled = False
            LOGGER.debug("Downloads will verify TLS certificates.")

        # urllib (and therefore the wget module, which builds on it) uses this
        # opener. Installing it here keeps the policy in a single place instead
        # of monkeypatching ssl._create_default_https_context globally.
        try:
            opener = urllib.request.build_opener(
                urllib.request.HTTPSHandler(context=ssl_context)
            )
            opener.addheaders = [("User-Agent", USER_AGENT)]
            urllib.request.install_opener(opener)
        except (ValueError, OSError) as exc:  # pragma: no cover - platform issue
            LOGGER.warning("Could not install the HTTPS opener: %s", exc)

        return ssl_context

    @staticmethod
    def build_ssl_context(insecure=False):
        """Return a context for a single request without touching global state."""
        context = ssl.create_default_context()
        if insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        return context

    @staticmethod
    def check_windows_dependencies():
        """Check for required Windows dependencies like Visual C++ Redistributable"""
        if not PanViTaConfig.is_windows():
            return True

        # Check for msvcp140.dll (Visual C++ 2015-2022 Redistributable)
        try:
            # Try to load the DLL
            ctypes.cdll.LoadLibrary("msvcp140.dll")
            LOGGER.info("✅ Visual C++ Redistributable found.")
            return True
        except OSError:
            LOGGER.error("❌ Microsoft Visual C++ Redistributable is missing!")
            LOGGER.error(
                "\n%s\n"
                "CRITICAL ERROR: System missing required dependencies\n"
                "%s\n"
                "DIAMOND/BLAST requires the Microsoft Visual C++ Redistributable.\n"
                "This is likely the reason for the error you are experiencing.\n\n"
                "SOLUTION:\n"
                "1. Download and install Microsoft Visual C++ Redistributable:\n"
                "   https://docs.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist\n"
                "2. Or download directly:\n"
                "   x64: https://aka.ms/vs/17/release/vc_redist.x64.exe\n"
                "   x86: https://aka.ms/vs/17/release/vc_redist.x86.exe\n\n"
                "3. After installation, restart your computer and run PanVITA again.\n"
                "%s",
                "=" * 60,
                "=" * 60,
                "=" * 60,
            )
            return False

    @staticmethod
    def check_linux_dependencies():
        """Check for required Linux dependencies like glibc, libstdc++, etc."""
        if PanViTaConfig.is_windows():
            return True

        LOGGER.info("🐧 Checking Linux dependencies...")
        dependencies_ok = True

        # Check essential shared libraries
        essential_libs = {
            'c': 'GNU C Library (glibc)',
            'stdc++': 'GNU Standard C++ Library',
            'gcc_s': 'GCC Runtime Library',
            'gomp': 'OpenMP Runtime Library'
        }

        for lib_name, description in essential_libs.items():
            try:
                lib_path = ctypes.util.find_library(lib_name)
                if lib_path:
                    # Try to load the library
                    ctypes.CDLL(lib_path)
                    LOGGER.info("✅ %s - OK", description)
                else:
                    LOGGER.warning("❌ %s - NOT FOUND", description)
                    dependencies_ok = False
            except OSError as exc:
                LOGGER.warning("❌ %s - ERROR: %s", description, exc)
                dependencies_ok = False

        if not dependencies_ok:
            LOGGER.error(
                "\n%s\n"
                "CRITICAL ERROR: Missing system dependencies\n"
                "%s\n"
                "DIAMOND/BLAST requires system runtime libraries.\n"
                "This is likely the reason for the error you are experiencing.\n\n"
                "SOLUTION:\n"
                "Run the diagnostic script:\n"
                "   python3 check_dependencies_linux.py\n\n"
                "Or install the dependencies:\n"
                "Ubuntu/Debian:\n"
                "   sudo apt install build-essential libstdc++6 libgomp1\n"
                "CentOS/RHEL:\n"
                "   sudo yum groupinstall 'Development Tools'\n"
                "   sudo yum install libstdc++-devel libgomp\n"
                "%s",
                "=" * 60,
                "=" * 60,
                "=" * 60,
            )

        return dependencies_ok

    @staticmethod
    def check_system_dependencies():
        """Check system dependencies for both Windows and Linux"""
        if PanViTaConfig.is_windows():
            return PanViTaConfig.check_windows_dependencies()
        else:
            return PanViTaConfig.check_linux_dependencies()
