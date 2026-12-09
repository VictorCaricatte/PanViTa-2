# File: comparative.py
# Description: Cross database comparison of resistance and virulence profiles
#
# PanViTa has always analysed one database at a time. Everything a user wanted to
# know *across* databases ("which strains carry both many resistance and many
# virulence genes?") had to be assembled by hand from several CSVs.
#
# This module runs after every selected database has been processed and answers
# that question directly:
#   * one combined strain x gene table with a resistance/virulence column;
#   * a resistance versus virulence score per strain, with a scatter plot that
#     exposes the "doubly armed" strains;
#   * a Spearman correlation (no normality assumed) between both richnesses;
#   * cross co-occurrence between resistance and virulence genes, useful when
#     looking for shared mobile elements;
#   * the overlap between the strains carrying resistance and virulence genes.
#
# Counting rule
# -------------
# Scores count DISTINCT GENE NAMES per category. When two resistance databases
# report the same gene (tetA in CARD and in MEGARes, for instance) it is one
# gene, not two. Per database counts are kept in separate columns of
# comparative_scores.csv for anyone who needs them.

import os
from dataclasses import dataclass, field
from datetime import datetime

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg", force=False)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402

from .cli import get_options  # noqa: E402
from .logger import get_logger  # noqa: E402

try:
    from scipy.stats import spearmanr
except ImportError:  # pragma: no cover - scipy is a declared dependency
    spearmanr = None

try:
    import plotly.express as px
    import plotly.io as pio
    PLOTLY_AVAILABLE = True
except ImportError:  # pragma: no cover
    PLOTLY_AVAILABLE = False

LOGGER = get_logger("comparative")

RESISTANCE = "Resistance"
VIRULENCE = "Virulence"

#: Colours reused by every figure of this module (and by the HTML report).
COLORS = {
    RESISTANCE: "#2171b5",
    VIRULENCE: "#cb181d",
    "both": "#6a51a3",
    "neutral": "#737373",
}

#: A strain is "doubly armed" when it reaches this quantile on both classes.
DOUBLY_ARMED_QUANTILE = 0.75

#: Heatmaps and pair tables are capped so the figures stay readable.
MAX_HEATMAP_GENES = 25
MAX_PAIR_ROWS = 500


@dataclass
class ComparativeOutcome:
    """Result of the comparative analysis, consumed by the report and export."""

    output_dir: str
    files: list = field(default_factory=list)
    scores: object = None
    spearman: dict = None
    cooccurrence: object = None
    pairs: object = None
    core_overlap: dict = field(default_factory=dict)
    resistance_databases: list = field(default_factory=list)
    virulence_databases: list = field(default_factory=list)
    n_strains: int = 0
    truncated: list = field(default_factory=list)
    #: Inclusive thresholds used to flag the doubly armed strains.
    thresholds: dict = field(default_factory=dict)

    def path(self, name):
        return os.path.join(self.output_dir, name)

    @property
    def scatter_figure(self):
        return next(
            (f for f in self.files if f.startswith("comparative_scatter")), None
        )

    @property
    def interactive_figure(self):
        return next((f for f in self.files if f.endswith(".html")), None)


