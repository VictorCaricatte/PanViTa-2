# Author:       Victor S Caricatte De Araújo
# Co-author:    Diego Neres, Vinicius Oliveira
# Email:        victorsc@ufmg.br , dlnrodrigues@ufmg.br , vinicius.oliveira.1444802@sga.pucminas.br
# Intitution:   Universidade federal de Minas Gerais (UFMG)
# Version:      2.0.4
# Date:         Dec 09, 2026
# Notes: We don't have a instalation conda yet... But is coming soon
# ═══════════════════════════════════════════════════════════════════════════════
# File: panvita.py
# Description: Main execution script for PanViTa
# ═══════════════════════════════════════════════════════════════════════════════

# Standard library imports
import concurrent.futures
import os
import shutil
import sys
from datetime import datetime

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = os.path.basename(os.path.dirname(os.path.abspath(__file__)))
    __spec__ = None

import pandas as pd

# Local module imports
from . import cli

from . import db_sources

from . import results as results_module

from .association import AssociationAnalyzer
from .bank import DatabaseManager
from .comparative import ComparativeAnalyzer
from .config import PanViTaConfig
from .database_export import SQLiteExporter
from .dependences import DependencyManager
from .functions import Aligner, DataProcessor, GBKProcessor
from .logger import collected_errors, get_logger, setup_logging
from .ncbi import NCBIDownloader
from .report import OverviewReport
from .utils import FileHandler
from .visualization import Visualization

LOGGER = get_logger("panvita")


