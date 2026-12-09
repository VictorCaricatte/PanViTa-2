# File: ncbi.py
# Description: NCBI Download handler

import os
import random
import re
import shutil
import string
import time

from .cli import get_options
from .logger import get_logger
from .runner import ToolExecutionError, format_command, run_command
from .utils import DownloadError, FileHandler

LOGGER = get_logger("ncbi")

MAX_ATTEMPTS = 5

#: Errors that justify retrying a download instead of aborting the run.
_RECOVERABLE = (DownloadError, OSError, ValueError, IndexError)


class NCBIDownloader:
    def __init__(self, strain_dict, options=None):
        self.dic = strain_dict
        self.erro = []
        self.options = options or get_options()

    def _locus_tag(self, genus, species, strain):
        """Build the locus tag prefix used for the downloaded genome."""
        if self.options.strain_locus_tag:
            return strain
        return genus[0] + species + "_" + strain

    def get_ncbi_gbf(self):
        """Download GenBank files from NCBI"""
        gbff = []
        attempts = []
        removal = []
        all_strains = []

        for i in self.dic.keys():
            if isinstance(self.dic[i][1], str):
                ftp = self.dic[i][1]
            elif isinstance(self.dic[i][2], str):
                ftp = self.dic[i][2]
            else:
                erro_string = (
                    f"ERROR: It wasn't possible to download the file {str(i)}.\n"
                    "It doesn't have a FTP accession.\nPlease check the log file.\n"
                )
                self.erro.append(erro_string)
                LOGGER.error(erro_string)
                continue

            file = "/" + ftp[::-1].split("/")[0][::-1] + "_genomic.gbff.gz"
            ftp = ftp + file

            genus = self.dic[i][0].split(" ")[0]
            species = self.dic[i][0].split(" ")[1]
            strain = re.sub(r"((?![\.A-z0-9_-]).)", "_", str(self.dic[i][3]))
            ltag = self._locus_tag(genus, species, strain)

            attempts.append((ftp, species, genus, strain, ltag, i))

        indic = 0
        while len(attempts) != 0:
            ftp_url, species, genus, strain, ltag, dict_key = attempts[0]

            try:
                LOGGER.info("Strain %s: attempt %s\n%s", strain, indic + 1, ftp_url)
                file = FileHandler.safe_download(ftp_url)
                newfile = re.sub(r"((?![\.A-z0-9_-]).)", "_", str(file))
                os.replace(file, newfile)
                removal.append(newfile)
                file = newfile
                FileHandler.extract_gz_file(file)
                file = file.replace(".gz", "")

                self.dic[dict_key] = (self.dic[dict_key][0], file)

                if ltag not in all_strains:
                    temp_string = ltag
                    all_strains.append(ltag)
                else:
                    suffix = ''.join(
                        random.choices(string.ascii_uppercase + string.digits, k=5)
                    )
                    temp_string = f"{ltag}_dup_{suffix}"

                try:
                    os.replace(file, f"{temp_string}.gbf")
                except OSError:
                    # Windows sometimes keeps the extracted file locked briefly.
                    time.sleep(3)
                    os.replace(file, f"{temp_string}.gbf")

                gbff.append(f"./{temp_string}.gbf")
                attempts.pop(0)
                indic = 0
            except _RECOVERABLE as exc:
                LOGGER.warning("Download of %s failed: %s", strain, exc)
                indic += 1
                if indic > MAX_ATTEMPTS - 1:
                    attempts.pop(0)
                    erro_string = (
                        "ERROR: It wasn't possible to download the GenBank file for "
                        f"the strain {strain} even after {MAX_ATTEMPTS} attempts.\n"
                        "Please check the internet connection, the log and input files.\n"
                    )
                    self.erro.append(erro_string)
                    LOGGER.error(erro_string)
                    indic = 0
                continue

        for temp_file in os.listdir("."):
            if temp_file.endswith(".tmp") or temp_file in removal:
                try:
                    os.remove(temp_file)
                except OSError as exc:
                    LOGGER.debug("Could not remove %s: %s", temp_file, exc)

        return gbff

    def _resolve_prokka(self):
        """Return the PROKKA executable given on the command line or on PATH."""
        if self.options.prokka:
            return self.options.prokka
        return shutil.which("prokka")

    @staticmethod
    def _prokka_command(prokka_path, species, genus, strain, fasta, ltag):
        return [
            prokka_path,
            "--addgenes",
            "--force",
            "--species", species,
            "--genus", genus,
            "--strain", strain,
            fasta,
            "--prefix", ltag,
            "--outdir", ltag,
            "--locustag", ltag,
        ]

    def get_ncbi_fna(self):
        """Download FASTA files from NCBI and optionally annotate with PROKKA"""
        prokka_path = self._resolve_prokka()

        pkgbf = []
        commands = []
        all_strains = []

        for i in self.dic.keys():
            attempts = 1
            while True:
                genus = self.dic[i][0].split(" ")[0]
                species = self.dic[i][0].split(" ")[1]
                strain = re.sub(r"((?![\.A-z0-9_-]).)", "_", str(self.dic[i][3]))

                if strain not in all_strains:
                    all_strains.append(strain)
                else:
                    suffix = ''.join(
                        random.choices(string.ascii_uppercase + string.digits, k=5)
                    )
                    strain = f"{strain}_dup_{suffix}"

                if self.options.strain_locus_tag:
                    new_file = strain
                else:
                    new_file = genus[0] + species + "_" + strain

                if f"{new_file}.fna" in os.listdir():
                    file = new_file + ".fna"
                    ltag = genus[0] + species[0] + "_" + strain
                    pkgbf.append("./" + ltag + "/" + strain + ".gbf")
                    if prokka_path and ltag not in os.listdir():
                        commands.append(
                            self._prokka_command(
                                prokka_path, species, genus, strain, file, ltag
                            )
                        )
                    LOGGER.info(
                        "Skipping file %s.fna. File already exists.\n", new_file
                    )
                    break

                try:
                    if isinstance(self.dic[i][1], str):
                        ftp = self.dic[i][1]
                    elif isinstance(self.dic[i][2], str):
                        ftp = self.dic[i][2]
                    else:
                        erro_string = (
                            "ERROR: It wasn't possible to download the file "
                            + str(i)
                            + ".\nPlease check the log file.\n"
                        )
                        self.erro.append(erro_string)
                        LOGGER.error(erro_string)
                        break

                    ftp = ftp + "/" + ftp[::-1].split("/")[0][::-1] + "_genomic.fna.gz"
                    LOGGER.info(
                        "Strain %s Attempt: %s\n%s", self.dic[i][3], attempts, ftp
                    )

                    file = FileHandler.safe_download(ftp)
                    FileHandler.extract_gz_file(file)
                    file = file.replace(".gz", "")
                    self.dic[i] = (self.dic[i][0], file)

                    try:
                        os.replace(file, new_file + ".fna")
                    except OSError:
                        time.sleep(1)
                        os.replace(file, new_file + ".fna")

                    file = new_file + ".fna"
                    ltag = genus[0] + species[0] + "_" + strain
                    pkgbf.append("./" + ltag + "/" + strain + ".gbf")
                    if prokka_path and ltag not in os.listdir():
                        commands.append(
                            self._prokka_command(
                                prokka_path, species, genus, strain, file, ltag
                            )
                        )
                    break
                except _RECOVERABLE as exc:
                    LOGGER.warning(
                        "Download of %s failed: %s", self.dic[i][3], exc
                    )
                    if attempts < MAX_ATTEMPTS:
                        attempts += 1
                    else:
                        erro_string = (
                            "ERROR: It wasn't possible to download the Fasta file for "
                            f"the strain {self.dic[i][3]} even after {MAX_ATTEMPTS} "
                            "attempts.\nPlease check the internet connection, the log "
                            "and input files.\n"
                        )
                        LOGGER.error(erro_string)
                        self.erro.append(erro_string)
                        break

        # Keep the reproducible annotation script, even when PROKKA is missing.
        with open("PROKKA.sh", "w") as script:
            for command in commands:
                script.write(format_command(command) + "\n")

        if self.options.annotate:
            if prokka_path:
                for command in commands:
                    LOGGER.info(format_command(command))
                    try:
                        run_command(command, description="prokka")
                    except ToolExecutionError as exc:
                        erro_string = f"PROKKA failed: {exc}\n"
                        LOGGER.error(erro_string)
                        self.erro.append(erro_string)
            else:
                erro_string = (
                    "Sorry but we didn't find PROKKA in your computer.\n"
                    "Be sure that the installation was performed well or provide its "
                    "path using --prokka <path>.\nThe annotation will not occur.\n"
                    "If you install PROKKA some day, you can use a script we made "
                    "specially for you!\n"
                )
                LOGGER.error(erro_string)
                self.erro.append(erro_string)
                pkgbf = [""]

        return pkgbf
