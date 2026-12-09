# File: cli.py
# Description: Command line parsing and the validated options object
#
# Every module used to read sys.argv directly (functions.py, visualization.py,
# ncbi.py, panvita.py). That made malformed flags fail silently: "-t abc" fell
# back to the default without telling the user, "-i" without a value was ignored
# and so on. Parsing now happens once, here, with argparse; the rest of the code
# receives a validated PanVitaOptions instance.
#
# The historical single dash spellings ("-card", "-save-genes", "-update", ...)
# are kept exactly as they were, so existing scripts and the PyQt interface
# (Interface.py, build_args) keep working unchanged.

import argparse
import os
import sys
from dataclasses import dataclass, field, replace

VERSION = "2.0.4"

#: Database flags in the order they are advertised in the help text.
DATABASE_FLAGS = [
    "-bacmet",
    "-card",
    "-megares",
    "-vfdb",
    "-resfinder",
    "-argannot",
    "-victors",
    "-victors-nucl",
]

#: Databases that are searched with tblastn instead of blastp/DIAMOND.
NUCLEOTIDE_DATABASES = {"-megares", "-resfinder", "-victors-nucl"}

GENBANK_EXTENSIONS = (".gbk", ".gbf", ".gbff")
TABLE_EXTENSIONS = (".csv", ".tsv", ".txt")

HELP_TEXT = """
Hello user!

PanViTa has the function of comparing multiple genomes against previously selected databases.
The result consists of a clustermap and a presence matrix.

As input use GBF or GBK files derived from Prokka or available on NCBI.
WARNING! Files from NCBI MUST have .gbf or .gbff extension.

USAGE:
python3 {program} -card -vfdb -bacmet -megares files.gbk

Databases:
-bacmet\tAntibacterial Biocide and Metal Resistance Genes Database
-card\tComprehensive Antibiotic Resistance Database
-megares\tMEGARes Antimicrobial Resistance Database
-vfdb\tVirulence Factor Database
-resfinder\tResFinder Resistance Database
-argannot\tARG-ANNOT Antibiotic Resistance Gene Annotation
-victors\tVictors Virulence Factors Database (Proteins)
-victors-nucl\tVictors Virulence Factors Database (Nucleotides)
-custom [path]\tUse a custom FASTA database (provide path after flag)

Parameters:
-update\tUpdate databases and dependences
-u\tSame as -update
-help\tPrint this help
-h\tSame as -help
-v\tPrint version and exit
-keep\tMaintains the protein sequences used, as well as the CDS position files
-k\tSame as -keep
-i\tMinimum identity to infer presence (default = 70)
-c\tMinimum coverage to infer presence (default = 70)
-t\tNumber of threads to use (default = all available CPUs)
-d\tForce to use DIAMOND from system
-diamond\tForce to use DIAMOND only for alignments
-blast\tForce to use BLAST only for alignments
-both\tUse both DIAMOND and BLAST for alignments
-pdf\tFigures will be saved as PDF (default)
-png\tFigures will be saved as PNG (WARNING! High memory consumption)
-save-genes\tSave found genes in individual .faa files for each genome
-g\tDownload the genomes fasta files (require CSV, TSV, or TXT table from NCBI)
-a\tDownload and annote the genomes using PROKKA pipeline (require CSV, TSV, or TXT table from NCBI)
--prokka [path]\tSpecify the path for the PROKKA executable if it's not in your system PATH
-b\tDownload the genome GenBank files (require CSV, TSV, or TXT table from NCBI)
-s\tKeep the locus_tag as same as the strain (require -b)
-m\tGet the metadata from BioSample IDs (require CSV, TSV, or TXT table from NCBI)

Genotype-phenotype association:
-metadata [path]	Table with one row per genome and one column per phenotype
	(CSV/TSV). Every gene is tested against every phenotype with a
	two sided Fisher exact test, corrected for multiple testing (FDR).
-fdr [value]	Significance threshold on the q-value (default = 0.05)

Consolidated outputs (complementary, the per-database folders are kept):
-no-overview	Do not build panvita_overview.html
-no-comparative	Do not compare resistance against virulence databases
-no-sqlite	Do not write the consolidated panvita_results.db

Logging and network:
-quiet\tOnly print warnings and errors
-verbose\tPrint debug information (external command lines, stack traces)
-log-file [path]\tAlso write a detailed log to this file
--insecure-ssl\tDisable TLS certificate verification for downloads (NOT recommended;
\tuse only on networks with a broken certificate store)

Note: If no aligner is specified, the program will prompt you to choose between DIAMOND, BLAST, or both.

Contact: victorsc@ufmg.br , dlnrodrigues@ufmg.br
"""

