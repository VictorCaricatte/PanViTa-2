# File: association.py
# Description: Genotype to phenotype association (Fisher exact test + FDR)
#
# Everything else in PanViTa is descriptive: it says which genes each genome
# carries. This module answers the next question, the one that usually motivates
# the analysis in the first place:
#
#     "Which genes are associated with my clinical isolates?"
#     "Which genes are associated with the phenotypically resistant strains?"
#
# The user supplies a metadata table (one row per genome, one column per
# phenotype) and every gene is tested against every phenotype with a two sided
# Fisher exact test on the 2x2 presence/absence table. Because one run tests
# thousands of genes, raw p-values are meaningless on their own: they are
# corrected with Benjamini-Hochberg (FDR) and the q-value is what decides
# significance.
#
# What this is NOT: a causal claim. Bacterial genomes are clonal, so genes that
# travel together in a lineage will all come out associated (population
# structure). The output is a ranked list of hypotheses, in the spirit of
# Scoary; confirming them needs experiments or a structure-aware method.

import os
from dataclasses import dataclass, field
from datetime import datetime

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg", force=False)
import matplotlib.pyplot as plt  # noqa: E402

from .cli import get_options  # noqa: E402
from .logger import get_logger  # noqa: E402

try:
    from scipy.stats import fisher_exact
except ImportError:  # pragma: no cover - scipy is a declared dependency
    fisher_exact = None

LOGGER = get_logger("association")

#: Column names accepted as the genome identifier, in order of preference.
STRAIN_COLUMNS = (
    "strain", "strains", "genome", "genomes", "sample", "samples",
    "isolate", "isolates", "id", "assembly", "file",
)

#: A phenotype needs at least this many genomes in each compared group.
MIN_GROUP_SIZE = 2

#: More levels than this and the column is treated as free text, not a phenotype.
MAX_LEVELS = 10

#: Genes shown in the volcano plot labels.
MAX_LABELLED_HITS = 15


def benjamini_hochberg(pvalues):
    """Benjamini-Hochberg FDR correction.

    Returns the q-values in the original order. Implemented here (rather than
    pulling statsmodels in) because it is six lines and this is the only place
    PanViTa needs it.
    """
    pvalues = np.asarray(pvalues, dtype=float)
    n = pvalues.size
    if n == 0:
        return np.array([])

    order = np.argsort(pvalues)
    ranked = pvalues[order]
    # q_i = min over k >= i of (n / k) * p_k, walking backwards keeps it monotone
    adjusted = ranked * n / np.arange(1, n + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1]
    adjusted = np.clip(adjusted, 0.0, 1.0)

    qvalues = np.empty(n, dtype=float)
    qvalues[order] = adjusted
    return qvalues


@dataclass
class AssociationOutcome:
    """Result of the genotype-phenotype analysis."""

    output_dir: str
    files: list = field(default_factory=list)
    table: object = None
    phenotypes: list = field(default_factory=list)
    significant: object = None
    alpha: float = 0.05
    matched_strains: list = field(default_factory=list)
    unmatched_metadata: list = field(default_factory=list)
    unmatched_genomes: list = field(default_factory=list)
    skipped: list = field(default_factory=list)

    def path(self, name):
        return os.path.join(self.output_dir, name)

    @property
    def n_significant(self):
        if self.significant is None:
            return 0
        return len(self.significant)


