# File: dependences.py
# Description: Management of external tools (BLAST, DIAMOND)


import os
import shutil
import zipfile

from .config import PanViTaConfig
from .logger import get_logger
from .utils import DownloadError, FileHandler

LOGGER = get_logger("dependences")

DIAMOND_VERSION = "v2.2.2"
BLAST_VERSION = "2.17.0"


class DependencyManager:
    def __init__(self):
        self.home = os.path.dirname(os.path.abspath(__file__))
        self.config_file = os.path.join(self.home, ".panvita.dp.paths")
        self.dppath = self._get_dependency_path()

    def _get_dependency_path(self):
        """Get or create the dependency path"""
        if os.path.exists(self.config_file):
            with open(self.config_file) as file:
                dppath = file.readline().strip()
        else:
            dppath = os.path.join(os.getcwd(), "Dependences")
            with open(self.config_file, "w") as file:
                file.write(dppath)

        # The directory name is read from the configuration file, so it is not
        # necessarily called "Dependences": test the actual path.
        if not os.path.isdir(dppath):
            LOGGER.info("Creating the dependencies directory: %s", dppath)
            os.makedirs(dppath, exist_ok=True)

        return dppath

    def check_dependencies(self, insecure_ssl=False, need_diamond=True, need_blast=True):
        """Check and download the external aligners.

        BLAST+ is a ~250 MB download. It is skipped when the user explicitly
        asked for DIAMOND only and no nucleotide database is selected, because in
        that case neither blastp/tblastn nor makeblastdb have anything to do.
        """
        LOGGER.info("\nChecking your dependences...")

        # Check system dependencies first
        if not PanViTaConfig.check_system_dependencies():
            LOGGER.error(
                "\n❌ Encerrando devido à falta de dependências críticas do sistema."
            )
            if PanViTaConfig.is_windows():
                LOGGER.error(
                    "Por favor, instale o Microsoft Visual C++ Redistributable e "
                    "tente novamente."
                )
            else:
                LOGGER.error(
                    "Por favor, instale as bibliotecas de desenvolvimento e tente "
                    "novamente."
                )
            raise SystemExit(1)

        # Install the TLS policy for every download of this run.
        FileHandler.configure_ssl(insecure=insecure_ssl)

        if need_diamond:
            try:
                self._check_diamond()
            except (DownloadError, OSError) as exc:
                LOGGER.error("DIAMOND could not be installed automatically: %s", exc)

        if need_blast:
            try:
                self._check_blast()
            except (DownloadError, OSError) as exc:
                LOGGER.error("BLAST could not be installed automatically: %s", exc)
        else:
            LOGGER.info(
                "Skipping the BLAST+ download (~250 MB): DIAMOND was requested "
                "and no nucleotide database is selected. Run without -diamond, "
                "or with a nucleotide database, to install it."
            )

        return self.dppath

    def _check_diamond(self):
        """Check and download DIAMOND if needed"""
        diamond_exe = "diamond.exe" if PanViTaConfig.is_windows() else "diamond"
        if diamond_exe in os.listdir(self.dppath):
            return

        LOGGER.info("You may not have DIAMOND.\nWe will try to get it.\n")
        current_files = os.listdir()

        if PanViTaConfig.is_windows():
            diamond_file = FileHandler.safe_download(
                "https://github.com/bbuchfink/diamond/releases/download/"
                f"{DIAMOND_VERSION}/diamond-windows.zip"
            )
            with zipfile.ZipFile(diamond_file, 'r') as zip_ref:
                zip_ref.extractall('.')
        else:
            diamond_file = FileHandler.safe_download(
                "https://github.com/bbuchfink/diamond/releases/download/"
                f"{DIAMOND_VERSION}/diamond-linux64.tar.gz"
            )
            FileHandler.extract_tar_file(diamond_file)
            os.chmod(diamond_exe, 0o755)

        os.replace(diamond_exe, os.path.join(self.dppath, diamond_exe))
        FileHandler.clean_up_files(current_files)
        LOGGER.info("\nDIAMOND - Download complete!")

    def _check_blast(self):
        """Check and download BLAST if needed"""
        blast_exe = "blastp.exe" if PanViTaConfig.is_windows() else "blastp"
        if blast_exe in os.listdir(self.dppath):
            return

        LOGGER.info("You may not have BLAST.\nWe will try to get it.\n")
        current_files = os.listdir()

        if PanViTaConfig.is_windows():
            self._download_blast_windows()
        else:
            self._download_blast_linux()

        FileHandler.clean_up_files(current_files)
        LOGGER.info("BLAST - Download complete!")

        # Verify BLAST installation
        blast_path = os.path.join(self.dppath, blast_exe)
        if os.path.exists(blast_path):
            LOGGER.info("✅ BLAST installation verified successfully!")
        else:
            LOGGER.error("❌ BLAST installation verification failed!")

    def _find_blast_directory(self):
        for item in os.listdir('.'):
            if item.startswith('ncbi-blast') and os.path.isdir(item):
                return item
        return None

    def _copy_blast_binaries(self, blast_dir, make_executable=False):
        """Copy every file of <blast_dir>/bin into the dependencies folder."""
        bin_dir = os.path.join(blast_dir, "bin")
        copied = 0

        for file_name in os.listdir(bin_dir):
            src_path = os.path.join(bin_dir, file_name)
            dst_path = os.path.join(self.dppath, file_name)

            if not os.path.isfile(src_path):
                continue
            try:
                shutil.copy2(src_path, dst_path)
                if make_executable:
                    os.chmod(dst_path, 0o755)
                copied += 1
                LOGGER.debug("  - Copied %s", file_name)
            except OSError as exc:
                LOGGER.warning("  - Could not copy %s: %s", file_name, exc)

        LOGGER.info("Total files copied: %s", copied)
        return copied

    def _download_blast_windows(self):
        """Download and install BLAST for Windows"""
        LOGGER.info("Downloading BLAST for Windows (with all dependencies)...")
        blast_file = FileHandler.safe_download(
            "https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/LATEST/"
            f"ncbi-blast-{BLAST_VERSION}+-x64-win64.tar.gz"
        )
        FileHandler.extract_tar_file(blast_file)

        blast_dir = self._find_blast_directory()
        if blast_dir and os.path.isdir(os.path.join(blast_dir, "bin")):
            LOGGER.info("Found BLAST directory: %s", blast_dir)
            LOGGER.info("Copying ALL BLAST files (including DLLs)...")
            self._copy_blast_binaries(blast_dir)
        else:
            LOGGER.error(
                "Could not find the BLAST bin directory. Manual installation "
                "may be required."
            )

    def _download_blast_linux(self):
        """Download and install BLAST for Linux"""
        LOGGER.info("Downloading BLAST for Linux...")
        blast_file = FileHandler.safe_download(
            "https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/LATEST/"
            f"ncbi-blast-{BLAST_VERSION}+-x64-linux.tar.gz"
        )
        FileHandler.extract_tar_file(blast_file)

        blast_dir = self._find_blast_directory()
        if blast_dir and os.path.isdir(os.path.join(blast_dir, "bin")):
            LOGGER.info("Found BLAST directory: %s", blast_dir)
            LOGGER.info("Copying ALL BLAST files to dependencies folder...")
            self._copy_blast_binaries(blast_dir, make_executable=True)
        else:
            LOGGER.error(
                "Could not find the BLAST bin directory. Manual installation "
                "may be required."
            )