class ComparativeAnalyzer:
    """Compare the resistance and virulence profiles of every strain."""

    def __init__(self, results, options=None, output_dir=None, timestamp=None):
        self.results = [r for r in results if r.matrix is not None and not r.matrix.empty]
        self.options = options or get_options()
        self.timestamp = timestamp or datetime.now()
        self.output_dir = output_dir or (
            "Comparative_" + self.timestamp.strftime("%d-%m-%Y_%H-%M-%S")
        )
        self.file_type = self.options.file_type
        self.resistance_threshold = None
        self.virulence_threshold = None
        self._files = []

    # Helpers

    def _by_category(self, category):
        return [r for r in self.results if r.category == category.lower()]

    def _register(self, name):
        self._files.append(name)
        return os.path.join(self.output_dir, name)

    def _presence_by_category(self, results, strains):
        """Union presence matrix (strains x distinct gene names) of a category."""
        presence = pd.DataFrame(0, index=strains, columns=[], dtype=int)

        for result in results:
            binary = (result.matrix > 0).astype(int)
            binary.columns = [str(column).strip() for column in binary.columns]
            # A gene reported by two databases of the same category is one gene.
            binary = binary.T.groupby(level=0).max().T
            binary = binary.reindex(index=strains, fill_value=0)

            for gene in binary.columns:
                if gene in presence.columns:
                    presence[gene] = np.maximum(presence[gene], binary[gene])
                else:
                    presence[gene] = binary[gene]

        return presence

    # Public entry point

    def run(self):
        """Produce every comparative artefact; return None when not applicable."""
        resistance = self._by_category(RESISTANCE)
        virulence = self._by_category(VIRULENCE)

        if not resistance or not virulence:
            LOGGER.info(
                "\nSkipping the resistance x virulence comparison: it needs at "
                "least one resistance database (CARD, MEGARes, ResFinder, "
                "ARG-ANNOT, BacMet) and one virulence database (VFDB, Victors). "
                "Selected: %s.",
                ", ".join(sorted({r.display_name for r in self.results})) or "none",
            )
            return None

        strains = sorted({strain for result in self.results for strain in result.strains})
        if not strains:
            LOGGER.warning("No strains left for the comparative analysis.")
            return None

        LOGGER.info(
            "\nComparing resistance and virulence profiles of %s strains...",
            len(strains),
        )
        os.makedirs(self.output_dir, exist_ok=True)

        resistance_presence = self._presence_by_category(resistance, strains)
        virulence_presence = self._presence_by_category(virulence, strains)

        outcome = ComparativeOutcome(
            output_dir=self.output_dir,
            resistance_databases=[r.display_name for r in resistance],
            virulence_databases=[r.display_name for r in virulence],
            n_strains=len(strains),
        )

        self._write_combined_table(strains)
        outcome.scores = self._write_scores(
            strains, resistance_presence, virulence_presence
        )
        outcome.spearman = self._correlate(outcome.scores)
        outcome.thresholds = {
            "quantile": DOUBLY_ARMED_QUANTILE,
            "resistance": self.resistance_threshold,
            "virulence": self.virulence_threshold,
        }
        self._plot_scatter(outcome.scores, outcome.spearman)
        self._plot_interactive(outcome.scores, outcome.spearman)
        outcome.cooccurrence, outcome.pairs, truncated = self._cooccurrence(
            resistance_presence, virulence_presence
        )
        outcome.truncated.extend(truncated)
        outcome.core_overlap = self._core_overlap(
            resistance_presence, virulence_presence
        )

        outcome.files = list(self._files)
        LOGGER.info(
            "Comparative analysis written to %s (%s files).",
            self.output_dir, len(outcome.files),
        )
        return outcome

    # 1. Combined table

    def _write_combined_table(self, strains):
        """One row per detected gene, with the database and its category."""
        rows = []
        for result in self.results:
            pan_classes = result.pan_classes
            for strain in result.matrix.index:
                row = result.matrix.loc[strain]
                for gene, identity in row.items():
                    try:
                        value = float(identity)
                    except (TypeError, ValueError):
                        continue
                    if value <= 0:
                        continue
                    gene = str(gene).strip()
                    rows.append({
                        "Genome": str(strain),
                        "Database": result.display_name,
                        "Database_flag": result.db_param,
                        "Category": result.category.capitalize(),
                        "Gene": gene,
                        "Identity": value,
                        "Pan_Class": pan_classes.get(gene, "Unknown"),
                        "Classification_1": result.meta1.get(gene, "Unknown"),
                        "Classification_2": result.meta2.get(gene, "Unknown"),
                    })

        table = pd.DataFrame(rows)
        if table.empty:
            LOGGER.warning("The combined comparative table is empty.")
            return table

        table = table.sort_values(["Genome", "Category", "Database", "Gene"])
        path = self._register("comparative_resistance_virulence.csv")
        table.to_csv(path, index=False)
        LOGGER.info("  - combined table: %s (%s rows)", os.path.basename(path), len(table))
        return table

    # 2. Scores per strain

    def _write_scores(self, strains, resistance_presence, virulence_presence):
        resistance_counts = resistance_presence.sum(axis=1).astype(int)
        virulence_counts = virulence_presence.sum(axis=1).astype(int)

        pan_resistance = max(int(resistance_presence.shape[1]), 1)
        pan_virulence = max(int(virulence_presence.shape[1]), 1)

        scores = pd.DataFrame({
            "Strain": strains,
            "Resistance_genes": [int(resistance_counts.get(s, 0)) for s in strains],
            "Virulence_genes": [int(virulence_counts.get(s, 0)) for s in strains],
        }).set_index("Strain")

        # Normalised richness: fraction of the pan set of each category, which is
        # what makes strains comparable when the two databases differ in size.
        scores["Resistance_fraction"] = (
            scores["Resistance_genes"] / pan_resistance
        ).round(4)
        scores["Virulence_fraction"] = (
            scores["Virulence_genes"] / pan_virulence
        ).round(4)

        # Per database detail, so nothing is hidden by the distinct-gene rule.
        for result in self.results:
            counts = result.genes_per_strain()
            column = f"{result.db_name}{'_' + result.aligner_suffix if result.aligner_suffix else ''}_genes"
            scores[column] = [int(counts.get(strain, 0)) for strain in strains]

        # "Doubly armed" = in the upper quartile of BOTH classes. The threshold
        # is inclusive on purpose: with the median and a strict comparison, a set
        # of closely related strains (where most counts tie) flagged nobody at
        # all, which said nothing about the data.
        self.resistance_threshold = float(
            scores["Resistance_genes"].quantile(DOUBLY_ARMED_QUANTILE)
        )
        self.virulence_threshold = float(
            scores["Virulence_genes"].quantile(DOUBLY_ARMED_QUANTILE)
        )
        scores["Doubly_armed"] = (
            (scores["Resistance_genes"] >= self.resistance_threshold)
            & (scores["Virulence_genes"] >= self.virulence_threshold)
        )

        path = self._register("comparative_scores.csv")
        scores.to_csv(path)

        doubly_armed = scores.index[scores["Doubly_armed"]].tolist()
        LOGGER.info(
            "  - scores: %s (%s of %s strains in the upper quartile of both "
            "classes: resistance >= %g, virulence >= %g%s)",
            os.path.basename(path),
            len(doubly_armed),
            len(scores),
            self.resistance_threshold,
            self.virulence_threshold,
            ": " + ", ".join(doubly_armed[:5]) + ("..." if len(doubly_armed) > 5 else "")
            if doubly_armed else "",
        )
        return scores

    # 3. Correlation

    def _correlate(self, scores):
        """Spearman correlation between resistance and virulence richness."""
        if scores is None or len(scores) < 3:
            LOGGER.info("  - correlation skipped (at least 3 strains are needed)")
            return None
        if spearmanr is None:
            LOGGER.warning("  - correlation skipped (scipy is not installed)")
            return None

        x = scores["Resistance_genes"].to_numpy(dtype=float)
        y = scores["Virulence_genes"].to_numpy(dtype=float)
        if np.all(x == x[0]) or np.all(y == y[0]):
            LOGGER.info(
                "  - correlation skipped (one of the two richnesses is constant)"
            )
            return None

        result = spearmanr(x, y)
        stats = {
            "rho": float(result.statistic),
            "pvalue": float(result.pvalue),
            "n": int(len(scores)),
            "method": "Spearman",
        }
        LOGGER.info(
            "  - Spearman rho = %.3f (p = %.4g, n = %s)",
            stats["rho"], stats["pvalue"], stats["n"],
        )
        return stats

    # 4. Figures

    def _plot_scatter(self, scores, stats):
        if scores is None or scores.empty:
            return None

        path = self._register(f"comparative_scatter.{self.file_type}")
        try:
            resistance_threshold = (
                self.resistance_threshold
                if self.resistance_threshold is not None
                else float(scores["Resistance_genes"].quantile(DOUBLY_ARMED_QUANTILE))
            )
            virulence_threshold = (
                self.virulence_threshold
                if self.virulence_threshold is not None
                else float(scores["Virulence_genes"].quantile(DOUBLY_ARMED_QUANTILE))
            )

            plt.figure(figsize=(10, 8))
            axes = plt.gca()

            colors = [
                COLORS["both"] if armed else COLORS["neutral"]
                for armed in scores["Doubly_armed"]
            ]
            axes.scatter(
                scores["Resistance_genes"], scores["Virulence_genes"],
                c=colors, s=120, alpha=0.85, edgecolors="black", linewidth=0.6,
                zorder=3,
            )

            axes.axvline(resistance_threshold, color=COLORS[RESISTANCE],
                         linestyle="--", linewidth=1, alpha=0.7)
            axes.axhline(virulence_threshold, color=COLORS[VIRULENCE],
                         linestyle="--", linewidth=1, alpha=0.7)

            if len(scores) <= 30:
                for strain, row in scores.iterrows():
                    axes.annotate(
                        str(strain),
                        (row["Resistance_genes"], row["Virulence_genes"]),
                        textcoords="offset points", xytext=(6, 5), fontsize=8,
                    )

            annotation = (
                "Doubly armed (purple): upper quartile of both classes\n"
                f"thresholds: resistance >= {resistance_threshold:g}, "
                f"virulence >= {virulence_threshold:g}"
            )
            if stats:
                annotation += (
                    f"\nSpearman $\\rho$ = {stats['rho']:.3f} "
                    f"(p = {stats['pvalue']:.3g}, n = {stats['n']})"
                )
            axes.annotate(
                annotation, xy=(0.02, 0.97), xycoords="axes fraction",
                va="top", fontsize=10,
                bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="black", alpha=0.85),
            )

            axes.set_xlabel("Resistance genes (distinct)", fontsize=13, fontweight="bold")
            axes.set_ylabel("Virulence genes (distinct)", fontsize=13, fontweight="bold")
            axes.set_title(
                "Resistance versus virulence profile per strain",
                fontsize=15, fontweight="bold", pad=15,
            )
            axes.grid(True, linestyle=":", alpha=0.5)
            plt.tight_layout()
            plt.savefig(path, format=self.file_type, dpi=300)
            plt.close()
            LOGGER.info("  - scatter plot: %s", os.path.basename(path))
            return path
        except Exception as exc:  # noqa: BLE001 - a figure must never abort the run
            LOGGER.error("Failed to generate the comparative scatter plot: %s", exc)
            self._files.remove(os.path.basename(path))
            return None

    def _plot_interactive(self, scores, stats):
        if not PLOTLY_AVAILABLE or scores is None or scores.empty:
            return None

        path = self._register("comparative_resistance_virulence.html")
        try:
            frame = scores.reset_index()
            title = "Resistance versus virulence profile per strain"
            if stats:
                title += (
                    f"  |  Spearman rho = {stats['rho']:.3f} "
                    f"(p = {stats['pvalue']:.3g})"
                )
            figure = px.scatter(
                frame, x="Resistance_genes", y="Virulence_genes",
                color="Doubly_armed", hover_name="Strain",
                hover_data=["Resistance_fraction", "Virulence_fraction"],
                color_discrete_map={True: COLORS["both"], False: COLORS["neutral"]},
                title=title,
                labels={
                    "Resistance_genes": "Resistance genes (distinct)",
                    "Virulence_genes": "Virulence genes (distinct)",
                    "Doubly_armed": "Doubly armed",
                },
            )
            figure.update_traces(marker=dict(size=12, line=dict(width=1, color="black")))
            pio.write_html(figure, file=path, auto_open=False)
            LOGGER.info("  - interactive plot: %s", os.path.basename(path))
            return path
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Failed to generate the interactive comparative plot: %s", exc)
            self._files.remove(os.path.basename(path))
            return None

    # 5. Cross co-occurrence

    def _cooccurrence(self, resistance_presence, virulence_presence):
        """Which resistance genes travel with which virulence genes."""
        truncated = []
        if resistance_presence.empty or virulence_presence.empty:
            return None, None, truncated

        resistance_prevalence = resistance_presence.sum(axis=0).sort_values(ascending=False)
        virulence_prevalence = virulence_presence.sum(axis=0).sort_values(ascending=False)

        top_resistance = resistance_prevalence.head(MAX_HEATMAP_GENES).index
        top_virulence = virulence_prevalence.head(MAX_HEATMAP_GENES).index

        if len(resistance_prevalence) > len(top_resistance):
            truncated.append(
                f"co-occurrence heatmap limited to the {len(top_resistance)} most "
                f"prevalent resistance genes out of {len(resistance_prevalence)}"
            )
        if len(virulence_prevalence) > len(top_virulence):
            truncated.append(
                f"co-occurrence heatmap limited to the {len(top_virulence)} most "
                f"prevalent virulence genes out of {len(virulence_prevalence)}"
            )
        for message in truncated:
            LOGGER.info("  - %s", message)

        counts = resistance_presence[top_resistance].T.dot(
            virulence_presence[top_virulence]
        )
        counts.index.name = "Resistance_gene"
        counts.columns.name = "Virulence_gene"

        path = self._register("comparative_cooccurrence.csv")
        counts.to_csv(path)

        # Long format with the Jaccard index, which is what makes pairs
        # comparable when prevalences differ.
        pairs = []
        n_strains = len(resistance_presence.index)
        for resistance_gene in counts.index:
            r_total = int(resistance_prevalence[resistance_gene])
            for virulence_gene in counts.columns:
                both = int(counts.loc[resistance_gene, virulence_gene])
                if both == 0:
                    continue
                v_total = int(virulence_prevalence[virulence_gene])
                union = r_total + v_total - both
                pairs.append({
                    "Resistance_gene": resistance_gene,
                    "Virulence_gene": virulence_gene,
                    "Strains_with_both": both,
                    "Strains_with_resistance_gene": r_total,
                    "Strains_with_virulence_gene": v_total,
                    "Jaccard": round(both / union, 4) if union else 0.0,
                    "Fraction_of_strains": round(both / n_strains, 4) if n_strains else 0.0,
                })

        pair_table = pd.DataFrame(pairs)
        if not pair_table.empty:
            pair_table = pair_table.sort_values(
                ["Jaccard", "Strains_with_both"], ascending=False
            )
            if len(pair_table) > MAX_PAIR_ROWS:
                truncated.append(
                    f"gene pair table limited to the {MAX_PAIR_ROWS} strongest "
                    f"associations out of {len(pair_table)}"
                )
                LOGGER.info("  - %s", truncated[-1])
                pair_table = pair_table.head(MAX_PAIR_ROWS)
            pair_path = self._register("comparative_gene_pairs.csv")
            pair_table.to_csv(pair_path, index=False)

        self._plot_cooccurrence(counts)
        return counts, pair_table, truncated

    def _plot_cooccurrence(self, counts):
        if counts is None or counts.empty:
            return None

        path = self._register(f"comparative_cooccurrence.{self.file_type}")
        try:
            import seaborn as sns

            height = max(6, 0.35 * len(counts.index) + 2)
            width = max(8, 0.45 * len(counts.columns) + 3)
            plt.figure(figsize=(min(width, 30), min(height, 30)))
            sns.heatmap(
                counts, cmap="Purples", annot=len(counts.index) <= 15,
                fmt="d", linewidths=0.4, linecolor="lightgray",
                cbar_kws={"label": "Strains carrying both genes"},
            )
            plt.title(
                "Resistance x virulence gene co-occurrence",
                fontsize=14, fontweight="bold", pad=15,
            )
            plt.xlabel("Virulence genes", fontsize=12, fontweight="bold")
            plt.ylabel("Resistance genes", fontsize=12, fontweight="bold")
            plt.xticks(rotation=45, ha="right")
            plt.yticks(rotation=0)
            plt.tight_layout()
            plt.savefig(path, format=self.file_type, dpi=300, bbox_inches="tight")
            plt.close()
            LOGGER.info("  - co-occurrence heatmap: %s", os.path.basename(path))
            return path
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Failed to generate the co-occurrence heatmap: %s", exc)
            self._files.remove(os.path.basename(path))
            return None

    # 6. Core overlap

    def _core_overlap(self, resistance_presence, virulence_presence):
        """Overlap between the strains carrying resistance and virulence genes."""
        strains = list(resistance_presence.index)
        with_resistance = {
            strain for strain in strains if resistance_presence.loc[strain].sum() > 0
        }
        with_virulence = {
            strain for strain in strains if virulence_presence.loc[strain].sum() > 0
        }

        resistance_core = [
            gene for gene in resistance_presence.columns
            if int(resistance_presence[gene].sum()) == len(strains)
        ]
        virulence_core = [
            gene for gene in virulence_presence.columns
            if int(virulence_presence[gene].sum()) == len(strains)
        ]

        overlap = {
            "strains": len(strains),
            "with_resistance_only": sorted(with_resistance - with_virulence),
            "with_virulence_only": sorted(with_virulence - with_resistance),
            "with_both": sorted(with_resistance & with_virulence),
            "with_neither": sorted(set(strains) - with_resistance - with_virulence),
            "resistance_core_genes": resistance_core,
            "virulence_core_genes": virulence_core,
        }

        rows = [
            {"Set": "Strains carrying resistance genes", "Count": len(with_resistance),
             "Members": ";".join(sorted(with_resistance))},
            {"Set": "Strains carrying virulence genes", "Count": len(with_virulence),
             "Members": ";".join(sorted(with_virulence))},
            {"Set": "Strains carrying both", "Count": len(overlap["with_both"]),
             "Members": ";".join(overlap["with_both"])},
            {"Set": "Strains carrying resistance only", "Count": len(overlap["with_resistance_only"]),
             "Members": ";".join(overlap["with_resistance_only"])},
            {"Set": "Strains carrying virulence only", "Count": len(overlap["with_virulence_only"]),
             "Members": ";".join(overlap["with_virulence_only"])},
            {"Set": "Strains carrying neither", "Count": len(overlap["with_neither"]),
             "Members": ";".join(overlap["with_neither"])},
            {"Set": "Core resistance genes (in every strain)", "Count": len(resistance_core),
             "Members": ";".join(resistance_core)},
            {"Set": "Core virulence genes (in every strain)", "Count": len(virulence_core),
             "Members": ";".join(virulence_core)},
        ]
        path = self._register("comparative_core_overlap.csv")
        pd.DataFrame(rows).to_csv(path, index=False)
        LOGGER.info(
            "  - core overlap: %s (%s strains carry both classes)",
            os.path.basename(path), len(overlap["with_both"]),
        )

        self._plot_venn(len(with_resistance), len(with_virulence), len(overlap["with_both"]),
                        len(overlap["with_neither"]))
        return overlap

    def _plot_venn(self, n_resistance, n_virulence, n_both, n_neither):
        """Two circle Venn drawn with plain matplotlib (no extra dependency)."""
        path = self._register(f"comparative_core_venn.{self.file_type}")
        try:
            figure, axes = plt.subplots(figsize=(8, 6))
            axes.add_patch(Circle((0.38, 0.5), 0.28, color=COLORS[RESISTANCE], alpha=0.45))
            axes.add_patch(Circle((0.62, 0.5), 0.28, color=COLORS[VIRULENCE], alpha=0.45))

            axes.text(0.22, 0.5, str(n_resistance - n_both), ha="center", va="center",
                      fontsize=16, fontweight="bold")
            axes.text(0.78, 0.5, str(n_virulence - n_both), ha="center", va="center",
                      fontsize=16, fontweight="bold")
            axes.text(0.5, 0.5, str(n_both), ha="center", va="center",
                      fontsize=18, fontweight="bold", color="white")

            axes.text(0.22, 0.84, "Resistance", ha="center", fontsize=13,
                      fontweight="bold", color=COLORS[RESISTANCE])
            axes.text(0.78, 0.84, "Virulence", ha="center", fontsize=13,
                      fontweight="bold", color=COLORS[VIRULENCE])
            if n_neither:
                axes.text(0.5, 0.08, f"{n_neither} strain(s) with neither class",
                          ha="center", fontsize=10, color=COLORS["neutral"])

            axes.set_title("Strains carrying resistance and virulence genes",
                           fontsize=14, fontweight="bold")
            axes.set_xlim(0, 1)
            axes.set_ylim(0, 1)
            axes.axis("off")
            plt.tight_layout()
            plt.savefig(path, format=self.file_type, dpi=300)
            plt.close(figure)
            LOGGER.info("  - overlap diagram: %s", os.path.basename(path))
            return path
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Failed to generate the overlap diagram: %s", exc)
            self._files.remove(os.path.basename(path))
            return None