class AssociationAnalyzer:
    """Test every gene against every phenotype of a user metadata table."""

    def __init__(self, results, metadata_path, options=None, output_dir=None,
                 timestamp=None):
        self.results = [r for r in results if r.matrix is not None and not r.matrix.empty]
        self.metadata_path = metadata_path
        self.options = options or get_options()
        self.timestamp = timestamp or datetime.now()
        self.output_dir = output_dir or (
            "Association_" + self.timestamp.strftime("%d-%m-%Y_%H-%M-%S")
        )
        self.alpha = float(getattr(self.options, "fdr", 0.05) or 0.05)
        self.file_type = self.options.file_type
        self._files = []

    # Input

    def _register(self, name):
        self._files.append(name)
        return os.path.join(self.output_dir, name)

    def read_metadata(self):
        """Read the metadata table and return (DataFrame indexed by strain)."""
        separator = "," if str(self.metadata_path).lower().endswith(".csv") else "\t"
        frame = pd.read_csv(self.metadata_path, sep=separator, dtype=str)
        frame.columns = [str(column).strip() for column in frame.columns]

        if frame.empty or len(frame.columns) < 2:
            raise ValueError(
                "the metadata table needs a genome column and at least one "
                "phenotype column"
            )

        lowered = {column.lower(): column for column in frame.columns}
        strain_column = next(
            (lowered[name] for name in STRAIN_COLUMNS if name in lowered),
            frame.columns[0],
        )
        LOGGER.info("  - genome column: '%s'", strain_column)

        frame[strain_column] = frame[strain_column].astype(str).str.strip()
        frame = frame.drop_duplicates(subset=[strain_column], keep="first")
        return frame.set_index(strain_column)

    def presence_matrix(self):
        """Binary strain x gene matrix, with the database of each gene."""
        columns = {}
        origin = {}

        for result in self.results:
            binary = (result.matrix > 0).astype(int)
            for gene in binary.columns:
                name = str(gene).strip()
                series = binary[gene]
                if name in columns:
                    columns[name] = np.maximum(columns[name], series)
                else:
                    columns[name] = series
                    origin[name] = (result.display_name, result.category)

        if not columns:
            return pd.DataFrame(), {}
        return pd.DataFrame(columns), origin

    # Statistics

    @staticmethod
    def _phenotype_groups(values):
        """{level: [strains]} for one phenotype column, ignoring empty cells."""
        groups = {}
        for strain, value in values.items():
            if value is None:
                continue
            text = str(value).strip()
            if not text or text.lower() in {"nan", "na", "n/a", "none", "-", ""}:
                continue
            groups.setdefault(text, []).append(strain)
        return groups

    def _test_gene(self, presence, group, rest):
        """Fisher exact test for one gene against one group of strains."""
        present_in_group = int(presence[group].sum())
        present_in_rest = int(presence[rest].sum())
        absent_in_group = len(group) - present_in_group
        absent_in_rest = len(rest) - present_in_rest

        table = [
            [present_in_group, present_in_rest],
            [absent_in_group, absent_in_rest],
        ]
        odds_ratio, pvalue = fisher_exact(table, alternative="two-sided")

        # Haldane-Anscombe correction, only so the volcano plot has a finite
        # axis when a cell is zero (the p-value above is the exact one).
        corrected = (
            ((present_in_group + 0.5) * (absent_in_rest + 0.5))
            / ((absent_in_group + 0.5) * (present_in_rest + 0.5))
        )

        return {
            "Present_in_group": present_in_group,
            "Absent_in_group": absent_in_group,
            "Present_in_rest": present_in_rest,
            "Absent_in_rest": absent_in_rest,
            "Frequency_in_group": round(present_in_group / len(group), 4),
            "Frequency_in_rest": round(present_in_rest / len(rest), 4) if rest else 0.0,
            "Odds_ratio": float(odds_ratio),
            "Log2_odds_ratio": float(np.log2(corrected)),
            "P_value": float(pvalue),
        }

    def _analyse_phenotype(self, name, values, presence, origin, outcome):
        """Every gene against every level of one phenotype column."""
        groups = self._phenotype_groups(values)
        usable = {
            level: [s for s in strains if s in presence.index]
            for level, strains in groups.items()
        }
        usable = {level: strains for level, strains in usable.items() if strains}

        if len(usable) < 2:
            message = (
                f"phenotype '{name}' skipped: it needs at least two groups "
                f"(found {len(usable)})"
            )
            LOGGER.warning("  - %s", message)
            outcome.skipped.append(message)
            return []

        if len(usable) > MAX_LEVELS:
            message = (
                f"phenotype '{name}' skipped: {len(usable)} different values look "
                "like free text rather than groups"
            )
            LOGGER.warning("  - %s", message)
            outcome.skipped.append(message)
            return []

        levels = sorted(usable)
        # Two groups compare against each other; more than two use one-vs-rest,
        # which is the usual way of reading a multi level phenotype.
        comparisons = []
        if len(levels) == 2:
            comparisons.append((levels[0], usable[levels[0]], usable[levels[1]]))
        else:
            for level in levels:
                rest = [s for other, strains in usable.items() if other != level
                        for s in strains]
                comparisons.append((level, usable[level], rest))

        rows = []
        for level, group, rest in comparisons:
            if len(group) < MIN_GROUP_SIZE or len(rest) < MIN_GROUP_SIZE:
                message = (
                    f"phenotype '{name}', group '{level}' skipped: {len(group)} vs "
                    f"{len(rest)} genomes, at least {MIN_GROUP_SIZE} are needed on "
                    "each side"
                )
                LOGGER.warning("  - %s", message)
                outcome.skipped.append(message)
                continue

            tested = 0
            invariant = 0
            for gene in presence.columns:
                column = presence[gene]
                total_present = int(column.sum())
                # A gene carried by everyone (or by nobody) cannot separate groups.
                if total_present == 0 or total_present == len(presence.index):
                    invariant += 1
                    continue

                statistics = self._test_gene(column, group, rest)
                database, category = origin.get(gene, ("Unknown", "other"))
                rows.append({
                    "Phenotype": name,
                    "Group": level,
                    "Compared_with": (
                        levels[1] if len(levels) == 2 else "all other groups"
                    ),
                    "Gene": gene,
                    "Database": database,
                    "Class": category.capitalize(),
                    "Genomes_in_group": len(group),
                    "Genomes_compared": len(rest),
                    **statistics,
                })
                tested += 1

            LOGGER.info(
                "  - %s = '%s': %s genes tested (%s carried by every genome or by "
                "none were skipped), %s vs %s genomes",
                name, level, tested, invariant, len(group), len(rest),
            )
            self._warn_if_underpowered(name, level, group, rest, tested, outcome)
        return rows

    def _warn_if_underpowered(self, phenotype, level, group, rest, tested, outcome):
        """Say so when no gene *could* reach significance with this design.

        A Fisher exact test on small groups has a floor: even a gene present in
        every genome of one group and in none of the other cannot go below a
        certain p-value. Multiply that floor by the number of genes tested (the
        best case of the Benjamini-Hochberg correction) and the whole phenotype
        may be unable to produce a single significant result. Reporting "0
        significant" without this explanation invites the wrong conclusion.
        """
        if not tested:
            return

        perfect_separation = [[len(group), 0], [0, len(rest)]]
        _, best_possible = fisher_exact(perfect_separation, alternative="two-sided")
        best_qvalue = best_possible * tested

        if best_qvalue > self.alpha:
            message = (
                f"phenotype '{phenotype}', group '{level}': with {len(group)} vs "
                f"{len(rest)} genomes the smallest reachable p-value is "
                f"{best_possible:.3g}, so after correcting {tested} tests no gene "
                f"can reach FDR <= {self.alpha:g} even with a perfect separation. "
                "More genomes per group are needed for this comparison."
            )
            LOGGER.warning("  - %s", message)
            outcome.skipped.append(message)

    # Public entry point

    def run(self):
        """Run every test; return None when the analysis does not apply."""
        if fisher_exact is None:
            LOGGER.warning(
                "Genotype-phenotype analysis skipped: scipy is not installed."
            )
            return None
        if not self.results:
            return None

        LOGGER.info("\nTesting gene/phenotype associations...")
        try:
            metadata = self.read_metadata()
        except (OSError, ValueError, KeyError) as exc:
            LOGGER.error("The metadata table could not be read: %s", exc)
            return None

        presence, origin = self.presence_matrix()
        if presence.empty:
            LOGGER.warning("No gene was detected, nothing to associate.")
            return None

        outcome = AssociationOutcome(output_dir=self.output_dir, alpha=self.alpha)

        genomes = list(presence.index)
        matched = [strain for strain in genomes if strain in metadata.index]
        outcome.matched_strains = matched
        outcome.unmatched_genomes = [s for s in genomes if s not in metadata.index]
        outcome.unmatched_metadata = [
            s for s in metadata.index if s not in set(genomes)
        ]

        if outcome.unmatched_genomes:
            LOGGER.warning(
                "  - %s analysed genome(s) are missing from the metadata table "
                "and will be ignored: %s",
                len(outcome.unmatched_genomes),
                ", ".join(outcome.unmatched_genomes[:5])
                + ("..." if len(outcome.unmatched_genomes) > 5 else ""),
            )
        if outcome.unmatched_metadata:
            LOGGER.warning(
                "  - %s metadata row(s) do not match any analysed genome: %s",
                len(outcome.unmatched_metadata),
                ", ".join(outcome.unmatched_metadata[:5])
                + ("..." if len(outcome.unmatched_metadata) > 5 else ""),
            )

        if len(matched) < 2 * MIN_GROUP_SIZE:
            LOGGER.error(
                "Only %s genome(s) matched the metadata table; at least %s are "
                "needed. Check that the genome column holds the same names as the "
                "input files (without the .gbk/.gbff extension).",
                len(matched), 2 * MIN_GROUP_SIZE,
            )
            return None

        presence = presence.loc[matched]
        metadata = metadata.loc[matched]

        rows = []
        for column in metadata.columns:
            rows.extend(
                self._analyse_phenotype(
                    column, metadata[column], presence, origin, outcome
                )
            )

        if not rows:
            LOGGER.warning("No phenotype could be tested.")
            return None

        table = pd.DataFrame(rows)
        # FDR is applied per phenotype: each column is its own family of tests.
        table["Q_value"] = np.nan
        for _, block in table.groupby("Phenotype"):
            table.loc[block.index, "Q_value"] = benjamini_hochberg(block["P_value"])
        table["Significant"] = table["Q_value"] <= self.alpha
        table = table.sort_values(["Phenotype", "Q_value", "P_value"])

        os.makedirs(self.output_dir, exist_ok=True)
        outcome.table = table
        outcome.phenotypes = sorted(table["Phenotype"].unique())
        outcome.significant = table[table["Significant"]]

        self._write_tables(table, outcome)
        for phenotype in outcome.phenotypes:
            self._plot_volcano(table[table["Phenotype"] == phenotype], phenotype)

        outcome.files = list(self._files)
        LOGGER.info(
            "Association analysis written to %s: %s test(s), %s significant at "
            "FDR <= %g.",
            self.output_dir, len(table), outcome.n_significant, self.alpha,
        )
        return outcome

    # Output

    def _write_tables(self, table, outcome):
        path = self._register("association_all_tests.csv")
        table.to_csv(path, index=False)

        significant = table[table["Significant"]]
        if not significant.empty:
            path = self._register("association_significant.csv")
            significant.to_csv(path, index=False)

        for phenotype in outcome.phenotypes:
            safe = "".join(
                character if character.isalnum() or character in "-_" else "_"
                for character in str(phenotype)
            )
            path = self._register(f"association_{safe}.csv")
            table[table["Phenotype"] == phenotype].to_csv(path, index=False)

    def _plot_volcano(self, block, phenotype):
        """Effect size against significance, the usual way of reading these."""
        if block.empty:
            return None

        safe = "".join(
            character if character.isalnum() or character in "-_" else "_"
            for character in str(phenotype)
        )
        path = self._register(f"association_volcano_{safe}.{self.file_type}")

        try:
            x = block["Log2_odds_ratio"].to_numpy(dtype=float)
            # A q-value of exactly 0 would be infinite on the axis.
            q = np.clip(block["Q_value"].to_numpy(dtype=float), 1e-300, 1.0)
            y = -np.log10(q)
            significant = block["Significant"].to_numpy(dtype=bool)

            plt.figure(figsize=(10, 7))
            plt.scatter(
                x[~significant], y[~significant], s=45, alpha=0.6,
                color="#9aa4af", edgecolors="white", linewidth=0.5,
                label="not significant",
            )
            plt.scatter(
                x[significant], y[significant], s=70, alpha=0.9,
                color="#cb181d", edgecolors="black", linewidth=0.6,
                label=f"FDR <= {self.alpha:g}",
            )

            plt.axhline(
                -np.log10(self.alpha), color="black", linestyle="--",
                linewidth=1, alpha=0.6,
            )
            plt.axvline(0, color="black", linewidth=0.8, alpha=0.4)

            labelled = block[block["Significant"]].head(MAX_LABELLED_HITS)
            for _, row in labelled.iterrows():
                plt.annotate(
                    str(row["Gene"]),
                    (row["Log2_odds_ratio"], -np.log10(max(row["Q_value"], 1e-300))),
                    textcoords="offset points", xytext=(6, 4), fontsize=8,
                )

            plt.xlabel(
                "log2 odds ratio  (right = enriched in the group)",
                fontsize=12, fontweight="bold",
            )
            plt.ylabel("-log10 q-value (FDR)", fontsize=12, fontweight="bold")
            plt.title(
                f"Gene association with '{phenotype}'",
                fontsize=14, fontweight="bold", pad=15,
            )
            plt.legend(loc="best", fontsize=10)
            plt.grid(True, linestyle=":", alpha=0.5)
            plt.tight_layout()
            plt.savefig(path, format=self.file_type, dpi=300)
            plt.close()
            LOGGER.info("  - volcano plot: %s", os.path.basename(path))
            return path
        except Exception as exc:  # noqa: BLE001 - a figure never aborts the run
            LOGGER.error("Failed to generate the volcano plot for %s: %s", phenotype, exc)
            self._files.remove(os.path.basename(path))
            return None