BANNER = """
Hello user!

This script has the function of comparing multiple genomes against previously selected databases.
The result consists of a clustermap, presence matrix, UpSet plots, Networks and PCoA.

Contact: dlnrodrigues@ufmg.br - victorsc@ufmg.br - vinicius.oliveira.1444802@sga.pucminas.br

Let's continue with your analysis."""


@dataclass
class PanVitaOptions:
    """Validated runtime configuration for a single PanViTa execution."""

    # Databases
    databases: list = field(default_factory=list)
    custom_db: str = None

    # Thresholds and resources
    identity: float = 70.0
    coverage: float = 70.0
    evalue: float = 5e-06
    threads: int = 1

    # Aligner selection: "diamond", "blast", "both" or None (ask the user)
    aligner: str = None
    system_diamond: bool = False

    # Input
    inputs: list = field(default_factory=list)
    table: str = None

    # NCBI helpers
    download_genbank: bool = False
    download_fasta: bool = False
    annotate: bool = False
    metadata: bool = False
    strain_locus_tag: bool = False
    prokka: str = None

    # Output
    file_type: str = "pdf"
    keep_intermediate: bool = False
    save_genes: bool = False

    # Genotype-phenotype association
    metadata_table: str = None
    fdr: float = 0.05

    # Consolidated outputs (on by default, complementary to the existing folders)
    overview_report: bool = True
    comparative: bool = True
    sqlite_export: bool = True

    # Misc
    update: bool = False
    insecure_ssl: bool = False
    quiet: bool = False
    verbose: bool = False
    log_file: str = None

    @property
    def uses_nucleotide_database(self):
        return any(db in NUCLEOTIDE_DATABASES for db in self.databases)

    @property
    def wants_ncbi_download(self):
        return any(
            (
                self.download_genbank,
                self.download_fasta,
                self.annotate,
                self.metadata,
            )
        )

    def copy(self, **changes):
        return replace(self, **changes)


class PanVitaArgumentParser(argparse.ArgumentParser):
    """Argument parser that keeps the curated help text of PanViTa."""

    def format_help(self):
        return HELP_TEXT.format(program=os.path.basename(sys.argv[0] or "panvita.py"))

    def format_usage(self):
        return "usage: python3 panvita.py -card -vfdb -bacmet -megares files.gbk\n"

    def error(self, message):
        self.exit(2, f"\nERROR: {message}\nRun 'python3 panvita.py -help' for usage.\n")


