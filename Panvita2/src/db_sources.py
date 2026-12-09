# File: db_sources.py
# Description: Central registry of the reference databases used by PanViTa
#
# Why a registry
# 
# The download URL, the expected file name, the sequence type and the index base
# name of every database used to be hardcoded inside seven nearly identical
# methods of bank.py. Keeping them here means:
#   * changing a broken upstream link is a one line edit;
#   * a new database only needs a new entry;
#   * bank.py can validate every download the same way.
#
# Mirrors
# 
# The primary source is the curated mirror kept at
# https://github.com/VictorCaricatte/DataBase-for-Bioinformatics
# (folder "ForScripts", already in the exact format PanViTa parses). The original
# upstream URL is kept as a fallback so provenance is preserved and the mirror
# never becomes a single point of failure.

from dataclasses import dataclass, field

MIRROR_BASE = (
    "https://raw.githubusercontent.com/VictorCaricatte/"
    "DataBase-for-Bioinformatics/main"
)


def mirror(path):
    """Build a raw URL for a file of the mirror repository."""
    return f"{MIRROR_BASE}/{path.lstrip('/')}"


@dataclass
class Source:
    """One candidate location for a database file."""

    url: str
    #: "gz" when the remote file is gzip compressed, None otherwise.
    compression: str = None


@dataclass
class DatabaseFile:
    """A file that must be present inside the local DB directory."""

    #: Final name inside the DB directory.
    filename: str
    #: Candidate locations, tried in order.
    sources: list
    #: Minimum plausible size in bytes; smaller downloads are rejected.
    min_bytes: int = 2048
    #: Expected first character(s) of the file (">" for FASTA).
    expected_prefix: str = None
    #: Rebuild broken multi-line FASTA headers before indexing.
    fix_headers: bool = False


@dataclass
class DatabaseSpec:
    """Everything PanViTa needs to know about one database."""

    #: Command line flag, e.g. "-card".
    flag: str
    #: Human readable name used in log messages and citations.
    name: str
    #: Files to download.
    files: list
    #: Base name of the alignment indexes (without extension).
    index_base: str
    #: FASTA used to build the indexes.
    index_fasta: str
    #: "protein" or "nucleotide".
    db_type: str = "protein"
    #: "resistance", "virulence" or "other". Drives the comparative analysis.
    category: str = "resistance"
    #: Extra indexes built from a second FASTA of the same database.
    extra_indexes: list = field(default_factory=list)

    @property
    def is_nucleotide(self):
        return self.db_type == "nucleotide"


@dataclass
class ExtraIndex:
    """A secondary index built from another FASTA of the same database."""

    index_base: str
    fasta: str
    db_type: str = "nucleotide"

    @property
    def is_nucleotide(self):
        return self.db_type == "nucleotide"


BACMET = DatabaseSpec(
    flag="-bacmet",
    name="BacMet",
    index_base="bacmet_2",
    index_fasta="bacmet_2.fasta",
    db_type="protein",
    category="resistance",
    files=[
        DatabaseFile(
            filename="bacmet_2.fasta",
            expected_prefix=">",
            min_bytes=100_000,
            sources=[
                Source(mirror("Database/Prokaryotes/Biocide/BacMet/ForScripts/bacmet_2.fasta")),
                Source("http://bacmet.biomedicine.gu.se/download/BacMet2_EXP_database.fasta"),
            ],
        ),
        DatabaseFile(
            filename="bacmet_2.txt",
            min_bytes=50_000,
            sources=[
                Source(mirror("Database/Prokaryotes/Biocide/BacMet/ForScripts/bacmet_2.txt")),
                Source("http://bacmet.biomedicine.gu.se/download/BacMet2_EXP.753.mapping.txt"),
            ],
        ),
    ],
)

VFDB = DatabaseSpec(
    flag="-vfdb",
    name="VFDB",
    index_base="vfdb_core",
    index_fasta="vfdb_core.fasta",
    db_type="protein",
    category="virulence",
    files=[
        DatabaseFile(
            filename="vfdb_core.fasta",
            expected_prefix=">",
            min_bytes=500_000,
            sources=[
                # Mirror first: www.mgc.ac.cn is frequently unreachable from
                # outside China and only publishes a gzipped copy.
                Source(mirror("Database/Prokaryotes/Virulance/VFDB/ForScripts/vfdb_core.fasta")),
                Source(mirror("Database/Prokaryotes/Virulance/VFDB/Protein/VFDB_setA_pro.fas")),
                Source("https://www.mgc.ac.cn/VFs/Down/VFDB_setA_pro.fas.gz", compression="gz"),
            ],
        )
    ],
)

CARD = DatabaseSpec(
    flag="-card",
    name="CARD",
    index_base="card_protein_homolog_model",
    index_fasta="card_protein_homolog_model.fasta",
    db_type="protein",
    category="resistance",
    files=[
        DatabaseFile(
            filename="card_protein_homolog_model.fasta",
            expected_prefix=">",
            min_bytes=500_000,
            sources=[
                # The mirror serves the plain FASTA, so the tar.bz2 from
                # card.mcmaster.ca/latest/data no longer has to be unpacked.
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/CARD/ForScripts/"
                        "card_protein_homolog_model.fasta"
                    )
                ),
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/CARD/card-data/"
                        "protein_fasta_protein_homolog_model.fasta"
                    )
                ),
            ],
        ),
        DatabaseFile(
            filename="aro_index.tsv",
            min_bytes=100_000,
            sources=[
                Source(mirror("Database/Prokaryotes/Resistance/CARD/ForScripts/aro_index.tsv")),
                Source(mirror("Database/Prokaryotes/Resistance/CARD/card-data/aro_index.tsv")),
            ],
        ),
    ],
)

