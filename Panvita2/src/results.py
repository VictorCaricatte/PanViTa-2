# File: results.py
# Description: In-memory record of what each database analysis produced
#
# Until now every artefact was written to disk and immediately moved into a
# Results_<db>_<timestamp> folder, so nothing downstream could look at the run as
# a whole. The comparative analysis (comparative.py), the consolidated SQLite
# export (database_export.py) and the overview report (report.py) all need the
# same information, so each database analysis now leaves a DatabaseResult behind.
#
# Nothing is removed from disk: the per-database folders stay exactly as they
# were, this is only a summary kept in memory during the run.

import os
from dataclasses import dataclass, field

from . import db_sources


#: Pan-genome classes, in reporting order.
PAN_CLASSES = ("Core", "Accessory", "Exclusive")

#: Column headers of the two annotation levels of each database.
LABELS_BY_FLAG = {
    "-card": ("Drug_Class", "Resistance_Mechanism"),
    "-bacmet": ("Compound", "Resistance_Type"),
    "-vfdb": ("Virulence_Factor", "VF_Category"),
    "-megares": ("Drug_Class", "Mechanism"),
    "-resfinder": ("Resistance_Type", "Phenotype"),
    "-argannot": ("Antibiotic_Class", "Category"),
    "-victors": ("Product", "Category"),
    "-victors-nucl": ("Product", "Category"),
    "-custom": ("Classification_1", "Classification_2"),
}


def labels_for(db_param):
    """Return the two annotation column names of a database."""
    return LABELS_BY_FLAG.get(db_param, ("Classification_1", "Classification_2"))


def classify_pan(matrix):
    """Classify every gene of a presence/identity matrix.

    Parameters
    ----------
    matrix : pandas.DataFrame
        Strains as rows, genes as columns, identity (or 0) as values.

    Returns
    -------
    dict
        ``{gene: "Core"|"Accessory"|"Exclusive"}``. Genes absent everywhere are
        left out.
    """
    if matrix is None or matrix.empty:
        return {}

    total_strains = len(matrix.index)
    presence = (matrix > 0).sum(axis=0)

    classes = {}
    for gene, count in presence.items():
        count = int(count)
        if count <= 0:
            continue
        if count >= total_strains:
            classes[str(gene)] = "Core"
        elif count == 1:
            classes[str(gene)] = "Exclusive"
        else:
            classes[str(gene)] = "Accessory"
    return classes


@dataclass
class DatabaseResult:
    """Everything one database analysis produced during this run."""

    #: Command line flag, e.g. "-card".
    db_param: str
    #: Aligner suffix ("", "diamond" or "blast") when both aligners were used.
    aligner_suffix: str = ""
    #: Presence/identity matrix (strains x genes) kept in memory, because the
    #: CSV is moved into the results folder at the end of the analysis.
    matrix: object = None
    #: Gene -> primary classification (drug class, compound, virulence factor).
    meta1: dict = field(default_factory=dict)
    #: Gene -> secondary classification (mechanism, category).
    meta2: dict = field(default_factory=dict)
    #: Column headers used for the two classifications in the reports.
    label_1: str = "Classification_1"
    label_2: str = "Classification_2"
    #: Files produced (base names) and the folder they were moved into.
    outputs: list = field(default_factory=list)
    results_dir: str = None

    @property
    def db_name(self):
        """Short name used in file names, e.g. "card"."""
        return self.db_param.lstrip("-")

    @property
    def display_name(self):
        """Human readable database name, e.g. "CARD"."""
        name = db_sources.get_name(self.db_param)
        if self.aligner_suffix:
            return f"{name} ({self.aligner_suffix.upper()})"
        return name

    @property
    def category(self):
        """"resistance", "virulence" or "other"."""
        return db_sources.get_category(self.db_param)

    @property
    def strains(self):
        if self.matrix is None:
            return []
        return [str(index) for index in self.matrix.index]

    @property
    def genes(self):
        if self.matrix is None:
            return []
        return [str(column) for column in self.matrix.columns]

    @property
    def pan_classes(self):
        """Gene -> Core/Accessory/Exclusive."""
        if not hasattr(self, "_pan_classes") or self._pan_classes is None:
            self._pan_classes = classify_pan(self.matrix)
        return self._pan_classes

    def pan_counts(self):
        """Number of core, accessory and exclusive genes."""
        counts = dict.fromkeys(PAN_CLASSES, 0)
        for pan_class in self.pan_classes.values():
            counts[pan_class] += 1
        return counts

    def genes_per_strain(self):
        """Strain -> number of genes detected."""
        if self.matrix is None:
            return {}
        return {
            str(strain): int((self.matrix.loc[strain] > 0).sum())
            for strain in self.matrix.index
        }

    def output_path(self, name):
        """Path of one output file, relative to the run directory."""
        if self.results_dir:
            return os.path.join(self.results_dir, name)
        return name

    def find_output(self, *fragments, extensions=None):
        """First output whose name contains every fragment (and matches ext)."""
        for name in self.outputs:
            lowered = name.lower()
            if all(fragment.lower() in lowered for fragment in fragments):
                if extensions and not lowered.endswith(tuple(extensions)):
                    continue
                return name
        return None