def build_parser():
    """Create the argparse parser used by :func:`parse_args`."""
    # allow_abbrev=False keeps "-c" from swallowing "-card"; argparse still
    # matches the full option strings exactly.
    parser = PanVitaArgumentParser(
        prog="panvita.py",
        add_help=False,
        allow_abbrev=False,
    )

    parser.add_argument("-h", "-help", "--help", dest="show_help", action="store_true")
    parser.add_argument(
        "-v", "-version", "--version", dest="show_version", action="store_true"
    )

    for flag in DATABASE_FLAGS:
        parser.add_argument(flag, dest=f"db_{flag[1:].replace('-', '_')}", action="store_true")
    parser.add_argument("-custom", "--custom", dest="custom_db", metavar="PATH")

    parser.add_argument("-i", "--identity", dest="identity", type=float, default=70.0)
    parser.add_argument("-c", "--coverage", dest="coverage", type=float, default=70.0)
    parser.add_argument("-t", "--threads", dest="threads", type=int, default=None)

    aligner = parser.add_mutually_exclusive_group()
    aligner.add_argument(
        "-diamond", "--diamond", dest="aligner", action="store_const", const="diamond"
    )
    aligner.add_argument(
        "-blast", "--blast", dest="aligner", action="store_const", const="blast"
    )
    aligner.add_argument(
        "-both", "--both", dest="aligner", action="store_const", const="both"
    )
    parser.add_argument("-d", dest="system_diamond", action="store_true")

    parser.add_argument("-pdf", "--pdf", dest="pdf", action="store_true")
    parser.add_argument("-png", "--png", dest="png", action="store_true")
    parser.add_argument(
        "-save-genes", "--save-genes", dest="save_genes", action="store_true"
    )
    parser.add_argument("-keep", "-k", "--keep", dest="keep", action="store_true")

    parser.add_argument("-g", dest="download_fasta", action="store_true")
    parser.add_argument("-a", dest="annotate", action="store_true")
    parser.add_argument("-b", dest="download_genbank", action="store_true")
    parser.add_argument("-m", dest="metadata", action="store_true")
    parser.add_argument("-s", dest="strain_locus_tag", action="store_true")
    parser.add_argument("--prokka", dest="prokka", metavar="PATH")

    parser.add_argument(
        "-metadata", "--metadata", dest="metadata_table", metavar="PATH"
    )
    parser.add_argument("-fdr", "--fdr", dest="fdr", type=float, default=0.05)

    parser.add_argument(
        "-no-overview", "--no-overview", dest="overview_report",
        action="store_false", default=True,
    )
    parser.add_argument(
        "-no-comparative", "--no-comparative", dest="comparative",
        action="store_false", default=True,
    )
    parser.add_argument(
        "-no-sqlite", "--no-sqlite", dest="sqlite_export",
        action="store_false", default=True,
    )

    parser.add_argument("-update", "-u", "--update", dest="update", action="store_true")
    parser.add_argument(
        "--insecure-ssl", "-insecure-ssl", dest="insecure_ssl", action="store_true"
    )
    parser.add_argument("-quiet", "--quiet", dest="quiet", action="store_true")
    parser.add_argument("-verbose", "--verbose", dest="verbose", action="store_true")
    parser.add_argument("-log-file", "--log-file", dest="log_file", metavar="PATH")

    parser.add_argument("inputs", nargs="*", metavar="FILES")

    return parser


def _classify_inputs(raw_inputs, custom_db, parser):
    """Split the positional arguments into genome files and the NCBI table."""
    genomes = []
    table = None
    unknown = []

    for item in raw_inputs:
        lowered = item.lower()
        if custom_db and os.path.normpath(item) == os.path.normpath(custom_db):
            continue
        if lowered.endswith(GENBANK_EXTENSIONS):
            genomes.append(item)
        elif lowered.endswith(TABLE_EXTENSIONS):
            if table is None:
                table = item
        else:
            unknown.append(item)

    if unknown:
        parser.error(
            "unrecognised argument(s): "
            + ", ".join(unknown)
            + ". Genome files must end in .gbk/.gbf/.gbff and NCBI tables in .csv/.tsv/.txt"
        )

    return genomes, table