MEGARES = DatabaseSpec(
    flag="-megares",
    name="MEGARes",
    index_base="megares_v3",
    index_fasta="megares_v3.fasta",
    db_type="nucleotide",
    category="resistance",
    files=[
        DatabaseFile(
            filename="megares_v3.fasta",
            expected_prefix=">",
            min_bytes=1_000_000,
            sources=[
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/MEGARes/ForScripts/megares_v3.fasta"
                    )
                ),
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/MEGARes/megares_v3.00/"
                        "megares_database_v3.00.fasta"
                    )
                ),
                Source(
                    "https://www.meglab.org/downloads/megares_v3.00/"
                    "megares_database_v3.00.fasta"
                ),
            ],
        )
    ],
)

RESFINDER = DatabaseSpec(
    flag="-resfinder",
    name="ResFinder",
    index_base="resfinder",
    index_fasta="resfinder.fasta",
    db_type="nucleotide",
    category="resistance",
    files=[
        DatabaseFile(
            filename="resfinder.fasta",
            expected_prefix=">",
            min_bytes=500_000,
            sources=[
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/Resfinder/ForScripts/resfinder.fasta"
                    )
                ),
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/Resfinder/resfinder-4.7.2/all.fsa"
                    )
                ),
            ],
        )
    ],
)

ARGANNOT = DatabaseSpec(
    flag="-argannot",
    name="ARG-ANNOT",
    index_base="argannot",
    index_fasta="argannot.fasta",
    db_type="protein",
    category="resistance",
    files=[
        DatabaseFile(
            filename="argannot.fasta",
            expected_prefix=">",
            min_bytes=100_000,
            sources=[
                Source(
                    mirror(
                        "Database/Prokaryotes/Resistance/ARG-ANNOT/"
                        "ARG-ANNOT_AA_V6_July2019.fasta"
                    )
                )
            ],
        )
    ],
)

VICTORS = DatabaseSpec(
    flag="-victors",
    name="Victors",
    index_base="victors",
    index_fasta="victorsprotein.fasta",
    db_type="protein",
    category="virulence",
    files=[
        DatabaseFile(
            filename="victorsprotein.fasta",
            expected_prefix=">",
            min_bytes=500_000,
            fix_headers=True,
            sources=[
                Source(mirror("Database/Prokaryotes/Virulance/Victors/victorsprotein.fasta"))
            ],
        ),
        DatabaseFile(
            filename="victorsgene.fasta",
            expected_prefix=">",
            min_bytes=500_000,
            fix_headers=True,
            sources=[
                Source(mirror("Database/Prokaryotes/Virulance/Victors/victorsgene.fasta"))
            ],
        ),
    ],
    extra_indexes=[
        ExtraIndex(index_base="victors_nucl", fasta="victorsgene.fasta", db_type="nucleotide")
    ],
)

#: "-victors-nucl" shares every file with "-victors"; only the index differs.
VICTORS_NUCL_INDEX = "victors_nucl"

LATLON = DatabaseFile(
    filename="latlon.csv",
    min_bytes=1024,
    sources=[
        Source(mirror("Additional/Latlon/latlon.csv")),
        Source(
            "https://raw.githubusercontent.com/dlnrodrigues/panvita/"
            "dlnrodrigues-Supplementary/latlon.csv"
        ),
    ],
)

#: Databases downloaded on every run, in the order they are checked.
ALL_DATABASES = [BACMET, VFDB, CARD, MEGARES, RESFINDER, ARGANNOT, VICTORS]

#: Which side of the comparative analysis each database belongs to.
#: BacMet is included with the resistance databases: biocide and metal
#: resistance is still resistance, and grouping it there is what makes the
#: "resistance versus virulence" comparison complete.
CATEGORY_BY_FLAG = {
    "-bacmet": "resistance",
    "-card": "resistance",
    "-megares": "resistance",
    "-resfinder": "resistance",
    "-argannot": "resistance",
    "-vfdb": "virulence",
    "-victors": "virulence",
    "-victors-nucl": "virulence",
    # A user supplied FASTA has no known category, so it is reported but never
    # mixed into the resistance/virulence statistics.
    "-custom": "other",
}

#: Human readable name of every database, including the ones without a spec.
NAME_BY_FLAG = {
    "-bacmet": "BacMet",
    "-card": "CARD",
    "-megares": "MEGARes",
    "-resfinder": "ResFinder",
    "-argannot": "ARG-ANNOT",
    "-vfdb": "VFDB",
    "-victors": "Victors (proteins)",
    "-victors-nucl": "Victors (nucleotides)",
    "-custom": "Custom database",
}


def get_category(flag):
    """Return "resistance", "virulence" or "other" for a database flag."""
    return CATEGORY_BY_FLAG.get(flag, "other")


def get_name(flag):
    """Return the display name of a database flag."""
    return NAME_BY_FLAG.get(flag, flag.lstrip("-").upper())


#: Maps a command line flag to the index base name and its sequence type.
INDEX_BY_FLAG = {
    "-bacmet": ("bacmet_2", "protein"),
    "-vfdb": ("vfdb_core", "protein"),
    "-card": ("card_protein_homolog_model", "protein"),
    "-megares": ("megares_v3", "nucleotide"),
    "-resfinder": ("resfinder", "nucleotide"),
    "-argannot": ("argannot", "protein"),
    "-victors": ("victors", "protein"),
    "-victors-nucl": ("victors_nucl", "nucleotide"),
    "-custom": ("custom", "protein"),
}


def get_database(flag):
    """Return the :class:`DatabaseSpec` for a command line flag."""
    for spec in ALL_DATABASES:
        if spec.flag == flag:
            return spec
    return None