class PanViTa:
    def __init__(self, options=None):
        #: Validated command line options for this run.
        self.options = options or cli.get_options()
        self.erro = []
        self.dppath = None
        self.dbpath = None
        self.dic = None
        self.dic2 = None
        self.dic3 = None
        self.strains = None
        self.gbff = None
        self.pkgbf = None
        self.files = None
        self.parameters = None
        self.custom_db_path = self.options.custom_db
        self.threads = self.options.threads

        # Metadata storage for reporting and advanced plotting
        self.meta1_comp = {} # Classification 1 (e.g., Drug Class)
        self.meta2_comp = {} # Classification 2 (e.g., Mechanism)
        self.genes_comp = {}
        self.mechanisms_comp = {}

        # Summary of every database analysis, consumed after the workflow by the
        # comparative analysis, the SQLite export and the overview report.
        self.analysis_results = []
        self.aligner_names = []
        self.needs_blast = True
        self.started_at = datetime.now()

    def _log_configuration(self):
        """Record what this run was asked to do, for the log file and for support."""
        LOGGER.info(
            "\nRun configuration\n"
            "  genomes    : %s\n"
            "  databases  : %s\n"
            "  aligner    : %s\n"
            "  thresholds : identity >= %s%%, coverage >= %s%%, e-value <= %s\n"
            "  threads    : %s\n"
            "  figures    : %s",
            len(self.options.inputs) or "none given on the command line",
            ", ".join(self.options.databases) or "none",
            self.options.aligner or "chosen interactively",
            self.options.identity, self.options.coverage, self.options.evalue,
            self.options.threads, self.options.file_type.upper(),
        )
        for path in self.options.inputs:
            LOGGER.debug("  input: %s", path)
        if self.options.table:
            LOGGER.info("  NCBI table : %s", self.options.table)
        if self.options.custom_db:
            LOGGER.info("  custom db  : %s", self.options.custom_db)

    def run(self):
        """Main execution method for PanViTa"""
        LOGGER.info(cli.BANNER)
        self._log_configuration()

        # Setup dependencies and databases. BLAST+ is a large download, so it is
        # only fetched when it can actually be used: the user did not pin DIAMOND,
        # or a nucleotide database (which needs tblastn) was selected.
        self.needs_blast = (
            self.options.aligner != "diamond"
            or self.options.uses_nucleotide_database
        )
        dependency_manager = DependencyManager()
        self.dppath = dependency_manager.check_dependencies(
            insecure_ssl=self.options.insecure_ssl,
            need_blast=self.needs_blast,
        )

        # Determine which aligner(s) to use
        aligner = Aligner(self.dppath)
        aligner_types, aligner_exes, aligner_names = self._determine_aligners(aligner)

        if aligner_types is None:
            LOGGER.error("No aligners available. Exiting.")
            raise SystemExit(1)
        self.aligner_names = list(aligner_names)

        # Initialize variables
        self._setup_databases_and_dicts(aligner_exes)

        # Download operations
        if self.options.download_genbank:
            self._download_genbank_files()
        if self.options.annotate or self.options.download_fasta:
            self._download_fasta_files()

        # Process files and parameters
        self._process_files_and_parameters()

        # If no analysis parameters, just organize downloaded files
        if len(self.parameters) == 0:
            self._organize_downloaded_files()
            return

        # Extract and save positions
        self._extract_and_save_positions()

        # Extract and save proteins
        self._extract_and_save_proteins()

        # OPTIMIZATION: Align and mine in parallel
        self._align_and_mine_parallel(aligner_types, aligner_exes, aligner_names)

        # Run main analysis workflow
        self._run_analysis_workflow(aligner_types, aligner_names)

        # Consolidated, complementary outputs across every database analysed
        self._build_consolidated_outputs()

        # Cleanup
        self._remove_intermediate_files()

        # Final messages
        self._print_final_messages()

    def _resolve_diamond(self):
        """Path of the DIAMOND executable, honouring -d (use the system one)."""
        diamond_exe = os.path.join(
            self.dppath, "diamond.exe" if PanViTaConfig.is_windows() else "diamond"
        )
        if not self.options.system_diamond:
            return diamond_exe

        for candidate in ("diamond-aligner", "diamond"):
            found = shutil.which(candidate)
            if found:
                return found

        erro_string = (
            "\nWe couldn't locate DIAMOND on your system.\n"
            "We'll try to use the default option.\n"
            "Please verify the alignment outputs.\n"
        )
        LOGGER.warning(erro_string)
        self.erro.append(erro_string)
        return diamond_exe

    def _determine_aligners(self, aligner):
        """Determine which aligner(s) to use based on command line arguments"""
        blastp_exe = os.path.join(
            self.dppath, "blastp.exe" if PanViTaConfig.is_windows() else "blastp"
        )

        if self.options.aligner == "diamond":
            return ["diamond"], [self._resolve_diamond()], ["DIAMOND"]
        if self.options.aligner == "blast":
            return ["blast"], [blastp_exe], ["BLAST"]
        if self.options.aligner == "both":
            return (
                ["diamond", "blast"],
                [self._resolve_diamond(), blastp_exe],
                ["DIAMOND", "BLAST"],
            )

        # Let user choose interactively
        return aligner.choose_aligner(self.options)

    def _setup_databases_and_dicts(self, aligner_exes):
        """Setup databases and dictionaries if needed"""
        db_manager = DatabaseManager(self.dppath)

        # Perform database checks (downloading/indexing). The custom database is
        # indexed here as well.
        self.dbpath = db_manager.check_databases(
            diamond_exe=self._resolve_diamond(),
            custom_db_path=self.options.custom_db,
            build_blast_indexes=getattr(self, "needs_blast", True),
        )

        if not self.options.wants_ncbi_download:
            return

        table = self.options.table
        separator = ',' if table.lower().endswith(".csv") else '\t'
        try:
            df = pd.read_csv(table, sep=separator)
            species = df["#Organism Name"].tolist()
            self.strains = df["Strain"].tolist()
            biosample = df["BioSample"].tolist()
            size = df["Size(Mb)"].tolist()
            GC = df["GC%"].tolist()
            refseq = df["RefSeq FTP"].tolist()
            genbank = df["GenBank FTP"].tolist()
            data = df["Release Date"].tolist()
        except (OSError, ValueError, KeyError) as exc:
            LOGGER.error(
                "The NCBI table %s could not be read (%s). It must be the "
                "'prokaryotes.csv' style export with the columns "
                "'#Organism Name', 'Strain', 'BioSample', 'Size(Mb)', 'GC%%', "
                "'RefSeq FTP', 'GenBank FTP' and 'Release Date'.",
                table, exc,
            )
            raise SystemExit(1) from exc

        self.dic = {}
        self.dic2 = {}
        self.dic3 = {}

        for ind in range(len(self.strains)):
            entry = (
                species[ind], refseq[ind], genbank[ind], self.strains[ind],
                size[ind], GC[ind], data[ind],
            )
            if self.options.download_genbank:
                self.dic[biosample[ind]] = entry
            if self.options.metadata:
                self.dic2[biosample[ind]] = entry
            if self.options.annotate or self.options.download_fasta:
                self.dic3[biosample[ind]] = entry

    def _download_genbank_files(self):
        """Download GenBank files from NCBI"""
        downloader = NCBIDownloader(self.dic, self.options)
        self.gbff = downloader.get_ncbi_gbf()
        self.erro.extend(downloader.erro)

    def _download_fasta_files(self):
        """Download FASTA files from NCBI and optionally annotate with PROKKA"""
        downloader = NCBIDownloader(self.dic3, self.options)
        self.pkgbf = downloader.get_ncbi_fna()
        self.erro.extend(downloader.erro)

    def _process_files_and_parameters(self):
        """Process input files and parameters"""
        LOGGER.info("Separating files")
        self.files = list(self.options.inputs)

        if self.options.annotate and not self.options.download_genbank:
            if self.pkgbf and self.pkgbf[0] != "":
                self.files.extend(self.pkgbf)
        elif self.options.download_genbank and self.gbff:
            self.files.extend(self.gbff)

        LOGGER.info("Separating parameters")
        self.parameters = list(self.options.databases)

    def _organize_downloaded_files(self):
        """Organize downloaded files if no analysis parameters"""
        self._merge_logged_errors()
        if self.options.download_genbank and self.gbff:
            pasta = "GenBank_" + datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
            os.mkdir(pasta)
            for i in self.gbff:
                try:
                    shutil.move(i, pasta)
                except (OSError, shutil.Error):
                    erro_string = "It was not possible to move the file " + str(i) + " to the final directory.\nPlease, check the output path.\n"
                    self.erro.append(erro_string)
                    LOGGER.warning(erro_string)

        if len(self.erro) > 0:
            final_erro = self._write_error_file()
            LOGGER.info("\nNumber of errors reported: " + str(len(self.erro)))
            LOGGER.info("Please check the " + str(final_erro) + " file.\n")
        else:
            LOGGER.info("\nNo error reported!")
        LOGGER.info("\nThat's all folks...\nThank you so much for using this program!\n")

    # GenBank helpers

    @staticmethod
    def _strain_name(path):
        """Strain name of an input file: base name without the extension."""
        name = os.path.basename(str(path))
        for extension in (".gbff", ".gbf", ".gbk"):
            if name.lower().endswith(extension):
                return name[: -len(extension)]
        return name

    @staticmethod
    def _candidate_paths(path):
        """The file itself plus the .gbk spelling of the same genome."""
        yield path
        for extension in (".gbff", ".gbf"):
            if path.lower().endswith(extension):
                yield path[: -len(extension)] + ".gbk"

    def _read_genbank(self, path, reader):
        """Run ``reader`` on the first readable spelling of ``path``.

        Returns ``(result, error)``; ``result`` is None when every candidate
        failed. Only parsing/IO errors are swallowed, so a bug in the reader or a
        Ctrl+C still propagates.
        """
        last_error = None
        for candidate in self._candidate_paths(path):
            if not os.path.exists(candidate):
                last_error = last_error or FileNotFoundError(candidate)
                continue
            try:
                return reader(candidate), None
            except (OSError, ValueError, KeyError, IndexError) as exc:
                LOGGER.debug("Could not parse %s: %s", candidate, exc)
                last_error = exc
        return None, last_error

    def _extract_and_save_positions(self):
        """Extract and save CDS positions from GenBank files"""
        LOGGER.info("\nExtracting CDS positions from GenBank files\n")
        if self.strains is None:
            self.strains = []

        pos = {}
        tempfiles = []

        for i in self.files:
            k, error = self._read_genbank(i, GBKProcessor.extract_positions)

            if k is None:
                if isinstance(error, FileNotFoundError):
                    detail = "Please verify the absolute path of the files."
                else:
                    detail = f"Please verify the input format ({error})."
                erro_string = (
                    "\n**WARNING**\nIt was not possible to handle the file "
                    f"{i}...\nIt will be skipped.\n{detail}\n"
                )
                LOGGER.warning(erro_string)
                self.erro.append(erro_string)
                continue

            # The old code required at least 10 CDS, because a file the legacy
            # parser could not understand still returned a few bogus entries.
            # Biopython returns nothing at all in that case, so an empty result
            # is the reliable signal and small inputs (plasmids, single contigs)
            # are no longer discarded.
            if not k:
                erro_string = "\n**WARNING**\nThe file " + str(i) + " seems to be empty...\nIt will be skipped.\nPlease verify the input format.\n"
                LOGGER.warning(erro_string)
                self.erro.append(erro_string)
                continue

            LOGGER.info("The positions of the " + i + " file have been extracted")
            tempfiles.append(i)
            self.strains.append(self._strain_name(i))
            pos[i] = k

        self.files = tempfiles
        del tempfiles

        FileHandler.reset_directory("Positions_1")

        for source, positions_of_file in pos.items():
            strain = self._strain_name(source)
            with open(os.path.join("Positions_1", strain + ".tab"), 'w') as positions:
                for locus_tag, coordinates in positions_of_file.items():
                    positions.write(f"{locus_tag}\t{coordinates}\n")

    def _extract_and_save_proteins(self):
        """Extract and save protein sequences from GenBank files"""
        FileHandler.reset_directory("faa")

        LOGGER.info("\nExtracting protein sequences from GenBank files\n")

        for i in self.files:
            strain = self._strain_name(i)
            if strain not in self.strains:
                continue

            LOGGER.info("Extracting " + strain)
            sequences, error = self._read_genbank(i, GBKProcessor.extract_faa)
            if sequences is None:
                LOGGER.error("Could not extract proteins from %s: %s", i, error)
                sequences = []

            with open(os.path.join("faa", strain + ".faa"), 'w') as faa:
                faa.writelines(sequences)


    def _run_single_alignment(self, strain, db_path, tabular1_dir, aligner_type, db_type,
                             threads_per_job=1, evalue=5e-06):
        """Run one alignment. Called concurrently, one call per genome."""
        aligner = Aligner(self.dppath)
        input_file = os.path.join("faa", f"{strain}.faa")
        output_file = os.path.join(tabular1_dir, f"{strain}.tab")
        return aligner.align(
            input_file, db_path, output_file, aligner_type, db_type,
            threads_per_job, evalue,
        )

    def _align_and_mine_parallel(self, aligner_types, aligner_exes, aligner_names):
        """Perform alignments concurrently and then mine the results.

        Threads, not processes: every task does nothing but wait for DIAMOND or
        BLAST in a subprocess, and ``subprocess.run`` releases the GIL while it
        waits. The previous ProcessPoolExecutor paid for that with one full
        interpreter per genome — on Windows (spawn) each worker re-imported
        pandas, matplotlib, scikit-learn, plotly and jinja2, which exhausted the
        memory of a normal laptop and killed whole batches with "A process in the
        process pool was terminated abruptly".
        """
        total_threads = getattr(self, 'threads', os.cpu_count() or 1)
        num_tasks = len(self.strains) if self.strains else 1

        # Alocação Inteligente de Threads
        max_workers = min(total_threads, num_tasks)
        if max_workers < 1:
            max_workers = 1
        threads_per_job = max(1, total_threads // max_workers)

        LOGGER.info(f"\nUsing {total_threads} total threads ({max_workers} parallel jobs, {threads_per_job} threads/job).")

        for p in self.parameters:
            db_name = p[1:]  # Remove '-'

            for aligner_type, aligner_name in zip(aligner_types, aligner_names):
                if len(aligner_types) > 1:
                    suffix = f"_{aligner_name.lower()}"
                else:
                    suffix = ""

                # Index base name and sequence type of this database
                index_entry = db_sources.INDEX_BY_FLAG.get(p)
                if index_entry is None:
                    LOGGER.warning("Unknown database flag %s, skipping it.", p)
                    continue
                index_base, db_type = index_entry

                # DIAMOND cannot read a nucleotide database. Skipping the whole
                # combination here (instead of every genome, one by one) avoids
                # producing an empty matrix and a Results folder with nothing in
                # it: with -both, the BLAST half still covers this database.
                if aligner_type == "diamond" and db_type == "nucleotide":
                    LOGGER.warning(
                        "\n%s is a nucleotide database and DIAMOND cannot search "
                        "it; %s.",
                        db_name.upper(),
                        "the BLAST results below cover it"
                        if "blast" in aligner_types
                        else "run with -blast or -both to include it",
                    )
                    continue

                tabular1_dir = f"Tabular_1_{db_name}{suffix}"
                tabular2_dir = f"Tabular_2_{db_name}{suffix}"

                # Setup directories
                for d in [tabular1_dir, tabular2_dir]:
                    FileHandler.reset_directory(d)
                db_path = os.path.join(self.dbpath, index_base)

                LOGGER.info(f"\nStarting PARALLEL {aligner_name} alignments for {db_name.upper()}...")

                # CONCURRENT EXECUTION (threads: every task waits on an external
                # aligner, so there is nothing to gain from separate processes)
                tasks = []
                failures = 0
                with concurrent.futures.ThreadPoolExecutor(
                    max_workers=max_workers, thread_name_prefix="align"
                ) as executor:
                    for strain in self.strains:
                        tasks.append(
                            executor.submit(
                                self._run_single_alignment, strain, db_path,
                                tabular1_dir, aligner_type, db_type,
                                threads_per_job, self.options.evalue,
                            )
                        )

                    # Wait for all jobs to complete and print progress
                    for i, future in enumerate(concurrent.futures.as_completed(tasks)):
                        try:
                            result = future.result()
                            LOGGER.info(f"({i+1}/{len(self.strains)}) - {result}")
                            if str(result).startswith("FAILED"):
                                failures += 1
                                self.erro.append(str(result) + "\n")
                        except Exception as exc:
                            failures += 1
                            LOGGER.error('Alignment generated an exception: %s', exc)
                            self.erro.append(f"Alignment failed: {exc}\n")

                total = len(self.strains)
                if failures:
                    LOGGER.error(
                        "\n%s of %s %s alignments against %s FAILED; the results "
                        "of this database will be incomplete.",
                        failures, total, aligner_name, db_name.upper(),
                    )
                else:
                    LOGGER.info(f"\nAll {total} alignments for {db_name.upper()} complete.")
                LOGGER.info(f"Mining {aligner_name} alignments for {db_name.upper()}...")

                # Mining step (still sequential, but fast)
                for i in os.listdir(tabular1_dir):
                    DataProcessor.blastmining_specific(
                        i, tabular1_dir, tabular2_dir, self.options
                    )

    def _run_analysis_workflow(self, aligner_types, aligner_names):
        """Run the main analysis workflow for each database with NEW ADVANCED PLOTS"""
        for p in self.parameters:
            db_name = p[1:]

            # Unified extraction of keys for all databases
            # comp: ID -> Gene Name
            # meta1: Gene Name -> Primary Category (e.g. Drug Class, Compound)
            # meta2: Gene Name -> Secondary Category (e.g. Mechanism, VF Category)
            comp, meta1, meta2 = DataProcessor.extract_keys(p, self.dbpath)

            # Store for usage in distribution functions if needed
            self.genes_comp = meta1
            self.mechanisms_comp = meta2

            # Check if we have multiple aligners by looking for directories with suffixes
            aligner_dirs = []
            for dir_name in os.listdir('.'):
                if dir_name.startswith(f"Tabular_2_{db_name}_"):
                    aligner_dirs.append(dir_name.replace(f"Tabular_2_{db_name}_", ""))

            # If no aligner-specific directories found, check for unified directory
            if not aligner_dirs and os.path.exists(f"Tabular_2_{db_name}"):
                aligner_dirs.append("")  # Empty suffix for unified directory

            if not aligner_dirs:
                LOGGER.warning(f"No analysis directories found for {p}")
                continue

            # Process each aligner separately
            for aligner_suffix in aligner_dirs:
                outputs = []

                LOGGER.info(f"\nProcessing analysis for {p}{f' ({aligner_suffix})' if aligner_suffix else ''}...")

                # Generate matrix
                titulo, dicl, totalgenes, found_genes_per_strain = Visualization.generate_matrix(p, outputs, comp, aligner_suffix)

                # Nothing to analyse when the matrix is missing or has no gene at
                # all: the plots would each fail on an empty array and leave a
                # Results folder with nothing usable in it.
                label = f"{p}{f' ({aligner_suffix})' if aligner_suffix else ''}"
                if not os.path.exists(titulo) or os.path.getsize(titulo) == 0:
                    LOGGER.warning(
                        "\nMatrix file '%s' was not generated or is empty.\n"
                        "   Skipping the rest of the analysis for %s.",
                        titulo, label,
                    )
                    continue

                if not totalgenes:
                    LOGGER.warning(
                        "\nNo gene of %s passed the thresholds (identity >= %s%%, "
                        "coverage >= %s%%) in any genome.\n"
                        "   Skipping the rest of the analysis for %s.",
                        p.lstrip("-").upper(), self.options.identity,
                        self.options.coverage, label,
                    )
                    if os.path.exists(titulo):
                        os.remove(titulo)
                    continue

                # Save found genes to individual .faa files if requested
                if self.options.save_genes:
                    self._save_found_genes(found_genes_per_strain, p, aligner_suffix)

                # Generate positions files (only for the first aligner to avoid conflicts)
                if aligner_suffix == aligner_dirs[0]:
                    self._generate_positions_files(p, comp, aligner_suffix)

                # Load matrix for visualization
                df = pd.read_csv(titulo, sep=';')
                df = df.set_index('Strains')

                # VISUALIZATIONS

                Visualization.generate_heatmap(titulo, p, outputs, self.erro, aligner_suffix)
                Visualization.generate_clustermap(titulo, p, outputs, self.erro, aligner_suffix)
                Visualization.generate_scatterplot_heatmap(titulo, p, outputs, self.erro, aligner_suffix)
                Visualization.generate_joint_and_marginal_distributions(titulo, p, outputs, self.erro, aligner_suffix)

                # UpSet Plot
                Visualization.generate_upsetplot(titulo, p, outputs, aligner_suffix, self.erro)

                # PCoA (Jaccard)
                Visualization.generate_pcoa_jaccard(titulo, p, outputs, meta1, aligner_suffix)

                # Network (Using strictly the 3D variants, Standard 2D removed)
                Visualization.generate_interactive_network_3d(titulo, p, outputs, meta1, aligner_suffix)

                Visualization.generate_interactive_strain_network_3d(titulo, p, outputs, aligner_suffix)

                Visualization.generate_radar_plot(titulo, p, outputs, aligner_suffix)


                # OMICS ANALYSIS & RAREFACTION

                lines = list(df.index.values)
                analysis_outputs = self._process_omics_analysis(df, lines, p, aligner_suffix)
                outputs.extend(analysis_outputs)

                # Generate New Rarefaction Curve (with permutations)
                # Title config
                pan_title = "Pan-genome analysis"
                if p in ["-card", "-megares", "-resfinder", "-argannot"]:
                    pan_title = "Pan-resistome analysis"
                elif p in ["-vfdb", "-victors", "-victors-nucl"]:
                    pan_title = "Pan-virulome analysis"

                fileType = self.options.file_type

                # Call the new rarefaction function
                # Note: generate_rarefaction_permutations uses the MATRIX file, not the summary pan file
                Visualization.generate_rarefaction_permutations(
                    titulo,
                    pan_title,
                    f"{p[1:]}_curve_{aligner_suffix}",
                    fileType,
                    outputs
                )

                # REPORT GENERATION

                # Using the meta dictionaries extracted earlier
                gene_count_file = next((f for f in analysis_outputs if "gene_count" in f), None)
                if gene_count_file and os.path.exists(gene_count_file):
                    Visualization.generate_detailed_report(
                        titulo,
                        gene_count_file,
                        p,
                        meta1,
                        meta2,
                        outputs,
                        aligner_suffix
                    )

                # RECORD THE ANALYSIS
                # The matrix CSV is about to be moved into the results folder, so
                # keep the data frame in memory for the cross database steps.
                label_1, label_2 = results_module.labels_for(p)
                record = results_module.DatabaseResult(
                    db_param=p,
                    aligner_suffix=aligner_suffix,
                    matrix=df,
                    meta1=dict(meta1),
                    meta2=dict(meta2),
                    label_1=label_1,
                    label_2=label_2,
                    outputs=[
                        name for name in outputs
                        if isinstance(name, str) and not name.startswith("Tabular_")
                    ],
                )

                # Organize results
                record.results_dir = self._organize_results(outputs, p, aligner_suffix)
                self.analysis_results.append(record)

    def _save_found_genes(self, found_genes_per_strain, db_param, aligner_suffix=""):
        """Save found genes in individual .faa files for each genome"""
        LOGGER.info(f"\nSaving found genes to individual .faa files for {db_param}{f' ({aligner_suffix})' if aligner_suffix else ''}...")

        db_name = db_param[1:]  # Remove the '-' from parameter name

        # Create output directory
        if aligner_suffix:
            output_dir = f"Found_genes_{db_name}_{aligner_suffix}"
        else:
            output_dir = f"Found_genes_{db_name}"

        FileHandler.reset_directory(output_dir)

        faa_dir = "faa"

        if not os.path.exists(faa_dir):
            LOGGER.warning(f"{faa_dir} directory not found. Cannot extract gene sequences.")
            return

        # Load all sequences from faa files
        for strain_name, strain_genes in found_genes_per_strain.items():
            faa_file = os.path.join(faa_dir, strain_name + ".faa")

            if not os.path.exists(faa_file):
                LOGGER.warning(f"{faa_file} not found. Skipping strain {strain_name}.")
                continue

            # Parse the .faa file to extract sequences
            strain_sequences = {}
            try:
                with open(faa_file) as f:
                    current_header = None
                    current_seq = []

                    for line in f:
                        line = line.strip()
                        if line.startswith('>'):
                            # Save previous sequence if exists
                            if current_header and current_seq:
                                # Extract locus_tag from header (first part after >)
                                locus_tag = current_header.split()[0].replace('>', '')
                                strain_sequences[locus_tag] = {
                                    'header': current_header,
                                    'sequence': ''.join(current_seq)
                                }

                            # Start new sequence
                            current_header = line
                            current_seq = []
                        else:
                            current_seq.append(line)

                    # Save last sequence
                    if current_header and current_seq:
                        locus_tag = current_header.split()[0].replace('>', '')
                        strain_sequences[locus_tag] = {
                            'header': current_header,
                            'sequence': ''.join(current_seq)
                        }

            except Exception as e:
                LOGGER.error(f"Could not read {faa_file}: {e}")
                continue

            # Create output file for this strain
            output_file = os.path.join(output_dir, f"{strain_name}_{db_name}_genes.faa")
            genes_saved = 0

            try:
                with open(output_file, 'w') as out:
                    for gene_name, locus_tags in strain_genes.items():
                        for locus_tag in locus_tags:
                            if locus_tag in strain_sequences:
                                # Write header with gene annotation
                                original_header = strain_sequences[locus_tag]['header']
                                # Add gene annotation to header
                                annotated_header = f"{original_header} | {db_name.upper()}_GENE:{gene_name}"
                                out.write(annotated_header + '\n')

                                # Write sequence
                                sequence = strain_sequences[locus_tag]['sequence']
                                # Write sequence in lines of 80 characters
                                for i in range(0, len(sequence), 80):
                                    out.write(sequence[i:i+80] + '\n')

                                genes_saved += 1
                            else:
                                LOGGER.warning(f"Locus tag {locus_tag} not found in {strain_name}.faa")

                if genes_saved > 0:
                    LOGGER.info(f"  - {strain_name}: {genes_saved} genes saved to {output_file}")
                else:
                    # Remove empty file
                    if os.path.exists(output_file):
                        os.remove(output_file)
                    LOGGER.info(f"  - {strain_name}: No genes found, file not created")

            except Exception as e:
                LOGGER.error(f"Could not write to {output_file}: {e}")

        LOGGER.info(f"Found genes saved in directory: {output_dir}")

    def _generate_positions_files(self, db_param, comp, aligner_suffix=""):
        """Generate position files for genes"""
        FileHandler.reset_directory("Positions")

        LOGGER.info(f"\nExtracting positions from specific factors for {db_param}{f' ({aligner_suffix})' if aligner_suffix else ''}...")

        for i in self.strains:
            pos = {}
            positions = os.path.join("Positions_1", i + ".tab")
            positions2 = os.path.join("Positions", i + ".tab")

            try:
                with open(positions) as tab:
                    arq = tab.readlines()
            except FileNotFoundError:
                continue

            for j in arq:
                line = j.split("\t")
                if len(line) >= 3:
                    pos[line[0]] = [line[1], line[2]]

            # Determine the specific tabular directory for this database
            db_name = db_param[1:]
            if aligner_suffix:
                tabular_dir = f"Tabular_2_{db_name}_{aligner_suffix}"
            else:
                tabular_dir = f"Tabular_2_{db_name}"

            file_path = os.path.join(tabular_dir, i + ".tab")
            # Check if file exists before trying to read it
            if not os.path.exists(file_path):
                LOGGER.warning(f"File {file_path} not found!")
                continue

            with open(file_path) as tab:
                file_lines = tab.readlines()

            final = {}
            for j in file_lines:
                linha = j.split('\t')
                gene = None
                for k in comp.keys():
                    if k in linha[1]:
                        gene = comp[k]
                        break
                if gene and linha[0] in pos:
                    final[linha[0]] = gene, pos[linha[0]]

            with open(positions2, 'w') as out:
                for j in final.keys():
                    if "-card" == db_param:
                        color = "blue\n"
                    elif "-vfdb" == db_param:
                        color = "red\n"
                    elif "-bacmet" == db_param:
                        color = "green\n"
                    elif "-megares" == db_param:
                        color = "yellow\n"
                    elif "-resfinder" == db_param:
                        color = "cyan\n"
                    elif "-argannot" == db_param:
                        color = "magenta\n"
                    elif db_param in ["-victors", "-victors-nucl"]:
                        color = "red\n" # Sync with VFDB as requested
                    else: # Custom
                        color = "black\n"
                    out.write(final[j][1][0] + '\t' + final[j][1][1].strip() + '\t' + final[j][0] + '\t' + color)

    def _process_omics_analysis(self, df, lines, db_param, aligner_suffix=""):
        """Process omics analysis and generate output files"""
        fileType = self.options.file_type

        LOGGER.info("\nDoing presence analysis...")

        # Setup output files based on database type
        output_setup = self._setup_output_files(db_param, fileType, aligner_suffix)

        # Unpack based on actual length returned - Simplified for all databases
        # Outputs is always first
        outputs = output_setup[0]
        t1, t2, t3, t4, l1, l2 = output_setup[1:7]

        # Retrieve extra files depending on DB
        extra_files = output_setup[7:]

        t5 = t3.replace("csv", fileType)
        outputs.append(t5)

        # Per genes analysis - improved binary conversion
        df2 = df.copy()
        headers = list(df2.columns.values)

        # Remove unnamed columns first
        headers_to_remove = []
        for i in headers:
            if "Unnamed:" in i:
                headers_to_remove.append(i)

        for col in headers_to_remove:
            df2 = df2.drop(columns=[col])

        # Update headers after removing unnamed columns
        headers = list(df2.columns.values)

        # Convert to binary (presence/absence) data
        # Any non-zero value (including identity percentages) becomes 1
        df2_binary = df2.copy()
        for col in headers:
            df2_binary[col] = (df2[col] != 0).astype(int)

        with open(t1, "w") as count:
            count.write("Genes;Presence Number;Strains\n")

            for gene in headers:
                # Get list of strains where this gene is present
                present_strains = []
                for idx, strain in enumerate(df2_binary.index):
                    if df2_binary[gene].iloc[idx] == 1:
                        present_strains.append(str(strain))

                presence_count = len(present_strains)
                strains_str = ','.join(present_strains) if present_strains else ""
                count.write(f"{gene};{presence_count};{strains_str}\n")

        # Per strains analysis
        strain_list = list(df2_binary.index.values)
        with open(t2, "w") as count:
            count.write("Strains;Presence Number;Genes\n")
            dic = {}

            for strain in strain_list:
                # Get list of genes present in this strain
                present_genes = []
                for gene in headers:
                    if df2_binary.loc[strain, gene] == 1:
                        present_genes.append(gene)

                dic[strain] = present_genes
                genes_str = ','.join(present_genes) if present_genes else ""
                count.write(f"{strain};{len(present_genes)};{genes_str}\n")

        # PanOmic analysis - corrected to calculate cumulative pan and core genomes
        with open(t3, "w") as panomic:
            panomic.write("Strains;Core;Pan\n")

            # Get strain names in order
            strain_names = list(dic.keys())

            # Initialize containers for cumulative analysis
            pan_results = []

            # Calculate pan and core genomes progressively
            for i in range(len(strain_names)):
                # Get genes from current subset of strains (0 to i+1)
                current_strains = strain_names[:i+1]

                # Calculate pan-genome (union of all genes in current strains)
                pan_genes = set()
                for strain in current_strains:
                    pan_genes.update(dic[strain])

                # Calculate core-genome (intersection of all genes in current strains)
                if len(current_strains) == 1:
                    core_genes = set(dic[current_strains[0]])
                else:
                    core_genes = set(dic[current_strains[0]])
                    for strain in current_strains[1:]:
                        core_genes = core_genes.intersection(set(dic[strain]))

                # Store results
                pan_results.append({
                    'strain': strain_names[i],
                    'core': len(core_genes),
                    'pan': len(pan_genes),
                    'genome_number': i + 1
                })

                # Write to file
                panomic.write(f"{strain_names[i]};{len(core_genes)};{len(pan_genes)}\n")

        # Generate pan-genome plot using the new method
        Visualization.generate_lineplot(t3, t4, l1, l2, t5, fileType, outputs)

        # Pan-distribution analysis
        if db_param == "-card" and len(extra_files) >= 4:
            self._process_card_distribution(t1, extra_files[0], extra_files[1], extra_files[2], extra_files[3], fileType, outputs)
        elif db_param == "-vfdb" and len(extra_files) >= 2:
            self._process_vfdb_distribution(t1, extra_files[0], extra_files[1], fileType, outputs)
        elif db_param == "-bacmet" and len(extra_files) >= 3:
            self._process_bacmet_distribution(t1, extra_files[0], extra_files[1], extra_files[2], fileType, outputs)
        elif db_param == "-megares" and len(extra_files) >= 4:
            self._process_megares_distribution(t1, extra_files[0], extra_files[1], extra_files[2], extra_files[3], fileType, outputs)

        return outputs

    def _setup_output_files(self, db_param, fileType, aligner_suffix=""):
        """Setup output file names based on database type with a clear, validated structure."""
        db_name = db_param[1:]
        suffix = f"_{aligner_suffix}" if aligner_suffix else ""

        # Base file definitions common to all databases
        base_files = {
            "gene_count": f"{db_name}_gene_count{suffix}.csv",
            "strain_count": f"{db_name}_strain_count{suffix}.csv",
            "pan_analysis": f"{db_name}_pan{suffix}.csv",
        }

        # Titles
        pan_title = "Pan-genome analysis"
        pan_label = "Pan-genome"
        core_label = "Core-genome"

        if db_param in ["-card", "-megares", "-resfinder", "-argannot"]:
            pan_title = "Pan-resistome development"
            pan_label = "Pan-resistome"
            core_label = "Core-resistome"
        elif db_param in ["-vfdb", "-victors", "-victors-nucl"]:
            pan_title = "Pan-virulome development"
            pan_label = "Pan-virulome"
            core_label = "Core-virulome"

        # Database-specific titles and additional files
        db_configs = {
            "-card": {
                "files": {
                    "mechanisms": f"card_mechanisms{suffix}.csv",
                    "drug_classes": f"card_drug_classes{suffix}.csv",
                    "mechanisms_barplot": f"card_mechanisms_barplot{suffix}.{fileType}",
                    "drug_classes_barplot": f"card_drug_classes_barplot{suffix}.{fileType}",
                }
            },
            "-vfdb": {
                "files": {
                    "mechanisms": f"vfdb_mechanisms{suffix}.csv",
                    "mechanisms_barplot": f"vfdb_mechanisms_barplot{suffix}.{fileType}",
                }
            },
            "-bacmet": {
                "files": {
                    "heavy_metals": f"bacmet_heavy_metals{suffix}.csv",
                    "all_compounds": f"bacmet_all_compounds{suffix}.csv",
                    "heavy_metals_barplot": f"bacmet_heavy_metals_barplot{suffix}.{fileType}",
                }
            },
            "-megares": {
                "files": {
                    "mechanisms": f"megares_mechanisms{suffix}.csv",
                    "drug_classes": f"megares_drug_classes{suffix}.csv",
                    "mechanisms_barplot": f"megares_mechanisms_barplot{suffix}.{fileType}",
                    "drug_classes_barplot": f"megares_drug_classes_barplot{suffix}.{fileType}",
                }
            }
        }

        base_return = [
            [], # Placeholder for outputs list
            base_files["gene_count"], base_files["strain_count"], base_files["pan_analysis"],
            pan_title, pan_label, core_label
        ]

        if db_param in db_configs:
            config = db_configs[db_param]
            all_files = {**base_files, **config['files']}
            base_return[0] = list(all_files.values()) # Fill output list

            if db_param in ["-card", "-megares"]:
                return base_return + [
                    all_files["mechanisms"], all_files["drug_classes"],
                    all_files["mechanisms_barplot"], all_files["drug_classes_barplot"]
                ]
            elif db_param == "-vfdb":
                return base_return + [
                    all_files["mechanisms"], all_files["mechanisms_barplot"]
                ]
            elif db_param == "-bacmet":
                return base_return + [
                    all_files["heavy_metals"], all_files["all_compounds"],
                    all_files["heavy_metals_barplot"]
                ]
        else:
            # For new simple DBs (Resfinder, Argannot, Victors, Custom)
            base_return[0] = list(base_files.values())
            return base_return

    # Pan-distribution per annotation category

    # The four databases with a category breakdown (CARD, VFDB, BacMet, MEGARes)
    # used to have one ~80 line method each, all counting the same thing with
    # small variations. They now share _write_distribution and only declare their
    # own mapping and matching rules.

    def _pan_categories(self, gene_count_csv):
        """Split the genes of <db>_gene_count.csv into core/accessory/exclusive."""
        counts = pd.read_csv(gene_count_csv, sep=";")
        total_strains = len(self.strains)

        core, accessory, exclusive = [], [], []
        for gene, present in zip(
            counts["Genes"].tolist(), counts["Presence Number"].tolist()
        ):
            present = int(present)
            if present == total_strains:
                core.append(gene)
            elif present == 1:
                exclusive.append(gene)
            elif present > 1:
                accessory.append(gene)
        return core, accessory, exclusive

    @staticmethod
    def _split_values(value, separator=None):
        """Annotation values of one gene, honouring multi valued fields."""
        text = str(value)
        if separator and separator in text:
            return [part.strip() for part in text.split(separator)]
        return [text.strip()]

    def _category_values(self, mapping, gene, separator=None, fallback_keys=False):
        """Every annotation value attached to one gene."""
        raw = mapping.get(gene)
        if raw is None and fallback_keys:
            # CARD reports "mecA" while the ARO index knows "mecA precursor":
            # fall back to every entry whose name contains the gene name.
            found = [
                str(value) for key, value in mapping.items() if str(gene) in str(key)
            ]
            if not found:
                return []
            raw = (separator or ";").join(found)
        if raw is None:
            return []
        return self._split_values(raw, separator)

    def _write_distribution(self, gene_count_csv, mapping, header, output_csv,
                            separator=None, match="exact", capitalize=False,
                            skip=(), key_filter=None, fallback_keys=False):
        """Count core/accessory/exclusive genes per annotation category.

        Parameters
        ----------
        mapping : dict
            Gene name -> annotation value (drug class, compound, mechanism).
        separator : str or None
            Split character of multi valued annotations (";" in CARD, "," in
            BacMet).
        match : {"exact", "substring"}
            CARD annotations are compared as substrings, which is how the
            original implementation counted them.
        capitalize : bool
            Capitalise the category in the output, as CARD and VFDB used to.
        skip : iterable
            Categories to leave out (CARD skips the empty "nan" drug class).
        key_filter : callable or None
            Extra filter on the category name (BacMet's heavy metals file keeps
            only compounds written as "Name (class)").
        """
        core, accessory, exclusive = self._pan_categories(gene_count_csv)

        categories = []
        for value in mapping.values():
            for part in self._split_values(value, separator):
                if part and part not in categories:
                    categories.append(part)

        skipped = {str(item).lower() for item in skip}

        def matches(gene, category):
            values = self._category_values(mapping, gene, separator, fallback_keys)
            if match == "substring":
                return any(category in value for value in values)
            return category in values

        written = 0
        with open(output_csv, "w") as handle:
            handle.write(f"{header};Core;Accessory;Exclusive\n")
            for category in categories:
                if category.lower() in skipped:
                    continue
                if key_filter and not key_filter(category):
                    continue

                core_count = sum(1 for gene in core if matches(gene, category))
                accessory_count = sum(1 for gene in accessory if matches(gene, category))
                exclusive_count = sum(1 for gene in exclusive if matches(gene, category))

                if core_count or accessory_count or exclusive_count:
                    label = category.capitalize() if capitalize else category
                    handle.write(
                        f"{label};{core_count};{accessory_count};{exclusive_count}\n"
                    )
                    written += 1

        LOGGER.debug("%s: %s categories written to %s", header, written, output_csv)
        return written

    def _distribution_barplots(self, fileType, outputs, *specs, label=""):
        """Plot every distribution CSV, reporting failures per figure."""
        for data_file, index_col, output_file in specs:
            try:
                Visualization.generate_barplot(
                    data_file, index_col, output_file, fileType, outputs
                )
            except Exception as exc:  # noqa: BLE001 - a figure never aborts the run
                LOGGER.error(
                    "Failed to generate the %s distribution plot %s: %s",
                    label, output_file, exc,
                )

    def _process_card_distribution(self, t1, t6, t7, t8, t9, fileType, outputs):
        """CARD: breakdown by resistance mechanism and by drug class."""
        LOGGER.info("\nMaking the pan-distribution...")

        aro = pd.read_csv(os.path.join(self.dbpath, "aro_index.tsv"), sep="\t")
        drug_by_gene, mechanism_by_gene = {}, {}
        for name, drug, mechanism in zip(
            aro["ARO Name"].tolist(),
            aro["Drug Class"].tolist(),
            aro["Resistance Mechanism"].tolist(),
        ):
            drug_by_gene[name] = str(drug)
            mechanism_by_gene[name] = str(mechanism)

        self._write_distribution(
            t1, mechanism_by_gene, "Resistance Mechanism", t6,
            separator=";", match="substring", capitalize=True, fallback_keys=True,
        )
        self._write_distribution(
            t1, drug_by_gene, "Drug Class", t7,
            separator=";", match="substring", capitalize=True, fallback_keys=True,
            skip=("nan",),
        )
        self._distribution_barplots(
            fileType, outputs,
            (t6, "Resistance Mechanism", t8),
            (t7, "Drug Class", t9),
            label="CARD",
        )

    def _process_vfdb_distribution(self, t1, t6, t7, fileType, outputs):
        """VFDB: breakdown by virulence mechanism."""
        LOGGER.info("\nMaking the pan-distribution...")

        _, mechanism_by_gene, _ = DataProcessor.extract_keys("-vfdb", self.dbpath)
        self._write_distribution(
            t1, mechanism_by_gene, "Virulence Mechanism", t6, capitalize=True
        )
        self._distribution_barplots(
            fileType, outputs, (t6, "Virulence Mechanism", t7), label="VFDB"
        )

    def _process_bacmet_distribution(self, t1, t6, t7, t8, fileType, outputs):
        """BacMet: breakdown by compound, plus a heavy metals only file."""
        LOGGER.info("\nMaking the pan-distribution...")

        _, compound_by_gene, _ = DataProcessor.extract_keys("-bacmet", self.dbpath)

        def is_heavy_metal(compound):
            # BacMet writes metals as "Zinc (Zn)" and biocides as
            # "Triclosan [class: Phenolic compounds]".
            return "(" in compound and "[" not in compound

        self._write_distribution(
            t1, compound_by_gene, "Compound", t6,
            separator=",", key_filter=is_heavy_metal,
        )
        self._write_distribution(t1, compound_by_gene, "Compound", t7, separator=",")
        self._distribution_barplots(
            fileType, outputs, (t6, "Compound", t8), label="BacMet"
        )

    def _process_megares_distribution(self, t1, t6, t7, t8, t9, fileType, outputs):
        """MEGARes: breakdown by resistance mechanism and by drug class."""
        LOGGER.info("\nMaking the MEGARes pan-distribution...")

        drug_by_gene = self.genes_comp
        mechanism_by_gene = self.mechanisms_comp
        LOGGER.info("Found %s unique mechanisms", len(set(mechanism_by_gene.values())))
        LOGGER.info("Found %s unique drug classes", len(set(drug_by_gene.values())))

        self._write_distribution(t1, mechanism_by_gene, "Resistance Mechanism", t6)
        self._write_distribution(t1, drug_by_gene, "Drug Class", t7)
        self._distribution_barplots(
            fileType, outputs,
            (t6, "Resistance Mechanism", t8),
            (t7, "Drug Class", t9),
            label="MEGARes",
        )

    def _organize_results(self, outputs, db_param, aligner_suffix=""):
        """Organize results into output directory"""
        LOGGER.info(f"\nGrouping the results{f' ({aligner_suffix})' if aligner_suffix else ''}...\n")

        if aligner_suffix:
            atual = f"Results_{db_param[1:]}_{aligner_suffix}_{datetime.now().strftime('%d-%m-%Y_%H-%M-%S')}"
        else:
            atual = "Results_" + db_param[1:] + "_" + datetime.now().strftime("%d-%m-%Y_%H-%M-%S")

        os.mkdir(atual)

        db_name = db_param[1:]

        if aligner_suffix:
            tabular1_dir = f"Tabular_1_{db_name}_{aligner_suffix}"
            tabular2_dir = f"Tabular_2_{db_name}_{aligner_suffix}"
        else:
            tabular1_dir = f"Tabular_1_{db_name}"
            tabular2_dir = f"Tabular_2_{db_name}"

        if os.path.exists(tabular1_dir):
            outputs.append(tabular1_dir)
        if os.path.exists(tabular2_dir):
            outputs.append(tabular2_dir)

        for i in outputs:
            try:
                if isinstance(i, str) and os.path.exists(i):
                    shutil.move(i, atual)
            except (OSError, shutil.Error) as e:
                erro_string = f"It was not possible to move the file {str(i)} to the final directory.\nError: {str(e)}\nPlease, check the output path.\n"
                LOGGER.warning(erro_string)
                self.erro.append(erro_string)

        return atual

    # Consolidated outputs (complementary to the per-database folders)
    
    def _merge_logged_errors(self):
        """Bring errors logged by any module into the run summary.

        Figures, reports and exports are allowed to fail without aborting the
        run, but those failures must still be counted: a run that lost three
        plots used to end with "No error reported!".
        """
        for message in collected_errors():
            message = message.strip()
            if message and not any(message in existing for existing in self.erro):
                self.erro.append(message + "\n")

    def _build_consolidated_outputs(self):
        """Compare databases, export to SQLite and build the overview report.

        These three artefacts are additions: no per-database file is removed or
        replaced. Each one is guarded on its own, because a finished analysis must
        never be lost because a summary could not be produced.
        """
        if not self.analysis_results:
            return

        # So the overview report lists what already failed during the analysis.
        self._merge_logged_errors()

        comparative_outcome = None
        if self.options.comparative:
            try:
                comparative_outcome = ComparativeAnalyzer(
                    self.analysis_results, self.options
                ).run()
            except Exception as exc:  # noqa: BLE001
                erro_string = f"The comparative analysis failed: {exc}\n"
                LOGGER.error(erro_string)
                self.erro.append(erro_string)

        association_outcome = None
        if self.options.metadata_table:
            try:
                association_outcome = AssociationAnalyzer(
                    self.analysis_results, self.options.metadata_table, self.options
                ).run()
            except Exception as exc:  # noqa: BLE001
                erro_string = f"The genotype-phenotype analysis failed: {exc}\n"
                LOGGER.error(erro_string)
                self.erro.append(erro_string)

        sqlite_path = None
        if self.options.sqlite_export:
            try:
                sqlite_path = SQLiteExporter(options=self.options).export(
                    self.analysis_results,
                    comparative=comparative_outcome,
                    association=association_outcome,
                    strains=self.strains,
                    started_at=self.started_at,
                    aligners=self.aligner_names,
                    errors=len(self.erro),
                )
            except Exception as exc:  # noqa: BLE001
                erro_string = f"The SQLite export failed: {exc}\n"
                LOGGER.error(erro_string)
                self.erro.append(erro_string)

        if self.options.overview_report:
            try:
                OverviewReport(
                    self.analysis_results,
                    options=self.options,
                    comparative=comparative_outcome,
                    association=association_outcome,
                    errors=self.erro,
                    started_at=self.started_at,
                    aligners=self.aligner_names,
                    strains=self.strains,
                    sqlite_path=sqlite_path,
                ).render()
            except Exception as exc:  # noqa: BLE001
                erro_string = f"The overview report failed: {exc}\n"
                LOGGER.error(erro_string)
                self.erro.append(erro_string)

    def _remove_intermediate_files(self):
        """Remove intermediate files if not keeping them"""
        if self.options.keep_intermediate:
            return

        for directory in ("Positions_1", "faa"):
            try:
                shutil.rmtree(directory)
            except (PermissionError, OSError) as exc:
                LOGGER.debug("Could not remove %s: %s", directory, exc)

    def _write_error_file(self):
        """Write error messages to a file"""
        erro_file = "panvita_error_" + datetime.now().strftime("%d-%m-%Y_%H-%M-%S") + ".err"
        with open(erro_file, "w") as erro_out:
            string = "PanViTa " + str(datetime.now().strftime("%d-%m-%Y_%H-%M-%S")) + "\n"
            erro_out.write(string)
            erro_out.write(
                "The following lines contains the errors from the last runing.\nPlease, check them carefully.\n")
            for i in self.erro:
                erro_out.write(i)
            erro_out.write(
                "\nIf the lines appear empty, no error has been computed for the current run.\n")
        return erro_file

    def _print_final_messages(self):
        """Print final messages and citations"""
        self._merge_logged_errors()

        if len(self.erro) > 0:
            final_erro = self._write_error_file()
            LOGGER.info("\nNumber of errors reported: " + str(len(self.erro)))
            LOGGER.info("Please check the " + str(final_erro) + " file.\n")
        else:
            LOGGER.info("\nNo error reported!")

        self._print_citation()

    #: Reference of every database, printed at the end of a run.
    DATABASE_CITATIONS = {
        "-bacmet": "BacMet\thttps://doi.org/10.1093/nar/gkt1252\t2014",
        "-card": "CARD\thttps://doi.org/10.1093/nar/gkz935\t2020",
        "-megares": "MEGARes\thttps://doi.org/10.1093/nar/gkac1047\t2022",
        "-vfdb": "VFDB\thttps://doi.org/10.1093/nar/gky1080\t2019",
        "-resfinder": "ResFinder\thttps://doi.org/10.1093/jac/dks261\t2012",
        "-argannot": "ARG-ANNOT\thttps://doi.org/10.1128/AAC.01310-13\t2014",
        "-victors": "Victors\thttps://doi.org/10.1093/nar/gkx1038\t2018",
        "-victors-nucl": "Victors\thttps://doi.org/10.1093/nar/gkx1038\t2018",
    }

    def _print_citation(self):
        """Print citation information"""
        LOGGER.info(
            "That's all, folks!\n"
            "Thank you for using this script.\n"
            "If you're going to use results from PanViTa, please cite us:\n\n"
            "PanViTa\thttps://doi.org/10.3389/fbinf.2023.1070406\t2023\n\n"
            "Do not forget to quote the databases used.\n"
        )

        already_printed = set()
        for flag, citation in self.DATABASE_CITATIONS.items():
            if flag in self.options.databases and citation not in already_printed:
                LOGGER.info(citation)
                already_printed.add(citation)

        LOGGER.info(
            "\nDon't forget to mention the optional software too, if you already used them."
        )
        if self.options.metadata:
            LOGGER.info("mlst\thttps://doi.org/10.1186/1471-2105-11-595\t2010")
            LOGGER.info("mlst\thttps://github.com/tseemann/mlst")
        if self.options.annotate:
            LOGGER.info("prokka\thttps://doi.org/10.1093/bioinformatics/btu153\t2014")
        LOGGER.info("")

def main(argv=None):
    """Parse the command line, configure logging and run the analysis."""
    options = cli.set_options(cli.parse_args(argv))
    setup_logging(
        quiet=options.quiet, verbose=options.verbose, log_file=options.log_file
    )
    PanViTa(options).run()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