def parse_args(argv=None, parser=None):
    """Parse ``argv`` and return a validated :class:`PanVitaOptions`.

    ``argv`` defaults to ``sys.argv[1:]``. Help and version requests raise
    ``SystemExit`` after printing, matching the previous behaviour.
    """
    if argv is None:
        argv = sys.argv[1:]
    parser = parser or build_parser()

    # argparse only accepts one contiguous block of positionals, but PanViTa has
    # always been called with the input files scattered between the flags (the
    # graphical interface does exactly that: "... -m table.csv -png a.gbk b.gbk").
    # Collect the leftovers by hand and reject only the unknown *flags*.
    namespace, extras = parser.parse_known_args(list(argv))

    unknown_flags = [item for item in extras if item.startswith("-")]
    if unknown_flags:
        parser.error("unrecognized arguments: " + " ".join(unknown_flags))
    namespace.inputs = list(namespace.inputs) + [
        item for item in extras if not item.startswith("-")
    ]

    if namespace.show_version:
        print("-----------------------------------------------")
        print("PanViTa - Pan Virulence and resisTance Analysis")
        print("https://doi.org/10.3389/fbinf.2023.1070406")
        print(f"version {VERSION}")
        print("-----------------------------------------------")
        raise SystemExit(0)

    databases = [flag for flag in DATABASE_FLAGS if getattr(namespace, f"db_{flag[1:].replace('-', '_')}")]
    if namespace.custom_db:
        databases.append("-custom")

    genomes, table = _classify_inputs(namespace.inputs, namespace.custom_db, parser)

    nothing_to_do = not databases and not namespace.update and not any(
        (
            namespace.download_fasta,
            namespace.annotate,
            namespace.download_genbank,
            namespace.metadata,
        )
    )
    if namespace.show_help or nothing_to_do:
        parser.print_help()
        raise SystemExit(0)

    for name, value in (("-i", namespace.identity), ("-c", namespace.coverage)):
        if not 0 <= value <= 100:
            parser.error(f"{name} must be a percentage between 0 and 100 (got {value})")

    threads = namespace.threads
    if threads is None:
        threads = os.cpu_count() or 1
    elif threads < 1:
        parser.error(f"-t must be a positive number of threads (got {threads})")

    if namespace.custom_db and not os.path.exists(namespace.custom_db):
        parser.error(f"the custom database was not found: {namespace.custom_db}")

    if namespace.png and namespace.pdf:
        parser.error("-pdf and -png are mutually exclusive")

    if namespace.metadata_table and not os.path.exists(namespace.metadata_table):
        parser.error(f"the metadata table was not found: {namespace.metadata_table}")

    if not 0 < namespace.fdr <= 1:
        parser.error(f"-fdr must be between 0 and 1 (got {namespace.fdr})")

    options = PanVitaOptions(
        databases=databases,
        custom_db=namespace.custom_db,
        identity=namespace.identity,
        coverage=namespace.coverage,
        threads=threads,
        aligner=namespace.aligner,
        system_diamond=namespace.system_diamond,
        inputs=genomes,
        table=table,
        download_genbank=namespace.download_genbank,
        download_fasta=namespace.download_fasta,
        annotate=namespace.annotate,
        metadata=namespace.metadata,
        strain_locus_tag=namespace.strain_locus_tag,
        prokka=namespace.prokka,
        file_type="png" if namespace.png else "pdf",
        keep_intermediate=namespace.keep,
        save_genes=namespace.save_genes,
        metadata_table=namespace.metadata_table,
        fdr=namespace.fdr,
        overview_report=namespace.overview_report,
        comparative=namespace.comparative,
        sqlite_export=namespace.sqlite_export,
        update=namespace.update,
        insecure_ssl=namespace.insecure_ssl,
        quiet=namespace.quiet,
        verbose=namespace.verbose,
        log_file=namespace.log_file,
    )

    if options.wants_ncbi_download and not options.table:
        parser.error(
            "the download options (-a, -b, -g, -m) require a table from NCBI "
            "(.csv, .tsv or .txt)"
        )

    return options


# ---------------------------------------------------------------------------
# Process wide access to the parsed options
# ---------------------------------------------------------------------------
# Modules such as visualization.py need a handful of user choices (output
# format, thresholds). Instead of reaching into sys.argv they ask for the
# options object stored here by panvita.py. Tests can inject their own with
# set_options().

_OPTIONS = None


def set_options(options):
    """Store the options for the current run and return them."""
    global _OPTIONS
    _OPTIONS = options
    return _OPTIONS


def get_options():
    """Return the options of the current run.

    Falls back to the defaults when nothing was parsed yet, which happens in
    worker processes spawned by ``concurrent.futures`` and in unit tests.
    """
    global _OPTIONS
    if _OPTIONS is None:
        _OPTIONS = PanVitaOptions()
    return _OPTIONS
