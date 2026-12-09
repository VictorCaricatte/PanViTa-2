# File: bank.py
# Description: Database management (download, validation and indexing)

import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import db_sources

from .config import PanViTaConfig
from .logger import get_logger
from .runner import ToolExecutionError, executable_available, run_command
from .utils import DownloadError, FileHandler

LOGGER = get_logger("databases")

#: Database downloads are I/O bound, so a handful of parallel transfers turns the
#: first run (or an -update) from minutes of waiting into one round trip.
MAX_DOWNLOAD_WORKERS = 6


class DatabaseManager:
    def __init__(self, dppath):
        self.home = os.path.dirname(os.path.abspath(__file__))
        self.config_file = os.path.join(self.home, ".panvita.db.paths")
        self.dppath = dppath
        self.dbpath = self._get_database_path()

    # Paths and helpers

    def _get_database_path(self):
        """Get or create the database path"""
        if os.path.exists(self.config_file):
            with open(self.config_file) as file:
                dbpath = file.readline().strip()
        else:
            dbpath = os.path.join(os.getcwd(), "DB")
            with open(self.config_file, "w") as file:
                file.write(dbpath)

        # The directory name comes from the configuration file and is not
        # necessarily called "DB": check the real path instead of looking for a
        # hardcoded name inside the parent directory.
        if not os.path.isdir(dbpath):
            LOGGER.info("Creating the database directory: %s", dbpath)
            os.makedirs(dbpath, exist_ok=True)

        return dbpath

    def _tool_path(self, name):
        """Absolute path of a bundled BLAST+/DIAMOND executable."""
        executable = f"{name}.exe" if PanViTaConfig.is_windows() else name
        return os.path.join(self.dppath, executable)

    def _diamond_executable(self, provided=None):
        """Resolve the DIAMOND executable.

        ``check_databases`` used to receive whatever aligner the user selected,
        so running with ``-blast`` ended up calling ``blastp makedb``. Only a
        path that really points to DIAMOND is accepted here.
        """
        if provided and "diamond" in os.path.basename(str(provided)).lower():
            return provided
        return self._tool_path("diamond")

    def _fix_fasta_headers(self, filepath):
        """Fix split headers in downloaded FASTA files to prevent alignment errors"""
        if not os.path.exists(filepath):
            return

        LOGGER.debug(
            "Checking and fixing possible broken headers in %s...",
            os.path.basename(filepath),
        )
        with open(filepath, encoding='utf-8', errors='replace') as infile:
            lines = infile.readlines()

        with open(filepath, 'w', encoding='utf-8') as outfile:
            header = ""
            sequence = []

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                if line.startswith(">"):
                    if header:
                        outfile.write(header + "\n")
                        outfile.write("\n".join(sequence) + "\n")
                    header = line
                    sequence = []
                else:
                    if re.search(r'[^A-Za-z\-\*]', line):
                        header += " " + line
                    else:
                        sequence.append(line)

            if header:
                outfile.write(header + "\n")
                outfile.write("\n".join(sequence) + "\n")

    # Public entry point

    def check_databases(self, diamond_exe=None, custom_db_path=None, max_workers=None,
                        build_blast_indexes=True):
        """Check, download and index every reference database.

        Downloads run in parallel (they are independent I/O), indexing runs
        sequentially afterwards because it is CPU bound and every index writes
        into the same directory.
        """
        LOGGER.info("\nChecking your databases...")
        diamond_exe = self._diamond_executable(diamond_exe)

        self._download_missing_files(max_workers=max_workers)

        if not build_blast_indexes:
            LOGGER.info(
                "Only the DIAMOND indexes will be built (BLAST+ is not in use)."
            )

        for spec in db_sources.ALL_DATABASES:
            try:
                self._build_indexes(spec, diamond_exe, build_blast_indexes)
            except (ToolExecutionError, OSError) as exc:
                LOGGER.error("%s could not be indexed: %s", spec.name, exc)

        if custom_db_path:
            self._check_custom(diamond_exe, custom_db_path)

        return self.dbpath

    # Generic download / index logic

    def _pending_downloads(self):
        """[(label, DatabaseFile)] for every file that is not on disk yet."""
        pending = []
        for spec in db_sources.ALL_DATABASES:
            for database_file in spec.files:
                destination = os.path.join(self.dbpath, database_file.filename)
                if not os.path.exists(destination) or os.path.getsize(destination) == 0:
                    pending.append((spec.name, database_file))

        # Coordinates file used by the metadata plots
        latlon = os.path.join(self.dbpath, db_sources.LATLON.filename)
        if not os.path.exists(latlon):
            pending.append(("Coordinates", db_sources.LATLON))
        return pending

    def _download_missing_files(self, max_workers=None):
        """Download every missing database file concurrently."""
        pending = self._pending_downloads()
        if not pending:
            LOGGER.info("All databases are already present.")
            return []

        workers = max_workers or min(MAX_DOWNLOAD_WORKERS, len(pending))
        LOGGER.info(
            "Downloading %s missing database file(s) with %s parallel transfer(s)...",
            len(pending), workers,
        )

        failures = []
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(self._ensure_file, database_file, label): (label, database_file)
                for label, database_file in pending
            }
            for future in as_completed(futures):
                label, database_file = futures[future]
                try:
                    future.result()
                except (DownloadError, OSError) as exc:
                    failures.append((label, database_file.filename, exc))
                    LOGGER.error(
                        "%s (%s) is not usable: %s", label, database_file.filename, exc
                    )

        LOGGER.info(
            "Database downloads finished: %s succeeded, %s failed.",
            len(pending) - len(failures), len(failures),
        )
        return failures

    def _build_indexes(self, spec, diamond_exe, build_blast_indexes=True):
        """Build the DIAMOND/BLAST indexes of one database, when its FASTA exists."""
        index_fasta = os.path.join(self.dbpath, spec.index_fasta)
        if os.path.exists(index_fasta):
            self._ensure_indexes(
                spec.index_base, index_fasta, spec.db_type, diamond_exe, spec.name,
                build_blast_indexes,
            )

        for extra in spec.extra_indexes:
            extra_fasta = os.path.join(self.dbpath, extra.fasta)
            if os.path.exists(extra_fasta):
                self._ensure_indexes(
                    extra.index_base, extra_fasta, extra.db_type, diamond_exe,
                    spec.name, build_blast_indexes,
                )

    def _ensure_database(self, spec, diamond_exe):
        """Download the files of ``spec`` when missing and (re)build its indexes."""
        for database_file in spec.files:
            self._ensure_file(database_file, database_name=spec.name)
        self._build_indexes(spec, diamond_exe)

    def _ensure_file(self, database_file, database_name=None):
        """Download one :class:`db_sources.DatabaseFile` if it is not present."""
        destination = os.path.join(self.dbpath, database_file.filename)
        if os.path.exists(destination) and os.path.getsize(destination) > 0:
            return destination

        label = database_name or database_file.filename
        LOGGER.info("\nDownloading %s (%s)...", label, database_file.filename)

        failures = []
        for source in database_file.sources:
            temporary = destination + ".part"
            try:
                downloaded = FileHandler.safe_download(
                    source.url,
                    filename=temporary,
                    compression=source.compression,
                )
                FileHandler.validate_file(
                    downloaded,
                    min_bytes=database_file.min_bytes,
                    expected_prefix=database_file.expected_prefix,
                )
                os.replace(downloaded, destination)

                if database_file.fix_headers:
                    self._fix_fasta_headers(destination)

                LOGGER.info("%s ready: %s", label, database_file.filename)
                return destination
            except (DownloadError, OSError) as exc:
                failures.append(f"{source.url} -> {exc}")
                LOGGER.warning("Source failed: %s", exc)
                for leftover in (temporary, temporary + ".gz"):
                    if os.path.exists(leftover):
                        try:
                            os.remove(leftover)
                        except OSError:
                            pass

        raise DownloadError(
            f"none of the {len(database_file.sources)} sources for "
            f"{database_file.filename} worked:\n  " + "\n  ".join(failures)
        )

    def _ensure_indexes(self, index_base, fasta_path, db_type, diamond_exe, label="",
                        build_blast_indexes=True):
        """Build the DIAMOND and/or BLAST+ indexes of a FASTA file."""
        base_path = os.path.join(self.dbpath, index_base)
        existing = os.listdir(self.dbpath)
        name = label or index_base

        if db_type == "protein":
            # DIAMOND only understands protein databases.
            if f"{index_base}.dmnd" not in existing:
                if executable_available(diamond_exe):
                    LOGGER.info("\nCreating %s DIAMOND index...", name)
                    run_command(
                        [
                            diamond_exe,
                            "makedb",
                            "--in",
                            fasta_path,
                            "-d",
                            base_path,
                            "--quiet",
                        ],
                        description="diamond makedb",
                        check=False,
                    )
                else:
                    LOGGER.warning(
                        "DIAMOND was not found; skipping the %s DIAMOND index.", name
                    )

        if not build_blast_indexes:
            # A nucleotide database is unusable without BLAST, so its index is
            # always built; protein databases are skipped when only DIAMOND runs.
            if db_type == "protein":
                LOGGER.debug("Skipping the %s BLAST index (BLAST is not in use).", name)
                return

        blast_prefix = f"{index_base}.p" if db_type == "protein" else f"{index_base}.n"
        if not any(f.startswith(blast_prefix) for f in existing):
            makeblastdb = self._tool_path("makeblastdb")
            if executable_available(makeblastdb):
                LOGGER.info(
                    "\nCreating %s BLAST index (%s)...",
                    name,
                    "protein" if db_type == "protein" else "nucleotide",
                )
                run_command(
                    [
                        makeblastdb,
                        "-in",
                        fasta_path,
                        "-dbtype",
                        "prot" if db_type == "protein" else "nucl",
                        "-out",
                        base_path,
                    ],
                    description="makeblastdb",
                    check=False,
                )
            else:
                LOGGER.warning(
                    "makeblastdb was not found; skipping the %s BLAST index.", name
                )

    # Custom database

    def _check_custom(self, diamond_exe, custom_path):
        """Copy and index the user provided FASTA database."""
        if not os.path.exists(custom_path):
            LOGGER.error("Custom database file not found at %s", custom_path)
            raise SystemExit(1)

        LOGGER.info("\nProcessing Custom database: %s", custom_path)
        destination = os.path.join(self.dbpath, "custom.fasta")

        try:
            shutil.copy2(custom_path, destination)
        except OSError as exc:
            LOGGER.error("Could not copy the custom database: %s", exc)
            return

        # A user supplied file may be re-used across runs: drop stale indexes so
        # the new content is really the one being searched.
        for stale in os.listdir(self.dbpath):
            if stale.startswith("custom.") and not stale.endswith(".fasta"):
                try:
                    os.remove(os.path.join(self.dbpath, stale))
                except OSError:
                    pass

        self._ensure_indexes("custom", destination, "protein", diamond_exe, "Custom")
